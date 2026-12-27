from contextlib import nullcontext
import json
from pathlib import Path
from statistics import median
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.app_guide import (SCHEMATIC_MENUS, default_note, location, lookup,
                               named_location, question, search)
from skyfall.ask import Workspace
from skyfall.finder import menu_request
from skyfall.voice import guide_vocabulary


class SchematicGuideTests(TestCase):
    def test_prepared_guide_startup_pairs_and_connection_cost(self):
        from benchmarks.compare_kicad_speech import compare_startup, STARTUP
        data = json.loads(STARTUP.read_bytes())
        result = compare_startup(data)
        original, current = result["0.74.1"], result["0.75.0"]
        for record in (original, current):
            self.assertGreater(record["first_plus_connect_ms"], record["first_ms"])
            self.assertEqual(sum(m["n"] for m in record["modes"].values()), 24)
        self.assertLess(current["first_plus_connect_ms"], original["first_plus_connect_ms"])
        for field, invalid in (("connect_ms", -1), ("prepared", False), ("connect_ms", float("nan"))):
            items = data["0.75.0"]
            with self.assertRaises(RuntimeError):
                compare_startup({**data, "0.75.0": [{**items[0], field: invalid}, *items[1:]]})
        # Change a matched pair together, leaving each version internally consistent.
        for run in data["0.75.0"]:
            if run["editor"] == "pcb":
                run["rows"][0]["last"] -= 1
        with self.assertRaisesRegex(RuntimeError, "unpaired audio"):
            compare_startup(data)

    def test_paced_speech_to_verified_windows_hint(self):
        from benchmarks.compare_kicad_speech import score, EVIDENCE, CASES
        data = json.loads(EVIDENCE.read_bytes())
        results = score(data)
        for mode in ("instant", "standard"):
            self.assertEqual(results[mode]["n"], 12)
        self.assertLess(results["instant"]["median_ms"]["after_voice"],
                        results["standard"]["median_ms"]["after_voice"])
        guide = guide_vocabulary()
        for editor, cases in CASES.items():
            binary = "pcbnew.exe" if editor == "pcb" else "eeschema.exe"
            for utterance, title, path, key in cases:
                draft = guide[utterance]
                target = named_location(draft, question(draft), lambda: binary)
                self.assertEqual(target.default[1:], (title, key or path))
                self.assertEqual(" → ".join((*target.prefix, target.label)), path)
        for field, invalid in (("rows", []), ("checked_bindings", False), ("motion", "instant"),
                               ("installer_sha256", "0"*64), ("wrong_app_declined", False)):
            with self.assertRaises(RuntimeError):
                score([{**data[0], field: invalid}, *data[1:]])
        row = data[-1]["rows"][-1]
        for field, invalid in (("ms", [1]*8), ("last", row["last"]-1), ("case", 0)):
            with self.assertRaises(RuntimeError):
                score([*data[:-1], dict(data[-1], rows=[*data[-1]["rows"][:-1], {**row, field: invalid}])])

    def test_recorded_native_and_cpu_voice_results(self):
        from benchmarks.installed_voice_lab import GUIDES, SCHEMATIC, REFUSALS
        from benchmarks.compare_short import elapsed

        docs = Path(__file__).parents[1] / "docs"
        records = json.loads((docs / "schematic-evidence.json").read_bytes())
        manifest = (docs / "SHA256SUMS-0.70.0.txt").read_text().splitlines()
        voice = records["voice"]
        digest = voice["installer_sha256"]
        self.assertIn(digest + "  Open-Computer-Use-0.70.0-Windows-x64-Setup.exe", manifest)
        self.assertEqual(voice["drafts"], (["correct"] * len(GUIDES + SCHEMATIC)
                                          + ["declined"] * len(REFUSALS)) * 2)
        self.assertEqual(len(records["schematic"]), 3)
        warm = []
        for run in [*records["schematic"], records["pcb"]]:
            schematic = run is not records["pcb"]
            self.assertEqual(run["installer_sha256"], digest)
            self.assertIs(run["checked_bindings"], True)
            self.assertIs(run["wrong_app_declined"], True)
            self.assertEqual(run["clarifications"], 4 if schematic else 0)
            times = [elapsed(ms) for ms in run["draw_ms"]]
            self.assertEqual(len(times), len(SCHEMATIC_MENUS) if schematic else 24)
            if schematic:
                warm.extend(times[1:])
        self.assertEqual(median(warm), 19.27)

    def test_paths_are_scoped_to_the_right_executable(self):
        self.assertEqual(len({path for _, path, _, _ in SCHEMATIC_MENUS}), 32)
        for title, path, key, aliases in SCHEMATIC_MENUS:
            for term in (title, *aliases.split("|")):
                with self.subTest(term=term):
                    text = f"Where is the {term}?"
                    dest = location(text, lambda: "EESCHEMA.EXE")
                    self.assertTrue(dest.menu_only)
                    self.assertEqual((*dest.prefix, dest.label), tuple(path.split(" → ")))
                    self.assertTrue(menu_request(f"Where is the {dest.label} menu item under "
                                                 + " > ".join(dest.prefix)))
                    self.assertIn(path, default_note(*dest.default))
                    self.assertEqual(dest.default[2], key or path)
                    self.assertIsNone(location(text, lambda: "pcbnew.exe"))
                    self.assertIsNone(lookup(None, term + " in KiCad PCB Editor"))
                    for name in ("KiCad", "Eeschema", "KiCad Schematic Editor"):
                        named = f"In {name}, where can I find {term}?"
                        self.assertEqual(named_location(named, question(named), lambda: "eeschema.exe"), dest)
                        self.assertIsNone(named_location(named, question(named), lambda: "pcbnew.exe"))

    def test_no_action_from_uncertainty_or_ambiguous_terms(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        work = Workspace(session)
        self.addCleanup(work.close)
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(99, writable=True)
        work.check.image_name.return_value = "eeschema.exe"
        for term in ("labels", "symbols", "buses", "sheets"):
            for text in (f"Where are {term}?", f"Where are the {term} in KiCad?",
                         f"In Eeschema, where can I find {term}?"):
                answer = work.preview(text, True)
                self.assertEqual((answer.title, answer.outcome), ("Which schematic tool?", "abstain"))
        for query in ("Where is DRC in KiCad?", "Guide for wire tool in Eeschema",
                      "Where is ERC then click it in KiCad?", "Shortcut for global labels in KiCad"):
            self.assertEqual(work.preview(query, True).kind, "reference")
        session.preview.assert_not_called()
        for state in ("missing", "ambiguous", "stale"):
            session.preview.return_value = {"result": state, "menu_lookup": True}
            review = work.preview("Where are the global labels in KiCad?", True)
            session.preview.assert_called_once_with("Where is the Place Global Labels menu item under Place",
                                                    False, cancelled=None)
            self.assertEqual("Ctrl+L" in review.detail, state == "missing")
            self.assertEqual("Default" in review.title, state == "missing")
            self.assertIsNone(work.pending)
            self.assertIsNone(work.ticket)
            session.preview.reset_mock()
        session.model_call.assert_not_called()

    def test_spoken_abbreviations_and_path_search(self):
        phrases = guide_vocabulary()
        for letters, title in (("e r c", "Electrical Rules Checker"), ("b o m", "Bill of materials")):
            draft = phrases["where is the " + letters + " in key cad schematic"]
            self.assertEqual(lookup(None, question(draft))[1], title)
        matches = list(search("eeschema view panels"))
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0][1], [("Hierarchy Navigator", "Ctrl+H"), ("Net Navigator", "View → Panels → Net Navigator")])
