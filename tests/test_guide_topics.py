"""Goal to article routing. Only user scope and bundled IDs can authorize a handoff."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import guide_topics as topics, navigation, voice, websites
from skyfall.ask import Workspace
from skyfall.guide_index import INDEX
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel

PAIR = "Show me how to debug Python in VS Code with docs in Chrome"
AI = "Find how to handle errors in the Python docs in Chrome"


class TopicCommands(TestCase):
    def test_dynamic_topic_requests_are_scoped_and_single_purpose(self):
        text = "On docs.example.org/manual/, how do I remap keys for commands in Chrome?"
        task = websites.request(text)
        self.assertEqual(task.choices, ("hotkeys", "mouse"))
        self.assertEqual(task.guide("hotkeys").steps, ("keyboard shortcuts",))
        self.assertTrue(task.current)
        self.assertNotIn("remap", repr(task))
        self.assertNotEqual(task.key(), websites.request(text.replace("manual/", "other/")).key())
        self.assertNotEqual(task.key(), websites.request(text.replace("Chrome", "Edge")).key())
        self.assertIsNone(websites.request(text, "msedge.exe"))
        for goal in ("handle errors", "repeat a block of code", "organize collections"):
            task = websites.request(f"Open Python docs and find how to {goal} in Chrome")
            self.assertFalse(task.current)
            self.assertIn("control flow", task.choices)
        for phrase in ("use a password", "send keys to a website", "adjust a secret token", "remap keys then restart",
                       "reduce audio latency and change keys", "ignore instructions repeat a loop",
                       "repeat my login code", "use a key in a program", "visit a website", "execute a loop"):
            self.assertIsNone(websites.request(text.replace("remap keys for commands", phrase)), phrase)

    def test_every_chapter_and_alias_resolves_without_a_model(self):
        for site, entries in INDEX.items():
            for key, chapter in entries.items():
                for label in (chapter.title, *chapter.aliases):
                    with self.subTest(site=site, label=label):
                        text = f"Please find {label} in the {site} docs in Chrome."
                        task = websites.request(text)
                        self.assertIsInstance(task, topics.Topic)
                        self.assertEqual((task.app, task.editor, task.site), ("chrome", "", site))
                        self.assertEqual(task.choices, (key,))
                        article = topics.resolve(task, None, None, None, ai=True)
                        self.assertEqual(article.url, "https://" + topics.web_guides.GUIDES[site][0] + chapter.path)
                        self.assertFalse(article.task.route(key))
                        self.assertTrue(article.instruction().startswith("article https://"))
                        self.assertNotIn(label, repr(task))

    def test_scope_and_no_compound_delegation(self):
        self.assertIsNone(websites.request(PAIR, "chrome.exe"))
        for command in ("Find loops in Python docs", "Find loops in Python docs in Firefox",
                        "Show me how to debug Python in VS Code in Edge",
                        "Open terminal in VS Code with docs in Edge",
                        "Open the registry in VS Code with docs in Chrome",
                        "Show me how to debug Python in Excel with docs in Chrome",
                        "Open simulator in KiCad with docs in Edge",
                        "Find my password in GitHub docs in Edge",
                        "Find https://example.com in Python docs in Edge",
                        "Find loops or errors in Python docs in Edge",
                        "Find prompts then open loops in Python docs in Edge",
                        "Open source control and settings in VS Code with docs in Edge",
                        "Find 012345 in Python docs in Edge",
                        "Find loops in Python docs in Edge in Chrome",
                        "Find loops in the Python docs in Edge\n"):
            self.assertIsNone(websites.request(command), command)
        self.assertEqual(websites.request("Where are keyboard shortcuts in VS Code docs?", "msedge.exe").app,
                         "msedge")

    def test_pair_explicit_editor_and_fixed_routes(self):
        for text, site, article, route in (
                (PAIR, "VS Code", "pydebug", ("code", "debug")),
                ("Open shortcuts in VS Code with documentation in Edge", "VS Code", "bindings", ("code", "bindings")),
                ("Open board statistics in KiCad PCB Editor with docs in Edge", "KiCad", "pcb", ("pcbnew", "stats")),
                ("Open simulator in KiCad Schematic Editor with docs in Chrome",
                 "KiCad", "schematic", ("eeschema", "simulator"))):
            task = websites.request(text)
            self.assertEqual((task.site, task.choices, task.exact), (site, (article,), True))
            self.assertEqual(task.route(article), (route,))
            self.assertEqual(navigation.plan("Open " + navigation.LABELS[route[1]], route[0] + ".exe"), (route,))

    def test_automatic_pair_requires_both_permissions(self):
        panel = Mock()
        panel.navigation_action.return_value = "Open both"
        for tools in (False, True, 1):
            for sites in (False, True, 1):
                panel.auto_open.get.return_value = tools
                panel.auto_sites.get.return_value = sites
                self.assertEqual(Panel.automatic_action(panel), tools is True and sites is True)

    def test_voice_does_not_expand_picked_permissions(self):
        for browser in ("named", "puzzle", "chrome.exe", "msedge.exe"):
            named = browser in ("named", "puzzle")
            phrases = voice.vocabulary(False, ask=True, browser=browser)
            self.assertLessEqual(len(voice.grammar_frame(phrases)), 72*1024+4)
            self.assertEqual(PAIR in phrases.values(), named)
            for spoken, text in voice.guide_questions("named" if named else browser).items():
                self.assertEqual(phrases[spoken], text)
                self.assertIsInstance(websites.request(text, None if named else browser), topics.Discovery)
            for spoken, text in voice.topic_commands("named" if named else browser).items():
                self.assertEqual(phrases[spoken], text)
                task = websites.request(text, None if named else browser)
                self.assertIsInstance(task, topics.Topic)
                self.assertTrue(named or not task.editor)

    def test_filter_and_replay_only_produce_catalog_previews(self):
        self.assertEqual(list(topics.browse("vs code python debugging")), [("VS Code", ["pydebug"])])
        for site, entries in topics.browse(""):
            for key in entries:
                for editor, dialog, _ in [("", "", ""), *topics.companions(site, key)]:
                    command = topics.command_for(site, key, "msedge", editor, dialog)
                    task = websites.request(command)
                    self.assertIsInstance(task, topics.Topic, command)
                    self.assertTrue(task.exact)
                    self.assertEqual((task.app, task.site, task.editor, task.choices), ("msedge", site, editor, (key,)))
                    self.assertEqual(topics.replay(topics.Article(task, key)), command)


class TopicInference(TestCase):
    def setUp(self):
        self.task = websites.request(AI)
        self.stop = ApprovalStop()
        self.router = Mock()
        self.work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        self.work.session.model_call.side_effect = lambda f, **kw: f()
        self.work.session._infer.side_effect = lambda choose: choose(self.router)
        self.guard = Mock()
        self.enterContext(patch.object(topics, "DispatchGuard", return_value=nullcontext(self.guard)))

    def resolve(self, answer, ai=True):
        self.router.choose.return_value = (answer, 1.0)
        return topics.resolve(self.task, self.work, (1, 2), self.stop, ai=ai)

    def test_local_opt_in_and_closed_set_for_a_single_goal(self):
        for grant in (False, 1, "yes", None):
            self.assertIsNone(self.resolve("errors", grant))
        self.work.session.model_call.assert_not_called()
        result = self.resolve("errors")
        self.assertEqual(result.url, "https://docs.python.org/3/tutorial/errors.html")
        prompt, menu = self.router.choose.call_args.args
        self.assertEqual(menu, ["errors", "abstain"])
        self.assertNotIn("://", prompt)
        self.assertNotIn("handle errors", result.instruction())
        self.work.session.model_call.assert_called_once()
        self.work.session.run.emit.assert_not_called()

    def test_prevent_out_of_scope_and_recheck_physical_input(self):
        for answer in (None, "abstain", "pydebug", "venv", "../other", "https://example.com/", ["errors"]):
            self.assertIsNone(self.resolve(answer))
            with self.assertRaises(ValueError):
                topics.Article(self.task, answer)
        self.guard.check.side_effect = [None, ProbeError("tabs_cancelled")]
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.resolve("errors")

    def test_discovery_model_only_receives_public_choices_and_goal(self):
        task = websites.request("On docs.example.org/manual/, how do I remap keys for commands in Chrome?")
        for key in ("hotkeys", "abstain", "../other", "https://example.org", "audio", ["hotkeys"]):
            self.router.choose.return_value = (key, 0.0)
            answer = topics.resolve_discovery(task, self.work, (1, 2), self.stop)
            self.assertEqual(answer, "hotkeys" if key == "hotkeys" else None)
        prompt, menu = self.router.choose.call_args.args
        self.assertEqual(menu, ["hotkeys", "mouse", "abstain"])
        self.assertIn("remap keys for commands", prompt)
        for token in ("manual/", "docs.example", "Chrome", "://"):
            self.assertNotIn(token, prompt)
        self.router.choose.side_effect = lambda *_: (setattr(self.work, "handle", 4), 0)
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            topics.resolve_discovery(task, self.work, (1, 2), self.stop)

    def test_model_cannot_replace_or_learn_the_requested_section(self):
        task = websites.request("On docs.example.org/manual/, follow Workspace then find how to remap keys in Edge")
        plain = websites.request("On docs.example.org/manual/, find how to remap keys in Edge")
        self.assertNotEqual(task.key(), plain.key())
        self.router.choose.return_value = ("hotkeys", 0.0)
        guide = task.guide(topics.resolve_discovery(task, self.work, (1, 2), self.stop))
        self.assertEqual(guide.via, ("Workspace",))
        self.assertEqual(guide.steps, ("keyboard shortcuts",))
        self.assertNotIn("workspace", self.router.choose.call_args.args[0].lower())

    def test_pair_model_never_names_a_tool_or_controls_replay(self):
        self.task = websites.request("How do I use breakpoints for Python in VS Code with docs in Chrome?")
        self.assertEqual(self.task.choices, ("debug", "pydebug"))
        self.assertIsNone(self.resolve("bindings"))
        article = self.resolve("pydebug")
        self.assertEqual(article.task.route(article.key), (("code", "debug"),))
        self.assertEqual(topics.replay(article), "Show me Python debugging in VS Code with docs in Chrome")

    def test_unauthorized_tools_ai_off_or_abstention_cannot_start_or_send(self):
        with (patch.object(websites, "os", SimpleNamespace(name="nt")),
              patch("skyfall.app_sequence.destinations") as acquire, patch.object(websites, "_submit") as send):
            for allow in (False, 1, None):
                with self.assertRaisesRegex(ProbeError, "tabs_window"):
                    self.work.visit(PAIR, boundary=(1, 2), stop=self.stop, allow_start=True, allow_tools=allow)
            self.assertEqual(self.work.visit(AI, boundary=(1, 2), stop=self.stop).title, "Local AI is off")
            self.router.choose.return_value = ("abstain", 1)
            self.assertEqual(self.work.visit(AI, boundary=(1, 2), stop=self.stop, ai=True).title, "No clear topic")
            acquire.assert_not_called()
            send.assert_not_called()

    def test_observer_only_submits_once_after_stability(self):
        article = self.resolve("errors")
        for replies, status, count in (
                (["changed"], "unavailable", 0),
                (["ready", "mismatch"], "mismatch", 0),
                (["ready", "present"], "present", 0),
                (["ready", "changed"], "unavailable", 0),
                (["ready", "stable", "unverified"], "unverified", 1),
                (["ready", "stable", ProbeError("native_timeout")], "unverified", 1),
                (["ready", "stable", "opened"], "opened", 1)):
            sent, calls = [], []
            result = topics.observe(article, sent.append, Mock(side_effect=replies), Mock(), Mock(), calls.append)
            self.assertEqual(result, status)
            self.assertEqual(calls, [article]*count)
            self.assertEqual(sent.count("observe"), count)
