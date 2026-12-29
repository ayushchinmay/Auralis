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
        p.win.winfo_width.return_value = 474
        p.win.winfo_height.return_value = 337
        p.win.focus_get.return_value = p.entry
        p.entry.get.return_value = ""
        p.rows = [Mock() for _ in range(5)]
        for i, row in enumerate(p.rows):
            row.cget.side_effect = lambda _, index=i: p._items[index][0]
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
