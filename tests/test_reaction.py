import unittest
from unittest.mock import patch

from benchmarks.reaction_lab import evidence, stop_evidence
from skyfall.audit import packet, timings
from skyfall.ollama import ProbeError
from skyfall.windows import compiled_helper


class ReactionTests(unittest.TestCase):
    def test_order_and_completion_are_required(self):
        good = b"ok 1 70.106 2\r\nok 2 30.212 3\r\n"
        result = timings(evidence(good, 0, 2))["reaction_ms"]
        self.assertEqual(result, {"n": 2, "correct": 2, "first": 70.106, "p50": 30.212, "p95": 70.106})
        for data, status in ((good, 1), (good, 13), (good, 10), (b"", 0),
                             (good.splitlines()[0], 0), (good.replace(b"ok 2", b"ok 1"), 0),
                             (good + b"unexpected", 0), (good.replace(b"70.106", b"NaN"), 0),
                             (good.replace(b"70.106", b"0.000"), 0)):
            with self.assertRaises(ProbeError):
                evidence(data, status, 2)

    def test_partial_sample_is_marked_interrupted(self):
        for code in (6, 12):
            rows = evidence(b"ok 1 67.126 4\n", code, 40)
            report = packet([*rows, dict(event="summary", status="interrupted", trials=40)])
            self.assertIn("interrupted", report)
            self.assertIn("1/40 verified", report)
            self.assertNotIn("40/40", report)

    def test_interruption_protocol_is_separate(self):
        raw = b"stop 1 0.013400 0.105800\n"
        stats = timings(list(stop_evidence(raw, 1)))
        self.assertEqual(stats["esc_ms"]["first"], .0134)
        self.assertEqual(stats["mouse_ms"]["first"], .1058)
        for invalid in (raw + raw, b"ok 1 0.123 4", raw.replace(b"stop 1", b"stop 2"),
                        raw.replace(b"0.013400", b"0.000000"), b"stop 1 NaN 1.000000"):
            with self.assertRaises(ProbeError):
                list(stop_evidence(invalid, 1))

    def test_reaction_helper_is_lab_only(self):
        with patch("skyfall.windows.branch", return_value="feat/dev"):
            with self.assertRaisesRegex(ProbeError, "native_blocked"), compiled_helper(None, "ReactionLab"):
                self.fail("reaction fixture outside lab")


if __name__ == "__main__":
    unittest.main()
