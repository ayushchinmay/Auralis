"""Input boundaries for the local command bar without a real desktop."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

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
