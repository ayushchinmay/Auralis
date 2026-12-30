import json
from threading import Event
import unittest
from unittest.mock import Mock, call

from benchmarks.compare_phrases import EVIDENCE, score
from benchmarks.grounding_lab import recorded
from skyfall.finder import Match, WindowsFinder, locate, lookup
from skyfall.grounding import shortened, spelling_slip
from skyfall.linux_ink import resolve
from skyfall.ollama import ProbeError
from skyfall.tours import play, parse
from tests.test_short import controls


class PhrasingTests(unittest.TestCase):
    def test_frozen_wheels_and_reference_recompute_from_rows(self):
        result = score(json.loads(EVIDENCE.read_bytes()))
        self.assertEqual(result["windows"]["studio"], dict(direct=7, verified=14, refused=11))
        for key, counts in (("original", (53, 53, 25)), ("additional", (16, 23, 12)),
                            ("mixer", (20, 31, 20))):
            output = result[key]
            self.assertEqual(tuple(output[side]["correct"] for side in ("prior", "current", "reference")), counts)
            self.assertFalse(output["dropped"])
            self.assertFalse(output["current"]["wrong"] or output["current"]["false_target"])
        self.assertEqual(result["mixer"]["calls"], [29, 12])
        self.assertEqual(result["mixer"]["avoided_faster"], 17)

    def test_corruption_in_either_trial_invalidates_comparison(self):
        for path, value in ((("prior_sha256",), "0"*64), (("windows", "studio", 0, 0), "direct"),
                            (("mixer_prior", "mixer", "rows", 1, 1), 0),
                            (("mixer", "mixer", "rows", 1, 2), 0),
                            (("mixer", "mixer", "rows", 1, 0), -1),
                            (("mixer", "mixer", "order"), []), (("mixer", "mixer", "activations"), 1),
                            (("tour", "probes", 0, "num_ctx"), 65536)):
            data = cursor = json.loads(EVIDENCE.read_bytes())
            for key in path[:-1]:
                cursor = cursor[key]
            cursor[path[-1]] = value
            with self.assertRaises(RuntimeError):
                score(data)

    def test_alternate_grammar_preserves_subject_and_modifiers(self):
        for raw, title in (("a very dark red swatch", "very dark red"), ("the light grey square", "light gray"),
                           ("width of my page", "page width"), ("level of the bass track", "bass track level"),
                           ("speed of playback", "playback speed"), ("how fast the video plays", "video speed"),
                           ("brightness for this layer", "layer brightness"), ("custom colour", "custom color"),
                           ("favourite folders", "favorite folders"), ("center text", "centre text"),
                           ("preview before exporting", "export preview"), ("preview before printing", "print preview")):
            q = shortened("any", raw)
            self.assertEqual(q.alternate, title)
            self.assertEqual(q.grade("menu", title.title()), 1)
            self.assertEqual(q.grade("menu", raw), 2)
            self.assertEqual(q.grade("menu", title+" extended"), 0)
            self.assertEqual(q.grade("menu", "other "+title), 0)
            self.assertEqual(q.grade("entry", title), 0)
            self.assertNotIn(title, repr(q))

    def test_no_unscoped_prefixes_commands_or_sensitive_phrases(self):
        for phrase in ("slide", "custom col", "dark", "very green swatch", "very red",
                       "light or dark green swatch", "colour and red", "red swatch click",
                       "password colour", "volume of my secret", "style of that", "position of key",
                       "preview before deleting", "very light", "width of this", "colour code",
                       "pay by colour", "run colour", "height of a token", "color\n", "width of π"):
            self.assertIsNone(shortened("any", phrase), phrase)
        self.assertIsNone(shortened("entry", "light blue swatch"))

    def test_only_one_typo_with_unchanged_context(self):
        for query, target in (("dakr green", "dark green"), ("arhcive message", "archive message"),
                              ("track voume", "track volume"), ("trak volume", "track volume")):
            self.assertTrue(spelling_slip(query, target))
        for query, target in (("dakr", "dark"), ("dakr gren", "dark green"), ("dakr blue", "dark green"),
                              ("lt blue", "ltr blue"), ("go trak", "go track"), ("trak gain", "track gains"),
                              ("trak width", "trax width"), ("trak blue", "trackblue"), ("pen box", "open box"),
                              ("same title", "same title")):
            self.assertFalse(spelling_slip(query, target), (query, target))
        self.assertEqual(shortened("link", "dakr green").grade("button", "dark green"), 0)
        self.assertIsNone(shortened("any", "dakr green"))

    def test_role_free_exact_alias_uses_one_scan_and_returns_real_role(self):
        app = recorded(controls("Track volume", "Master Volume"))
        node = app.app.get_child_at_index(0)
        node.get_name = Mock(wraps=node.get_name)
        hit = lookup(app, "any", "volume of this track", lambda: None)
        self.assertEqual(hit, Match("found", "button", partial=True))
        node.get_name.assert_called_once()
        self.assertEqual(app.pending[-1].path, 1)
        self.assertEqual(lookup(app, "checkbox", "volume of this track", lambda: None).state, "missing")

    def test_literal_priority_duplicate_and_quoted_request(self):
        for labels in (("Track volume", "Volume of track"), ("Volume of track", "Track volume")):
            app = recorded(controls(*labels))
            hit = lookup(app, "any", "volume of track", lambda: None)
            self.assertFalse(hit.partial)
            self.assertEqual(app.pending[-1].path, labels.index("Volume of track")+1)
        app = recorded(controls("Track volume", "Track volume"))
        self.assertEqual(locate(app, "volume of track", "pen", suggest=self.fail)["result"], "ambiguous")
        self.assertEqual(locate(app, '"volume of track"', "pen", suggest=self.fail)["result"], "missing")

    def test_no_ai_escalation_that_drops_a_qualifier(self):
        app = recorded(controls("Print", "Red", "Light Blue", "Volume", "Master Volume"))
        for text in ("Preview before printing", "very dark red swatch", "Blue swatch",
                     "volume of this track", "speed of playback"):
            self.assertEqual(locate(app, text, "ring", suggest=self.fail)["result"], "missing")
        result = play(app, parse("circle preview before printing then underline Red", 3), Mock(), suggest=self.fail)
        self.assertEqual(result["shown"], 0)

    def test_recheck_when_literal_or_duplicate_appears(self):
        for replacement in ("Volume of track", "Track Volume"):
            rows = controls("Track Volume", "Other")
            app = recorded(rows)
            lookup(app, "any", "volume of track", lambda: None)
            kind, name, match, node = app.pending
            request = dict(pid=app.pid, path=node.path, box=[20, 30, 34, 20], **app._metadata(kind, name, match))
            request = json.loads(json.dumps(request))
            self.assertIsNotNone(resolve(app.api, request))
            rows[1]["title"] = replacement
            self.assertIsNone(resolve(app.api, request))
            self.assertEqual(app.show("point"), "stale")

    def test_native_bridge_rejects_forged_role_or_unknown_type(self):
        app = WindowsFinder(None, None)
        app._ask = Mock(return_value="possible radio")
        query = shortened("any", "red swatch")
        self.assertEqual(app.find("any", query), Match("found", "radio", partial=True))
        app._ask.assert_called_once_with("hint any cmVkIHN3YXRjaA== cmVk")
        for reply in ("possible", "possible any", "possible entry", "possible button Ctrl+G"):
            app._ask.return_value = reply
            with self.assertRaises(ProbeError):
                app.find("any", query)
        app._ask.return_value = "possible menu"
        with self.assertRaises(ProbeError):
            app.find("radio", shortened("radio", "red swatch"))

    def test_multi_step_possible_hints_and_cancellation(self):
        app = recorded(controls("Layer Opacity", "Export Preview"))
        app.pin = Mock(side_effect=(("ready", 1), ("ready", 2)))
        app.show_step = Mock(return_value="scheduled")
        app.showing = Mock(return_value=True)
        app.clear = Mock()
        result = play(app, parse("Circle opacity of this layer then underline preview before exporting", 6),
                      Mock(), suggest=self.fail)
        self.assertEqual((result["possible"], result["shown"]), (2, 2))
        self.assertEqual(app.pin.call_args_list, [call(1), call(2)])
        flag = Event()
        app.show = Mock(side_effect=lambda _: flag.set() or "scheduled")
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(app, "opacity of layer", "arrow", cancelled=flag, suggest=self.fail)
        self.assertEqual(app.clear.call_count, 2)
