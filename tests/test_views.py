from contextlib import nullcontext, redirect_stderr
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import views
from skyfall.audit import public_row, timings
from skyfall.cli import main
from skyfall.ollama import ProbeError
from skyfall.windows import compiled_helper


SAFETY = {"max_batch": 4, "step_pause_ms": 0}
BEFORE = "view 1 show_gridlines:0 ruler:1"
AFTER = "view 1 show_gridlines:1 ruler:0"
PAIR = "Show gridlines, then hide the ruler"


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.guard = Mock()
        self.guard.signal.key = "d" * 32
        watch = patch.object(views, "DispatchGuard", return_value=nullcontext(self.guard))
        watch.start()
        self.addCleanup(watch.stop)

    def client(self, *replies, writable=True):
        return views.ViewSession(Mock(), Mock(side_effect=["ready", *replies]), writable=writable)

    def test_direct_commands_are_explicit_bounded_and_atomic(self):
        router = Mock()
        for text in (PAIR, "Turn on grid lines and switch the rulers off", "check gridlines then uncheck ruler"):
            self.assertEqual(views.parse(text, 2, router), ((("gridlines", True), ("ruler", False)), False))
        requested, ai = views.parse("Show line numbers and word wrap then hide the status bar", 3, router)
        self.assertEqual(requested, (("line numbers", True), ("word wrap", True), ("status bar", False)))
        self.assertFalse(ai)
        for text in ("Show grid and erase notes", "hide toolbar and show toolbar", "show grid then unknown",
                     "show passwords", "click toolbar", "don't hide the ruler", "show the security code",
                     "show grid\nshow ruler", "turn on word wrap then run shell", "ruler, toolbar"):
            self.assertEqual(views.parse(text, 4, router), ((), False))
        self.assertEqual(views.parse(PAIR, 1, router), ((), False))
        router.assert_not_called()

    def test_ai_requires_textual_support_and_uses_a_static_vocabulary(self):
        self.assertEqual(set(views.EVIDENCE), set(views.PREFERENCES))
        router = Mock()
        router.choose.return_value = ("show gridlines", .01)
        self.assertIsNone(views.infer("make it beautiful", router))
        router.choose.assert_not_called()
        self.assertIsNone(views.infer("display the spaces", router))
        self.assertEqual(views.infer("separate the cells", router), ("gridlines", True))
        self.assertNotIn("show_gridlines", router.choose.call_args.args[0])
        router.choose.return_value = ("show passwords", .01)
        self.assertIsNone(views.infer("separate the cells", router))

    def test_model_cannot_reverse_an_explicit_view_instruction(self):
        for phrase, wanted in (("Hide the spreadsheet lines", False), ("Show the spreadsheet lines", True),
                               ("Make spreadsheet lines invisible", False), ("Make spreadsheet lines visible", True),
                               ("I no longer want the spreadsheet lines", False), ("Spreadsheet lines off", False)):
            with self.subTest(phrase=phrase):
                self.assertEqual(views.parse(phrase, 1, lambda _: ("gridlines", not wanted)), ((), False))
                self.assertEqual(views.parse(phrase, 1, lambda _: ("gridlines", wanted)),
                                 ((("gridlines", wanted),), True))

    def test_gridline_choice_requires_supported_feature_and_direction(self):
        router = Mock()
        task = "i need boundaries between the spreadsheet cells"
        for choice in ("hide gridlines", "show sidebar", "abstain"):
            router.choose.return_value = choice, .1
            self.assertIsNone(views.infer(task, router))
            self.assertEqual(router.choose.call_args.args[1], ["show gridlines", "hide gridlines", "abstain"])
        router.choose.return_value = "show gridlines", .1
        self.assertEqual(views.infer(task, router), ("gridlines", True))
        self.assertIsNone(views.infer(task + " removed", router))
        router.choose.return_value = "hide gridlines", .1
        self.assertEqual(views.infer(task + " removed", router), ("gridlines", False))

    def test_formatting_is_not_a_display_suggestion(self):
        for phrase in ("Show cell borders", "Make the spreadsheet cell borders visible",
                       "Add a border around cells", "Show gridlines then remove cell borders",
                       "Change cell formatting", "Do not hide the spreadsheet lines", "Show cell shading"):
            self.assertEqual(views.parse(phrase, 4, self.fail), ((), False))

    def test_unknown_duplicate_and_ambiguous_preference(self):
        for data in ("view 1 show_passwords:1", "view 0 ruler:0", "view 2 grid:2", "view 1 grid:1 grid:0"):
            with self.assertRaisesRegex(ProbeError, "view_provider"):
                views.Settings.decode(data)
        state = views.Settings.decode("view 1 ruler:1 show_rulers:0")
        with self.assertRaisesRegex(ProbeError, "view_ambiguous"):
            state.resolve((("ruler", True),))

    def test_noop_missing_and_wrong_intent_do_not_prepare_partial_changes(self):
        client = self.client(BEFORE, BEFORE)
        self.assertEqual(client.preview("show ruler", SAFETY)["result"], "unchanged")
        with self.assertRaisesRegex(ProbeError, "view_missing"):
            client.preview("show gridlines and toolbar", SAFETY)
        self.assertIsNone(client.pending)
        self.assertEqual(client.process.stdin.write.call_count, 2)

    def test_expired_wrong_or_read_only_grants_are_consumed(self):
        for failure in ("expired", "wrong", "readonly"):
            client = self.client(BEFORE, "prepared 2", writable=failure != "readonly")
            client.preview(PAIR, SAFETY)
            plan = client.pending
            if failure == "wrong":
                plan = replace(plan)
            now = plan.expires + (1 if failure == "expired" else -1)
            with patch("skyfall.views.time.monotonic", return_value=now), self.assertRaisesRegex(ProbeError, "view_stale"):
                client.confirm(plan, (0, 15), SAFETY)
            self.assertIsNone(client.pending)
            self.assertEqual(client.process.stdin.write.call_count, 2)

    def test_snapshot_restore_and_replay_check_original_layout(self):
        client = self.client(BEFORE, "prepared 2", "verified 1", "verified 2",
                             AFTER, "prepared 2", "verified 1", "verified 2", BEFORE.replace("view 1", "view 2"))
        client.preview(PAIR, SAFETY)
        self.assertEqual(client.pending.lines(), ["Show gridlines    Off → On", "Ruler    On → Off"])
        end = client.confirm(client.pending, (10, 5), SAFETY)
        self.assertEqual(end, views.Settings.decode(AFTER))
        client.preview("undo", SAFETY)
        self.assertEqual(client.pending.changes, (("ruler", True), ("show_gridlines", False)))
        self.assertEqual(client.confirm(client.pending, (11, 5), SAFETY), views.Settings.decode(BEFORE))
        self.assertIsNone(client.undo)
        with self.assertRaisesRegex(ProbeError, "view_stale"):
            client.preview("replay", SAFETY)

    def test_stop_preserves_only_verified_changes_and_blocks_replay(self):
        client = self.client(BEFORE, "prepared 2", "verified 1", "cleared",
                             BEFORE.replace("gridlines:0", "gridlines:1"), "prepared 1")
        self.guard.dwell.side_effect = ProbeError("tabs_cancelled")
        client.preview(PAIR, SAFETY)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            client.confirm(client.pending, (0, 7), SAFETY)
        self.assertEqual(client.completed, 1)
        self.assertIsNone(client.replay)
        client.preview("undo", SAFETY)
        self.assertEqual(client.pending.changes, (("show_gridlines", False),))

    def test_stop_at_final_acknowledgement_keeps_undo_only(self):
        client = self.client(BEFORE, "prepared 2", "verified 1", "verified 2", "cleared",
                             AFTER, "prepared 2")
        client.preview(PAIR, SAFETY)
        def progress(_, index, total):
            if index == total:
                self.guard.check.side_effect = ProbeError("tabs_cancelled")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            client.confirm(client.pending, (0, 7), SAFETY, progress=progress)
        self.assertEqual(client.completed, 2)
        self.assertIsNone(client.replay)
        client.preview("undo", SAFETY)
        self.assertEqual(len(client.pending.changes), 2)

    def test_failed_postcondition_prevents_automatic_retries(self):
        client = self.client(BEFORE, "prepared 2", "error postcondition")
        client.preview(PAIR, SAFETY)
        with self.assertRaisesRegex(ProbeError, "view_postcondition"):
            client.confirm(client.pending, (0, 7), SAFETY)
        self.assertTrue(client.closed)
        self.assertIsNone(client.pending)
        self.assertIsNone(client.undo)
        self.assertIsNone(client.replay)
        self.assertEqual(client.process.stdin.write.call_count, 3)

    def test_invalid_cli_flags_and_non_interactive_apply(self):
        with redirect_stderr(StringIO()):
            for flags in ([], ["--pid", "1"], ["--task", "show grid"],
                          ["--pid", "1", "--task", "show grid", "--pull"]):
                with self.assertRaises(SystemExit):
                    main(["views", *flags])
        with (patch("sys.stdin.isatty", return_value=False), patch.object(views, "connect") as connect,
              self.assertRaisesRegex(ProbeError, "view_request")):
            views.command(SimpleNamespace(apply=True), {}, None)
        connect.assert_not_called()

    def test_fixture_stays_on_lab_and_audit_leaves_values_out(self):
        for name in ("ViewFixture", "ViewVisibility"):
            with patch("skyfall.windows.branch", return_value="main"), self.assertRaisesRegex(ProbeError, "native_blocked"):
                with compiled_helper(None, name):
                    self.fail("production fixture")
        event = dict(event="views", status="verified", view_ms=80, steps=2, completed=2)
        self.assertEqual(public_row(dict(event, text="private", pid=5, checkbox="key", state=False)), event)

    def test_published_scores_recompute_from_redacted_samples(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "view-evidence.json"
        results = json.loads(path.read_text())
        for run in results.values():
            rows = run["rows"]
            self.assertEqual(rows, [public_row(row) for row in rows])
            self.assertEqual(rows[-1]["status"], "complete")
            self.assertEqual(run["metrics"], timings([r for r in rows if r["event"] == "view_lab"]))
        for key, count in (("initial", 11), ("dictionary", 13), ("development", 16), ("fresh", 14)):
            self.assertEqual(results[key]["metrics"]["view_ai_ms"]["correct"], count)
            self.assertEqual(results[key]["metrics"]["view_ai_ms"]["n"], 16)
        for key, count in (("no_pause", 10), ("default_pause", 3)):
            self.assertEqual(results[key]["metrics"]["view_turn_ms"]["correct"], count)
            self.assertEqual(results[key]["metrics"]["view_replay_ms"]["correct"], count)


if __name__ == "__main__":
    unittest.main()
