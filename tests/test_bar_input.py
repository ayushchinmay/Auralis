"""Exercise local input boundaries without connecting a microphone."""
from threading import Event
import unittest

from skyfall.parakeet_cpu import utterances


class InputTests(unittest.TestCase):
    quiet = bytes(640)
    loud = b"\x00\x10" * 320

    def capture(self, frames):
        stages = []
        audio = list(utterances(iter(frames), Event(), stages.append))
        return stages, audio

    def test_long_request_and_followup_have_separate_endpoints(self):
        stages, audio = self.capture([self.quiet]*20 + [self.loud]*750 + [self.quiet]*35 +
                                     [self.loud]*60 + [self.quiet]*30)
        self.assertEqual(stages, ["speech", "speech"])
        self.assertEqual(len(audio), 2)
        self.assertIn(self.loud * 750, audio[0])
        self.assertIn(self.loud * 60, audio[1])

    def test_timeout_reports_instead_of_dispatching_a_partial_request(self):
        stages, audio = self.capture([self.loud] * 1600 + [self.quiet] * 35)
        self.assertEqual(stages, ["speech", "too_long"])
        self.assertEqual(audio, [])

    def test_no_dispatch_after_mute(self):
        stop = Event()

        def frames():
            yield from [self.loud] * 20
            stop.set()
            yield from [self.quiet] * 35

        self.assertEqual(list(utterances(frames(), stop, lambda stage: None)), [])
