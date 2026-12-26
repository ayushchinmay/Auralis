import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from skyfall.config import load_config
from skyfall.ollama import Ollama, ProbeError, probe_lock
from skyfall.probe import MIB, smoke_ok, sweep

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


class FakeOllama(Ollama):
    def __init__(self, config):
        super().__init__(config["ollama"])
        self.tags = {t for role in config["roles"].values() for t in role["candidates"]}
        self.running = {}
        self.calls = []
        self.spill = set()
        self.bad_json = set()
        self.stuck = False
        self.vision = True

    def call(self, endpoint, body=None):
        self.calls.append((endpoint, body))
        if endpoint == "tags":
            return {"models": [{"name": t, "size": 3000 * MIB} for t in self.tags]}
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
        self.running[tag] = {"name": tag, "size": size,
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
        self.assertFalse(self.client.running)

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
        self.client.tags = {"gemma4:e4b"}
        original = self.client.call

        def incomplete(endpoint, body=None):
            response = original(endpoint, body)
            if endpoint == "ps":
                for row in response["models"]:
                    row["context_length"] = 8192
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

    def test_no_implicit_pulls_and_opt_in_limit(self):
        self.client.tags.clear()
        self.assertFalse(any(self.sweep().values()))
        self.assertFalse(any(e == "pull" for e, _ in self.client.calls))
        self.sweep(pull=True)
        self.assertEqual([body["model"] for e, body in self.client.calls if e == "pull"],
                         ["qwen3.5:4b"])
        self.assertFalse(any(e["selected_model"] for e in self.events if e["role"] == "planner_critic"))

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
