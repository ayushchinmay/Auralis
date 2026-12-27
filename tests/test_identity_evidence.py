import json
import unittest

from benchmarks.compare_identity import REPORT, score


class IdentityEvidence(unittest.TestCase):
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
