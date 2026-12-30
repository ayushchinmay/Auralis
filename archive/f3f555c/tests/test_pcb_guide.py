from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.app_guide import PCB_MENUS, default_note, location, lookup
from skyfall.ask import Workspace
from skyfall.finder import WindowsFinder
from skyfall.ollama import ProbeError


class PCBGuideTests(TestCase):
    def test_phrase_runs_match_packaged_versions(self):
        import json
        from pathlib import Path
        from benchmarks.menu_phrases import QUESTIONS, AMBIGUOUS
        from benchmarks.compare_short import elapsed
        docs = Path(__file__).parents[1]/"docs"
        evidence = json.loads((docs/"menu-phrases-evidence.json").read_bytes())
        for row, version, hits in zip(evidence["routing"], ("0.59.0", "0.60.0"), (4, 30), strict=True):
            hashes = (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines()
            self.assertIn(row["wheel_sha256"]+f"  open_computer_use-{version}-py3-none-any.whl", hashes)
            self.assertEqual(row["version"], version)
            self.assertEqual(row["correct"], [True]*hits + [False]*(len(QUESTIONS)-hits))
        self.assertEqual(len(evidence["sessions"]), 3)
        for run in evidence["sessions"]:
            self.assertEqual(run["wheel_sha256"], evidence["routing"][1]["wheel_sha256"])
            self.assertTrue(run["checked_bindings"] and run["wrong_app_declined"])
            self.assertEqual(run["clarifications"], len(AMBIGUOUS))
            self.assertEqual(len(run["draw_ms"]), len(QUESTIONS))
            for value in run["draw_ms"]:
                elapsed(value)

    def test_conversational_menu_questions(self):
        from benchmarks.menu_phrases import QUESTIONS, score
        self.assertEqual({title for _, title in QUESTIONS}, {item[0] for item in PCB_MENUS})
        self.assertEqual(score(), [True] * len(QUESTIONS))
        for query in ("Where can I edit a footprint then click it?", "Where are the libraries or paths?",
                      "Where can I check design rules and run DRC?", "Route a trace", "Where are my passwords?"):
            self.assertIsNone(location(query, self.fail))
        self.assertEqual(location("Which menu has the Mixer?", lambda: "fl64.exe").prefix, ("View",))
        self.assertEqual(location("Where are the Line Numbers?", lambda: "mousepad").prefix, ("View",))
        self.assertTrue(location("Where do I find Format Painter?", lambda: "winword.exe").ribbon)

    def test_clarify_before_search_or_inference(self):
        from benchmarks.menu_phrases import AMBIGUOUS
        from skyfall.app_guide import pcb_choices, question
        session = Mock()
        work = Workspace(session)
        self.addCleanup(work.close)
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(97, writable=True)
        work.check.image_name.return_value = "pcbnew.exe"
        for text in AMBIGUOUS:
            self.assertIsNone(pcb_choices(text, question(text), lambda: "eeschema.exe"))
            answer = work.preview(text, True)
            self.assertEqual((answer.kind, answer.outcome), ("find", "abstain"))
            self.assertIn("Did you mean", answer.detail)
            self.assertIsNone(work.ticket)
            self.assertIsNone(work.pending)
        session.preview.assert_not_called()
        session.model_call.assert_not_called()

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
