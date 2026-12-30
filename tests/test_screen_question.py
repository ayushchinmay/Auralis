"""Only a reference to an observed UI control can cross this read-only boundary."""
import unittest
from unittest.mock import Mock

from skyfall.agent import Agent
from skyfall.ollama import ModelStop


class QuestionTests(unittest.TestCase):
    def setUp(self):
        self.host = Mock()
        self.screen = dict(status="ok", revision="shot", hwnd=3, window="Fixture",
                           elements=[dict(role="button", label="Export", id=6, focused=False)])
        self.detail = dict(status="ok", role="button", label="Export", location="upper right", state="")
        self.agent = Agent(self.host)
        self.agent.chat = Mock(return_value="#6")

    def ask(self):
        with ModelStop() as stop:
            return self.agent.ask("Which control exports this view?", stop, app="Fixture")

    def test_visual_answer_from_current_control_only(self):
        self.host.request.side_effect = [self.screen, self.detail]
        answer = self.ask()
        self.assertIn("Export", answer)
        self.assertIn("upper right", answer)
        self.assertTrue(self.agent.verified)
        self.assertEqual([c.args[0] for c in self.host.request.call_args_list], ["inspect", "describe"])
        self.assertEqual(self.host.request.call_args.kwargs["revision"], "shot")
        self.host.act.assert_not_called()

    def test_model_cannot_press_or_invent(self):
        self.host.request.return_value = self.screen
        for result in ("press #6", "6\npress 6", "7", "", "0", "#6 clicked"):
            self.agent.chat.return_value = result
            self.ask()
            self.assertFalse(self.agent.verified)
        self.assertEqual(set(c.args[0] for c in self.host.request.call_args_list), {"inspect"})
        self.host.act.assert_not_called()

    def test_changed_control_is_not_an_answer(self):
        self.host.request.side_effect = [self.screen, dict(status="blocked", reason="Control changed.")]
        self.assertEqual(self.ask(), "Control changed.")
        self.assertFalse(self.agent.verified)

    def test_missing_target_never_starts_model_or_app(self):
        self.host.request.return_value = dict(status="blocked", reason="Select one window.")
        self.assertEqual(self.ask(), "Select one window.")
        self.agent.chat.assert_not_called()
        self.host.request.assert_called_once_with("inspect", value="Fixture")
