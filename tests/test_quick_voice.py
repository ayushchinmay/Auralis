"""An out-of-panel request still needs a fresh foreground grant."""

import time
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall import browser_shortcut, page_text, tab_titles
from skyfall.inference import Preparation
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.quick_voice import QuickVoice, voice_puzzle
from skyfall.puzzle_window import Board
from skyfall.sudoku import Receipt
from skyfall.voice import Draft


class ShortcutGrantTests(TestCase):
    def setUp(self):
        self.p = p = QuickVoice()
        p.busy = p.voice_open = p.closing = p.drawing = False
        p.voice_focus = p.countdown = p.review_frame = None
        p.root = Mock()
        p.work = Mock(sudoku_target=None, sudoku_receipt=None, title_receipt=None, passage=None)
        p.auto_sudoku = Mock()
        p.auto_sudoku.get.return_value = False
        self.capture = self.enterContext(patch("skyfall.quick_voice.voice_target.capture", return_value=None))
        p.root.grab_current.return_value = None
        p.voice_shortcut = Mock(active=True)
        p.ai = Mock()
        p.ai.get.return_value = False
        p.auto_open = Mock()
        p.auto_open.get.return_value = False
        p.session = Mock(config={"safety": {"max_batch": 8}})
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

    def test_spoken_excel_request_reviews_the_menu_or_dispatches_only_with_explicit_automation(self):
        p = self.p
        popup = p.shortcut_popup = self.prompt.return_value
        p.shortcut_target = Mock(app="excel")
        p.stop, p.message, p.run_here = Event(), Mock(), Mock()
        self.sample.return_value = (4, 72)
        draft = "Open Freeze Panes menu here"
        p.open_here(draft, (4, 72))
        p.run_here.assert_not_called()
        self.assertEqual(popup.review.call_args.args[0], "Freeze Panes menu")
        p.text = Mock()
        p.text.get.return_value = "Open Data tab here"
        popup.review.call_args.args[1]()
        p.cancel.assert_called_once()
        p.run_here.assert_not_called()
        p.auto_open.get.return_value = True
        p.open_here(draft, (4, 72))
        p.run_here.assert_called_once_with(draft, (4, 72))
        p.open_here(draft, (3, 72))
        p.run_here.assert_called_once()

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

    def _show_tools(self, app="chrome", *, activation_focus=72):
        p = self.p
        p.shortcut_kind = "type"
        p.stop, p.message, p.dispatch = Event(), Mock(), Mock()
        p.stop.set()  # A completed turn can have left Stop latched.
        target = self.capture.return_value = Mock(app=app, pid=67, handle=51)
        ui = self.enterContext(patch("skyfall.tool_popup.ToolPopup"))
        popup = ui.return_value
        popup.approved_question.return_value = None
        popup.hwnd.return_value, popup.visible.return_value = 72, True
        self.sample.side_effect = [(4, 51)] * 3 + [(4, 72)] * 2 + [(4, activation_focus)]
        p.shortcut_pressed(51)
        self.sample.side_effect = None
        self.sample.return_value = (12, 72)
        self.assertTrue(p.here_review_current())
        popup.activate.assert_called_once()
        self.assertEqual(ui.call_args.args[2], app)
        self.assertFalse(p.stop.is_set())
        p.start_voice.assert_not_called()
        return ui.call_args.args[3], target

    question = "Show me which files I changed then show me the files that have errors"

    def test_browser_turn_carries_only_the_approved_window_and_clock(self):
        p = self.p
        p.ai.get.return_value = p.auto_open.get.return_value = True
        _, target = self._show_tools()
        popup = p.shortcut_popup
        query = "Find action items in the meeting notes tab"
        popup.entry.get.return_value = query
        self.assertEqual(popup.browser_choice(query)[::2], ("find_tab", False))
        self.assertFalse(popup.can_plan(query))
        request = popup.browser_request
        request(query, False)
        request(query, True)
        p.dispatch.assert_called_once()
        p.finish_shortcut()
        target.close.assert_not_called()
        p.work.browser_here.return_value = Mock(outcome="opened")
        job, done = p.dispatch.call_args.args
        done(job())
        target.close.assert_called_once()
        p.work.browser_here.assert_called_once_with(
            'Find "action items" in the meeting notes tab', target, boundary=(12, 72), stop=p.stop,
            ai=False, refinement=None)
        p.work.navigate_here.assert_not_called()
        p.start_voice.assert_not_called()

    def test_topic_needs_ai_at_selection_and_cannot_fall_back_to_tool_planning(self):
        p = self.p
        p.ai.get.return_value = True
        self._show_tools()
        popup = p.shortcut_popup
        query = "Find the section about shipping in the orders tab"
        popup.entry.get.return_value = query
        self.assertEqual(popup.browser_choice(query)[0], "topic_tab")
        self.assertFalse(popup.can_plan(query))
        p.ai.get.return_value = False
        self.assertEqual(popup.browser_choice(query), ())
        popup.browser_request(query, False)
        p.cancel.assert_called_once()
        p.dispatch.assert_not_called()

    def test_browser_undo_checks_same_receipt_and_requires_a_real_click(self):
        p = self.p
        p.auto_open.get.return_value = True
        r = p.work.title_receipt = tab_titles.Receipt("chrome", 67, 51, 0, 1, "a" * 64)
        self._show_tools()
        popup = p.shortcut_popup
        q = popup.entry.get.return_value = "Undo tab switch"
        self.assertEqual(popup.browser_choice(q)[::2], ("undo_tab", True))
        popup.browser_request(q, False)
        popup.browser_request(q, 1)
        p.work.title_receipt = tab_titles.Receipt("chrome", 67, 51, 0, 1, "a" * 64)
        self.assertFalse(popup.browser_choice(q))
        popup.browser_request(q, True)
        p.dispatch.assert_not_called()
        p.work.title_receipt = r
        popup.browser_request(q, True)
        p.dispatch.assert_called_once()

    def test_browser_turn_rejects_changed_budget_approval_or_origin(self):
        p = self.p
        self._show_tools()
        popup = p.shortcut_popup
        q = popup.entry.get.return_value = 'Find "action items" in the Notes tab'
        self.assertEqual(popup.browser_choice(q)[0], "find_tab")
        p.session.config["safety"]["max_batch"] = 1
        popup.browser_request(q, False)
        p.session.config["safety"]["max_batch"] = 8
        popup.browser_request("tab GitHub", True)
        self.sample.side_effect = [(12, 72), (12, 72), (13, 72)]
        popup.browser_request(q, False)
        self.sample.side_effect = None
        p.shortcut_target = Mock(app="chrome", pid=67, handle=78)
        popup.browser_request(q, False)
        self.assertEqual(p.cancel.call_count, 4)
        p.dispatch.assert_not_called()

    def test_match_expiration_cannot_clear_a_new_search_or_extend_the_old_one(self):
        p = self.p
        first = page_text.Passage(page_text.PageSearch("chrome", "budget", 1, None),
                                  67, 51, "f" * 64, time.monotonic() + 60)
        p.work.passage = first
        p.expire_browser_search()
        p.expire_browser_search()
        p.root.after.assert_called_once()
        ms, callback = p.root.after.call_args.args
        self.assertTrue(0 < ms <= 60001)
        second = p.work.passage = first._replace(expires=first.expires + 30)
        p.expire_browser_search()
        callback()
        self.assertIs(p.work.passage, second)
        p.root.after.call_args.args[1]()
        self.assertIsNone(p.work.passage)

    def test_missing_search_uses_a_fixed_caption_only_after_handoff(self):
        p = self.p
        _, target = self._show_tools()
        popup = p.shortcut_popup
        q = popup.entry.get.return_value = 'Find "team planning"'
        p.work.browser_here.return_value = Mock(outcome="missing")
        with patch("skyfall.windows.bundled_helpers", return_value=True):
            popup.browser_request(q, False)
            self.sample.return_value = (12, 51)
            p.dispatch.call_args.args[0]()
        p.session.ink.lookup.assert_called_once_with(67, 51, 12, "notext")
        target.close.assert_called_once()

    def test_freeform_voice_topic_always_waits_for_review_even_with_auto_open(self):
        from skyfall.voice import decode_natural
        p = self.p
        p.ai.get.return_value = p.auto_open.get.return_value = True
        text, review = decode_natural(
            b"match 98 find the section about shipping in the orders tab in chrome", {}, 70, True)
        self.assertTrue(review)
        popup = self._voice_puzzle(text, review=review)
        self.assertEqual(popup.review.call_args.kwargs, {"browser": "topic_tab"})
        self.assertEqual(popup.review.call_args.args[0], "shipping in the orders tab")
        p.dispatch.assert_not_called()
        self.sample.return_value = (7, 72)
        popup.review.call_args.args[1]()
        p.work.browser_here.return_value = Mock(outcome="opened")
        p.dispatch.call_args.args[0]()
        self.assertTrue(p.work.browser_here.call_args.kwargs["ai"])

    def test_voice_browser_review_stays_on_named_origin(self):
        p = self.p
        p.auto_sudoku.get.return_value = True
        q = 'Find "action items" in the meeting notes tab in Chrome'
        popup = self._voice_puzzle(q)
        target = p.shortcut_target
        self.assertEqual(popup.review.call_args.kwargs, {"browser": "find_tab"})
        self.assertIn("action items", popup.review.call_args.args[0])
        p.dispatch.assert_not_called()
        self.sample.return_value = (7, 72)
        popup.review.call_args.args[1]()
        p.work.browser_here.return_value = Mock(outcome="opened")
        p.dispatch.call_args.args[0]()
        p.work.browser_here.assert_called_once_with(q, target, boundary=(7, 72), stop=p.stop,
                                                    ai=False, refinement=None)
        target.close.assert_called_once()

    def test_voice_switch_uses_navigation_grant_and_never_approves_undo(self):
        p = self.p
        p.auto_open.get.return_value = True
        for text in ("Switch to GitHub tab in Edge", "Undo tab switch in Chrome",
                     "Switch to GitHub tab across Chrome windows", "Switch to GitHub tab"):
            self.assertIsNone(browser_shortcut.voice_action("chrome", text))
        q = "Switch to GitHub tab in Chrome"
        popup = self._voice_puzzle(q)
        popup.review.assert_not_called()
        p.work.browser_here.return_value = Mock(outcome="opened")
        p.dispatch.call_args.args[0]()
        self.assertEqual(p.work.browser_here.call_args.kwargs["boundary"], (4, 72))

    def test_game_opening_uses_click_only_and_reports_verified_handoff(self):
        p = self.p
        p.auto_open.get.return_value = p.auto_sudoku.get.return_value = p.ai.get.return_value = True
        _, target = self._show_tools()
        popup = p.shortcut_popup
        query = popup.entry.get.return_value = "Solve the Password Game"
        self.assertEqual(popup.puzzle_choice(query)[::2], ("opening", True))
        for text in ("Open and solve the Password Game", "Solve Password Game in Edge",
                     "Solve my password", "Solve Password Game then open History"):
            self.assertFalse(popup.puzzle_choice(text))
        popup.puzzle_request(query, False)
        p.cancel.assert_called_once()
        p.dispatch.assert_not_called()
        p.work.solve_game_here.return_value = Mock(outcome="handoff")
        popup.puzzle_request(query, True)
        self.sample.return_value = (12, 51)
        with patch("skyfall.windows.bundled_helpers", return_value=True):
            p.dispatch.call_args.args[0]()
        p.work.solve_game_here.assert_called_once_with(target, boundary=(12, 72), stop=p.stop)
        p.session.ink.lookup.assert_called_once_with(67, 51, 12, "gamehandoff")
        target.close.assert_called_once()

    def test_sudoku_row_is_exact_and_separate_from_navigation_or_ai(self):
        p = self.p
        p.ai.get.return_value = p.auto_open.get.return_value = True
        _, target = self._show_tools("msedge")
        popup = p.shortcut_popup
        for query in ("Open Sudoku", "Solve Sudoku in Chrome", "Fix and solve Sudoku", "Undo Sudoku",
                      "Resume Sudoku", "Solve Sudoku here then open History", "Solve Sudoku\n", "Solve ſudoku"):
            self.assertFalse(popup.puzzle_choice(query))
            self.assertFalse(popup.can_plan(query))
        for query, task, click in (("Next Sudoku move", "step", True), ("Solve Sudoku in Edge", "solve", True),
                                   ("Check my Sudoku here", "check", False), ("Sudoku hint", "hint", False)):
            self.assertEqual(popup.puzzle_choice(query)[::2], (task, click))
        popup.entry.get.return_value = "Solve Sudoku"
        popup.puzzle_request("Solve Sudoku", False)
        p.cancel.assert_called_once()
        p.dispatch.assert_not_called()
        p.auto_sudoku.get.return_value = True
        popup.puzzle_request("Solve Sudoku", False)
        popup.puzzle_request("Solve Sudoku", True)
        p.dispatch.assert_called_once()
        p.finish_shortcut()
        target.close.assert_not_called()
        job, done = p.dispatch.call_args.args
        done(job())
        target.close.assert_called_once()
        call = p.work.sudoku_here.call_args
        self.assertEqual(call.args, ("solve", target))
        self.assertEqual(call.kwargs["boundary"], (12, 72))
        call.kwargs["progress"](8, 51)
        self.assertEqual(p.progress.get_nowait(), (None, 8, 51))
        self.assertEqual(p.work.completed, 8)
        p.work.navigate_here.assert_not_called()

    def test_sudoku_undo_and_resume_stay_click_only_on_original_receipt(self):
        p = self.p
        p.auto_sudoku.get.return_value = True
        p.work.sudoku_target = Board("chrome", 67, 51, "sheet")
        receipt = p.work.sudoku_receipt = Receipt("sheet", "start", "partial", True, False, "solve")
        self._show_tools()
        popup = p.shortcut_popup
        for text in ("Solve Sudoku", "Next Sudoku move"):
            self.assertFalse(popup.puzzle_choice(text))
        for text in ("Undo Sudoku", "Resume Sudoku"):
            self.assertIs(popup.puzzle_choice(text)[2], True)
            popup.entry.get.return_value = text
            popup.puzzle_request(text, False)
        p.work.sudoku_receipt = Receipt("sheet", "start", "partial", True, False, "solve")
        popup.puzzle_request("Resume Sudoku", True)
        p.dispatch.assert_not_called()
        p.work.sudoku_receipt = receipt
        popup.puzzle_request("Resume Sudoku", True)
        p.dispatch.call_args.args[0]()
        self.assertEqual(p.work.sudoku_here.call_args.args[0], "resume")

    def test_pinned_board_does_not_grant_access_to_a_sibling_or_disable_normal_tools(self):
        p = self.p
        board = p.work.sudoku_target = Board("chrome", 67, 59, "sheet")
        choose, _ = self._show_tools()
        self.assertFalse(p.shortcut_popup.puzzle_choice("Solve Sudoku"))
        choose("Open History")
        p.dispatch.call_args.args[0]()
        p.work.navigate_here.assert_called_once()
        self.assertIs(p.work.sudoku_target, board)

    def test_sudoku_refuses_changed_focus_input_draft_or_key_state(self):
        p = self.p
        self._show_tools()
        popup = p.shortcut_popup
        popup.entry.get.return_value = "Sudoku hint"
        popup.puzzle_request("Solve Sudoku", True)
        popup.puzzle_request("Sudoku hint", 1)
        self.ready.return_value = None
        popup.puzzle_request("Sudoku hint", False)
        self.ready.return_value = True
        self.sample.side_effect = [(4, 72), (4, 72), (5, 72)]
        popup.puzzle_request("Sudoku hint", False)
        self.sample.side_effect = None
        self.sample.return_value = (5, 51)
        popup.puzzle_request("Sudoku hint", False)
        self.assertEqual(p.cancel.call_count, 5)
        p.dispatch.assert_not_called()

    def _voice_puzzle(self, text="Solve Sudoku here", *, automatic=False, review=False):
        p = self.p
        p.shortcut_popup = self.prompt.return_value
        p.shortcut_target = Mock(app="chrome", pid=67, handle=51)
        p.message, p.dispatch, p.stop = Mock(), Mock(), Event()
        p.auto_sudoku.get.return_value = automatic
        p.entry, p.text = Mock(), Mock()
        p.text.get.return_value = text
        self.sample.return_value = (4, 72)
        with patch("skyfall.panel.input_boundary", return_value=(4, 72)):
            Panel.voice_draft(p, Draft(text, "draft", 700, 1, True, review_only=review), origin=(4, 72))
        return p.shortcut_popup

    def test_spoken_description_needs_one_click_even_with_auto_open(self):
        p = self.p
        p.auto_open.get.return_value = True
        popup = self._voice_puzzle("Show me where my downloads go then open extensions here", review=True)
        target = p.shortcut_target
        p.dispatch.assert_not_called()
        detail, approve = popup.review.call_args.args
        self.assertEqual(detail, "Download settings → Extensions")
        self.sample.return_value = (8, 72)
        approve()
        approve()
        p.dispatch.assert_called_once()
        p.dispatch.call_args.args[0]()
        p.work.navigate_here.assert_called_once_with(
            "Open Download settings then open Extensions", target, boundary=(8, 72), stop=p.stop, typed=True)

    def test_spoken_review_rechecks_batch_limit_and_rejects_partial_routes(self):
        for text in ("Open downloads", "Open extensions in Edge here", "Open down here",
                     "Open downloads then delete files here", "Open camera permissions here"):
            popup = self._voice_puzzle(text, review=True)
            popup.review.assert_not_called()
        popup = self._voice_puzzle("Open downloads then open history here", review=True)
        self.p.session.config["safety"]["max_batch"] = 1
        popup.review.call_args.args[1]()
        self.p.cancel.assert_called_once()
        self.p.dispatch.assert_not_called()

    def test_voice_review_keeps_the_lease_and_checks_approval_once(self):
        popup = self._voice_puzzle()
        p = self.p
        target = p.shortcut_target
        p.dispatch.assert_not_called()
        self.assertEqual(popup.review.call_args.kwargs, {"puzzle": "solve"})
        approve = popup.review.call_args.args[1]
        self.sample.return_value = (8, 72)
        approve()
        approve()
        p.dispatch.assert_called_once()
        p.dispatch.call_args.args[0]()
        self.assertEqual(p.work.sudoku_here.call_args.args, ("solve", target))
        self.assertEqual(p.work.sudoku_here.call_args.kwargs["boundary"], (8, 72))

    def test_voice_review_cannot_move_to_another_window(self):
        popup = self._voice_puzzle()
        self.p.shortcut_target = Mock(app="chrome", pid=67, handle=52)
        popup.review.call_args.args[1]()
        self.p.cancel.assert_called_once()
        self.p.dispatch.assert_not_called()

    def test_voice_auto_fill_requires_a_scoped_command_and_the_original_clock(self):
        for text in ("Solve Sudoku", "Solve Sudoku in Edge", "Undo Sudoku here", "Resume Sudoku here"):
            self.assertIsNone(voice_puzzle("chrome", text))
        popup = self._voice_puzzle("Solve this Sudoku in Chrome", automatic=True)
        popup.review.assert_not_called()
        self.p.dispatch.call_args.args[0]()
        self.assertEqual(self.p.work.sudoku_here.call_args.kwargs["boundary"], (4, 72))

    def test_uncertain_voice_cannot_solve_even_with_automatic_fill(self):
        popup = self._voice_puzzle(automatic=True, review=True)
        popup.review.assert_not_called()
        self.p.dispatch.assert_not_called()
    answer = ("Source Control → Problems", "Open Source Control then open Problems")

    def _plan(self):
        p = self.p
        p.ai.get.return_value = True
        choose, target = self._show_tools("code")
        popup = p.shortcut_popup
        popup.entry.get.return_value = self.question
        self.assertTrue(popup.can_plan(self.question))
        self.assertFalse(popup.can_plan("Show me my passwords"))
        popup.plan_request(self.question)
        p.dispatch.assert_called_once()
        job, finish = p.dispatch.call_args.args
        with patch("skyfall.tool_plans.suggest", return_value=self.answer) as local:
            result = job()
        local.assert_called_once_with(p.session, target, self.question, (12, 72), p.stop, hint=None)
        p.work.navigate_here.assert_not_called()
        popup.planned.assert_not_called()
        self.assertIsNone(p.verified_tools)
        return popup, choose, lambda: finish(result)

    def test_only_a_verified_action_can_teach_the_same_bar(self):
        p = self.p
        popup, choose, present = self._plan()
        present()
        popup.planned.assert_called_once()
        self.assertIsNone(p.verified_tools)
        p.dispatch.reset_mock()
        self.sample.return_value = (26, 72)
        popup.approved_question.return_value = self.question
        choose(self.answer[1])
        job, finish = p.dispatch.call_args.args
        p.work.navigate_here.return_value = Mock(outcome="opened")
        finish(job())
        self.assertEqual(p.work.navigate_here.call_args.kwargs["boundary"], (26, 72))
        self.assertIsNotNone(p.verified_tools)
        p.finish_shortcut()
        p.busy = False
        choose, target = self._show_tools("code")
        popup = p.shortcut_popup
        self.assertEqual(popup.recall(self.question), self.answer)
        target.handle += 1
        self.assertIsNone(popup.recall(self.question))
        target.handle -= 1
        popup.approved_question.return_value = self.question
        choose(self.answer[1])
        self.assertIsNone(p.verified_tools)
        p.dispatch.call_args.args[1](Mock(outcome="uncertain"))
        self.assertIsNone(p.verified_tools)

    def _preparation(self, **options):
        p = self.p
        p.ai.get.return_value = True
        p.resume_on_insert = options.get("prepare_after_idle", False)
        p.session.config["ollama"] = options
        p.release_job = p.session.release_at = p.preparing = None
        p.session.models.busy = False
        p.session.models.failed.is_set.return_value = False
        p.start_preparation = lambda: Panel.start_preparation(p)
        p.model_controls = Mock()
        return p

    def test_opted_in_quick_bar_can_prepare_once_after_an_idle_release(self):
        p = self._preparation(prepare_after_idle=True)
        self._show_tools("code")
        reload = p.shortcut_popup.prepare_request
        p.session.config["ollama"]["prepare_after_idle"] = False
        reload()
        p.session.config["ollama"]["prepare_after_idle"] = True
        p.release_job = Mock()
        reload()
        p.release_job = None
        self.sample.return_value = (44, 99)
        reload()
        self.sample.return_value = (44, 72)
        p.ai.get.return_value = False
        reload()
        p.ai.get.return_value = True
        p.verified_tools = SimpleNamespace(scope=("code", 67, 51))
        reload()
        self.assertTrue(p.resume_on_insert)
        p.verified_tools = SimpleNamespace(scope=("code", 67, 99))
        p.session.prepare_model.assert_not_called()
        reload()
        reload()
        p.session.prepare_model.assert_called_once_with(allow_wait=True)
        self.assertFalse(p.resume_on_insert)
        p.dispatch.assert_not_called()
        p.finish_shortcut()
        p.session.prepare_model.return_value.cancel.assert_called_once()
        reload()
        p.session.prepare_model.assert_called_once()

    def test_quick_bar_activation_starts_one_synthetic_load_without_reading_the_entry(self):
        p = self._preparation(prepare_on_quick_bar=True, prepare_after_idle=True)
        self._show_tools("code")
        popup = p.shortcut_popup
        p.session.prepare_model.assert_called_once_with(allow_wait=True)
        self.assertIs(p.tool_preparation, p.session.prepare_model.return_value)
        popup.entry.get.assert_not_called()
        self.assertFalse(p.resume_on_insert)
        popup.prepare_request()
        p.prepare_tools(popup, opening=True)
        p.session.prepare_model.assert_called_once()
        p.dispatch.assert_not_called()
        p.finish_shortcut()
        p.session.prepare_model.return_value.cancel.assert_called_once()
        p.prepare_tools(popup, opening=True)
        p.session.prepare_model.assert_called_once()

    def test_quick_bar_activation_skips_unowned_or_unavailable_loads(self):
        other = Mock()
        for reason in ("default", "ai", "focus", "releasing", "resident", "busy", "failed", "loading", "replay"):
            with self.subTest(reason=reason):
                p = self._preparation(prepare_on_quick_bar=reason != "default")
                p.ai.get.return_value = reason != "ai"
                p.release_job = Mock() if reason == "releasing" else None
                p.session.release_at = time.monotonic() + 10 if reason == "resident" else None
                p.session.models.busy = reason == "busy"
                p.session.models.failed.is_set.return_value = reason == "failed"
                p.preparing = other if reason == "loading" else None
                p.verified_tools = SimpleNamespace(scope=("code", 67, 51)) if reason == "replay" else None
                self._show_tools("code", activation_focus=65 if reason == "focus" else 72)
                p.session.prepare_model.assert_not_called()
                self.assertIsNone(p.tool_preparation)
                p.finish_shortcut()
                p.busy = p.voice_open = False
        other.cancel.assert_not_called()

    def test_direct_actions_signal_only_the_owned_load_and_do_not_wait_for_eviction(self):
        self.enterContext(patch("skyfall.windows.bundled_helpers", return_value=False))
        for task in ("tool", "browser", "puzzle"):
            with self.subTest(task=task):
                p = self._preparation(prepare_on_quick_bar=True)
                load = p.session.prepare_model.return_value = Preparation(allow_wait=True)
                choose, _ = self._show_tools()
                popup = p.shortcut_popup
                p.session.models.busy = True
                if task == "browser":
                    p.work.browser_here.return_value = Mock(outcome="opened")
                    popup.entry.get.return_value = "tab meeting notes"
                    popup.browser_request("tab meeting notes", False)
                elif task == "puzzle":
                    popup.entry.get.return_value = "Sudoku hint"
                    popup.puzzle_request("Sudoku hint", False)
                else:
                    choose("Open Downloads")
                p.dispatch.assert_called_once()
                self.assertTrue(load.signal.cancelled.is_set())
                self.assertIsNone(p.tool_preparation)
                p.dispatch.call_args.args[0]()
                self.assertFalse(load.done.is_set())
                p.session.models.join.assert_not_called()
                p.session.model_call.assert_not_called()
                p.session.release_model.assert_not_called()
                p.finish_shortcut()
                p.busy = p.voice_open = False

    def test_disabling_ai_during_loading_leaves_exact_tools_available(self):
        p = self._preparation(prepare_on_quick_bar=True)
        choose, _ = self._show_tools()
        p.ai.get.return_value = False
        p.poll_voice_shortcut()
        p.session.prepare_model.return_value.cancel.assert_called_once()
        self.assertIsNone(p.tool_preparation)
        choose("Open Downloads")
        p.dispatch.assert_called_once()
        p.session.prepare_model.return_value.cancel.assert_called_once()

    def test_busy_race_while_starting_does_not_retry_or_consume_a_direct_request(self):
        p = self._preparation(prepare_on_quick_bar=True, prepare_after_idle=True)
        p.session.prepare_model.side_effect = ProbeError("model_draining")
        choose, _ = self._show_tools()
        self.assertIsNone(p.tool_preparation)
        p.shortcut_popup.prepare_request()
        p.session.prepare_model.assert_called_once()
        choose("Open Downloads")
        p.dispatch.assert_called_once()
        p.cancel.assert_not_called()

    def test_ai_selection_can_share_preparation_until_the_planner_returns(self):
        p = self._preparation(prepare_on_quick_bar=True)
        load = p.session.prepare_model.return_value = Preparation(allow_wait=True)
        popup, _, present = self._plan()
        self.assertIs(p.tool_preparation, load)
        self.assertFalse(load.signal.cancelled.is_set())
        load.done.set()
        present()
        popup.planned.assert_called_once()
        self.assertIsNone(p.tool_preparation)
        self.assertFalse(load.signal.cancelled.is_set())
        p.session.prepare_model.assert_called_once_with(allow_wait=True)

    def test_completed_busy_failure_does_not_send_the_question_or_start_a_second_load(self):
        p = self._preparation(prepare_on_quick_bar=True)
        load = p.session.prepare_model.return_value = Preparation(allow_wait=True)
        choose, _ = self._show_tools("code")
        popup = p.shortcut_popup
        popup.entry.get.return_value = self.question
        popup.plan_request(self.question)
        job, present = p.dispatch.call_args.args
        load.error = "daemon_busy"
        load.done.set()
        with patch("skyfall.tool_plans.suggest", side_effect=AssertionError("unexpected retry")):
            present(job())
        popup.planned.assert_called_once_with(None, "Local AI unavailable. Try a tool name.")
        self.assertIsNone(p.tool_preparation)
        p.session.prepare_model.assert_called_once()
        p.dispatch.reset_mock()
        choose("Open Source Control")
        p.dispatch.assert_called_once()

    def test_explicit_find_and_open_keeps_original_input_grant(self):
        p = self.p
        p.auto_open.get.return_value = True
        popup, _, present = self._plan()
        self.assertIs(popup.direct, True)
        popup.planned.return_value = self.answer[1]
        present()
        self.assertEqual(p.dispatch.call_count, 2)
        job, finish = p.dispatch.call_args.args
        p.work.navigate_here.return_value = Mock(outcome="opened")
        finish(job())
        self.assertEqual(p.work.navigate_here.call_args.kwargs["boundary"], (12, 72))
        self.assertIsNotNone(p.verified_tools)
        self.assertIsNone(p.shortcut_deadline)

    def test_find_and_open_cannot_outlive_revocation_or_swap_in_another_tool(self):
        p = self.p
        for mode in ("automatic", "other", "late"):
            p.auto_open.get.return_value = True
            popup, _, present = self._plan()
            popup.planned.return_value = self.answer[1]
            if mode == "automatic":
                p.auto_open.get.return_value = False
            elif mode == "other":
                popup.planned.return_value = "Open Output"
            else:
                self.sample.side_effect = [(12, 72), (12, 72), (12, 72), (13, 72)]
            present()
            p.dispatch.assert_called_once()
            p.work.navigate_here.assert_not_called()
            popup.close.assert_called_once()

    def test_manual_find_cannot_upgrade_to_automatic_after_submission(self):
        p = self.p
        popup, _, present = self._plan()
        self.assertIs(popup.direct, False)
        popup.planned.return_value = self.answer[1]
        p.auto_open.get.return_value = True
        present()
        p.dispatch.assert_called_once()
        self.assertTrue(p.busy and p.voice_open)
        p.work.navigate_here.assert_not_called()

    def test_late_model_result_cannot_reactivate_a_cancelled_or_changed_turn(self):
        p = self.p
        for revocation in ("change", "ai", "stop", "time", "input", "blur"):
            popup, _, present = self._plan()
            if revocation == "change":
                popup.entry.get.return_value = "git"
            elif revocation == "ai":
                p.ai.get.return_value = False
            elif revocation == "stop":
                p.stop.set()
            elif revocation == "time":
                p.shortcut_deadline = time.monotonic() - 1
            elif revocation == "input":
                self.sample.return_value = (13, 72)
            else:
                self.sample.return_value = (12, 89)
            present()
            popup.planned.assert_not_called()
            popup.close.assert_called_once()
            self.assertIsNone(p.shortcut_popup)
            self.assertIsNone(p.verified_tools)
            p.work.navigate_here.assert_not_called()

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
        choose("Open Task Manager then open History")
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

    def test_only_a_comparison_question_samples_manager_and_shows_the_result(self):
        from skyfall.navigation import TabReading
        from skyfall.annotations import TaskBadge

        self.work._measure_here = Workspace._measure_here.__get__(self.work)
        badge = self.work.session.task_badge = Mock(spec=TaskBadge)
        reading = TabReading(2, 150, 55, 4, False, "cpu")
        with patch("skyfall.navigation.tab_usage", return_value=reading) as usage:
            self.perform("Open Task Manager here")
            usage.assert_not_called()
            answer = self.perform("Which tab uses the most CPU here")
            self.assertIn("15.0% CPU", answer.detail)
            self.assertEqual(usage.call_args.kwargs["metric"], "cpu")
            badge.post.assert_called_with(77, 1, 1, "Chrome", "verified", reading=reading)
            usage.return_value = None
            self.assertEqual(self.perform("Which tab uses the most memory here").outcome, "uncertain")
            badge.post.assert_called_with(77, 1, 1, "Chrome", "check")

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

    def test_spoken_editor_request_holds_window_and_rechecks_budget_before_native_action(self):
        self.target.app = "excel"
        self.work.session.config["safety"]["max_batch"] = 2
        self.assertEqual(self.perform("Open Freeze Panes menu here").outcome, "abstain")
        self.target.trusted_image.assert_not_called()
        self.work._navigate.assert_not_called()
        self.work.session.config["safety"]["max_batch"] = 3
        self.perform("Open Freeze Panes menu here")
        self.target.trusted_image.assert_called_once_with(self.stop)
        self.work._navigate.assert_called_once_with(
            ((("excel", "menufreezepanes"),), False), 70, 52, self.target.verify,
            (77, 32), self.stop, self.target.focus, spare=0)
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
