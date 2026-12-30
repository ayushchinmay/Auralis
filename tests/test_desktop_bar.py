from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import launch, parakeet_cpu, settings_pages, paint_drawing
from skyfall.desktop_bar import DesktopBar, listen, normalize
from skyfall.ollama import ProbeError


class BarTests(TestCase):
    def test_capture_does_not_wait_for_decoder(self):
        second = Event()
        def stream(*args):
            yield b"first"
            second.set()
            yield b"second"
        def decode(pcm):
            self.assertTrue(second.wait(1))
            return pcm.decode()
        spoken = []
        with patch.object(parakeet_cpu, "hear", stream):
            listen(None, 42, Event(), lambda *args: spoken.append(args), decode)
        self.assertEqual([e[1] for e in spoken if e[0] == "text"], ["first", "second"])

    def test_model_geometry_is_data_only(self):
        rows = "outline: rect(10,20,60,80)\nwheel: circle(18,70,6)\nlink: line(10,20,25,35)"
        strokes = paint_drawing.geometry(rows)
        self.assertEqual(len(strokes), 3)
        self.assertEqual(strokes[0], [10,20,60,20,60,80,10,80,10,20])
        for invalid in ("run: shell(1,2,3)", "oops: line(0,0,104,5)", "a: polyline(5,4,1)"):
            with self.assertRaises(ProbeError):
                paint_drawing.geometry(invalid)

    def test_model_plans_are_validated_against_live_apps(self):
        from skyfall.desktop_agent import plan
        router = Mock(request={"options": {}})
        def ask(action, app, text):
            import json
            router._generate.return_value = ({"done": True, "response": json.dumps(
                {"steps": [dict(action=action, app=app)]})}, 0)
            return plan(router, text, ["customeditor"], None)
        self.assertEqual(ask("switch", "customeditor", "take me back to my editor"),
                         [("switch", "customeditor")])
        self.assertEqual(ask("close", "mspaint", "close paint"), [("close", "mspaint")])
        self.assertEqual(ask("close", "mspaint", "close Chrome"), [])
        for words in ("open Paint", "don't close paint", "close all Paint windows"):
            with self.assertRaises(ProbeError):
                ask("close", "mspaint", words)
        with self.assertRaises(ProbeError):
            ask("draw", "mspaint", "Open Paint")
        for action, app in (("shell", "chrome"), ("open", "unknown")):
            with self.assertRaises(ProbeError):
                ask(action, app, "launch something")

    def test_cancel_drops_queued_commands_and_revokes_ticket(self):
        bar = DesktopBar.__new__(DesktopBar)
        bar.direct, bar.phrase = True, "Hey cursor"
        bar.panel = Mock(busy=True)
        bar.followups = []
        bar.notify = Mock()
        ticket = bar.ticket = Event()
        bar.voice_command("draw a house")
        self.assertTrue(bar.followups)
        bar.voice_command("stop")
        self.assertFalse(bar.followups)
        self.assertTrue(ticket.is_set())
        self.assertFalse(bar.direct)
        bar.panel.cancel.assert_called_once()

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
