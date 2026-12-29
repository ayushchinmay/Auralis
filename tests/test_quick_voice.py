"""An out-of-panel request still needs a fresh foreground grant."""

import time
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.panel import Panel
from skyfall.quick_voice import QuickVoice


class ShortcutGrantTests(TestCase):
    def setUp(self):
        self.p = p = QuickVoice()
        p.busy = p.voice_open = p.closing = p.drawing = False
        p.voice_focus = p.countdown = p.review_frame = None
        p.root = Mock()
        p.root.grab_current.return_value = None
        p.voice_shortcut = Mock(active=True)
        p.ask_mode, p.find_mode, p.view_mode = Mock(), Mock(), Mock()
        p.ask_mode.get.return_value = True
        p.find_mode.get.return_value = p.view_mode.get.return_value = False
        p.routine_scope = Mock(return_value=True)
        for key in ("cancel", "start_voice", "controls", "reset", "shortcut_toggle", "voice_title",
                    "voice_start", "voice_wake", "voice_detail", "voice_button"):
            setattr(p, key, Mock())
        self.prompt = self.enterContext(patch("skyfall.quick_voice.VoicePopup"))
        self.prompt.return_value.hwnd.return_value = 72
        self.prompt.return_value.visible.return_value = True
        self.sample = self.enterContext(patch("skyfall.quick_voice.input_boundary", return_value=(4, 51)))
        self.front = self.enterContext(patch("skyfall.quick_voice.bring_forward", return_value=False))
        self.ready = self.enterContext(patch("skyfall.quick_voice.ready_for_voice", return_value=True))

    def test_shortcut_cannot_enable_itself_or_bypass_conflict(self):
        p = self.p
        p.voice_shortcut = None
        with patch("skyfall.quick_voice.VoiceShortcut") as backend:
            p.toggle_voice_shortcut()
            backend.assert_not_called()
            p.voice_open = True
            backend.return_value.start.return_value = False
            p.toggle_voice_shortcut()
            backend.return_value.stop.assert_called_once()
        self.assertIsNone(p.voice_shortcut)
        p.root.after.assert_not_called()
        p.start_voice.assert_not_called()

    def test_no_preemption_or_crossing_into_a_different_window_scope(self):
        p = self.p
        for name in ("busy", "drawing", "closing", "voice_open", "countdown", "review_frame"):
            with patch.object(p, name, True):
                p.shortcut_pressed(51)
        p.routine_scope.return_value = False
        p.shortcut_pressed(51)
        p.routine_scope.return_value = True
        p.root.grab_current.return_value = object()
        p.shortcut_pressed(51)
        self.prompt.assert_not_called()
        self.front.assert_not_called()
        p.start_voice.assert_not_called()

    def test_foreign_focus_after_mapping_never_try_to_reclaim(self):
        self.sample.side_effect = [(2, 51), (3, 51), (4, 83)]
        self.p.shortcut_pressed(51)
        self.front.assert_not_called()
        self.p.cancel.assert_called_once()
        self.p.start_voice.assert_not_called()

    def test_windows_refusal_never_falls_back_to_another_handle(self):
        self.p.shortcut_pressed(51)
        self.front.assert_called_once_with(72)
        self.p.cancel.assert_called_once()
        self.p.start_voice.assert_not_called()

    def test_held_keys_expire_and_late_callbacks_never_grant_audio(self):
        p = self.p
        popup = p.shortcut_popup = self.prompt.return_value
        self.sample.return_value = (4, 72)
        self.ready.return_value = False
        p.await_shortcut_release(popup, time.monotonic() + 10)
        p.root.after.assert_called_once()
        p.await_shortcut_release(popup, time.monotonic() - 1)
        p.cancel.assert_called_once()
        p.finish_shortcut()
        self.ready.return_value = True
        p.await_shortcut_release(popup, time.monotonic() + 10)
        p.start_voice.assert_not_called()

    def test_hidden_prompt_or_new_input_invalidates_final_grant(self):
        p = self.p
        p.voice_open = True
        popup = p.shortcut_popup = self.prompt.return_value
        with patch("skyfall.panel.input_boundary", return_value=(7, 72)):
            Panel.start_voice(p, shortcut_origin=(6, 72))
            Panel.start_voice(p, shortcut_origin=(7, 72), wake=True)
            popup.visible.return_value = False
            Panel.start_voice(p, shortcut_origin=(7, 72))
        self.assertEqual(p.cancel.call_count, 3)
        self.assertIsNone(p.voice_focus)

    def test_handoff_retires_topmost_prompt_without_raising_panel(self):
        p = self.p
        p.busy = True
        popup = p.shortcut_popup = self.prompt.return_value
        p.voice_shortcut.take.return_value = 51
        p.poll_voice_shortcut()
        popup.close.assert_called_once()
        p.root.deiconify.assert_not_called()
        p.start_voice.assert_not_called()
