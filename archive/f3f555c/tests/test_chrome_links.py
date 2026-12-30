"""Regression checks for the request boundary and isolated browser measurements."""
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from benchmarks.chrome_links import score
from skyfall.finder import WindowsFinder, locate
from skyfall.requests import plan


class BrowserLinkTests(TestCase):
    def test_missing_tab_relation_stops_before_any_fallback(self):
        query = "Docs link in Resources group on Build tab"
        self.assertEqual(plan("Circle the "+query, windows=True, limit=6, infer=self.fail).kind, "find")
        proc = Mock()
        finder = WindowsFinder(proc, lambda: "missing")
        self.assertEqual(locate(finder, query, "ring", suggest=self.fail), dict(result="missing", scoped=True))
        proc.stdin.write.assert_called_once_with(b"within link RG9jcw== group UmVzb3VyY2Vz tab QnVpbGQ=\n")

    def test_reserved_tab_and_group_labels_never_go_to_browser(self):
        proc = Mock()
        finder = WindowsFinder(proc, self.fail)
        for group, tab in (("Resources", "Passwords"), ("Recent", "Build"), ("Resources", "API Key")):
            query = f"Docs link in {group} group on {tab} tab"
            self.assertEqual(locate(finder, query, "ring", suggest=self.fail), dict(result="missing", scoped=True))
        proc.stdin.write.assert_not_called()

    def test_chrome_measurements(self):
        data = json.loads((Path(__file__).parents[1]/"docs/chrome-links-evidence.json").read_bytes())
        runs = data["runs"]
        self.assertEqual(score(runs), data["summary"])
        with self.assertRaises(RuntimeError):
            score(runs[:2])
        first = runs[0]
        with self.assertRaises(RuntimeError):
            score([dict(first, removal_ms={"removed": 1, "reassigned": 700}), *runs[1:]])
        first["rows"][2][0] = "scheduled"
        with self.assertRaises(RuntimeError):
            score(runs)
