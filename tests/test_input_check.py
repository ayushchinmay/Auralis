from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.preferences import input_check
from skyfall.ollama import ProbeError


class InputCheckTests(TestCase):
    def setUp(self):
        self.box = Mock()
        self.pending = {}
        self.box.after.side_effect = self.schedule
        self.box.after_cancel.side_effect = self.pending.pop
        with patch("skyfall.preferences.label") as label, patch("skyfall.preferences.tk.Button") as button:
            input_check(self.box, 1)
            self.status = label.return_value
            self.button = button.return_value
            self.start = button.call_args.kwargs["command"]
            self.hide = self.box.bind.call_args.args[1]

    def schedule(self, delay, callback):
        self.assertFalse(self.pending)
        self.pending[1] = callback
        return 1

    def run_check(self, samples):
        tick = Mock(side_effect=samples)
        with patch("skyfall.interruption.session_tick_reader", return_value=tick) as reader:
            self.start()
            self.start()
            reader.assert_not_called()
            for _ in range(41):
                if not self.pending:
                    break
                self.pending.pop(1)()
            reader.assert_called_once_with()
        self.assertFalse(self.pending)
        self.button.configure.assert_called_with(state="normal")
        return self.status.configure.call_args.kwargs["text"]

    def test_quiet_intermittent_and_continuous(self):
        self.assertIn("No input changes", self.run_check([10] * 41))
        self.assertIn("some input", self.run_check([10] + [11] * 40))
        self.assertIn("nearly continuous", self.run_check(range(41)))

    def test_no_false_clear_on_error(self):
        self.assertIn("unavailable", self.run_check([10, ProbeError("tabs_input_unavailable")]))
        self.assertIn("unavailable", self.run_check([OSError()]))

    def test_hiding_card_stops_sampling(self):
        with patch("skyfall.interruption.session_tick_reader") as reader:
            self.start()
            self.pending.pop(1)()
            self.hide(None)
            reader.return_value.assert_called_once_with()
        self.assertFalse(self.pending)
        self.button.configure.assert_called_with(state="normal")
