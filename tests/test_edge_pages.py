"""Offline gates for the private-desktop Edge evidence."""
from copy import deepcopy
import json
from unittest import TestCase

from benchmarks.compare_edge import REPORT, score


class EdgeEvidence(TestCase):
    def setUp(self):
        self.data = json.loads(REPORT.read_bytes())

    def test_cases(self):
        totals = score(self.data)
        for group, n in (("cold", 3), ("repeat", 9), ("additional", 9)):
            self.assertEqual(totals[group]["read_ms"]["n"], n)

    def test_reject_incomplete_observations(self):
        for key, value in (("uri", False), ("visible", False), ("exact", False), ("items", 4),
                           ("polls", []), ("rejected_mismatches", 1), ("read_ms", 0)):
            data = deepcopy(self.data)
            data["sessions"][0]["rows"][0][key] = value
            with self.subTest(field=key), self.assertRaises(RuntimeError):
                score(data)

    def test_reject_wrong_runtime(self):
        for key, value in (("server_ms", []), ("compose_ms", [1]), ("ai", False),
                           ("wheel_sha256", "0"*64), ("server_ms", [999999])):
            data = deepcopy(self.data)
            data["sessions"][1][key] = value
            with self.subTest(field=key), self.assertRaises(RuntimeError):
                score(data)
        self.data["sessions"][1]["probes"][0]["vram_spill"] = True
        with self.assertRaises(RuntimeError):
            score(self.data)
