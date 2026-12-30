from dataclasses import replace
import json
from threading import Event
import unittest
from unittest.mock import Mock

from benchmarks.direction_lab import EXPECTED, TASK
from benchmarks.compare_directions import CURRENT, PAUSES, RELEASE, REPORT, compare, reference, validate
from skyfall.audit import public_row
from skyfall.directions import DirectionSession, Pattern, Surface, check_meaning, interpret
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError
from skyfall.requests import plan
from skyfall.tabs import Strip, sequence


class DirectionEvidenceTests(unittest.TestCase):
    def test_083_rejects_incomplete_takeover_and_mismatched_model(self):
        from benchmarks.compare_directions import V083
        data = json.loads(V083.read_bytes())
        summary = compare(data, v083=True)
        self.assertEqual([summary[k]["passed"] for k in ("direct", "ai")], [3, 3])
        self.assertEqual(summary["during_pause"]["n"], 19)
        for edit in ({"takeover": data["takeover"][:-1]}, {"probes": []},
                     {"reference_ms": {"skydive": 100000}}, {"wheel_sha256": "unknown"}):
            with self.assertRaises(RuntimeError):
                compare({**data, **edit}, v083=True)

    def test_interruption_during_every_inter_key_pause(self):
        data = json.loads(PAUSES.read_bytes())
        summary = compare(data, pauses=True)
        for group in ("direct", "ai"):
            self.assertEqual(summary[group]["passed"], 3)
        for version in ("0.82.4", "0.82.5"):
            self.assertEqual(summary["during_pause"][version]["n"], 19)
            for field, value in (("observed_keys", 2), ("exact_prefix", False), ("pause_ms", 800),
                                 ("offset_ms", 0), ("offset_ms", 40), ("offset_ms", float("nan")),
                                 ("replay_rejected", False)):
                changed = json.loads(PAUSES.read_bytes())
                changed["pauses"][version]["rows"][0][field] = value
                with self.assertRaises(RuntimeError):
                    compare(changed, pauses=True)
        data["wheel_sha256"] = data["pauses"]["0.82.4"]["wheel_sha256"]
        with self.assertRaises(RuntimeError):
            compare(data, pauses=True)

    def setUp(self):
        self.data = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_dispatch_interruptions_cover_first_to_last_key_and_final_ack(self):
        data = json.loads(CURRENT.read_text(encoding="utf-8"))
        totals = compare(data, current=True)
        self.assertEqual(totals["before_dispatch"]["n"], 20)
        self.assertEqual(totals["takeover"]["n"], 19)
        self.assertEqual(totals["final_stop"]["n"], 1)
        for name in ("direct", "ai"):
            self.assertEqual(totals[name]["passed"], 3)
        for group, index, field, value in (
                ("before_dispatch", 0, "before_key", True),
                ("before_dispatch", 0, "observed_keys", 1),
                ("before_dispatch", -1, "before_key", 19),
                ("final_stop", 0, "replay_rejected", False),
                ("probes", 0, "vram_spill", True)):
            rows = data[group].copy()
            rows[index] = {**rows[index], field: value}
            with self.subTest(group=group, field=field), self.assertRaises(RuntimeError):
                compare({**data, group: rows}, current=True)

    def test_release_requires_exact_stops_and_consumed_reviews(self):
        data = json.loads(RELEASE.read_text(encoding="utf-8"))
        totals = compare(data, release=True)
        self.assertEqual(totals["takeover"]["n"], 19)
        for name in ("direct", "ai"):
            self.assertEqual(totals[name]["passed"], 3)
        for field, value in (("observed_keys", 2), ("after", True), ("exact_prefix", False),
                             ("cancel_ms", float("nan")), ("replay_rejected", False)):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                compare({**data, "takeover": [{**data["takeover"][0], field: value},
                                             *data["takeover"][1:]]}, release=True)
        data["takeover"].pop()
        with self.assertRaises(RuntimeError):
            compare(data, release=True)

    def test_times_failures_and_tie_rule(self):
        totals = compare(self.data)
        self.assertEqual(self.data["reference_ms"], {"skydive": 9770, "freefall": 31434})
        self.assertEqual(totals["first_ai"]["passed"], 0)
        self.assertIsNone(totals["first_ai"]["median_ms"])
        self.assertTrue(all(row["keys"] == 0 for row in self.data["first_ai"]))
        self.assertEqual(totals["first_direct"]["passed"], 3)
        for name, expected in (("direct", 4253.786), ("ai", 5003.071)):
            self.assertEqual(totals[name]["passed"], 3)
            self.assertEqual(totals[name]["median_ms"], expected)
            self.assertEqual(totals[name]["public_rule"]["freefall"], "win")
        self.assertEqual(totals["direct"]["public_rule"]["skydive"], "win")
        self.assertEqual(totals["ai"]["public_rule"]["skydive"], "tie")

    def test_polls_and_independent_verification_are_required(self):
        row = self.data["direct"][0]
        for fields in ({"score": 89}, {"verified_keys": 19}, {"exact_order": False}, {"elapsed_ms": 12},
                       {"polls": row["polls"] * 2}, {"name": "private"}):
            with self.assertRaises(RuntimeError):
                validate({**row, **fields}, False)
        with self.assertRaises(RuntimeError):
            reference(b"{}")

    def test_probe_and_language_rows_are_redacted(self):
        for name in ("first_ai_probes", "ai_probes", "language_codes", "language_words", "language_count_first"):
            rows = self.data[name]
            self.assertEqual([public_row(r) for r in rows], rows)
            self.assertIs(rows[0]["vram_spill"], False)
            self.assertTrue(rows[0]["schema_ok"])
        language = self.data["language_count_first"][1:]
        self.assertEqual([r["case"] for r in language if r["status"] == "wrong"], [5])
        self.assertEqual(len(language), 12)
        self.assertTrue(all(r["abstained"] and not r["ai"] for r in language[-4:]))


class PatternTests(unittest.TestCase):
    def test_expansion_has_no_title_or_key_specific_route(self):
        for name in ("2048", "Map", "Notebook 8"):
            pattern = interpret(TASK.replace("2048", name), 8, title=name)
            self.assertEqual(pattern.keys, EXPECTED)
        self.assertEqual(interpret("Tap down, then the left arrow twice", 4, title="Demo"),
                         Pattern(("down", "left"), 2))
        self.assertEqual(interpret("Press right, up and left 3 times", 3, title="Test").keys, ("right", "up", "left") * 3)
        self.assertIsNone(interpret(TASK, 8, title="other"))

    def test_no_implicit_keyboard_grant_or_model_fallback(self):
        infer = Mock(side_effect=AssertionError)
        for phrase in (
            TASK, "press right", "press Ctrl+right on tabs", "next tab then press right",
            "press right twice on the tab strip then click Print", "press up on tabs", "press down on tabs",
            "press right eight times on tabs then circle Print", "on tabs, press left 100 times",
            "tap left twice then press enter", "use right on tabs if visible", "play tabs: tap right",
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(plan(phrase, windows=True, limit=8, infer=infer))
        infer.assert_not_called()

    def test_only_reviewable_tab_destinations_including_wrap(self):
        for windows in (False, True):
            request = plan("On tabs, press left twice", windows=windows, limit=8)
            self.assertEqual(request.kind, "tabs")
            self.assertEqual(sequence(request.text, 8, Strip(5, 1)), (5, 4))
            request = plan("Press the right arrow twice on the tab strip then underline Print",
                           windows=windows, limit=3)
            self.assertEqual(request.kind, "workflow")
            self.assertEqual(request.steps[0].text, "next tab then next tab")
            self.assertEqual(request.steps[1].kind, "find")
            self.assertIsNone(plan("On tabs, press right twice then circle Print", windows=windows, limit=2))

    def test_ambiguous_extra_actions_and_malformed_repeats_are_blocked(self):
        for text in (None, "", "press", "press left twice twice", "press left zero times",
                     "press up and down 200 times", "press up,, down", "press up\nright", "press tab",
                     "press left, Enter", "press Escape", "press up plus right", "press down four times then print",
                     "press up right", "type left", "press up; send", "press down, left, up, left, right eight times"):
            with self.subTest(text=text):
                self.assertIsNone(interpret(text, 8, title="Map"))
        self.assertIsNone(interpret(TASK, 4, title="2048"))
        self.assertIsNone(interpret("press left four times on tabs", 3))

    def test_model_can_only_confirm_or_decline(self):
        router = Mock()
        shape = interpret(TASK, 8, title="2048")
        for keys, repeats in (((), 0), (shape.cycle, 4), (shape.cycle[::-1], 5), (("Enter",), 1), (shape.cycle, 5)):
            router.directions.return_value = keys, repeats
            self.assertEqual(check_meaning(router, TASK, shape), (keys, repeats) == (shape.cycle, 5))
            self.assertNotIn('"repeat":5', router.directions.call_args.args[0])

    def test_optional_recitation_must_agree_with_the_full_tab_plan(self):
        router = Mock()
        text = "On the tab strip, press right, left twice"
        for code in ((("right", "left"), 2), (("right", "left"), 3), (("left", "right"), 2), ((), 0)):
            router.directions.return_value = code
            result = plan(text, windows=False, limit=8, infer=lambda fn: fn(router))
            if code == (("right", "left"), 2):
                self.assertTrue(result.inferred)
                self.assertEqual(sequence(result.text, 8, Strip(5, 1)), (2, 1, 2, 1))
            else:
                self.assertIsNone(result)

    def test_router_rejects_malformed_or_unbounded_responses_even_if_done(self):
        from skyfall.router import ViewerRouter
        router = Mock()
        router.request = {"options": {}}
        for raw in ('{"arrows":["left"],"repeat":false}', '{"arrows":["enter"],"repeat":1}',
                    '{"arrows":["up"],"repeat":9}', '{"arrows":[],"repeat":0,"other":10}',
                    '{"arrows":[],"repeat":1,"repeat":2}', '{"arrows":"left","repeat":1}'):
            router._generate.return_value = {"done": True, "response": raw}, 0
            with self.assertRaisesRegex(ProbeError, "invalid_decision"):
                ViewerRouter.directions(router, "task")
        router._generate.return_value = {"done": True, "response": '{"arrows":["down","left"],"repeat":2}'}, 0
        self.assertEqual(ViewerRouter.directions(router, "task"), (("down", "left"), 2))


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.keys = []
        self.frame = Surface((1, "x"), "Map", 0, False)
        self.backend = Mock()
        self.backend.read.side_effect = lambda: (replace(self.frame, count=self.frame.count + len(self.keys))
                                                 if self.keys else self.frame)
        self.backend.press.side_effect = lambda key, guard: self.keys.append(key)
        self.session = DirectionSession(self.backend, {"max_batch": 8, "step_pause_ms": 800})
        self.guard = Mock()

    def test_real_pause_between_cycles_and_one_shot_approval(self):
        review = self.session.preview("Press up, left twice")
        self.assertEqual(self.keys, [])
        self.assertEqual(self.session.confirm(review, self.guard), 4)
        self.assertEqual([item.args for item in self.guard.dwell.call_args_list], [(.04,), (.8,), (.04,)])
        with self.assertRaises(ProbeError):
            self.session.confirm(review, self.guard)
        self.assertEqual(self.keys, ["up", "left", "up", "left"])

    def test_snapshot_changes_password_status_and_unknown_ownership(self):
        before = self.frame
        for field in (dict(protected=True), dict(protected=None), dict(count=1), dict(count=False),
                      dict(identity=(2, "x")), dict(title="Other")):
            self.frame = before
            review = self.session.preview("press down")
            self.frame = replace(before, **field)
            with self.assertRaisesRegex(ProbeError, "stale"):
                self.session.confirm(review, self.guard)
        self.frame = replace(before, protected=None)
        with self.assertRaisesRegex(ProbeError, "protected"):
            self.session.preview("press down")
        self.assertFalse(self.keys)

    def test_no_retry_or_second_action_after_missing_ack(self):
        self.backend.press.side_effect = None
        with self.assertRaisesRegex(ProbeError, "stale"):
            self.session.confirm(self.session.preview("tap down twice"), self.guard)
        self.assertEqual(self.backend.press.call_count, 1)
        self.assertEqual(self.session.completed, 0)
        self.assertIsNone(self.session.pending)

    def test_interruption_after_each_direction_clears_remaining_path(self):
        for n in (1, 2, 3, 4):
            self.keys.clear()
            event = Event()
            review = self.session.preview("press up, down twice")
            with DispatchGuard(None, event) as guard, self.assertRaisesRegex(ProbeError, "cancelled"):
                self.session.confirm(review, guard, progress=lambda i, total: event.set() if i == n else None)
            self.assertEqual(self.session.completed, n)
            self.assertEqual(len(self.keys), n)
            self.assertIsNone(self.session.pending)

    def test_failed_review_or_changed_limit_cannot_authorize_input(self):
        self.assertIsNone(self.session.preview("Press down", check=lambda *args: "yes"))
        review = self.session.preview("Press down")
        with self.assertRaises(ProbeError):
            self.session.confirm(replace(review), self.guard)
        review = self.session.preview("Press left three times")
        self.session.safety["max_batch"] = 2
        with self.assertRaises(ProbeError):
            self.session.confirm(review, self.guard)
        self.assertFalse(self.keys)
