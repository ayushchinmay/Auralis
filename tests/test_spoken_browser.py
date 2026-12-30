"""Offline checks of installed speech, native target geometry and cancellation."""
from copy import deepcopy
import json
import unittest

from benchmarks.compare_spoken_browser import REPORT, score
from skyfall.config import guide_seconds, MOTION


class SpokenBrowserTests(unittest.TestCase):
    def test_installed_replays(self):
        data = json.loads(REPORT.read_bytes())
        self.assertEqual(set(data), {"0.82.3", "0.82.4"})
        for build, trials in data.items():
            result = score(trials, build)
            self.assertEqual((result["hints"], result["text"], result["interrupted"]), (24, 6, 6))
            self.assertLess(result["median_ms"]["320"], result["median_ms"]["520"])

    def test_rejects_wrong_button_inside_same_layer_and_incomplete_runs(self):
        trials = json.loads(REPORT.read_bytes())["0.82.4"]
        for change in ("adjacent", "missing", "duplicate", "invalid", "interruption", "unverified", "fallback"):
            batch = deepcopy(trials)
            rows = batch[0]["rows"]
            if change == "adjacent":
                # Both layers cover the centers of Back and Forward.
                rows[0]["layer"] = rows[2]["layer"]
            elif change == "missing":
                rows.pop()
            elif change == "duplicate":
                rows[1] = rows[0]
            elif change == "invalid":
                rows[0]["total_ms"] = float("nan")
            elif change == "interruption":
                batch[1]["interrupted"].pop()
            elif change == "unverified":
                batch[0]["installer_sha256"] = "0"*64
            else:
                batch[2]["rows"][0]["layer"] = rows[0]["layer"]
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                score(batch, "0.82.4")

    def test_drawing_times(self):
        for mode, expected in (("slow", 420), ("standard", 280), ("fast", 140), ("instant", 0)):
            self.assertAlmostEqual(guide_seconds("ring") * MOTION[mode] * 1000, expected)
        for tool in ("arrow", "pen", "point"):
            self.assertEqual(guide_seconds(tool), .24)
