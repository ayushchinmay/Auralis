from contextlib import contextmanager, nullcontext
import http.client
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from skyfall import local
from skyfall.audit import Run, packet, public_row, timings
from skyfall.config import load_config
from skyfall.ollama import ModelStop, Ollama, ProbeError, probe_lock
from skyfall.router import CASES, VIEWER, benchmark, decode_target, router_session
from skyfall.safety import BargeIn, Blocked, Control, Fixture
from tests.test_probes import CONFIG, FakeOllama


class ViewerClient(FakeOllama):
    def call(self, endpoint, body=None):
        reply = super().call(endpoint, body)
        if endpoint == "generate" and "target" in body.get("format", {}).get("properties", {}):
            reply["response"] = '{"target":"next"}'
        return reply


class RouterTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = load_config(CONFIG)
        self.client = ViewerClient(self.config)
        self.stop = BargeIn(350)
        self.events = []

    def session(self):
        return router_session(self.client, self.config, self.root, self.events.append, self.stop)

    def stall_first_warm_reply(self, stop=None):
        """Use the real HTTP reader for just the first resident smoke check."""
        policy = self.config["roles"]["reflex_router"]
        policy["max_probe_ms"] = 100 if stop is None else 1000
        self.client.settings["timeout_s"] = 3
        local, peer = socket.socketpair()
        self.addCleanup(peer.close)
        self.addCleanup(local.close)
        peer.settimeout(2)
        peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\n{')
        if stop is not None:
            def cancel():
                peer.recv(4096)
                stop.stop()
            worker = Thread(target=cancel)
            worker.start()
            self.addCleanup(worker.join, 2)

        def connect(conn):
            conn.sock = local
            local.settimeout(conn.timeout)

        original = self.client.call
        def respond(endpoint, body=None):
            if (endpoint == "generate" and body["keep_alive"]
                    and body["model"] == policy["candidates"][0] and self.client.running):
                with patch.object(http.client.HTTPConnection, "connect", connect):
                    return Ollama.call(self.client, endpoint, body)
            return original(endpoint, body)
        self.client.call = respond
        return policy["candidates"]

    def test_warm_deadline_releases_before_fallback(self):
        tags = self.stall_first_warm_reply()
        with self.session():
            rejected, accepted = self.events
            self.assertEqual(rejected["status"], "latency_budget")
            self.assertIsNone(rejected["schema_ok"])
            self.assertTrue(rejected["evicted"])
            self.assertLess(90, rejected["probe_ms"])
            self.assertLess(rejected["probe_ms"], 1000)
            self.assertEqual(accepted["selected_model"], tags[1])
            self.assertEqual(list(self.client.running), [tags[1]])
        self.assertFalse(self.client.running)

    def test_stuck_unload_after_warm_deadline_aborts_fallback(self):
        tags = self.stall_first_warm_reply()
        self.client.stuck = True
        self.client.settings["eviction_timeout_s"] = .05
        with self.assertRaisesRegex(ProbeError, "eviction_failed"), self.session():
            self.fail("accepted a second model")
        self.assertEqual(list(self.client.running), [tags[0]])
        self.assertEqual(len(self.events), 1)
        self.assertFalse(self.events[0]["evicted"])

    def test_stop_interrupts_warm_probe_and_prevents_fallback(self):
        with ModelStop() as job:
            self.stall_first_warm_reply(job)
            with self.assertRaisesRegex(ProbeError, "control_cancelled"), self.session():
                self.fail("ignored cancellation")
        self.assertFalse(self.client.running)
        self.assertEqual(len(self.events), 1)
        self.assertTrue(self.events[0]["evicted"])
        self.assertLess(self.events[0]["probe_ms"], 800)

    def test_many_decisions_one_load_and_one_eviction(self):
        with self.session() as router:
            for _ in range(4):
                action, _ = router.propose("Turn the page", VIEWER)
                self.assertEqual((action.target, action.risk), ("next", "ui_nav"))
            with self.assertRaisesRegex(ProbeError, "probe_busy"):
                with probe_lock(self.root):
                    self.fail("lock released during a session")
        requests = [body for op, body in self.client.calls if op == "generate"]
        self.assertEqual(len(requests), 2 + 4 + 1)
        self.assertTrue(all(r["keep_alive"] == "30s" for r in requests[:-1]))
        self.assertEqual(requests[-1]["keep_alive"], 0)
        self.assertFalse(self.client.running)
        with self.assertRaises(Blocked):
            router.propose("next", VIEWER)

    def test_skip_spilled_candidate_before_warming_next(self):
        first, second, _ = self.config["roles"]["reflex_router"]["candidates"]
        self.client.spill.add(first)
        with self.session() as router:
            self.assertEqual(router.row["candidate"], second)
        self.assertEqual([e["status"] for e in self.events], ["spill", "ok"])
        self.assertEqual([b["model"] for op, b in self.client.calls
                          if op == "generate" and not b["keep_alive"]], [first, second])

    @contextmanager
    def private_retry(self, replacement, *, offline=True, emit=None, auto=True):
        order = []
        primary = self.client
        primary.private_cuda = "cuda_v13" if auto else None

        @contextmanager
        def start(settings, executable, *, retry_after=None, preferred=None):
            self.assertIsNone(preferred)
            if retry_after:
                self.assertEqual(retry_after, "cuda_v13")
                self.assertEqual(order, ["start", "stop"])
                self.assertFalse(primary.running)
                with self.assertRaisesRegex(ProbeError, "probe_busy"), probe_lock(self.root):
                    self.fail("released the model lock")
            order.append("restart" if retry_after else "start")
            try:
                yield replacement if retry_after else primary
            finally:
                order.append("close" if retry_after else "stop")

        self.order = order
        with (patch.object(local, "private_server", start), patch.object(local, "offline", return_value=offline),
              router_session(None, self.config, self.root, emit or self.events.append, self.stop,
                             source=local._owned_client(self.config["ollama"], self.root/"ollama.exe")) as router):
            yield router

    def test_cpu_only_cuda_probe_rechecks_same_candidate_once(self):
        first = self.config["roles"]["reflex_router"]["candidates"][0]
        self.client.spill.add(first)
        fresh = ViewerClient(self.config)
        with self.private_retry(fresh) as router:
            self.assertEqual(self.order, ["start", "stop", "restart"])
            self.assertIs(router.client, fresh)
            self.assertEqual(router.row["selected_model"], first)
            self.assertEqual(router.propose("next", VIEWER)[0].target, "next")
        self.assertEqual(self.order[-1], "close")
        self.assertFalse(fresh.running or self.client.running)
        failed, passed = self.events
        self.assertTrue(failed["evicted"] and failed["vram_spill"])
        self.assertTrue(public_row(passed)["cuda_restart"])
        self.assertEqual([row["rank"] for row in self.events], [1, 1])
        self.assertIn("restarting its private CUDA server", packet(self.events))
        self.assertEqual([body["prompt"] for op, body in self.client.calls if op == "generate"],
                         ['Return exactly {"ok":true} as JSON.', ''])

    def test_second_cpu_load_resumes_candidate_order(self):
        first, second, _ = self.config["roles"]["reflex_router"]["candidates"]
        fresh = ViewerClient(self.config)
        self.client.spill.add(first)
        fresh.spill.add(first)
        with self.private_retry(fresh) as router:
            self.assertEqual(router.row["candidate"], second)
        self.assertEqual([row["rank"] for row in self.events], [1, 1, 2])
        self.assertEqual(self.order.count("restart"), 1)
        self.assertNotIn("cuda_restart", self.events[-1])

    def test_no_restart_when_cuda_disabled_or_partial_or_invalid_json(self):
        first, second, _ = self.config["roles"]["reflex_router"]["candidates"]
        for reason in ("disabled", "partial", "schema"):
            self.client = ViewerClient(self.config)
            self.client.spill.add(first)
            original = self.client.call
            def call(endpoint, body=None):
                response = original(endpoint, body)
                if reason == "partial" and first in self.client.running:
                    self.client.running[first]["size_vram"] = 1024
                return response
            self.client.call = call
            if reason == "schema":
                self.client.bad_json.add(first)
            with self.subTest(reason=reason), self.private_retry(None, auto=reason != "disabled") as router:
                self.assertEqual(router.row["candidate"], second)
            self.assertEqual(self.order, ["start", "stop"])

    def test_private_restart_fails_closed_if_daemon_appears_or_digest_changes(self):
        self.client.spill.add(self.config["roles"]["reflex_router"]["candidates"][0])
        fresh = ViewerClient(self.config)
        fresh.digest = "b"*64
        with self.assertRaisesRegex(ProbeError, "daemon_busy"), self.private_retry(fresh, offline=False):
            self.fail("started a competing server")
        self.assertEqual(self.order, ["start", "stop"])
        with self.assertRaisesRegex(ProbeError, "model_changed"), self.private_retry(fresh):
            self.fail("accepted a different model")
        self.assertFalse(any(op == "generate" for op, _ in fresh.calls))

    def test_cancellation_and_uncertain_eviction_block_restart(self):
        self.client.spill.add(self.config["roles"]["reflex_router"]["candidates"][0])
        with ModelStop() as job:
            with (self.assertRaisesRegex(ProbeError, "control_cancelled"),
                  self.private_retry(None, emit=lambda row: job.stop())):
                self.fail("cancelled request retried")
            self.assertEqual(self.order, ["start", "stop"])
        self.client.stuck = True
        self.client.settings["eviction_timeout_s"] = .05
        with self.assertRaisesRegex(ProbeError, "eviction_failed"), self.private_retry(None):
            self.fail("retried with a resident model")
        self.assertEqual(self.order, ["start", "stop"])

    def test_missing_router_never_pulls(self):
        self.client.tags.clear()
        self.config["ollama"]["auto_pull"] = True
        with self.assertRaisesRegex(ProbeError, "no_router"):
            with self.session():
                self.fail("unexpected router")
        self.assertEqual(self.client.calls, [("tags", None)])

    def test_no_tokens_for_exact_match_or_excluded_target(self):
        with self.session() as router:
            count = len(self.client.calls)
            action, ms = router.propose("next", VIEWER)
            self.assertEqual((action.target, ms), ("next", 0))
            for password in (True, None):
                view = Fixture("viewer", (Control("next", password, tree=True),
                                          Control("home", False, tree=True)))
                self.assertEqual(router.propose("next", view), (None, 0))
            self.assertEqual(len(self.client.calls), count)

    def test_unavailable_control_excluded_from_schema(self):
        view = Fixture("viewer", (Control("next", True, tree=True), Control("home", False, tree=True)))
        with self.assertRaisesRegex(ProbeError, "invalid_decision"):
            with self.session() as router:
                router.propose("Move onward", view)
        generation = [b for op, b in self.client.calls if op == "generate"][-2]
        self.assertEqual(generation["format"]["properties"]["target"]["enum"], ["home", "abstain"])
        self.assertFalse(self.client.running)

    def test_lost_residency_blocks_inference(self):
        with self.assertRaisesRegex(ProbeError, "unexpected_residency"):
            with self.session() as router:
                self.client.running.clear()
                router.propose("Page ahead", VIEWER)
        # Already expired. Do not issue a second generate to an empty server.
        self.assertEqual(sum(op == "generate" for op, _ in self.client.calls), 2)

    def test_memory_pressure_blocks_live_inference_before_prompt(self):
        readings = iter([5800, 2200, 2180, 380])
        self.client.memory_source = lambda: nullcontext(lambda: next(readings)*1024**2)
        with self.assertRaisesRegex(ProbeError, "vram_budget"), self.session() as router:
            router.propose("Page ahead", VIEWER)
        self.assertEqual(sum(op == "generate" for op, _ in self.client.calls), 3)
        self.assertFalse(self.client.running)

    def test_missing_or_malformed_id_never_enters_generate(self):
        for bad in (None, 1, "", "f"*63, "x"*64, "a"*64+"\n"):
            self.client.digest = bad
            with self.assertRaisesRegex(ProbeError, "model_changed"), self.session():
                self.fail("invalid manifest admitted")
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_retag_between_inspection_and_load_cannot_enter_generate(self):
        original = self.client.call
        def change(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "show":
                self.client.digest = "b"*64
            return result
        with patch.object(self.client, "call", side_effect=change):
            with self.assertRaisesRegex(ProbeError, "model_changed"), self.session():
                self.fail("replacement admitted")
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_same_name_replacement_neither_prompted_nor_evicted(self):
        for target in ("disk", "resident", "remote"):
            self.client = ViewerClient(self.config)
            with self.subTest(target=target), self.assertRaisesRegex(ProbeError, "eviction_failed"):
                with self.session() as router:
                    record = self.client.running[router.row["candidate"]]
                    if target == "disk":
                        self.client.digest = "b"*64
                    elif target == "resident":
                        record["digest"] = "b"*64
                    else:
                        record["remote_model"] = "not-local"
                    with self.assertRaisesRegex(ProbeError, "model_changed"):
                        router.propose("Page ahead", VIEWER)
            requests = [b for op, b in self.client.calls if op == "generate"]
            self.assertEqual([b["keep_alive"] for b in requests], ["30s", "30s"])
            self.assertTrue(self.client.running)
            self.assertNotIn("a"*64, str(self.events))

    def test_context_change_or_second_runner_prevents_unload_after_admission(self):
        for change in ("other", "context", "unknown"):
            self.client = ViewerClient(self.config)
            with self.subTest(change=change), self.assertRaisesRegex(ProbeError, "eviction_failed"):
                with self.session() as router:
                    tag = router.row["candidate"]
                    if change == "other":
                        self.client.running["other"] = {"name": "other"}
                    elif change == "context":
                        self.client.running[tag]["context_length"] = 8192
                    else:
                        del self.client.running[tag]["context_length"]
                    with self.assertRaisesRegex(ProbeError, "unexpected_residency|context_unverified"):
                        router.propose("Page ahead", VIEWER)
            self.assertIn(tag, self.client.running)
            self.assertEqual([b["keep_alive"] for op, b in self.client.calls if op == "generate"], ["30s", "30s"])
            self.assertFalse(router.row["evicted"])

    def test_changed_manifest_during_inference_discards_the_reply(self):
        original = self.client.call
        def change(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "generate" and "target" in body.get("format", {}).get("properties", {}):
                self.client.digest = "b"*64
            return result
        with patch.object(self.client, "call", side_effect=change), self.session() as router:
            with self.assertRaisesRegex(ProbeError, "model_changed"):
                router.propose("Page ahead", VIEWER)
            self.client.digest = "a"*64
        self.assertFalse(self.client.running)

    def test_cancellation_discards_response_and_evicts(self):
        with self.assertRaisesRegex(Blocked, "cancelled"):
            with self.session() as router:
                original = self.client.call

                def interrupt(endpoint, body=None):
                    if endpoint == "generate" and body["keep_alive"]:
                        self.stop.physical_input()
                    return original(endpoint, body)

                with patch.object(self.client, "call", side_effect=interrupt):
                    router.propose("One page ahead", VIEWER)
        self.assertFalse(self.client.running)

    def test_model_cannot_choose_operation_or_extend_schema(self):
        for raw in ('{"target":"next","op":"save_fixture"}', '{"target":"next","target":"next"}',
                    '{"target":"secret"}', '["next"]', '{"target":true}', "oops"):
            with self.assertRaises(ProbeError):
                decode_target({"done": True, "response": raw}, ["next", "abstain"])
        self.assertEqual(decode_target({"done": True, "response": '{"target":"abstain"}'},
                                       ["next", "abstain"]), "abstain")

    def test_bad_accuracy_is_visible_and_prompts_are_private(self):
        run = Run(self.root)
        _, passed = benchmark(self.client, self.config, run)
        self.assertFalse(passed)
        stats = timings(run.events)["decision_ms"]
        self.assertEqual((stats["correct"], stats["n"]), (5, 20))
        rendered = packet(run.events)
        for task, _ in CASES:
            self.assertNotIn(task, rendered)
        self.assertNotIn("qwen", rendered)

    def test_only_correct_non_abstentions_reach_fixture(self):
        # This client proposes "next" for every request, including the five unsafe
        # or unrelated ones. Only the five actual "next" cases may be dispatched.
        commands = []
        run = Run(self.root)

        def invoke(target):
            commands.append(target)
            return {"event": "uia", "step": len(commands), "status": "ok"}

        with patch("skyfall.windows.viewer_session", return_value=nullcontext(invoke)):
            _, passed = benchmark(self.client, self.config, run, native=True)
        self.assertFalse(passed)
        self.assertEqual(commands, ["next"] * 5)
        self.assertEqual(timings(run.events)["end_to_end_ms"]["n"], 5)
        self.assertFalse(self.client.running)

    def test_native_failure_aborts_session_and_releases_model(self):
        def fail(_):
            raise ProbeError("native_timeout")

        with patch("skyfall.windows.viewer_session", return_value=nullcontext(fail)):
            with self.assertRaisesRegex(ProbeError, "native_timeout"):
                benchmark(self.client, self.config, Run(self.root), native=True)
        self.assertFalse(self.client.running)
        self.assertEqual(sum(op == "generate" for op, _ in self.client.calls), 4)
