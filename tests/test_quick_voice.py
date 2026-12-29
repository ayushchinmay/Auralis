"""An out-of-panel request still needs a fresh foreground grant."""

import time
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.quick_voice import QuickVoice


class ShortcutGrantTests(TestCase):
    def setUp(self):
        self.p = p = QuickVoice()
        p.busy = p.voice_open = p.closing = p.drawing = False
        p.voice_focus = p.countdown = p.review_frame = None
        p.root = Mock()
        p.work = Mock(sudoku_target=None)
        self.capture = self.enterContext(patch("skyfall.quick_voice.voice_target.capture", return_value=None))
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
        self.sample.side_effect = [(2, 51), (3, 51), (4, 51), (4, 83)]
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

    def test_escape_during_focus_transfer_cancels_both_shortcut_modes(self):
        p = self.p
        self.sample.return_value = (4, 72)
        self.ready.return_value = None
        for kind in ("type", "voice"):
            p.shortcut_kind = kind
            popup = p.shortcut_popup = self.prompt.return_value
            p.await_shortcut_release(popup, time.monotonic() + 1)
            popup.activate.assert_not_called()
        self.assertEqual(p.cancel.call_count, 2)
        p.root.after.assert_not_called()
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

    def test_capture_race_closes_the_process_before_showing_the_prompt(self):
        p = self.p
        target = self.capture.return_value = Mock(app="chrome")
        p.cancel.side_effect = p.finish_shortcut
        self.sample.side_effect = [(4, 51), (4, 51), (4, 83)]
        p.shortcut_pressed(51)
        target.close.assert_called_once()
        self.prompt.return_value.show.assert_not_called()
        self.assertIsNone(p.shortcut_target)
        p.start_voice.assert_not_called()

    def test_wrong_app_or_changed_input_never_runs_a_scoped_command(self):
        p = self.p
        p.shortcut_popup = self.prompt.return_value
        p.shortcut_target = Mock(app="code")
        p.auto_open, p.stop, p.message, p.run_here = Mock(), Event(), Mock(), Mock()
        p.auto_open.get.return_value = True
        self.sample.return_value = (4, 72)
        p.open_here("Open Downloads here", (4, 72))
        p.open_here("Open Search here", (3, 72))
        p.open_here("Open Search here", (4, 31))
        p.stop.set()
        p.open_here("Open Search here", (4, 72))
        p.run_here.assert_not_called()
        self.prompt.return_value.review.assert_not_called()

    def test_lease_follows_worker_past_prompt_teardown_even_on_failure(self):
        p = self.p
        p.shortcut_popup = self.prompt.return_value
        target = p.shortcut_target = Mock(app="code")
        p.message, p.dispatch, p.stop = Mock(), Mock(), Event()
        p.work.navigate_here.side_effect = ProbeError("named_changed")
        p.run_here("Open Search here", (4, 72))
        p.finish_shortcut()
        target.close.assert_not_called()
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            p.dispatch.call_args.args[0]()
        target.close.assert_called_once()

    def test_keyboard_switch_does_not_grant_voice_or_change_an_existing_registration(self):
        p = self.p
        p.voice_shortcut = None
        p.tool_toggle, p.message = Mock(), Mock()
        with patch("skyfall.quick_voice.VoiceShortcut") as backend:
            backend.return_value.start.return_value = False
            p.toggle_tool_shortcut()
            self.assertIsNone(p.voice_shortcut)
            backend.return_value.start.return_value = True
            p.toggle_tool_shortcut()
            self.assertEqual(p.shortcut_kind, "type")
            self.assertIs(p.voice_shortcut, backend.return_value)
            p.voice_open = True
            p.toggle_voice_shortcut()
            self.assertEqual(p.shortcut_kind, "type")
            self.assertEqual(backend.call_count, 2)
            p.voice_open = False
            p.toggle_tool_shortcut()
            self.assertIsNone(p.voice_shortcut)
            p.voice_open = True
            p.toggle_voice_shortcut()
            self.assertEqual(p.shortcut_kind, "voice")
            p.voice_open = False
            p.toggle_tool_shortcut()
            self.assertIs(p.voice_shortcut, backend.return_value)
            self.assertEqual(p.shortcut_kind, "voice")
            self.assertEqual(backend.call_count, 3)
        p.start_voice.assert_not_called()

    def test_typed_shortcut_without_supported_origin_never_falls_back_to_speech(self):
        p = self.p
        p.shortcut_kind = "type"
        p.message = Mock()
        p.shortcut_pressed(51)
        p.cancel.assert_called_once()
        self.prompt.assert_not_called()
        self.front.assert_not_called()
        p.start_voice.assert_not_called()

    def _show_tools(self):
        p = self.p
        p.shortcut_kind = "type"
        p.stop, p.message, p.dispatch = Event(), Mock(), Mock()
        p.stop.set()  # A completed turn can have left Stop latched.
        target = self.capture.return_value = Mock(app="chrome")
        ui = self.enterContext(patch("skyfall.tool_popup.ToolPopup"))
        popup = ui.return_value
        popup.hwnd.return_value, popup.visible.return_value = 72, True
        self.sample.side_effect = [(4, 51)] * 3 + [(4, 72)] * 2
        p.shortcut_pressed(51)
        self.sample.side_effect = None
        self.sample.return_value = (12, 72)
        self.assertTrue(p.here_review_current())
        popup.activate.assert_called_once()
        self.assertEqual(ui.call_args.args[2], "chrome")
        self.assertFalse(p.stop.is_set())
        p.start_voice.assert_not_called()
        return ui.call_args.args[3], target

    def test_typed_choice_uses_only_the_final_approval_clock_and_cannot_repeat(self):
        p = self.p
        choose, target = self._show_tools()
        choose("Open Performance")
        choose("Open History")
        p.dispatch.assert_called_once()
        p.finish_shortcut()
        choose("Open History")
        target.close.assert_not_called()
        p.dispatch.call_args.args[0]()
        p.work.navigate_here.assert_called_once_with(
            "Open Performance", target, boundary=(12, 72), stop=p.stop, typed=True)
        target.close.assert_called_once()

    def test_typed_choice_cannot_cross_a_scope_focus_or_expiry_boundary(self):
        p = self.p
        choose, _ = self._show_tools()
        with patch.object(p, "shortcut_deadline", time.monotonic() - 1):
            choose("Open Downloads")
        self.sample.return_value = (13, 91)
        choose("Open Downloads")
        self.sample.return_value = (15, 72)
        self.ready.return_value = False
        choose("Open Downloads")
        self.ready.return_value = True
        choose("Open Downloads then open History")
        choose("Open Downloads in Edge")
        p.stop.set()
        choose("Open Downloads")
        self.assertEqual(p.cancel.call_count, 6)
        p.dispatch.assert_not_called()
        p.start_voice.assert_not_called()


class HereWindowTests(TestCase):
    def setUp(self):
        self.enterContext(patch("skyfall.ask.os", SimpleNamespace(name="nt")))
        self.work = Mock(pid=None, check=None)
        self.work.session.config = {"safety": {"max_batch": 8}}
        self.target = Mock(app="chrome", pid=70, handle=52)
        self.target.trusted_image.return_value = nullcontext()
        self.stop = Event()
        self.launch = self.enterContext(patch("skyfall.launch.acquire", side_effect=AssertionError))

    def perform(self, text):
        return Workspace.navigate_here(self.work, text, self.target, boundary=(77, 32), stop=self.stop)

    def test_bounded_batch_uses_one_window_and_the_initial_dispatch_clock(self):
        self.perform("Open Extensions then open Task Manager here")
        self.target.trusted_image.assert_called_once_with(self.stop)
        self.work._navigate.assert_called_once_with(
            ((("chrome", "extensions"), ("chrome", "tasks")), False), 70, 52, self.target.verify,
            (77, 32), self.stop, self.target.focus, spare=2)
        self.assertIsNone(self.work.app_replay)
        self.assertIsNone(self.work.tool_context)
        self.launch.assert_not_called()

    def test_keyboard_worker_allows_only_the_exact_chosen_row_and_rechecks_cost(self):
        def run(command):
            return Workspace.navigate_here(self.work, command, self.target, boundary=(4, 32),
                                           stop=self.stop, typed=True)
        for command in ("Open Source Control", "perf", "Open Downloads here", "Open Chrome", "Open Terminal"):
            with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
                run(command)
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(run("Open Extensions then open Task Manager").outcome, "abstain")
        self.target.trusted_image.assert_not_called()
        self.work._navigate.assert_not_called()
        self.work.session.config["safety"]["max_batch"] = 8
        run("Open Performance")
        self.assertEqual(self.work._navigate.call_args.args[0], ((("chrome", "performance"),), False))
        self.target.trusted_image.assert_called_once_with(self.stop)
        self.launch.assert_not_called()

    def test_no_implicit_app_start_or_fallback_after_rejection(self):
        self.work.session.config["safety"]["max_batch"] = 5
        self.assertEqual(self.perform("Open Extensions then open Task Manager here").outcome, "abstain")
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.perform("Open Chrome")
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.perform("Open Settings here")
        self.target.trusted_image.assert_not_called()
        self.work._navigate.assert_not_called()
        self.launch.assert_not_called()
