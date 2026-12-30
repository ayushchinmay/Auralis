import json
import unittest

from benchmarks.compare_identity import REPORT, REUSE, score


class IdentityEvidence(unittest.TestCase):
    def test_reused_connection_stop_and_fresh_followup(self):
        data = json.loads(REUSE.with_name("connection-stop-evidence.json").read_bytes())
        self.assertEqual(data["wheel_sha256"], json.loads(REUSE.read_bytes())[1]["wheel_sha256"])
        self.assertEqual(data["activations"], 0)
        self.assertIs(data["resumed"], True)
        cold, *warm = data["probes"]
        self.assertEqual(cold["status"], "control_cancelled")
        self.assertIs(cold["evicted"], True)
        self.assertIsNone(cold["selected_model"])
        self.assertEqual(len(warm), 4)
        for probe in warm:
            self.assertIs(probe["vram_spill"], False)
            self.assertEqual(probe["selected_model"], probe["candidate"])
        for phase, trial in zip(("probe", "user", "user", "user"), data["rows"], strict=True):
            self.assertEqual(trial["phase"], phase)
            self.assertEqual(trial["calls"], dict(probe=int(phase == "probe"), user=int(phase == "user"), unload=1))
            self.assertTrue(59 <= trial["offset_ms"] <= 100)
            self.assertTrue(0 < trial["return_ms"] < trial["empty_ms"] < 10000)

    def test_reuse_keeps_all_checks(self):
        data = json.loads(REUSE.read_bytes())
        for version, row in score(data, reuse=True).items():
            with self.subTest(version=version):
                self.assertEqual((row["admitted"], row["correct"], row["total"]["n"]), (2, 40, 40))
                self.assertLess(row["total"]["p95_ms"], 1000)
        for key, bad in (("new_connections", 1), ("new_connections", False),
                         ("calls_per_decision", ["tags", "ps", "generate", "ps"])):
            data = json.loads(REUSE.read_bytes())
            data[1][key] = bad
            with self.assertRaises(RuntimeError):
                score(data, reuse=True)

    def test_paired_wheels(self):
        data = json.loads(REPORT.read_bytes())
        for version, row in score(data).items():
            with self.subTest(version=version):
                self.assertEqual((row["admitted"], row["correct"], row["total"]["n"]), (2, 40, 40))
                self.assertLess(row["total"]["p95_ms"], 1000)

    def test_spill_unverified_release_and_invalid_timings(self):
        for key, value in (("empty", False), ("wheel_sha256", "unknown"), ("min_free_bytes", 0)):
            data = json.loads(REPORT.read_bytes())
            data[1][key] = value
            with self.assertRaises(RuntimeError):
                score(data)
        data = json.loads(REPORT.read_bytes())
        data[2]["probes"][0]["vram_spill"] = True
        with self.assertRaises(RuntimeError):
            score(data)
        data = json.loads(REPORT.read_bytes())
        data[0]["rows"][0][1] = float("nan")
        with self.assertRaises(RuntimeError):
            score(data)
