from contextlib import nullcontext, redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, patch

from benchmarks.ask_lab import CASES, FRESH, FILTER, matches, signature
from skyfall.ask import Review, Workspace
from skyfall.audit import public_row, timings
from skyfall.cli import main
from skyfall.filtering import Review as ListReview
from skyfall.finder import Match, WindowsFinder
from skyfall.ollama import ProbeError
from skyfall.requests import resolve
from skyfall.session import Session
from skyfall.tabs import Strip
from skyfall.target import bind


class InstalledWindowsTests(unittest.TestCase):
    def test_packaged_previews_and_model_admission(self):
        from benchmarks.windows_installed_ai import CURRENT, REPORT, VERSION, score
        current = json.loads(CURRENT.read_bytes())
        self.assertEqual(score(current, VERSION)["count"], 16)
        with self.assertRaisesRegex(RuntimeError, "wrong installer"):
            score(current, "0.83.1")
        data = json.loads(REPORT.read_bytes())
        self.assertEqual(score(data)["count"], 16)
        for key, value in (("installer", "unknown"), ("previews", data["previews"][:-1]),
                           ("probes", [{**data["probes"][0], "vram_spill": True}])):
            with self.assertRaises(RuntimeError):
                score({**data, key: value})
        data["previews"][8]["abstained"] = False
        with self.assertRaisesRegex(RuntimeError, "preview miss"):
            score(data)


class EvidenceTests(unittest.TestCase):
    def test_display_route_measurements_and_declines(self):
        from benchmarks.display_routes_lab import PREVIEWS, REJECT
        from benchmarks.router_cold_lab import HISTORICAL_CASES as cold
        path = Path(__file__).resolve().parents[1]/"docs/display-routes-evidence.json"
        data = json.loads(path.read_bytes())
        self.assertEqual([r["rank"] for r in data["language"]], [1, 2, 2, 1])
        for trial in data["language"]:
            probe = trial["probe"]
            self.assertIs(probe["schema_ok"], True)
            self.assertIs(probe["vram_spill"], False)
            self.assertEqual(probe["num_ctx"], 2048)
            self.assertTrue(0 < probe["vram_bytes"] <= 5632 * 1024**2)
            rows = trial["rows"]
            self.assertEqual([r["case"] for r in rows], list(range(1, len(cold)+1)))
            self.assertEqual([r["case"] for r in rows if r["ai"]], [7])
            for row, (_, wanted) in zip(rows, cold, strict=True):
                self.assertEqual(row["status"], "verified")
                self.assertIs(row["abstained"], wanted is None)
                self.assertTrue(0 < row["interpret_ms"] < 120000)
        self.assertEqual(len(data["previews"]), 3)
        for run in data["previews"]:
            self.assertEqual(run["declined"], len(REJECT))
            self.assertEqual((run["inference_calls"], run["assistant_changes"]), (0, 0))
            for i, (row, (_, setting, state)) in enumerate(zip(run["rows"], PREVIEWS, strict=True)):
                self.assertEqual(row[:3], [i, setting, state])
                self.assertTrue(0 < row[3] < 10000)

    def test_router_cold_evidence_and_live_declines(self):
        from benchmarks.router_cold_lab import CASES as cold_cases

        path = Path(__file__).resolve().parents[1] / "docs" / "router-cold-evidence.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        for group in ("baseline", "revised"):
            trials = report[group]
            self.assertEqual([trial["rank"] for trial in trials], [1, 2, 2, 1])
            for trial in trials:
                rows = trial["rows"]
                probe = trial["probe"]
                self.assertIs(probe["vram_spill"], False)
                self.assertIs(probe["schema_ok"], True)
                self.assertEqual(probe["selected_model"], ("qwen3.5:4b", "qwen3.5:2b")[trial["rank"]-1])
                self.assertEqual([r["case"] for r in rows], list(range(1, len(cold_cases)+1)))
                self.assertEqual(sum(r["ai"] for r in rows), 6 if group == "revised" else 20)
                self.assertTrue(all(0 < r["interpret_ms"] < 120000 for r in rows))
                if group == "revised":
                    self.assertEqual([r["case"] for r in rows if r["status"] != "verified"], [8])
                    self.assertTrue(rows[7]["abstained"])
                    self.assertTrue(all(r["abstained"] and not r["ai"] for r in rows[16:]))
        for text, expected in cold_cases:
            actual = resolve(text, windows=True, limit=8, infer=self.fail)
            self.assertEqual(signature(actual), expected)

    def test_editor_minimap_exception_consumes_only_an_exact_display_command(self):
        from skyfall.advice import SENSITIVE
        for phrase in ("Turn on the small code minimap on the left", "Show VS Code minimap"):
            self.assertTrue(SENSITIVE.search(phrase))
            self.assertEqual(signature(resolve(phrase, windows=True, limit=8, infer=self.fail,
                                               image_name=lambda: "Code.exe")),
                             ("views", "show minimap"))
            self.assertIsNone(resolve(phrase, windows=False, limit=8, infer=self.fail))
        for binary in (None, "other.exe", "Code.exe.old"):
            self.assertIsNone(resolve("Hide VS Code minimap", windows=True, limit=8, infer=self.fail,
                                      image_name=lambda: binary))
        for phrase in ("Show my code minimap password", "Hide code minimap then show the login code",
                       "Show code minimap for my account", "Display security code minimap",
                       "Show code minimap or the toolbar", "Show the code", "Show minimap code",
                       "Show VS Code minimap and send", "Show the code minimap 123456"):
            self.assertIsNone(resolve(phrase, windows=True, limit=8, infer=self.fail))

    def test_unambiguous_destinations_skip_model_on_both_platforms(self):
        for phrase, expected in (
                ("Jump to the tab immediately after the current tab", "next tab"),
                ("Take me to the tab just before the selected one", "previous tab"),
                ("I need the tab one position to the left", "previous tab"),
                ("Select the rightmost of the tabs", "last tab"),
                ("Go to the tab on the far left end", "first tab"),
                ("Navigate to the following tab in this row", "next tab")):
            for windows in (False, True):
                request = resolve(phrase, windows=windows, limit=4, infer=self.fail)
                self.assertEqual((request.kind, request.text, request.inferred), ("tabs", expected, False))

    def test_content_reorder_distance_and_unrelated_settings_never_infer(self):
        for phrase in ("Move the selected tab to the far left", "Go three tabs back",
                       "Select the next tab containing a chart", "Jump to the last tab named Work",
                       "Switch to the tab after the current one with a dot",
                       "Bring back my ruler tomorrow", "Turn off the laptop after hiding the toolbar",
                       "I want the ruler shipped today", "Reboot after switching the grid on"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(resolve(phrase, windows=True, limit=4, infer=self.fail))

    def test_single_step_and_display_shortcuts(self):
        for phrase, target in (("Jump backwards a single tab", "previous tab"),
                               ("Navigate one tab towards the right", "next tab"),
                               ("Please disable page break indicators", "hide page breaks"),
                               ("Show numbers beside every line", "show line numbers"),
                               ("Switch alignment guides off", "hide guides")):
            for windows in (False, True):
                result = resolve(phrase, windows=windows, limit=8, infer=self.fail)
                if windows or target.endswith(" tab"):
                    self.assertEqual(result.text, target)
                    self.assertFalse(result.inferred)
                else:
                    self.assertIsNone(result)

    def test_no_partial_matches(self):
        for phrase in ("Don't hide pagination marks", "Go back by one tab then delete",
                       "Reorder one tab toward the end", "Shift two tabs towards the end",
                       "Show numbers beside every line unless hidden", "Turn alignment aids on or off"):
            self.assertIsNone(resolve(phrase, windows=True, limit=8))

    def test_all_cases_counted_and_evidence_has_only_public_fields(self):
        evidence = Path(__file__).resolve().parents[1] / "docs" / "ask-evidence.json"
        data = json.loads(evidence.read_text(encoding="utf-8"))
        counts = {"first_ai": (32, 29), "development_rules": (32, 20), "development_ai": (32, 32),
                  "fresh_rules": (28, 16), "fresh_ai": (28, 27), "initial_grounding": (16, 16),
                  "grounding": (16, 16)}
        self.assertEqual(set(data), set(counts) | {"filters"})
        for name, rows in data.items():
            self.assertEqual(rows, [public_row(row) for row in rows])
            if name == "filters":
                for field in ("filter_reuse_ms", "filter_start_ms"):
                    self.assertEqual(timings(rows)[field]["correct"], 12)
                continue
            n, score = counts[name]
            stage = "ground_ms" if "grounding" in name else "interpret_ms"
            self.assertEqual([r["case"] for r in rows if stage in r], list(range(1, n + 1)))
            self.assertEqual(timings(rows)[stage]["correct"], score)
            probes = [r for r in rows if r["event"] == "probe"]
            self.assertEqual(len(probes), 0 if name.endswith("rules") else 1)
            for probe in probes:
                self.assertTrue(probe["schema_ok"])
                self.assertIs(probe["vram_spill"], False)
        self.assertEqual([r["case"] for r in data["fresh_ai"] if r["status"] == "wrong"], [16])
        self.assertTrue(all(r["abstained"] for r in data["fresh_ai"] if r.get("case", 0) > 18))
        self.assertEqual(timings([r for r in data["fresh_ai"] if r.get("ai")])["interpret_ms"]["p50"], 419.642)

    def test_live_rule_scores_on_development_cases(self):
        for cases, score in ((CASES, 27), (FRESH, 22)):
            observed = [matches(signature(resolve(text, windows=True, limit=8)), wanted)
                        for text, wanted in cases]
            self.assertEqual(sum(observed), score)


class RequestTests(unittest.TestCase):
    def test_unrecognized_unsupported_or_unsafe_never_go_to_model(self):
        infer = Mock(side_effect=AssertionError)
        for text in (
            "", None, "next tab\nthen last tab", "delete tab 3", "show password", "type into next tab",
            "where is the token field?", "show me the OTP", "show ruler then click a button",
            "print the second tab", "click next tab", "next tab then save", "turn on sync",
            "run a script", "go to tab 2 then undo", "move to the tab about cats", "new tab",
            "select tab 2 or tab 4", "do not change the tab", "I want information about the bottom of the ocean",
            'filter for "Secret" and select row 1', 'filter for "Lake" and select row 1 then open it',
            "filter for Lake and pick row 1", 'filter for "x/y" then select item 2',
            'Filter for "A" and select result 2 or 3', 'Filter for "a" and select "b"',
        ):
            with self.subTest(text=text):
                self.assertIsNone(resolve(text, windows=True, limit=8, infer=infer))
        infer.assert_not_called()

    def test_only_supported_routes_and_limits(self):
        self.assertIsNone(resolve(FILTER, windows=False, limit=4))
        self.assertIsNone(resolve(FILTER, windows=True, limit=1))
        self.assertIsNone(resolve("Show gridlines", windows=False, limit=4))
        self.assertIsNone(resolve("tab 2 then tab 3", windows=True, limit=1))
        self.assertIsNone(resolve("show gridlines and hide ruler", windows=True, limit=1))
        for text, expected in CASES[:8] + FRESH[:6]:
            self.assertTrue(matches(signature(resolve(text, windows=True, limit=8)), expected))
        for text in ("find the Save button", "circle Print", "Ctrl+P", "where is undo?"):
            self.assertEqual(resolve(text, windows=False, limit=8).kind, "find")
        self.assertEqual(resolve("underline tab 3", windows=False, limit=8).kind, "tabs")

    def test_filter_model_only_receives_position_and_answer_must_be_bounded(self):
        router = Mock()
        task = 'Filter by "My Private List" then choose the one in position two'
        router.choose.return_value = "second", 1
        result = resolve(task, windows=True, limit=2, infer=lambda f: f(router))
        self.assertTrue(result.inferred)
        self.assertEqual((result.query, result.position), ("My Private List", 2))
        self.assertNotIn("Private", repr(router.choose.call_args))
        self.assertNotIn("Private", repr(result))
        router.choose.return_value = "delete", 1
        self.assertIsNone(resolve(task, windows=True, limit=2, infer=lambda f: f(router)))

    def test_wrong_kind_or_unrelated_concept_cannot_be_selected_by_model(self):
        router = Mock()
        router.choose.return_value = "show toolbar", 0
        for task in ("Move to the neighboring tab to my left", "I want numbers in the editor gutter"):
            self.assertIsNone(resolve(task, windows=True, limit=8, infer=lambda fn: fn(router)))
        router.choose.return_value = "last", 0
        proposal = resolve("visit the rightmost tab", windows=False, limit=8, infer=lambda f: f(router))
        self.assertTrue(proposal.inferred)
        self.assertEqual(proposal.text, "last tab")

    def test_cli_refuses_unsupported_flag_combinations_and_unattended_changes(self):
        args = ["ask", "--task", "last tab", "--pid", "132"]
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()), patch("skyfall.cli.Run") as run:
            for flags in [args[:-2], ["ask", "--pid", "1"], args + ["--query", "Blue"], args + ["--pull"],
                          args + ["--probe"], args + ["--native"], args + ["--cycles", "5"]]:
                with self.assertRaises(SystemExit):
                    main(flags)
            run.assert_not_called()
            with patch("skyfall.ask.sys.stdin.isatty", return_value=False), patch("skyfall.ask.target.bind") as pin:
                self.assertEqual(main(args + ["--apply"]), 2)
                pin.assert_not_called()

    def test_invalid_handles_and_self_refused_before_any_platform_query(self):
        import os
        for pid, handle in ((None, 0), (-1, 1), (True, 0), (123, -1), (11, True), (os.getpid(), 0)):
            with self.assertRaisesRegex(ProbeError, "tabs_window"), bind(pid, handle):
                self.fail("target accepted")


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.session = Session({"safety": {"max_batch": 8, "step_pause_ms": 0}}, Mock())
        self.addCleanup(self.session.close)
        self.work = Workspace(self.session)
        self.check = Mock()
        self.enterContext(patch("skyfall.ask.target.bind", side_effect=lambda *a: nullcontext(self.check)))
        self.enterContext(patch("skyfall.ask.os.name", "nt"))
        self.tabs = Mock()
        self.tabs.read.return_value = Strip(5, 1)
        self.tabs.guarded.return_value = 2
        self.bridge = self.enterContext(patch("skyfall.session.windows_tabs",
                                              side_effect=lambda *a, **k: nullcontext(self.tabs)))
        self.guard = self.enterContext(patch("skyfall.session.DispatchGuard"))
        self.work.connect(1234, 789, writable=True)
        self.addCleanup(self.work.close)

    def test_border_clarification_discards_existing_consent_without_inference(self):
        self.session.model_call = Mock(side_effect=AssertionError)
        old = self.work.preview("Next tab")
        self.assertIsNotNone(self.work.ticket)
        for phrase in ("Make the spreadsheet cell borders visible", "Please hide cell borders."):
            review = self.work.preview(phrase, True)
            self.assertEqual(review.outcome, "abstain")
            self.assertIn("Gridlines or cell formatting", review.title)
            self.assertIsNone(self.work.ticket)
            self.assertIsNone(self.session.pending)
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.work.confirm(old, (1, 2))
        self.session.model_call.assert_not_called()

    def test_canonical_display_phrases_skip_inference(self):
        from skyfall.views import PREFERENCES
        for setting in PREFERENCES:
            for suffix, verb in (("visible", "show"), ("invisible", "hide")):
                text = f"Make the {setting} {suffix}"
                self.assertEqual(signature(resolve(text, windows=True, limit=8, infer=self.fail)),
                                 ("views", f"{verb} {setting}"))

    def test_display_pairs_use_only_supported_direction_and_keep_abstention(self):
        from benchmarks.display_pairs_lab import CASES
        for phrase, expected in CASES:
            with self.subTest(phrase=phrase):
                if expected is None:
                    self.assertIsNone(resolve(phrase, windows=True, limit=8, infer=self.fail))
                    continue
                router = Mock()
                router.choose.return_value = (expected[1], .1)
                request = resolve(phrase, windows=True, limit=8, infer=lambda fn: fn(router))
                self.assertEqual(signature(request), expected)
                if router.choose.called:
                    choices = router.choose.call_args.args[1]
                    direction = expected[1].split()[0]
                    self.assertIn("abstain", choices)
                    self.assertTrue(all(c == "abstain" or c.startswith(direction + " ") for c in choices))
                    router.choose.return_value = ("abstain", .1)
                    self.assertIsNone(resolve(phrase, windows=True, limit=8, infer=lambda fn: fn(router)))

    def test_display_edits_do_not_become_visibility_proposals(self):
        for phrase in ("Hide rows", "Show columns", "Make the toolbar wider",
                       "I want the ruler in millimeters", "Show spreadsheet cells in purple",
                       "Hide selected rows", "Make the status bar taller", "Show the grid in orange"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(resolve(phrase, windows=True, limit=8, infer=self.fail))

    def display_cycle(self):
        from skyfall.views import ViewSession
        client = ViewSession(Mock(), lambda: "ready", writable=True)
        client.checked = False

        def respond(command):
            if command.startswith("step "):
                client.checked = not client.checked
                return "verified 1"
            if command.startswith("prepare "):
                return "prepared 1"
            if command == "read":
                return f"view 1 show_gridlines:{int(client.checked)} ruler:1"
            self.assertEqual(command, "clear")
            return "cleared"

        client.ask = respond
        guard = Mock()
        guard.signal.key = "a" * 32
        self.enterContext(patch("skyfall.views.DispatchGuard", return_value=nullcontext(guard)))
        self.enterContext(patch("skyfall.views.connect", return_value=nullcontext(client)))
        router = Mock()
        router.choose.return_value = ("show gridlines", .1)
        self.session._infer = Mock(side_effect=lambda fn: fn(router))
        task = "I need boundaries between the spreadsheet cells"
        proposal = self.work.preview(task, True)
        self.assertTrue(proposal.inferred)
        self.assertIsNone(self.work._view_binding)
        self.work.confirm(proposal, (1, 2))
        self.assertTrue(client.checked)
        self.work.confirm(self.work.preview("undo"), (1, 2))
        self.assertFalse(client.checked)
        return task, client

    def test_display_repeat_still_requires_fresh_consent(self):
        task, client = self.display_cycle()
        self.assertEqual(self.work.preview(task, False).outcome, "abstain")
        review = self.work.preview(task, True)
        self.assertEqual(self.work.ticket.source, "replay")
        self.assertIn("No new model call", review.detail)
        self.assertFalse(client.checked)
        self.session._infer.assert_called_once()
        self.assertNotIn(task, str(self.session.run.emit.call_args_list))
        self.work.discard()
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.work.confirm(review, (1, 2))
        self.assertFalse(client.checked)

    def test_display_repeat_rejects_drift(self):
        task, client = self.display_cycle()
        client.checked = True
        with self.assertRaisesRegex(ProbeError, "view_stale"):
            self.work.preview(task, True)
        self.assertIsNone(self.work.ticket)
        self.assertIsNone(self.work._view_binding)
        self.session._infer.assert_called_once()

    def test_display_repeat_is_exact_and_connection_local(self):
        task, client = self.display_cycle()
        self.work.preview(task.lower(), True)
        self.assertEqual(self.session._infer.call_count, 2)
        self.work.connect(1234, 789, writable=True)
        self.assertIsNone(self.work._view_binding)
        self.assertIsNone(self.work._pending_phrase)

    def prepare(self, receive):
        self.enterContext(patch("skyfall.ask.bundled_helpers", return_value=True))
        child = Mock()
        child.poll.return_value = None
        finder = WindowsFinder(child, receive, starting=True)
        context = Mock(__enter__=Mock(return_value=finder), __exit__=Mock(return_value=False))
        factory = self.enterContext(patch("skyfall.session.open_finder", return_value=context))
        self.work.connect(1234, 789, writable=True)
        factory.assert_called_once_with(self.session.run, 1234, 789, defer_ready=True)
        child.stdin.write.assert_not_called()
        return child, context

    def test_prepared_readonly_helper_waits_for_specific_request(self):
        receive = Mock(side_effect=["ready", "found button Alt+P", "scheduled"])
        child, _ = self.prepare(receive)
        self.assertEqual(self.work.preview("Guide for mixer in FL Studio").kind, "reference")
        receive.assert_not_called()
        child.stdin.write.assert_not_called()
        result = self.work.preview("Circle the Print button")
        self.assertEqual(result.outcome, "scheduled")
        self.assertEqual([c.args[0].split()[0] for c in child.stdin.write.call_args_list], [b"find", b"show"])
        self.assertIsNone(self.work.ticket)

    def test_prepared_helper_never_reads_on_cancel_or_lost_lease(self):
        for failure in ("cancel", "lease"):
            stop = Event()
            def ready():
                if failure == "cancel":
                    stop.set()
                else:
                    self.check.side_effect = ProbeError("tabs_window")
                return "ready"
            child, _ = self.prepare(ready)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled" if failure == "cancel" else "tabs_window"):
                self.work.preview("Circle the Print button", stop=stop)
            child.stdin.write.assert_not_called()
            self.assertIsNone(self.work.pending)

    def test_failed_preparation_never_dispatches(self):
        child, context = self.prepare(Mock(return_value="window"))
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.work.preview("Circle the Print button")
        child.stdin.write.assert_not_called()
        child.kill.assert_called_once()
        context.__exit__.assert_called_once()
        self.assertIsNone(self.work.kind)
        self.assertIsNone(self.session.backend)

    def test_cancelled_finder_retires_pipe_and_next_preview_rechecks_lease(self):
        for phase in ("ready", "lookup", "display"):
            stop = Event()
            child = Mock()
            child.poll.return_value = None
            replies = {"ready": [], "lookup": ["ready"], "display": ["ready", "found button Alt+P"]}[phase]
            def receive(*, cancelled):
                self.assertIs(cancelled, stop)
                if replies:
                    return replies.pop(0)
                stop.set()
                raise ProbeError("control_cancelled")
            first = WindowsFinder(child, receive, starting=True, interruptible=True)
            second = WindowsFinder(Mock(), Mock(side_effect=["ready", "found button Alt+P", "scheduled"]),
                                   starting=True, interruptible=True)
            with patch("skyfall.session.open_finder", side_effect=[nullcontext(first), nullcontext(second)]):
                with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                    self.work.preview("Circle the Print button", stop=stop)
                self.assertTrue(first.closed)
                self.assertIsNone(first.stop)
                child.kill.assert_called_once()
                self.assertIsNone(self.session.backend)
                self.assertIsNone(self.work.ticket)
                self.check.reset_mock()
                review = self.work.preview("Circle the Print button", stop=Event())
                self.check.assert_called()
                self.assertEqual(review.outcome, "scheduled")
                self.assertIs(self.session.backend, second)
                self.work.connect(1234, 789, writable=True)

    def test_switching_or_pid_only_releases_unused_helper(self):
        receive = Mock()
        child, context = self.prepare(receive)
        self.work.preview("next tab")
        context.__exit__.assert_called_once()
        receive.assert_not_called()
        child.stdin.write.assert_not_called()
        with patch("skyfall.session.open_finder") as launch:
            self.work.connect(1234)
            launch.assert_not_called()

    def test_adapter_target_revalidation_and_approval_identity(self):
        self.work.preview("next tab")
        self.bridge.assert_called_once_with(self.session.run, 1234, apply=True, handle=789)
        self.tabs.guarded.assert_not_called()
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.work.confirm(replace(self.work.pending), (10, 1))
        self.assertIsNone(self.work.pending)
        ticket = self.work.preview("next tab")
        self.check.side_effect = ProbeError("tabs_window")
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.work.confirm(ticket, (10, 1))
        self.assertIsNone(self.work.pending)
        self.tabs.guarded.assert_not_called()

    def test_expired_edited_cancelled_and_reconnected_cannot_run(self):
        for invalidate in [lambda: setattr(self.work, "expires", 0), self.work.discard,
                           lambda: self.work.preview("send email"),
                           lambda: self.work.connect(1235, writable=True)]:
            ticket = self.work.preview("next tab")
            invalidate()
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                self.work.confirm(ticket, (1, 2))
        self.tabs.guarded.assert_not_called()

    def test_single_use_navigation_and_replay(self):
        self.tabs.guarded.side_effect = [2, 5, 1, 2, 5]
        review = self.work.preview("next tab then last tab")
        self.assertEqual(review.detail, "Tab 1 → 2 → 5")
        self.assertEqual(self.work.confirm(review, (1, 2)), 2)
        self.assertTrue(self.work.can_undo and self.work.can_replay)
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.work.confirm(review, (1, 2))
        self.tabs.read.return_value = Strip(5, 5)
        self.assertEqual(self.work.confirm(self.work.preview("undo"), (2, 2)), 1)
        self.tabs.read.return_value = Strip(5, 1)
        self.assertEqual(self.work.confirm(self.work.preview("replay"), (3, 2)), 2)
        self.assertEqual(self.tabs.guarded.call_count, 5)

    def test_dry_run_and_hint_cannot_authorize_motion(self):
        self.work.connect(1234)
        review = self.work.preview("last tab")
        self.assertIsNone(self.work.pending)
        self.bridge.assert_called_once_with(self.session.run, 1234, apply=False, handle=0)
        with self.assertRaises(ProbeError):
            self.work.confirm(review, (1, 2))
        self.work.connect(1234, writable=True)
        self.work.preview("Circle the last tab")
        self.assertIsNone(self.work.pending)
        self.tabs.highlight.assert_called_with(5, "ring")
        self.tabs.guarded.assert_not_called()

    def test_ai_preview_cancelled_before_any_application_read(self):
        stopped = Event()
        def stop(fn):
            stopped.set()
            return "next"
        with patch.object(self.session, "_infer", side_effect=stop), self.assertRaisesRegex(ProbeError, "cancelled"):
            self.work.preview("go to the tab to the right", True, stop=stopped)
        self.bridge.assert_not_called()
        self.assertIsNone(self.work.pending)

    def test_readonly_finder_after_tabs_revokes_pending_move(self):
        old = self.work.preview("next tab")
        finder = Mock()
        finder.find.return_value = Match("found", "button", "Alt+P")
        finder.show.return_value = "scheduled"
        with patch("skyfall.session.open_finder", return_value=nullcontext(finder)) as open_finder:
            result = self.work.preview("circle the Print button")
            open_finder.assert_called_with(self.session.run, 1234, 789)
        self.assertIn("Alt+P", result.detail)
        self.assertIsNone(self.work.pending)
        with self.assertRaisesRegex(ProbeError, "stale"):
            self.work.confirm(old, (1, 2))
        self.tabs.guarded.assert_not_called()

    def test_filter_partial_completion_can_be_reviewed_and_restored(self):
        backend = Mock(closed=False, completed=0)
        backend.preview.return_value = ListReview("Private result", 2, 1000)
        backend.undo.return_value = ListReview("Original", None, 1005)
        def partial(*args, **kwargs):
            backend.completed = 1
            raise ProbeError("tabs_cancelled")
        backend.apply.side_effect = partial
        with patch("skyfall.filtering.connect", return_value=nullcontext(backend)) as open_filter:
            review = self.work.preview(FILTER)
            open_filter.assert_called_with(self.session.run, 1234, True, handle=789)
            self.assertIn("Private result", review.detail)
            self.assertNotIn("Private", repr(review))
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.work.confirm(review, (1, 2))
            self.assertEqual(self.work.completed, 1)
            self.assertTrue(self.work.can_undo)
            self.assertFalse(self.work.can_replay)
            with self.assertRaisesRegex(ProbeError, "filter_occupied"):
                self.work.preview(FILTER)
            backend.clear.assert_not_called()
            self.assertTrue(self.work.can_undo)
            backend.apply.side_effect = None
            backend.completed = 2
            self.work.confirm(self.work.preview("undo"), (2, 2))
            self.assertFalse(self.work.can_undo)
            self.assertNotIn("Private", str(self.session.run.emit.call_args_list))

    def test_filter_reuse_starts_from_a_fresh_observation(self):
        backend = Mock(closed=False)
        backend.preview.side_effect = [ListReview("Lake shore", 2, 1000), ListReview("Changed", 2, 1001)]
        with patch("skyfall.filtering.connect", return_value=nullcontext(backend)) as open_filter:
            first = self.work.preview(FILTER)
            second = self.work.preview(FILTER)
            self.assertIn("Changed", second.detail)
            open_filter.assert_called_once()
            backend.clear.assert_called_once()
            self.assertEqual(backend.preview.call_count, 2)
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                self.work.confirm(first, (2, 1))
            backend.apply.assert_not_called()

    def test_stop_signal_after_interpretation_is_not_a_grant(self):
        self.work.preview("next tab")
        stop = Event()
        stop.set()
        with self.assertRaisesRegex(ProbeError, "cancelled"):
            self.work.confirm(self.work.pending, (1, 2), stop=stop)
        self.assertIsNone(self.work.pending)
        self.tabs.guarded.assert_not_called()

    def test_ask_diagnostics_reject_app_data(self):
        self.assertEqual(public_row(dict(event="ask", status="preview", title="private",
                                         pid=5, detail="private", query="x", ask_ms=1.2)),
                         dict(event="ask", status="preview", ask_ms=1.2))
        self.assertNotIn("private", repr(Review("find", "private", "private", "scheduled")))
