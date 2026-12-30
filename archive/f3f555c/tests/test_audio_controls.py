import json
import unittest
from unittest.mock import Mock

from benchmarks.grounding_lab import sky
from benchmarks.compare_audio_controls import REPORT, score
from skyfall.finder import locate, lookup, WindowsFinder
from skyfall.grounding import shortened
from skyfall.session import guidance
from skyfall.tours import parse
from tests.test_descriptions import buttons


class AudioControls(unittest.TestCase):
    def test_packaged_comparison(self):
        data = json.loads(REPORT.read_bytes())
        report = score(data)
        self.assertEqual([side["correct"] for side in report["mixer"].values()], [62, 72, 40])
        self.assertEqual(report["calls"], {"0.70.0": 24, "0.71.1": 10})
        self.assertEqual(report["faster"], 14)
        self.assertEqual(report["matched_before"]["n"], 4)
        self.assertEqual(report["matched_after"]["n"], 4)
        self.assertEqual(report["all_ms"]["0.71.1"]["n"], 72)
        transfer = report["transport"]
        self.assertEqual([transfer[k]["correct"] for k in ("prior", "current", "reference")], [16, 27, 15])
        self.assertEqual(transfer["current"]["refused"], 14)
        self.assertEqual(report["windows_ms"]["n"], 14)

    def test_invalid_evidence_is_rejected(self):
        for change in (
            lambda d: d["mixer"][1]["mixer"]["rows"].pop(),
            lambda d: d["mixer"][2]["mixer"]["rows"][0].__setitem__(1, 4),
            lambda d: d["mixer"][0]["probes"][0].update(vram_spill=True),
            lambda d: d["transport"][1]["transport"]["rows"][0].__setitem__(2, True),
            lambda d: d["transport"][0]["transport"].update(activations=1),
            lambda d: d["windows"].update(activations=1),
            lambda d: d["versions"].update({"0.71.1": "0"*64}),
        ):
            data = json.loads(REPORT.read_bytes())
            change(data)
            with self.subTest(line=change.__code__.co_firstlineno), self.assertRaises((RuntimeError, ValueError)):
                score(data)

    def test_guidance_preserves_initials_in_single_hints_and_tours(self):
        app = buttons("Audio Settings", "Track Volume", "Assign")
        for text in ("Circle the AS button", "Point to AS button?", "PLEASE underline the AS BUTTON"):
            self.assertEqual(sky(app, guidance(text)[1]), 0)
        self.assertIsNone(sky(app, guidance("Circle the as button")[1]))
        steps = parse("Circle AS button then underline the TV button", 2)
        self.assertEqual([step.name for step in steps], ["AS", "TV"])

    def test_word_prefixes_preserve_order_and_qualifiers(self):
        app = buttons("Favorite Plugins", "Plugin Favorites", "Favorite Master Plugins", "Audio Settings")
        self.assertEqual(sky(app, "fav plu button"), 0)
        self.assertEqual(sky(app, "plu fav button"), 1)
        self.assertEqual(sky(app, "fav mas plu button"), 2)
        for request in ("fav plu", "fa plu button", '"fav plu" button', "fav plu checkbox",
                        "fav plu ext button", "fav plu link", "rav plu button"):
            self.assertIsNone(sky(app, request), request)
        self.assertIsNone(sky(buttons("Favorite Plugins", "Favorite Plucks"), "fav plu button"))

    def test_two_initials_are_explicit_and_never_prefix_lookup(self):
        app = buttons("Assign", "Audio Settings", "Audio Stereo Settings", "ASIO")
        self.assertEqual(sky(app, "AS button"), 1)
        for text in ("AS", "as button", "As button", "AS tab", "AS checkbox", '"AS" button'):
            self.assertIsNone(sky(app, text), text)
        for name in ("ASIO", "Assignment", "Archive", "A Selection", "Audio Sub", "Audio Sync"):
            if name in ("Audio Sub", "Audio Sync"):
                self.assertIsNone(sky(buttons("Audio Settings", name), "AS button"))
            else:
                self.assertIsNone(sky(buttons(name), "AS button"))
        for code in ("OK", "GO", "UP", "DO", "NO", "ON", "IF", "OR"):
            self.assertIsNone(shortened("button", code))
        for label in ("Password Settings", "Account Settings", "Delete Selection", "Run Script"):
            initials = "".join(word[0] for word in label.split())
            self.assertIsNone(sky(buttons(label), initials+" button"))

    def test_exact_titles_win_and_ambiguity_never_triggers_ai(self):
        for name, full in (("AS", "Audio Settings"), ("fav plu", "Favorite Plugins")):
            for labels in ((full, name, full), (name, full), (full, name)):
                app = buttons(*labels)
                self.assertEqual(sky(app, name+" button"), labels.index(name))
                self.assertFalse(app.pending[2].partial)
            self.assertEqual(locate(buttons(full, full), name+" button", "ring",
                                    suggest=self.fail)["result"], "ambiguous")

    def test_known_description_is_exact_and_cannot_drop_a_qualifier(self):
        app = buttons("Settings", "Audio", "Export Mix", "Preview", "Reverse", "Reverse Audio Clip")
        for text in ("where do I change audio preferences", "play the audio backwards", "AS button",
                     "listen to the mix before I export", "snap to the beat", "freeze this track"):
            self.assertEqual(locate(app, text, "ring", suggest=self.fail)["result"], "missing", text)
        for phrase, title in (("play this audio backwards", "Reverse Audio"),
                              ("preview my mix before rendering", "Render Preview"),
                              ("change midi preferences", "MIDI Settings"),
                              ("configure my recording preferences", "Recording Settings")):
            self.assertEqual(sky(buttons(title), phrase), 0)
            self.assertIsNone(sky(buttons(title), phrase + " then save"))
            self.assertIsNone(sky(buttons(title), phrase + " or upload"))

    def test_bridge_preserves_explicit_case_and_rechecks_live_competitors(self):
        child = Mock()
        backend = WindowsFinder(child, lambda: "possible")
        self.assertTrue(lookup(backend, "button", "AS", lambda: None).partial)
        child.stdin.write.assert_called_once_with(b"hint button QVM=\n")
        for replacement in ("Audio Sync", "AS"):
            app = buttons("Audio Settings", "Other")
            self.assertTrue(lookup(app, "button", "AS", lambda: None).partial)
            app.app.get_child_at_index(1).get_name = lambda: replacement
            app._hint = Mock(side_effect=AssertionError("stale hint"))
            self.assertEqual(app.show("point"), "stale")
            app._hint.assert_not_called()
