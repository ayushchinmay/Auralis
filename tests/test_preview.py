"""The hands-free bar executes current user requests without an approval round trip."""
from queue import SimpleQueue
from threading import Event
import unittest
from unittest.mock import Mock, patch

from skyfall.preview import Preview
from skyfall.host import Desktop


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.events = SimpleQueue()
        self.session = Preview(self.events)
        self.host = Mock()
        self.ticket = Event()
        self.host.snapshot.return_value = {
            "status": "ok", "hwnd": 30, "revision": "r", "window": "Typing test",
            "elements": [dict(id=4, role="document", label="Text", focused=True)]}
        self.host.request.side_effect = self.host_call
        self.host.act.return_value = dict(status="ok", verified=True)

    def host_call(self, op, **kw):
        if op == "resolve":
            if kw["value"] == "Studio":
                return dict(status="ok", app="Studio")
            return dict(status="failed", reason="no match")
        if op == "windows":
            return dict(status="ok", windows=["Studio", "Second"])
        if op in ("open", "front"):
            return dict(status="ok", hwnd=30, app="Studio")
        self.fail(op)

    def run_request(self, text, *lines):
        self.session.agent.predict = Mock(side_effect=lines)
        return self.session.open(self.host, self.ticket, text)

    def test_compound_input_uses_fresh_number_and_verbatim_text(self):
        ok, answer = self.run_request("Open Studio, then type Hello world", 'open "Studio"',
                                      'type #4 "Hello world"', 'done "ok"')
        self.assertTrue(ok, answer)
        self.host.act.assert_called_once_with(self.host.snapshot.return_value, "type", 4, "Hello world")

    def test_search_text_is_data_and_never_queues_a_permission_dialog(self):
        self.host.snapshot.return_value.update(browser=True)
        self.session.ready = True
        self.session.thread = Mock()
        queries = ("Neil.fun password game", "install and uninstall software",
                   "registry 12345678", "example@invalid.test", "a" * 90)
        for query in queries:
            with self.subTest(query=query):
                self.host.request.side_effect = [dict(status="ok"), dict(verified=True)]
                self.session.agent.chat = Mock(return_value='search "' + query + '"')
                ok, message = self.session.open(self.host, self.ticket, "Search the web for " + query)
                self.assertTrue(ok, message)
                self.host.request.assert_called_with("search", revision="r", value=query)
                while not self.events.empty():
                    self.assertNotEqual(self.events.get()[1], "confirm")

    def test_user_request_still_bounds_the_search(self):
        self.host.snapshot.return_value.update(browser=True)
        self.session.agent.chat = Mock(return_value='search "other text"')
        ok, _ = self.session.open(self.host, self.ticket, "Search for cloud formations")
        self.assertFalse(ok)
        self.host.request.assert_not_called()

    def test_unsupported_action_stops_instead_of_waiting_for_a_click(self):
        self.host.snapshot.return_value["elements"] = [
            dict(id=1, role="button", label="Delete", focused=False)]
        self.session.agent.chat = Mock(return_value='use "Delete"')
        ok, _ = self.session.open(self.host, self.ticket, "Press Delete")
        self.assertFalse(ok)
        self.host.act.assert_not_called()
        while not self.events.empty():
            self.assertNotEqual(self.events.get()[1], "confirm")

    def test_single_launch_skips_generation(self):
        ok, answer = self.run_request("Open Studio")
        self.assertTrue(ok, answer)
        self.session.agent.predict.assert_not_called()

    def test_no_press_or_generated_navigation_without_approval(self):
        for line in ('press #4', 'goto "example.org"'):
            with self.subTest(line=line), patch("skyfall.agent.navigate") as nav:
                ok, _ = self.run_request("Start Studio and press example.org", 'open "Studio"', line)
                self.assertFalse(ok)
                self.host.act.assert_not_called()
                nav.assert_not_called()

    def test_new_request_does_not_reuse_the_previous_document(self):
        self.session.agent.previous = (30, 1e12)
        ok, _ = self.run_request("Type hello", 'type #4 "hello"', 'type #4 "hello"')
        self.assertFalse(ok)
        self.host.act.assert_not_called()

    def test_cancelled_inference_never_dispatches(self):
        def interrupted(*_):
            self.ticket.set()
            return 'open "Studio"'
        self.session.agent.predict = interrupted
        ok, _ = self.session.open(self.host, self.ticket, "Bring up Studio")
        self.assertFalse(ok)
        self.host.request.assert_not_called()

    def test_window_list_does_not_press_anything(self):
        ok, text = self.run_request("What windows are visible?", "windows")
        self.assertTrue(ok)
        self.assertEqual(text, ["Studio", "Second"])
        self.host.act.assert_not_called()

    def test_never_types_in_an_unfocused_or_generic_field(self):
        for role, focused in (("edit", True), ("document", False)):
            row = self.host.snapshot.return_value["elements"][0]
            row.update(role=role, focused=focused)
            ok, _ = self.run_request("Start Studio and type hello", 'open "Studio"', 'type #4 "hello"')
            self.assertFalse(ok)
            self.host.act.assert_not_called()

    def test_unverified_input_does_not_count_as_success(self):
        self.host.act.return_value = {"status": "failed", "reason": "Content changed."}
        ok, text = self.run_request("Start Studio and type hello", 'open "Studio"', 'type #4 "hello"')
        self.assertFalse(ok)
        self.assertEqual(text, "Content changed.")

    def test_cancellation_only_interrupts_its_own_active_native_dispatch(self):
        host = Desktop()
        host.proc = Mock()
        host.proc.poll.return_value = None
        host.interrupt(self.ticket)
        host.proc.kill.assert_not_called()
        host.dispatching = Event()
        host.interrupt(self.ticket)
        host.proc.kill.assert_not_called()
        host.dispatching = self.ticket
        host.interrupt(self.ticket)
        host.proc.kill.assert_called_once()

    def test_revoked_ticket_cannot_write_to_native_pipe(self):
        host = Desktop()
        host.proc = Mock()
        host.ticket = self.ticket
        self.ticket.set()
        with self.assertRaises(InterruptedError):
            host.request("open", value="Studio")
        host.proc.stdin.write.assert_not_called()
        self.assertIsNone(host.dispatching)
