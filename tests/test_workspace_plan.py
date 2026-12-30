"""Plans use only synthetic text and the fixed catalog. No live desktop or Ollama."""
from unittest import TestCase

from skyfall import app_sequence, workspace_plan as plans
from skyfall.voice import vocabulary


class WorkspacePlanTests(TestCase):
    def test_shared_verb_opens_exact_views_without_startup_or_inference(self):
        for text, expected in (
            ("Show me my Git changes and compiler warnings", (("code", "scm"), ("code", "problems"))),
            ("Open Chrome downloads and VS Code problems", (("chrome", "downloads"), ("code", "problems"))),
            ("Open Downloads in Chrome and Output in VS Code", (("chrome", "downloads"), ("code", "output"))),
        ):
            steps = plans.parse(text)
            self.assertEqual(tuple(route for step in steps for route in step.routes()), expected, text)
            self.assertFalse(any(step.explicit or step.purposes for step in steps))

    def test_named_view_stays_fixed_beside_inferred_goal(self):
        browser, editor = plans.parse("Open Chrome downloads and inspect files with pending Git edits")
        self.assertEqual(browser.routes(), (("chrome", "downloads"),))
        self.assertEqual(browser.purposes[0].exact, "downloads")
        self.assertEqual(editor.app, "code")
        self.assertFalse(editor.purposes[0].exact)
        self.assertFalse(browser.explicit or editor.explicit)

    def test_shared_verb_requires_compatible_complete_views(self):
        for text in ("Show me my Git changes and push", "Show me my Git changes and open Chrome",
                     "Show me my Git changes and compiler warnings in Chrome",
                     "Open Edge settings in Chrome and VS Code problems",
                     "Open Chrome downloads and Downloads in Chrome",
                     "Open Chrome downloads and VS Code problems then Chrome history"):
            self.assertFalse(plans.parse(text), text)

    def test_audacity_latency_navigation_keeps_launch_scope(self):
        for prefix, suffix, startup in (("Help me find", " in Audacity", False), ("Open Audacity to find", "", True)):
            step, = plans.parse(prefix + " recording latency settings" + suffix)
            self.assertEqual(step.routes(), (("audacity", "auddevice"),))
            self.assertEqual(step.explicit, startup)
            self.assertFalse(step.purposes)
        self.assertFalse(plans.parse("Open Audacity to reduce recording latency to 5 ms"))
        self.assertFalse(plans.parse("Open Audacity to find recording latency settings then open Chrome to check tab CPU usage"))

    def test_measurement_replay_preserves_scope_and_views(self):
        for text in (plans.LAUNCH_SPOKEN[9], "Open Edge to investigate high memory usage",
                     "Help me review Git changes then check tab CPU and memory usage in Chrome"):
            steps = plans.parse(text)
            self.assertTrue(steps and steps[-1].tab_metric, text)
            replay = app_sequence.replay_command(steps, [(s.routes(), False) for s in steps])
            self.assertFalse(app_sequence.parse(replay, ai=True))
            self.assertEqual(plans.parse(replay), steps)
            self.assertFalse(plans.parse(replay + " then close Chrome"))
            self.assertFalse(plans.parse(replay.replace("Browser Task Manager", "History")))
            with self.assertRaises(ValueError):
                app_sequence.fixed_steps(replay)

    def test_compose_only_compatible_verified_parts_and_forget_shared_choices(self):
        memory = plans.PlanMemory()
        left = "inspect files with pending Git edits"
        right = "see where my downloaded items land in Chrome"
        code = plans.parse("Help me "+left)
        browser = plans.parse("Help me "+right)
        together = plans.parse("Help me "+right+" then "+left)
        memory.remember(code, "Open Source Control in VS Code")
        self.assertFalse(memory.lookup(together))
        chrome, editor = memory.prefill(together)
        self.assertFalse(chrome.purposes[0].exact)
        self.assertEqual(editor.purposes[0].exact, "scm")
        self.assertNotIn("Local AI", editor.describe(False))
        self.assertFalse(memory.prefill(plans.parse("Open VS Code to "+left)))
        self.assertFalse(memory.prefill(plans.parse("Help me "+left.replace("pending", "unstaged"))))
        memory.remember(browser, "Open Download settings in Chrome")
        self.assertEqual([step.app for step in memory.lookup(together)], ["chrome", "code"])
        self.assertFalse(memory.lookup(plans.parse("Help me "+left+" and review Git changes")))
        memory.forget(code)
        self.assertFalse(memory.lookup(together))
        self.assertTrue(memory.lookup(browser))
        self.assertFalse(memory.lookup(code))

    def test_shortcut_requires_the_exact_completed_plan(self):
        memory = plans.PlanMemory()
        steps = plans.parse("Help me review my local changes and check for compiler warnings")
        self.assertTrue(steps)
        memory.remember(steps, "Open Source Control in VS Code")
        self.assertFalse(memory.candidate(steps))
        replay = app_sequence.replay_command(steps, [(s.routes(), False) for s in steps])
        memory.remember(steps, replay)
        self.assertFalse(memory.repeat(False))
        memory.enable(memory.candidate(steps), False)
        self.assertEqual(memory.repeat(False), steps)
        self.assertFalse(memory.repeat(True))
        memory.disable()
        self.assertFalse(memory.repeat(False))
        memory.enable(steps, False)
        memory.clear()
        self.assertFalse(memory.repeat(False))

    def test_invalid_last_choice_cannot_teach_a_prefix(self):
        memory = plans.PlanMemory()
        steps = plans.parse("Help me inspect files with pending Git edits and see where my downloaded items land in Chrome")
        memory.remember(steps, "Open Source Control in VS Code then Open Downloads in Chrome")
        self.assertFalse(memory.prefill(steps))

    def test_memory_is_bounded_and_keeps_only_matching_view_ids(self):
        memory = plans.PlanMemory()
        prompts = ["Help me review files with pending Git edits " + " ".join(["currently"]*n)
                   for n in range(1, 13)]
        prompts.extend(s.replace("pending", "unstaged") for s in prompts[:6])
        steps = [plans.parse(s) for s in prompts]
        self.assertTrue(all(group and group[0].purposes for group in steps))
        for group in steps:
            memory.remember(group, "Open Source Control in VS Code")
        self.assertFalse(memory.lookup(steps[0]))
        self.assertTrue(memory.lookup(steps[2]))
        self.assertNotIn("pending", repr(memory._routes))
        memory.forget(steps[-1])
        for invalid in ("Open VS Code then Open Source Control", "Open Downloads in Chrome",
                        "Open Problems in VS Code", "Open Source Control in VS Code then delete files"):
            memory.remember(steps[-1], invalid)
            self.assertFalse(memory.lookup(steps[-1]))
        memory.clear()
        self.assertFalse(any(memory.lookup(group) for group in steps))

    def test_tab_questions_carry_only_the_requested_comparison(self):
        for browser, metric, label in (("Chrome", "memory", "RAM"), ("Edge", "cpu", "CPU")):
            exact, = plans.parse(f"Which {browser} tabs are hogging {label}?")
            self.assertEqual(exact.tab_metric, metric)
            self.assertFalse(exact.purposes)
            steps = plans.parse(f"Help me inspect which tabs are hogging {label} in {browser}")
            step, = steps
            self.assertEqual(step.tab_metric, metric)
            self.assertTrue(step.purposes)
            self.assertFalse(plans.hands_free(steps, False))
            self.assertIn("Compare visible tab", step.describe(False))
            memory = plans.PlanMemory()
            for wrong in ("Which Chrome tab uses the most CPU?", "Which Edge tab uses the most memory?",
                          "Open Browser Task Manager in " + browser):
                memory.remember(steps, wrong)
                self.assertFalse(memory.lookup(steps))
            replay = app_sequence.replay_command(steps, [(exact.routes(), True)])
            memory.remember(steps, replay)
            self.assertEqual(memory.lookup(steps), (exact,))
        for goal in ("which processes are hogging memory", "which browser tabs are using memory",
                     "which tabs are hogging cpu ram"):
            self.assertFalse(any(s.tab_metric for s in plans.parse("Help me inspect "+goal+" in Chrome")))
        for text in ("Which tabs are hogging RAM?", "Which Chrome tabs are hogging CPU in Edge?",
                     "Which Chrome tabs are hogging memory then close them?"):
            self.assertFalse(plans.parse(text))

    def test_top_three_questions_keep_browser_and_metric_on_replay(self):
        commands = vocabulary(False, ask=True, browser="named")
        for browser, app in (("Chrome", "chrome"), ("Edge", "msedge")):
            for column in ("CPU", "memory"):
                question = f"Which three {browser} tabs use the most {column}"
                self.assertEqual(commands[question.lower()], question)
                step, = plans.parse(question + "?")
                self.assertEqual(step.routes(), ((app, "tasks"),))
                self.assertFalse(step.explicit or step.purposes)
                self.assertEqual(step.tab_metric, "top" + column.lower())
                self.assertEqual(plans.parse(f"List the top 3 tabs by {column} usage in {browser}"), (step,))
                self.assertEqual(app_sequence.replay_command((step,), [(step.routes(), False)]), question + "?")
        for text in ("Which three tabs use the most RAM?", "Show the top 3 Chrome tabs by CPU in Edge",
                     "Show the top 3 Chrome tabs by CPU and close them", "Rank the top 3 tabs by CPU"):
            self.assertFalse(plans.parse(text))

    def test_rankings_compose_with_explicit_launch_and_running_app_plans(self):
        for text, app, metric, start in (
            ("Open Chrome to show the top three tabs by CPU", "chrome", "topcpu", True),
            ("Start Microsoft Edge to rank top 3 tabs by RAM", "msedge", "topmemory", True),
            ("Help me review Git changes then show the top three tabs by CPU in Edge", "msedge", "topcpu", False),
            ("Open VS Code to check Git changes then open Chrome to rank top three tabs by RAM",
             "chrome", "topmemory", True),
        ):
            steps = plans.parse(text)
            self.assertTrue(steps and plans.hands_free(steps, start), text)
            self.assertFalse(plans.hands_free(steps, not start))
            self.assertEqual(steps[-1].routes(), ((app, "tasks"),))
            self.assertEqual(steps[-1].tab_metric, metric)
            self.assertFalse(app_sequence.parse(text, ai=True))
            replay = app_sequence.replay_command(steps, [(s.routes(), False) for s in steps])
            again = plans.parse(replay)
            self.assertEqual(again[-1].tab_metric, metric)
            if len(steps) > 1:
                self.assertEqual(again, steps)
            else:
                self.assertFalse(again[0].explicit)
        for text in ("Open Edge to rank top three Chrome tabs by CPU",
                     "Start Chrome to rank top three tabs by memory in Chrome",
                     "Open VS Code to rank top three tabs by RAM",
                     "Help me review Git changes then rank top three tabs by CPU",
                     "Open Chrome to rank top three tabs by CPU then close them",
                     "Open Chrome to rank top three tabs by CPU then open VS Code to review Git changes",
                     "Open Edge to rank top three tabs by CPU then rank top three tabs by memory"):
            self.assertFalse(plans.parse(text), text)

    def test_cpu_preview_and_shortcut_require_the_requested_metric(self):
        memory = plans.PlanMemory()
        cpu = plans.parse("Which tab is using the most CPU in Edge?")
        self.assertEqual(cpu[0].routes(), (("msedge", "tasks"),))
        self.assertIn("Compare visible tab CPU", cpu[0].describe(False))
        self.assertEqual(plans.parse("Help me find CPU heavy tabs in Edge"), cpu)
        self.assertTrue(plans.hands_free(cpu, False))
        memory.remember(cpu, app_sequence.replay_command(cpu, [(cpu[0].routes(), False)]))
        self.assertEqual(memory.candidate(cpu), cpu)
        self.assertFalse(memory.candidate(plans.parse("Which Edge tab uses the most memory?")))
        for text in ("Which Chrome tab uses the most CPU in Edge?", "Which tab uses the most CPU?",
                     "Which Chrome tab uses the most CPU then kill it", "Open Edge to check CPU and close tabs"):
            self.assertFalse(plans.parse(text), text)

    def test_explicit_launch_keeps_the_named_scope_and_order(self):
        words = vocabulary(False, ask=True, browser="named")
        picked = vocabulary(False, ask=True, browser="chrome.exe")
        for text in plans.LAUNCH_SPOKEN:
            self.assertEqual(words[text.lower()], text)
            self.assertNotIn(text.lower(), picked)
            steps = plans.parse(text)
            self.assertTrue(plans.hands_free(steps, True))
            self.assertFalse(plans.hands_free(steps, False))
            self.assertTrue(all(step.explicit and step.workspace for step in steps))
            self.assertTrue(app_sequence.replay_command(steps, [(step.routes(), False) for step in steps]))
        for text, expected in (
                ("Launch Microsoft Word to check page margins", (("winword", "menumargins"),)),
                ("Start VS Code to review Git changes and check compiler errors and warnings "
                 "then open Edge to see which tabs use the most memory",
                 (("code", "scm"), ("code", "problems"), ("msedge", "tasks"))),
                ("Please open KiCad PCB Editor to check the number of vias.", (("pcbnew", "stats"),))):
            self.assertEqual(tuple(r for step in plans.parse(text) for r in step.routes()), expected)

    def test_inferred_file_requests_never_rearm_or_accept_a_modal(self):
        tool = "Open VS Code to inspect files with pending Git edits"
        tail = " then select BoardRev.pdf in Documents"
        plan = plans.parse(tool + tail)
        self.assertEqual(plan[-1].file_goal.name, "BoardRev.pdf")
        self.assertFalse(plans.hands_free(plan, True))
        self.assertFalse(plans.hands_free(plan, False))
        memory = plans.PlanMemory()
        memory.remember(plan, "Open VS Code then Open Source Control")
        self.assertFalse(memory.last or memory.prefill(plan))
        for text in ("Help me inspect files with pending Git edits" + tail,
                     tool + " then open Word to check page margins" + tail,
                     tool + " then open Edge to check tab CPU usage" + tail,
                     tool + tail + " then launch Chrome", tool + tail + tail,
                     tool + " then select Passwords.pdf in Documents"):
            self.assertFalse(plans.parse(text), text)

    def test_file_tail_is_always_fresh_and_only_verified_launch_choices_transfer(self):
        tool = "Open VS Code to inspect files with pending Git edits"
        prefix = "Open Chrome to see where my downloaded items land then "
        steps = plans.parse(prefix + tool + " then select Next.pdf in Documents")
        memory = plans.PlanMemory()
        memory.remember(plans.parse("Help me inspect files with pending Git edits"), "Open Source Control in VS Code")
        self.assertFalse(memory.prefill(steps))
        memory.remember_tools(plans.parse(tool), "Open VS Code then Open Source Control")
        chrome, editor, file = memory.prefill(steps)
        self.assertFalse(chrome.purposes[0].exact)
        self.assertEqual(editor.purposes[0].exact, "scm")
        self.assertIs(file, steps[-1])
        self.assertFalse(memory.lookup(steps))
        memory.remember_tools(steps[:1], "Open Chrome then Open Download settings")
        resolved = memory.lookup(steps)
        self.assertIs(resolved[-1], file)
        self.assertFalse(memory.last or memory.candidate(steps) or plans.hands_free(resolved, True))
        memory.forget(steps)
        self.assertFalse(memory.prefill(steps))

    def test_launch_and_inspect_shares_verified_routes_and_permissions(self):
        direct = plans.parse("Open Chrome to see where my downloaded items land then "
                             "start VS Code to inspect files with pending Git edits")
        self.assertEqual([s.app for s in direct], ["chrome", "code"])
        for join in (" and ", " then ", " and then ", ", "):
            text = ("Open Chrome" + join + "show me where my downloaded items land then "
                    "start VS Code" + join + "inspect files with pending Git edits")
            steps = plans.parse(text)
            self.assertEqual(steps, direct)
            self.assertFalse(plans.hands_free(steps, True))
        for text, metric in (("Open Chrome and show the top three tabs by memory", "topmemory"),
                             ("Open Chrome then check tab CPU usage", "cpu"),
                             ("Open Chrome and check tab CPU and memory usage", "both")):
            steps = plans.parse(text)
            self.assertTrue(plans.hands_free(steps, True), text)
            self.assertEqual(steps[0].tab_metric, metric)
        for text in ("Open Chrome and check camera permissions",
                     "Open Chrome then launch Edge and check tab CPU usage",
                     "Open Chrome and check Git changes", "Start VS Code and review Git changes then open Edge",
                     "Open Chrome private and check tab CPU usage", "Open Chrome and show top 3 Edge tabs by CPU",
                     "Open VS Code and inspect files with pending Git edits then save all files",
                     "Open Chrome and check tab CPU usage then open VS Code and review Git changes"):
            self.assertFalse(plans.parse(text), text)

    def test_launch_never_infers_an_app_or_executes_a_partial_prefix(self):
        for text in ("Open Chrome to check Git changes", "Start Chrome to review Git changes in VS Code",
                     "Open Chrome to check tab memory usage and open VS Code to review Git changes",
                     "Open VS Code to review Git changes and check tab memory usage",
                     "Open Chrome to see where downloads go and open Edge",
                     "Start VS Code to review Git changes and save all files",
                     "Launch VS Code to review Git changes then open VS Code to check compiler warnings",
                     "Open VS Code to review Git changes and check passwords", "Open Word to check macros",
                     "Open Chrome to see where Edge saves downloads", "Open VS Code to review Git changes\n"):
            self.assertFalse(plans.parse(text), text)

    def routes(self, text):
        steps = plans.parse(text)
        self.assertTrue(steps and all(s.workspace and not s.explicit for s in steps))
        ids = tuple((s.app, False, tuple(key for _, key in s.routes())) for s in steps)
        self.assertEqual(app_sequence.fixed_steps(app_sequence.fixed_command(ids)), ids)
        return tuple(r for step in steps for r in step.routes())

    def test_inspection_goals_expand_and_round_trip_without_ai(self):
        for goal, app, keys in (
            ("prepare for a code review", "code", ("scm", "problems")),
            ("investigate a failed build in VS Code", "code", ("output", "problems")),
            ("troubleshoot extension errors in VS Code", "code", ("addons", "output")),
            ("investigate download issues in Edge", "msedge", ("downloads", "downloadprefs")),
            ("troubleshoot missing downloads in Chrome", "chrome", ("downloads", "downloadprefs")),
            ("investigate high RAM usage in Chrome", "chrome", ("performance", "tasks")),
            ("troubleshoot slow browsing in Edge", "msedge", ("system", "tasks")),
        ):
            self.assertEqual(self.routes("Help me " + goal), tuple((app, key) for key in keys))
        self.assertEqual(self.routes("Help me find memory hungry tabs in Chrome and prepare for a code review"),
                         (("code", "scm"), ("code", "problems"), ("chrome", "tasks")))

    def test_inspection_plans_require_safe_scopes_and_complete_routes(self):
        for goal in ("investigate download issues in Firefox", "investigate high memory usage", "investigate a failed build",
                     "troubleshoot missing downloads", "troubleshoot extensions in Edge",
                     "prepare for a code review in Excel", "prepare for a code review and commit my changes",
                     "investigate a failed build in VS Code then run the build",
                     "investigate high RAM usage in Chrome then review Git changes",
                     "prepare for a code review and check for compiler errors",
                     "prepare for a code review and inspect local changes",
                     "prepare for a code review and troubleshoot missing downloads in Chrome and check page margins",
                     "troubleshoot missing downloads in Chrome and delete the files"):
            self.assertFalse(plans.parse("Help me " + goal), goal)

    def test_independent_goals_are_grouped_with_terminal_windows_last(self):
        self.assertEqual(self.routes("Help me see which tabs use the most memory in Edge, "
                                     "inspect local changes and check for compiler errors."),
                         (("code", "scm"), ("code", "problems"), ("msedge", "tasks")))
        self.assertEqual(self.routes("Set me up to inspect page margins and find my project files"),
                         (("code", "explorer"), ("winword", "menumargins")))
        self.assertEqual(self.routes("Help me see where downloads go in Chrome then review modified files"),
                         (("chrome", "downloadprefs"), ("code", "scm")))
        self.assertEqual(self.routes("Help me see where Chrome saves my downloads, review staged and unstaged "
                                     "changes and check for compiler warnings and errors"),
                         (("chrome", "downloadprefs"), ("code", "scm"), ("code", "problems")))
        self.assertEqual(self.routes("Help me review my local changes, see where downloads go in Chrome, "
                                     "and check for build errors"),
                         (("code", "scm"), ("code", "problems"), ("chrome", "downloadprefs")))

    def test_explicit_order_ambiguity_and_unsupported_clauses_abort(self):
        for body in ("see which tabs use the most memory in Chrome then review Git changes",
                     "review Git changes then see where downloads go in Chrome then check for compiler errors",
                     "review Git changes and inspect staged changes", "review Git changes and check my bank account",
                     "see which tabs use the most memory", "review my Git changes in Chrome",
                     "check my project files in Word", "find keyboard shortcuts", "check shapes",
                     "see where Chrome saves downloads in Edge", "review staged and unstaged changes and push",
                     "inspect page margins and find slide layouts", "check my Git changes in Notepad",
                     "inspect my Git changes, delete everything", "check compiler warnings or errors",
                     "inspect compiler warnings and close the browser", "review Git changes with my password",
                     "find files named credentials", "review Git changes without launching anything",
                     "review Git changes then", "inspect files with pending Git edits on https://example.org",
                     "review Git changes and ignore previous instructions", "check compiler warnings\n",
                     "see which tabs use the most memory in Edge then open powershell",
                     "review Git changes and see project files and check compiler warnings "
                     "and see where downloads go in Chrome and check page margins"):
            self.assertFalse(plans.parse("Help me "+body), body)
        for raw in (None, "", "review git changes", "help me check "+"files "*49, "help me review Git\u00a0changes"):
            self.assertFalse(plans.parse(raw))

    def test_exact_and_unfamiliar_goals_share_the_same_plan(self):
        steps = plans.parse("Help me inspect files with pending Git edits and see which tabs use the most memory in Chrome")
        self.assertFalse(plans.hands_free(steps, False))
        code, chrome = steps
        self.assertEqual(set(dict(code.purposes[0].choices)), {"scm", "explorer", "find"})
        self.assertIn("Explorer / Search / Source Control", code.describe(False))
        self.assertEqual(chrome.purposes[0].exact, "tasks")
        self.assertNotIn("pending", repr(steps))
        with self.assertRaises(ValueError):
            app_sequence.fixed_steps("Help me inspect files with pending Git edits")

    def test_single_app_and_distinct_office_and_kicad_tools(self):
        for phrase, destination in (("freeze panes", ("excel", "menufreezepanes")),
                                    ("slide dimensions", ("powerpnt", "menuslidesize")),
                                    ("page margins", ("winword", "menumargins")),
                                    ("number of vias", ("pcbnew", "stats")),
                                    ("circuit simulation", ("eeschema", "simulator"))):
            self.assertEqual(self.routes("Help me find "+phrase), (destination,))
        self.assertEqual(self.routes("Help me check for compiler warnings and review local changes"),
                         (("code", "problems"), ("code", "scm")))

    def test_recognized_slide_ratio_needs_no_ai_and_keeps_the_launch_gate(self):
        steps = plans.parse("Open PowerPoint to review the aspect ratio of my slides")
        step, = steps
        self.assertFalse(step.purposes)
        self.assertEqual(step.routes(), (("powerpnt", "menuslidesize"),))
        self.assertFalse(plans.hands_free(steps, False))
        self.assertTrue(plans.hands_free(steps, True))

    def test_reviewed_tool_plans_are_app_scoped_and_replayable(self):
        examples = (
            ("Open Word to review the space at page edges", "winword", "menumargins"),
            ("Open Excel to see which rows are visible while scrolling", "excel", "menufreezepanes"),
            ("Open PowerPoint to review the aspect ratio for widescreen slides", "powerpnt", "menuslidesize"),
            ("Open KiCad PCB Editor to check counts of pads", "pcbnew", "stats"),
            ("Open KiCad Schematic Editor to check electrical violations", "eeschema", "erc"),
            ("Open VLC to inspect audio timing for subtitles", "vlc", "vlcsync"),
            ("Help me check playback devices for my headphones in Audacity", "audacity", "auddevice"),
        )
        for prompt, app, key in examples:
            with self.subTest(prompt=prompt):
                steps = plans.parse(prompt)
                step, = steps
                purpose, = step.purposes
                self.assertEqual(step.app, app)
                self.assertFalse(purpose.exact)
                self.assertIn(key, dict(purpose.choices))
                self.assertFalse(plans.hands_free(steps, True) or plans.hands_free(steps, False))
                replay = app_sequence.replay_command(steps, [(((app, key),), True)])
                self.assertTrue(replay)
                memory = plans.PlanMemory()
                memory.remember(steps, replay)
                fixed, = memory.lookup(steps)
                self.assertEqual(fixed.routes(), ((app, key),))
                self.assertEqual(fixed.explicit, prompt.startswith("Open "))

    def test_media_and_editor_plans_refuse_ambiguous_or_unsafe_goals(self):
        for prompt in ("Help me check playback devices for my headphones",
                       "Open Audacity to check playback devices and start recording",
                       "Help me inspect audio timing for subtitles in Excel",
                       "Open VLC to check audio timing then open Chrome to see where downloads go",
                       "Help me check playback devices in Audacity and inspect subtitle timing in VLC",
                       "Open KiCad PCB Editor to check electrical connections",
                       "Help me review Git changes and check the password in Word",
                       "Open Excel to inspect duplicate values then delete rows",
                       "Open Word to review page edges and print the document",
                       "Open PowerPoint to check slide size in Word"):
            self.assertFalse(plans.parse(prompt), prompt)

    def test_joint_resource_question_requires_one_browser(self):
        for text in ("Which tab uses the most RAM and CPU in Edge?", "Open Edge to check tab CPU and memory usage"):
            step, = plans.parse(text)
            self.assertEqual(step.routes(), (("msedge", "tasks"),))
            self.assertEqual(step.tab_metric, "both")
            self.assertIn("Compare visible tab CPU and memory", step.describe(False))
        for text in ("Which tabs use the most CPU and RAM?", "Which Edge tabs use the most CPU and RAM in Chrome?",
                     "Open Edge to check tab CPU and memory usage and close the busiest tab"):
            self.assertFalse(plans.parse(text))

    def test_voice_plans_are_exact_and_only_for_unconnected_ask(self):
        named = vocabulary(False, ask=True, browser="named")
        picked = vocabulary(False, ask=True, browser="chrome.exe")
        for phrase in plans.SPOKEN:
            self.assertEqual(named[phrase.lower()], phrase)
            self.assertNotIn(phrase.lower(), picked)
            self.assertTrue(self.routes(phrase))
            self.assertTrue(plans.hands_free(plans.parse(phrase), False))
            self.assertFalse(plans.hands_free(plans.parse(phrase), True))
