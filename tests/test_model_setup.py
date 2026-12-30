"""Windows model setup against an in-memory Ollama and disposable diagnostic roots."""
from contextlib import ExitStack, nullcontext
from copy import deepcopy
from dataclasses import replace
import http.client
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from skyfall import model_download, model_setup as setup
from skyfall.config import load_config
from skyfall.model_download import pull_model as stream_pull
from skyfall.ollama import ModelStop, ProbeError
from skyfall.probe import MIB, synthetic_roi
from tests.test_probes import CONFIG, FakeOllama


ROUTER = "reflex_router"
VISION = "roi_grounder"
PLANNER = "planner_critic"


class ModelSetupTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.config = load_config(CONFIG)
        self.client = FakeOllama(self.config)
        self.first, self.second = self.config["roles"][ROUTER]["candidates"][:2]
        self.client.tags.clear()
        self.stop, self.updates = ModelStop(), []
        # Keep the real workspace lock and lifecycle, but never reserve a host model
        # slot, inspect Git, query disk hardware, start a process or contact a service.
        self.slot = stack.enter_context(patch("skyfall.ollama._model_slot", side_effect=nullcontext))
        stack.enter_context(patch("skyfall.audit.redacted_diff", return_value="Fixture"))
        self.disk = stack.enter_context(patch.object(setup, "free_disk", return_value=100 * 1024**3))
        self.private = stack.enter_context(patch.object(setup, "panel_client", return_value=nullcontext(self.client)))
        self.direct = stack.enter_context(patch.object(setup, "Ollama", return_value=self.client))
        self.pull = stack.enter_context(patch.object(model_download, "pull_model", side_effect=self.install))

    def install(self, client, tag, progress):
        self.assertIs(client, self.client)
        self.assertFalse(client.running)
        progress(12, 100)
        client.tags.add(tag)

    def inspect(self, role=ROUTER, *, download=None, config=None):
        settings = self.config if config is None else config
        before = deepcopy(settings)
        runs = self.root / "runs"
        previous = set(runs.glob("*/run.jsonl"))
        report = setup.check_role(settings, role, self.root, self.stop,
                                  lambda kind, value: self.updates.append((kind, value)), download=download)
        self.assertEqual(settings, before)
        log, = set(runs.glob("*/run.jsonl")) - previous
        self.events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.packet = (log.parent / "critic_packet.md").read_text(encoding="utf-8")
        self.assertFalse((self.root / "critic_packet.md").exists())
        self.assertEqual(self.events[-1]["event"], "summary")
        self.assertEqual(self.events[-1]["status"], "complete" if report.status == "ok" else report.status)
        if report.status != "ok":
            self.assertFalse(any(self.events[-1]["selected_model"].values()))
            self.assertIsNone(report.fastest)
        return report

    def generations(self):
        return [body for endpoint, body in self.client.calls if endpoint == "generate"]

    def test_missing_role_never_pulls_implicitly_even_with_auto_pull(self):
        self.config["ollama"]["auto_pull"] = True
        result = self.inspect()
        self.assertEqual(result.status, "missing")
        self.assertEqual(result.offer.tag, self.first)
        self.assertEqual(result.offer.role, ROUTER)
        self.assertEqual(result.offer.url, self.config["ollama"]["url"])
        self.assertEqual(result.offer.candidates, tuple(self.config["roles"][ROUTER]["candidates"]))
        self.private.assert_called_once()
        self.direct.assert_not_called()
        self.pull.assert_not_called()
        self.disk.assert_not_called()
        self.assertEqual({op for op, _ in self.client.calls}, {"ps", "tags"})
        self.assertFalse(self.updates)

    def test_explicit_pull_is_one_tag_one_role_and_rechecks_local_install(self):
        offer = self.inspect(VISION).offer
        result = self.inspect(VISION, download=offer)
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.fastest, offer.tag)
        self.pull.assert_called_once()
        self.assertEqual(self.pull.call_args.args[:2], (self.client, offer.tag))
        self.assertEqual(self.updates, [("downloading", offer.tag), ("progress", (12, 100)),
                                       ("testing", offer.tag)])
        self.assertEqual(self.events[0], {"event": "pull", "role": VISION, "status": "ok"})
        self.assertEqual({row["role"] for row in self.events[:-1]}, {VISION})
        self.assertEqual(self.events[-1]["selected_model"], {ROUTER: None, VISION: offer.tag, PLANNER: None})
        self.assertEqual([body.get("images") for body in self.generations()],
                         [[synthetic_roi()], [synthetic_roi()], None])
        self.assertTrue(result.rows[0]["evicted"])
        self.assertFalse(self.client.running)
        self.assertNotIn(offer.tag, self.packet)
        # Reusing the old offer once the model is installed cannot update it.
        self.assertEqual(self.inspect(VISION, download=offer).status, "setup_changed")
        self.pull.assert_called_once()

    def test_no_offer_for_planner_disabled_oversize_unknown_or_unfit(self):
        self.config["roles"][PLANNER].update(allow_pull=True, candidates=[self.first])
        self.assertIsNone(self.inspect(PLANNER).offer)
        for changes in ({"allow_pull": False}, {"candidates": ["example:local"]},
                        {"candidates": ["gemma4:e4b", self.second]}):
            with self.subTest(changes=changes), patch.dict(self.config["roles"][ROUTER], changes):
                self.assertIsNone(self.inspect().offer)
        self.config["hardware"]["vram_mib"] = 3072
        self.assertIsNone(self.inspect().offer)
        self.pull.assert_not_called()

    def test_no_download_offer_without_a_live_vram_budget(self):
        required = int(setup.SIZES[self.first] * 10**9)
        reserve = self.config["hardware"]["vram_reserve_mib"] * MIB
        for read, status in ((None, "vram_unavailable"), (lambda: None, "vram_unavailable"),
                             (lambda: required + reserve - 1, "vram_budget")):
            with self.subTest(status=status), patch.object(self.client, "memory_source", return_value=nullcontext(read)):
                result = self.inspect()
                self.assertEqual(result.status, status)
                self.assertIsNone(result.offer)
        self.assertFalse(self.generations())
        self.pull.assert_not_called()

    def test_vram_drop_invalidates_a_previously_available_download(self):
        offer = self.inspect().offer
        self.assertIsNotNone(offer)
        self.client.free_vram = int(setup.SIZES[offer.tag] * 10**9)
        result = self.inspect(download=offer)
        self.assertEqual(result.status, "vram_budget")
        self.assertIsNone(result.offer)
        self.assertFalse(self.updates)
        self.disk.assert_not_called()
        self.pull.assert_not_called()

    def test_download_rechecks_endpoint_candidate_order_role_and_existing_tags(self):
        offer = self.inspect().offer
        self.assertEqual(self.inspect(download=True).status, "setup_changed")
        self.assertEqual(self.inspect(download=replace(offer, tag=self.second)).status, "setup_changed")
        self.assertEqual(self.inspect(VISION, download=offer).status, "setup_changed")
        with patch.dict(self.config["ollama"], url="http://127.0.0.1:11435"):
            self.assertEqual(self.inspect(download=offer).status, "setup_changed")
        with patch.dict(self.config["roles"][ROUTER], candidates=[self.first]):
            self.assertEqual(self.inspect(download=offer).status, "setup_changed")
        with patch.dict(self.config["roles"][ROUTER], allow_pull=False):
            self.assertEqual(self.inspect(download=offer).status, "setup_changed")
        self.client.tags.add(self.second)
        self.assertEqual(self.inspect(download=offer).status, "setup_changed")
        self.pull.assert_not_called()
        self.assertFalse(self.generations())

    def test_disk_and_residency_rechecked_before_pull(self):
        offer = self.inspect().offer
        self.disk.side_effect = ProbeError("disk_unknown")
        self.assertEqual(self.inspect(download=offer).status, "disk_unknown")
        self.disk.side_effect = None
        self.disk.return_value = int(setup.SIZES[offer.tag] * 10**9)
        self.assertEqual(self.inspect(download=offer).status, "disk_budget")

        def busy_during_disk_check():
            self.client.running["other"] = {"name": "other"}
            return 100 * 1024**3

        self.disk.side_effect = busy_during_disk_check
        self.assertEqual(self.inspect(download=offer).status, "daemon_busy")
        self.assertEqual(self.inspect().status, "daemon_busy")
        self.assertIn("other", self.client.running)
        self.pull.assert_not_called()
        self.assertFalse(self.generations())

    def test_new_install_during_preflight_voids_offer(self):
        offer = self.inspect().offer

        def installed_during_disk_check():
            self.client.tags.add(self.second)
            return 100 * 1024**3

        self.disk.side_effect = installed_during_disk_check
        self.assertEqual(self.inspect(download=offer).status, "setup_changed")
        self.pull.assert_not_called()
        self.assertFalse(self.generations())

    def test_stream_stops_when_disk_no_longer_covers_layer_plus_reserve(self):
        offer = self.inspect().offer
        self.disk.side_effect = [100 * 1024**3, setup._RESERVE + 87]
        # Use the real pull parser so it must preserve the progress callback's error.
        self.pull.side_effect = stream_pull
        local, peer = socket.socketpair()
        with local, peer, patch.object(http.client.HTTPConnection, "connect",
                                       lambda conn: setattr(conn, "sock", local)):
            body = b'{"status":"pulling","completed":12,"total":100}\n{"status":"success"}\n'
            peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            self.assertEqual(self.inspect(download=offer).status, "disk_budget")
            self.assertEqual(local.fileno(), -1)
        self.assertEqual(self.events[0], {"event": "pull", "role": ROUTER, "status": "disk_budget"})
        self.assertEqual(self.updates, [("downloading", offer.tag)])
        self.assertFalse(self.generations())

    def test_pull_failure_absent_or_remote_manifest_blocks_generation(self):
        offer = self.inspect().offer
        self.pull.side_effect = ProbeError("pull_failed")
        self.assertEqual(self.inspect(download=offer).status, "pull_failed")
        self.pull.side_effect = None
        self.assertEqual(self.inspect(download=offer).status, "pull_failed")
        original = self.client.models

        def remote(endpoint):
            models = original(endpoint)
            if endpoint == "tags" and offer.tag in models:
                models[offer.tag]["remote_model"] = "fixture:remote"
            return models

        self.pull.side_effect = self.install
        with patch.object(self.client, "models", side_effect=remote):
            self.assertEqual(self.inspect(download=offer).status, "pull_failed")
        self.assertNotIn("fixture:remote", str(self.events))
        self.assertFalse(self.generations())

    def test_probe_metrics_ranked_default_vs_fastest_and_serial_release(self):
        self.config["ollama"]["windows_private_diagnostics"] = False
        self.client.tags.update((self.first, self.second))
        # The first ranked candidate passes, while the second runs faster.
        with patch("skyfall.probe.time.perf_counter_ns", side_effect=[
                ms * 1_000_000 for ms in (0, 50, 50, 80, 80, 124, 124, 135)]):
            report = self.inspect()
        self.assertEqual(report.status, "ok")
        self.assertEqual(report.fastest, self.second)
        self.assertEqual(self.events[-1]["selected_model"][ROUTER], self.first)
        self.assertEqual([r["selected_model"] for r in report.rows], [self.first, None])
        self.assertEqual([r["cold_ms"] for r in report.rows], [50, 44])
        self.assertEqual([r["probe_ms"] for r in report.rows], [30, 11])
        for row in report.rows:
            self.assertEqual(row["load_ms"], 1.5)
            self.assertIs(row["vram_spill"], False)
            self.assertTrue(row["evicted"] and row["schema_ok"])
            self.assertGreaterEqual(row["eviction_ms"], 0)
        policy = self.config["roles"][ROUTER]
        self.assertEqual([(r["model"], r["keep_alive"]) for r in self.generations()],
                         [(t, k) for t in (self.first, self.second)
                          for k in (policy["keep_alive"], policy["keep_alive"], 0)])
        self.assertTrue(all(r["options"]["num_ctx"] == policy["num_ctx"]
                            for r in self.generations() if r["keep_alive"]))
        self.assertFalse(self.client.running)
        self.direct.assert_called_once()
        self.private.assert_not_called()

    def test_rejected_probes_release_and_do_not_trigger_pulls(self):
        self.client.tags.update((self.first, self.second))
        self.client.bad_json.add(self.first)
        self.client.spill.add(self.second)
        report = self.inspect()
        self.assertEqual(report.status, "no_match")
        self.assertIsNone(report.offer)
        self.assertEqual([r["status"] for r in report.rows], ["schema_failed", "spill"])
        self.assertTrue(all(row["evicted"] for row in report.rows))
        self.assertTrue(report.rows[1]["vram_spill"])
        self.assertFalse(self.client.running)
        self.pull.assert_not_called()

    def test_fallback_only_after_eviction_and_no_duplicate_download(self):
        self.client.tags.update((self.first, self.second))
        self.client.bad_json.add(self.first)
        report = self.inspect()
        self.assertEqual(report.status, "ok")
        self.assertEqual(report.fastest, self.second)
        self.assertEqual([r["status"] for r in report.rows], ["schema_failed", "ok"])
        self.assertEqual(self.events[-1]["selected_model"][ROUTER], self.second)
        self.assertEqual([r["model"] for r in self.generations() if r["keep_alive"] == 0],
                         [self.first, self.second])
        self.assertFalse(self.client.running)
        self.pull.assert_not_called()

    def test_low_live_vram_or_missing_capability_never_loads(self):
        self.client.tags.add(self.first)
        self.client.free_vram = 3100 * MIB
        report = self.inspect()
        self.assertEqual(report.status, "no_match")
        self.assertEqual(report.rows[0]["status"], "vram_budget")
        self.assertEqual(report.rows[0]["free_before_bytes"], self.client.free_vram)
        self.client.vision = False
        report = self.inspect(VISION)
        self.assertEqual(report.status, "no_match")
        self.assertEqual(report.rows[0]["status"], "missing_vision")
        self.assertFalse(self.generations())
        self.pull.assert_not_called()

    def test_explicit_planner_diagnostic_stays_on_cpu(self):
        policy = self.config["roles"][PLANNER]
        self.client.tags.add(policy["candidates"][0])
        report = self.inspect(PLANNER)
        self.assertEqual(report.status, "ok")
        self.assertEqual(report.rows[0]["vram_bytes"], 0)
        self.assertTrue(report.rows[0]["evicted"])
        loads = [r for r in self.generations() if r["keep_alive"]]
        self.assertEqual(len(loads), 2)
        for request in loads:
            self.assertEqual(request["options"]["num_gpu"], 0)
            self.assertEqual(request["options"]["num_ctx"], policy["num_ctx"])
        self.assertFalse(self.client.running)
        self.pull.assert_not_called()

    def test_cancel_before_admission_or_during_pull(self):
        offer = self.inspect().offer
        self.client.calls.clear()
        self.stop.stop()
        self.assertEqual(self.inspect(download=offer).status, "control_cancelled")
        self.assertFalse(self.client.calls)
        self.pull.assert_not_called()
        self.stop = ModelStop()
        self.pull.side_effect = lambda *_: self.stop.stop()
        self.assertEqual(self.inspect(download=offer).status, "control_cancelled")
        self.assertEqual(self.events[0], {"event": "pull", "role": ROUTER, "status": "control_cancelled"})
        self.pull.assert_called_once()
        self.assertFalse(self.generations())

    def test_stop_after_load_evicts_before_return_and_skips_fallback(self):
        self.client.tags.update((self.first, self.second))
        original = self.client.call

        def cancel(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "generate" and body["keep_alive"]:
                self.stop.stop()
            return result

        with patch.object(self.client, "call", side_effect=cancel):
            report = self.inspect()
        self.assertEqual(report.status, "control_cancelled")
        self.assertEqual([r["model"] for r in self.generations()], [self.first, self.first])
        self.assertEqual(self.generations()[-1]["keep_alive"], 0)
        self.assertTrue(self.events[0]["evicted"])
        self.assertFalse(self.client.running)

    def test_stuck_release_aborts_without_second_load(self):
        self.client.tags.update((self.first, self.second))
        self.client.settings = dict(self.client.settings, eviction_timeout_s=.01)
        self.client.stuck = True
        self.assertEqual(self.inspect().status, "eviction_failed")
        self.assertEqual(set(self.client.running), {self.first})
        self.assertIs(self.events[0]["evicted"], False)
        self.assertEqual({r["model"] for r in self.generations()}, {self.first})

    def test_invalid_or_busy_configuration_stops_before_service_access(self):
        self.assertEqual(self.inspect("other").status, "invalid_role")
        with patch.dict(self.config["ollama"], url="http://remote.invalid:11434"):
            self.assertEqual(self.inspect().status, "unavailable")
        self.slot.side_effect = ProbeError("probe_busy")
        self.assertEqual(self.inspect().status, "probe_busy")
        self.assertFalse(self.client.calls)
        self.pull.assert_not_called()
