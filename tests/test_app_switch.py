from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import app_switch, panel, voice
from skyfall.ollama import ProbeError


class SwitchTests(unittest.TestCase):
    def test_named_typed_and_spoken_grammar(self):
        p = Mock(target_image=None)
        p.ask_mode.get.return_value = True
        p.work.pid = p.work.check = p.work.tool_context = p.work.tab_context = None
        p.pid_text.get.return_value = ""
        p.ai.get.return_value = False
        phrases = voice.vocabulary(False, ask=True, browser="named")
        words = app_switch.voice_commands()
        self.assertEqual(set(words.values()), {"Switch to " + name for name in app_switch.APPS})
        with patch.object(panel, "os", SimpleNamespace(name="nt")):
            for spoken, cmd in words.items():
                self.assertEqual(phrases[spoken], cmd)
                self.assertEqual(app_switch.request(spoken), app_switch.request(cmd))
                p.text.get.return_value = cmd
                self.assertEqual(panel.Panel.navigation_action(p), "Switch app", cmd)
        self.assertEqual(app_switch.request("Bring Fusion 360 to the front"), "Autodesk Fusion")
        for text in ("Start Steam", "Switch to GitHub tab in Chrome", "Switch to Chrome and close",
                     "switch to steam.exe", "Switch to Photoshop\n", "Switch to Chrome then type hello"):
            self.assertIsNone(app_switch.request(text))

    def setUp(self):
        self.stop = Event()
        self.desktop = Mock()
        self.desktop.folder.return_value = r"C:\Program Files"
        self.row = (123456789, 44, 3)
        self.desktop.roots.return_value = [self.row]
        self.check = Mock()
        self.check.image_path.return_value = r"C:\Program Files\Image-Line\FL Studio 26\FL64.exe"
        self.guard = Mock(boundary=(11, 22))
        self.focus = Mock()
        self.work = SimpleNamespace(pid=None, check=None)

    def switch(self):
        with (patch.object(app_switch, "os", SimpleNamespace(name="nt", getpid=lambda: 99)),
              patch.object(app_switch.named_window, "Desktop", return_value=self.desktop),
              patch.object(app_switch.target, "caller", return_value=nullcontext(Mock())),
              patch.object(app_switch.target, "bind", side_effect=lambda *_: nullcontext(self.check)),
              patch.object(app_switch, "DispatchGuard", return_value=nullcontext(self.guard)),
              patch.object(app_switch.named_window, "focus_window", self.focus)):
            return app_switch.run(self.work, "Switch to FL Studio", (11, 22), self.stop)

    def test_requires_unique_stable_window(self):
        for second, reason in (([], "switch_missing"), ([self.row, (123456789, 45, 3)], "named_ambiguous"),
                               ([(123456789, 44, 4)], "named_changed")):
            self.desktop.roots.side_effect = [[self.row], second]
            with self.assertRaisesRegex(ProbeError, reason):
                self.switch()
        self.focus.assert_not_called()

    def test_untrusted_location_hidden_and_interrupted(self):
        self.check.image_path.return_value = r"C:\Program Files Fake\FL64.exe"
        with self.assertRaisesRegex(ProbeError, "named_unavailable"):
            self.switch()
        self.check.image_path.return_value = r"C:\Program Files\Image-Line\FL64.exe"
        self.desktop.ready.return_value = False
        with self.assertRaisesRegex(ProbeError, "named_hidden"):
            self.switch()
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.switch()
        self.focus.assert_not_called()

    def test_verifies_after_focus_and_never_retries(self):
        self.focus.side_effect = lambda *args: setattr(self.guard, "boundary", (11, 44))
        self.desktop.roots.side_effect = [[self.row], [self.row], []]
        with self.assertRaisesRegex(ProbeError, "switch_missing"):
            self.switch()
        self.focus.assert_called_once()
