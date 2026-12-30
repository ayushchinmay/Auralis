from contextlib import nullcontext
from io import BytesIO
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import voice


class WakeTests(TestCase):
    def test_phrase(self):
        self.assertTrue(voice.valid_phrase(voice.DEFAULTS["wake_phrase"]))
        for value in ("", "cursor", "Hi  cursor", "Hey\ncursor", "Hey cursor!", "one two three four five", None):
            self.assertFalse(voice.valid_phrase(value))

    def test_explicit_permission(self):
        with patch.object(voice, "compiled_helper") as build:
            with self.assertRaises(voice.ProbeError):
                voice.listen(Mock(), {}, focus=123, finder=False, stop=Event(), update=Mock(), wake=True)
            build.assert_not_called()

    def test_one_arm(self):
        for outcome in (b"expired", b"awake"):
            proc = Mock(stdin=BytesIO(), stdout=BytesIO(b"armed\n" + outcome + b"\n"))
            proc.wait.return_value = 0
            events = []
            with patch.object(voice, "child", return_value=nullcontext(proc)):
                ok = voice.await_wake("fixture", "Hello Studio", 123, Event(), events.append)
            self.assertEqual(ok, outcome == b"awake")
            self.assertEqual(proc.stdin.getvalue(), b"arm hello studio\n")
            self.assertEqual(events, ["armed", "awake"] if ok else ["armed"])

    def test_expired_skips_command(self):
        with patch.object(voice, "compiled_helper", side_effect=lambda *_: nullcontext("fixture")), \
                patch.object(voice, "await_wake", return_value=False), patch.object(voice, "transcribe") as start:
            draft = voice.listen(Mock(), {}, approved=True, focus=123, finder=False, stop=Event(), update=Mock(), wake=True)
            self.assertEqual(draft.outcome, "timeout")
            start.assert_not_called()
