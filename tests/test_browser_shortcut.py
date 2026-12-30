"""No page reading, session state or model calls while editing the shortcut."""
from time import monotonic
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from skyfall import browser_shortcut as bar, page_text, tab_titles, tool_plans
from skyfall.annotations import Annotations
from skyfall.ollama import ProbeError


class BrowserShortcutTests(TestCase):
    def test_topic_passage_requires_local_ai_and_both_steps_in_a_named_tab(self):
        text = "Find return window in the section about getting my money back"
        self.assertEqual(self.turn.choice(self.work, text, 1), ())
        action = self.turn.resolve(self.work, text, ai=True)
        self.assertTrue(action.topic)
        self.assertEqual(action.command, 'Find "return window" in the section about getting my money back on this page')
        self.assertIn("text", action.row()[1])
        text += " in the Help tab"
        self.assertEqual(self.turn.choice(self.work, text, 1, ai=True), ())
        self.assertEqual(self.turn.choice(self.work, text, 2, ai=True)[0], "topic_tab")
        self.assertIsNone(bar.parse("chrome", text + " in Edge", ai=True))

    def setUp(self):
        self.work = SimpleNamespace(title_receipt=None, passage=None)
        self.window = SimpleNamespace(app="chrome", pid=101, handle=44)
        self.turn = bar.Turn(self.work, self.window)

    def test_short_forms_preserve_the_full_typed_intent(self):
        for typed, task, command in (
            ("tab GitHub", "switch", "Switch to the github tab"),
            ("tab second project", "switch", "Switch to the second project tab"),
            ("Go to Installation under Windows", "find",
             'Go to the "installation" heading under "windows" on this page'),
            ('Find "Budget"', "find", 'Find "Budget" on this page'),
            ("Find return window under Online orders", "find",
             'Find "return window" under "online orders" on this page'),
            ("Find return window under the Online orders heading in the Help tab", "find_tab",
             'Find "return window" under "online orders" in the help tab'),
            ('Find "time" after "shipping"', "find", 'Find "time" after "shipping" on this page'),
            ("Find delivery time after shipping on this page", "find",
             'Find "delivery time" after "shipping" on this page'),
            ("Find action items in the Meeting Notes tab", "find_tab",
             'Find "action items" in the meeting notes tab'),
        ):
            with self.subTest(typed=typed):
                action = bar.parse("chrome", typed)
                self.assertEqual((action.task, action.command), (task, command))
                self.assertNotIn(typed, repr(action))
                self.assertEqual(self.turn.choice(self.work, typed, 2), action.row())
                self.assertFalse(tool_plans.purposes("chrome", typed, 8))
        self.assertFalse(self.turn.choice(self.work, 'Find "time" in the Help tab', 1))

    def test_unsafe_or_underspecified_queries_cannot_become_ai_tool_requests(self):
        for typed in ("tab login", "tab 0123456", "tab credentials", "Undo tab switch",
                      "Switch to GitHub tab in Edge", "Switch to payroll tab across Chrome windows",
                      'Find "secret" on this page', 'Find "ticket" in the pin tab',
                      'Find "ticket" in the Orders tab then open History',
                      "Find ticket in the Orders tab and Chrome", "Find next match", "Find previous one",
                      "Find the section about a refund on this page", "Go to the secret heading on this page"):
            with self.subTest(typed=typed):
                self.assertEqual(self.turn.choice(self.work, typed, 8), ())
                self.assertFalse(tool_plans.purposes("chrome", typed, 8))
        for typed in ("Find on this page", "Find on page", "git", "Solve Sudoku", "Open History"):
            self.assertIsNone(self.turn.choice(self.work, typed, 8))
        for typed in (None, [], 1, "tab github\n", "tab " + "x" * 120):
            self.assertIsNone(bar.parse("msedge", typed))
        self.assertIsNone(bar.parse("code", "tab github"))

    def test_tab_comparison_keeps_metric_and_cost_without_ai(self):
        for query, metric in (("Which tab is taking all the memory?", "memory"),
                              ("Which three tabs use the most CPU?", "topcpu"),
                              ("Compare tab CPU and memory here", "both")):
            action = self.turn.resolve(self.work, query)
            self.assertEqual((action.task, action.metric), ("measure", metric))
            self.assertEqual(self.turn.choice(self.work, query, 2), ())
            self.assertEqual(self.turn.choice(self.work, query, 3), action.row())
            self.assertTrue(action.command.endswith(" here"))

    def test_next_match_stays_with_a_live_same_window_passage(self):
        page = page_text.PageSearch("chrome", "conference details", 1, None)
        first = self.work.passage = page_text.Passage(page, 101, 44, "a" * 64, monotonic() + 60)
        turn = bar.Turn(self.work, self.window)
        self.assertEqual(turn.choice(self.work, "Find next match", 1)[0], "next")
        self.assertEqual(turn.choice(self.work, "Find previous match", 1)[0], "previous")
        self.assertNotIn(page.phrase, repr(vars(turn)))
        for passage in (None, first._replace(stamp="b" * 64), first._replace(pid=102),
                        first._replace(handle=45), first._replace(expires=monotonic() - 1)):
            self.work.passage = passage
            self.assertFalse(turn.choice(self.work, "Find next match", 2))
        self.assertFalse(bar.Turn(self.work, self.window).choice(self.work, "Find next match", 2))

    def test_grouped_and_other_window_undo_stay_in_ask(self):
        for pid, hwnd, grouped in ((101, 44, True), (101, 45, False), (102, 44, False)):
            self.work.title_receipt = tab_titles.Receipt("chrome", pid, hwnd, 0, 2, "a" * 64, grouped)
            self.assertEqual(bar.Turn(self.work, self.window).choice(self.work, "Undo tab switch", 8), ())

    def test_failure_overlay_accepts_only_static_result_codes(self):
        ink = Annotations(Mock())
        ink.open, ink._send = Mock(), Mock()
        for status in ("", "opened", "verified", "tab_title", "tab\ntext", "example", None, []):
            with self.assertRaisesRegex(ProbeError, "ink_invalid"):
                ink.lookup(101, 44, 91, status)
        ink.open.assert_not_called()
        for task, state, expected in (("switch", "missing", "notab"), ("find_tab", "tab_ambiguous", "manytabs"),
                                      ("find", "missing", "notext"), ("find", "ambiguous", "manyheadings"),
                                      ("next", "missing", "last"), ("previous", "missing", "first")):
            action = bar.Action(task, "private example")
            self.assertIsNone(action.notice("opened"))
            ink.lookup(101, 44, 91, action.notice(state))
            ink._send.assert_called_with("confirm 101 44 91 lookup " + expected)
