from contextlib import nullcontext
from dataclasses import replace
import json
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.audit import public_row, timings
from skyfall.finder import Match
from skyfall.ollama import ProbeError
from skyfall.requests import plan
from skyfall.session import Session
from skyfall.tabs import Strip
from skyfall.views import ViewSession


TASK = "Next tab, then show gridlines and hide the ruler, then circle the Print button"


class CompilerTests(unittest.TestCase):
    def test_published_examples_keep_misses_and_interrupted_sequences(self):
        from benchmarks.workflow_lab import PREVIEWS, AI_PREVIEWS

        path = Path(__file__).resolve().parents[1] / "docs" / "workflow-evidence.json"
        evidence = json.loads(path.read_text(encoding="utf-8"))
        for rows in evidence.values():
            self.assertEqual([public_row(row) for row in rows], rows)
        for name, cases, p50 in (("direct", PREVIEWS, 257.527), ("ai", AI_PREVIEWS, 779.835)):
            rows = evidence[name]
            self.assertEqual([r["case"] for r in rows if "ground_ms" in r], list(range(1, len(cases) + 1)))
            self.assertEqual(timings(rows)["ground_ms"]["correct"], len(cases))
            self.assertEqual(timings(rows)["ground_ms"]["p50"], p50)
        self.assertIs(evidence["ai"][0]["vram_spill"], False)
        changes = evidence["windows_changes"]
        self.assertEqual([r["completed"] for r in changes if r["status"] == "verified"], [4, 3, 4, 3])
        self.assertEqual([r["replayed"] for r in changes], [False, False, True, False])
        stops = evidence["windows_interrupt"]
        self.assertEqual([r["completed"] for r in stops if r["status"] == "interrupted"], [1, 2, 1])
        self.assertEqual([r["completed"] for r in stops if r["status"] == "verified"], [1, 2, 1])
        workflows = evidence["linux_workflows"]
        self.assertEqual([r["completed"] for r in workflows if r["status"] == "interrupted"], [1, 2])
        self.assertEqual([r["hint"] for r in workflows if r["status"] == "incomplete"], ["missing"])
        self.assertEqual(sum(r.get("hint") == "scheduled" for r in workflows), 4)
        self.assertEqual(sum(r.get("replayed", False) for r in workflows), 2)

    def test_audit_redacts_app_data_and_excludes_partial_timings(self):
        row = dict(event="workflow", status="interrupted", steps=2, completed=1, hint="Secret",
                   pid=100, workflow_ms=15, title="Private")
        self.assertEqual(public_row(row), dict(event="workflow", status="interrupted", steps=2, completed=1))
        row.update(status="verified", completed=2, hint="scheduled")
        self.assertEqual(public_row(row), dict(event="workflow", status="verified", steps=2, completed=2,
                                               hint="scheduled", workflow_ms=15, replayed=False))

    def test_all_or_nothing(self):
        infer = Mock(side_effect=AssertionError)
        for text in (
            None, "\t" + TASK, "next tab then ", "next tab then then last tab", "next tab then undo",
            "replay then circle Print", "status then show gridlines", "next tab then show password",
            "next tab then click Print", "next tab then circle the Save button and press Enter",
            "circle Print then next tab", "next tab then circle Print then hide the ruler",
            "last tab then delete the file", "show gridlines then next tab then hide gridlines",
            "next tab then show toolbar then next tab", "last tab then hide ruler then show ruler",
            "next tab then hide the ruler or delete the file", "next tab then select tab 2 or tab 3",
            'filter "Lake" and pick result 2 then next tab', "next tab then underline the OTP field",
            "next tab then circle Print; run something", "next tab then circle Print" + "a" * 240,
        ):
            with self.subTest(text=text):
                self.assertIsNone(plan(text, windows=True, limit=8, infer=infer))
        infer.assert_not_called()

    def test_combined_budget_and_platform(self):
        self.assertIsNone(plan(TASK, windows=False, limit=8))
        self.assertIsNone(plan(TASK, windows=True, limit=3))
        proposal = plan(TASK, windows=True, limit=4)
        self.assertEqual([s.kind for s in proposal.steps], ["tabs", "views", "find"])
        self.assertNotIn("Print", repr(proposal))
        for windows in (True, False):
            proposal = plan("next tab, and then last tab then underline Print", windows=windows, limit=3)
            self.assertEqual(proposal.steps[0].text, "next tab then last tab")
            self.assertEqual(proposal.steps[1].kind, "find")
        for text in ("next tab then last tab", "next tab, then last tab"):
            self.assertEqual(plan(text, windows=False, limit=2).kind, "tabs")

    def test_inference_operates_only_on_each_unknown_clause(self):
        router = Mock()
        router.choose.side_effect = [("next", 1), ("show gridlines", 1)]
        request = "Take me to the tab just ahead then I need boundaries between spreadsheet cells then circle Zebra"
        result = plan(request, windows=True, limit=3, infer=lambda fn: fn(router))
        self.assertTrue(result.inferred)
        self.assertEqual([s.text for s in result.steps], ["next tab", "show gridlines", "circle Zebra"])
        self.assertNotIn("Zebra", repr(router.choose.call_args_list))
        self.assertNotIn("spreadsheet", str(router.choose.call_args_list[0]))
        self.assertNotIn("ahead", str(router.choose.call_args_list[1]))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.boundary = (12, 13)
        self.calls, self.keys = [], []
        self.enterContext(patch("skyfall.ask.os.name", "nt"))
        self.enterContext(patch("skyfall.ask.target.bind", side_effect=lambda *a: nullcontext(Mock())))
        self.enterContext(patch("skyfall.interruption.input_reader", return_value=lambda: self.boundary))
        self.signal = self.enterContext(patch("skyfall.interruption.StopSignal"))
        self.signal.return_value.key = "a" * 32
        self.number, self.origin = 1, 1
        self.tabs = Mock(closed=False)
        self.tabs.read.side_effect = lambda **kwargs: Strip(3, self.number)
        self.tabs.validate.return_value = "window 123"
        self.tabs.guarded.side_effect = self.select
        self.open_tabs = self.enterContext(patch("skyfall.session.windows_tabs", return_value=nullcontext(self.tabs)))
        self.boxes = {"gridlines": 0, "ruler": 1}
        self.settings = ViewSession(Mock(), lambda: "ready", writable=True)
        self.settings.ask = Mock(side_effect=self.ask)
        self.enterContext(patch("skyfall.views.connect", return_value=nullcontext(self.settings)))
        self.control = Mock(closed=False)
        self.control.validate.return_value = "window 123"
        self.control.find.return_value = Match("found", "button")
        self.control.show.side_effect = lambda tool: self.calls.append(tool) or "scheduled"
        self.enterContext(patch("skyfall.session.open_finder", return_value=nullcontext(self.control)))
        self.session = Session({"safety": {"max_batch": 8, "step_pause_ms": 0}}, Mock())
        self.work = Workspace(self.session)
        self.addCleanup(self.session.close)
        self.addCleanup(self.work.close)
        self.work.connect(17, writable=True)

    def select(self, targets, index, guard):
        if index == 0:
            self.origin, previous = self.number, self.origin
        self.number = previous if targets == ("undo",) else targets[index]
        self.calls.append(self.number)
        self.keys.append(guard.signal.key)
        return self.number

    def ask(self, command):
        parts = command.split()
        if command == "read":
            return "view 1 " + " ".join(f"{k}:{v}" for k, v in self.boxes.items())
        if parts[0] == "prepare":
            self.changes = parts[2:]
            return f"prepared {len(self.changes)}"
        if parts[0] == "step":
            self.keys.append(parts[1])
            index = int(parts[-1])
            key, value = self.changes[index].split(":")
            self.boxes[key] = int(value)
            self.calls.append(self.changes[index])
            return f"verified {index + 1}"
        if command == "clear":
            return "cleared"
        self.assertIn(command, ("validate", "verified"))
        return "window 123"

    def test_one_monitor_post_change_lookup_and_reverse_undo(self):
        review = self.work.preview(TASK)
        self.assertIn("Tab 1 → 2", review.detail)
        self.assertIn("Ruler", review.detail)
        self.assertIn("hint only", review.detail)
        self.control.find.assert_not_called()
        self.assertEqual(self.calls, [])
        progress = Mock()
        self.assertEqual(self.work.confirm(review, self.boundary, progress=progress), 3)
        self.signal.assert_called_once()
        self.assertEqual(len(set(self.keys)), 1)
        self.assertEqual([x.args for x in progress.call_args_list], [(1, 3), (2, 3), (3, 3)])
        self.assertEqual(self.calls, [2, "gridlines:1", "ruler:0", "ring"])
        self.assertEqual(self.work.hint_result, "scheduled")
        self.assertTrue(self.work.can_undo and self.work.can_replay)
        with self.assertRaisesRegex(ProbeError, "stale"):
            self.work.confirm(review, self.boundary)
        for task in ("undo", "replay"):
            with patch.object(self.session, "_infer", side_effect=AssertionError):
                review = self.work.preview(task, ai=True)
                self.work.confirm(review, self.boundary)
        self.assertEqual(self.calls[4:], ["ruler:1", "gridlines:0", 1, 2, "gridlines:1", "ruler:0", "ring"])
        self.assertNotIn("Print", repr(self.session.run.emit.call_args_list))

    def test_failed_second_preflight_or_window_mismatch_cannot_dispatch_first(self):
        for response in ("changed", "window 321", "unexpected"):
            ticket = self.work.preview(TASK)
            with patch.object(self.settings, "ask", side_effect=lambda cmd: response if cmd == "validate"
                              else self.ask(cmd)), self.assertRaises(ProbeError):
                self.work.confirm(ticket, self.boundary)
            self.assertIsNone(self.work.pending)
            self.assertFalse(self.work.can_undo)
            self.assertEqual(self.calls, [])
        self.control.validate.return_value = "window 456"
        with self.assertRaisesRegex(ProbeError, "window"):
            self.work.preview(TASK)
        self.assertIsNone(self.work.pending)
        self.control.find.assert_not_called()

    def test_change_after_first_stage_stops_second_and_keeps_verified_undo(self):
        review = self.work.preview(TASK)
        with patch.object(self.settings, "validate", side_effect=["window 123", ProbeError("view_stale")]), \
                self.assertRaisesRegex(ProbeError, "view_stale"):
            self.work.confirm(review, self.boundary)
        self.assertEqual(self.work.completed, 1)
        self.assertTrue(self.work.can_undo)
        self.assertFalse(self.work.can_replay)
        self.control.find.assert_not_called()
        self.work.confirm(self.work.preview("undo"), self.boundary)
        self.assertEqual(self.calls, [2, 1])

    def test_stop_after_each_verified_step_blocks_every_later_step_and_hint(self):
        for n in (1, 2, 3):
            self.calls.clear()
            stop = Event()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.work.confirm(self.work.preview(TASK), self.boundary, stop=stop,
                                  progress=lambda i, total: stop.set() if i == n else None)
            self.assertEqual(self.work.completed, n)
            self.assertEqual(self.calls, [2, "gridlines:1", "ruler:0"][:n])
            self.assertTrue(self.work.can_undo)
            self.assertFalse(self.work.can_replay)
            self.work.confirm(self.work.preview("undo"), self.boundary)
            self.assertEqual(self.number, 1)
            self.assertEqual(self.boxes, {"gridlines": 0, "ruler": 1})
            self.control.find.assert_not_called()

    def test_takeover_during_hint_lookup_prevents_drawing_and_replay(self):
        # Only a synchronous sample can see this change, as on a polling X11 guard.
        original = self.boundary
        def find(*args):
            self.boundary = (13, 13)
            return Match("found", "button")

        self.control.find.side_effect = find
        with patch("skyfall.interruption.DispatchGuard._watch", return_value=None):
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.work.confirm(self.work.preview(TASK), original)
        self.control.show.assert_not_called()
        self.assertFalse(self.work.can_replay)
        self.assertTrue(self.work.can_undo)
        self.work.confirm(self.work.preview("undo"), self.boundary)
        self.assertEqual(self.number, 1)
        self.assertEqual(self.boxes, {"gridlines": 0, "ruler": 1})

    def test_expiry_during_lookup_cannot_schedule_hint(self):
        import time
        review = self.work.preview(TASK)
        now = time.monotonic()

        def expired(*args):
            clock.return_value = self.work.expires + 1
            return Match("found", "button")

        self.control.find.side_effect = expired
        with patch("skyfall.workflows.time.monotonic", return_value=now) as clock:
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                self.work.confirm(review, self.boundary)
        self.control.show.assert_not_called()
        self.assertFalse(self.work.can_replay)
        self.assertTrue(self.work.can_undo)

    def test_window_replaced_while_scheduling_hint_clears_overlay_and_replay(self):
        def show(tool):
            self.tabs.validate.return_value = "window 456"
            return "scheduled"

        self.control.show.side_effect = show
        review = self.work.preview(TASK)
        self.control.clear.reset_mock()
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.work.confirm(review, self.boundary)
        self.control.clear.assert_called()
        self.assertEqual(self.work.completed, 3)
        self.assertFalse(self.work.can_replay)

    def test_review_supersession_and_read_only_reuse(self):
        review = self.work.preview(TASK)
        newer = self.work.preview(TASK)
        self.assertIsNot(newer, review)
        self.open_tabs.assert_called_once()
        with self.assertRaisesRegex(ProbeError, "stale"):
            self.work.confirm(review, self.boundary)
        with self.assertRaisesRegex(ProbeError, "stale"):
            self.work.confirm(replace(self.work.preview(TASK)), self.boundary)
        self.work.connect(17)
        self.work.preview(TASK)
        self.assertIsNone(self.work.pending)
        self.assertIsNone(self.work.flow.pending)
        self.assertFalse(self.calls)

    def test_optional_hint_failure_is_visible_and_never_becomes_replay(self):
        self.control.find.return_value = Match("ambiguous")
        self.work.confirm(self.work.preview(TASK), self.boundary)
        self.assertIn("Multiple", self.work.report()[1])
        self.assertEqual(self.session.run.emit.call_args.args[0]["status"], "incomplete")
        self.assertFalse(self.work.can_replay)
        self.assertTrue(self.work.can_undo)
        self.control.show.assert_not_called()

    def test_noop_and_expiry_revoke_all_stages(self):
        with self.assertRaisesRegex(ProbeError, "unchanged"):
            self.work.preview("next tab then show ruler")
        self.assertIsNone(self.work.pending)
        review = self.work.preview(TASK)
        with patch("skyfall.workflows.time.monotonic", return_value=self.work.expires + 1), \
                self.assertRaisesRegex(ProbeError, "stale"):
            self.work.confirm(review, self.boundary)
        self.assertFalse(self.calls)
        self.assertIsNone(self.work.flow.pending)
