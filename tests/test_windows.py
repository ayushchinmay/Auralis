from contextlib import redirect_stderr
from io import StringIO
from queue import Empty
from subprocess import TimeoutExpired
from threading import Event
import unittest
from unittest.mock import patch

from skyfall.audit import packet, timings
from skyfall.cli import main
from skyfall.ollama import ProbeError
from skyfall.windows import helper_process, parse_steps, run_native


NATIVE = """step 0 50 100
step 1 0.2 10
step 0 0.1 12
step 2 0.3 11
guards ok
"""


class NativeTests(unittest.TestCase):
    def test_installed_stop_measurements_match_distribution_checksums(self):
        for version, filename in (("0.81.0", "installed-stop-evidence.json"),
                                  ("0.82.0", "installed-082-evidence.json")):
            with self.subTest(version=version):
                self.check_stop_measurements(version, filename)

    def check_stop_measurements(self, version, filename):
        import json
        from pathlib import Path
        from math import isfinite
        from benchmarks.compare_linux_stop import compare
        docs = Path(__file__).parents[1]/"docs"
        record = json.loads((docs/filename).read_bytes())
        self.assertEqual(record["version"], version)
        linux = compare({version: record["linux"]}, (version,))[version]
        self.assertEqual(sum(mode["n"] for mode in linux.values()), 48)
        win = record["windows"]
        name = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
        self.assertIn(win["exe_sha256"]+"  "+name, (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines())
        trials = win["trials"]
        self.assertEqual(len(trials), 6)
        for row in trials:
            self.assertIs(type(row["polling"]), bool)
            self.assertTrue(0 < row["hide_ms"] < 250)
            self.assertTrue(isfinite(row["cancel_ms"]))
            self.assertTrue(0 < row["cancel_ms"] < 250 if row["polling"] else row["cancel_ms"] > 400)
        for enabled in (True, False):
            group = [r for r in trials if r["polling"] is enabled]
            self.assertEqual(sorted(r["delay_ms"] for r in group), [51, 87, 124])

    def test_cancel_polling_respects_one_deadline_and_does_not_drain_late_data(self):
        self.enterContext(patch("skyfall.windows.subprocess.CREATE_NO_WINDOW", 0, create=True))
        process = self.enterContext(patch("skyfall.windows.subprocess.Popen")).return_value.__enter__.return_value
        process.wait.return_value = 0
        self.enterContext(patch("skyfall.windows.Thread"))
        get = self.enterContext(patch("skyfall.windows.Queue")).return_value.get
        with helper_process("fixture") as (_, receive):
            stop = Event()
            get.side_effect = Empty
            with patch("skyfall.windows.monotonic", side_effect=[0, 0, 9.999, 10]):
                with self.assertRaisesRegex(ProbeError, "native_timeout"):
                    receive(cancelled=stop)
            self.assertEqual(get.call_count, 2)
            self.assertEqual(get.call_args_list[0].kwargs["timeout"], .01)
            self.assertAlmostEqual(get.call_args.kwargs["timeout"], .001)
            get.reset_mock()
            def interrupt(*, timeout):
                stop.set()
                raise Empty
            get.side_effect = interrupt
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                receive(cancelled=stop)
            get.assert_called_once()

    def test_stop_during_helper_teardown_after_eof_discards_success(self):
        self.enterContext(patch("skyfall.windows.subprocess.CREATE_NO_WINDOW", 0, create=True))
        process = self.enterContext(patch("skyfall.windows.subprocess.Popen")).return_value.__enter__.return_value
        self.enterContext(patch("skyfall.windows.Thread"))
        self.enterContext(patch("skyfall.windows.Queue")).return_value.get.return_value = None
        stop = Event()
        process.poll.return_value = None

        def stalled(*, timeout):
            if process.kill.called:
                return 1
            self.assertLessEqual(timeout, .01)
            stop.set()
            raise TimeoutExpired("fixture", timeout)

        process.wait.side_effect = stalled
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            with helper_process("fixture") as (_, receive):
                receive(cancelled=stop, eof=True)
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)

    def test_input_racing_reply_retires_owned_helper_before_wait_even_when_caught(self):
        self.enterContext(patch("skyfall.windows.subprocess.CREATE_NO_WINDOW", 0, create=True))
        process = self.enterContext(patch("skyfall.windows.subprocess.Popen")).return_value.__enter__.return_value
        self.enterContext(patch("skyfall.windows.Thread"))
        get = self.enterContext(patch("skyfall.windows.Queue")).return_value.get
        stop = Event()

        def late_reply(*, timeout):
            stop.set()
            return "ready"

        get.side_effect = late_reply
        process.poll.return_value = None
        process.wait.side_effect = lambda **kw: process.kill.assert_called_once_with()
        with helper_process("fixture") as (_, receive):
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                receive(cancelled=stop)
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                receive()
        get.assert_called_once()
        process.kill.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)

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
