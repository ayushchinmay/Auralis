from contextlib import nullcontext
import http.client
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Event, Thread, get_ident
import unittest
from unittest.mock import Mock, patch

from benchmarks.compare_inference import EVIDENCE, score
from skyfall.audit import Run
from skyfall.config import load_config
from skyfall.finder import Match
from skyfall.inference import ModelWait
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ModelStop, Ollama, ProbeError, generate, probe_lock
from skyfall.session import Session
from skyfall.tours import parse
from tests.test_router import CONFIG, ViewerClient


class EvidenceTests(unittest.TestCase):
    def test_return_and_unload_have_independent_clocks(self):
        results = score(json.loads(EVIDENCE.read_bytes()))
        old, new = results["prior"], results["current"]
        self.assertEqual(old["warm_return"]["median_ms"], 374.957)
        self.assertEqual(new["warm_return"], dict(n=5, median_ms=1.137, p95_ms=11.281))
        self.assertEqual(new["warm_empty"]["median_ms"], 129.807)
        self.assertLess(new["cold_return_ms"], old["cold_return_ms"])
        self.assertGreater(new["cold_empty_ms"], 4000)
        self.assertLess(new["waiting_ms"], old["waiting_ms"])

    def test_changed_probe_action_or_latency_invalidates_trial(self):
        for path, invalid in (
            (("current", "rows", 0, "calls", "user"), 1),
            (("current", "rows", 3, "calls", "unload"), 0),
            (("prior", "rows", 2, "offset_ms"), 5),
            (("prior", "probes", 1, "candidate"), "different"),
            (("current", "probes", 0, "vram_spill"), True),
            (("current", "probes", 0, "selected_model"), "unexpected"),
            (("current", "probes", 6, "schema_ok"), False),
            (("current", "rows", 1, "return_ms"), float("nan")),
            (("current", "rows", 2, "empty_ms"), True),
            (("current", "resumed"), False),
            (("current", "activations"), 1),
            (("tour", "cancel_return_ms"), [10.2]),
        ):
            with self.subTest(path=path):
                data = json.loads(EVIDENCE.read_bytes())
                row = data
                for key in path[:-1]:
                    row = row[key]
                row[path[-1]] = invalid
                with self.assertRaises(RuntimeError):
                    score(data)


class InferenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = load_config(CONFIG)
        self.session = Session(self.config, Run(Path(temp.name)))
        self.addCleanup(self.session.close)
        self.client = ViewerClient(self.config)
        self.stop, self.allow = Event(), Event()
        self.addCleanup(self.allow.set)

    @patch("skyfall.session.bundled_helpers", return_value=True)
    @patch("skyfall.interruption.input_boundary", return_value=(45, 789))
    def test_thinking_badge_hides_after_interruption_and_never_sends_request(self, *_):
        from skyfall.annotations import TaskBadge
        badge = self.session.task_badge = TaskBadge(None)
        shown, hidden = Event(), Event()
        badge.ink = Mock()
        badge.ink._send.side_effect = lambda line: (hidden if line == "dismiss" else shown).set()

        def wait_for_badge():
            if shown.wait(2):
                self.stop.set()
            self.allow.wait(3)
            return "private answer"

        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            self.session.model_call(wait_for_badge, self.stop)
        self.assertTrue(hidden.wait(2))
        self.assertEqual([c.args[0] for c in badge.ink._send.call_args_list],
                         ["task 45 1 1 thinking 789", "dismiss"])

    @patch("skyfall.session.bundled_helpers", return_value=True)
    @patch("skyfall.interruption.input_boundary", return_value=(45, 789))
    def test_no_thinking_flash_for_fast_results_or_slow_helper(self, *_):
        from skyfall.annotations import TaskBadge
        badge = self.session.task_badge = TaskBadge(None)
        badge.ink = Mock()
        started = Event()
        badge.ink.open.side_effect = lambda: (started.set(), self.allow.wait(3))
        self.assertEqual(self.session.model_call(lambda: 123), 123)
        badge.ink.open.assert_not_called()
        self.assertTrue(self.session.model_call(lambda: started.wait(2)))
        self.allow.set()
        badge.close()
        badge.ink._send.assert_not_called()

    @patch("skyfall.session.bundled_helpers", return_value=False)
    @patch("skyfall.interruption.input_boundary", return_value=(45, 789))
    def test_prepared_source_renderer_overlaps_inference_and_skips_fast_results(self, *_):
        from skyfall.annotations import TaskBadge
        badge = self.session.task_badge = TaskBadge(None)
        started, shown, hidden = Event(), Event(), Event()
        badge.ink = Mock()
        badge.ink.open.side_effect = lambda: (started.set(), self.allow.wait(3))
        badge.ink._send.side_effect = lambda line: (hidden if line == "dismiss" else shown).set()
        badge.prepare()
        badge.prepare()
        self.assertTrue(started.wait(2))
        badge.ink.open.assert_called_once()
        self.assertEqual(self.session.model_call(lambda: 123), 123)
        badge.ink._send.assert_not_called()
        self.allow.set()
        self.assertTrue(self.session.model_call(lambda: shown.wait(2)))
        self.assertTrue(hidden.wait(2))
        self.assertEqual([c.args[0] for c in badge.ink._send.call_args_list],
                         ["task 45 1 1 thinking 789", "dismiss"])

    def test_late_reply_cannot_replace_a_new_preview_or_overlap_a_model(self):
        client = self.client
        original = client.call
        def pause(endpoint, body=None):
            value = original(endpoint, body)
            if endpoint == "generate" and "target" in body.get("format", {}).get("properties", {}):
                self.stop.set()
                self.allow.wait(3)
            return value
        client.call = pause
        with patch("skyfall.session.panel_client", return_value=nullcontext(client)):
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                self.session.preview("a neighboring tab", True, cancelled=self.stop)
            self.assertTrue(self.session.models.busy)
            self.assertEqual(self.session.model_phase[0], "Thinking locally")
            self.assertIsNone(self.session.pending)
            self.assertEqual(len(client.running), 1)
            with self.assertRaisesRegex(ProbeError, "probe_busy"):
                with probe_lock(self.session.run.directory.parent):
                    self.fail("lost exclusivity")
            self.stop.clear()
            calls = len(client.calls)
            with self.assertRaisesRegex(ProbeError, "model_draining"):
                self.session.preview("a neighboring tab", True, cancelled=self.stop)
            self.assertEqual(len(client.calls), calls)
            self.session.preview("tab 4", False)
            ticket = self.session.pending
            self.assertIsNotNone(ticket)
            self.allow.set()
            self.session.models.join()
            self.assertIsNone(self.session.model_phase)
            self.assertIs(self.session.pending, ticket)
            self.assertFalse(client.running)
            self.assertEqual(self.session.backend.read().active, 1)
            self.assertEqual(sum(e == "generate" and b["keep_alive"] == 0 for e, b in client.calls), 1)
            client.call = original
            result = self.session.preview("a neighboring tab", True, cancelled=self.stop)
            self.assertEqual(result["target"], 2)
            self.session.release_model()
            self.assertFalse(client.running)

    def test_cancel_during_cold_probe_unloads_without_submitting_task_or_next_model(self):
        original = self.client.call
        def load(endpoint, body=None):
            reply = original(endpoint, body)
            if endpoint == "generate" and body["keep_alive"]:
                self.stop.set()
                self.allow.wait(3)
            return reply
        self.client.call = load
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.client)):
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                self.session.preview("choose a neighboring tab", True, cancelled=self.stop)
            self.assertTrue(self.session.models.busy)
            self.assertEqual(self.session.model_phase[0], "Loading and checking local AI")
            self.allow.set()
            self.session.release_model()
            self.assertIsNone(self.session.model_phase)
        calls = [b for e, b in self.client.calls if e == "generate"]
        self.assertEqual([b["keep_alive"] for b in calls], ["30s", 0])
        self.assertEqual(len({b["model"] for b in calls}), 1)
        self.assertNotIn("neighboring", json.dumps(calls))
        self.assertFalse(self.client.running)

    def test_worker_release_failure_blocks_only_future_model_work(self):
        gate = ModelWait()
        def work():
            self.stop.set()
            self.allow.wait(3)
            return "forbidden late response"
        def check():
            if self.stop.is_set():
                raise ProbeError("control_cancelled")
        close = Mock(side_effect=ProbeError("eviction_failed"))
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            gate.call(work, check, close)
        self.allow.set()
        gate.join()
        close.assert_called_once()
        self.assertTrue(gate.failed.is_set())
        with self.assertRaisesRegex(ProbeError, "eviction_failed"):
            gate.call(self.fail, check=None, release=close)

    def test_tour_checks_input_on_owning_thread_during_model_work(self):
        owner = get_ident()
        started = Event()
        threads = []
        def compute(router):
            threads.append(get_ident())
            started.set()
            self.allow.wait(3)
            return ("resize image",)
        def check():
            self.assertEqual(get_ident(), owner)
            if started.is_set():
                raise ProbeError("tabs_cancelled")
        app = Mock()
        app.find.side_effect = (Match("found", "button"), Match("missing"))
        app.pin.return_value = ("ready", 1)
        self.session.backend, self.session.finding = app, True
        guard = Mock()
        guard.check.side_effect = check
        with patch.object(self.session, "_infer", side_effect=compute):
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.session.walkthrough(parse("circle Print then underline image resizing", 6), guard, ai=True)
            self.assertTrue(self.session.models.busy)
            self.allow.set()
            self.session.models.join()
        self.assertNotEqual(threads, [owner])
        app.clear.assert_called_once()
        app.show_step.assert_not_called()
        self.assertIsNone(self.session.pending)

    def test_expired_or_cancelled_request_never_starts(self):
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            self.session.model_call(self.fail, self.stop)
        self.assertIsNone(self.session.models.thread)
        with DispatchGuard(None, self.stop) as guard, self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.session.model_call(self.fail, check=guard.check)

    def test_result_ready_during_takeover_still_requires_approval_from_waiter(self):
        checking = Event()
        def compute():
            checking.set()
            return 42
        def check():
            if checking.is_set():
                raise ProbeError("control_budget")
        release = Mock()
        gate = ModelWait()
        with self.assertRaisesRegex(ProbeError, "control_budget"):
            gate.call(compute, check, release)
        gate.join()
        release.assert_called_once()

    def test_exception_after_model_use_returns_to_caller_without_leaking_lock(self):
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.client)):
            with self.assertRaisesRegex(ProbeError, "invalid_decision"):
                self.session.model_call(lambda: self.session._infer(
                    lambda router: router.labels("synthetic", 1)), self.stop)
        self.assertFalse(self.client.running)
        self.assertFalse(self.session.models.busy)
        with probe_lock(self.session.run.directory.parent):
            pass

    def test_real_http_wait_is_interrupted_before_headers_and_mid_body(self):
        for prefix in (b"", b"HTTP/1.1 200 OK\r\nContent-Length: 128\r\nConnection: close\r\n\r\n{"):
            local, remote = socket.socketpair()
            with self.subTest(prefix=prefix), local, remote:
                local.settimeout(3)
                remote.settimeout(3)
                sent, closed = Event(), Event()
                def peer():
                    with remote.makefile("rb") as handle:
                        handle.readline()
                        headers = http.client.parse_headers(handle)
                        handle.read(int(headers["Content-Length"]))
                        if prefix:
                            remote.sendall(prefix)
                        sent.set()
                        if handle.read(1) == b"":
                            closed.set()
                observer = Thread(target=peer)
                observer.start()
                def check():
                    if sent.is_set():
                        raise ProbeError("control_cancelled")
                client = Ollama(self.config["ollama"])
                gate = ModelWait()
                release = Event()
                with patch.object(http.client.HTTPConnection, "connect", lambda conn: setattr(conn, "sock", local)):
                    with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                        gate.call(lambda: generate(client, {"prompt": "example", "keep_alive": "30s"}),
                                  check, release.set)
                    self.assertTrue(release.wait(1))
                    self.assertTrue(closed.wait(1))
                    gate.join()
                observer.join(1)
                self.assertFalse(observer.is_alive())

    def test_interruptible_reader_accepts_http_framing_and_rejects_truncated_json_reply(self):
        for framing, payload, valid in (
            (b"Content-Length: 13", b'{"done":true}', True),
            (b"Transfer-Encoding: chunked", b'8\r\n{"done":\r\n5\r\ntrue}\r\n0\r\n\r\n', True),
            (b"Content-Length: 14", b'{"done":true}', False),
        ):
            local, remote = socket.socketpair()
            with self.subTest(framing=framing), local, remote, ModelStop():
                local.settimeout(2)
                remote.sendall(b"HTTP/1.1 200 OK\r\nConnection: close\r\n" + framing + b"\r\n\r\n" + payload)
                remote.shutdown(socket.SHUT_WR)
                client = Ollama(self.config["ollama"])
                with patch.object(http.client.HTTPConnection, "connect", lambda conn: setattr(conn, "sock", local)):
                    if valid:
                        self.assertEqual(generate(client, {"keep_alive": "30s"}), {"done": True})
                    else:
                        with self.assertRaisesRegex(ProbeError, "bad_reply"):
                            generate(client, {"keep_alive": "30s"})

    def test_pre_cancelled_transport_never_opens_a_connection(self):
        with ModelStop() as signal, patch.object(http.client.HTTPConnection, "connect") as connect:
            signal.stop()
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                generate(Ollama(self.config["ollama"]), {"keep_alive": "30s"})
            connect.assert_not_called()

    def test_close_joins_worker_before_releasing_owned_resources(self):
        free, finished = Event(), Event()
        def slow():
            self.stop.set()
            self.allow.wait(3)
        self.session.inference.callback(free.set)
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            self.session.model_call(slow, self.stop)
        def finish():
            self.session.close()
            finished.set()
        closer = Thread(target=finish)
        closer.start()
        self.assertFalse(finished.wait(.03))
        self.allow.set()
        closer.join(1)
        self.assertTrue(finished.is_set() and free.is_set())
        self.assertFalse(self.session.models.busy)
