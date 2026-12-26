"""Explicit search hints never need a field value, generic fallback or inferred operation."""
from io import BytesIO
import json
import unittest
from unittest.mock import Mock

from benchmarks.grounding_lab import recorded, sky
from benchmarks.compare_grounding import EVIDENCE, score
from skyfall.finder import WindowsFinder, parse_target
from skyfall.requests import plan
from skyfall.session import Session
from skyfall.tours import parse


class SearchHintTests(unittest.TestCase):
    def test_rescore_upstream_and_live_grids(self):
        result = score(json.loads(EVIDENCE.with_name("searchbox-evidence.json").read_bytes()))
        self.assertEqual(result["upstream_correct"], {"skyfall": 6, "freefall": 6})
        ours, reference = (result["grids"][key]["all"] for key in ("skyfall", "freefall"))
        self.assertEqual((ours["hit"], ours["refused"], ours["n"]), (57, 15, 72))
        self.assertEqual((reference["hit"], reference["refused"], reference["n"]), (44, 6, 72))

    def test_explicit_intent(self):
        infer = Mock(side_effect=AssertionError)
        for text in ("Search field", "Where is the search box?", "the search bar"):
            self.assertEqual(parse_target(text), ("searchbox", "Search"))
            for windows in (True, False):
                self.assertEqual(plan(text, windows=windows, limit=5, infer=infer).kind, "find")
        for text in ("Search button", "Search", '"Search box"', "Email field", "Password field"):
            self.assertNotEqual(parse_target(text)[0], "searchbox")
        self.assertTrue(parse("Circle search field then underline Print", 5)[0].literal)
        infer.assert_not_called()

    def test_windows_search_miss_cannot_arm_any_fallback(self):
        for reply in ("missing", "ambiguous", "stale"):
            process = Mock(stdin=BytesIO())
            session = Session({"safety": {"max_batch": 5}}, Mock())
            session.backend = WindowsFinder(process, lambda: reply)
            session.finding = True
            session.model_call = Mock(side_effect=AssertionError)
            result = session.preview("Where is the search field?", True)
            self.assertEqual(result["result"], reply)
            self.assertIsNone(session.pending)
            self.assertIsNone(session.fallback_request)
            self.assertIsNone(session.to_review)
            self.assertEqual(process.stdin.getvalue(), b"searchbox\n")
            session.model_call.assert_not_called()

    def test_placeholder_only_no_name_or_value(self):
        field = dict(role="AXTextField", id="ok", placeholder="Search", value="do not expose")
        decoy = dict(role="AXSecureTextField", id="password", placeholder="Search")
        unknown = dict(role="AXTextField", id="other", title="Search", value="Search")
        # The adapter raises on any attempt to access the name of an entry or attributes of a password.
        finder = recorded([decoy, unknown, field])
        self.assertEqual(sky(finder, "search field"), "ok")
        self.assertIsNone(sky(finder, "search"))
        self.assertIsNone(sky(recorded([field, dict(field, id="duplicate")]), "search field"))
        for placeholder in ("Search account", "Search\n", "Password", None):
            field["placeholder"] = placeholder
            self.assertIsNone(sky(finder, "search field"))
