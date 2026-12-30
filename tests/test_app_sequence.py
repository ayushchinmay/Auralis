"""No real desktop, program starts, or model calls in these tests."""
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch
from threading import Event

from skyfall.annotations import TaskBadge, pointer_batch, pointer_stream
from skyfall.audit import Run

from skyfall import app_choice, app_sequence, chrome_status, explorer, launch, named_window, websites
from skyfall.ask import Workspace, Review
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.voice import grammar_frame, vocabulary


class AppSequenceTests(TestCase):
    def test_complete_plans_and_scoped_substeps(self):
        parse = app_sequence.parse
        steps = parse("Open Chrome then open downloads then start VS Code then open Search then Problems")
        self.assertEqual([(s.app, s.explicit, s.routes()) for s in steps], [
            ("chrome", True, (("chrome", "downloads"),)),
            ("code", True, (("code", "find"), ("code", "problems")))])
        self.assertEqual([s.app for s in parse("Open Excel, Word, and PowerPoint")], ["excel", "winword", "powerpnt"])
        self.assertEqual([s.app for s in parse("Open Chrome and VS Code then open Search")], ["chrome", "code"])
        self.assertEqual([s.app for s in parse("Open Search then Problems in VS Code, then open privacy in Chrome")],
                         ["code", "chrome"])
        self.assertEqual([s.explicit for s in parse("Open Word then open the task manager in Chrome")], [True, False])
        self.assertEqual([s.app for s in parse("Open Word then Excel")], ["winword", "excel"])

    def test_unknown_duplicate_unsafe_or_modal_tails_abstain(self):
        for text in ("Open Chrome then run a terminal", "Open Chrome then open Word then save",
                     "Open Chrome and VS Code then enter my password", "Open Excel then open a file",
                     "Open Explorer in VS Code then delete downloads in Chrome",
                     "Open Chrome then show bookmarks bar then open Excel", "Open Excel and Excel",
                     "Open the task manager in Chrome then open VS Code",
                     "Open Keyboard Shortcuts in KiCad then open Word", "Open Word and Chrome\n",
                     "Open Chrome then open Notepad with notes.txt", "Open Chrome, Edge, Word, Excel, OneNote",
                     "Open Chrome then open VS Code then open Chrome", "Open Chrome",
                     "Open Word and start Edge --help", "Open Word then go to https://example.org",
                     "Open VS Code then open file explorer then open Word",
                     "Open Quick Open in VS Code then open Chrome", "Open Search then Problems", None):
            self.assertFalse(app_sequence.parse(text, ai=True), text)

    def test_voice_pairs_are_exact_and_never_leak_into_a_connected_window(self):
        words = vocabulary(False, ask=True, browser="named")
        self.assertLessEqual(len(grammar_frame(words)), 72*1024 + 4)
        for app, first in launch.CATALOG.items():
            for other, second in launch.CATALOG.items():
                if app == other:
                    continue
                phrase = f"open {first.spoken} and {second.spoken}"
                self.assertEqual([step.app for step in app_sequence.parse(words[phrase])], [app, other])
        self.assertEqual(words["open chrome and visual studio code"], "Open Chrome and VS Code")
        returns = [value for phrase, value in words.items() if "switch back to" in phrase]
        self.assertIn("Open Chrome and VS Code then switch back to Chrome", returns)
        for command in returns:
            self.assertTrue(app_sequence.parse(command, ai=True)[-1].returning)
            self.assertEqual(app_sequence.fixed_command(app_sequence.fixed_steps(command)), command)
        self.assertEqual([step.app for step in app_sequence.parse(
            words["open search in vs code and open task manager in chrome"])], ["code", "chrome"])
        self.assertNotIn("open chrome and vs code", vocabulary(False, ask=True, browser="chrome.exe"))
        panel = Mock()
        panel.app_steps.return_value = ()
        for action in ("Open apps", "Run tools"):
            panel.navigation_action.return_value = action
            for auto in (True, False):
                for startup in (True, False):
                    panel.auto_open.get.return_value = auto
                    panel.allow_start.get.return_value = startup
                    self.assertEqual(Panel.automatic_action(panel), auto and (startup or action == "Run tools"))

    def setUp(self):
        self.work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        self.stop = ApprovalStop()
        self.initial = (123, 10)
        self.focused = self.initial
        self.windows = {"chrome": (100, 20), "code": (101, 30)}
        self.leases = set()
        self.opened = []
        self.focus = []
        self.signed = []
        self.errors = {}
        self.checked = []
        self.tools = []
        self.spare = []

    @contextmanager
    def signed_image(self, app, desktop):
        self.signed.append(app)
        if app in self.errors and self.errors[app] == "launch_untrusted":
            raise ProbeError("launch_untrusted")
        self.leases.add(app)
        try:
            yield Path(app+".exe")
        finally:
            self.leases.remove(app)

    @contextmanager
    def select(self, app, stop, *, expected_path=None, preferences=False):
        if expected_path is not None:
            self.assertEqual(expected_path, Path(app+".exe"))
        if app in self.errors or app not in self.windows:
            raise ProbeError(self.errors.get(app, "named_missing"))
        pid, hwnd = self.windows[app]

        def verify(signal):
            self.assertIn(app, self.leases)
            if self.windows.get(app) != (pid, hwnd):
                raise ProbeError("named_changed")
            self.checked.append(app)

        def focus(guard, *, previous):
            guard.check()
            self.assertEqual(guard.boundary[1], 10 if not previous else previous[1])
            self.focus.append(app)
            self.focused = guard.boundary = (123, hwnd)

        yield pid, hwnd, verify, focus

    def guard(self, boundary, stop, **kwargs):
        def check():
            if stop.is_set() or self.focused != guard.boundary:
                raise ProbeError("tabs_cancelled")
        guard = SimpleNamespace(boundary=boundary, check=check)
        return nullcontext(guard)

    def start(self, app, desktop, path, boundary, stop, verify_source):
        verify_source()
        self.assertEqual(self.leases, {"chrome", "code"})
        self.assertEqual(boundary, self.focused)
        self.opened.append(app)
        self.windows[app] = (100 + len(self.opened), 40 + len(self.opened))
        return (*self.windows[app], 9)

    def navigate(self, prepared, pid, hwnd, verify, boundary, stop, focus, *, spare, confirm=True, request=None):
        self.assertFalse(confirm)
        with self.guard(boundary, stop) as guard:
            verify(stop)
            focus(guard)
            guard.check()
            self.tools.append(prepared[0])
            self.spare.append(spare)
        if chrome_status.report(request, prepared[0]):
            return Review("navigation", "ok", "Memory Saver Off", "opened",
                          switch_reading=getattr(self, "switch_sample", ()))
        detail = "Microphone Block" if app_sequence.navigation.device_report(request, prepared[0]) else ""
        return Review("navigation", "ok", detail, "opened",
                      permission_default=getattr(self, "default", "") if detail else "")

    def send(self, text, *, progress=None, ai=False, explicit=False, startup=False, observe=None, selection=None,
             workspace=False, automatic=False, reading="Measured visible tabs", conditional=False):
        with ExitStack() as stack:
            stack.enter_context(patch("skyfall.ask.os", SimpleNamespace(name="nt")))
            stack.enter_context(patch("skyfall.app_sequence.target.caller", return_value=nullcontext(Mock())))
            stack.enter_context(patch.object(named_window, "Desktop"))
            stack.enter_context(patch.object(named_window, "select", self.select))
            stack.enter_context(patch.object(launch, "executable", self.signed_image))
            stack.enter_context(patch.object(launch, "_start_checked", self.start))
            stack.enter_context(patch.object(app_sequence, "DispatchGuard", self.guard))
            stack.enter_context(patch("skyfall.goal_views.DispatchGuard", self.guard))
            stack.enter_context(patch("skyfall.interruption.DispatchGuard", self.guard))
            def read(run, pid, hwnd, app, boundary, stop, verify, *, metric, focus, open_routes=(), **options):
                if open_routes:
                    self.assertEqual(open_routes[-1], (app, "tasks"))
                    self.navigate((open_routes, False), pid, hwnd, verify, boundary, stop, focus,
                                  spare=0, confirm=False)
                return reading
            self.read_memory = stack.enter_context(patch.object(app_sequence.navigation, "tab_usage", side_effect=read))
            stack.enter_context(patch.object(self.work, "_navigate", self.navigate))
            stack.callback(lambda: self.assertFalse(self.leases))
            if observe is not None:
                stack.enter_context(patch.object(websites, "os", SimpleNamespace(name="nt")))
                stack.enter_context(patch.object(websites, "DispatchGuard", self.guard))
                stack.enter_context(patch.object(websites, "_observe", observe))
                return self.work.visit(text, boundary=self.initial, stop=self.stop, progress=progress,
                                       allow_start=startup, allow_tools=True, ai=ai)
            if conditional:
                return self.work.check_capacity(text, boundary=self.initial, stop=self.stop)
            return self.work.navigate_sequence(text, boundary=self.initial, stop=self.stop, progress=progress,
                                               ai=ai, allow_start=startup, explicit=explicit,
                                               workspace=workspace, automatic=automatic, selection=selection)

    def test_local_model_chooses_tools_across_live_apps_once(self):
        query = ("Where can I change the folder for downloads in a running app "
                 "then show me files with pending Git edits?")
        self.assertEqual(self.send(query).outcome, "abstain")
        session = self.work.session
        session.model_call.assert_not_called()
        router = Mock()
        router.choose_views.return_value = ("downloadprefs", "scm")
        session.model_call.side_effect = lambda compute, check: compute()
        session._infer.side_effect = lambda route: route(router)
        self.assertEqual(self.send(query, ai=True).outcome, "opened")
        self.assertEqual(self.tools, [(("chrome", "downloadprefs"),), (("code", "scm"),)])
        session.model_call.assert_called_once()
        prompt, menus = router.choose_views.call_args.args
        self.assertNotIn("Edge", prompt)
        self.assertEqual(menus, [("downloadprefs",), ("explorer", "find", "scm")])
        self.assertFalse(self.work.app_replay or self.opened)

    def test_unavailable_specific_tool_does_not_degrade_to_generic_folder(self):
        self.windows.pop("chrome")
        result = self.send("Where can I change the folder for downloads in a running app?", ai=True)
        self.assertEqual(result.title, "No matching window")
        self.work.session.model_call.assert_not_called()
        self.assertFalse(self.focus)

    def test_same_phrase_compares_views_from_two_running_apps(self):
        router = Mock()
        router.choose_views.return_value = ("search",)
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        result = self.send("Show me the search engine settings in a running app", ai=True)
        self.assertEqual(result.outcome, "opened")
        prompt, menus = router.choose_views.call_args.args
        self.assertIn("Chrome", prompt)
        self.assertIn("VS Code", prompt)
        self.assertEqual(menus, [("search", "codeprefs")])
        self.assertEqual(self.tools, [(("chrome", "search"),)])

    def test_inference_rejects_off_menu_results_before_exact_steps_run(self):
        query = "Open Downloads in my browser then show me files with pending Git edits"
        session = self.work.session
        session.model_call.side_effect = lambda compute, check: compute()
        for result in ((), ("abstain",), ("downloads",), ("bindings",), ("scm", "extra")):
            session._infer.return_value = result
            self.assertEqual(self.send(query, ai=True).outcome, "abstain")
        self.assertFalse(self.focus or self.tools or self.signed)

    def test_equivalent_browser_views_require_selection_before_inference(self):
        self.windows["msedge"] = (102, 40)
        query = "Where can I change the folder for downloads in my browser?"
        result = self.send(query, ai=True)
        self.assertEqual([choice.app for choice in result.app_options], ["chrome", "msedge"])
        self.work.session.model_call.assert_not_called()
        self.assertFalse(self.focus)

    def test_multiple_choices_preserve_each_selected_window_and_run_once(self):
        query = "Open Extensions in a running app then open Settings"
        first = self.send(query)
        self.assertEqual([s.app for s in first.app_options], ["chrome", "code"])
        second = self.send(query, selection=first.app_options[0])
        self.assertEqual([s.app for s in second.app_options], ["chrome", "code"])
        self.assertFalse(self.focus or self.opened or self.tools)
        result = self.send(query, selection=second.app_options[1])
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.tools, [(("chrome", "extensions"),), (("code", "codeprefs"),)])
        self.assertFalse(self.work.app_replay)

    def test_choice_rejects_new_request_or_changed_earlier_or_selected_window(self):
        query = "Open Downloads in my browser then open Extensions"
        choice = self.send(query).app_options[1]
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send("Open History in my browser then open Extensions", selection=choice)
        for app in ("chrome", "code"):
            with patch.dict(self.windows, {app: (105, 99)}):
                with self.assertRaisesRegex(ProbeError, "named_changed"):
                    self.send(query, selection=choice)
        self.windows.pop("code")
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send(query, selection=choice, startup=True)
        self.assertFalse(self.focus or self.opened or self.tools)

    def test_discover_running_tools_and_batch_adjacent_views(self):
        result = self.send("Open Extensions in my browser then open Explorer then open Problems", startup=True)
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.tools, [(("chrome", "extensions"),), (("code", "explorer"), ("code", "problems"))])
        self.assertEqual(self.signed, ["chrome", "code"])
        self.assertFalse(self.opened or self.work.app_replay)

    def test_discovery_declines_ambiguous_or_missing_later_tool_before_focus(self):
        for query in ("Open Downloads in my browser then open Extensions",
                      "Open Downloads in my browser then open Insert tab in my Office app"):
            result = self.send(query, startup=True)
            self.assertEqual(result.outcome, "abstain")
            self.assertFalse(self.focus or self.opened or self.tools)
            self.assertTrue(result.app_options)
            self.assertTrue(all(option.start == ("Office" in query) for option in result.app_options))

    def test_choose_each_missing_app_before_starting_either(self):
        self.windows.clear()
        query = "Open Downloads in my browser then open Problems"
        first = self.send(query, startup=True)
        self.assertEqual([item.app for item in first.app_options], ["chrome", "msedge"])
        second = self.send(query, selection=first.app_options[0])
        self.assertEqual([item.app for item in second.app_options], ["code"])
        self.assertFalse(self.focus or self.opened or self.tools)
        result = self.send(query, selection=second.app_options[0])
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.opened, ["chrome", "code"])
        self.assertEqual(self.tools, [(("chrome", "downloads"),), (("code", "problems"),)])
        self.assertFalse(self.work.app_replay)
        self.work.session.model_call.assert_not_called()

    def test_missing_app_choice_cannot_replace_a_window_or_change_request(self):
        self.windows.pop("code")
        query = "Open Downloads in my browser then open Problems"
        choice, = self.send(query).app_options
        self.assertTrue(choice.start)
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send(query.replace("Downloads", "Extensions"), selection=choice)
        with patch.dict(self.windows, {"code": (105, 32)}):
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                self.send(query, selection=choice)
        self.windows.pop("chrome")
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send(query, selection=choice, startup=True)
        self.assertFalse(self.focus or self.opened or self.tools)

    def test_discovery_rechecks_identity_and_does_not_replace_a_window(self):
        original = self.signed_image
        def changed(app, desktop):
            self.windows["code"] = (102, 40)
            return original(app, desktop)
        self.signed_image = changed
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send("Open Downloads in my browser then open Problems")
        self.assertFalse(self.focus or self.opened)

    def test_discover_respects_scope_and_does_not_claim_existing_requests(self):
        for text in ("Open Downloads", "Open Settings in Chrome", "Open Problems in my browser",
                     "Open Extensions in my browser then delete all files"):
            self.assertFalse(app_choice.plans(text))
        self.windows["excel"] = (103, 45)
        self.assertEqual(self.send("Open Insert tab in my Office app").outcome, "opened")
        self.assertEqual(self.tools, [(("excel", "tabinsert"),)])

    def test_choose_running_browser_before_any_effect(self):
        result = self.send("Open Downloads in Edge or Chrome then open Search in VS Code")
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.signed, ["msedge", "chrome", "code"])
        self.assertEqual(self.tools, [(("chrome", "downloads"),), (("code", "find"),)])
        self.assertFalse(self.opened or self.work.app_replay)

    def test_choice_prefers_first_and_never_retries_after_activation(self):
        self.windows["msedge"] = (102, 40)
        self.navigate = Mock(side_effect=ProbeError("named_missing"))
        try:
            result = self.send("Open Downloads in Chrome or Edge")
        except ProbeError as exc:
            self.assertEqual(str(exc), "named_missing")
        else:
            self.assertNotEqual(result.outcome, "opened")
        self.assertEqual(self.signed, ["chrome"])
        self.navigate.assert_called_once()

    def test_choice_stops_on_ambiguity_or_no_windows(self):
        self.errors["chrome"] = "named_ambiguous"
        with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
            self.send("Open Downloads in Chrome or Edge")
        self.assertEqual(self.signed, ["chrome"])
        self.errors["chrome"] = "named_missing"
        self.assertEqual(self.send("Open Downloads in Chrome or Edge").outcome, "abstain")
        self.assertFalse(self.focus or self.tools or self.opened)

    def test_choice_cancellation_before_fallback(self):
        def cancel(app, *args, **kwargs):
            self.stop.set()
            raise ProbeError("named_missing")
        self.select = cancel
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send("Open Downloads in Edge or Chrome")
        self.assertEqual(self.signed, ["msedge"])

    def test_choice_requires_equivalent_destinations(self):
        for text in ("Open Downloads in Chrome or Chrome", "Open Downloads in Chrome or Word",
                     "Open Downloads in Edge or Chrome or Edge", "Start Chrome or Edge"):
            self.assertFalse(app_choice.plans(text), text)

    def test_switch_conditions_use_one_explicit_read_and_keep_voice_scoped(self):
        for key, (_, name, aliases) in chrome_status.CHECKS.items():
            for phrase in (name, *aliases):
                first, second = app_sequence.parse(f"If the {phrase} in Chrome is enabled, open Search in VS Code")
                self.assertEqual(chrome_status.report(first.command, first.routes()), (key,))
                self.assertEqual(second.when, "on")
                self.assertIn("Only if the switch is On", second.describe(False))
        words = vocabulary(False, ask=True, browser="named")
        connected = vocabulary(False, ask=True, browser="chrome.exe")
        for command in chrome_status.CONDITIONAL_SPOKEN:
            self.assertIn(command, words.values())
            self.assertNotIn(command, connected.values())
            steps = app_sequence.parse(command)
            self.assertEqual(steps[1].when, "off")
            self.assertEqual(app_sequence.parse(app_sequence._conditional_command(steps)), steps)
            with self.assertRaises(ValueError):
                app_sequence.fixed_steps(command)
        for text in ("If Memory Saver is off, open Search in VS Code",
                     "If Memory Saver and Energy Saver are off in Chrome, open Search in VS Code",
                     "If Chrome's Memory Saver is off, change it to on",
                     "If Chrome's Memory Saver is off, open Search",
                     "If Memory Saver is off in Chrome, open Search in VS Code then open Chrome",
                     "Check Memory Saver in Chrome then if off open Search in VS Code else open Word"):
            self.assertFalse(app_sequence.parse(text, ai=True), text)

    def test_switch_replay_rechecks_before_starting_another_app(self):
        self.switch_sample = ("readmemory", "off")
        command = "If Chrome’s Memory Saver is disabled, open Search in VS Code"
        self.assertEqual(self.send(command, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"])
        repeat = self.work.app_replay
        self.assertEqual(repeat, "check memory saver in chrome then if off open search in vs code")
        self.focused = self.initial
        self.windows.pop("code")
        self.switch_sample = ("readmemory", "on")
        self.assertIn("Skipped", self.send(repeat, startup=True).detail)
        self.assertEqual(self.work.app_replay, repeat)
        self.assertEqual(self.focus, ["chrome", "code", "chrome"])
        self.assertFalse(self.opened)
        self.work.session.model_call.assert_not_called()

    def test_switch_gate_never_uses_display_text_or_a_neighboring_switch(self):
        for value in ((), None, ("readmemory", True), ("readmemory", "unknown"), ("readenergy", "off"),
                      ("readmemory", "off", "on"), ["readmemory", "off"]):
            self.focused = self.initial
            self.switch_sample = value
            reply = self.send("Check Memory Saver in Chrome then if it's off open Search in VS Code")
            self.assertEqual(reply.outcome, "uncertain")
            self.assertFalse(self.work.app_replay or reply.remaining)
        self.assertEqual(set(self.focus), {"chrome"})

    def test_switch_tab_question_keeps_one_window_and_rechecks_on_replay(self):
        self.switch_sample = ("readmemory", "off")
        command = "If Memory Saver is off in Chrome, show the top three Chrome tabs by memory"
        self.assertEqual(self.send(command).outcome, "opened")
        self.assertEqual(self.signed, ["chrome"])
        self.assertEqual(self.tools, [(("chrome", "performance"),), (("chrome", "tasks"),)])
        self.assertEqual(self.read_memory.call_args.kwargs["metric"], "topmemory")
        self.assertEqual(self.read_memory.call_args.kwargs["open_routes"], (("chrome", "tasks"),))
        self.assertIsNone(self.work.tab_context)
        self.assertIn("then if off", self.work.app_replay)
        self.focused = self.initial
        self.switch_sample = ("readmemory", "on")
        self.assertIn("Skipped", self.send(self.work.app_replay).detail)
        self.read_memory.assert_not_called()

    def test_switch_budget_and_input_guard_cover_both_steps(self):
        self.switch_sample = ("readmemory", "off")
        command = chrome_status.CONDITIONAL_SPOKEN[1]
        self.work.session.config["safety"]["max_batch"] = 6
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(command)
        self.assertFalse(self.focus)
        self.work.session.config["safety"]["max_batch"] = 8
        def interrupt(done, *_):
            if done:
                self.focused = (124, 99)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send(command, progress=interrupt)
        self.assertEqual(self.focus, ["chrome"])
        self.read_memory.assert_not_called()
        self.assertIsNone(self.work.app_replay)

    def test_inferred_switch_destination_is_manual_and_does_not_see_the_condition(self):
        router = Mock()
        router.choose.return_value = ("scm", False)
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        text = "Check Memory Saver in Chrome then if off show me files with pending Git edits in VS Code"
        self.assertEqual(self.send(text, ai=True, automatic=True).outcome, "abstain")
        self.work.session.model_call.assert_not_called()
        self.switch_sample = ("readmemory", "on")
        self.assertIn("Skipped", self.send(text, ai=True).detail)
        self.assertIsNone(self.work.app_replay)
        self.focused = self.initial
        self.switch_sample = ("readmemory", "off")
        self.assertEqual(self.send(text, ai=True).outcome, "opened")
        self.assertNotIn("memory", str(router.choose.call_args_list).lower())
        self.assertEqual(self.work.app_replay,
                         "check memory saver in chrome then if off open source control in vs code")

    def test_local_choice_keeps_read_preview_result_and_exact_replay(self):
        router = Mock()
        router.choose.return_value = ("scm", False)
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        self.default = "block"
        for devices in ("microphone", "camera and microphone"):
            self.focused = self.initial
            self.work.session.config["safety"]["max_batch"] = 9
            prefix = f"Check {devices} permissions in Chrome then "
            text = prefix + "show me files with pending Git edits in VS Code"
            steps = app_sequence.parse(text, ai=True)
            self.assertIn("default", steps[0].describe(False))
            result = self.send(text, ai=True)
            self.assertIn("Microphone Block", result.detail)
            self.assertEqual(self.work.app_replay, prefix + "Open Source Control in VS Code")
            self.assertNotIn("microphone", str(router.choose.call_args).lower())
        self.assertEqual(router.choose.call_count, 2)

    def test_skipped_inferred_view_never_becomes_an_approved_replay(self):
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.return_value = ("scm",)
        self.default = "ask"
        text = "Check microphone permissions in Chrome then if blocked show me files with pending Git edits in VS Code"
        self.assertIn("Skipped", self.send(text, ai=True).detail)
        self.assertEqual(self.focus, ["chrome"])
        self.assertIsNone(self.work.app_replay)

    def test_paired_read_must_fit_before_inference(self):
        text = "Check camera and microphone permissions in Chrome then show me files with pending Git edits in VS Code"
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text, ai=True)
        self.work.session.model_call.assert_not_called()
        self.assertFalse(self.focus or self.opened)

    def test_conditional_ai_is_manual_and_replay_is_fixed_but_resamples(self):
        router = Mock()
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        text = "Check microphone permissions in Chrome then if blocked show me files with pending Git edits in VS Code"
        self.assertFalse(app_sequence.parse(text))
        panel = Mock()
        panel.navigation_action.return_value = "Run tools"
        panel.app_steps.return_value = app_sequence.parse(text, ai=True)
        panel.auto_open.get.return_value = True
        self.assertFalse(Panel.automatic_action(panel))
        self.assertEqual(self.send(text, ai=True, automatic=True).outcome, "abstain")
        self.work.session.model_call.assert_not_called()
        for key in ("abstain", "micprefs", "terminal"):
            router.choose.return_value = (key, False)
            self.assertEqual(self.send(text, ai=True).outcome, "abstain")
            self.assertFalse(self.focus or self.opened or self.work.app_replay)
        router.choose.return_value = ("scm", False)
        self.default = "block"
        self.assertEqual(self.send(text, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"])
        self.assertNotIn("microphone", str(router.choose.call_args).lower())
        self.assertNotIn("block", str(router.choose.call_args).lower())
        self.assertEqual(self.work.app_replay,
                         "check microphone permissions in chrome then if blocked open source control in vs code")
        self.focused = self.initial
        self.default = "ask"
        self.assertIn("Skipped", self.send(self.work.app_replay).detail)
        self.assertEqual(self.focus, ["chrome", "code", "chrome"])
        self.assertEqual(router.choose.call_count, 4)

    def test_permission_gate_resamples_and_never_replays_a_bare_view(self):
        command = "Check microphone permissions in Chrome then if blocked open Search in VS Code"
        self.default = "block"
        self.assertEqual(self.send(command, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"])
        self.assertEqual(self.work.app_replay, command.lower())
        with self.assertRaises(ValueError):
            app_sequence.fixed_steps(self.work.app_replay)
        self.focused = self.initial
        self.default = "ask"
        self.windows.pop("code")
        answer = self.send(self.work.app_replay, startup=True)
        self.assertIn("Skipped", answer.detail)
        self.assertEqual(self.focus, ["chrome", "code", "chrome"])
        self.assertFalse(self.opened)
        self.assertEqual(self.work.app_replay, command.lower())
        self.work.session.model_call.assert_not_called()

    def test_content_voice_phrases_stay_conditional_and_use_fixed_views(self):
        from skyfall.voice import vocabulary
        named = vocabulary(False, ask=True, browser="named")
        for topic, key in (("javascript", "jsprefs"), ("images", "imageprefs"), ("popups", "popupprefs")):
            for condition, expected in (("allowed", "allow"), ("blocked", "block")):
                phrase = f"check {topic} in chrome then if {condition} open search in vs code"
                first, second = app_sequence.parse(named[phrase])
                self.assertEqual(first.routes(), (("chrome", key),))
                self.assertEqual(second.routes(), (("code", "find"),))
                self.assertEqual(second.when, expected)
                self.assertFalse(second.purposes)

    def test_content_ai_receives_only_the_second_view(self):
        router = Mock()
        router.choose.return_value = ("scm", False)
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        text = "Check images in Chrome then if allowed show me files with pending Git edits in VS Code"
        self.default = "allow"
        self.assertEqual(self.send(text, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"])
        router.choose.assert_called_once()
        self.assertNotIn("images", str(router.choose.call_args).lower())
        self.assertEqual(self.work.app_replay,
                         "check images permissions in chrome then if allowed open source control in vs code")

    def test_content_gate_checks_fresh_default_before_focus_or_launch(self):
        self.default = "allow"
        command = "Check JavaScript in Chrome then if allowed open Search in VS Code"
        self.assertEqual(self.send(command, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"])
        replay = self.work.app_replay
        self.assertEqual(replay, "check javascript permissions in chrome then if allowed open search in vs code")
        self.focused = self.initial
        self.windows.pop("code")
        self.default = "block"
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(replay, startup=True)
        self.work.session.config["safety"]["max_batch"] = 9
        self.assertIn("Skipped", self.send(replay, startup=True).detail)
        self.assertEqual(self.focus, ["chrome", "code", "chrome"])
        self.assertFalse(self.opened)
        self.work.session.model_call.assert_not_called()

    def test_content_gate_rejects_foreign_defaults_and_extra_actions(self):
        tail = " open Search in VS Code"
        for prefix in ("Check popups in Chrome then if set to ask", "Check microphone in Chrome then if allowed",
                       "Check images and JavaScript in Chrome then if allowed",
                       "Check images in Edge then if blocked", "Check images then if blocked",
                       "Check images then open Downloads in Chrome then if blocked"):
            self.assertFalse(app_sequence.parse(prefix + tail, ai=True), prefix)
        for topic in ("images", "pop ups", "pop-ups", "java script"):
            steps = app_sequence.parse(f"Check {topic} in Chrome then if blocked" + tail)
            self.assertEqual(steps[1].when, "block")
        self.default = "ask"
        result = self.send("Check pop-ups permissions in Chrome then if blocked" + tail)
        self.assertEqual(result.outcome, "uncertain")
        self.assertEqual(self.focus, ["chrome"])
        self.assertIsNone(self.work.app_replay)

    def test_permission_gate_requires_structured_read_even_when_text_says_block(self):
        command = "Check camera permissions in Chrome then if blocked open Search in VS Code"
        self.assertEqual(self.send(command).outcome, "uncertain")
        self.assertEqual(self.focus, ["chrome"])
        self.assertIsNone(self.work.app_replay)

    def test_permission_gate_rejects_a_substituted_page_before_focus(self):
        command = "Check microphone permissions in Chrome then if blocked open Search in VS Code"
        with patch.object(self.work, "_plan_navigation", return_value=((("chrome", "cameraprefs"),), False)):
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                self.send(command)
        self.assertFalse(self.focus or self.opened or self.work.app_replay)

    def test_permission_gate_is_a_whole_fixed_command(self):
        for device in ("camera", "microphone", "notification", "location"):
            prefix = f"Check {device} permissions in Chrome then if set to ask "
            steps = app_sequence.parse(prefix + "open Audio Devices in Audacity")
            self.assertEqual(steps[1].when, "ask")
            self.assertIn("Only if", steps[1].describe(False))
            for tail in ("open Chrome", "open Downloads in Chrome", "open Search in VS Code then Problems",
                         "open a terminal", "open notes.txt", "open VS Code", "open Search in VS Code and save"):
                self.assertFalse(app_sequence.parse(prefix + tail, ai=True), tail)

    def test_device_report_survives_sequence_and_replay_without_saving_the_answer(self):
        from skyfall.routines import from_command
        command = "Check microphone permissions in Chrome then Open Search in VS Code"
        result = self.send(command)
        self.assertIn("Microphone Block", result.detail)
        self.assertEqual(self.work.app_replay, command)
        routine = from_command("Sound setup", self.work.app_replay)
        self.assertEqual(routine.command(), command)
        self.assertIn("Read Microphone default", routine.describe())
        self.assertNotIn("Block", str(routine.steps))
        self.assertIn("Read the Microphone default", app_sequence.parse(command)[0].describe(False))
        self.focused = self.initial
        plain = self.send("Open microphone settings in Chrome then Open Search in VS Code")
        self.assertNotIn("Microphone Block", plain.detail)
        self.assertNotIn("Check", self.work.app_replay)
        self.work.session.model_call.assert_not_called()

    def test_pair_replay_reads_both_again_but_old_page_routes_only_navigate(self):
        from skyfall.navigation import plan, device_report
        from skyfall.routines import from_command
        command = "Check location and notification permissions in Chrome"
        routine = from_command("Site check", command)
        self.assertEqual(routine.steps, (("chrome", False, ("checklocation", "checknotification")),))
        samples = iter((("ask", "block"), ("block", "ask")))

        def read(*args, defaults, **kwargs):
            self.assertEqual(defaults, {})
            defaults["locationprefs"], defaults["notificationprefs"] = next(samples)
            return ["opened", "opened"]

        with patch("skyfall.navigation.navigate_many", side_effect=read):
            for expected in ("Location Ask  /  Notification Block", "Location Block  /  Notification Ask"):
                replay = routine.command()
                prepared = (plan(replay, "chrome.exe"), False)
                result = self.work._navigate(prepared, 100, 20, Mock(), self.initial, self.stop,
                                             request=replay, confirm=False)
                self.assertIn(expected, result.detail)
        old = app_sequence.fixed_command((("chrome", False, ("cameraprefs", "micprefs")),))
        self.assertFalse(device_report(old, plan(old, "chrome.exe")))

    def test_saved_check_samples_the_current_default_on_every_replay(self):
        from skyfall.routines import from_command
        from skyfall.navigation import plan
        routine = from_command("Sound check", "Read my microphone permissions in Chrome")
        samples = iter(("block", "ask"))

        def read(*args, defaults, **kwargs):
            self.assertEqual(defaults, {})
            defaults["micprefs"] = next(samples)
            return ["present"]

        with patch("skyfall.navigation.navigate_many", side_effect=read) as reader:
            for value in ("Block", "Ask"):
                command = routine.command()
                prepared = (plan(command, "chrome.exe"), False)
                result = self.work._navigate(prepared, 100, 20, Mock(), self.initial, self.stop,
                                             request=command, confirm=False)
                self.assertIn("Microphone " + value, result.detail)
                self.assertNotIn("Camera", result.detail)
            self.assertEqual(reader.call_count, 2)

    def test_site_permission_checks_replay_with_the_requested_page(self):
        from skyfall.routines import from_command
        for name in ("location", "notification"):
            command = f"Check {name} permissions in Chrome then Open Search in VS Code"
            routine = from_command("Browser check", command)
            self.assertEqual(routine.command(), command)
            self.assertIn(f"Read {name.capitalize()} default", routine.describe())
            self.assertIn("check" + name, routine.steps[0][2])
            with self.assertRaises(ValueError):
                app_sequence.fixed_command((("msedge", False, ("check" + name,)),))

    def test_device_routine_ids_have_no_authority_in_other_apps_or_mixed_pages(self):
        for app, keys in (("msedge", ("checkmic",)), ("code", ("checkcamera",)),
                          ("chrome", ("checkcamera", "downloads")), ("chrome", ("checkmic", "checkmic"))):
            with self.assertRaises(ValueError):
                app_sequence.fixed_command(((app, False, keys),))
        for text in ("Check camera permissions in Chrome", "Open Chrome then Check microphone permissions"):
            steps = app_sequence.fixed_steps(text)
            self.assertEqual(app_sequence.fixed_command(steps), text)

    def test_capacity_gate_rechecks_before_replay_and_never_launches_browser(self):
        from skyfall import system_status as status
        text = "If RAM usage is above 80%, check Chrome tab memory usage"
        low = status.Capacity("ram", 100, 10)
        with patch.object(status, "read", side_effect=[low, status.Capacity("ram", 100, 21), None, low]):
            result = self.send(text, conditional=True)
            self.assertEqual(result.outcome, "opened")
            self.assertIn("Measured visible tabs", result.detail)
            self.assertEqual(self.work.app_replay, text)
            self.assertFalse(self.work.tab_context or self.work.plan_memory.last)
            self.focused = self.initial
            self.assertEqual(self.send(self.work.app_replay, conditional=True).outcome, "skipped")
            self.assertIsNone(self.work.app_replay)
            self.assertEqual(self.send(text, conditional=True).outcome, "abstain")
            self.assertEqual(self.focus, ["chrome"])
            self.windows.clear()
            with self.assertRaisesRegex(ProbeError, "named_missing"):
                self.send(text, conditional=True)
        self.assertFalse(self.opened or self.work.app_replay)
        self.work.session.model_call.assert_not_called()

    def test_input_during_capacity_sample_stops_handoff(self):
        from skyfall import system_status as status
        def interrupt(kind):
            self.stop.set()
            return status.Capacity(kind, 100, 1)
        with patch.object(status, "read", interrupt), self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send("If RAM usage is above 80%, check Chrome tab memory usage", conditional=True)
        self.assertFalse(self.focus or self.opened or self.signed or self.work.app_replay)

    def test_cursor_badge_distinguishes_confirmed_unconfirmed_and_cancelled(self):
        badge = self.work.session.task_badge = Mock(spec=TaskBadge)
        text = 'Open Downloads in Chrome then find the newest PDF matching "Invoice" in Downloads'
        finish = Mock()
        for outcome, display in (("verified", "verified"), ("accepted", "check"),
                                 ("uncertain", "check"), ("changed", "stopped")):
            self.focused = self.initial
            badge.reset_mock()
            finish.return_value = outcome
            with patch.object(explorer, "reserve_last", return_value=nullcontext(finish)):
                self.send(text, explicit=True)
            self.assertEqual(badge.post.call_args_list, [
                call(123, 1, 2, "Chrome", "running"),
                call(123, 2, 2, "File Explorer", "running"),
                call(123, 2, 2, "File Explorer", display)])
        self.focused = self.initial
        badge.reset_mock()
        with self.assertRaises(ProbeError):
            self.send("Open Chrome and VS Code", progress=lambda i, *_: self.stop.set() if i else None)
        self.assertEqual(badge.post.call_args_list, [call(123, 1, 2, "Chrome", "running"),
                                                   call(123, 1, 2, "Chrome", "stopped")])

    def test_pointer_pipe_is_local_to_one_approval_and_stops_with_it(self):
        run, stop, child = Mock(spec=Run), ApprovalStop(), Mock()
        child.poll.return_value = None
        child.stdin.closed = False
        with (patch("skyfall.annotations.os", SimpleNamespace(name="nt")),
              patch("skyfall.interruption.StopSignal") as signals,
              patch("skyfall.annotations.compiled_helper", return_value=nullcontext("ink.exe")),
              patch("skyfall.annotations.helper_process", return_value=nullcontext((child, None))) as launch_ink):
            with pointer_batch(run, stop, 1):
                self.assertIsNone(pointer_stream(run, stop))
            with pointer_batch(run, stop, 3):
                with pointer_batch(run, stop, 2):
                    self.assertIs(pointer_stream(run, stop), child.stdin)
                    self.assertIsNone(pointer_stream(Mock(spec=Run), stop))
                    self.assertIsNone(pointer_stream(run, ApprovalStop()))
                launch_ink.assert_called_once()
                self.assertIs(pointer_stream(run, stop), child.stdin)
                stop.set()
                signals.return_value.set.assert_called_once()
                self.assertIsNone(pointer_stream(run, stop))
            signals.return_value.close.assert_called_once()
            stop.clear()
            self.assertFalse(stop.is_set())
            self.assertIsNone(pointer_stream(run, stop))

    def test_pointer_failure_does_not_retry_or_suppress_navigation_errors(self):
        run, stop = Mock(spec=Run), ApprovalStop()
        with (patch("skyfall.annotations.os", SimpleNamespace(name="nt")),
              patch("skyfall.annotations.compiled_helper", side_effect=ProbeError("native_failed"))):
            with self.assertRaisesRegex(ProbeError, "named_changed"), pointer_batch(run, stop, 2):
                self.assertIsNone(pointer_stream(run, stop))
                raise ProbeError("named_changed")

    def test_slow_badge_launch_drops_superseded_updates_and_rejects_private_text(self):
        badge = TaskBadge(None)
        started, release, sent = Event(), Event(), Event()
        badge.ink = Mock()
        badge.ink.open.side_effect = lambda: (started.set(), release.wait(3))
        badge.ink._send.side_effect = lambda command: sent.set()
        try:
            badge.post(11, 1, 2, "Personal file.pdf", "running")
            badge.post(11, 1, 2, "Chrome", "verified")
            badge.post(11, 1, 2, "Chrome", "free text")
            self.assertIsNone(badge.thread)
            badge.post(11, 1, 2, "Chrome", "running")
            self.assertTrue(started.wait(2))
            badge.post(11, 2, 2, "VS Code", "running")
            badge.post(11, 2, 2, "VS Code", "verified")
            release.set()
            self.assertTrue(sent.wait(2))
            badge.ink._send.assert_called_once_with("task 11 2 2 verified VS Code")
        finally:
            release.set()
            badge.close()
        badge.ink.close.assert_called_once()
        self.assertFalse(badge.thread.is_alive())

    def test_sampling_notice_only_names_the_counter_and_late_results_supersede_it(self):
        badge = TaskBadge(None)
        with patch.object(badge, "_queue") as queue:
            for tick, total, metric in ((False, 1, "cpu"), (11, 0, "cpu"), (11, 17, "memory"),
                                        (11, 2, "private tab"), (11, 2, None)):
                badge.sampling(tick, total, metric)
            queue.assert_not_called()
            for metric, label in (("cpu", "Reading tab CPU"), ("topcpu", "Reading tab CPU"),
                                  ("memory", "Reading tab RAM"), ("topmemory", "Reading tab RAM"),
                                  ("both", "CPU and RAM")):
                badge.sampling(11, 2, metric)
                queue.assert_called_with("task 11 2 2 running " + label, delay=.30)
        with patch.object(badge, "_start"):
            badge.sampling(11, 2, "cpu")
            badge.post(11, 2, 2, "Chrome", "stopped")
            self.assertEqual(badge.pending[1], "task 11 2 2 stopped Chrome")

    def test_file_scope_is_terminal_and_not_a_browser_setting_or_saved_routine(self):
        text = "Open Chrome then open Downloads then open my Downloads folder"
        steps = app_sequence.parse(text, ai=True)
        self.assertEqual([s.app for s in steps], ["chrome", "explorer"])
        self.assertEqual(steps[0].routes(), (("chrome", "downloads"),))
        self.assertEqual(steps[-1].file_goal, explorer.Goal("downloads"))
        self.assertIsNone(launch.request(text))
        with self.assertRaises(ValueError):
            app_sequence.fixed_steps(text)
        text = "Open Search in VS Code then open Downloads in Chrome then select BoardRev.pdf in Documents"
        steps = app_sequence.parse(text)
        self.assertEqual(steps[-1].file_goal.name, "BoardRev.pdf")
        self.assertNotIn("BoardRev", steps[-1].describe(True))
        self.assertNotIn("BoardRev", repr(steps))
        for invalid in ("Open Chrome then open my Downloads folder then open VS Code",
                        "Open Chrome then show me my latest screenshot then switch back to Chrome",
                        "Open Chrome then select My  Notes.pdf in Documents",
                        "Open Chrome then open my Downloads folder then show my latest screenshot",
                        "Open Task Manager in Chrome then select the newest PDF in Downloads",
                        "Open File Explorer then open my Downloads folder",
                        "Open Chrome then select Passwords.pdf in Documents",
                        "Open Word, Chrome, Paint, Excel then show me my latest screenshot",
                        "Open Chrome then select Draft.pdf in Documents then send it"):
            self.assertFalse(app_sequence.parse(invalid, ai=True), invalid)

    def test_named_workflows_can_finish_with_a_private_file_selection(self):
        words = vocabulary(False, ask=True, browser="named")
        text = words["open chrome to investigate missing downloads then find newest p d f in downloads"]
        browser, file = app_sequence.parse(text, ai=True)
        self.assertEqual(browser.routes(), (("chrome", "downloads"), ("chrome", "downloadprefs")))
        self.assertTrue(browser.explicit and not browser.workspace)
        self.assertEqual(file.file_goal.kind, "pdf")
        finish = Mock(return_value="verified")
        with patch.object(explorer, "reserve_last", return_value=nullcontext(finish)) as reserve:
            self.assertEqual(self.send(text, explicit=True, automatic=True).outcome, "abstain")
            reserve.assert_not_called()
            self.assertEqual(self.send(text, explicit=True, startup=True, automatic=True).outcome, "opened")
            self.assertEqual(self.tools, [browser.routes()])
            finish.assert_called_once()
            self.assertIsNone(self.work.app_replay)
            self.work.session.model_call.assert_not_called()
        with self.assertRaises(ValueError):
            app_sequence.fixed_steps(text)
        prefix = "Open VS Code to prepare for code review then open Chrome to check where downloads go"
        steps = app_sequence.parse(prefix+" then select BoardRev.pdf in Documents")
        self.assertEqual([s.app for s in steps], ["code", "chrome", "explorer"])
        self.assertEqual(steps[-1].file_goal.name, "BoardRev.pdf")
        for invalid in ("Help me prepare for code review", "Open Chrome to check tab CPU usage",
                        "Open Word to check page margins", "Open VS Code to inspect files with pending Git edits",
                        "Open Chrome to investigate missing downloads then submit", "Open VS Code to save my edits"):
            self.assertFalse(app_sequence.parse(invalid+" then select BoardRev.pdf in Documents", ai=True), invalid)

    def test_model_only_receives_app_clauses_and_cannot_pick_a_file(self):
        text = ("Open Chrome to see where my downloaded items land then start VS Code to inspect "
                "files with pending Git edits then select BoardRev.pdf in Documents")
        router = Mock()
        session = self.work.session
        session.model_call.side_effect = lambda fn, **kwargs: fn()
        session._infer.side_effect = lambda fn: fn(router)
        finish = Mock(return_value="verified")
        with patch.object(explorer, "reserve_last", return_value=nullcontext(finish)) as reserve:
            self.assertEqual(self.send(text, workspace=True).outcome, "abstain")
            self.assertEqual(self.send(text, workspace=True, ai=True, automatic=True, startup=True).outcome,
                             "abstain")
            session.config["safety"]["max_batch"] = 5
            with self.assertRaisesRegex(ProbeError, "sequence_limit"):
                self.send(text, workspace=True, ai=True)
            session.model_call.assert_not_called()
            session.config["safety"]["max_batch"] = 8
            for invalid in (("downloadprefs", "BoardRev.pdf"), ("tasks", "scm"), ("downloadprefs",)):
                router.choose_views.return_value = invalid
                self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "abstain")
            reserve.assert_not_called()
            self.assertFalse(self.focus)
            router.choose_views.reset_mock()
            router.choose_views.return_value = ("downloadprefs", "scm")
            result = self.send(text, workspace=True, ai=True)
            self.assertEqual(result.outcome, "opened")
            self.assertEqual(self.focus, ["chrome", "code"])
            router.choose_views.assert_called_once()
            self.assertNotIn("boardrev", str(router.choose_views.call_args).lower())
            self.assertNotIn("documents", str(router.choose_views.call_args).lower())
            self.assertEqual(reserve.call_args.args[0].name, "BoardRev.pdf")
            finish.assert_called_once()
            self.assertFalse(self.work.plan_memory.last or self.work.app_replay)
            self.assertNotIn("BoardRev", result.detail)

            self.focused = self.initial  # Return to Ask for a new manual request.
            changed = text.replace("BoardRev.pdf", "Next.pdf")
            session.model_call.reset_mock()
            self.assertEqual(self.send(changed, workspace=True, automatic=True, startup=True).outcome, "abstain")
            reserve.assert_called_once()
            self.assertEqual(self.send(changed, workspace=True).outcome, "opened")
            self.assertEqual(reserve.call_args.args[0].name, "Next.pdf")
            self.assertEqual(finish.call_count, 2)
            self.assertFalse(self.work.plan_memory.last or self.work.plan_memory.enabled or self.work.app_replay)
            self.assertEqual(set(self.work.plan_memory._routes.values()), {"downloadprefs", "scm"})
            self.assertTrue(all(type(key) is bytes and len(key) == 32 for key in self.work.plan_memory._routes))
            self.focused = self.initial
            finish.return_value = "changed"
            self.assertEqual(self.send(text, workspace=True).outcome, "changed")
            self.assertFalse(self.work.plan_memory._routes)
            self.assertEqual(self.send(changed, workspace=True).outcome, "abstain")
            session.model_call.assert_not_called()

    def test_file_preflight_budget_permissions_and_no_private_replay(self):
        text = 'Open Downloads in Chrome then find the newest PDF matching "Invoice" in Downloads'
        finish = Mock(return_value="verified")
        with patch.object(explorer, "reserve_last", return_value=nullcontext(finish)) as reserve:
            self.assertEqual(self.send(text, explicit=True, automatic=True).outcome, "abstain")
            self.work.session.config["safety"]["max_batch"] = 2
            with self.assertRaisesRegex(ProbeError, "sequence_limit"):
                self.send(text, explicit=True)
            reserve.assert_not_called()
            self.assertFalse(self.focus)
            self.work.session.config["safety"]["max_batch"] = 3
            reserve.side_effect = ProbeError("ambiguous")
            self.assertEqual(self.send(text, explicit=True).outcome, "ambiguous")
            self.assertFalse(self.focus)
            reserve.side_effect = None
            reply = self.send(text, ai=True, explicit=True)
            self.assertEqual(reply.outcome, "opened")
            self.assertEqual(self.focus, ["chrome"])
            self.assertEqual(finish.call_args.args[1], (123, 20))
            self.assertEqual(finish.call_args.args[2][:2], self.windows["chrome"])
            self.assertEqual(reserve.call_args.args[0].fragment, "Invoice")
            self.assertNotIn("Invoice", reply.detail)
            self.assertIsNone(self.work.app_replay)
            self.work.session.model_call.assert_not_called()
            self.focused = self.initial
            finish.return_value = "accepted"
            self.assertEqual(self.send(text, explicit=True).outcome, "accepted")
            self.assertIsNone(self.work.app_replay)

    def test_file_handoff_rechecks_source_and_shell_before_sending(self):
        text = "Open Chrome then show me my latest screenshot"
        send = Mock(return_value="verified")
        with (patch.object(explorer, "reserve", return_value=nullcontext(send)),
              patch.object(explorer, "DispatchGuard", self.guard),
              patch.object(launch, "_shell_pid", side_effect=(500, 501, 502))):
            self.assertNotEqual(self.send(text, explicit=True).outcome, "opened")
            send.assert_not_called()
            self.focused = self.initial

            def replace(index, count, title):
                if title == "File Explorer":
                    self.windows["chrome"] = (101, 42)
            self.assertNotEqual(self.send(text, explicit=True, progress=replace).outcome, "opened")
            send.assert_not_called()

    def test_return_reuses_lease_and_does_not_repeat_an_action_or_launch(self):
        self.windows.clear()
        text = "Open Chrome then open Downloads then open VS Code then switch back to Chrome"
        result = self.send(text, explicit=True)
        self.assertEqual(result.title, "Verified 2 apps")
        self.assertIn("Returned to Chrome", result.detail)
        self.assertEqual(self.signed, ["chrome", "code"])
        self.assertEqual(self.opened, self.signed)
        self.assertEqual(self.focus, ["chrome", "code", "chrome"])
        self.assertEqual(self.tools, [(("chrome", "downloads"),)])
        self.assertEqual(app_sequence.fixed_steps(self.work.app_replay), app_sequence.fixed_steps(text))
        self.work.session.model_call.assert_not_called()

    def test_return_view_reserves_focus_and_navigation_and_replays(self):
        text = "Open Search in VS Code then open Extensions in Chrome then switch back to VS Code and open Source Control"
        self.work.session.config["safety"]["max_batch"] = 5
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text)
        self.assertFalse(self.focus or self.tools)
        self.work.session.config["safety"]["max_batch"] = 8
        result = self.send(text)
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.signed, ["code", "chrome"])
        self.assertEqual(self.focus, ["code", "chrome", "code"])
        self.assertEqual(self.tools, [(("code", "find"),), (("chrome", "extensions"),), (("code", "scm"),)])
        self.assertEqual(self.spare, [2, 0, 0])
        self.assertEqual(self.work.tool_context.views, ("find", "scm"))
        self.assertEqual(app_sequence.fixed_steps(self.work.app_replay), app_sequence.fixed_steps(text))
        self.work.session.model_call.assert_not_called()

    def test_return_view_never_launches_a_replacement(self):
        def replace(done, total, label):
            if done == 2:
                self.windows["chrome"] = (777, 999)
        text = "Open Chrome and VS Code then switch back to Chrome and open Downloads"
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send(text, progress=replace, startup=True)
        self.assertFalse(self.tools or self.opened or self.work.app_replay)

    def test_return_view_requires_a_single_explicit_nonmodal_destination(self):
        for view in ("Task Manager", "Settings then open Downloads", "a terminal", "Extensions in Edge",
                     "History then clear history", "the files changed with Git", "Passwords"):
            text = "Open Chrome and VS Code then switch back to Chrome and open " + view
            self.assertFalse(app_sequence.parse(text, ai=True), view)

    def test_refuse_replaced_return_window_even_with_start_permission(self):
        def replace(done, total, label):
            if done == 2:
                self.windows["chrome"] = (777, 999)
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send("Open Chrome and VS Code then switch back to Chrome", progress=replace, startup=True)
        self.assertEqual(self.focus, ["chrome", "code"])
        self.assertFalse(self.opened or self.work.app_replay)

    def test_return_requires_budget_and_uninterrupted_focus(self):
        text = "Open Chrome and VS Code then switch back to Chrome"
        self.work.session.config["safety"]["max_batch"] = 2
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text)
        self.assertFalse(self.focus)
        self.work.session.config["safety"]["max_batch"] = 3
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send(text, progress=lambda done, *_: self.stop.set() if done == 2 else None)
        self.assertEqual(self.focus, ["chrome", "code"])
        self.assertIsNone(self.work.app_replay)

    def test_return_is_terminal_and_can_only_focus_a_previous_app(self):
        for text in ("Open Chrome and VS Code then switch back to VS Code",
                     "Open Chrome and VS Code then switch back to Word",
                     "Open Chrome then switch back to Chrome",
                     "Open VS Code then open Task Manager in Chrome then switch back to VS Code",
                     "Open Word and Excel then switch back to Word then save",
                     "Open Word and Excel then switch back to Word then switch back to Excel"):
            self.assertFalse(app_sequence.parse(text, ai=True), text)

    def test_existing_task_manager_requires_verified_pair_and_signed_path(self):
        self.errors["chrome"] = "named_ambiguous"
        with patch.object(named_window, "select_browser_pair", side_effect=ProbeError("named_ambiguous")) as pair:
            with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                self.send("Which Chrome tab uses the most CPU?", workspace=True, startup=True)
            pair.assert_called_once_with("chrome", self.initial, self.stop, self.work.session.run,
                                         (("chrome", "tasks"),), expected_path=Path("chrome.exe"), manager=(),
                                         defer_read=True)
            pair.reset_mock()
            with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                self.send("Open Chrome to investigate high memory usage", workspace=True, startup=True)
            pair.assert_not_called()
        self.assertFalse(self.focus or self.opened or self.tools)

    def test_new_question_records_the_proven_manager_instead_of_the_first_window(self):
        self.errors["chrome"] = "named_ambiguous"
        pair = named_window.PendingTabRead(100, 15, Mock(), 22)
        reading = app_sequence.navigation.TabReading(2, 200, 1234, 1, False, "cpu", manager=22)
        with patch.object(named_window, "select_browser_pair", return_value=nullcontext(pair)):
            answer = self.send("Which Chrome tab uses the most CPU?", workspace=True, reading=reading)
        self.assertEqual(answer.outcome, "opened")
        options = self.read_memory.call_args.kwargs
        self.assertIsNone(options["focus"])
        self.assertEqual((options["other"], options["discover"], options["open_routes"]), (22, True, ()))
        self.assertEqual(self.work.tab_context.handle, 22)
        self.assertFalse(self.focus or self.opened or self.tools)

    def test_classified_task_manager_reads_without_a_second_menu_request(self):
        self.errors["chrome"] = "named_ambiguous"
        for reading, status in (("Measured", "opened"), (None, "uncertain")):
            window = named_window.TaskManagerWindow(100, 22, Mock(), Mock())
            with patch.object(named_window, "select_browser_pair", return_value=nullcontext(window)):
                answer = self.send("Which Chrome tabs use the most CPU and memory?", workspace=True, reading=reading)
            self.assertEqual(answer.outcome, status)
            self.assertEqual(self.read_memory.call_count, 1)
            self.assertEqual(self.read_memory.call_args.args[1:4], (100, 22, "chrome"))
            self.assertIs(self.read_memory.call_args.kwargs["focus"].func, window.focus)
            self.assertFalse(self.tools or self.opened)

    def test_final_ranking_followup_never_relaunches_the_preceding_editor(self):
        from skyfall import workspace_plan
        text = "Open VS Code to check Git changes then open Chrome to rank top three tabs by RAM"
        reading = app_sequence.navigation.TabReading(2, 2048, 1234, 1, False, "memory", manager=22, ranking=())
        result = self.send(text, workspace=True, automatic=True, startup=True, reading=reading)
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.read_memory.call_args.kwargs["metric"], "topmemory")
        step, = workspace_plan.follow_steps(self.work, "Show the top three by CPU")
        self.assertEqual((step.manager, step.app, step.tab_metric), ((100, 22), "chrome", "topcpu"))
        self.assertFalse(step.explicit)
        self.focused = self.initial
        self.errors["chrome"] = "named_missing"
        self.signed.clear()
        with self.assertRaisesRegex(ProbeError, "named_missing"):
            self.send("Show the top three by CPU", workspace=True, automatic=True, startup=True)
        self.assertEqual(self.signed, ["chrome"])
        self.assertFalse(self.opened or self.work.tab_context)
        self.read_memory.assert_not_called()

    def test_metric_followups_pin_manager_without_startup_or_model(self):
        from skyfall import workspace_plan
        from dataclasses import replace
        self.errors["chrome"] = "named_ambiguous"
        window = named_window.TaskManagerWindow(100, 22, Mock(), Mock())
        reading = app_sequence.navigation.TabReading(2, 200, 1234, 1, False, "cpu", manager=22)
        with patch.object(named_window, "select_browser_pair", return_value=nullcontext(window)):
            for text, metric in (("Which Chrome tab uses the most CPU?", "cpu"),
                                 ("What about memory?", "memory"), ("Check again", "memory"),
                                 ("What about CPU?", "cpu")):
                sample = replace(reading, metric=metric)
                answer = self.send(text, workspace=True, automatic=True, startup=not text.startswith("Which"),
                                   reading=sample)
                self.assertEqual(answer.outcome, "opened")
                self.assertEqual(self.read_memory.call_args.kwargs["metric"], metric)
                replay = workspace_plan.parse(self.work.app_replay)
                self.assertEqual((replay[0].app, replay[0].tab_metric, replay[0].explicit), ("chrome", metric, False))
                self.assertFalse(self.tools or self.opened)
            step, = workspace_plan.follow_steps(self.work, "Check both again")
            self.assertEqual((step.manager, step.tab_metric), ((100, 22), "both"))
            rank, = workspace_plan.follow_steps(self.work, "Show the top three")
            self.assertEqual((rank.manager, rank.tab_metric), ((100, 22), "topcpu"))
            self.work.tab_context = replace(self.work.tab_context, metric="both")
            self.assertFalse(workspace_plan.follow_steps(self.work, "Show the top three"))
            specific, = workspace_plan.follow_steps(self.work, "Show the top three by memory")
            self.assertEqual(specific.tab_metric, "topmemory")
            for invalid in ("check again then open Edge", "What about memory in Edge?", "Check again and close"):
                self.assertFalse(workspace_plan.follow_steps(self.work, invalid))
            self.work.tab_context = replace(self.work.tab_context, created=self.work.tab_context.created - 121)
            self.assertFalse(workspace_plan.follow_steps(self.work, "What about memory?"))
        self.work.session.model_call.assert_not_called()

    def test_followup_refuses_replaced_window_or_missing_browser_even_with_startup(self):
        from skyfall.workspace_plan import TabContext
        for replacement in ((100, 23), (102, 22), None):
            self.work.app_replay = "Which Chrome tab uses the most CPU?"
            self.work.tab_context = TabContext("chrome", "cpu", 100, 22, self.work.app_replay)
            self.errors["chrome"] = "named_ambiguous" if replacement else "named_missing"
            window = named_window.TaskManagerWindow(*replacement, Mock(), Mock()) if replacement else None
            with patch.object(named_window, "select_browser_pair", return_value=nullcontext(window)):
                with self.assertRaisesRegex(ProbeError, "named_changed|named_missing"):
                    self.send("Check again", workspace=True, automatic=True, startup=True)
            self.assertFalse(self.focus or self.tools or self.opened or self.work.tab_context)
            self.read_memory.assert_not_called()

    def test_inferred_tab_question_reuses_route_but_resamples_usage(self):
        text = "Help me inspect which tabs are hogging RAM in Chrome"
        self.work.session.model_call.return_value = ("tasks",)
        self.assertEqual(self.send(text, workspace=True, ai=True, automatic=True).outcome, "abstain")
        self.assertFalse(self.focus)
        self.work.session.model_call.assert_not_called()
        for i in range(2):
            self.focused = self.initial
            result = self.send(text, workspace=True, ai=i == 0, reading=f"Reading {i}")
            self.assertEqual(result.outcome, "opened")
            self.assertIn(f"Reading {i}", result.detail)
            self.assertEqual(self.read_memory.call_args.kwargs["metric"], "memory")
            self.assertEqual(self.work.app_replay, "Which Chrome tab uses the most memory?")
        self.work.session.model_call.assert_called_once()
        self.focused = self.initial
        self.assertEqual(self.send(text, workspace=True, reading=None).outcome, "uncertain")
        self.assertFalse(self.work.app_replay)
        self.assertEqual(self.send(text, workspace=True).outcome, "abstain")

    def test_inferred_usage_at_end_of_editor_workflow(self):
        text = "Help me review Git changes and inspect which tabs are hogging CPU in Chrome"
        self.work.session.model_call.return_value = ("performance",)
        self.assertEqual(self.send(text, ai=True, workspace=True).outcome, "abstain")
        self.read_memory.assert_not_called()
        self.assertFalse(self.focus)
        self.work.session.model_call.return_value = ("tasks",)
        for i in range(2):
            self.focused = self.initial
            result = self.send(text, ai=not i, workspace=True, reading=f"CPU sample {i}")
            self.assertEqual(result.outcome, "opened")
            self.assertEqual(self.focus[-2:], ["code", "chrome"])
            self.assertIn(f"CPU sample {i}", result.detail)
            self.assertEqual(self.read_memory.call_args.kwargs["metric"], "cpu")
        replay = self.work.app_replay
        self.assertTrue(replay.endswith("then compare visible tab CPU"))
        self.focused = self.initial
        result = self.send(replay, ai=False, workspace=True, reading="CPU sample 2")
        self.assertEqual(result.outcome, "opened")
        self.assertIn("CPU sample 2", result.detail)
        self.read_memory.assert_called_once()
        self.assertEqual(self.work.session.model_call.call_count, 2)

    def test_compare_memory_only_for_specific_requests(self):
        answer = self.send("Which Chrome tab uses the most memory?", workspace=True)
        self.assertIn("Measured visible tabs", answer.detail)
        self.read_memory.assert_called_once()

    def test_verified_tab_answer_reaches_cursor_without_pid_or_window_text(self):
        badge = self.work.session.task_badge = TaskBadge(None)
        sent = Event()
        badge.ink = Mock()
        badge.ink._send.side_effect = lambda command: sent.set() if " memory " in command else None
        try:
            reading = app_sequence.navigation.usage_summary(b"1,987,23 4,32768,42")
            answer = self.send("Which Chrome tab uses the most memory?", workspace=True, reading=reading)
            self.assertIn("PID 42", answer.detail)
            self.assertTrue(sent.wait(2))
            self.assertEqual(badge.ink._send.call_args, call("task 123 1 1 memory 4 32768 2 0"))
        finally:
            badge.close()

    def test_badge_refuses_untrusted_or_unverified_readings(self):
        badge = TaskBadge(None)
        value = app_sequence.navigation.TabReading
        badge.post(11, 1, 1, "Chrome", "verified", reading=value(1, "secret", 42, 1, False))
        badge.post(11, 1, 1, "Chrome", "check", reading=value(1, 256, 42, 1, False))
        self.assertIsNone(badge.thread)

    def test_combined_tab_question_reads_once_and_keeps_both_winners(self):
        summary = app_sequence.navigation.usage_summary
        reading = summary(b"1,-,65536,24 2,378,8192,42 5,378,512,89", "both")
        badge = self.work.session.task_badge = TaskBadge(None)
        sent = Event()
        badge.ink = Mock()
        badge.ink._send.side_effect = lambda command: sent.set() if " both " in command else None
        try:
            answer = self.send("Which Chrome tabs use the most CPU and memory?", workspace=True, reading=reading)
            self.assertEqual(self.read_memory.call_count, 1)
            self.assertEqual(self.read_memory.call_args.kwargs["metric"], "both")
            self.assertIn("Tied for highest of 2 readings (1 unavailable)", answer.detail)
            self.assertIn("37.8% CPU", answer.detail)
            self.assertIn("64.0 MiB", answer.detail)
            self.assertIn("PID 42", answer.detail)
            self.assertIn("PID 24", answer.detail)
            self.assertTrue(sent.wait(2))
            self.assertEqual(badge.ink._send.call_args, call("task 123 1 1 both 2 378 2 1 1 1 65536 3 0"))
        finally:
            badge.close()
        for data in (b"1,-,1,23", b"1,1,2", b"1,1,0,23", b"1,1,2,23 1,2,3,24", b"1,1,2,3 title"):
            self.assertIsNone(summary(data, "both"))

    def test_cpu_question_uses_visible_counters_only(self):
        reading = app_sequence.navigation.usage_summary(b"1,-,24 2,0,42 5,378,89", "cpu")
        badge = self.work.session.task_badge = TaskBadge(None)
        sent = Event()
        badge.ink = Mock()
        badge.ink._send.side_effect = lambda command: sent.set() if " cpu " in command else None
        try:
            answer = self.send("Which Chrome tab uses the most CPU?", workspace=True, reading=reading)
            self.assertEqual(self.read_memory.call_args.kwargs["metric"], "cpu")
            self.assertIn("Highest of 2 readings (1 unavailable)", answer.detail)
            self.assertIn("37.8% CPU", answer.detail)
            self.assertIn("PID 89", answer.detail)
            self.assertTrue(sent.wait(2))
            self.assertEqual(badge.ink._send.call_args, call("task 123 1 1 cpu 5 378 2 0 1"))
        finally:
            badge.close()

    def test_ranked_readings_validate_all_rows_and_keep_ties_in_table_order(self):
        summary = app_sequence.navigation.usage_summary
        data = b"1,-,23 2,10,24 3,115,25 4,115,26 7,0,28 9,67,29"
        reading = summary(data, "topcpu")
        self.assertEqual((reading.row, reading.tied, reading.count, reading.missing), (3, True, 5, 1))
        self.assertEqual(reading.ranking, ((4, 115, 26), (9, 67, 29)))
        self.assertEqual(TaskBadge._fields(reading), ("cpu", "3 115 5 1 1"))
        self.assertIn("Top 3 of 5 visible tab readings (1 unavailable)", str(reading))
        self.assertEqual(str(reading).count("PID"), 3)
        self.assertNotIn("PID 24", str(reading))
        self.assertIsNone(summary(data + b" 10,1,0", "topcpu"))
        self.assertIsNone(summary(data, "topmemory"))
        self.assertIsNone(summary(b"1,-,42", "topcpu"))
        few = summary(b"1,2048,4 3,4096,5", "topmemory")
        self.assertEqual((few.row, few.ranking), (3, ((1, 2048, 4),)))
        self.assertIn("4.0 MiB", str(few))

    def test_cpu_summary_refuses_bad_rows_and_distinguishes_zero_and_missing(self):
        summary = app_sequence.navigation.usage_summary
        for data in (b"1,-,3 2,-,5", b"2,10,3 2,0,4", b"1,-,3 1,0,4", b"1,1.2,3",
                     b"1,NaN,34", b"1,100000,4", b"1,0,0", b"1,11,4 private"):
            self.assertIsNone(summary(data, "cpu"))
        self.assertIn("Only numeric reading", str(summary(b"1,-,3 2,0,5", "cpu")))
        self.assertIn("0.0% CPU", str(summary(b"1,0,3", "cpu")))
        self.assertIn("Tied", str(summary(b"1,23,3 3,23,6", "cpu")))
        self.assertIsNone(summary(b"1,-,3 2,110,5", "memory"))

    def test_slow_browser_does_not_request_tab_memory(self):
        self.send("Help me investigate slow browsing in Chrome", workspace=True)
        self.read_memory.assert_not_called()

    def test_missing_measurement_does_not_claim_success(self):
        answer = self.send("Which tab is using the most RAM in Chrome?", workspace=True, reading=None)
        self.assertEqual(answer.outcome, "uncertain")
        self.assertIsNone(self.work.app_replay)

    def test_memory_report_never_echoes_untrusted_input(self):
        summary = app_sequence.navigation.usage_summary
        self.assertEqual(str(summary(b"1,987,23 4,32768,42")),
                         "Highest of 2 visible tabs · row 4 · 32.0 MiB · PID 42")
        self.assertIn("Tied", str(summary(b"1,987,23 4,987,42")))
        self.assertIn("Only visible tab", str(summary(b"5,300,78")))
        for data in (b"", b"1,512,3 1,300,4", b"2,-,3", b"1,512,3 Tab: secret", b"2,200,0"):
            self.assertIsNone(summary(data))

    def test_expanded_goals_reserve_each_view_and_both_launches(self):
        self.windows.clear()
        text = "Open VS Code to prepare for a code review then open Chrome to find memory hungry tabs"
        self.work.session.config["safety"]["max_batch"] = 7
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text, workspace=True, automatic=True, startup=True)
        self.assertFalse(self.focus or self.opened or self.tools)
        self.work.session.config["safety"]["max_batch"] = 8
        self.assertEqual(self.send(text, workspace=True, automatic=True, startup=True).outcome, "opened")
        self.assertEqual(self.opened, ["code", "chrome"])
        from skyfall import workspace_plan
        self.assertEqual(workspace_plan.parse(self.work.app_replay), workspace_plan.parse(text))
        self.assertTrue(self.work.app_replay.endswith("then compare visible tab memory"))
        self.work.session.model_call.assert_not_called()

    def test_fixed_workflow_plus_inferred_goal_only_sends_the_unfamiliar_part(self):
        text = "Help me prepare for a code review and see where my downloaded items land in Chrome"
        router = Mock()
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        self.assertEqual(self.send(text, workspace=True, ai=True, automatic=True).outcome, "abstain")
        self.work.session.model_call.assert_not_called()
        router.choose.return_value = ("downloadprefs", False)
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        self.assertEqual(self.tools, [(("code", "scm"), ("code", "problems")), (("chrome", "downloadprefs"),)])
        self.assertEqual(router.choose.call_count, 1)
        self.assertNotIn("code review", str(router.choose.call_args))
        self.focused = self.initial
        self.assertEqual(self.send(text, workspace=True).outcome, "opened")
        self.assertEqual(router.choose.call_count, 1)

    def test_explicit_outcomes_cold_start_and_replay(self):
        text = "Open Chrome to see where downloads go then open VS Code to review Git changes"
        self.windows.clear()
        self.assertEqual(self.send(text, workspace=True, automatic=True).outcome, "abstain")
        self.assertFalse(self.signed or self.opened)
        result = self.send(text, workspace=True, automatic=True, startup=True)
        self.assertEqual(result.outcome, "opened")
        self.assertEqual(self.opened, ["chrome", "code"])
        self.assertEqual(self.tools, [(("chrome", "downloadprefs"),), (("code", "scm"),)])
        self.assertEqual(app_sequence.fixed_steps(self.work.app_replay),
                         (("chrome", True, ("downloadprefs",)), ("code", True, ("scm",))))
        self.work.session.model_call.assert_not_called()

    def test_explicit_outcomes_require_review_for_model_and_reject_bad_answers(self):
        text = "Open Chrome to see where my downloaded items land then start VS Code to inspect files with pending Git edits"
        self.windows.clear()
        router = Mock()
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        self.assertEqual(self.send(text, workspace=True, automatic=True, ai=True, startup=True).outcome, "abstain")
        self.work.session.model_call.assert_not_called()
        router.choose_views.return_value = ("downloadprefs", "tasks")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "abstain")
        self.assertFalse(self.signed or self.opened)
        router.choose_views.return_value = ("downloadprefs", "scm")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        self.assertEqual(self.opened, ["chrome", "code"])

    def test_startup_plan_checks_full_cost_and_interrupt_before_second_launch(self):
        text = "Open Chrome to see where downloads go then open VS Code to review Git changes"
        self.windows.clear()
        self.work.session.config["safety"]["max_batch"] = 6
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text, workspace=True)
        self.assertFalse(self.opened or self.focus)
        self.work.session.config["safety"]["max_batch"] = 8
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send(text, workspace=True, automatic=True, startup=True,
                      progress=lambda i, *args: self.stop.set() if i else None)
        self.assertEqual(self.opened, ["chrome"])
        self.assertIsNone(self.work.app_replay)

    def test_workspace_uses_pinned_windows_and_replays_only_fixed_views(self):
        text = "Help me see which tabs use the most memory in Chrome and review my Git changes"
        answer = self.send(text, workspace=True, automatic=True)
        self.assertEqual(answer.outcome, "opened")
        self.assertEqual(self.focus, ["code", "chrome"])
        self.assertEqual(self.tools, [(("code", "scm"),), (("chrome", "tasks"),)])
        self.assertFalse(self.opened)
        from skyfall import workspace_plan
        self.assertEqual(workspace_plan.parse(self.work.app_replay), workspace_plan.parse(text))
        self.assertTrue(self.work.app_replay.endswith("then compare visible tab memory"))
        self.work.session.model_call.assert_not_called()

    def test_mixed_editor_and_media_plan_checks_all_choices_before_focus(self):
        text = ("Help me check playback devices for my headphones in Audacity "
                "and review Git changes")
        self.windows["audacity"] = (102, 40)
        self.assertEqual(self.send(text, workspace=True, ai=True, automatic=True).outcome, "abstain")
        self.work.session.model_call.assert_not_called()
        self.work.session.model_call.return_value = ("audrecord",)
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "abstain")
        self.assertFalse(self.focus or self.signed)
        self.work.session.model_call.return_value = ("audplay",)
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["code", "audacity"])
        self.assertEqual(self.tools, [(("code", "scm"),), (("audacity", "audplay"),)])
        self.focused = self.initial
        self.assertEqual(self.send(text, workspace=True).outcome, "opened")
        self.assertEqual(self.work.session.model_call.call_count, 2)

    def test_changed_workspace_sends_only_new_descriptions_to_model(self):
        original = "Help me inspect files with pending Git edits"
        self.work.session.model_call.return_value = ("scm",)
        self.assertEqual(self.send(original, workspace=True, ai=True).outcome, "opened")
        self.focused = self.initial
        combined = original + " and review unresolved compiler errors"
        self.assertEqual(self.send(combined, workspace=True).outcome, "abstain")
        self.assertEqual(self.send(combined, workspace=True, ai=True, automatic=True).outcome, "abstain")
        router = Mock()
        router.choose.return_value = "problems", 1
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda fn: fn(router)
        self.assertEqual(self.send(combined, workspace=True, ai=True).outcome, "opened")
        prompt = router.choose.call_args.args[0]
        self.assertIn("unresolved compiler errors", prompt)
        self.assertNotIn("pending git edits", prompt)
        router.choose_views.assert_not_called()
        self.assertEqual(self.tools[-1], (("code", "scm"), ("code", "problems")))
        self.focused = self.initial
        reverse = "Help me review unresolved compiler errors then inspect files with pending Git edits"
        self.assertEqual(self.send(reverse, workspace=True).outcome, "opened")
        self.assertEqual(self.tools[-1], (("code", "problems"), ("code", "scm")))
        self.assertEqual(self.work.session.model_call.call_count, 2)

    def test_mixed_workspace_cannot_execute_cached_prefix_on_abstention_or_duplicate(self):
        original = "Help me inspect files with pending Git edits"
        self.work.session.model_call.return_value = ("scm",)
        self.assertEqual(self.send(original, workspace=True, ai=True).outcome, "opened")
        self.focused = self.initial
        duplicate = original + " and review Git changes"
        self.assertEqual(self.send(duplicate, workspace=True, ai=True).outcome, "abstain")
        self.work.session.model_call.assert_called_once()
        self.work.session.model_call.return_value = ("abstain",)
        combined = original + " and review unresolved compiler errors"
        self.assertEqual(self.send(combined, workspace=True, ai=True).outcome, "abstain")
        self.assertEqual(self.send(original, workspace=True).outcome, "abstain")
        self.assertEqual(self.focus, ["code"])
        self.assertIsNone(self.work.app_replay)

    def test_repeated_workspace_rechecks_permissions_and_drops_failed_route(self):
        text = "Set me up to see where my downloaded items land in Chrome and review files with pending Git edits"
        self.work.session.model_call.return_value = ("downloadprefs", "scm")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"])
        self.focused = self.initial
        self.assertEqual(self.send(text, workspace=True, automatic=True).outcome, "abstain")
        self.assertEqual(self.send(text.replace("Chrome", "Edge"), workspace=True).outcome, "abstain")
        self.assertEqual(self.send(text.upper()+"?", workspace=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"]*2)
        self.assertEqual(self.signed, ["chrome", "code"]*2)
        self.work.session.model_call.assert_called_once()
        self.focused = self.initial
        self.windows.clear()
        with self.assertRaisesRegex(ProbeError, "named_missing"):
            self.send(text, workspace=True)
        self.assertFalse(self.opened)
        self.assertIsNone(self.work.app_replay)
        self.assertEqual(self.send(text, workspace=True).outcome, "abstain")

    def test_only_enabled_fixed_plan_can_repeat_without_inference(self):
        text = "Set me up to see where my downloaded items land in Chrome and review files with pending Git edits"
        self.work.session.model_call.return_value = ("downloadprefs", "scm")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        memory = self.work.plan_memory
        alias = vocabulary(False, ask=True, browser="named")["run my plan"]
        self.assertNotIn("run my plan", vocabulary(False, ask=True, browser="chrome.exe"))
        self.assertEqual(self.send(alias, workspace=True, automatic=True).outcome, "abstain")
        with self.assertRaises(ValueError):
            memory.enable(tuple(reversed(memory.last)), False)
        with self.assertRaises(ValueError):
            memory.enable(memory.last, True)
        memory.enable(memory.last, False)
        self.focused = self.initial
        self.assertEqual(self.send(alias, workspace=True, automatic=True, startup=True).outcome, "abstain")
        self.assertEqual(self.send(alias + " then open Edge", workspace=True, automatic=True).outcome, "abstain")
        self.assertEqual(self.send(alias, workspace=True, ai=True, automatic=True).outcome, "opened")
        self.assertEqual(self.focus, ["chrome", "code"]*2)
        self.assertEqual(self.signed, ["chrome", "code"]*2)
        self.assertFalse(self.opened)
        self.assertTrue(memory.enabled)
        self.focused = self.initial
        self.windows.clear()
        with self.assertRaisesRegex(ProbeError, "named_missing"):
            self.send(alias, workspace=True, automatic=True)
        self.assertFalse(memory.enabled)
        self.assertEqual(self.send(alias, workspace=True, automatic=True).outcome, "abstain")
        self.work.session.model_call.assert_called_once()

    def test_completed_repeat_does_not_restore_a_revoked_grant(self):
        text = "Help me review my local changes and check for compiler warnings"
        self.assertEqual(self.send(text, workspace=True).outcome, "opened")
        memory = self.work.plan_memory
        memory.enable(memory.last, False)
        self.focused = self.initial
        review = self.send("Run my plan", workspace=True, automatic=True,
                           progress=lambda *_: memory.disable())
        self.assertEqual(review.outcome, "opened")
        self.assertFalse(memory.repeat(False))
        self.work.session.model_call.assert_not_called()

    def test_explicit_plan_shortcut_keeps_startup_scope_and_stops(self):
        text = "Open Chrome to see where my downloaded items land then start VS Code to inspect files with pending Git edits"
        self.work.session.model_call.return_value = ("downloadprefs", "scm")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        memory = self.work.plan_memory
        memory.enable(memory.last, True)
        self.focused = self.initial
        self.assertEqual(self.send("Run my plan", workspace=True, automatic=True).outcome, "abstain")
        self.windows.clear()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send("Run my plan", workspace=True, automatic=True, startup=True,
                      progress=lambda i, *args: self.stop.set() if i else None)
        self.assertEqual(self.opened, ["chrome"])
        self.assertFalse(memory.enabled)
        self.work.session.model_call.assert_called_once()

    def test_cached_launch_cannot_bypass_budget_stop_or_manual_review(self):
        text = "Open Chrome to see where my downloaded items land then start VS Code to inspect files with pending Git edits"
        self.work.session.model_call.return_value = ("downloadprefs", "scm")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        self.focused = self.initial
        self.assertEqual(self.send(text, workspace=True, automatic=True, startup=True).outcome, "abstain")
        self.work.session.config["safety"]["max_batch"] = 4
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text, workspace=True)
        self.assertEqual(self.focus, ["chrome", "code"])
        self.work.session.config["safety"]["max_batch"] = 8
        self.assertEqual(self.send(text, workspace=True).outcome, "abstain")
        self.assertEqual(self.send(text, workspace=True, ai=True).outcome, "opened")
        self.focused = self.initial
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send(text, workspace=True, progress=lambda i, *args: self.stop.set() if i else None)
        self.assertEqual(self.send(text, workspace=True).outcome, "abstain")
        self.assertEqual(self.work.session.model_call.call_count, 2)

    def test_workspace_refuses_automatic_startup_or_inferred_views(self):
        simple = "Help me review Git changes and check for compiler errors"
        vague = "Set me up to check files with pending Git edits and review unresolved compiler errors"
        self.windows.clear()
        for text, options in ((simple, dict(automatic=True, startup=True)),
                              (simple, dict(explicit=True)), (vague, dict(ai=True, automatic=True)),
                              (vague, dict(startup=True)), (simple+" and delete my files", dict(startup=True))):
            self.assertEqual(self.send(text, workspace=True, **options).outcome, "abstain")
        self.assertFalse(self.signed or self.opened or self.focus)
        self.work.session.model_call.assert_not_called()

    def test_workspace_validates_all_ai_answers_before_launch_and_observes_stop(self):
        text = "Set me up to see where my downloaded items land in Chrome and review files with pending Git edits"
        self.windows.clear()
        router = Mock()
        self.work.session.model_call.side_effect = lambda compute, check: compute()
        self.work.session._infer.side_effect = lambda route: route(router)
        for answers in (("downloadprefs",), ("downloadprefs", "abstain"), ("tasks", "scm"),
                        ("downloadprefs", "problems"), ("downloadprefs", "scm", "scm")):
            router.choose_views.return_value = answers
            self.assertEqual(self.send(text, workspace=True, ai=True, startup=True).outcome, "abstain")
        self.assertFalse(self.signed or self.opened or self.focus)
        router.choose_views.return_value = ("downloadprefs", "scm")
        self.work.session.model_call.reset_mock()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send(text, workspace=True, ai=True, startup=True,
                      progress=lambda i, *args: self.stop.set() if i else None)
        self.assertEqual(self.opened, ["chrome"])
        self.assertFalse(self.work.app_replay)
        self.work.session.model_call.assert_called_once()

    def test_guide_pair_preflights_editor_before_any_browser_effect(self):
        text = "Show me how to debug Python in VS Code with docs in Chrome"
        observe = Mock()
        self.windows.pop("chrome")
        for error in ("named_ambiguous", "named_hidden", "launch_untrusted"):
            self.errors["code"] = error
            with self.assertRaisesRegex(ProbeError, error):
                self.send(text, observe=observe, startup=True)
        self.errors.clear()
        self.assertEqual(self.send(text, observe=observe).outcome, "closed")
        self.work.session.config["safety"]["max_batch"] = 2
        self.assertEqual(self.send(text, observe=observe, startup=True).outcome, "limit")
        observe.assert_not_called()
        self.assertFalse(self.opened or self.focus or self.tools)

    def test_unverified_guide_cannot_start_editor_or_enable_replay(self):
        self.windows.pop("code")
        text = "Open keyboard shortcuts in VS Code with docs in Chrome"
        for status in ("mismatch", "unverified", "unavailable"):
            self.work.app_replay = "old request"
            self.send(text, observe=Mock(return_value=status), startup=True)
            self.assertIsNone(self.work.app_replay)
        self.assertFalse(self.opened or self.tools)

    def test_window_loss_between_verified_guide_and_editor_cancels_sequence(self):
        def observe(run, window, guard, stop, path, article, progress):
            self.assertEqual(self.leases, {"code", "chrome"})
            window[3](guard, previous=None)
            self.windows["code"] = (102, 32)
            return "opened"

        text = "Open keyboard shortcuts in VS Code with docs in Chrome"
        self.assertEqual(self.send(text, observe=observe).outcome, "interrupted")
        self.assertFalse(self.tools or self.opened or self.work.app_replay)

    def test_every_destination_is_checked_before_effects(self):
        for error in ("named_missing", "named_ambiguous", "named_hidden", "launch_untrusted"):
            self.errors["code"] = error
            with self.assertRaisesRegex(ProbeError, error):
                self.send("Open Chrome then open Search in VS Code", explicit=True)
            self.assertFalse(self.focus or self.opened or self.tools)
        self.assertIsNone(self.work.pid)
        self.assertIsNone(self.work.check)

    def test_exact_permissions_and_combined_startup_budget(self):
        self.windows.clear()
        for grant in (False, 1):
            with self.assertRaisesRegex(ProbeError, "named_missing"):
                self.send("Open Chrome and VS Code", explicit=grant)
        self.work.session.config["safety"]["max_batch"] = 4
        text = "Open Downloads in Chrome then open Search in VS Code"
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.send(text, startup=True)
        self.assertFalse(self.opened or self.focus)
        self.work.session.config["safety"]["max_batch"] = 5
        self.assertEqual(self.send(text, startup=True).title, "Verified 2 apps")
        self.assertEqual(self.opened, ["chrome", "code"])
        self.assertEqual(self.tools, [(("chrome", "downloads"),), (("code", "find"),)])
        self.assertEqual(self.spare, [0, 0])

    def test_spare_view_actions_reserve_all_later_starts_and_views(self):
        self.windows.pop("chrome")
        self.assertEqual(self.send("Open Search then Problems in VS Code then open Downloads in Chrome",
                                   startup=True).outcome, "opened")
        self.assertEqual(self.spare, [2, 0])
        self.assertEqual(self.opened, ["chrome"])

    def test_stop_between_apps_only_offers_the_unstarted_catalog_steps(self):
        text = "Open Downloads in Chrome then Open Search in VS Code then Open Problems"
        original = self.navigate

        def stop_after(*args, **kwargs):
            result = original(*args, **kwargs)
            self.stop.set()
            return result

        self.navigate = stop_after
        reply = self.send(text)
        self.assertEqual(reply.outcome, "interrupted")
        self.assertEqual(reply.remaining, "Open Search then Open Problems in VS Code")
        self.assertEqual(self.focus, ["chrome"])
        self.assertIsNone(self.work.app_replay)
        self.assertFalse(self.leases)
        self.assertNotIn("Search", repr(reply))

    def test_model_handoff_preserves_exact_launch_scope_without_caching(self):
        for text, expected in (
                ("Set me up to see where my downloaded items land in Chrome and inspect files with pending Git edits",
                 "Open Source Control in VS Code"),
                ("Open Chrome to see where my downloaded items land then start VS Code to inspect files with pending Git edits",
                 "Open VS Code then Open Source Control")):
            self.focused = self.initial
            self.stop.clear()
            self.work.session.model_call.return_value = ("downloadprefs", "scm")
            with self.assertRaises(app_sequence.HandoffStopped) as failure:
                self.send(text, workspace=True, ai=True,
                          progress=lambda index, *_: self.stop.set() if index else None)
            self.assertEqual(failure.exception.remaining, expected)
            self.assertFalse(self.work.plan_memory.last or self.work.plan_memory._routes or self.work.app_replay)
        self.assertEqual(self.focus, ["chrome", "chrome"])
        self.assertEqual(self.work.session.model_call.call_count, 2)

    def test_interrupted_plan_never_substitutes_a_different_menu_or_grants_a_read(self):
        from dataclasses import replace
        from skyfall.workspace_plan import parse
        steps = parse("Set me up to see where my downloaded items land in Chrome and inspect files with pending Git edits")
        prefix = ((("chrome", "downloadprefs"),), True)
        for option in (((("code", "problems"),), True), ((("chrome", "downloads"),), True),
                       ((("code", "scm"),), False), ((), True)):
            self.assertFalse(app_sequence.remaining_command(steps, (prefix, option), 1))
        mixed = app_sequence.parse("Show me my pending Git edits in VS Code then check camera permissions in Chrome",
                                   ai=True)
        prepared = (((("code", "scm"),), True), (mixed[1].routes(), False))
        self.assertEqual(app_sequence.remaining_command(mixed, prepared, 1), "Check camera permissions in Chrome")
        changed = (mixed[0], replace(mixed[1], command="Open Camera settings in Chrome"))
        self.assertFalse(app_sequence.remaining_command(changed, prepared, 1))

    def test_remaining_draft_rejects_conditions_return_visits_and_unscoped_inference(self):
        for command in ("Check microphone permissions in Chrome then if blocked open Search in VS Code",
                        "Open Downloads in Chrome then Open Search in VS Code then switch back to Chrome"):
            steps = app_sequence.parse(command)
            self.assertTrue(steps)
            self.assertFalse(app_sequence.remaining_command(steps, [(s.routes(), False) for s in steps], 1))
        steps = app_sequence.parse("Open Downloads in Chrome then Open Search in VS Code")
        for invalid in ((steps[1].routes(), True), ((("code", "scm"),), False)):
            self.assertFalse(app_sequence.remaining_command(steps, [(steps[0].routes(), False), invalid], 1))

    def test_remaining_preview_is_single_use_and_rejects_an_edited_request(self):
        panel = Mock()
        panel.busy = panel.closing = False
        panel.work.pid = None
        panel.ask_mode.get.return_value = True
        panel.pid_text.get.return_value = ""
        panel.can_stage_remaining = lambda original: Panel.can_stage_remaining(panel, original)
        pending = ("Open Chrome and VS Code", "Open VS Code")
        panel.remaining_request = pending
        panel.text.get.return_value = "Open Chrome"
        Panel.stage_remaining(panel)
        panel.text.set.assert_not_called()
        self.assertIsNone(panel.remaining_request)
        panel.remaining_request = pending
        panel.text.get.return_value = pending[0]
        Panel.stage_remaining(panel)
        Panel.stage_remaining(panel)
        panel.text.set.assert_called_once_with(pending[1])
        panel.preview.assert_called_once_with()
        panel.open_destination.assert_not_called()

    def test_late_window_is_pinned_and_reused_on_return(self):
        self.windows.pop("code")

        def appeared(*args):
            self.windows["code"] = (101, 30)
            raise launch.WindowAppeared((101, 30, 9))

        self.start = Mock(side_effect=appeared)
        with patch.object(named_window, "_single", return_value=(101, 30, 9)):
            reply = self.send("Open VS Code and Chrome then switch back to VS Code", explicit=True)
        self.assertEqual(reply.outcome, "opened")
        self.assertEqual(self.focus, ["code", "chrome", "code"])
        self.start.assert_called_once()
        self.assertFalse(self.opened)

    def test_late_window_replacement_or_input_stops_before_focus(self):
        for change in ("thread", "handle", "input", "duplicate"):
            with self.subTest(change=change):
                self.windows.pop("code", None)
                self.stop.clear()
                self.focused = self.initial
                self.focus.clear()

                def appeared(*args):
                    self.windows["code"] = (101, 31 if change == "handle" else 30)
                    if change == "input":
                        self.stop.set()
                    if change == "duplicate":
                        self.errors["code"] = "named_ambiguous"
                    raise launch.WindowAppeared((101, 30, 9))

                self.start = Mock(side_effect=appeared)
                with patch.object(named_window, "_single", return_value=(101, 30, 10)), self.assertRaises(ProbeError):
                    self.send("Open Chrome and VS Code", explicit=True)
                self.assertEqual(self.focus, ["chrome"])
                self.start.assert_called_once()
                self.assertFalse(self.opened or self.work.app_replay)

    def test_failure_after_launch_attempt_never_offers_a_draft(self):
        self.windows.pop("code")
        self.start = Mock(side_effect=ProbeError("named_changed"))
        with self.assertRaises(ProbeError) as failure:
            self.send("Open Chrome and VS Code", explicit=True)
        self.start.assert_called_once()
        self.assertNotIsInstance(failure.exception, app_sequence.HandoffStopped)
        self.assertIsNone(self.work.app_replay)

    def test_stop_physical_input_or_window_change_cancels_before_handoff(self):
        def interrupt(index, count, name):
            if index:
                self.focused = (124, self.focused[1])

        with self.assertRaisesRegex(app_sequence.HandoffStopped, "tabs_cancelled") as failure:
            self.send("Open Chrome and VS Code", progress=interrupt)
        self.assertEqual(failure.exception.remaining, "Open VS Code")
        self.assertEqual(self.focus, ["chrome"])
        self.focused, self.focus = self.initial, []

        def replace(index, count, name):
            if index:
                self.windows["chrome"] = (999, 20)

        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send("Open Chrome and VS Code", progress=replace)
        self.assertEqual(self.focus, ["chrome"])
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.send("Open Chrome and VS Code")
        self.assertFalse(self.opened)

    def test_ai_abstains_before_any_app_action(self):
        text = "Open Chrome then where can I change the keys for commands in VS Code?"
        self.assertFalse(app_sequence.parse(text))
        self.work.session.model_call.return_value = None
        self.assertEqual(self.send(text, ai=True, explicit=True).outcome, "abstain")
        self.work.session.model_call.assert_called_once()
        self.assertFalse(self.signed or self.focus or self.opened)
        self.assertIsNone(self.work.app_replay)
        self.work.pid = 55
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.send("Open Chrome and VS Code")

    def test_replay_drops_model_question_and_preserves_each_start_permission(self):
        text = "Open Chrome then where can I change the keys for commands in VS Code?"
        self.work.session.model_call.return_value = ("code", "bindings")
        self.assertEqual(self.send(text, ai=True, explicit=True).outcome, "opened")
        self.assertEqual(self.work.app_replay, "Open Chrome then Open Keyboard Shortcuts in VS Code")
        self.assertEqual([s.explicit for s in app_sequence.parse(self.work.app_replay)], [True, False])
        self.focused = self.initial
        self.windows.pop("code")
        with self.assertRaisesRegex(ProbeError, "named_missing"):
            self.send(self.work.app_replay, explicit=True)
        self.work.session.model_call.assert_called_once()
        self.assertIsNone(self.work.app_replay)

    def test_wrong_app_or_transient_ai_choice_stops_before_first_action(self):
        text = "Where can I change keys in VS Code then open Chrome"
        self.work.session.model_call.return_value = ("code", "palette")
        self.assertEqual(self.send(text, ai=True, explicit=True).outcome, "abstain")
        self.work.session.model_call.return_value = ("msedge", "privacy")
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.send(text, ai=True, explicit=True)
        self.assertFalse(self.signed or self.opened or self.focus)
