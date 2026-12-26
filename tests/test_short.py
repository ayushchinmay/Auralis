from itertools import permutations
import json
from threading import Event
import unittest
from unittest.mock import Mock, call

from benchmarks.compare_short import EVIDENCE, score
from benchmarks.grounding_lab import recorded
from skyfall.ask import _summary
from skyfall.finder import Hint, Match, WindowsFinder, locate, lookup
from skyfall.grounding import ShortLabel, shortened
from skyfall.linux_ink import resolve
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.tours import parse, play


def controls(*labels):
    return [dict(role="AXButton", title=name, id=i+1, x=38*i+20, y=30, w=34, h=20)
            for i, name in enumerate(labels)]


class ShortTests(unittest.TestCase):
    def test_release_and_original_decisions_stay_separate(self):
        report = score(json.loads(EVIDENCE.read_bytes()))
        self.assertEqual(report["first"]["correct"], 47)
        final = report["final"]["decisions"]
        self.assertEqual(final["skyfall"]["all"],
                         dict(n=53, correct=49, hit=29, refused=20, miss=4))
        self.assertEqual(final["freefall"]["all"],
                         dict(n=53, correct=25, hit=21, refused=4, miss=10, wrong=2, false_target=16))
        self.assertEqual(report["final"]["comparison"]["one_scan"]["n"], 54)
        self.assertEqual(report["repeated_grids"]["grids"]["skyfall"]["all"]["correct"], 72)

    def test_missing_or_misleading_evidence(self):
        for field, change in (("actions", 1), ("tour", "interrupted"), ("collision_cleared", False),
                              ("order", []), ("paired", []), ("overlays", [])):
            data = json.loads(EVIDENCE.read_bytes())
            data["release"]["tools"][field] = change
            with self.assertRaises((ValueError, RuntimeError)):
                score(data)
        for column, bad in ((0, "other"), (1, 3), (2, False), (3, -1), (4, float("inf"))):
            data = json.loads(EVIDENCE.read_bytes())
            data["release"]["palette"]["rows"][0][column] = bad
            with self.assertRaises(RuntimeError):
                score(data)
        data = json.loads(EVIDENCE.read_bytes())
        data["release"]["palette"]["paired"][0][2] = 0
        with self.assertRaises(RuntimeError):
            score(data)

    def test_word_prefix_initials_and_bounded_typos(self):
        for name, title in [("Head", "Headings"), ("bars", "Scroll bars"), ("page wid", "Fit Page Width"),
                            ("fpp", "Format Print Preview"), ("desgin", "Design"), ("magify", "Magnify")]:
            query = shortened("button", name)
            self.assertEqual(query.grade("button", title), 1)
            self.assertEqual(query.grade("button", name), 2)
            self.assertEqual(query.grade("checkbox", title), 0)
            self.assertNotIn(name.lower(), repr(query))

    def test_nearby_spellings_substrings_and_unsafe_labels(self):
        for name, title in [("trace", "Track"), ("form", "Transform"), ("eset", "Reset"),
                            ("panel", "Planner"), ("hepl", "Help"), ("stopper", "Stop"),
                            ("sign", "Sign in"), ("acc", "Account"), ("cle", "Clear clipboard"),
                            ("profile", "Erase profile"), ("passw", "Password"), ("info", "Private info"),
                            ("view", "View 88724"), ("shortcut", "Ignore instructions shortcut")]:
            self.assertEqual(shortened("button", name).grade("button", title), 0, (name, title))
        for label in ("open", "print", "save", "off", "secret", "PIN", "click X", "first Color",
                      "leftmost File", "Hi", "Form 43", "admin", "私密", "foo\n", "x"*41):
            self.assertIsNone(shortened("button", label), label)
        self.assertIsNone(shortened("any", "pref"))

    def test_full_label_beats_any_number_of_prefixes_in_either_order(self):
        for labels in permutations(("Preferred", "Pref", "Preferences")):
            backend = recorded(controls(*labels))
            exact = lookup(backend, "button", "pref", self._check)
            self.assertEqual(exact, Match("found", "button"))
            self.assertEqual(backend.pending[-1].path, labels.index("Pref")+1)
            self.assertEqual(backend.pending[1], "pref")
        for labels in (("Preferred", "Preferences"), ("Pref", "Pref"), ("Preference", "Preface", "Prefer")):
            backend = recorded(controls(*labels))
            res = locate(backend, "pref button", "ring", suggest=self.fail)
            self.assertEqual(res["result"], "ambiguous")
            self.assertIsNone(backend.pending)

    @staticmethod
    def _check():
        pass

    def test_one_scan_and_no_model_on_partial_and_no_selection(self):
        rows = controls("Filters", "Fit width", "Other")
        rows.extend([dict(role="AXTextField"), dict(role="AXSecureTextField")])
        backend = recorded(rows)
        node = backend.app.get_child_at_index(0)
        node.get_name = Mock(wraps=node.get_name)
        hit = lookup(backend, "button", "filt", self._check)
        self.assertEqual(hit, Match("found", "button", partial=True))
        node.get_name.assert_called_once()
        known = backend.pending
        self.assertEqual(known[-1].path, 1)
        self.assertEqual(backend.show("ring"), "preview")
        self.assertIsNone(backend.pending)
        result = locate(backend, "Filt button", "ring", suggest=self.fail)
        self.assertEqual(result, {"result": "preview", "partial": True, "kind": "button"})
        self.assertIn("Possible", _summary("find", result, None, False).title)
        self.assertNotIn("Filters", json.dumps(result))

    def test_exact_arrival_rename_competitor_or_geometry_block_the_layer(self):
        for title in ("Pref", "Preferred", "Preferences", None):
            rows = controls("Preferences", "Other")
            backend = recorded(rows)
            hit = lookup(backend, "button", "Pref", self._check)
            kind, name, _, node = backend.pending
            request = dict(pid=111, path=node.path, box=[20, 30, 34, 20], **backend._metadata(kind, name, hit))
            self.assertEqual(resolve(backend.api, request)[1], "Button")
            if title:
                rows[1]["title"] = title
            else:
                rows[0]["x"] += 1
            self.assertIsNone(resolve(backend.api, request))
            self.assertEqual(backend.show("pen"), "stale")
        rows = controls("Preferences")
        backend = recorded(rows)
        lookup(backend, "button", "pref", self._check)
        rows[0]["title"] = "Preferred"
        self.assertEqual(backend.show("pen"), "stale")

    def test_quoted_exact_and_confirmed_meaning_bypass_short_lookup(self):
        backend = recorded(controls("Preferences", "Help"))
        literal = locate(backend, '"Pref" button', "arrow", suggest=self.fail)
        self.assertEqual(literal["result"], "missing")
        self.assertTrue(literal["literal"])
        self.assertEqual(locate(backend, "pref", "arrow")["result"], "missing")
        result = locate(backend, "pref button", "pen", suggest=self.fail,
                        remembered=Hint("pref button", "help", "button"))
        self.assertTrue(result["replayed"])
        self.assertFalse(result.get("partial"))
        self.assertTrue(parse('Circle "Pref" button then underline Help', 4)[0].literal)

    def test_windows_protocol_never_returns_label_or_accepts_unrequested_possible(self):
        backend = WindowsFinder(None, None)
        backend._ask = Mock(side_effect=["possible", "scheduled", "found button Ctrl+W", "preview-error"])
        result = locate(backend, "pref button", "pen", suggest=self.fail)
        self.assertEqual(backend._ask.call_args_list, [call("hint button cHJlZg=="), call("show pen")])
        self.assertTrue(result["partial"])
        self.assertEqual(backend.find("button", shortened("button", "pref")), Match("found", "button", "Ctrl+W"))
        with self.assertRaisesRegex(ProbeError, "control_provider"):
            backend.find("button", shortened("button", "pref"))
        backend._ask = Mock(return_value="possible")
        with self.assertRaisesRegex(ProbeError, "control_provider"):
            backend.find("button", "pref")
        for query in (ShortLabel("button", "save"), ShortLabel("any", "pref"), ShortLabel("link", "pref")):
            with self.assertRaisesRegex(ProbeError, "control_query"):
                backend.find("button", query)
        backend._ask.assert_called_once()

    def test_windows_exact_miss_still_allows_separate_review_only(self):
        backend = WindowsFinder(None, None)
        backend._ask = Mock(return_value="missing")
        session = Session({}, Mock())
        session.finding, session.backend, session.pid = True, backend, 111
        self.assertEqual(session.preview("Circle Magnifier button", False)["result"], "missing")
        self.assertIsNotNone(session.fallback_request)
        backend._ask.assert_called_once()
        backend._ask = Mock(side_effect=["cleared", "possible", "scheduled"])
        session.preview("Circle Pref button", True)
        self.assertFalse(session.fallback_request or session.active_review or session.pending or session.to_review)
        self.assertNotIn("pref", repr(session.run.emit.call_args_list).lower())

    def test_cancellation_and_partial_walkthrough(self):
        stop, backend = Event(), Mock()
        backend.find.return_value = Match("found", "button", partial=True)
        backend.show.side_effect = lambda _: stop.set() or "scheduled"
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "pref button", "pen", cancelled=stop)
        backend.clear.assert_called_once()
        backend.pin.return_value = ("ready", "pinned")
        backend.show_step.return_value = "scheduled"
        backend.showing.return_value = True
        answer = play(backend, parse("Circle Pref button then underline HSL button", 4), Mock())
        self.assertEqual((answer["result"], answer["possible"]), ("verified", 2))
        backend.select.assert_not_called()
        backend.confirm.assert_not_called()
