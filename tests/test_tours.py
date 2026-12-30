from contextlib import nullcontext
import json
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, call, patch

from benchmarks.takeover_lab import compare
from benchmarks.compare_button import compare as button_times
from benchmarks.compare_tours import DOCS, timings, windows_stops
from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.finder import Match, WindowsFinder
from skyfall.grounding import ShortLabel
from skyfall.interruption import DispatchGuard
from skyfall.linux_paint import trace
from skyfall.ollama import ProbeError
from skyfall.requests import plan
from skyfall.session import Session
from skyfall.tours import Step, parse, play


TASK = "Circle the Print button, then draw an arrow to the Grid checkbox then underline the Third tab"


def fixture():
    backend = Mock()
    backend.find.return_value = Match("found", "button")
    backend.pin.side_effect = lambda index: ("ready", 100+index)
    backend.show_step.return_value = "scheduled"
    backend.showing.return_value = True
    return backend


class WalkthroughTests(unittest.TestCase):
    def test_shared_lookup_matches_baseline_geometry_and_stops(self):
        from benchmarks.toolbar_pair import REPORT, score
        data = json.loads(REPORT.read_bytes())
        times = score(data)
        self.assertLess(times["shared"]["warm_ms"], times["prior"]["warm_ms"])
        for row in data["runs"]:
            if row["compact"]:
                row["trials"][0]["steps"].append([1, 10, []])
                with self.assertRaisesRegex(RuntimeError, "decoy"):
                    score(data)
                break

    def test_packaged_browser_walkthroughs(self):
        from benchmarks.compare_browser_tours import REPORT, score
        data = json.loads(REPORT.read_bytes())
        result = score(data)
        self.assertEqual([result[p]["verified"] for p in ("windows", "linux")], [2, 2])
        for platform in ("windows", "linux"):
            stop, motion, full = data[platform][0]["trials"][:3]
            stop["steps"].append(full["steps"][2])
            with self.assertRaisesRegex(RuntimeError, "wrong stopping point"):
                score(data)
            stop["steps"].pop()
            motion["steps"][1][2], motion["steps"][2][2] = motion["steps"][2][2], motion["steps"][1][2]
            with self.assertRaises(RuntimeError):
                score(data)
            data = json.loads(REPORT.read_bytes())

    def test_windows_shared_lookup_requires_current_installer_and_stop(self):
        from benchmarks.compare_browser_tours import REPORT, SHARED, score
        data = json.loads(SHARED.read_bytes())
        prior = json.loads(REPORT.read_bytes())
        results = score(data, "0.83.1")
        self.assertEqual(results["windows"]["verified"], 2)
        with self.assertRaisesRegex(RuntimeError, "installer"):
            score(prior, "0.83.1")
        data["windows"][1]["trials"][1]["outcome"] = "verified"
        with self.assertRaisesRegex(RuntimeError, "wrong stopping point"):
            score(data, "0.83.1")

    def test_browser_tour_preflight_and_stale_target(self):
        steps = (Step("ring", "browser", "Back", True, browser="chrome"),
                 Step("point", "browser", "Forward", True, browser="chrome"),
                 Step("pen", "browser", "History", True, browser="chrome"))
        for replies, status, drawn in (
            (("missing 3", "cleared"), "missing", 0),
            (("ready", "scheduled", "visible", "stale", "cleared"), "stale", 1),
        ):
            process = Mock()
            backend = WindowsFinder(process, Mock(side_effect=replies))
            guard = Mock(stop=Event())
            guard.signal.key = "a"*32
            report = play(backend, steps, guard, suggest=self.fail)
            self.assertEqual((report["result"], report["shown"]), (status, drawn))
            sent = [args[0].decode().strip() for args, _ in process.stdin.write.call_args_list]
            self.assertEqual(sent[0], "anchors chrome back forward history")
            self.assertEqual(sent[-1], "clear")
            self.assertEqual([s.split()[1] for s in sent if s.startswith("step ")],
                             ["1", "2"] if drawn else [])

    def test_browser_sequence_requires_one_app_and_respects_limit(self):
        session = Mock(config={"safety": {"max_batch": 2}})
        session.walkthrough.return_value = dict(result="verified", shown=2, tour=True)
        work = Workspace(session)
        work.check = Mock()
        work.check.image_name.return_value = "chrome.exe"
        with patch.object(work, "_open") as opened, patch("skyfall.tours.monitor", return_value=nullcontext(Mock())):
            for phrase in ("Circle Back then underline History in Edge", "Next tab then circle Back",
                           "Circle Back then point to Forward then circle Back"):
                self.assertEqual(work.preview(phrase, True).outcome, "abstain")
            opened.assert_not_called()
            self.assertEqual(work.preview("Where is Back then where is Forward in Chrome?", True).outcome,
                             "verified")
            steps = session.walkthrough.call_args.args[0]
            self.assertEqual([(s.browser, s.name) for s in steps], [("chrome", "Back"), ("chrome", "Forward")])
        session.model_call.assert_not_called()

    def test_windows_route_rejects_malformed_commands_and_replies(self):
        guard = Mock(stop=Event())
        for browser, commands in (("chrome", ["Back"]), ("chrome", ["Reload"]*7),
                                  ("msedge", ["History", "Bookmarks bar"]),
                                  ("chrome", ["Back", "Forward\nvalidate"]),
                                  ("other", ["History", "Back"])):
            process = Mock()
            with self.assertRaisesRegex(ProbeError, "control_query"):
                WindowsFinder(process, Mock()).browser_route(browser, commands, guard, guard.check)
            process.stdin.write.assert_not_called()
        for reply in ("missing 0", "hidden 3", "ready 2", "found", "ready\nready"):
            backend = WindowsFinder(Mock(), Mock(return_value=reply))
            with self.assertRaisesRegex(ProbeError, "control_provider"):
                backend.browser_route("chrome", ["Back", "History"], guard, guard.check)
            self.assertIsNone(backend.stop)

    def test_interrupted_route_cannot_draw(self):
        guard = Mock(stop=Event())
        def receive():
            guard.check.side_effect = ProbeError("tabs_cancelled")
            return "ready"
        process = Mock()
        backend = WindowsFinder(process, lambda: receive() if not guard.check.side_effect else "cleared")
        steps = tuple(Step("ring", "browser", name, True, browser="chrome") for name in ("Back", "History"))
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            play(backend, steps, guard)
        self.assertEqual(process.stdin.write.call_args_list,
                         [call(b"anchors chrome back history\n"), call(b"clear\n")])
        self.assertIsNone(backend.stop)

    def test_linux_route_discards_partial_preflight(self):
        from skyfall.atspi import LinuxFinder
        with patch.object(LinuxFinder, "_application"):
            backend = LinuxFinder(1, api=Mock())
        backend.guide = Mock()
        backend._chromium_targets = Mock(return_value=[Mock(), Mock(), Mock()])
        guard = Mock()
        steps = tuple(Step("ring", "browser", name, True, browser="chromium")
                      for name in ("Back", "History", "Downloads"))
        with patch.object(backend, "pin_browser", side_effect=[("ready", 1), ("hidden", None)]) as pin, \
                patch.object(backend, "show_step") as show:
            result = play(backend, steps, guard)
        self.assertEqual((result["result"], result["step"], result["shown"]), ("hidden", 2, 0))
        self.assertEqual(pin.call_count, 2)
        show.assert_not_called()

    def test_installed_stop_while_watcher_is_held(self):
        runs = json.loads((DOCS/"windows-button-evidence.json").read_bytes())
        results = button_times(runs)
        self.assertEqual(results["0.82.6"]["stalled"]["n"], 6)
        for mode in ("button", "stalled"):
            self.assertLess(results["0.82.6"][mode]["median_ms"], results["0.82.5"][mode]["median_ms"])
        runs[1]["stops"][-1]["watcher_timed_out"] = True
        with self.assertRaisesRegex(RuntimeError, "watcher dependency"):
            button_times(runs)

    def test_parent_identity_survives_preflight(self):
        text = ("Circle Solo in the Vocals group then point to Solo in Drums group "
                "then underline Zoom In button on the View tab")
        steps = plan(text, windows=True, limit=3, infer=self.fail).steps
        self.assertEqual(plan(text, windows=False, limit=3, infer=self.fail).steps, steps)
        self.assertEqual(steps, (Step("ring", "any", "solo", True, ("group", "vocals")),
                                 Step("point", "any", "solo", True, ("group", "drums")),
                                 Step("pen", "button", "zoom in", True, ("tab", "view"))))
        backend = Mock(spec=WindowsFinder)
        backend.find.return_value = Match("found", "button")
        backend.pin.side_effect = lambda index: ("ready", index)
        backend.show_step.return_value = "scheduled"
        backend.showing.return_value = True
        self.assertEqual(play(backend, steps, Mock(), suggest=self.fail)["result"], "verified")
        self.assertEqual(backend.find.call_args_list, [
            call("any", "solo", within=("group", "vocals")),
            call("any", "solo", within=("group", "drums")),
            call("button", "zoom in", within=("tab", "view"))])

    def test_scoped_tour_cannot_fall_back(self):
        for part in ("Password in Editing group", "Solo in Account group", "Align in Recent toolbar",
                     "Search box in Layout group", "Open menu in Layout group"):
            self.assertIsNone(parse("Circle Print then underline " + part, 2))
        steps = parse("Circle Print then underline Align in Formatting toolbar", 2)
        other = fixture()
        self.assertEqual(play(other, steps, Mock(), suggest=self.fail)["result"], "missing")
        other.find.assert_not_called()
        backend = Mock(spec=WindowsFinder)
        backend.pin.return_value = ("ready", 1)
        backend.find.side_effect = (Match("found", "button"), Match("missing"))
        result = play(backend, steps, Mock(), suggest=self.fail)
        self.assertEqual((result["result"], result["shown"]), ("missing", 0))
        self.assertEqual(backend.find.call_count, 2)
        backend.show_step.assert_not_called()
        backend.clear.assert_called_once()

    def test_scoped_step_is_rechecked_exactly_after_other_step_inference(self):
        backend = Mock(spec=WindowsFinder)
        steps = parse("Circle image resizing then underline Solo in the Vocals group", 2)
        backend.find.side_effect = (Match("missing"), Match("found", "button"),
                                    Match("missing"), Match("found", "button"), Match("stale"))
        backend.pin.return_value = "ready", 1
        suggest = Mock(return_value=("resize image",))
        result = play(backend, steps, Mock(), suggest=suggest)
        self.assertEqual((result["result"], result["step"], result["shown"]), ("stale", 2, 0))
        suggest.assert_called_once_with(("image resizing",))
        self.assertEqual(backend.find.call_args_list[1], call("any", "solo", within=("group", "vocals")))
        self.assertEqual(backend.find.call_args_list[1], backend.find.call_args_list[-1])
        backend.show_step.assert_not_called()

    def test_supported_roles_and_prescribed_steps(self):
        self.assertEqual(parse(TASK, 3), (Step("ring", "button", "print"),
                                         Step("arrow", "checkbox", "grid"), Step("pen", "tab", "third")))
        self.assertEqual(parse("Point to Next and then show me the Print button.", 3)[0],
                         Step("point", "any", "next"))
        for windows in (False, True):
            infer = Mock(side_effect=AssertionError("model called"))
            request = plan(TASK, windows=windows, limit=3, infer=infer)
            self.assertEqual((request.kind, request.steps), ("find", parse(TASK, 3)))

    def test_single_hints_mixed_actions_and_unsafe_requests_cannot_become_tours(self):
        for text in ("point to the Print button", "next tab then circle Print", "circle Print then paste",
                     "point to Next then click Share", "circle Name then point to password",
                     "underline Access token then point to Print", "circle a then point to b and type c",
                     "circle Next then draw an arrow to 123456", "circle A then underline B\n",
                     "then ".join(["circle A "] * 7)):
            self.assertIsNone(parse(text, 12), text)
        self.assertIsNone(parse(TASK, 2))
        self.assertIsNone(parse(TASK + " "*240, 8))
        self.assertIsNone(parse(None, 2))

    def test_all_controls_checked_before_first_ink(self):
        backend = fixture()
        guard = Mock()
        result = play(backend, parse(TASK, 4), guard)
        self.assertEqual(result, dict(result="verified", tour=True, shown=3, step=3, total=3))
        self.assertEqual(backend.mock_calls[:6], [
            call.find("button", "print"), call.pin(1), call.find("checkbox", ShortLabel("checkbox", "grid")),
            call.pin(2), call.find("tab", "third"), call.pin(3)])
        self.assertEqual(backend.show_step.call_args_list, [
            call("ring", 1, 3, 101, guard), call("arrow", 2, 3, 102, guard), call("pen", 3, 3, 103, guard)])
        self.assertEqual(backend.mock_calls[-1], call.clear())

    def test_missing_or_covered_second_target_stops_before_first(self):
        for status in ("ambiguous", "missing", "stale", "hidden", "preview"):
            backend = fixture()
            if status in ("ambiguous", "missing"):
                backend.find.side_effect = (Match("found"), Match(status))
            else:
                backend.pin.side_effect = [("ready", 1), (status, None)]
            result = play(backend, parse(TASK, 3), Mock())
            self.assertEqual((result["shown"], result["step"], result["result"]), (0, 2, status))
            backend.show_step.assert_not_called()
            backend.clear.assert_called_once()

    def test_disappearance_or_late_staleness_stops_remainder(self):
        for phase in ("second", "first"):
            backend = fixture()
            backend.showing.return_value = phase == "second"
            backend.show_step.side_effect = ["scheduled", "stale"]
            result = play(backend, parse(TASK, 3), Mock())
            self.assertEqual(result["result"], "stale")
            self.assertEqual(result["shown"], int(phase == "second"))
            self.assertEqual(backend.show_step.call_count, 1 + result["shown"])
            backend.clear.assert_called_once()

    def test_input_during_search_and_after_mapping(self):
        for position in ("preflight", "during"):
            stop = Event()
            backend = fixture()
            def search(*_):
                if position == "preflight":
                    stop.set()
                return Match("found")
            backend.find.side_effect = search
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"), DispatchGuard(None, stop) as guard:
                play(backend, parse(TASK, 3), guard, progress=lambda *_: stop.set())
            self.assertEqual(backend.show_step.call_count, int(position == "during"))
            backend.clear.assert_called_once()

    def test_stop_in_final_visibility_query_is_not_reported_as_success(self):
        backend = fixture()
        with DispatchGuard(None) as guard, patch.object(guard, "dwell"):
            def visible():
                if backend.show_step.call_count == 3:
                    guard.stop.set()
                return True
            backend.showing.side_effect = visible
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                play(backend, parse(TASK, 3), guard)
        backend.clear.assert_called_once()

    def test_timeout_and_provider_exceptions_always_clear(self):
        backend = fixture()
        with patch("skyfall.tours.time.monotonic", side_effect=[0, 0, 26]):
            with self.assertRaisesRegex(ProbeError, "control_budget"):
                play(backend, parse(TASK, 3), Mock())
        backend.show_step.assert_not_called()
        backend.clear.assert_called_once()
        backend = fixture()
        backend.show_step.side_effect = ProbeError("control_provider")
        with self.assertRaisesRegex(ProbeError, "control_provider"):
            play(backend, parse(TASK, 3), Mock())
        backend.clear.assert_called_once()

    def test_workspace_has_no_write_ticket_or_fallback(self):
        session = Session({"safety": {"max_batch": 4}}, Mock())
        work = Workspace(session)
        self.addCleanup(session.close)
        self.addCleanup(work.close)
        work.pid, work.handle, work.writable, work.check = 34, 0, True, Mock()
        backend = fixture()
        with patch("skyfall.session.open_finder", return_value=nullcontext(backend)), \
                patch("skyfall.tours.monitor", return_value=nullcontext(Mock())), \
                patch.object(session, "_infer", side_effect=AssertionError("inference")):
            review = work.preview(TASK, ai=True)
            self.assertEqual((review.kind, review.outcome), ("find", "verified"))
            self.assertIsNone(work.pending)
            self.assertIsNone(session.pending)
            self.assertIsNone(session.fallback_request)
            self.assertFalse(work.can_replay or work.can_undo)
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                work.confirm(review, None)
        self.assertNotIn("print", str(session.run.emit.mock_calls).lower())

    def test_protocol_cannot_show_without_guard_or_with_wrong_pin(self):
        backend = WindowsFinder(Mock(), Mock())
        guard = Mock(signal=None)
        with self.assertRaises(ProbeError):
            backend.show_step("ring", 1, 2, 1, guard)
        guard.signal = Mock(key="1"*32)
        for args in [("pen", 1, 2, 2), ("activate", 1, 2, 1), ("arrow", 3, 2, 3)]:
            with self.assertRaises(ProbeError):
                backend.show_step(*args, guard)
        backend.process.stdin.write.assert_not_called()

    def test_logs_only_allowlist_the_outcome(self):
        row = dict(event="tour", status="verified", name="secret", task=TASK, xy=(3, 12), pid=46)
        self.assertEqual(public_row(row), {"event": "tour", "status": "verified"})

    def test_pointer_travels_by_distance(self):
        path = [(1, 2), (1, 3), (4, 3)]
        self.assertEqual(trace(path, .5)[-1], (2, 3))
        self.assertEqual(trace(path, 0)[-1], path[0])
        self.assertEqual(trace(path, 1), path)

    def test_paired_input_evidence(self):
        data = json.loads((Path(__file__).parents[1]/"docs"/"takeover-evidence.json").read_bytes())
        results = compare(data)
        self.assertEqual(results["skyfall"]["first"], results["skyfall"]["active"])
        self.assertEqual(results["drive"]["first"], 5)
        self.assertEqual(results["guide"]["eventual"], 1)
        self.assertTrue(all(r["quiet_continued"] for r in results.values()))
        data["drive"]["quiet"] = 1
        with self.assertRaises(RuntimeError):
            compare(data)

    def test_retained_tour_order_and_dismissal(self):
        data = json.loads((DOCS/"tour-evidence.json").read_bytes())
        stats = timings(data)
        self.assertEqual(stats["all"], dict(n=36, median_ms=3.231, p95_ms=4.501))
        for broken in (dict(data, mapped_ms=[8, 9, 10]), dict(data, no_action=False),
                       dict(data, stops=data["stops"][1:])):
            with self.assertRaises(RuntimeError):
                timings(broken)

    def test_native_stop_during_animation_and_after_completion(self):
        data = json.loads((DOCS/"chrome-stop-evidence.json").read_bytes())
        report = windows_stops(data)
        self.assertEqual(report["standard"], dict(n=12, median_ms=13.4115, max_ms=18.052))
        self.assertEqual(report["instant"], dict(n=12, median_ms=8.1205, max_ms=18.802))
        first, second = data["runs"]
        for run in (dict(first, resumed_steps=2), dict(first, stops=first["stops"][:-1]),
                    dict(first, motion="instant")):
            with self.assertRaises(RuntimeError):
                windows_stops(dict(data, runs=[run, second]))
        for change in (dict(step=1), dict(native_ms=float("nan")), dict(event="focus")):
            with self.assertRaises(RuntimeError):
                windows_stops(dict(data, runs=[first, dict(second, stops=[
                    *second["stops"][:-1], dict(second["stops"][-1], **change)])]))
