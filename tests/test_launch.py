"""A startup grant is a single, fixed application. No user paths or arguments."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import app_sequence, guide_topics, launch, named_window, web_guides, websites, win_trust, workspace_plan
from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.interruption import ApprovalStop
from skyfall.navigation import plan
from skyfall.ollama import ProbeError
from skyfall.voice import documentation_commands, guide_questions, vocabulary, grammar_frame


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.work = Workspace(self.session)
        self.stop = ApprovalStop()
        self.boundary = (33, 77)
        self.nt = SimpleNamespace(name="nt")

    def run_command(self, text, *, allow=True, ai=False):
        with patch("skyfall.ask.os", self.nt):
            return self.work.navigate_named(text, boundary=self.boundary, stop=self.stop,
                                            allow_start=allow, ai=ai)

    def test_complete_commands_and_voice(self):
        self.assertEqual(set(launch.CATALOG), set(named_window.WINDOWS_APPS))
        phrases = vocabulary(False, ask=True, browser="named")
        self.assertLessEqual(len(grammar_frame(phrases)), 72*1024 + 4)
        for key, program in launch.CATALOG.items():
            self.assertEqual(launch.request(phrases["open " + program.spoken]), (key, ""))
            self.assertEqual(launch.request("Please launch "+program.title+"."), (key,""))
        self.assertEqual(launch.request("Open Microsoft Word"), ("winword",""))
        self.assertEqual(launch.request("Start Chrome."), ("chrome",""))
        self.assertEqual(launch.request("Start File Explorer"), ("explorer",""))
        self.assertEqual(launch.request("Open VS Code then open Search then Problems"),
                         ("code", "open search then problems"))
        docs = documentation_commands("named")
        questions = guide_questions("named")
        for phrase, draft in phrases.items():
            if phrase in docs:
                # A spoken guide chain must require the separate website grant.
                self.assertIsInstance(websites.request(draft), web_guides.Guide, phrase)
                self.assertIsNone(launch.request(draft), phrase)
            elif phrase in questions:
                # Even a multi-step spoken question must go through link review.
                self.assertIsInstance(websites.request(draft), guide_topics.Discovery, phrase)
                self.assertIsNone(launch.request(draft), phrase)
                self.assertEqual(workspace_plan.parse(draft), (), phrase)
            elif draft in workspace_plan.LAUNCH_SPOKEN:
                self.assertIsNone(launch.request(draft), phrase)
                self.assertIsNone(websites.request(draft), phrase)
                steps = workspace_plan.parse(draft)
                self.assertTrue(workspace_plan.hands_free(steps, True), phrase)
                self.assertFalse(workspace_plan.hands_free(steps, False), phrase)
                for step in steps:
                    self.assertTrue(step.routes(), phrase)
                    self.assertTrue(all(owner == step.app for owner, _ in step.routes()), phrase)
            elif phrase in ("open downloads in chrome then select the newest p d f in downloads",
                            "open chrome to investigate missing downloads then find newest p d f in downloads",
                            "open chrome then show me my latest screenshot"):
                self.assertIsNone(launch.request(draft), phrase)
                self.assertIsNone(websites.request(draft), phrase)
                first, last = app_sequence.parse(draft)
                self.assertEqual((first.app, last.app), ("chrome", "explorer"), phrase)
                self.assertIsNotNone(last.file_goal, phrase)
                self.assertTrue(last.explicit, phrase)
            elif " then switch back to " in phrase:
                self.assertIsNone(launch.request(draft), phrase)
                self.assertIsNone(websites.request(draft), phrase)
                first, second, back = app_sequence.parse(draft)
                self.assertTrue(first.explicit and second.explicit and first.app != second.app, phrase)
                if " and open " in phrase:
                    topic = phrase.rsplit(" and open ", 1)[1]
                    key = {"downloads": "downloads", "search": "find", "problems": "problems",
                           "source control": "scm", "extensions": "extensions"}[topic]
                    self.assertEqual(back, app_sequence.Step(first.app, "Open " + topic.title(), returning=True), phrase)
                    self.assertEqual(back.routes(), ((first.app, key),), phrase)
                else:
                    self.assertEqual(back, app_sequence.Step(first.app, returning=True), phrase)
            elif phrase.startswith("open ") and " then " in phrase:
                app, command = launch.request(draft)
                self.assertTrue(plan(command, app+".exe"))
        self.assertNotIn("open word", vocabulary(False, ask=True, browser="chrome.exe"))

    def test_no_free_form_arguments_or_implicit_partial_launch(self):
        for text in ("Open chrome.exe", "Open Chrome --help", "Open Chrome https://example.org",
                     "Open Word then save", "Open Edge and open settings in Chrome",
                     "Open Word and Excel", "Open Chrome then delete downloads", "Open notepad.exe",
                     "Open VS Code then run task", "Open Word\n", "Launch calculator", "open command prompt",
                     "start excel /safe", "Open ...", "please launch Chrome;exit", "open chrome and open passwords",
                     "Open Chrome then open settings then remove account", "Open powershell", "", 7):
            self.assertIsNone(launch.request(text), text)

    def test_signed_file_must_match_both_publisher_and_product(self):
        with (patch.object(win_trust, "publisher", return_value="Microsoft Corporation") as publisher,
              patch.object(win_trust, "version_identity", return_value=("excel.exe","microsoft office")) as metadata):
            self.assertTrue(launch.verified("excel", Path("excel.exe"), 123))
            self.assertFalse(launch.verified("winword", Path("winword.exe"), 123))
            metadata.return_value = ("excel.exe", "other application")
            self.assertFalse(launch.verified("excel", Path("excel.exe"), 123))
            metadata.reset_mock()
            publisher.return_value = None
            self.assertFalse(launch.verified("excel", Path("excel.exe"), 123))
            metadata.assert_not_called()

    def test_startup_needs_absence_and_exact_permission(self):
        for reason in ("named_ambiguous", "named_hidden", "tabs_window", "named_changed", "named_missing"):
            for grant in (True, False, 1):
                if reason == "named_missing" and grant is True:
                    continue
                with (patch.object(named_window,"select", side_effect=ProbeError(reason)),
                      patch.object(launch,"start") as start, self.assertRaisesRegex(ProbeError,reason)):
                    self.run_command("Open Chrome", allow=grant)
                start.assert_not_called()
        self.stop.set()
        with patch.object(launch,"acquire") as acquire, self.assertRaisesRegex(ProbeError,"tabs_cancelled"):
            self.run_command("Open Chrome")
        acquire.assert_not_called()

    def test_no_start_for_model_abstention_or_excess_cost(self):
        self.session.model_call.return_value = None
        with (patch.object(launch,"start") as start, patch.object(named_window, "select") as select,
              patch("skyfall.interruption.DispatchGuard", return_value=nullcontext(Mock()))):
            reply = self.run_command("Where can I change keys in VS Code?", ai=True)
            self.assertEqual(reply.outcome, "abstain")
            select.assert_not_called()
            self.session.config["safety"]["max_batch"] = 2
            self.assertEqual(self.run_command("Open Chrome then open task manager").outcome, "abstain")
            select.assert_not_called()
            self.session.config["safety"]["max_batch"] = 3
            select.side_effect = ProbeError("named_missing")
            with self.assertRaisesRegex(ProbeError,"named_missing"):
                self.run_command("Open Chrome then open task manager")
            start.assert_not_called()

    def test_mismatched_handoff_and_disappearing_target_never_repeat_start(self):
        for second in (nullcontext((2,8,Mock(),Mock())), ProbeError("named_missing")):
            with (patch.object(launch, "start", return_value=(1,8,14)) as start,
                  patch.object(named_window, "select", side_effect=[ProbeError("named_missing"),second]),
                  patch("skyfall.navigation.navigate_many") as dispatch, self.assertRaises(ProbeError)):
                self.run_command("Open Chrome and open settings")
            start.assert_called_once()
            dispatch.assert_not_called()
        with (patch.object(launch, "start") as start, patch.object(named_window,"select",
              return_value=nullcontext((2,4,Mock(),Mock()))), self.assertRaisesRegex(ProbeError,"named_missing")):
            with launch.acquire("chrome", self.boundary, self.stop, allow_start=True):
                raise ProbeError("named_missing")
        start.assert_not_called()

    def test_fixed_executable_never_gets_user_arguments(self):
        path = Path("Test Directory") / "Code.exe"
        with (patch("skyfall.launch.subprocess.Popen") as spawn,
              patch.dict(launch.os.environ, {"ELECTRON_RUN_AS_NODE":"1", "NODE_OPTIONS":"ignored"})):
            launch._spawn(path)
            self.assertEqual(spawn.call_args.args[0], [str(path)])
            options = spawn.call_args.kwargs
            self.assertEqual(options["executable"], str(path))
            self.assertEqual(options["cwd"], str(path.parent))
            self.assertFalse(options["shell"])
            self.assertNotIn("NODE_OPTIONS", options["env"])
            self.assertNotIn("ELECTRON_RUN_AS_NODE", options["env"])

    def test_input_or_unknown_pid_during_startup_stops(self):
        with patch.object(launch,"input_boundary", return_value=(34,77)), self.assertRaisesRegex(ProbeError,"tabs_cancelled"):
            launch._wait(Mock(), "chrome", Path("chrome.exe"), {100}, self.boundary, self.stop)
        with (patch.object(launch,"input_boundary",return_value=self.boundary),
              patch.object(named_window,"_single",return_value=(2,3,4)),
              self.assertRaisesRegex(ProbeError,"launch_handoff")):
            launch._wait(Mock(),"chrome", Path("chrome.exe"),{100},self.boundary,self.stop)
        self.assertEqual(public_row(dict(event="application", application="private", status="opened")),
                         {"event":"application","status":"verified"})

    def test_late_window_can_settle_but_missing_or_unstable_window_times_out(self):
        for mode, expected in (("late", 15.2), ("missing", 15), ("unstable", 30), ("input", 15.1)):
            with self.subTest(mode=mode):
                clock = [0]
                stop = Mock()
                stop.is_set.return_value = False
                stop.wait.side_effect = lambda delay: clock.__setitem__(0, clock[0]+delay)

                def sample():
                    return (34, 77) if mode == "input" and clock[0] > 15.1 else self.boundary

                def window(*args):
                    if mode == "missing" or clock[0] < 14.95:
                        raise ProbeError("named_missing")
                    return (100, int(clock[0]*100) if mode == "unstable" else 99, 1)

                with (patch.object(launch, "time", SimpleNamespace(monotonic=lambda: clock[0])),
                      patch.object(launch, "input_boundary", sample), patch.object(named_window, "_single", window)):
                    args = Mock(), "code", Path("Code.exe"), {100}, self.boundary, stop
                    if mode == "late":
                        self.assertEqual(launch._wait(*args), (100, 99, 1))
                    else:
                        with self.assertRaisesRegex(ProbeError, "tabs_cancelled" if mode == "input" else "launch_timeout"):
                            launch._wait(*args)
                    self.assertAlmostEqual(clock[0], expected, delta=.1)
