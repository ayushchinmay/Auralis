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
              patch("subprocess.CREATE_NO_WINDOW", 0, create=True), patch("subprocess.run") as probe,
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
              patch("skyfall.navigation.subprocess") as native):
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
