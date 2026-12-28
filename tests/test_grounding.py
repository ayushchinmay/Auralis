from itertools import permutations
import json
from threading import Event
import unittest
from unittest.mock import Mock, call

from benchmarks.compare_grounding import EVIDENCE, score
from benchmarks.grounding_lab import recorded
from skyfall.finder import WindowsFinder, Match, locate
from skyfall.grounding import Candidate, choose, parse
from skyfall.ollama import ProbeError
from skyfall.requests import plan
from skyfall.session import Session


def cell(x, y, grade=2, role="button"):
    return Candidate(role, grade, (x, y, 32, 20))


class GroundingTests(unittest.TestCase):
    def test_ordinal_and_reference(self):
        q = parse("Please find the 10th Export button in the list")
        self.assertEqual((q.kind, q.name, q.order), ("button", "export", 10))
        q = parse("Where is the Help link to the right of the Guides check box?")
        self.assertEqual((q.kind, q.name, q.order, q.anchor_kind, q.anchor),
                         ("link", "help", "right", "checkbox", "guides"))
        self.assertNotIn("guides", repr(q))
        self.assertEqual(parse("4th Result").order, 4)
        self.assertEqual(parse("last item").order, -1)
        for bad in ("third tab", "11th item", "0th tool", "first PIN button", "second 7890 button",
                    "a below a", "a below b above c", "first item or last item", "first x then click",
                    "first token", "second x\n", "first x\u202e", '"First aid" button', None):
            self.assertIsNone(parse(bad), bad)

    def test_same_result_regardless_of_tree_order(self):
        cells = (cell(-48, 2), cell(8, 0), cell(-48, 28), cell(8, 27))
        for permutation in permutations(cells):
            for number, desired in zip(("first", "second", "3rd", "last"), cells):
                self.assertEqual(choose(parse(f"{number} Zoom button"), permutation),
                                 ("found", permutation.index(desired)))

    def test_corner_hints_are_independent_of_accessibility_order(self):
        cells = (cell(-48, 2), cell(8, 0), cell(-48, 28), cell(8, 27))
        phrases = ("top-left Zoom button", "the Zoom button at the upper right",
                   "lower left Zoom button", "Zoom button in the bottom-right corner")
        for text, expected in zip(phrases, cells, strict=True):
            query = parse(text)
            self.assertEqual((query.kind, query.name), ("button", "zoom"))
            self.assertEqual(query.grade("button", "Zoom options"), 0)
            for order in permutations(cells):
                self.assertEqual(choose(query, order), ("found", order.index(expected)))
        for invalid in ("top-left password button", "bottom right PIN link", "upper left Export",
                        "Zoom button top left of Zoom", "top right Zoom button then click Print"):
            self.assertIsNone(parse(invalid), invalid)
        q = parse("top left Zoom button")
        for unclear in (cells[1:], cells[:2], cells[::3], cells + (cell(-44, 4),),
                        cells + (cell(-72, 27),)):
            self.assertEqual(choose(q, unclear), ("ambiguous", None))

    def test_corner_relative_to_one_reference_and_no_guess_on_ties(self):
        anchor = cell(0, 0, 4, "checkbox")
        cells = (cell(-48, -30), cell(48, -30), cell(-48, 30), cell(48, 30))
        for words, target in zip(("upper left", "top-right", "lower-left", "bottom right"), cells, strict=True):
            q = parse(f"Zoom button to the {words} of the Grid checkbox")
            self.assertEqual(choose(q, [anchor, *cells]), ("found", 1+cells.index(target)))
            self.assertEqual(choose(q, [anchor, *cells, target]), ("ambiguous", None))
            self.assertEqual(choose(q, [anchor, anchor, *cells]), ("ambiguous", None))
            self.assertEqual(choose(q, [anchor, cell(14, -30), cell(-40, 5)]), ("missing", None))
        tour = plan("Circle the top-left Zoom button then underline Zoom button lower right of Grid",
                    windows=True, limit=4, infer=self.fail)
        self.assertEqual([step.name.order for step in tour.steps], ["top left", "bottom right"])

    def test_exact_first_and_whole_words_only(self):
        q = parse("second result")
        self.assertEqual([q.grade("button", s) for s in
                          ("Result…", "Your result 2", "resulting", "Password result", "Result-token")],
                         [2, 1, 0, 0, 0])
        self.assertEqual(choose(q, [cell(0, 0, 1), cell(42, 0, 1)]), ("found", 1))
        self.assertEqual(choose(q, [cell(0, 0, 1), cell(42, 0)]), ("missing", None))

    def test_unique_reference_nearest_aligned_neighbor(self):
        anchor = cell(0, 0, 4, "checkbox")
        neighbors = [anchor, cell(41, -4), cell(38, 16), cell(94, 0), cell(-42, 0),
                     cell(0, 28), cell(0, -28)]
        for side, slot in [("right of", 1), ("left of", 4), ("below", 5), ("above", 6)]:
            q = parse(f"Help button {side} Guides checkbox")
            self.assertEqual(choose(q, neighbors), ("found", slot))
            self.assertEqual(choose(q, neighbors[1:]), ("missing", None))
            self.assertEqual(choose(q, neighbors+[anchor]), ("ambiguous", None))
        self.assertEqual(choose(parse("rightmost Help button"), neighbors[1:]), ("found", 2))
        self.assertEqual(choose(parse("leftmost Help"), [cell(0, 1), cell(0, 32)]), ("ambiguous", None))

    def test_malformed_or_unclear_geometry(self):
        q = parse("first color")
        for cells in ([cell(0, 1), cell(20, 1)], [cell(0, 1), cell(40, 17)],
                      [cell(0, 1), cell(40, 1, role="tab")], [cell(0, 1)]*33):
            self.assertEqual(choose(q, cells), ("ambiguous", None))
        for bad in (cell(0, 0, 4), cell(0, 0, True), cell(0, 0, role="edit"), cell(True, 1),
                    cell(100001, 0), Candidate("button", 2, (0, 0, 0, 0))):
            self.assertEqual(choose(q, [bad]), ("hidden", None))

    def test_windows_binding_uses_original_slot_and_refuses_stale_group(self):
        backend = WindowsFinder(None, None)
        fields = "positions button:2:84:0:32:24 button:2:0:0:32:24"
        backend._ask = Mock(side_effect=[fields, "bound", "scheduled", fields, "stale"])
        self.assertEqual(locate(backend, "second Copy button", "ring")["result"], "scheduled")
        self.assertEqual(backend._ask.call_args_list[1:], [call("bind 0"), call("show ring")])
        self.assertEqual(locate(backend, "first Copy button", "pen")["result"], "stale")
        self.assertEqual(backend._ask.call_args, call("bind 1"))
        for bad in ("positions", "positions checkbox:2:0:0:32:24", "positions button:2:0:0:32:24 extra"):
            backend._ask = Mock(return_value=bad)
            with self.assertRaises(ProbeError):
                locate(backend, "first Copy button", "point")
            self.assertEqual(backend._ask.call_count, 1)

    def test_never_fall_back_to_inference_or_vision(self):
        session = Session({}, Mock())
        session.backend, session.finding = WindowsFinder(None, None), True
        session.backend._ask = Mock(return_value="missing")
        session._suggest = Mock()
        out = session.preview("Circle the Copy button below Print", True)
        self.assertTrue(out["positioned"])
        self.assertEqual(out["result"], "missing")
        self.assertFalse(session.fallback_request or session.pending or session.to_review)
        session._suggest.assert_not_called()
        self.assertEqual(session.backend._ask.call_count, 1)
        self.assertNotIn("copy", repr(session.run.emit.call_args).lower())

    def test_cancel_after_show(self):
        flag, backend = Event(), Mock()
        backend.find.return_value = Match("found", "button")
        backend.show.side_effect = lambda _: flag.set() or "scheduled"
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "first Copy button", "pen", cancelled=flag)
        backend.clear.assert_called_once()

    def test_ask_routes_and_multistep(self):
        for windows in (True, False):
            def ask(text):
                return plan(text, windows=windows, limit=4, infer=self.fail)
            self.assertEqual(ask("Circle the first tab").kind, "tabs")
            self.assertEqual(ask("Circle the first Photo tab").kind, "find")
            self.assertEqual(ask("Find Help below Print").kind, "find")
            tour = ask("Circle the second Copy button then underline Help below Print")
            self.assertEqual([s.name.order for s in tour.steps], [2, "below"])
            self.assertIsNone(ask("Circle first Copy button then click Print"))

    def test_linux_group_changes_even_when_selected_node_stays_put(self):
        rows = [dict(role="AXButton", title="Zoom", id=i, x=i*42, y=0, w=32, h=20) for i in range(3)]
        rows += [dict(role="AXTextField"), dict(role="AXSecureTextField"), dict(role="AXStaticText")]
        backend = recorded(rows)
        query = parse("first Zoom button")
        self.assertEqual(backend.find("button", query), Match("found", "button"))
        rows[1]["x"] += 4
        self.assertEqual(backend.show("pen"), "stale")
        self.assertIsNone(backend.pending)
        backend.find("button", query)
        rows[2]["title"] = "Magnify"
        self.assertEqual(backend.show("ring"), "stale")

    def test_caption_release_paired_grounding(self):
        result = score(json.loads(EVIDENCE.with_name("caption-evidence.json").read_bytes()))
        self.assertEqual(result["upstream_correct"], {"skyfall": 5, "freefall": 6})
        a, b = (result["grids"][key]["all"] for key in ("skyfall", "freefall"))
        self.assertEqual((a["hit"], a["refused"], a["n"]), (57, 15, 72))
        self.assertEqual((b["hit"], b["wrong"], b["false_target"], b["refused"]), (44, 13, 9, 6))

    def test_recompute_paired_scores_and_reject_corruption(self):
        raw = EVIDENCE.read_bytes()
        result = score(json.loads(raw))
        self.assertEqual(result["upstream_correct"], {"skyfall": 5, "freefall": 6})
        a, b = (result["grids"][key]["all"] for key in ("skyfall", "freefall"))
        self.assertEqual((a["hit"], a["miss"], a["refused"], a["n"]), (48, 9, 15, 72))
        self.assertEqual((b["hit"], b["wrong"], b["false_target"], b["refused"]), (44, 13, 9, 6))
        for column, error in ((0, "other"), (1, 8), (2, True), (3, 9), (4, float("nan"))):
            data = json.loads(raw)
            data["grids"][0]["rows"][0][column] = error
            with self.assertRaises(RuntimeError):
                score(data)
