"""PowerToys request boundaries. Never start the real application."""
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch

from skyfall import audit, powertoys as pt, settings_intent, voice
from skyfall.annotations import TaskBadge
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


class PowerToysRequests(TestCase):
    def test_catalog_and_explicit_scope(self):
        for key, module in pt.MODULES.items():
            with self.subTest(key=key):
                self.assertEqual(pt.request(module.command), key)
                self.assertEqual(pt.request("Where is the " + module.heading + " in Power Toys?"), key)
                self.assertEqual(pt.request("Show me " + module.spoken + " in PowerToys settings"), key)
        self.assertEqual(pt.request("Where can I remap a key in PowerToys?"), "KBM")
        self.assertEqual(pt.request("Open Microsoft PowerToys Fancy Zones"), "FancyZones")
        self.assertEqual(pt.request("Open PowerToys Run settings"), "PowerLauncher")
        self.assertEqual(pt.request("Where can I customize window layouts in PowerToys?"), "FancyZones")
        for bad in (None, 42, "Open PowerToys Run", "Open Keyboard Manager", "Enable FancyZones in PowerToys",
                    "Open PowerToys", "Open PowerToys.exe --open-settings=KBM", "Open PowerToys KBM",
                    "PowerToys → FancyZones", "Open FancyZones in PowerToys\n", "Open Awake in PowerToys then reboot",
                    "Open PowerToys settings > Save", "Change my keyboard shortcuts in PowerToys",
                    "Open the PowerToys docs", "Open Keyboard Manager settings in Chrome",
                    "Open PowerToys settings in Edge", "Open PowerToys Color Picker; start", "a"*161):
            with self.subTest(bad=bad):
                self.assertIsNone(pt.request(bad))

    def test_speech_and_questions_resolve_without_ai(self):
        named = voice.vocabulary(False, ask=True, browser="named")
        for phrase, text in pt.vocabulary().items():
            self.assertEqual(named[phrase], text)
            self.assertEqual(pt.request(phrase), pt.request(text))
            self.assertIn(pt.request(text), pt.MODULES)
        self.assertFalse(set(pt.vocabulary()).intersection(voice.vocabulary(False, ask=True, browser="desktop-tabs")))

    def test_picked_window_never_grants_named_settings(self):
        work = Workspace(Mock())
        text = "Where can I remap keys in PowerToys?"
        with patch.object(pt, "navigate", return_value="verified") as go:
            work.pid = 123
            with self.assertRaises(ProbeError):
                work.open_windows_settings(text, boundary=(1, 2), stop=Event())
            go.assert_not_called()
            work.pid, work.app_replay = None, "old"
            result = work.open_windows_settings(text, boundary=(1, 2), stop=Event(), ai=True)
            self.assertEqual(go.call_args.args[1], "KBM")
            self.assertIn("Keyboard Manager", result.detail)
            work.session.model_call.assert_not_called()
            self.assertIsNone(work.app_replay)
            self.assertEqual(audit.public_row(work.session.run.emit.call_args.args[0]),
                             {"event": "windows_settings", "status": "verified"})


    def test_closed_questions_and_verified_only_replay(self):
        session, router, stop, guard = Mock(), Mock(), Event(), Mock()
        session.model_call.side_effect = lambda compute, check: compute()
        session._infer.side_effect = lambda route: route(router)
        work = Workspace(session)
        text = "How can I arrange windows in a grid in PowerToys?"
        goal = settings_intent.question(text)
        self.assertTrue(goal.tools)
        self.assertNotEqual(goal.key, settings_intent.Question(goal.phrase, goal.choices).key)
        for bad in ("How can I arrange windows in a grid?", "Where can I preview a private file in PowerToys?",
                    "Where can I remap a key in PowerToys?", "Where can I read password text in PowerToys?",
                    "How can I arrange keyboard shortcuts and windows in PowerToys?",
                    "How can I resize a photo in PowerToys and send it?", text+"\n"):
            self.assertIsNone(settings_intent.question(bad), bad)

        def ask(ai=True):
            return work.open_windows_settings(text, boundary=(7, 90), stop=stop, ai=ai)

        with (patch("skyfall.interruption.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.settings_navigation.navigate") as windows,
              patch.object(pt, "navigate", return_value="verified") as go):
            self.assertEqual(ask(False).outcome, "abstain")
            router.choose.assert_not_called()
            for invalid in ("abstain", "FancyZones", "--open-settings=KBM", "page4", None, ["page1"]):
                router.choose.return_value = invalid, 1
                self.assertEqual(ask().outcome, "abstain")
            go.assert_not_called()
            router.choose.return_value = "page1", 1
            self.assertTrue(ask().inferred)
            prompt, choices = router.choose.call_args.args
            self.assertEqual(choices, ["page1", "page2", "page3", "abstain"])
            self.assertNotIn("--open-settings", prompt)
            self.assertEqual(work.windows_meanings, {goal.key: "FancyZones"})
            go.assert_called_once_with(session.run, "FancyZones", stop, (7, 90))
            router.reset_mock()
            go.return_value = "uncertain"
            self.assertFalse(ask().inferred)
            router.choose.assert_not_called()
            self.assertFalse(work.windows_meanings)
            guard.check.side_effect = ProbeError("tabs_cancelled")
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                ask()
            self.assertEqual(go.call_count, 2)
            windows.assert_not_called()

    def test_page_badge_reports_verified_only_for_confirmed_destinations(self):
        work = Workspace(Mock())
        badge = work.session.task_badge = TaskBadge(work.session.run)
        with (patch.object(badge, "_queue") as queue, patch.object(pt, "navigate") as go,
              patch("skyfall.settings_navigation.navigate", return_value="accepted")):
            for status, last in (("verified", "verified"), ("inactive", "check"),
                                 ("uncertain", "check"), ("cancelled", "stopped")):
                go.return_value = status
                work.open_windows_settings("Open PowerToys Awake", boundary=(7, 90), stop=Event())
                self.assertEqual(queue.call_args_list, [call("task 7 1 1 running PowerToys"),
                                                       call(f"task 7 1 1 {last} PowerToys")])
                queue.reset_mock()
            work.open_windows_settings("Open Windows Sound settings", boundary=(7, 90), stop=Event())
            self.assertEqual(queue.call_args_list, [call("task 7 1 1 running Windows Settings"),
                                                   call("task 7 1 1 check Windows Settings")])
            queue.reset_mock()
            badge.post(7, 1, 2, "PowerToys", "running")
            badge.post(7, 1, 1, "PowerToys Awake", "verified")
            queue.assert_not_called()

    def test_both_program_images_require_signed_product_identity(self):
        desktop = Mock()
        desktop.folder.return_value = Path("Programs")
        actual = [("powertoys.exe", "powertoys"), ("powertoys.settings.dll", "powertoys")]
        with (patch.object(pt.win_trust, "locked_image", side_effect=lambda path: nullcontext(path)),
              patch.object(pt.win_trust, "publisher", return_value=pt.launch.MS) as publisher,
              patch.object(pt.win_trust, "version_identity") as identity):
            identity.side_effect = actual
            with pt._images(desktop) as (runner, settings):
                self.assertEqual(runner, Path("Programs/PowerToys/PowerToys.exe"))
                self.assertEqual(settings, runner.parent/"WinUI3Apps/PowerToys.Settings.exe")
            for bad in ([actual[0], ("wrong.dll", "powertoys")], [("powertoys.exe", "another")]):
                identity.side_effect = bad
                with self.assertRaisesRegex(ProbeError, "launch_untrusted"), pt._images(desktop):
                    self.fail("incorrect image accepted")
            identity.side_effect = actual
            publisher.side_effect = [pt.launch.MS, "other"]
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"), pt._images(desktop):
                self.fail("incorrect signer accepted")


class PowerToysDispatch(TestCase):
    def setUp(self):
        self.run, self.stop = Mock(), Event()
        self.boundary = 70, 123
        self.tray = (81, 234, 42)
        self.runner = Path("PowerToys") / "PowerToys.exe"
        self.settings = self.runner.parent / "WinUI3Apps/PowerToys.Settings.exe"
        self.desktop = Mock()
        self.desktop.roots.return_value = [self.tray]
        self.desktop.identity.side_effect = lambda hwnd, ref: setattr(ref._obj, "value", 82) or 123
        self.tray_check, self.settings_check = Mock(), Mock()
        self.tray_check.image_path.return_value = str(self.runner)
        self.settings_check.image_path.return_value = str(self.settings)
        self.enterContext(patch.object(pt, "os", SimpleNamespace(name="nt")))
        self.enterContext(patch.object(pt.named_window, "Desktop", return_value=self.desktop))
        self.images = self.enterContext(patch.object(pt, "_images", return_value=nullcontext((self.runner, self.settings))))
        self.enterContext(patch.object(pt.target, "caller", return_value=nullcontext(Mock())))
        self.bind = self.enterContext(patch.object(pt.target, "bind", side_effect=lambda pid, h:
            nullcontext(self.tray_check if pid == 81 else self.settings_check)))
        self.guards = self.enterContext(patch.object(pt, "DispatchGuard", return_value=nullcontext(Mock())))
        self.sample = self.enterContext(patch.object(pt, "input_boundary", side_effect=[self.boundary, (70, 345)]))
        self.enterContext(patch.object(pt, "compiled_helper", return_value=nullcontext("test.exe")))
        self.receive = Mock(side_effect=["verified", None])
        self.helper = self.enterContext(patch.object(pt, "helper_process", return_value=nullcontext((Mock(), self.receive))))
        self.spawn = self.enterContext(patch.object(pt.subprocess, "Popen"))

    def perform(self):
        return pt.navigate(self.run, "KBM", self.stop, self.boundary)

    def test_one_fixed_command_and_pinned_heading(self):
        self.assertEqual(self.perform(), "verified")
        self.spawn.assert_called_once()
        self.assertEqual(self.spawn.call_args.args[0], [str(self.runner), "--open-settings=KBM"])
        self.assertIs(self.spawn.call_args.kwargs["shell"], False)
        self.assertEqual(self.spawn.call_args.kwargs["cwd"], str(self.runner.parent))
        self.assertEqual(self.guards.call_args_list, [call(self.boundary, self.stop), call((70, 345), self.stop)])
        self.assertEqual(self.bind.call_args_list, [call(81, 234), call(82, 345)])
        self.helper.assert_called_once_with("test.exe", "powertoys", "82", "345", "70", "Keyboard Manager",
                                            run=self.run)
        self.spawn.return_value.terminate.assert_not_called()

    def test_inactive_ambiguous_changed_and_wrong_runner(self):
        self.desktop.roots.return_value = []
        self.assertEqual(self.perform(), "inactive")
        self.images.assert_not_called()
        self.desktop.roots.return_value = [self.tray, self.tray]
        self.assertEqual(self.perform(), "unavailable")
        self.desktop.roots.side_effect = [[self.tray], [(81, 237, 42)], [self.tray]]
        self.assertEqual(self.perform(), "cancelled")
        self.tray_check.image_path.return_value = "other.exe"
        self.assertEqual(self.perform(), "unavailable")
        self.spawn.assert_not_called()

    def test_identity_approval_and_cancellation(self):
        for key, approval in (("KBM --other", self.boundary), ("KBM", (False, 123)), ("KBM", None),
                              ("KBM", (70, 0)), ("KBM", (70, 2**63))):
            with self.assertRaises(ProbeError):
                pt.navigate(self.run, key, self.stop, approval)
        self.sample.side_effect = [(71, 123)]
        self.assertEqual(self.perform(), "cancelled")
        self.stop.set()
        self.assertEqual(self.perform(), "cancelled")
        self.spawn.assert_not_called()

    def test_changed_input_or_wrong_foreground_stops_observation(self):
        self.sample.side_effect = [self.boundary, (71, 345), self.boundary, (70, 345)]
        self.assertEqual(self.perform(), "cancelled")
        self.settings_check.image_path.return_value = "other.exe"
        self.assertEqual(self.perform(), "uncertain")
        self.helper.assert_not_called()
        self.assertEqual(self.spawn.call_count, 2)

    def test_no_retry_after_uncertain_dispatch(self):
        for response in ("accepted", "unavailable", "verified extra", "", ProbeError("native_timeout")):
            with self.subTest(response=response):
                self.sample.side_effect = [self.boundary, (70, 345)]
                self.receive.side_effect = [response, None]
                self.spawn.reset_mock()
                self.assertEqual(self.perform(), "uncertain")
                self.spawn.assert_called_once()
                self.assertNotIn("confirmed", pt.outcome("KBM", "uncertain")[0].lower())
