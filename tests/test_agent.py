"""Regression tests. Real Windows observations are documented separately."""
import unittest
from queue import SimpleQueue
from threading import Event
from unittest.mock import Mock

from skyfall.agent import Agent, Step, parse
from skyfall.ollama import ModelStop
from skyfall.runner import Launcher, launch_name


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.host = Mock()
        self.agent = Agent(self.host)
        self.agent.predict = Mock()
        self.rows = [{"role": "document", "label": "Text", "focused": True, "id": 7}]
        self.host.snapshot.return_value = {"status": "ok", "hwnd": 23, "window": "Example",
                                           "elements": self.rows, "revision": "fresh"}

    def task(self, goal):
        with ModelStop() as stop:
            return self.agent.run(goal, stop, lambda _: None)

    def test_single_live_element(self):
        self.assertEqual(parse('click [#7]', self.rows), Step("press", index=7))
        self.assertEqual(parse('type 7 “a.b/c”', self.rows), Step("type", "a.b/c", 7))
        for bad in ('press 0', 'press #8', 'press #7\npress #7', 'type 7 3', 'open ""', 'shell "hello"'):
            self.assertIsNone(parse(bad, self.rows))

    def test_model_claim_is_not_a_receipt(self):
        self.agent.predict.return_value = 'done "Absolutely complete"'
        self.assertIn("couldn’t verify", self.task("Can you launch Example?"))
        self.host.act.assert_not_called()

    def test_untrusted_label_cannot_request_an_app(self):
        self.agent.predict.return_value = 'open "Unrelated"'
        self.assertIn("Which installed", self.task("Bring up Example"))
        self.host.request.assert_not_called()

    def test_compound_goal_does_not_end_at_first_open(self):
        self.agent.predict.side_effect = ['open "Example"', 'type 7 "test words"', 'done "ok"']
        self.host.request.side_effect = [dict(status="failed"), dict(status="ok", app="Example"),
                                         dict(status="ok", hwnd=23), dict(hwnd=23)]
        self.host.act.return_value = dict(status="ok", verified=True)
        self.assertIn("Text verified", self.task("Open Example and type test words"))
        self.host.act.assert_called_once_with(self.host.snapshot.return_value, "type", 7, "test words")

    def test_reject_model_invented_payload(self):
        self.agent.predict.side_effect = ['open "Example"', 'type 7 "not requested"']
        self.host.request.side_effect = [dict(status="ok", app="Example"), dict(status="ok", hwnd=23),
                                         dict(hwnd=23)]
        self.assertIn("exact text", self.task("Please open Example and type hello"))
        self.host.act.assert_not_called()

    def test_press_needs_confirmation(self):
        self.agent.predict.side_effect = ['open "Example"', 'press 7']
        self.host.request.side_effect = [dict(status="ok", app="Example"), dict(status="ok", hwnd=23),
                                         dict(hwnd=23)]
        self.assertIn("No button", self.task("Please open Example then click the button"))
        self.host.act.assert_not_called()

    def test_launcher_does_not_open_partial_or_revoked_request(self):
        self.assertEqual(launch_name("Open One and Two."), "One and Two")
        host, ticket = Mock(), Event()
        launcher = Launcher(SimpleQueue())
        host.request.return_value = dict(status="ok", app="One")
        self.assertFalse(launcher.open(host, ticket, "One and Two")[0])
        ticket.set()
        self.assertFalse(launcher.open(host, ticket, "One")[0])
        self.assertEqual([c.args[0] for c in host.request.call_args_list], ["resolve", "resolve"])

    def test_stale_focus_does_not_count(self):
        self.host.request.side_effect = [dict(status="ok", app="Example"),dict(status="ok", app="Example"),
                                         dict(status="ok", hwnd=23), dict(hwnd=24)]
        self.assertIn("Focus changed", self.task("Open Example"))
        self.agent.predict.assert_not_called()
