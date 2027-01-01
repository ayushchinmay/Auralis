"""Preview routing contracts. Browser fixture results do not establish live search."""
from queue import SimpleQueue
from threading import Event
import unittest
from unittest.mock import Mock

from skyfall.preview import Preview
from skyfall.capabilities import direct_operation


class Compound(unittest.TestCase):
    def setUp(self):
        self.session = Preview(SimpleQueue(), general=True)
        self.session.agent.chat = Mock(side_effect=AssertionError("unexpected inference"))
        self.host = Mock()
        self.host.snapshot.return_value = dict(status="ok", browser=True, hwnd=8,
                                                revision="test", elements=[])
        self.host.request.side_effect = self.request

    def request(self, op, **kw):
        if op == "resolve":
            if kw["value"].casefold() == "chrome":
                return dict(status="ok", app="Google Chrome")
            return dict(status="failed")
        if op == "open":
            self.assertEqual(kw["value"], "Google Chrome")
            return dict(status="ok", hwnd=8)
        if op == "refocus":
            return dict(status="ok")
        if op == "search":
            return dict(status="ok", verified=True)
        self.fail(op)

    def test_browser(self):
        ok, _ = self.session.open(self.host, Event(), "open chrome and search for youtube")
        self.assertTrue(ok)
        self.host.request.assert_called_with("search", revision="test", value="youtube")

    def test_wrong_window(self):
        self.host.snapshot.return_value["hwnd"] = 9
        ok, _ = self.session.open(self.host, Event(), "Open Chrome. Search for boats.")
        self.assertFalse(ok)
        self.assertNotIn("search", [c.args[0] for c in self.host.request.call_args_list])

    def test_protected(self):
        self.host.snapshot.return_value["protectedContent"] = True
        self.assertFalse(self.session.open(self.host, Event(), "Search for trees")[0])
        self.host.request.assert_not_called()

    def test_cancelled(self):
        event = Event()
        event.set()
        self.assertFalse(self.session.open(self.host, event, "Open Chrome and search for boats")[0])
        self.assertNotIn("open", [c.args[0] for c in self.host.request.call_args_list])

    def test_question(self):
        self.assertIsNone(direct_operation("How do I multiply 4 by 5?"))
        self.assertIsNone(direct_operation("Multiply 9 by 7 and save it"))
