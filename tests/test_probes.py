from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skyfall.config import load_config
from skyfall.ollama import Ollama, ProbeError, probe_lock
from skyfall.probe import MIB, ModelFootprints, smoke_ok, sweep

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


class FakeOllama(Ollama):
    read_free_ram = staticmethod(lambda: 32000 * MIB)

    def memory_source(self):
        def read():
            resident = sum(row["size_vram"] for row in self.running.values())
            return max(0, getattr(self, "free_vram", 6144 * MIB) - resident)
        return nullcontext(read)

    def __init__(self, config):
        super().__init__(config["ollama"])
        self.tags = {t for role in config["roles"].values() for t in role["candidates"]}
        self.running = {}
        self.digest = "a" * 64
        self.calls = []
        self.spill = set()
        self.bad_json = set()
        self.stuck = False
        self.vision = True

    def call(self, endpoint, body=None):
        self.calls.append((endpoint, body))
        if endpoint == "tags":
            return {"models": [{"name": t, "size": 3000 * MIB, "digest": self.digest} for t in self.tags]}
        if endpoint == "ps":
            return {"models": list(self.running.values())}
        tag = body["model"]
        if endpoint == "pull":
            self.tags.add(tag)
            return {"status": "success"}
        if endpoint == "show":
            return {"capabilities": ["completion"] + (["vision"] if self.vision else [])}
        if endpoint != "generate":
            raise AssertionError(endpoint)
        if body["keep_alive"] == 0:
            if not self.stuck:
                self.running.clear()
            return {"done": True}
        if self.running and tag not in self.running:
            raise AssertionError("simultaneous residency")
        gpu = body["options"].get("num_gpu") != 0
        size = 3000 * MIB
        self.running[tag] = {"name": tag, "size": size, "digest": self.digest,
                             "size_vram": size if gpu and tag not in self.spill else 0,
                             "context_length": body["options"]["num_ctx"]}
        return {"response": "no" if tag in self.bad_json else '{"ok":true}',
                "done": True, "load_duration": 1_500_000}


class TestProbes(unittest.TestCase):
    def setUp(self):
        self.config = load_config(CONFIG)
        self.client = FakeOllama(self.config)
        self.events = []

    def sweep(self, **kwargs):
        return sweep(self.client, self.config, self.events.append, **kwargs)

    def test_footprint_is_short_lived_and_never_lowers_the_manifest_floor(self):
        memory = ModelFootprints()
        row = dict(role="reflex_router", candidate="local:4b", num_ctx=2048,
                   resident_bytes=4200*MIB, vram_bytes=4200*MIB)
        digest = self.client.digest

        def required(key=digest, disk=3000, **changes):
            return memory.required(self.client, dict(row, **changes), key, disk*MIB) // MIB

        with patch("skyfall.probe.time.monotonic", return_value=50) as clock:
            memory.observe(self.client, row, digest)
            self.assertEqual(required(), 4200)
            self.assertEqual(required(disk=4500), 4500)
            self.assertEqual(required(key="b"*64), 3000)
            self.assertEqual(required(num_ctx=4096), 3000)
            self.assertEqual(required(candidate="small:2b"), 3000)
            self.assertEqual(required(role="roi_grounder"), 3000)
            self.client.private_cuda = "cuda_v12"
            self.assertEqual(required(), 3000)
            self.client.private_cuda = None
            clock.return_value = 649
            memory.observe(self.client, dict(row, resident_bytes=3300*MIB, vram_bytes=3300*MIB), digest)
            self.assertEqual(required(), 4200)
            clock.return_value = 650
            self.assertEqual(required(), 3000)
            memory.observe(self.client, dict(row, vram_bytes=0), digest)
            self.assertEqual(required(), 3000)

    def test_probe_entire_ranking_and_unload_between_roles(self):
        selected = self.sweep()
        roles = self.config["roles"]
        self.assertEqual(selected, {k: v["candidates"][0] for k, v in roles.items()})
        self.assertEqual(len(self.events), sum(len(v["candidates"]) for v in roles.values()))
        requests = [b for e, b in self.client.calls if e == "generate"]
        self.assertEqual(len(requests), len(self.events) * 3)
        for i, event in enumerate(self.events):
            cold, warm, evict = requests[i*3:i*3+3]
            self.assertEqual(cold, warm)
            self.assertEqual(cold["options"]["num_ctx"], event["num_ctx"])
            self.assertEqual(cold["keep_alive"], roles[event["role"]]["keep_alive"])
            self.assertEqual("images" in cold, event["role"] == "roi_grounder")
            self.assertEqual(cold["options"].get("num_gpu") == 0, event["role"] == "planner_critic")
            self.assertEqual(evict["keep_alive"], 0)
            self.assertEqual(event["load_ms"], 1.5)
            self.assertIsNotNone(event["probe_ms"])
            self.assertIs(event["evicted"], True)
            self.assertGreaterEqual(event["eviction_ms"], 0)
        self.assertFalse(self.client.running)

    def test_planner_rechecks_live_ram_before_each_load(self):
        tags = self.config["roles"]["planner_critic"]["candidates"]
        self.client.tags = set(tags)
        samples = iter([10000, 12000, 8500, 8300])
        self.client.read_free_ram = lambda: next(samples) * MIB
        self.assertEqual(self.sweep()["planner_critic"], tags[1])
        first, second = self.events[-2:]
        self.assertEqual(first["status"], "ram_budget")
        self.assertFalse(any(b["model"] == tags[0] for op, b in self.client.calls if op == "generate"))
        self.assertEqual(second["min_free_ram_resident_bytes"], 8300 * MIB)
        self.assertTrue(second["vram_spill"])  # CPU placement is intentional.
        self.assertEqual(second["vram_bytes"], 0)
        self.assertTrue(second["evicted"])

    def test_planner_releases_when_ram_reserve_is_lost(self):
        self.client.tags = {self.config["roles"]["planner_critic"]["candidates"][0]}
        samples = iter([15000, 8000])
        self.client.read_free_ram = lambda: next(samples) * MIB
        self.assertIsNone(self.sweep()["planner_critic"])
        row = self.events[-2]
        self.assertEqual(row["status"], "ram_budget")
        self.assertTrue(row["evicted"])
        self.assertIsNone(row["probe_ms"])
        self.assertFalse(self.client.running)

    def test_missing_ram_sample_blocks_cpu_load(self):
        self.client.tags = set(self.config["roles"]["planner_critic"]["candidates"])
        self.client.read_free_ram = lambda: None
        self.assertIsNone(self.sweep()["planner_critic"])
        self.assertEqual(self.events[-1]["status"], "ram_unavailable")
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_windows_requires_fresh_memory_even_with_a_startup_snapshot(self):
        for read, startup in ((None, False), (None, True), (lambda: None, True),
                              (lambda: True, False), (lambda: -1, False)):
            with self.subTest(read=read, startup=startup), patch("skyfall.probe.os", SimpleNamespace(name="nt")):
                self.client = FakeOllama(self.config)
                if startup:
                    self.client.free_vram = 6144 * MIB
                    self.client.telemetry_seen = True
                self.client.memory_source = lambda read=read: nullcontext(read)
                self.events.clear()
                selected = self.sweep()
                self.assertIsNone(selected["reflex_router"])
                self.assertIsNone(selected["roi_grounder"])
                self.assertIsNotNone(selected["planner_critic"])
                for row in self.events:
                    if row["role"] != "planner_critic":
                        self.assertEqual(row["status"], "vram_unavailable")
                        self.assertNotIn("evicted", row)
                self.assertTrue(all(body["options"]["num_gpu"] == 0
                                    for endpoint, body in self.client.calls if endpoint == "generate"))
                self.assertFalse(self.client.running)

    def test_eligibility_before_gpu_telemetry(self):
        # Use a tag present only in roi_grounder so reflex_router does not inspect it first.
        self.config["roles"]["roi_grounder"]["candidates"] = ["vision-only:4b", *self.config["roles"]["roi_grounder"]["candidates"]]
        self.client.tags = {"vision-only:4b"}
        self.client.vision = False
        with patch.object(self.client, "memory_source") as monitor:
            self.sweep()
        monitor.assert_not_called()
        self.assertEqual([r["status"] for r in self.events if r["candidate"] in self.client.tags],
                         ["missing_vision"])
        self.assertTrue(all(r["status"] == "missing" for r in self.events if r["candidate"] not in self.client.tags))
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_stop_before_cold_generate_cannot_unload_another_clients_model(self):
        tag = self.config["roles"]["reflex_router"]["candidates"][0]

        def cancel(*args, **kwargs):
            self.client.running[tag] = dict(name=tag, digest=self.client.digest, context_length=2048)
            raise ProbeError("control_cancelled")

        with patch("skyfall.probe._smoke", side_effect=cancel), self.assertRaisesRegex(ProbeError, "eviction_failed"):
            self.sweep()
        self.assertEqual(list(self.client.running), [tag])
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_swaps_resample_capacity_without_charging_loaded_bytes_twice(self):
        # One additional preflight per remaining GPU candidate.
        count = sum(len(self.config["roles"][r]["candidates"]) for r in ("reflex_router", "roi_grounder"))
        readings = iter([4000, 750, 700] + [3200]*(count-1))
        self.client.memory_source = lambda: nullcontext(lambda: next(readings)*MIB)
        selected = self.sweep()
        self.assertEqual(selected["reflex_router"], self.config["roles"]["reflex_router"]["candidates"][0])
        self.assertEqual(self.events[0]["min_free_resident_bytes"], 700*MIB)
        self.assertEqual(self.events[1]["free_before_bytes"], 3200*MIB)
        self.assertEqual(self.events[1]["status"], "vram_budget")
        self.assertIsNone(selected["roi_grounder"])
        self.assertIsNotNone(selected["planner_critic"])
        self.assertTrue(all(b["model"] == self.config["roles"]["reflex_router"]["candidates"][0] or b["options"].get("num_gpu") == 0
                            for op, b in self.client.calls if op == "generate"))

    def test_reserve_loss_unloads_immediately_and_skips_warm_sample(self):
        count = sum(len(self.config["roles"][r]["candidates"]) for r in ("reflex_router", "roi_grounder"))
        readings = iter([5000, 511] + [0]*(count-1))
        self.client.memory_source = lambda: nullcontext(lambda: next(readings)*MIB)
        self.assertIsNone(self.sweep()["reflex_router"])
        first = self.events[0]
        self.assertEqual((first["status"], first["probe_ms"], first["evicted"]), ("vram_budget", None, True))
        self.assertIsNone(self.client.read_free_vram)
        self.assertFalse(self.client.running)

    def test_lost_telemetry_aborts_even_between_candidates(self):
        for during in (True, False):
            self.client = FakeOllama(self.config)
            self.events.clear()
            samples = iter([5000*MIB, None] if during else [5000*MIB, 720*MIB, 700*MIB])
            sources = iter([nullcontext(lambda: next(samples)), nullcontext()])
            self.client.memory_source = lambda: next(sources)
            with self.assertRaisesRegex(ProbeError, "vram_unavailable"):
                self.sweep()
            self.assertEqual(self.events[-1]["status"], "vram_unavailable")
            self.assertTrue(self.events[0]["evicted"])
            self.assertFalse(self.client.running)
            self.assertIsNone(self.client.read_free_vram)

    def test_sample_after_idle_check_rejects_pressure_without_unloading(self):
        self.client.tags = {"qwen3.5:4b"}
        def read():
            self.assertEqual(self.client.calls[-1], ("ps", None))
            return 1200*MIB
        self.client.memory_source = lambda: nullcontext(read)
        self.assertFalse(any(self.sweep().values()))
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))
        self.assertNotIn("evicted", self.events[0])

    def test_skip_spill_malformed_json_and_text_only_vision(self):
        first, second, third = self.config["roles"]["reflex_router"]["candidates"]
        self.client.spill.add(first)
        self.client.bad_json.add(second)
        self.client.vision = False
        selected = self.sweep()
        self.assertEqual(selected["reflex_router"], third)
        self.assertIsNone(selected["roi_grounder"])
        self.assertEqual([e["status"] for e in self.events[:3]], ["spill", "schema_failed", "ok"])

    def test_untrusted_model_output(self):
        for raw in ('{"ok":1}', '{"ok":true,"extra":1}', '{"ok":false,"ok":true}', "[]", "{}"):
            self.assertFalse(smoke_ok({"done": True, "response": raw}))
        self.assertFalse(smoke_ok({"response": '{"ok":true}'}))

    def test_cloud_alias_cannot_enter_generate(self):
        self.client.tags = {"gemma4:e4b"}
        with patch.object(self.client, "models", return_value={
            "gemma4:e4b": {"size": MIB, "remote_host": "untrusted"}
        }):
            self.assertFalse(any(self.sweep().values()))
        self.assertFalse(self.client.calls)

    def test_wrong_context_never_selected(self):
        self.client.tags = {self.config["roles"]["reflex_router"]["candidates"][0]}
        original = self.client.call

        def incomplete(endpoint, body=None):
            response = original(endpoint, body)
            if endpoint == "ps":
                for row in response["models"]:
                    row["context_length"] = 4096
            return response

        with patch.object(self.client, "call", side_effect=incomplete):
            self.assertFalse(any(self.sweep().values()))
        self.assertIn("context_unverified", {r["status"] for r in self.events})
        self.assertFalse(self.client.running)

    def test_generation_error_still_runs_eviction(self):
        original = self.client.call

        def break_generation(endpoint, body=None):
            response = original(endpoint, body)
            if endpoint == "generate" and body["keep_alive"]:
                raise ProbeError("unavailable")
            return response

        with patch.object(self.client, "call", side_effect=break_generation):
            with self.assertRaisesRegex(ProbeError, "unavailable"):
                self.sweep()
        self.assertFalse(self.client.running)
        self.assertEqual(len(self.events), 1)

    def test_existing_resident_is_never_evicted(self):
        self.client.running["other"] = {"name": "other"}
        with self.assertRaisesRegex(ProbeError, "daemon_busy"):
            self.sweep()
        self.assertFalse(any(e == "generate" for e, _ in self.client.calls))

    def test_failed_eviction_stops_the_sweep(self):
        self.client.stuck = True
        with patch("skyfall.ollama.time.monotonic", side_effect=[0, 100]):
            with self.assertRaisesRegex(ProbeError, "eviction_failed"):
                self.sweep()
        self.assertEqual(len(self.events), 1)
        self.assertIsNone(self.events[0]["selected_model"])
        self.assertIs(self.events[0]["evicted"], False)

    def test_no_implicit_pulls_and_opt_in_limit(self):
        self.client.tags.clear()
        self.assertFalse(any(self.sweep().values()))
        self.assertFalse(any(e == "pull" for e, _ in self.client.calls))
        with patch("skyfall.probe.os", SimpleNamespace(name="posix")):
            self.sweep(pull=True)
        self.assertEqual([body["model"] for e, body in self.client.calls if e == "pull"],
                         [self.config["roles"]["reflex_router"]["candidates"][0]])
        self.assertFalse(any(e["selected_model"] for e in self.events if e["role"] == "planner_critic"))

    def windows_pulls(self):
        self.client.tags.clear()
        self.config["roles"]["planner_critic"]["allow_pull"] = True
        self.enterContext(patch("skyfall.probe.os", SimpleNamespace(name="nt")))
        self.disk = self.enterContext(patch("skyfall.model_setup.free_disk", return_value=100 * 1024**3))

        def install(client, tag, progress):
            progress(10, 100)
            client.tags.add(tag)

        self.pull = self.enterContext(patch("skyfall.model_download.pull_model", side_effect=install))
        self.addCleanup(lambda: self.assertFalse(any(op == "pull" for op, _ in self.client.calls)))

    def test_windows_explicit_and_auto_pull_share_one_guarded_compact_download(self):
        self.windows_pulls()
        for auto in (False, True):
            self.client.settings["auto_pull"] = auto
            self.client.tags.clear()
            self.events.clear()
            self.pull.reset_mock()
            self.disk.reset_mock()
            selected = self.sweep(pull=not auto)
            self.pull.assert_called_once()
            first = self.config["roles"]["reflex_router"]["candidates"][0]
            self.assertEqual(self.pull.call_args.args[:2], (self.client, first))
            self.assertGreaterEqual(self.disk.call_count, 2)
            self.assertEqual(selected, {"reflex_router": first, "roi_grounder": first,
                                        "planner_critic": None})
            self.assertEqual([r for r in self.events if r["event"] == "pull"],
                             [dict(event="pull", role="reflex_router", status="ok")])
            self.assertFalse(self.client.running)

    def test_windows_no_unknown_oversize_or_planner_pull(self):
        self.windows_pulls()
        self.config["roles"]["reflex_router"]["candidates"] = ["other:4b"]
        self.config["roles"]["roi_grounder"]["candidates"] = ["gemma4:e4b"]
        self.config["roles"]["planner_critic"]["candidates"] = ["qwen3.5:2b"]
        self.assertFalse(any(self.sweep(pull=True).values()))
        self.pull.assert_not_called()
        self.disk.assert_not_called()

    def test_windows_pull_capacity_refusal_and_transfer_failure_emit_once(self):
        self.windows_pulls()
        self.config["roles"]["roi_grounder"]["allow_pull"] = False
        self.disk.return_value = 1
        self.sweep(pull=True)
        self.pull.assert_not_called()
        self.assertEqual([r["status"] for r in self.events if r["event"] == "pull"], ["disk_budget"])
        self.events.clear()
        self.disk.return_value = 100 * 1024**3
        self.pull.side_effect = ProbeError("pull_failed")
        self.sweep(pull=True)
        self.pull.assert_called_once()
        self.assertEqual([r["status"] for r in self.events if r["event"] == "pull"], ["pull_failed"])
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_windows_abort_on_occupied_daemon_missing_memory_or_cancelled_transfer(self):
        self.windows_pulls()
        self.client.running["other"] = dict(name="other", size_vram=0)
        with self.assertRaisesRegex(ProbeError, "daemon_busy"):
            self.sweep(pull=True)
        self.assertEqual(self.events, [dict(event="pull", role="reflex_router", status="daemon_busy")])
        self.assertIn("other", self.client.running)
        self.client.running.clear()
        self.events.clear()
        with (patch.object(self.client, "memory_source", return_value=nullcontext()),
              self.assertRaisesRegex(ProbeError, "vram_unavailable")):
            self.sweep(pull=True)
        self.pull.assert_not_called()
        self.events.clear()
        self.pull.side_effect = ProbeError("control_cancelled")
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            self.sweep(pull=True)
        self.pull.assert_called_once()
        self.assertEqual(self.events, [dict(event="pull", role="reflex_router", status="control_cancelled")])
        self.assertFalse(any(op == "generate" for op, _ in self.client.calls))

    def test_slow_router_unselected(self):
        self.client.tags = {"qwen3.5:2b"}
        with patch("skyfall.probe.time.perf_counter_ns", side_effect=[0, 1_000_000_000] * 4):
            self.assertIsNone(self.sweep()["reflex_router"])

    def test_fail_closed_config(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "config.yaml"
            for section, key, value in [
                ("ollama", "url", "http://example.org:11434"),
                ("ollama", "auto_pull", "false"),
                ("safety", "dry_run", False),
                ("hardware", "max_loaded_models", 2),
            ]:
                config = load_config(CONFIG)
                config[section][key] = value
                path.write_text(json.dumps(config))
                with self.assertRaises(ValueError):
                    load_config(path)

    def test_process_lock(self):
        with TemporaryDirectory() as temp:
            with probe_lock(Path(temp)):
                with self.assertRaisesRegex(ProbeError, "probe_busy"):
                    with probe_lock(Path(temp)):
                        self.fail("acquired twice")
            with probe_lock(Path(temp)):
                pass
