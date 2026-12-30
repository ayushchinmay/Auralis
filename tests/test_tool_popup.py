"""Input boundaries for the local command bar without a real desktop."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.tool_popup import ToolPopup


def enter(state=0):
    return SimpleNamespace(keysym="Return", state=state)


class ToolPopupTests(TestCase):
    def setUp(self):
        self.choose, self.cancel = Mock(), Mock()
        p = self.popup = ToolPopup(Mock(), self.cancel, "code", self.choose)
        p.win, p.entry, p._list, p._placeholder, p._empty = (Mock() for _ in range(5))
        p._title, p._button, p._hint = Mock(), Mock(), Mock()
        p._height = 37
        p._row_font, p._label_width = Mock(), 410
        p._row_font.measure.return_value = 230
        p._row_font.metrics.return_value = 20
        p._empty.winfo_reqheight.return_value = 18
        p.win.winfo_width.return_value = 474
        p.win.winfo_height.return_value = 337
        p.win.focus_get.return_value = p.entry
        p.entry.get.return_value = ""
        p.rows = [Mock() for _ in range(5)]
        for i, row in enumerate(p.rows):
            row.cget.side_effect = lambda _, index=i: p._label(p._items[index][0])
        p.activate()

    def edit(self, text):
        if self.popup._edit(text):
            self.popup.entry.get.return_value = text

    def test_only_whole_request_can_default_to_one_visible_result(self):
        p = self.popup
        for text in ("", "s", "source", "source control then", "git\nthen errors", "x"*121):
            self.edit(text)
            self.assertIsNone(p._selected)
            p._press(enter())
            p._release(enter())
            self.choose.assert_not_called()
        self.edit("git then errors")
        self.assertEqual(p._selected, 0)
        p.win.geometry.assert_called_with("474x189")
        for _ in range(4):
            p._press(enter())
        self.choose.assert_not_called()
        p._release(enter())
        p._release(enter())
        self.choose.assert_called_once_with("Open Source Control then open Problems")
        self.assertEqual(p._stage, "working")

    def test_arrow_selection_requires_fresh_unmodified_enter(self):
        p = self.popup
        self.edit("source")
        p._move(enter(), 1)
        p._release(enter())
        for state in (1, 4, 8, 0x40, 0x20000):
            p._press(enter(state))
            p._press(enter())
            p._release(enter())
            p._press(enter())
            p._release(enter(state))
        self.choose.assert_not_called()
        p._press(enter())
        p._release(enter())
        self.choose.assert_called_once_with("Open Source Control")

    def test_stale_selection_cannot_survive_edit_focus_loss_or_escape(self):
        p = self.popup
        self.edit("git")
        p._press(enter())
        self.edit("errors")
        p._release(enter())
        p._press(enter())
        p.win.focus_get.return_value = None
        p._release(enter())
        p.win.focus_get.return_value = p.entry
        p._press(enter())
        p._stop()
        p._release(enter())
        p._stop()
        self.cancel.assert_called_once_with()
        self.choose.assert_not_called()

    def test_click_requires_matching_visible_row_and_release_inside(self):
        p = self.popup
        row = p.rows[0]
        row.winfo_width.return_value, row.winfo_height.return_value = 440, 37
        click = SimpleNamespace(widget=row, x=12, y=15, state=0)
        p._press(click, 0)
        p._release(click, 1)
        p._press(click, 0)
        click.x = -1
        p._release(click, 0)
        click.x = 12
        p._press(click, 0)
        self.edit("errors")
        p._release(click, 0)
        row.winfo_viewable.return_value = False
        p._press(click, 0)
        p._release(click, 0)
        self.choose.assert_not_called()
        row.winfo_viewable.return_value = True
        p._press(click, 0)
        p._release(click, 0)
        self.choose.assert_called_once_with("Open Problems")

    query = "Show me which files I changed then show me the files that have errors"
    proposal = ("Source Control → Problems", "Open Source Control then open Problems")

    def submit(self):
        self.popup._press(enter())
        self.popup._release(enter())

    def puzzle(self, task="solve", label="Solve Sudoku · fill empty cells", click=False):
        p = self.popup
        p._app = "chrome"
        p.puzzle_choice = Mock(return_value=(task, label, click))
        p.puzzle_request = Mock()
        p.can_plan, p.plan_request, p.prepare_request, p.recall = Mock(return_value=True), Mock(), Mock(), Mock()
        row = p.rows[0]
        row.winfo_width.return_value, row.winfo_height.return_value = 440, 37
        return SimpleNamespace(widget=row, x=12, y=15, state=0)

    def test_sudoku_enter_release_is_one_grant_without_catalog_or_ai(self):
        p = self.popup
        self.puzzle()
        p.direct = True
        with patch("skyfall.tool_popup.tool_choices.choices", side_effect=AssertionError("catalog fallback")):
            p._edit("Solve Sudoku", "1")
            p.entry.get.return_value = "Solve Sudoku"
            self.assertEqual(p._items, (("Solve Sudoku · fill empty cells", None),))
            self.assertIn("site may see edits", p._hint.configure.call_args.kwargs["text"])
            p.win.after_idle.assert_not_called()
            p._prepare()
            p._submit(0)  # An invoke() does not count as a physical release.
            for _ in range(3):
                p._press(enter())
            p.puzzle_request.assert_not_called()
            p.puzzle_request.side_effect = lambda *_: self.assertEqual(p._stage, "working")
            p._release(enter())
            p._release(enter())
            self.submit()
        p.puzzle_request.assert_called_once_with("Solve Sudoku", False)
        p.entry.configure.assert_called_with(state="disabled")
        self.assertIsNone(p.approved_question())
        for callback in (self.choose, p.can_plan, p.plan_request, p.prepare_request, p.recall):
            callback.assert_not_called()

    def test_sudoku_click_only_requires_one_complete_matching_click(self):
        p = self.popup
        click = self.puzzle()
        for task, label, flag in (("step", "Next Sudoku move", True), ("undo", "Undo Sudoku", False),
                                  ("resume", "Resume Sudoku", True)):
            p.puzzle_choice.return_value = (task, label, flag)
            self.edit(label)
            self.assertIn("Click to approve", p._hint.configure.call_args.kwargs["text"])
            self.submit()
            p._submit(0)
            p._release(click, 0)
        p._press(click, 0)
        p._release(click, 1)
        p._press(click, 0)
        click.x = -1
        p._release(click, 0)
        p._press(click, 0)
        click.x = 12
        p._release(click, 0)
        p._press(click, 0)
        p._double_press(click, 0)
        p._release(click, 0)
        p._press(enter())
        p._press(click, 0)
        p._release(click, 0)
        p._release(enter())
        p.puzzle_request.assert_not_called()
        p._press(click, 0)
        p._release(click, 0)
        p._double_press(click, 0)
        p._release(click, 0)
        p.puzzle_request.assert_called_once_with("Resume Sudoku", True)
        self.choose.assert_not_called()

    def test_sudoku_changed_task_permission_or_displayed_text_invalidates_approval(self):
        p = self.popup
        click = self.puzzle()
        original = p.puzzle_choice.return_value
        for replacement in (None, ("step", original[1], False), ("solve", "Different label", False),
                            ("solve", original[1], True), ("solve", original[1], 0)):
            p.puzzle_choice.return_value = original
            self.edit("Solve Sudoku")
            p._press(click, 0)
            p.puzzle_choice.return_value = replacement
            p._release(click, 0)
            self.assertFalse(p._items)
        p.puzzle_choice.return_value = original
        self.edit("Solve Sudoku")
        p._press(enter())
        p.rows[0].cget.side_effect = None
        p.rows[0].cget.return_value = "Sudoku hint"
        p._release(enter())
        p.rows[0].cget.return_value = original[1]
        p._press(enter())
        p.puzzle_choice = None
        p._release(enter())
        p.puzzle_request.assert_not_called()
        p.can_plan.assert_not_called()
        self.choose.assert_not_called()

    def test_sudoku_stale_approval_cannot_cross_an_edit_or_escape(self):
        p = self.popup
        click = self.puzzle()
        self.edit("Solve Sudoku")
        p._press(click, 0)
        p.puzzle_choice.return_value = None
        self.edit("Downloads")
        p._release(click, 0)
        self.assertEqual(p._items, (("Downloads", "Open Downloads"),))
        p._press(enter())
        p.puzzle_choice.return_value = ("check", "Check Sudoku", False)
        self.edit("Check Sudoku")
        self.assertIn("Read only", p._hint.configure.call_args.kwargs["text"])
        p._release(enter())
        p._press(enter())
        p._stop()
        p._release(enter())
        self.cancel.assert_called_once_with()
        p.puzzle_request.assert_not_called()
        self.choose.assert_not_called()

    def test_unavailable_sudoku_action_never_becomes_an_ai_request(self):
        p = self.popup
        self.puzzle()
        p.puzzle_request = None
        self.edit("Solve Sudoku")
        self.assertFalse(p._items)
        p.puzzle_request = Mock()
        for malformed in (("solve", "Solve Sudoku", 1), ("hint", "", False), ("unknown", "Solve", False)):
            p.puzzle_choice.return_value = malformed
            self.edit("Solve Sudoku")
            self.assertFalse(p._items)
        p.puzzle_choice.side_effect = RuntimeError("unavailable")
        self.edit("Solve Sudoku")
        self.submit()
        self.assertFalse(p._items)
        p.puzzle_request.assert_not_called()
        p.can_plan.assert_not_called()
        self.choose.assert_not_called()

    def browser(self):
        click = self.puzzle()
        p = self.popup
        p.direct = True
        p.browser_choice = Mock(return_value=("switch", "Switch to matching tab", False))
        p.browser_request = Mock()
        return click

    def test_browser_only_displays_fixed_labels_and_approves_once_on_release(self):
        p = self.popup
        self.browser()
        p._app = "msedge"
        with patch("skyfall.tool_popup.tool_choices.choices", side_effect=AssertionError("catalog fallback")):
            for query, task, label in (
                    ("tab vacation", "switch", "Switch to matching tab"),
                    ('Find "discount options"', "find", "Find on this page"),
                    ("Find previous match", "previous", "Find previous match"),
                    ("Find next match", "next", "Find next match"),
                    ('Find "discount options" in the vacation tab', "find_tab", "Switch tabs and find text")):
                p.browser_choice.return_value = (task, label, False)
                p._edit(query, "1")
                p.entry.get.return_value = query
                self.assertEqual(p._items, ((label, None),))
                self.assertIn("This window only", p._hint.configure.call_args.kwargs["text"])
                p._prepare()
                p._submit(0)
            p.browser_request.side_effect = lambda *_: self.assertEqual(p._stage, "working")
            p._press(enter())
            p._press(enter())
            p.browser_request.assert_not_called()
            p._release(enter())
            p._release(enter())
            self.submit()
        p.browser_request.assert_called_once_with(query, False)
        p.entry.configure.assert_called_with(state="disabled")
        self.assertIsNone(p.approved_question())
        for widget in (p._title, p._hint, p._empty, *p.rows):
            self.assertNotIn("discount options", str(widget.configure.call_args_list))
        for callback in (self.choose, p.win.after_idle, p.puzzle_choice, p.puzzle_request,
                         p.can_plan, p.plan_request, p.prepare_request, p.recall):
            callback.assert_not_called()

    def test_browser_undo_always_requires_a_complete_same_row_click(self):
        p = self.popup
        click = self.browser()
        for task, label, flag in (("switch", "Switch to matching tab", True),
                                  ("undo_tab", "Undo tab switch", False)):
            p.browser_choice.return_value = (task, label, flag)
            self.edit(label)
            self.assertIn("Click to approve", p._hint.configure.call_args.kwargs["text"])
            self.submit()
            p._submit(0)
            p._release(click, 0)
            p._press(click, 0)
            p._release(click, 1)
            p._double_press(click, 0)
            p._release(click, 0)
        p.browser_request.assert_not_called()
        p._press(click, 0)
        p._release(click, 0)
        p._release(click, 0)
        p.browser_request.assert_called_once_with("Undo tab switch", True)
        self.choose.assert_not_called()

    def test_browser_reserved_or_invalid_rows_block_all_fallbacks(self):
        p = self.popup
        self.browser()
        with patch("skyfall.tool_popup.tool_choices.choices", side_effect=AssertionError("catalog fallback")):
            for row in ((), ("solve", "Solve", False), ("find", "Find", 0), ("next", "\n", False)):
                p.browser_choice.return_value = row
                self.edit('Find "unfinished')
                self.assertFalse(p._items)
                self.submit()
            p.browser_choice.return_value = ("next", "Find next match", False)
            p._app = "code"
            self.edit("Find next match")
            self.assertFalse(p._items)
            p._app = "chrome"
            p.browser_choice.side_effect = RuntimeError("unavailable")
            self.edit("Find next match")
            self.assertFalse(p._items)
        for callback in (self.choose, p.puzzle_choice, p.browser_request, p.can_plan, p.recall):
            callback.assert_not_called()

    def test_browser_approval_expires_with_row_query_or_request_handler(self):
        p = self.popup
        click = self.browser()
        original, handler = p.browser_choice.return_value, p.browser_request
        for changed in (None, (), ("find", original[1], False), ("switch", "New label", False),
                        ("switch", original[1], True)):
            p.browser_choice.return_value = original
            self.edit("tab vacation")
            p._press(click, 0)
            p.browser_choice.return_value = changed
            p._release(click, 0)
            self.assertFalse(p._items)
        p.browser_choice.return_value = original
        self.edit("tab vacation")
        p._press(enter())
        p.entry.get.return_value = "tab conference"
        p._release(enter())
        self.edit("tab conference")
        p._press(enter())
        with patch.object(p.rows[0], "cget", return_value="Find on this page"):
            p._release(enter())
        p._press(enter())
        p.browser_request = Mock()
        p._release(enter())
        p.puzzle_choice.assert_not_called()
        p.browser_choice.return_value = None
        self.edit("Solve Sudoku")
        self.assertIn("Sudoku", p._title.configure.call_args.kwargs["text"])
        p._press(enter())
        p.puzzle_choice.return_value = None
        self.edit("Downloads")
        p._release(enter())
        self.assertEqual(p._items, (("Downloads", "Open Downloads"),))
        for callback in (self.choose, p.puzzle_request, handler, p.browser_request, p.can_plan):
            callback.assert_not_called()

    def test_ai_only_offered_for_eligible_unmatched_query_and_never_runs_on_edit(self):
        p = self.popup
        p.can_plan = Mock(return_value=True)
        self.edit(self.query)
        self.assertFalse(p._items)
        p.plan_request = Mock()
        for text in ("", "source", "git", self.query + "\n"):
            self.edit(text)
            self.assertNotIn(("Find with local AI", None), p._items)
        p.can_plan.assert_not_called()
        self.edit(self.query)
        self.assertEqual(p._items, (("Find with local AI", None),))
        p.plan_request.assert_not_called()
        p.can_plan.return_value = False
        self.submit()
        self.assertFalse(p._items)
        p.plan_request.assert_not_called()
        self.choose.assert_not_called()

    def test_recall_does_not_grant_execution_and_expires_before_enter(self):
        p = self.popup
        p.plan_request, p.can_plan, p.recall = Mock(), Mock(return_value=True), Mock(return_value=self.proposal)
        self.edit(self.query)
        self.assertTrue(p._reused)
        self.assertEqual(p._items, (self.proposal,))
        self.assertIsNone(p.approved_question())
        p.recall.return_value = None
        self.submit()
        self.assertFalse(p._reused)
        self.assertIsNone(p.approved_question())
        p.plan_request.assert_not_called()
        self.choose.assert_not_called()
        p.recall.return_value = self.proposal
        self.edit(self.query)
        self.submit()
        self.choose.assert_called_once_with(self.proposal[1])
        self.assertEqual(p.approved_question(), self.query)

    def test_synthetic_reload_only_on_insertion_of_an_unresolved_description(self):
        p = self.popup
        p.prepare_request = Mock()
        p.can_plan, p.plan_request = Mock(return_value=True), Mock()
        p._edit("git", "1")
        p._edit(self.query, "0")
        p._edit(self.query, "-1")
        p.recall = Mock(return_value=self.proposal)
        p._edit(self.query, "1")
        p.win.after_idle.assert_not_called()
        p.recall.return_value = None
        p._edit(self.query, "1")
        callback, = p.win.after_idle.call_args.args
        self.edit("git")
        callback()
        p.prepare_request.assert_not_called()
        p._edit(self.query, "1")
        p.entry.get.return_value = self.query
        p.win.after_idle.call_args.args[0]()
        p.prepare_request.assert_called_once_with()
        p.plan_request.assert_not_called()
        self.choose.assert_not_called()

    def test_direct_activation_must_match_the_displayed_permission(self):
        p = self.popup
        p.can_plan, p.plan_request = Mock(return_value=True), Mock()
        self.edit(self.query)
        self.assertEqual(p._items[0][0], "Find with local AI")
        p.direct = True
        self.submit()
        p.plan_request.assert_not_called()
        self.assertEqual(p._items[0][0], "Find and open with local AI")
        self.submit()
        p.plan_request.assert_called_once_with(self.query)
        self.assertEqual(p.planned(self.proposal, ""), self.proposal[1])
        self.choose.assert_not_called()

    def test_planned_tool_requires_fresh_approval(self):
        p = self.popup
        p.plan_request, p.can_plan = Mock(), Mock(return_value=True)
        self.edit(self.query)
        self.submit()
        self.assertEqual(p._stage, "planning")
        p.entry.configure.assert_called_with(state="disabled")
        self.assertFalse(p._edit("git"))
        p.plan_request.assert_called_once_with(self.query)
        p._press(enter())
        p.planned(self.proposal, "")
        self.assertEqual(p._stage, "ready")
        self.assertEqual(p._items, (self.proposal,))
        p.entry.configure.assert_called_with(state="normal")
        p._press(enter())  # Still held from planning
        p._release(enter())
        self.choose.assert_not_called()
        self.submit()
        self.choose.assert_called_once_with(self.proposal[1])

    def test_inferred_tool_is_invalidated_by_edit_or_revoked_permission(self):
        p = self.popup
        p.plan_request, p.can_plan = Mock(), Mock(return_value=True)
        self.edit(self.query)
        p._submit(0)
        p.planned(self.proposal, "")
        p._press(enter())
        self.edit("source")
        p._release(enter())
        self.assertFalse(p._proposal)
        self.edit(self.query)
        self.submit()
        p.planned(self.proposal, "")
        p.can_plan.return_value = False
        p._submit(0)
        self.assertFalse(p._items)
        self.choose.assert_not_called()

    def test_failure_or_unsafe_row_is_inert_and_late_reply_cannot_revive_prompt(self):
        p = self.popup
        p.plan_request, p.can_plan = Mock(), Mock(return_value=True)
        for row in (None, ("Untrusted label", self.proposal[1]), ("History", "Open History")):
            self.edit(self.query)
            self.submit()
            p.planned(row, "Try again.")
            self.assertFalse(p._items)
            self.assertIsNone(p._selected)
            self.submit()
            self.assertEqual(p._stage, "ready")
        self.assertEqual(p.plan_request.call_count, 3)
        self.edit(self.query)
        self.submit()
        p._stop()
        p.planned(self.proposal, "")
        self.submit()
        self.assertEqual(p._stage, "cancelling")
        self.cancel.assert_called_once_with()
        self.choose.assert_not_called()

    def test_three_steps_share_one_approval_and_do_not_clip(self):
        p = self.popup
        self.edit("git then errors then output")
        p.rows[0].configure.assert_any_call(text="1.   Source Control\n2.   Problems\n3.   Output")
        p.win.geometry.assert_called_with("474x229")
        self.submit()
        self.choose.assert_called_once_with("Open Source Control then open Problems then open Output")

    def test_budget_blocks_exact_or_proposed_routes_without_ai_retry(self):
        p = self.popup
        p.plan_request, p.can_plan = Mock(), Mock(return_value=True)
        p.max_batch = 2
        for query in ("git then errors", "settings"):
            self.edit(query)
            self.assertFalse(p._items)
            p._empty.configure.assert_called_with(text="Too many steps. Try fewer tools.")
            self.submit()
        p.plan_request.assert_not_called()
        p.can_plan.assert_not_called()
        self.edit(self.query)
        self.submit()
        p.planned(self.proposal, "")
        self.assertFalse(p._items)
        p._empty.configure.assert_called_with(text="Too many steps. Try fewer tools.")
        self.submit()
        p.plan_request.assert_called_once_with(self.query)
        self.choose.assert_not_called()
        p.max_batch = 3
        self.edit("git then errors")
        self.submit()
        self.choose.assert_called_once_with(self.proposal[1])
