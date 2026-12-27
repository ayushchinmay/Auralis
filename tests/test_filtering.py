from base64 import b64encode
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from benchmarks.search_lab import plan
from skyfall.audit import packet, public_row, timings
from skyfall.cli import main
from skyfall.config import load_config
from skyfall.filtering import FilterSession, Review, command, ordinal, relative, resolve, validate
from skyfall.ollama import ProbeError
from skyfall.windows import compiled_helper


CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"
SAFETY = dict(max_batch=2, step_pause_ms=0)
PREVIEW = "preview " + b64encode(b"Blue Lake").decode()


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.process = Mock()
        self.session = FilterSession(self.process, Mock(side_effect=[
            PREVIEW, "verified 1", "verified 2", "restore Tm90ZXM=", "verified 1", "verified 2"
        ]), writable=True)
        self.args = SimpleNamespace(pid=444, query="Lake", task="the second row", apply=False, ai=False)
        self.config = load_config(CONFIG)

    def test_only_complete_positive_ordinals(self):
        for text, value in [("Select the third item", 3), ("pick row 64!", 64), ("first", 1),
                            ("0", None), ("65", None), ("second then save", None), ("cancel", None)]:
            self.assertEqual(ordinal(text), value)
        for term in ["", "secret\napply", "..", "   ", "a" * 49, " x", "\\user", "x\0", "--"]:
            with self.assertRaisesRegex(ProbeError, "filter_request"):
                validate(term, "first")
        validate("Lac 3", "first")

    def test_position_depends_on_live_count_and_does_not_wrap(self):
        for text, size, position in [
            ("the one after the first", 3, 2), ("middle", 4, None), ("the middle result", 7, 4),
            ("last", 5, 5), ("select the second-to-last row", 7, 6), ("below the bottom", 5, None),
            ("just before the top", 5, None), ("one above the center", 5, 2),
            ("third from the end", 8, 6), ("last", 1, 1), ("third from bottom", 2, None),
            ("penultimate", 3, 2), ("penultimate item", 64, 63), ("penultimate", 1, None),
            ("after the penultimate", 1, None), ("the final row", 4, 4)
        ]:
            with self.subTest(text=text, size=size):
                self.assertEqual(resolve(relative(text), size), position)
        self.assertIsNone(relative("delete the last"))
        self.assertIsNone(relative("last then first", embedded=True))
        self.assertIsNone(relative("pick first then erase"))

    def test_relative_count_is_tied_to_the_same_preview(self):
        backend = FilterSession(self.process, Mock(side_effect=["count 5", PREVIEW]))
        self.assertEqual(backend.relative_preview("Lake", relative("second to last")).position, 4)
        self.assertEqual([call.args[0] for call in self.process.stdin.write.call_args_list],
                         [b"count TGFrZQ==\n", b"choose 4\n"])
        backend = FilterSession(self.process, lambda: "count 4")
        with self.assertRaisesRegex(ProbeError, "no_match"):
            backend.relative_preview("Lake", relative("middle"))
        self.assertIsNone(backend.pending)

    def test_model_sees_position_request_only(self):
        self.args.ai = True
        self.args.task = "the one following the initial entry"
        router = Mock()
        router.choose.return_value = "second", 1
        run = Mock()
        with (patch("skyfall.filtering.panel_client", return_value=nullcontext(Mock())),
              patch("skyfall.filtering.router_session", return_value=nullcontext(router)),
              patch("skyfall.filtering.connect", return_value=nullcontext(self.session)),
              patch("skyfall.filtering.approve") as approve, redirect_stdout(StringIO()) as output):
            self.assertTrue(command(self.args, self.config, run))
        self.assertIn("AI suggestion", output.getvalue())
        self.assertIn(self.args.task, str(router.choose.call_args))
        self.assertNotIn("Lake", str(router.choose.call_args))
        self.assertNotIn("Lake", str(run.emit.call_args))
        approve.assert_not_called()
        self.process.stdin.write.assert_called_once_with(b"preview TGFrZQ== 2\n")

    def test_irrelevant_or_malformed_requests_never_connect(self):
        with (patch("skyfall.filtering.connect") as connect, patch("skyfall.filtering.panel_client") as model,
              patch("skyfall.filtering.sys.stdin.isatty", return_value=False)):
            self.args.task = "delete an item"
            self.assertFalse(command(self.args, self.config, Mock()))
            self.args.ai = True
            self.args.apply = True
            with self.assertRaisesRegex(ProbeError, "request"):
                command(self.args, self.config, Mock())
        connect.assert_not_called()
        model.assert_not_called()

    def test_cli_requires_explicit_target_and_rejects_side_flags(self):
        with redirect_stderr(StringIO()), patch("skyfall.cli.Run") as run:
            args = ["filter", "--pid", "123", "--query", "Lake", "--task", "second"]
            for invalid in [args[:-2], args + ["--pull"], args + ["--probe"], ["filter", *args[3:]],
                            ["tabs", *args[1:]], ["panel", "--query", "Lake"]]:
                with self.assertRaises(SystemExit):
                    main(invalid)
        run.assert_not_called()

    def test_one_review_cannot_authorize_restore(self):
        self.args.apply = True
        for approvals, changes in [([""], 0), (["apply"], 0), (["APPLY", ""], 1), (["APPLY", "APPLY"], 2)]:
            backend = Mock()
            backend.preview.return_value = Review("Blue Lake", 2, 100)
            backend.undo.return_value = Review("Notes", None, 100)
            with (redirect_stdout(StringIO()), patch("sys.stdin.isatty", return_value=True),
                  patch("sys.stdout.isatty", return_value=True), patch("builtins.input", side_effect=approvals),
                  patch("skyfall.filtering.input_boundary", return_value=(1, 2)),
                  patch("skyfall.filtering.connect", return_value=nullcontext(backend))):
                self.assertTrue(command(self.args, self.config, Mock()))
            self.assertEqual(backend.apply.call_count, changes)
            if changes == 2:
                self.assertIs(backend.apply.call_args.args[0], backend.undo.return_value)

    def test_native_protocol_and_approval_consumption(self):
        guard = Mock()
        guard.signal.key = "a" * 32
        with patch("skyfall.filtering.DispatchGuard", return_value=nullcontext(guard)):
            review = self.session.preview("Lake", 2)
            self.session.apply(review, (2, 5), SAFETY)
            self.assertEqual(self.session.completed, 2)
            with self.assertRaisesRegex(ProbeError, "stale"):
                self.session.apply(review, (2, 5), SAFETY)
            undo = self.session.undo()
            self.assertEqual(undo.label, "Notes")
            self.assertIsNone(undo.position)
            self.session.apply(undo, (3, 5), SAFETY)
            messages = [call.args[0] for call in self.process.stdin.write.call_args_list]
            self.assertEqual(messages, [
                b"preview TGFrZQ== 2\n", b"step " + b"a"*32 + b" 2 5 0\n",
                b"step " + b"a"*32 + b" 2 5 1\n", b"undo\n",
                b"step " + b"a"*32 + b" 3 5 0\n", b"step " + b"a"*32 + b" 3 5 1\n"])

    def test_stale_changed_missing_boundary_or_disabled_approval(self):
        for mode in ["missing", "changed", "expired", "no_boundary", "disabled", "limit"]:
            session = FilterSession(self.process, lambda: PREVIEW, writable=mode != "disabled")
            with self.subTest(mode=mode), patch("skyfall.filtering.time.monotonic", return_value=20) as now:
                review = session.preview("Lake", 2)
                if mode == "changed":
                    review = replace(review, label="Other")
                if mode == "missing":
                    review = None
                if mode == "expired":
                    now.return_value = 50
                with self.assertRaises(ProbeError):
                    session.apply(review, None if mode == "no_boundary" else (1, 2),
                                  {"max_batch": 1} if mode == "limit" else SAFETY)
                self.assertIsNone(session.pending)
        self.assertEqual(self.process.stdin.write.call_count, 6)

    def test_reject_input_injection_reply_errors_and_late_replies(self):
        for bad in [True, "2\nstep", None, 65]:
            with self.assertRaises(ProbeError):
                self.session.preview("Lake", bad)
        self.process.stdin.write.assert_not_called()
        for bad in ["preview !!!", "preview YQo=", "preview ", "wrong YmFy", "error sensitive"]:
            backend = FilterSession(self.process, lambda: bad)
            with self.assertRaisesRegex(ProbeError, "^filter_provider$"):
                backend.preview("Lake", 1)
        broken = FilterSession(self.process, Mock(side_effect=[ProbeError("native_timeout"), PREVIEW]))
        for expected in ("provider", "stale"):
            with self.assertRaisesRegex(ProbeError, expected):
                broken.preview("Lake", 1)

    def test_final_stop_preserves_count_and_consumes_review(self):
        review = self.session.preview("Lake", 2)
        guard = Mock()
        guard.signal.key = "c" * 32
        def progress(index):
            if index == 2:
                guard.check.side_effect = ProbeError("tabs_cancelled")
        with (patch("skyfall.filtering.DispatchGuard", return_value=nullcontext(guard)),
              self.assertRaisesRegex(ProbeError, "tabs_cancelled")):
            self.session.apply(review, (1, 2), SAFETY, progress=progress)
        self.assertEqual(self.session.completed, 2)
        self.assertIsNone(self.session.pending)

    def test_unexpected_ack_stops_remaining_steps(self):
        backend = FilterSession(self.process, Mock(side_effect=[PREVIEW, "verified 2"]), writable=True)
        review = backend.preview("Lake", 2)
        guard = Mock()
        guard.signal.key = "c" * 32
        with (patch("skyfall.filtering.DispatchGuard", return_value=nullcontext(guard)),
              self.assertRaisesRegex(ProbeError, "postcondition")):
            backend.apply(review, (1, 2), SAFETY)
        self.assertEqual(self.process.stdin.write.call_count, 2)
        self.assertIsNone(backend.pending)
        self.assertEqual(backend.completed, 0)

    def test_search_lab_cannot_compile_on_feature_branch(self):
        with (patch("skyfall.windows.branch", return_value="feat/example"),
              self.assertRaisesRegex(ProbeError, "blocked"), compiled_helper(Mock(), "SearchFixture")):
            self.fail()
        self.assertEqual(plan("Search for Pebble, then open the third result."), ("Pebble", 3))
        self.assertIsNone(plan("Search for Pebble, then open the third result. Then save."))
        router = Mock()
        router.choose.return_value = "abstain", 1
        self.assertIsNone(plan("Find Birch", router))
        self.assertIn("Birch|1", router.choose.call_args.args[1])
        self.assertNotIn("Jev|2", router.choose.call_args.args[1])
        router.choose.return_value = "Mint|3", 1
        self.assertEqual(plan("Search Mint and follow the penultimate link.", router), ("Mint", 2))

    def test_private_data_never_enters_critic_view(self):
        rows = [dict(event="filter_lab", status="verified", filter_ms=7, query="private-term", pid=2222),
                dict(event="search_lab", status="verified", search_ms=200, plan_ms=145, label="private-row"),
                dict(event="search_lab", status="wrong", search_ms=900, plan_ms=700, abstained=False),
                dict(event="summary", status="degraded", pause_ms=800)]
        self.assertNotIn("pid", public_row(rows[0]))
        self.assertNotIn("private", packet(rows))
        self.assertIn("1/2 verified", packet(rows))
        self.assertEqual(timings(rows)["search_ms"]["correct"], 1)
        self.assertEqual(timings(rows)["search_ms"]["p95"], 900)

    def test_published_search_totals_are_reproducible(self):
        results = json.loads((CONFIG.parent / "docs/search-evidence.json").read_text(encoding="utf8"))
        for name, result in results.items():
            with self.subTest(run=name):
                rows = [dict(event="filter_lab", status="verified", filter_ms=ms)
                        for ms in result["filter_ms"]]
                rows += [dict(event="search_lab", **row) for row in result["attempts"]]
                self.assertEqual(timings(rows), result["metrics"])
                for attempt in result["attempts"]:
                    self.assertLessEqual(attempt["plan_ms"], attempt["search_ms"])
                    if attempt["status"] == "verified":
                        self.assertTrue(attempt["term_ok"] and attempt["position_ok"])
        self.assertEqual(results["challenge"]["metrics"]["search_ms"]["correct"], 11)
        self.assertEqual(results["challenge_retest"]["metrics"]["search_ms"]["correct"], 12)
