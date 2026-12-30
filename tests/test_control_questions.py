from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock

from skyfall import control_questions as questions
from skyfall.finder import WindowsFinder, locate


class ControlQuestions(TestCase):
    def test_exact_state(self):
        for state, expected in (("Checked", "Yes, it's checked."), ("Unchecked", "No, it's unchecked."),
                                ("Mixed", "Partly checked.")):
            process = Mock(stdin=BytesIO())
            backend = WindowsFinder(process, iter(["found checkbox -", "scheduled " + state]).__next__)
            result = locate(backend, "Is the Grid checkbox checked?", "ring")
            self.assertEqual(result["answer"], expected)
            self.assertTrue(process.stdin.getvalue().endswith(b"explain ring checked\n"))

    def test_reject_sensitive_or_multi_step(self):
        for text in ("Is password checked?", "Is Grid and then click OK checked?",
                     "How do I uncheck the Security checkbox?", "Is grid tab checked?"):
            self.assertIsNone(questions.parse(text))

    def test_missing_stops(self):
        backend, suggest = Mock(), Mock()
        backend.find.return_value.state = "missing"
        result = locate(backend, "Is the Preview tab selected?", "ring", suggest=suggest)
        self.assertEqual(result["result"], "missing")
        backend.find.assert_called_once_with("tab", "Preview")
        backend.explain.assert_not_called()
        suggest.assert_not_called()
