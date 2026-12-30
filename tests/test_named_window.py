"""Only exact, scoped requests can discover a window. No Windows input in unit tests."""
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.annotations import Annotations
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall import named_window
from skyfall.navigation import APP_NAMES, named_app, plan
from skyfall.ollama import ProbeError
from skyfall.voice import grammar_frame, named_commands, vocabulary


class NamedWindowTests(TestCase):
    def test_scope_and_complete_plan(self):
        for phrase, expected in (
            ("Where is the task manager in Chrome?", "chrome"),
            ("Open Edge downloads", "msedge"),
            ("Open Edge settings then privacy", "msedge"),
            ("Open Search then Problems in VS Code", "code"),
            ("Open board setup in KiCad", "pcbnew"),
            ("Open page settings in KiCad Schematic Editor", "eeschema"),
        ):
            self.assertEqual(named_app(phrase), expected)
        for phrase in ("Open settings", "Open Sudoku", "Open preferences in KiCad", "Open page settings in KiCad",
                       "Open Chrome", "Open Edge downloads then clear history", "Open the controls",
                       "Open Chrome settings then open extensions in Edge", "Open the task manager in Chrome\n",
                       "Open the task manager in Chrome then end process", "Click print in Chrome",
                       "Open settings in VS Code then run a terminal", "Don't open VS Code settings",
                       "Show me how to open VS Code settings", "Open the password manager in Edge",
                       "Where do I enter passwords in VS Code?", "Open extensions in chrome.exe", 1):
            self.assertIsNone(named_app(phrase, ai=True), phrase)
        ai = "Where can I change the keys for commands in VS Code?"
        self.assertIsNone(named_app(ai))
        self.assertEqual(named_app(ai, ai=True), "code")

    def test_scope_grammar_fits_and_identifies_supported_apps(self):
        phrases = vocabulary(False, ask=True, browser="named")
        self.assertLessEqual(len(grammar_frame(phrases)), 72*1024+4)
        self.assertNotIn("open settings", phrases)
        self.assertNotIn("solve sudoku", phrases)
        self.assertEqual(set(APP_NAMES), set(named_window.APPS))
        self.assertEqual(named_app(phrases["where is the task manager in chrome"]), "chrome")
        for phrase, text in named_commands().items():
            self.assertEqual(phrases[phrase], text)
            app = named_app(text)
            self.assertIn(app, APP_NAMES)
            self.assertEqual(len(plan(text, app+".exe")), 1)

    def setUp(self):
        self.signal = ApprovalStop()
        self.desktop = Mock()
        self.desktop.folder.side_effect = {
            named_window.PROGRAMS: r"C:\Program Files", named_window.LOCAL: r"C:\Lab\AppData\Local",
            named_window.X86: r"C:\Program Files (x86)",
        }.get
        self.chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        self.desktop.roots.return_value = [(99, 501, 12)]
        self.desktop.ready.return_value = True
        self.desktop.identity.side_effect = lambda hwnd, ptr: setattr(ptr._obj, "value", 11) or 13
        self.owner = Mock()
        self.owner.image_path.return_value = self.chrome
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.work = Workspace(self.session)
        self.active = 0

    @contextmanager
    def binding(self, pid, hwnd):
        self.active += 1
        try:
            yield self.owner
        finally:
            self.active -= 1

    @contextmanager
    def windows(self):
        nt = SimpleNamespace(name="nt", getpid=lambda: 11)
        with (patch("skyfall.ask.os", nt), patch("skyfall.named_window.os", nt),
              patch("skyfall.named_window.bind", self.binding),
              patch("skyfall.named_window.Desktop", return_value=self.desktop),
              patch("skyfall.ask.bundled_helpers", return_value=True)):
            yield
        self.assertEqual(self.active, 0)
        self.assertIsNone(self.work.check)
        self.assertFalse(self.work.writable)

    def test_followup_requires_recent_window_and_complete_fixed_route(self):
        from skyfall import chrome_status
        from skyfall.guide_tools import catalog
        from skyfall.navigation import ToolContext, next_tool
        for name, rows in catalog():
            if name not in ("Windows Settings", "PowerToys"):
                for row in rows:
                    previous = ToolContext(row.app, 99, 501)
                    if row.app == "chrome" and row.key in chrome_status.CHECKS:
                        # A read asks about a switch. The route still opens
                        # its containing page, and only after a verified read.
                        words = "What about " + row.title
                        self.assertFalse(next_tool(previous, words))
                        prior = previous.record_views((("chrome", "performance"),), switch_read=True)
                        self.assertEqual(chrome_status.request(chrome_status.followup(words)), (row.key,))
                        self.assertEqual(next_tool(prior, words), chrome_status.routes((row.key,)))
                    else:
                        self.assertEqual(next_tool(previous, "Now open " + row.title), ((row.app, row.key),))
        code = ToolContext("code", 99, 501)
        chrome = ToolContext("chrome", 99, 501)
        words = vocabulary(False, ask=True, browser="named")
        command = words["now open extensions"]
        self.assertEqual(next_tool(code, command), (("code", "addons"),))
        self.assertEqual(next_tool(chrome, command), (("chrome", "extensions"),))
        self.assertEqual(next_tool(code, "Now open Search then Problems"), (("code", "find"), ("code", "problems")))
        for bad in ("Open Search", "Now open Search then delete", "Now open Extensions in Edge",
                    "Now open a terminal", "Now open Search\n", "Now open Settings then run git"):
            self.assertFalse(next_tool(code, bad), bad)
        self.assertFalse(next_tool(None, command))
        self.assertFalse(next_tool(ToolContext("code", 99, 501, code.created - 121), command))

    def test_previous_view_reopens_a_distinct_verified_tool_only(self):
        from dataclasses import replace
        from skyfall.navigation import PREVIOUS_VIEW, ToolContext, next_tool
        command = vocabulary(False, ask=True, browser="named")[PREVIOUS_VIEW.lower()]
        context = ToolContext("code", 99, 501)
        first, second = ("code", "find"), ("code", "problems")
        for routes in ((), (first,), (first, first)):
            self.assertFalse(next_tool(context.record_views(routes), command))
        context = context.record_views((first, second, second))
        self.assertEqual(next_tool(context, command), (first,))
        self.assertEqual(next_tool(context.after_success(99, 501, (), (first,)), command), (second,))
        for invalid in (replace(context, created=context.created - 121),
                        replace(context, views=("extensions", "find")),
                        context.after_success(100, 501, (), (first,)),
                        context.after_success(99, 502, (), (first,))):
            self.assertFalse(next_tool(invalid, command))
        for suffix in (" then delete", " in Chrome", "\n"):
            self.assertFalse(next_tool(context, command + suffix))

    def test_permission_followups_require_a_recent_read_and_a_complete_question(self):
        from dataclasses import replace
        from skyfall.navigation import ToolContext, next_tool
        context = ToolContext("chrome", 99, 501, views=("locationprefs",), permission_read=True)
        words = vocabulary(False, ask=True, browser="named")
        for topic, key in (("notifications", "notificationprefs"), ("location", "locationprefs"),
                           ("the camera", "cameraprefs"), ("the microphone", "micprefs")):
            spoken = words["what about " + topic]
            self.assertEqual(next_tool(context, spoken + "?"), (("chrome", key),))
            for invalid in (None, replace(context, permission_read=False), replace(context, app="msedge"),
                            replace(context, created=context.created - 121), replace(context, views=("settings",))):
                self.assertFalse(next_tool(invalid, spoken))
            for suffix in (" in Edge", " for example.com", " then grant access", "\n"):
                self.assertFalse(next_tool(context, spoken + suffix))

    def test_permission_followups_recheck_scope_and_save_only_the_explicit_check(self):
        def read(*args, **kwargs):
            if "defaults" in kwargs:
                kwargs["defaults"][args[3][0][1]] = "block"
            return ["opened"]

        def request(text):
            return self.work.navigate_named(text, boundary=(77, 900), stop=self.signal, ai=True, allow_start=True)

        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.navigation.navigate_many", side_effect=read) as native):
            self.assertEqual(request("Open location settings in Chrome").outcome, "opened")
            self.assertEqual(request("What about notifications?").outcome, "abstain")
            self.assertEqual(native.call_count, 1)
            self.assertIn("Location Block", request("Check location permissions in Chrome").detail)
            self.assertIn("Notification Block", request("What about notifications?").detail)
            self.session.ink.device_defaults.assert_called_with(99, 501, 77, {"notificationprefs": "block"})
            self.assertEqual(self.work.app_replay, "Check notification permissions in Chrome")
            native.reset_mock()
            self.desktop.roots.return_value = [(99, 502, 12)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                request("What about the microphone?")
            self.assertIsNone(self.work.tool_context)
            native.assert_not_called()
            start.assert_not_called()
            self.session.model_call.assert_not_called()

    def test_previous_view_rechecks_the_browser_window_before_dispatch(self):
        from skyfall.navigation import PREVIOUS_VIEW
        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.navigation.navigate_many", return_value=["opened"]) as native):
            def request(text):
                return self.work.navigate_named(text, boundary=(77,900), stop=self.signal, ai=True, allow_start=True)
            self.browser("settings")
            request("Now open Extensions")
            self.assertEqual(request(PREVIOUS_VIEW).outcome, "opened")
            self.assertEqual(native.call_args.args[3], (("chrome", "settings"),))
            native.reset_mock()
            self.desktop.roots.return_value = [(99, 502, 12)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                request(PREVIOUS_VIEW)
            native.assert_not_called()
            start.assert_not_called()
            self.session.model_call.assert_not_called()
            self.assertIsNone(self.work.tool_context)

    def test_spoken_descriptions_need_a_window_and_fit_both_grammars(self):
        from skyfall.navigation import ToolContext, continuing, next_goals, next_tool
        from skyfall.voice import decode_natural, follow_up_commands
        from tests.voice_wire import expand
        phrases = follow_up_commands()
        self.assertIn("now show me the files changed with git then open output", phrases)
        self.assertFalse(phrases.keys() & vocabulary(False, ask=True, browser="code.exe").keys())
        for browser in ("named", "puzzle"):
            words = vocabulary(False, ask=True, browser=browser,
                               routine_names=tuple("A"*31+c for c in "abcdefghijkl"))
            self.assertEqual(expand(grammar_frame(words)), list(words))
            for spoken, text in phrases.items():
                self.assertEqual(words[spoken], text)
        for text in phrases.values():
            self.assertTrue(continuing(text))
            self.assertFalse(next_tool(None, text))
            self.assertFalse(next_goals(None, text, ai=True))
            self.assertTrue(any(next_tool(ctx, text) or next_goals(ctx, text, ai=True)
                                for ctx in (ToolContext(app, 99, 501) for app in APP_NAMES)), text)
        self.assertEqual(decode_natural(b"match 97 now show me the compiler messages", words, 70, True),
                         ("Now show me the compiler messages", True))
        for phrase in (b"now show me passwords", b"now show me how to run commands"):
            self.assertEqual(decode_natural(b"match 99 "+phrase, words, 70, True), (None, False))

    def test_followup_cannot_start_an_app_or_move_to_another_window(self):
        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.navigation.navigate_many", return_value=["opened"]) as native):
            def request(text):
                return self.work.navigate_named(text, boundary=(77,900), stop=self.signal, ai=True, allow_start=True)
            self.assertEqual(request("Now open extensions").outcome, "abstain")
            native.assert_not_called()
            self.browser("settings")
            self.assertEqual(request("Now open extensions").outcome, "opened")
            self.assertEqual(native.call_args.args[3], (("chrome", "extensions"),))
            self.assertEqual(self.work.app_replay, "Open Extensions in Chrome")
            for roots, reason in (([], "named_missing"), ([(99, 502, 12)], "named_changed"),
                                  ([(100, 501, 12)], "named_changed")):
                self.desktop.roots.return_value = [(99, 501, 12)]
                self.browser("settings")
                native.reset_mock()
                self.desktop.roots.return_value = roots
                with self.assertRaisesRegex(ProbeError, reason):
                    request("Now open extensions")
                native.assert_not_called()
                self.assertIsNone(self.work.tool_context)
            start.assert_not_called()
            self.session.model_call.assert_not_called()

    def test_descriptive_followup_is_scoped_and_opt_in(self):
        from skyfall.navigation import ToolContext, next_goals, next_tool
        code = ToolContext("code", 99, 501)
        phrase = "Now show me the files changed with Git"
        self.assertFalse(next_goals(code, phrase, ai=False))
        self.assertFalse(next_goals(ToolContext("code", 99, 501, code.created - 121), phrase, ai=True))
        self.assertFalse(next_goals(ToolContext("chrome", 99, 501), phrase, ai=True))
        self.assertEqual(next_tool(code, "Now show me Extensions"), (("code", "addons"),))
        group = next_goals(code, phrase, ai=True)
        self.assertEqual(set(dict(group[0].choices)), {"explorer", "scm", "find"})
        for bad in ("Now open the files changed with Git", phrase+" in Chrome",
                    phrase+" then start Edge", phrase+" then delete files", phrase+" and commit",
                    "Now show me my passwords", phrase+"\n", "Now show me the terminal logs"):
            self.assertFalse(next_goals(code, bad, ai=True), bad)
            self.assertFalse(next_tool(code, bad), bad)

    def test_followup_revalidates_after_inference(self):
        from skyfall.navigation import ToolContext
        phrase = "Now show me the toolbar themes"
        def request():
            self.work.tool_context = ToolContext("chrome", 99, 501)
            return self.work.navigate_named(phrase, boundary=(77,900), stop=self.signal, ai=True, allow_start=True)

        router = Mock()
        self.session._infer.side_effect = lambda fn: fn(router)
        self.session.model_call.side_effect = lambda fn, **kw: fn()
        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.goal_views.DispatchGuard", return_value=nullcontext(Mock())),
              patch("skyfall.navigation.navigate_many", return_value=["opened"]) as native):
            for invalid in ("abstain", "tasks", "bindings"):
                router.choose.return_value = invalid, None
                self.assertEqual(request().outcome, "abstain")
            self.desktop.roots.assert_not_called()
            router.choose.return_value = "appearance", None
            self.desktop.roots.return_value = [(99, 502, 12)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                request()
            self.desktop.roots.return_value = [(99, 501, 12)]
            from time import monotonic
            now = monotonic()
            with patch("skyfall.navigation.monotonic", side_effect=[now+1, now+2, now+121]):
                with self.assertRaisesRegex(ProbeError, "named_changed"):
                    request()
            native.assert_not_called()
            self.assertEqual(request().outcome, "opened")
            self.assertEqual(native.call_args.args[3], (("chrome", "appearance"),))
            start.assert_not_called()

    def test_named_first_request_seeds_only_verified_choices(self):
        first = "Show me the toolbar themes in Chrome"
        follow = "Now show me the toolbar themes then open Languages"
        router = Mock()
        router.choose.return_value = "appearance", 1
        self.session._infer.side_effect = lambda fn: fn(router)
        self.session.model_call.side_effect = lambda fn, **kw: fn()

        def request(text, ai=False):
            return self.work.navigate_named(text, boundary=(77, 900), stop=self.signal, ai=ai, allow_start=True)

        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.goal_views.DispatchGuard", return_value=nullcontext(Mock())),
              patch("skyfall.navigation.navigate_many", return_value=["opened"]) as native):
            self.assertEqual(request(first, True).outcome, "opened")
            self.assertNotIn("toolbar", repr(self.work.tool_context.choices))
            native.return_value = ["present", "opened"]
            self.assertIn("Reused", request(follow).detail)
            self.assertEqual(native.call_args.args[3], (("chrome", "appearance"), ("chrome", "languages")))
            self.session.model_call.assert_called_once()
            router.choose.return_value = "performance", 2
            mixed = "Now show me the toolbar themes then show me how to reduce battery usage"
            self.assertEqual(request(mixed, True).outcome, "opened")
            self.assertIn("battery", router.choose.call_args.args[0])
            self.assertNotIn("toolbar", router.choose.call_args.args[0])
            self.assertEqual(native.call_args.args[3], (("chrome", "appearance"), ("chrome", "performance")))
            native.return_value = ["present", "changed"]
            self.assertEqual(request(follow).outcome, "changed")
            self.assertEqual(request(follow).outcome, "abstain")
            self.assertEqual(native.call_count, 4)
            self.assertEqual(self.session.model_call.call_count, 2)
            start.assert_not_called()

    def test_named_section_router_does_not_seed_different_view_menus(self):
        router = Mock()
        router.choose.return_value = "appearance", 1
        self.session._infer.side_effect = lambda fn: fn(router)
        self.session.model_call.side_effect = lambda fn, **kw: fn()
        with (self.windows(), patch("skyfall.interruption.DispatchGuard", return_value=nullcontext(Mock())),
              patch("skyfall.navigation.navigate_many", return_value=["opened"])):
            answer = self.work.navigate_named("Where can I change the toolbar themes in Chrome?",
                                              boundary=(77, 900), stop=self.signal, ai=True)
            self.assertEqual(answer.outcome, "opened")
            self.assertFalse(self.work.tool_context.choices)

    def test_verified_choices_are_window_and_menu_specific(self):
        from dataclasses import replace
        from skyfall.navigation import ToolContext, next_goals
        from skyfall.goal_views import _CODE
        ctx = ToolContext("code", 99, 501)
        text = "Now show me the files changed with Git"
        goals = next_goals(ctx, text, ai=True)
        routes = (("code", "scm"),)
        saved = ctx.after_success(99, 501, goals, routes)
        self.assertNotIn("git", repr(saved.choices))
        self.assertEqual(next_goals(saved, text, ai=False)[0].exact, "scm")
        self.assertFalse(next_goals(saved, text+" changes", ai=False))
        self.assertFalse(next_goals(replace(saved, created=saved.created-121), text, ai=False))
        self.assertFalse(saved.after_success(99, 502, goals, routes).choices)
        self.assertFalse(saved.after_success(100, 501, goals, routes).choices)
        self.assertFalse(ctx.after_success(99, 501, goals, (("code", "debug"),)).choices)
        with patch.dict(_CODE, scm=("revised choice", "git")):
            self.assertFalse(next_goals(saved, text, ai=False))
        mixed = text+" then show me the keys for commands"
        self.assertFalse(next_goals(saved, mixed, ai=False))
        self.assertEqual([p.exact for p in next_goals(saved, mixed, ai=True)], ["scm", ""])

    def test_explicit_app_reuses_only_current_verified_descriptions(self):
        from dataclasses import replace
        from skyfall.navigation import ToolContext, next_goals, repeated_goals
        ctx = ToolContext("chrome", 99, 501)
        first = "Show me the toolbar themes in Chrome"
        goals = next_goals(ctx, "Now show me the toolbar themes", ai=True)
        saved = ctx.after_success(99, 501, goals, (("chrome", "appearance"),))
        self.assertEqual(repeated_goals(saved, first, ai=False)[0].exact, "appearance")
        mixed = "In Chrome, show me the toolbar themes then show me how to reduce battery usage"
        self.assertEqual([p.exact for p in repeated_goals(saved, mixed, ai=True)], ["appearance", ""])
        self.assertFalse(repeated_goals(saved, mixed, ai=False))
        for other in ("Show me the toolbar themes", "Show me the toolbar themes in Edge",
                      "Open Chrome then show me the toolbar themes", "Open appearance in Chrome",
                      "Show me the toolbar themes in Chrome then open Search in VS Code",
                      "Where can I change toolbar themes in Chrome?"):
            self.assertFalse(repeated_goals(saved, other, ai=True), other)
        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.navigation.navigate_many", return_value=["present"]) as native):
            def replay(context):
                self.work.tool_context = context
                return self.work.navigate_named(first, boundary=(77, 900), stop=self.signal,
                                                ai=True, repeat=True, allow_start=True)
            self.assertIn("Reused", replay(saved).detail)
            for invalid in (None, replace(saved, choices=()), replace(saved, created=saved.created-121),
                            replace(saved, handle=502), replace(saved, pid=100)):
                with self.assertRaisesRegex(ProbeError, "named_changed"):
                    replay(invalid)
                self.assertIsNone(self.work.tool_context)
            native.assert_called_once()
            start.assert_not_called()
            self.session.model_call.assert_not_called()

    def test_automatic_repeat_is_bound_to_the_approved_context(self):
        from dataclasses import replace
        from skyfall.navigation import ToolContext, next_goals
        text = "Now show me the toolbar themes"
        ctx = ToolContext("chrome", 99, 501)
        saved = ctx.after_success(99, 501, next_goals(ctx, text, ai=True), (("chrome", "appearance"),))
        def replay(request=text):
            return self.work.navigate_named(request, boundary=(77, 900), stop=self.signal, ai=True,
                                            allow_start=True, replay_context=saved)
        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.navigation.navigate_many", return_value=["present"]) as native):
            self.work.tool_context = replace(saved)
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                replay()
            self.work.tool_context = saved
            for bad in ("Open Chrome", text+" then show me how to reduce battery usage",
                        "Show me the toolbar themes in Edge", "Now open Settings"):
                with self.assertRaisesRegex(ProbeError, "named_changed"):
                    replay(bad)
            self.session.config["safety"]["max_batch"] = 1
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                replay()
            self.session.config["safety"]["max_batch"] = 8
            self.assertEqual(replay().outcome, "present")
            self.work.tool_context = saved
            self.desktop.roots.return_value = [(99, 502, 12)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                replay()
            self.assertIsNone(self.work.tool_context)
            native.assert_called_once()
            start.assert_not_called()
            self.session.model_call.assert_not_called()

    def test_reuse_checks_window_again_and_expires_on_failure(self):
        from skyfall.navigation import ToolContext, next_goals
        text = "Now show me the toolbar themes"
        ctx = ToolContext("chrome", 99, 501)
        saved = ctx.after_success(99, 501, next_goals(ctx, text, ai=True), (("chrome", "appearance"),))
        def replay():
            self.work.tool_context = saved
            return self.work.navigate_named(text, boundary=(77,900), stop=self.signal, ai=False, allow_start=True)
        with (self.windows(), patch("skyfall.launch.start") as start,
              patch("skyfall.navigation.navigate_many", return_value=["present"]) as native):
            self.assertEqual(replay().outcome, "present")
            self.assertEqual(self.work.tool_context.choices, saved.choices)
            self.desktop.roots.return_value = [(99, 502, 12)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                replay()
            self.assertIsNone(self.work.tool_context)
            self.session.config["safety"]["max_batch"] = 1
            self.assertEqual(replay().outcome, "abstain")
            native.assert_called_once()
            start.assert_not_called()
            self.session.model_call.assert_not_called()

    def test_no_guessing_and_no_launch(self):
        for roots, reason in [
                ([], "named_missing"),
                ([(99,501,12), (99,502,12)], "named_ambiguous"),
                ([(99,501,12), (100,502,13)], "named_ambiguous")]:
            self.desktop.roots.return_value = roots
            with self.windows(), self.assertRaisesRegex(ProbeError, reason), named_window.select("chrome", self.signal):
                self.fail("window granted")
        self.desktop.roots.return_value = [(99,501,12)]
        self.desktop.ready.return_value = False
        with self.windows(), self.assertRaisesRegex(ProbeError, "named_hidden"), named_window.select("chrome", self.signal):
            self.fail("window granted")
        self.owner.image_path.return_value = r"C:\Downloads\chrome.exe"
        with self.windows(), self.assertRaisesRegex(ProbeError, "named_unavailable"), named_window.select("chrome", self.signal):
            self.fail("window granted")
        self.desktop.activate.assert_not_called()

    def test_fresh_identity_each_step_and_focus_refusal(self):
        with self.windows(), named_window.select("chrome", self.signal) as (pid, handle, verify, focus):
            self.assertEqual((pid,handle), (99,501))
            self.assertEqual(self.active, 1)
            guard = Mock(boundary=(22, 900))
            self.desktop.activate.return_value = False
            with self.assertRaisesRegex(ProbeError, "named_focus"):
                focus(guard)
            self.desktop.roots.return_value = [(99,501,91)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                verify(self.signal)
            self.signal.set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                verify(self.signal)
            verify(None)  # After dispatch, a dialog may disable the parent.
        self.desktop.activate.assert_called_once_with(501)

    def test_sequence_cannot_adopt_an_unverified_installation_or_foreground_window(self):
        with (self.windows(), self.assertRaisesRegex(ProbeError, "named_changed"),
              named_window.select("chrome", self.signal, expected_path=r"C:\Lab\chrome.exe")):
            self.fail("different signed path")
        previous = (88, 700, Mock(), Mock())
        with self.windows(), named_window.select("chrome", self.signal, expected_path=self.chrome) as window:
            guard = Mock(boundary=(22, 900))
            with self.assertRaisesRegex(ProbeError, "named_focus"):
                window[3](guard, previous=previous)
            previous[2].assert_not_called()
            guard.boundary = (22, 700)
            previous[2].side_effect = ProbeError("named_changed")
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                window[3](guard, previous=previous)
            previous[2].assert_called_once_with(self.signal)
            self.desktop.activate.assert_not_called()

    @contextmanager
    def pair(self):
        self.desktop.roots.return_value = [(99,502,12), (99,501,12)]
        guard = Mock()
        with (self.windows(), patch("skyfall.interruption.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.windows.compiled_helper", return_value=nullcontext("BrowserNav.exe")),
              patch("skyfall.nav_process.run") as probe,
              patch("skyfall.navigation.navigate_many", return_value=["present"]) as navigate,
              patch("skyfall.launch.start") as start):
            probe.return_value = SimpleNamespace(stdout=b"second", returncode=0)
            yield probe, navigate, guard
            start.assert_not_called()

    def browser(self, topic):
        return self.work.navigate_named("Open " + topic + " in Chrome", boundary=(77,900),
                                        stop=self.signal, allow_start=True)

    def test_native_task_manager_is_target_only_for_task_request(self):
        with self.pair() as (probe, navigate, _):
            for reply, task, browser in ((b"first", 501, 502), (b"second", 502, 501)):
                probe.return_value.stdout = reply
                self.browser("task manager")
                self.assertEqual(navigate.call_args.args[2], task)
                self.browser("extensions")
                self.assertEqual(navigate.call_args.args[2], browser)
            def changed(*args, **kwargs):
                self.desktop.roots.return_value.append((99,503,12))
                args[6](self.signal)
            navigate.side_effect = changed
            with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                self.browser("extensions")

    def test_pinned_tab_read_has_no_focus_until_classified(self):
        from skyfall.named_window import PendingTabRead, select_browser_pair
        with self.pair() as (probe, navigate, _):
            def pair(manager, key="tasks", defer=False):
                return select_browser_pair("chrome", (77, 900), self.signal, self.work.session.run,
                                           (("chrome", key),), manager=manager, defer_read=defer)
            with self.assertRaisesRegex(ProbeError, "named_changed"), pair((), "extensions", True):
                self.fail("deferred a non-task route")
            with pair((), defer=True) as candidate:
                self.assertIsInstance(candidate, PendingTabRead)
                self.assertEqual((candidate.handle, candidate.other), (501, 502))
                candidate.verify(self.signal)
            for manager, key in (((99, 503), "tasks"), ((98, 502), "tasks"), ((99, 502), "extensions")):
                with self.assertRaisesRegex(ProbeError, "named_changed"), pair(manager, key):
                    self.fail("accepted an unrelated window")
            with pair((99, 502)) as candidate:
                self.assertIsInstance(candidate, PendingTabRead)
                self.assertEqual((candidate.handle, candidate.other), (502, 501))
                candidate.verify(self.signal)
                self.desktop.roots.return_value.append((99, 503, 12))
                with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                    candidate.verify(self.signal)
            probe.assert_not_called()
            navigate.assert_not_called()
            self.desktop.activate.assert_not_called()

    def test_pair_rejects_multiple_profiles_untrusted_results_and_input(self):
        with self.pair() as (probe, navigate, guard):
            for extra in ([(100, 502, 12)], [(99, 502, 13)], [(99,502,12), (99,503,12)]):
                self.desktop.roots.return_value = [(99,501,12), *extra]
                with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                    self.browser("task manager")
            probe.assert_not_called()
            self.desktop.roots.return_value = [(99,501,12), (99,502,12)]
            for status, reply in ((1,b"second"), (0,b"window"), (0,b"first second")):
                probe.return_value = SimpleNamespace(stdout=reply, returncode=status)
                with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                    self.browser("task manager")
            guard.check.side_effect = [None, ProbeError("tabs_cancelled")]
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.browser("extensions")
            navigate.assert_not_called()
            self.desktop.activate.assert_not_called()

    def test_ai_does_not_guess_or_select_an_app_and_no_access_leaks(self):
        with self.windows(), patch("skyfall.navigation.navigate_many") as native:
            def open_tool(text):
                return self.work.navigate_named(text, boundary=(77,900), stop=self.signal, ai=True)
            with self.assertRaises(ProbeError):
                open_tool("Open settings")
            self.desktop.roots.assert_not_called()
            self.session.model_call.assert_not_called()
            native.return_value = ["opened"]
            self.session.ink.confirm.side_effect = ProbeError("ink_unavailable")
            self.assertEqual(open_tool("Open Chrome settings").outcome, "opened")
            self.session.ink.confirm.assert_called_once_with(99, 501, 77, "settings", "opened")
            self.assertEqual(self.active, 0)
            self.assertIsNone(self.work.pid)
            self.work.pid = 33
            with self.assertRaises(ProbeError):
                open_tool("Open Chrome settings")
            self.work.pid = None
            self.session.config["safety"]["max_batch"] = 1
            self.assertEqual(open_tool("Open Chrome settings").outcome, "abstain")
            native.assert_called_once()
            self.desktop.activate.assert_not_called()

    def test_input_during_focus_change_aborts_before_native_action(self):
        guard = Mock(boundary=(77,900))
        def activate(handle):
            guard.check.side_effect = ProbeError("tabs_cancelled")
            return True
        self.desktop.activate.side_effect = activate
        with (self.windows(), patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("helper.exe")),
              patch("skyfall.navigation.nav_process") as native):
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.work.navigate_named("Open Chrome settings", boundary=(77,900), stop=self.signal)
            native.run.assert_not_called()
            self.session.ink.confirm.assert_not_called()

    def test_confirmation_accepts_only_fixed_results(self):
        ink = Annotations(Mock())
        with patch.object(ink, "open"), patch.object(ink, "_send") as send:
            ink.confirm(9, 12, 14, "tasks", "present")
            send.assert_called_once_with("confirm 9 12 14 present Browser Task Manager")
            for action, state in (("preferences", "unavailable"), ("user text", "opened"), ("tasks", "verify")):
                with self.assertRaises(ProbeError):
                    ink.confirm(9, 12, 14, action, state)
            send.assert_called_once()
