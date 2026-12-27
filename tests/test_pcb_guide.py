from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.app_guide import PCB_MENUS, default_note, location, lookup
from skyfall.ask import Workspace
from skyfall.finder import WindowsFinder
from skyfall.ollama import ProbeError


class PCBGuideTests(TestCase):
    def test_packaged_editor_evidence(self):
        import json
        from pathlib import Path
        from benchmarks.compare_short import elapsed
        docs = Path(__file__).parents[1]/"docs"
        evidence = json.loads((docs/"kicad-evidence.json").read_bytes())
        hashes = (docs/"SHA256SUMS-0.59.0.txt").read_text().splitlines()
        self.assertEqual(evidence["paths"], [path for _, path, _, _ in PCB_MENUS])
        self.assertEqual(len(evidence["sessions"]), 3)
        for row in evidence["sessions"]:
            self.assertIn(row["wheel_sha256"]+"  open_computer_use-0.59.0-py3-none-any.whl", hashes)
            self.assertIs(row["checked_bindings"], True)
            self.assertIs(row["wrong_app_declined"], True)
            self.assertEqual(len(row["draw_ms"]), len(PCB_MENUS))
            for value in row["draw_ms"]:
                elapsed(value)

    def test_aliases_keep_the_full_branch(self):
        self.assertEqual(len(set(item[1] for item in PCB_MENUS)), 24)
        for title, path, key, aliases in PCB_MENUS:
            for term in (title, *aliases.split("|")):
                with self.subTest(term=term):
                    dest = location(f"Where is the {term}?", lambda: "PCBNEW.EXE")
                    self.assertEqual((*dest.prefix, dest.label), tuple(path.split(" → ")))
                    self.assertTrue(dest.menu_only)
                    self.assertEqual(dest.default, lookup(None, term+" in KiCad"))
                    note = default_note(*dest.default)
                    self.assertIn(path, note)
                    if key:
                        self.assertIn(key, note)
                    self.assertIsNone(location(f"Where is {term}?", lambda: "eeschema.exe"))

    def test_missing_or_uncertain_never_widens_the_search(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        work = Workspace(session)
        self.addCleanup(work.close)
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(97, writable=True)
        work.check.image_name.return_value = "pcbnew.exe"
        for state in ("missing", "ambiguous", "stale"):
            session.preview.return_value = {"result": state, "menu_lookup": True}
            review = work.preview("In KiCad, where can I find Search?", True)
            session.preview.assert_called_once_with("Where is the Search menu item under View > Panels",
                                                    False, cancelled=None)
            self.assertEqual("Default" in review.title, state == "missing")
            self.assertEqual("Ctrl+G" in review.detail, state == "missing")
            self.assertIsNone(work.pending)
            self.assertIsNone(work.ticket)
            session.preview.reset_mock()
        session.model_call.assert_not_called()

    def test_menu_only_key_formats(self):
        for binding in ("Ctrl+<", "Home", "6", "X"):
            finder = WindowsFinder(Mock(), lambda: f"path {binding} Vmlldw== UmVzZXQ=")
            self.assertEqual(finder.menu_path("Reset")["shortcut"], binding)
        for binding in ("Ctrl+<>", "HomeX", "66", "xx", "X+", "run.exe"):
            finder = WindowsFinder(Mock(), lambda: f"path {binding} Vmlldw== UmVzZXQ=")
            with self.assertRaisesRegex(ProbeError, "control_provider"):
                finder.menu_path("Reset")
