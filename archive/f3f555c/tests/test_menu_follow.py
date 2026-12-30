"""Validate the retained Windows popup trials and the separate closed-menu check."""
import json
from pathlib import Path
from unittest import TestCase

from benchmarks.compare_short import elapsed
from skyfall.app_guide import PCB_MENUS


class MenuFollowTests(TestCase):
    def test_packaged_menu_follow(self):
        folder = Path(__file__).parents[1]/"docs"
        results = json.loads((folder/"menu-follow-evidence.json").read_bytes())
        digest = results["wheel_sha256"]
        self.assertIn(digest + "  open_computer_use-0.64.0-py3-none-any.whl",
                      (folder/"SHA256SUMS-0.64.0.txt").read_text().splitlines())
        for row, aware in zip(results["sessions"], (False, True), strict=True):
            self.assertIs(row["aware"], aware)
            self.assertIs(row["cleared"], True)
            self.assertIs(row["wrong_declined"], True)
            self.assertEqual(row["activations"], 0)
            self.assertEqual(len(row["follow_ms"]), 5)
            for first, nested, dismissed in row["follow_ms"]:
                for value in (first, nested, dismissed):
                    elapsed(value)
                self.assertLess(max(first, nested), 1500)
                self.assertLess(dismissed, 800)

    def test_closed_editor_results_kept_separate(self):
        folder = Path(__file__).parents[1]/"docs"
        results = json.loads((folder/"menu-follow-evidence.json").read_bytes())
        editor = results["closed_editor"]
        self.assertEqual(editor["wheel_sha256"], results["wheel_sha256"])
        self.assertIs(editor["wrong_app_declined"], True)
        self.assertIs(editor["checked_bindings"], True)
        self.assertEqual(len(editor["draw_ms"]), len(PCB_MENUS))
        for value in editor["draw_ms"]:
            elapsed(value)
