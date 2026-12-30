"""Check the comparable Chrome runs and reject incomplete attribution."""
from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase

from benchmarks.chrome_watch import score


class PanelWatchTests(TestCase):
    def setUp(self):
        self.docs = Path(__file__).parents[1]/"docs"
        self.data = json.loads((self.docs/"chrome-watch-evidence.json").read_bytes())

    def test_packaged_comparison(self):
        prior, current = self.data["runs"]
        self.assertEqual([prior["version"], current["version"]], ["0.54.0", "0.55.0"])
        for run in (prior, current):
            version = run["version"]
            hashes = (self.docs/f"SHA256SUMS-{version}.txt").read_text(encoding="ascii")
            self.assertIn(run["wheel_sha256"]+f"  open_computer_use-{version}-py3-none-any.whl", hashes.splitlines())
            self.assertEqual(score(run), run["summary"])
        self.assertEqual([r[:2] for r in prior["rows"]], [r[:2] for r in current["rows"]])

    def test_missing_or_invalid_observation(self):
        original = self.data["runs"][1]
        for key, val in (("idle_ms", -1), ("rows", original["rows"][:-1])):
            with self.assertRaises(RuntimeError):
                score(dict(original, **{key: val}))
        for col, val in enumerate((original["rows"][1][0], 99, 0, 700, 1, -1)):
            bad = deepcopy(original)
            bad["rows"][0][col] = val
            with self.assertRaises(RuntimeError):
                score(bad)
