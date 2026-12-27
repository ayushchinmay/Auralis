from contextlib import nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop, DispatchGuard
from skyfall.navigation import intent, navigate
from skyfall.ollama import ProbeError
from skyfall.preferences import installed_tags, prefer_tag
from skyfall.voice import guide_vocabulary


class BrowserNavigation(unittest.TestCase):
    def test_only_exact_browser_intents(self):
        for browser, image in (("chrome", "chrome"), ("edge", "msedge")):
            text = guide_vocabulary()["where is the task manager in " + browser]
            for phrase in [text, "Open task manager", "Where’s the browser task manager?",
                           "Where is the task manager in " + browser + "?"]:
                self.assertEqual(intent(phrase, image.upper() + ".exe"), (image, "tasks"))
            self.assertEqual(intent("Open browser settings", image + ".exe"), (image, "settings"))
            self.assertEqual(intent("Go to extensions", image + ".exe"), (image, "extensions"))
        self.assertEqual(intent("Where are my downloads?", "chrome.exe"), ("chrome", "downloads"))
        self.assertIsNone(intent("Open downloads", "msedge.exe"))
        for text in ("Show me how to open settings", "Open settings in Edge", "Do not open settings",
                     "Open chrome settings in Edge", "Open browser settings and reset",
                     "Open settings\n", "Where is the task manager in Windows?", "End process",
                     "Point to task manager", "Open passwords", "Open downloads then run", "", None):
            self.assertIsNone(intent(text, "chrome.exe"))
        self.assertIsNone(intent("Open settings", "unknown.exe"))

    def test_requires_selected_writable_window_and_batch_budget(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 2}}))
        work.check = Mock()
        work.check.image_name.return_value = "chrome.exe"
        work.pid, work.handle = 50, 100
        stop = ApprovalStop()

        def run():
            return work.navigate("Open task manager", boundary=(1, 2), stop=stop)

        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")), patch("skyfall.navigation.navigate") as native):
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                run()
            work.writable, work.handle = True, 0
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                run()
            work.handle = 100
            self.assertEqual(run().outcome, "abstain")
            stop.set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                run()
            native.assert_not_called()

    def test_no_retry_or_invented_success(self):
        for code, output, expected in [(0, b"opened\n", "opened"), (0, b"present", "present"),
                                       (1, b"opened", "unavailable"), (1, b"submenu", "submenu"),
                                       (0, b"verify", "verify"), (0, b"arbitrary text", "unavailable")]:
            guard = Mock()
            guard.signal.key = "a"*32
            with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
                  patch("skyfall.navigation.compiled_helper", return_value=nullcontext("helper.exe")),
                  patch("skyfall.navigation.subprocess") as process):
                process.run.return_value = SimpleNamespace(returncode=code, stdout=output)
                self.assertEqual(navigate(Mock(), 7, 9, ("chrome", "tasks"), (1, 2), ApprovalStop(), Mock()), expected)
                process.run.assert_called_once()
                self.assertEqual(process.run.call_args.args[0], ["helper.exe", "7", "9", "chrome", "tasks", "a"*32])

    def test_focus_change_only_to_target_and_no_new_input(self):
        for change in [(100, 7), (101, 5), (101, 7)]:
            guard = DispatchGuard((100, 7), target_focus=5)
            guard.sample = Mock(side_effect=[(100, 5), change, (100, 5)])
            guard.signal = Mock()
            guard.check()
            for _ in range(2):
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    guard.check()
            self.assertTrue(guard.stop.is_set())


class ModelChoices(unittest.TestCase):
    def test_inventory_only_local_tags_and_keep_fallbacks(self):
        with patch("skyfall.ollama.Ollama") as ctor:
            client = ctor.return_value
            client.models.return_value = {"example:2b": {}, "weird": {}, "hosted:cloud": {},
                                          "other:3b": {"remote_host": "example.org"}, "bad,tag:4b": {}}
            self.assertEqual(installed_tags({"url": "http://127.0.0.1:11434"}), ["example:2b"])
            client.models.assert_called_once_with("tags")
            client.call.assert_not_called()
        self.assertEqual(prefer_tag("old:1b, example:2b, final:4b", "example:2b"), "example:2b, old:1b, final:4b")
        with self.assertRaises(ValueError):
            prefer_tag("old:1b", "untrusted:cloud")
