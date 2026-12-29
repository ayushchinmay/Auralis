"""Voice prompt behavior without starting a UI, microphone or keyboard hook."""

import tkinter as tk
from unittest import TestCase
from unittest.mock import Mock

from skyfall.voice import vocabulary
from skyfall.voice_popup import VoicePopup, _position, _STAGES


class VoicePopupTests(TestCase):
    def test_positions_are_relative_to_the_monitor_work_area(self):
        self.assertEqual(_position((-1920, 60, 0, 1080), 440, 78, 1), (-1180, 84))
        self.assertEqual(_position((60, -1440, 2620, 0), 880, 156, 2), (900, -1392))
        self.assertEqual(_position((0, 0, 440, 80), 440, 78, 1.25), (0, 2))
        for size in ((441, 78), (440, 81)):
            with self.assertRaises(ValueError):
                _position((0, 0, 440, 80), *size, 1)

    def test_only_live_stage_uses_warm_mic_and_example(self):
        popup = VoicePopup(Mock(), Mock())
        popup.win = Mock()
        popup._icon, popup._title, popup._detail, popup._button = (Mock() for _ in range(4))
        for name in ("release", "preparing", "listening", "processing", "working", "cancelling"):
            popup.stage(name)
            title, detail = _STAGES[name]
            self.assertEqual(popup._title.configure.call_args.kwargs["text"], title)
            self.assertEqual(popup._detail.configure.call_args.kwargs["text"], detail)
            self.assertEqual("Chrome" in detail, name == "listening")
            warm = popup._icon.itemconfigure.call_args.kwargs["outline"] == "#ffa88a"
            self.assertEqual(warm, name == "listening")
        example = _STAGES["listening"][1].split("“")[1].split("”")[0].lower()
        self.assertIn(example, vocabulary(False, ask=True, browser="named"))

    def test_escape_and_cancel_share_one_callback_and_ignore_late_stages(self):
        cancel = Mock()
        popup = VoicePopup(Mock(), cancel)
        popup.stage("preparing")
        self.assertFalse(popup.visible())
        with self.assertRaises(RuntimeError):
            popup.hwnd()
        popup.win = window = Mock()
        popup._icon, popup._title, popup._detail, popup._button = (Mock() for _ in range(4))
        self.assertEqual(popup._stop(Mock()), "break")
        popup._stop()
        popup.stage("listening")
        self.assertEqual(popup._stage, "cancelling")
        cancel.assert_called_once_with()
        popup._button.configure.assert_called_once_with(state="disabled")
        window.destroy.side_effect = tk.TclError("owner already closed")
        popup.close()
        popup.close()
        popup.stage("working")
        self.assertFalse(popup.visible())
        window.destroy.assert_called_once_with()
