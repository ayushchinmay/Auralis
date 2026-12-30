from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import launch, parakeet_cpu, settings_pages
from skyfall.desktop_bar import normalize
from skyfall.ollama import ProbeError


class BarTests(TestCase):
    def test_wake_then_command_one_utterance(self):
        for phrase in ("Hey cursor open Paint", "Hey Cursor, open Paint.", "Hey cursor... open paint!"):
            self.assertEqual(launch.request(normalize(parakeet_cpu.command(phrase))), ("mspaint", ""))
        self.assertIsNone(parakeet_cpu.command("Open Paint"))
        self.assertIsNone(parakeet_cpu.command("They said hey cursor, open Paint"))
        self.assertEqual(parakeet_cpu.command("Hey cursor"), "")
        self.assertEqual(parakeet_cpu.command("Open Paint", direct=True), "Open Paint")
        self.assertEqual(parakeet_cpu.command("Good morning, open Chrome", "Good morning"), "open Chrome")

    def test_no_partial_start(self):
        self.assertIsNone(launch.request(normalize("Open Paint and delete a file")))
        self.assertEqual(normalize("Open Chrome then visit YouTube"), "Open YouTube in Chrome")
        self.assertEqual(settings_pages.request(normalize("show my RAM")).uri, "ms-settings:about")

    def simulate(self, samples, activate):
        path = Path("mspaint.exe")
        with patch.object(launch.named_window, "Desktop"), \
             patch.object(launch.target, "caller", return_value=nullcontext(Mock())), \
             patch.object(launch, "executable", return_value=nullcontext(path)), \
             patch.object(launch.named_window, "_single", side_effect=[ProbeError("named_missing"), (88, 99, 1)]), \
             patch.object(launch.store_apps, "manager", return_value=nullcontext(activate)), \
             patch.object(launch.store_apps, "path", return_value=str(path)), \
             patch.object(launch, "input_boundary", side_effect=samples):
            return launch.open_only("mspaint", 42, Event())

    def test_mouse_motion_during_one_app_launch_and_focus_transfer(self):
        activate = Mock(return_value=88)
        self.assertEqual(self.simulate([(100, 42), (105, 42), (120, 99)], activate), "Paint")
        activate.assert_called_once_with("mspaint")

    def test_focus_loss_before_dispatch_still_stops(self):
        activate = Mock()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.simulate([(100, 42), (105, 78)], activate)
        activate.assert_not_called()
