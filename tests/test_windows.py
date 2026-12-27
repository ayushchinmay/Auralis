from contextlib import redirect_stderr
from io import StringIO
import unittest
from unittest.mock import patch

from skyfall.audit import packet, timings
from skyfall.cli import main
from skyfall.ollama import ProbeError
from skyfall.windows import parse_steps, run_native


NATIVE = """step 0 50 100
step 1 0.2 10
step 0 0.1 12
step 2 0.3 11
guards ok
"""


class NativeTests(unittest.TestCase):
    def test_no_native_runner_outside_lab(self):
        with patch("skyfall.windows.branch", return_value="main"), patch("skyfall.windows.subprocess.run") as proc:
            with self.assertRaisesRegex(ProbeError, "native_blocked"):
                run_native({}, 1, None)
            proc.assert_not_called()
        with redirect_stderr(StringIO()), patch("skyfall.cli.branch", return_value="main"):
            for mode in ("doctor", "bench", "start"):
                with self.assertRaises(SystemExit):
                    main([mode, "--native"])

    def test_incomplete_or_unordered_results_never_count(self):
        for invalid in ("", NATIVE[:-5], NATIVE + "extra", NATIVE.replace("step 1", "step 2"),
                        NATIVE.replace("0.2", "nan"), NATIVE.replace("50 100", "50 49")):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                parse_steps(invalid, 1)

    def test_metrics_include_first_sample_and_nearest_rank(self):
        rows = parse_steps(NATIVE, 1)
        rows.append({"event": "routing", "status": "ok", "decision_ms": 900})
        stats = timings(rows)
        self.assertEqual(stats["action_ms"], {"n": 4, "correct": 4, "first": 100,
                                              "p50": 11, "p95": 100})
        self.assertEqual(stats["decision_ms"]["n"], 1)
        self.assertEqual(stats["tree_ms"]["p50"], 0.2)

    def test_packet_keeps_allowlisted_native_evidence_only(self):
        rows = parse_steps(NATIVE, 1)
        rows.append(dict(event="native_guards", status="ok", name="private-title", text="private-text"))
        report = packet(rows)
        self.assertIn("fixture actions — 4", report)
        self.assertIn("double-Esc", report)
        self.assertNotIn("private-", report)
