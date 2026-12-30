import ctypes
import errno
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import local, startup
from skyfall.audit import Run
from skyfall.config import load_config
from skyfall.ollama import ModelStop, Ollama, ProbeError, check_model_stop, probe_lock
from skyfall.probe import MIB, gpu_budget, sweep
from skyfall.session import Session
from tests.test_router import CONFIG, ViewerClient


class EvidenceTests(unittest.TestCase):
    def test_readiness_stop_pairs(self):
        from benchmarks.stop_startup import REPORT, VERSIONS, score
        rows = json.loads(REPORT.read_bytes())
        summary = score(rows)
        before, after = (summary[v] for v in VERSIONS)
        self.assertEqual(before["n"], after["n"])
        self.assertLess(after["median_ms"], before["median_ms"])
        for key, value in (("wheel_sha256", ""), ("offset_ms", 1), ("admitted", True),
                           ("readiness_calls", 0), ("release_ms", -1)):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                score([dict(rows[0], **{key: value}), *rows[1:]])

    def test_recorded_swaps_and_viewer_decisions(self):
        from skyfall.audit import timings
        report = json.loads((CONFIG.parent/"docs/memory-evidence.json").read_bytes())
        self.assertEqual(len(report["sweeps"]), 2)
        for rows in report["sweeps"]:
            self.assertEqual(len(rows), 9)
            passed = [r for r in rows if r["status"] == "ok"]
            self.assertEqual([(r["role"], r["rank"]) for r in passed],
                             [("reflex_router", 1), ("reflex_router", 2), ("roi_grounder", 2), ("roi_grounder", 3)])
            for r in passed:
                self.assertTrue(r["schema_ok"] and r["evicted"] and r["num_ctx"] == 2048)
                self.assertIs(r["vram_spill"], False)
                self.assertGreaterEqual(r["min_free_mib"], 512)
                self.assertLessEqual(r["model_mib"]+512, r["free_before_mib"])
                self.assertTrue(0 <= r["eviction_ms"] < 10000)
        self.assertEqual([r["config_rank"] for r in report["viewer"]], [1, 2])
        for result, expected in zip(report["viewer"], (20, 17)):
            self.assertTrue(result["guards_passed"])
            events = result["events"]
            self.assertEqual([r["case"] for r in events if r["event"] == "routing"], list(range(1, 21)))
            stats = timings(events)
            self.assertEqual(stats["decision_ms"]["correct"], expected)
            self.assertLess(stats["decision_ms"]["p95"], 1000)
            self.assertEqual(stats["end_to_end_ms"]["correct"], expected-5)

    def test_startup_and_writer_scores(self):
        from benchmarks.compare_startup import REPORT, score
        result = score(json.loads(REPORT.read_bytes()))
        self.assertEqual(result["cold_reduction_percent"], 40.02)
        self.assertEqual(result["writer"]["warm_passes"], 3)
        self.assertEqual(result["writer"]["additional_passes"], 3)
        self.assertEqual(result["writer"]["cold"]["read_ms"], 9181.641)

    def test_missing_checks_are_not_scored(self):
        from benchmarks.compare_startup import REPORT, score
        for change in (
            lambda d: d["release"]["rows"][0]["phases"].pop(),
            lambda d: d["release"]["rows"][1].update(free_bytes=3000*MIB),
            lambda d: d["release"]["probes"][2].update(vram_spill=True),
            lambda d: d["prior"]["rows"][0].update(cold_ms=10),
            lambda d: d["prepared"]["calls"].pop(),
            lambda d: d["prepared"].update(preview_only=False),
            lambda d: d["writer"]["rows"][0].update(read_ms=100),
        ):
            data = json.loads(REPORT.read_bytes())
            change(data)
            with self.assertRaises(RuntimeError):
                score(data)


class StartupTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / "ollama.exe"
        self.config = load_config(CONFIG)
        self.settings = self.config["ollama"]
        self.client = ViewerClient(self.config)

    def test_legacy_config_and_strict_opt_in(self):
        copy = self.root / "settings"
        self.settings.pop("windows_auto_cuda")
        copy.write_text(json.dumps(self.config))
        self.assertFalse(load_config(copy)["ollama"].get("windows_auto_cuda", False))
        for bad in ("true", 1, {}):
            self.settings["windows_auto_cuda"] = bad
            copy.write_text(json.dumps(self.config))
            with self.assertRaises(ValueError):
                load_config(copy)

    def test_only_refusal_counts_as_offline(self):
        with patch("skyfall.local.socket.socket") as new, patch("skyfall.local.single_attempt") as tune:
            sock = new.return_value.__enter__.return_value
            for error in (0, 10061, errno.ECONNREFUSED, errno.EACCES, errno.ETIMEDOUT,
                          errno.ENETUNREACH, 10060, 10065):
                sock.connect_ex.return_value = error
                self.assertEqual(local.offline(11434), error in (10061, errno.ECONNREFUSED))
                sock.connect_ex.assert_called_with(("127.0.0.1", 11434))
                tune.assert_called_with(sock)

    def test_socket_policy_is_per_handle_and_optional(self):
        with (patch.object(startup, "os", SimpleNamespace(name="nt")),
              patch.object(ctypes, "WinDLL", create=True) as library):
            sock = Mock()
            sock.fileno.return_value = 77
            startup.single_attempt(sock)
            library.assert_called_once_with("ws2_32.dll", winmode=0x800)
            args = library.return_value.WSAIoctl.call_args.args
            self.assertEqual(args[:4], (77, 0x98000011, b"\xff\xff\xfe\x00", 4))
            library.side_effect = OSError("unsupported")
            startup.single_attempt(sock)

    def test_real_loopback_rejection_and_acceptance(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            # Isolated Linux labs can have a private network namespace with lo down.
            if os.name == "posix":
                with socket.socket() as control:
                    code = control.connect_ex(("127.0.0.1", port))
                if code == errno.ENETUNREACH:
                    self.assertFalse(local.offline(port))
                    return
                self.assertEqual(code, errno.ECONNREFUSED)
            self.assertTrue(local.offline(port))
            listener.listen()
            self.assertFalse(local.offline(port))

    def install(self, version):
        root = self.root / "lib" / "ollama" / f"cuda_v{version}"
        root.mkdir(parents=True)
        (root / "ggml-cuda.dll").touch()
        runtime = root / f"cudart64_{version}.dll"
        runtime.touch()

    def test_only_installed_compatible_backends(self):
        self.install(13)
        self.install(12)
        with (patch.object(startup, "os", SimpleNamespace(name="nt")),
              patch.object(startup, "_device") as inspect):
            for major, capability, expected in (
                    (13050, (8, 6), "cuda_v13"), (12080, (8, 9), "cuda_v12"),
                    (13000, (7, 0), None), (12080, (10, 0), None), (11080, (8, 0), None)):
                inspect.return_value = startup.Device(major, capability, 3000)
                self.assertEqual(startup.backend(self.exe, {}, True), (expected, 3000 if expected else None))
            inspect.side_effect = OSError()
            self.assertEqual(startup.backend(self.exe, {}, True), (None, None))

    def test_recovery_prefers_compatible_alternate_and_respects_overrides(self):
        self.install(13)
        self.install(12)
        with (patch.object(startup, "os", SimpleNamespace(name="nt")),
              patch.object(startup, "_device") as inspect):
            inspect.return_value = startup.Device(13050, (8, 6), 3000)
            self.assertEqual(startup.backend(self.exe, {}, True, previous="cuda_v13"), ("cuda_v12", 3000))
            self.assertEqual(startup.backend(self.exe, {}, True, previous="cuda_v12"), ("cuda_v13", 3000))
            self.assertEqual(startup.backend(self.exe, {"CUDA_VISIBLE_DEVICES": "0"}, True,
                                             previous="cuda_v13"), (None, None))
            inspect.return_value = startup.Device(13050, (10, 0), 3000)
            self.assertEqual(startup.backend(self.exe, {}, True, previous="cuda_v13"), ("cuda_v13", 3000))
        with (patch.object(local, "backend", return_value=(None, None)),
              patch("skyfall.local.subprocess.Popen") as spawn,
              self.assertRaisesRegex(ProbeError, "vram_unavailable")):
            with local.private_server(self.settings, self.exe, retry_after="cuda_v13"):
                self.fail("started without CUDA")
        spawn.assert_not_called()

    def test_preference_only_reorders_currently_compatible_runtimes(self):
        self.install(12)
        self.install(13)
        with (patch.object(startup, "os", SimpleNamespace(name="nt")),
              patch.object(startup, "_device") as inspect):
            def select(**kwargs):
                return startup.backend(self.exe, {}, True, preferred="cuda_v12", **kwargs)
            inspect.return_value = startup.Device(13050, (8, 6), 3010)
            self.assertEqual(select(), ("cuda_v12", 3010))
            self.assertEqual(select(previous="cuda_v12"), ("cuda_v13", 3010))
            self.assertEqual(startup.backend(self.exe, {"OLLAMA_LLM_LIBRARY": "cpu"}, True,
                                             preferred="cuda_v12"), (None, None))
            self.assertEqual(startup.backend(self.exe, {}, False, preferred="cuda_v12"), (None, None))
            inspect.return_value = startup.Device(13050, (10, 0), 2010)
            self.assertEqual(select(), ("cuda_v13", 2010))
            inspect.return_value = startup.Device(13050, (8, 6), 1200)
            (self.root/"lib/ollama/cuda_v12/cudart64_12.dll").rename(self.root/"held.dll")
            self.assertEqual(select(), ("cuda_v13", 1200))
            inspect.return_value = None
            self.assertEqual(select(), (None, None))

    def test_preserve_every_user_override_and_non_windows(self):
        self.install(13)
        with patch.object(startup, "_device") as inspect:
            with patch.object(startup, "os", SimpleNamespace(name="nt")):
                for variable in startup._OVERRIDES:
                    self.assertEqual(startup.backend(self.exe, {variable: ""}, True), (None, None))
                self.assertEqual(startup.backend(self.exe, {}, False), (None, None))
            with patch.object(startup, "os", SimpleNamespace(name="posix")):
                self.assertEqual(startup.backend(self.exe, {}, True), (None, None))
            inspect.assert_not_called()

    def test_unknown_or_multiple_devices_always_shutdown(self):
        nv = Mock()
        nv.nvmlInit_v2.return_value = 0
        def two(pointer):
            pointer._obj.value = 2
            return 0
        nv.nvmlDeviceGetCount_v2.side_effect = two
        with patch.object(ctypes, "WinDLL", return_value=nv, create=True):
            self.assertIsNone(startup._device())
            nv.nvmlShutdown.assert_called_once()
            nv.nvmlDeviceGetHandleByIndex_v2.assert_not_called()

    def test_private_environment_and_child_cleanup(self):
        child = Mock()
        child.poll.return_value = None
        before = os.environ.copy()
        with (patch.object(local, "backend", return_value=("cuda_v13", 4500*MIB)),
              patch("skyfall.local.subprocess.Popen", return_value=child) as spawn,
              patch.object(Ollama, "call", return_value={"version": "test"})):
            with local.private_server(self.settings, self.exe) as client:
                self.assertEqual(client.free_vram, 4500*MIB)
                env = spawn.call_args.kwargs["env"]
                self.assertEqual(env["OLLAMA_LLM_LIBRARY"], "cuda_v13")
                self.assertEqual(env["OLLAMA_MAX_LOADED_MODELS"], "1")
                self.assertEqual(env["OLLAMA_NUM_PARALLEL"], "1")
                self.assertEqual(env["OLLAMA_NO_CLOUD"], "1")
                self.assertEqual(env["OLLAMA_HOST"], f"127.0.0.1:{client.port}")
            child.terminate.assert_called_once()
            child.wait.assert_called_once()
            self.assertEqual(os.environ.copy(), before)

    def test_stop_before_retry_or_ready_never_admits_private_server(self):
        for late in (False, True):
            child = Mock()
            child.poll.return_value = None
            def reply(endpoint):
                self.assertEqual(endpoint, "version")
                job.stop()
                if late:
                    return {"version": "late"}
                raise ProbeError("unavailable")
            with (self.subTest(late=late), ModelStop() as job,
                  patch.object(local, "backend", return_value=(None, None)),
                  patch("skyfall.local.subprocess.Popen", return_value=child),
                  patch.object(Ollama, "call", side_effect=reply) as request,
                  self.assertRaisesRegex(ProbeError, "control_cancelled")):
                with local.private_server(self.settings, self.exe):
                    self.fail("admitted a cancelled server")
            request.assert_called_once_with("version")
            child.terminate.assert_called_once()
            child.wait.assert_called_once()

    def test_backoff_uses_the_active_stop_event(self):
        with ModelStop() as job, patch.object(job.cancelled, "wait", side_effect=lambda _: job.stop()) as wait:
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                check_model_stop(wait=.25)
            wait.assert_called_once_with(.25)

    def test_live_monitor_reuses_handle_and_closes_after_failure(self):
        nv = Mock()
        nv.nvmlInit_v2.return_value = 0
        def assign(pointer):
            pointer._obj.value = 1
            return 0
        nv.nvmlDeviceGetCount_v2.side_effect = assign
        nv.nvmlDeviceGetHandleByIndex_v2.side_effect = lambda index, out: assign(out)
        sizes = iter([4500, 300, 7000])
        def memory(handle, pointer):
            pointer._obj.total = 6144*MIB
            pointer._obj.free = next(sizes)*MIB
            return 0
        nv.nvmlDeviceGetMemoryInfo.side_effect = memory
        with patch.object(startup, "_management_library", return_value=nv):
            with self.assertRaisesRegex(RuntimeError, "exit"), startup.vram_monitor() as read:
                self.assertEqual([read(), read(), read()], [4500*MIB, 300*MIB, None])
                raise RuntimeError("exit")
        nv.nvmlInit_v2.assert_called_once()
        nv.nvmlShutdown.assert_called_once()
        nv.nvmlDeviceGetHandleByIndex_v2.assert_called_once()

    def test_low_memory_skips_all_gpu_candidates_before_load(self):
        self.client.free_vram = 3300*MIB
        rows = []
        selected = sweep(self.client, self.config, rows.append)
        self.assertEqual(gpu_budget(self.client, self.config), 2788*MIB)
        self.assertFalse(selected["reflex_router"] or selected["roi_grounder"])
        self.assertIsNotNone(selected["planner_critic"])
        self.assertTrue(all(row["status"] == "vram_budget" for row in rows if row["role"] != "planner_critic"))
        self.assertTrue(all(body["options"]["num_gpu"] == 0
                            for endpoint, body in self.client.calls if endpoint == "generate"))
        self.client.free_vram = 12000*MIB
        self.assertEqual(gpu_budget(self.client, self.config), 5632*MIB)

    def test_small_manifest_does_not_bypass_kv_residency_check(self):
        self.client.free_vram = 3300*MIB
        call = self.client.call
        def small(endpoint, body=None):
            reply = call(endpoint, body)
            if endpoint == "tags":
                for entry in reply["models"]:
                    entry["size"] = 2100*MIB
            return reply
        self.client.call = small
        rows = []
        self.assertIsNone(sweep(self.client, self.config, rows.append)["reflex_router"])
        self.assertEqual(rows[0]["status"], "vram_budget")
        self.assertFalse(self.client.running)
        self.assertTrue(rows[0]["schema_ok"])


class PreparationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = load_config(CONFIG)
        self.session = Session(self.config, Run(Path(temp.name)))
        self.client = ViewerClient(self.config)
        client = patch("skyfall.session.panel_client", return_value=self.context())
        client.start()
        self.addCleanup(client.stop)
        self.addCleanup(self.session.close)
        self.start, self.resume = Event(), Event()
        self.addCleanup(self.resume.set)

    def context(self):
        from contextlib import nullcontext
        return nullcontext(self.client)

    def delayed(self, *, allow_wait=False):
        call = self.client.call
        def hold(endpoint, body=None):
            result = call(endpoint, body)
            if endpoint == "generate" and body["keep_alive"]:
                self.start.set()
                self.resume.wait(4)
            return result
        self.client.call = hold
        handle = self.session.prepare_model(allow_wait=allow_wait)
        self.assertTrue(self.start.wait(2))
        return handle

    def test_extended_router_reuses_then_releases_before_next_load(self):
        self.config["roles"]["reflex_router"]["keep_alive"] = "180s"
        with patch("skyfall.session.time.monotonic", return_value=100) as clock:
            first = self.session._infer(lambda router: router)
            self.assertEqual(self.session.release_at, 279)
            clock.return_value = 165
            self.assertIs(self.session._infer(lambda router: router), first)
            clock.return_value = 345
            self.assertIsNot(self.session._infer(lambda router: router), first)
            self.session.release_model()
        self.assertEqual([body["keep_alive"] for endpoint, body in self.client.calls if endpoint == "generate"],
                         ["180s", "180s", 0, "180s", "180s", 0])
        self.assertFalse(self.client.running)

    def test_measured_context_skips_a_cold_reload_under_pressure(self):
        first, second = self.config["roles"]["reflex_router"]["candidates"][:2]
        original = self.client.call
        def growing(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "generate" and body["keep_alive"] and body["model"] == first:
                entry = self.client.running[first]
                # Simulate a model that grows after the synthetic probes.
                size = 4200 if "target" in body["format"]["properties"] else 3300
                entry.update(size=size*MIB, size_vram=size*MIB)
            return result
        self.client.call = growing
        self.client.free_vram = 5200*MIB
        self.session._infer(lambda router: router.choose("forward", ["next", "abstain"]))
        self.session.release_model()
        self.assertFalse(self.client.running)

        # Disk and the synthetic probes would both fit. The actual turn did not.
        self.client.free_vram = 4400*MIB
        self.client.calls.clear()
        self.assertEqual(self.session._infer(lambda router: router.row["selected_model"]), second)
        self.session.release_model()
        self.assertFalse(self.client.running)
        requests = [body for endpoint, body in self.client.calls if endpoint == "generate"]
        self.assertEqual([body["model"] for body in requests], [second]*3)
        self.assertEqual(requests[-1]["keep_alive"], 0)
        rejected, accepted = [row for row in self.session.run.events if row["event"] == "probe"][-2:]
        self.assertEqual(rejected["prior_resident_bytes"], 4200*MIB)
        self.assertEqual(rejected["status"], "vram_budget")
        self.assertIsNone(rejected["cold_ms"])
        self.assertTrue(accepted["schema_ok"])

        # A live recovery should restore the configured priority immediately.
        self.client.free_vram = 5200*MIB
        self.assertEqual(self.session._infer(lambda router: router.row["selected_model"]), first)
        self.session.release_model()
        self.assertFalse(self.client.running)

    def test_cuda_hint_is_session_local_and_consumed_before_admission(self):
        self.client.private_cuda = "cuda_v12"
        with patch("skyfall.session.panel_client", return_value=self.context()) as source:
            self.assertEqual(self.session._infer(lambda router: router.row["status"]), "ok")
            self.assertIsNone(source.call_args.kwargs["preferred"])
            self.session.release_model()
            self.assertFalse(self.client.running)
            source.side_effect = ProbeError("daemon_busy")
            with self.assertRaisesRegex(ProbeError, "daemon_busy"):
                self.session._infer(lambda router: self.fail("unverified request"))
            self.assertEqual(source.call_args.kwargs["preferred"], "cuda_v12")
            source.side_effect = None
            self.client.private_cuda = None
            self.assertEqual(self.session._infer(lambda router: router.row["status"]), "ok")
            self.assertIsNone(source.call_args.kwargs["preferred"])
            self.assertIsNone(self.session._preferred_cuda)
            self.assertNotIn("cuda_v12", str(self.config))

    def test_opt_in_wait_hands_off_one_checked_request(self):
        handle = self.delayed(allow_wait=True)
        self.assertEqual(self.session.preview("next tab", True)["target"], 2)
        self.assertFalse(handle.done.is_set())
        def check():
            self.resume.set()
        result = self.session.model_call(lambda: self.session._infer(lambda router: router.row["status"]),
                                         check=check)
        self.assertEqual(result, "ok")
        self.assertTrue(handle.done.is_set())
        self.assertEqual(len([e for e, _ in self.client.calls if e == "generate"]), 2)
        self.assertFalse(self.session.models.busy)

    def test_wait_cancel_does_not_send_prompt_or_wait_for_cold_unload(self):
        handle = self.delayed(allow_wait=True)
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            self.session.model_call(self.fail, check=Mock(side_effect=ProbeError("control_cancelled")))
        self.assertTrue(handle.signal.cancelled.is_set())
        self.assertFalse(handle.done.is_set())
        self.resume.set()
        self.assertTrue(handle.done.wait(2))
        self.assertFalse(self.client.running)
        self.assertEqual([b["keep_alive"] for e, b in self.client.calls if e == "generate"], ["30s", 0])

    def test_failed_preparation_does_not_retry_waiting_request(self):
        handle = self.delayed(allow_wait=True)
        self.addCleanup(self.session.models.failed.clear)  # reset the simulated failure before fixture teardown
        self.client.stuck = True
        self.client.settings["eviction_timeout_s"] = .05
        self.client.bad_json.update(self.client.tags)
        with self.assertRaisesRegex(ProbeError, "eviction_failed"):
            self.session.model_call(self.fail, check=self.resume.set)
        self.assertTrue(handle.done.is_set())
        self.assertTrue(self.session.models.failed.is_set())
        self.assertEqual([b["keep_alive"] for e, b in self.client.calls if e == "generate"], ["30s", "30s", 0])

    def test_direct_preview_during_load_and_no_waiting_inference(self):
        handle = self.delayed()
        with self.assertRaisesRegex(ProbeError, "model_preparing"):
            self.session.prepare_model()
        with self.assertRaisesRegex(ProbeError, "model_preparing"):
            self.session.preview("unfamiliar wording", True, cancelled=Event())
        self.assertEqual(self.session.preview("next tab", True)["target"], 2)
        pending = self.session.pending
        self.resume.set()
        self.assertTrue(handle.done.wait(2))
        self.session.models.join()
        self.assertFalse(handle.cancel())
        self.assertIsNone(handle.error)
        self.assertIs(self.session.pending, pending)
        with self.assertRaisesRegex(ProbeError, "daemon_busy"):
            self.session.prepare_model()
        requests = [b for e, b in self.client.calls if e == "generate"]
        self.assertEqual(len(requests), 2)
        self.assertTrue(all(set(b["format"]["properties"]) == {"ok"} for b in requests))
        self.assertIsNotNone(self.session.release_at)
        self.assertEqual(self.session.preview("unfamiliar wording", True, cancelled=Event())["target"], 2)
        self.assertEqual(sum(e == "generate" for e, b in self.client.calls), 3)
        self.session.release_model()
        self.assertFalse(self.client.running)

    def test_cancel_releases_without_posting_second_request(self):
        handle = self.delayed()
        self.assertTrue(handle.cancel())
        with self.assertRaisesRegex(ProbeError, "model_draining"):
            self.session.prepare_model()
        with self.assertRaisesRegex(ProbeError, "probe_busy"):
            with probe_lock(self.session.run.directory.parent):
                self.fail()
        self.resume.set()
        self.assertTrue(handle.done.wait(2))
        self.session.models.join()
        self.assertEqual(handle.error, "control_cancelled")
        self.assertEqual([b["keep_alive"] for e, b in self.client.calls if e == "generate"], ["30s", 0])
        self.assertFalse(self.client.running)
        self.assertIsNone(self.session.router)
        self.assertIsNone(self.session.release_at)

    def test_busy_service_never_adopted_or_evicted(self):
        self.client.running["other"] = {"name": "other"}
        handle = self.session.prepare_model()
        self.assertTrue(handle.done.wait(2))
        self.assertEqual(handle.error, "daemon_busy")
        self.assertEqual(list(self.client.running), ["other"])
        self.assertFalse(any(e == "generate" for e, _ in self.client.calls))
        self.assertIsNone(self.session.router)
