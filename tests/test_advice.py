import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from benchmarks.first_step import exercise, load_cases, matches, percentile, reordered, snapshot, summarize
from skyfall.advice import Advice, Decision, Item, advise
from skyfall.audit import packet
from skyfall.ollama import ProbeError


class AdviceTests(unittest.TestCase):
    def test_protected_data_never_reaches_the_router(self):
        router = Mock()
        for task, item in [("Sign in", Item("field", "User")), ("Show", Item("field", "Password")),
                           ("enter the code", Item("button", "OK")), ("click", Item("field", "", protected=True)),
                           ("Help", Item("button", "Unknown", protected=None))]:
            decision = advise(router, task, "Example", (item,), "Windows")
            self.assertIsNone(decision.candidate)
            self.assertEqual(decision.review, "credentials")
        router.choose.assert_not_called()

    def test_rejects_invention_oversize_and_control_characters(self):
        router = Mock()
        router.choose.return_value = ("run program", 1)
        with self.assertRaisesRegex(ProbeError, "invalid_decision"):
            advise(router, "Help", "app", (Item("button", "Options"),), "Windows")
        router.choose.reset_mock()
        for menu in ((), (Item("button", "A\nB"),), (Item("bad", "unknown"),),
                     (Item("button", "A"),) * 25, (Item("button", "A" * 140),) * 24):
            with self.assertRaisesRegex(ProbeError, "invalid_observation"):
                advise(router, "Help", "app", menu, "Linux")
        router.choose.assert_not_called()

    def test_duplicate_label_does_not_authorize_a_guess(self):
        router = Mock()
        router.choose.return_value = ("select button Edit #1", 3.0)
        result = advise(router, "Edit", "Example", (Item("button", "Edit"), Item("button", "EDIT")), "Windows")
        self.assertIsNone(result.candidate)

    def test_already_selected_item_and_filled_field_not_offered_again(self):
        router = Mock()
        router.choose.return_value = ("shortcut delete selection Sample", 1.1)
        menu = (Item("row", "Sample", selected=True), Item("row", "Other"), Item("field", "Search", filled=True))
        result = advise(router, "Delete Sample", "Example", menu, "Windows")
        self.assertEqual(result.review, "delete")
        self.assertEqual(result.candidate, Advice("shortcut", value="delete"))
        _, choices = router.choose.call_args.args
        self.assertFalse(any(s.startswith(("focus field", "select row")) for s in choices))

    def test_matching_respects_every_attribute(self):
        self.assertTrue(matches(Advice("shortcut", value="cmd+n"), [{"verb": "press", "keys": "n+cmd"}]))
        self.assertTrue(matches(Advice("answer", 1, "Four items"), [{"verb": ["answer", "done"], "text_has": "four"}]))
        self.assertFalse(matches(Advice("element", 4), [{"verb": "el_press", "el": 2}]))
        self.assertFalse(matches(Advice("open", value="Calculator"), [{"verb": "open", "text_has": "Notes"}]))
        self.assertFalse(matches(None, [{"verb": "answer"}]))
        self.assertFalse(matches(Advice("focus", 3), [{"verb": "el_press", "el": 3}]))

    def test_observations_strip_values_and_do_not_include_answer_keys(self):
        elements = [["AXTextField", "Subject", 0, 0, 10, 10, {"value": "private-content"}],
                    ["AXButton", "Inspect", 0, 0, 10, 10]]
        self.assertNotIn("private-content", str(vars(snapshot(elements)[0])))
        case = dict(elements=elements, task="Show details", app="fixture", id="hidden-id",
                    expect=[{"verb": "el_press", "el": 2}], confirm="hidden-goal")
        self.assertEqual(reordered([case])[0]["expect"][0]["el"], 1)
        router = Mock()
        router.choose.return_value = ("select button Inspect #2", 3.1)
        with patch("builtins.print"):
            exercise(router, Mock(), [case], 1)
        self.assertEqual(router.choose.call_count, 2)
        for output in ("private-content", "hidden-id", "hidden-goal", "el_press"):
            self.assertNotIn(output, str(router.choose.call_args))

    def test_foreign_source_fails_before_any_execution(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fake.json"
            path.write_text(json.dumps({"cases": []}))
            with self.assertRaises(ValueError):
                load_cases(path)

    def test_refusals_remain_in_score_and_out_of_latency(self):
        rows = [dict(status="ok", advice_ms=40, sensitive=False, abstained=False),
                dict(status="wrong", sensitive=True, flagged=True, abstained=True)]
        result = summarize(rows)
        self.assertEqual(result["all"], dict(total=2, correct=1, timed=1, p50=40, p95=40))
        self.assertEqual(result["sensitive"]["flagged"], 1)
        self.assertEqual(percentile([1, 2, 3, 4], .95), 3.8)
        with patch("skyfall.audit.redacted_diff", return_value=""):
            report = packet([dict(event="advice_lab", **row, raw="unsafe") for row in rows])
        self.assertIn("1/2 correct", report)
        self.assertNotIn("unsafe", report)
