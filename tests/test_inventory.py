from concurrent.futures import Future
from contextlib import chdir, contextmanager, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from queue import SimpleQueue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from skyfall.audit import public_row
from skyfall.cli import main
from skyfall.config import load_config, validate_config
from skyfall.ollama import ModelStop, Ollama, ProbeError, probe_lock
from skyfall.panel import Panel, scan_inventory
from skyfall.probe import inventory, sweep
from tests.test_probes import CONFIG, FakeOllama


class InventoryTests(unittest.TestCase):
    def test_extended_idle_time_is_only_for_routing(self):
        roles = self.config["roles"]
        self.assertEqual(roles["reflex_router"]["keep_alive"], "30s")
        for role, policy in roles.items():
            original = policy["keep_alive"]
            for value in ("0s", "01s", "301s", "30m", "-1", 180, None, "180s", "300s", "60s"):
                policy["keep_alive"] = value
                if value == "60s" or (role == "reflex_router" and value in ("180s", "300s")):
                    validate_config(self.config)
                else:
                    with self.assertRaisesRegex(ValueError, "keep_alive"):
                        validate_config(self.config)
            policy["keep_alive"] = original

    @patch("skyfall.panel.time.monotonic", return_value=100.5)
    def test_preparation_progress_distinguishes_load_from_request_and_clears(self, _):
        p = self.idle_panel()
        p.inventory_note = p.preparation_error = ""
        p.preparing = Mock()
        p.preparing.done.is_set.return_value = False
        p.preparing.signal.cancelled.is_set.return_value = False
        p.documents = None
        p.session.model_phase = ("Loading and checking local AI", 28.2)
        Panel.model_controls(p)
        self.assertIn("72s · Direct commands still work.", p.ai_note.configure.call_args.kwargs["text"])
        p.preparing = None
        p.busy = p.session.models.busy = True
        p.session.model_phase = ("Thinking locally", 98.5)
        Panel.model_controls(p)
        self.assertEqual(p.ai_note.configure.call_args.kwargs["text"], "Thinking locally · 2s")
        p.session.model_phase = None
        Panel.model_controls(p)
        self.assertIn("separate approval", p.ai_note.configure.call_args.kwargs["text"])

    def test_idle_reload_config_legacy_default_and_strict_validation(self):
        server = self.config["ollama"]
        self.assertIs(server.pop("prepare_after_idle"), False)
        validate_config(self.config)
        for value in ("true", 1, None):
            server["prepare_after_idle"] = value
            with self.assertRaisesRegex(ValueError, "prepare_after_idle"):
                validate_config(self.config)

    def idle_panel(self):
        panel = Mock(closing=False, busy=False, drawing=False, voice_open=False, release_job=None,
                     resume_on_insert=True, preparing=None)
        panel.session.config = self.config
        panel.work.menu_meanings = {}
        self.config["ollama"]["prepare_after_idle"] = True
        panel.session.release_at = None
        panel.session.models.busy = False
        panel.session.models.failed.is_set.return_value = False
        panel.ai.get.return_value = True
        panel.start_preparation.side_effect = lambda: Panel.start_preparation(panel)
        panel.prepare_on_insert.side_effect = lambda: Panel.prepare_on_insert(panel)
        return panel

    def test_voice_loading_is_separate_opt_in_with_legacy_default(self):
        server = self.config["ollama"]
        self.assertIs(server.pop("prepare_on_voice"), False)
        validate_config(self.config)
        for value in ("true", 1, None):
            server["prepare_on_voice"] = value
            with self.assertRaisesRegex(ValueError, "prepare_on_voice"):
                validate_config(self.config)

    def test_quick_bar_preparation_defaults_off_even_with_other_options_enabled(self):
        server = self.config["ollama"]
        self.assertIs(server.pop("prepare_on_quick_bar"), False)
        server.update(prepare_on_enable=True, prepare_after_idle=True, prepare_on_voice=True)
        self.assertIs(validate_config(self.config)["ollama"].get("prepare_on_quick_bar", False), False)
        server["prepare_on_quick_bar"] = True
        validate_config(self.config)
        for value in (1, "true", None):
            server["prepare_on_quick_bar"] = value
            with self.assertRaisesRegex(ValueError, "prepare_on_quick_bar"):
                validate_config(self.config)

    def voice_panel(self):
        panel = self.idle_panel()
        panel.voice_open, panel.voice_focus = True, 10
        panel.folder_origin = panel.voice_preparation = None
        panel.stop.is_set.return_value = False
        panel.voice_updates = SimpleQueue()
        panel.prepare_voice_model.side_effect = lambda: Panel.prepare_voice_model(panel)
        return panel

    @patch("skyfall.panel.input_boundary", return_value=(100, 10))
    def test_voice_loading_starts_only_during_command_not_wake_or_followup(self, _):
        panel = self.voice_panel()
        self.config["ollama"]["prepare_on_voice"] = True
        for stage in ("armed", "awake", "processing"):
            panel.voice_updates.put(stage)
        Panel.voice_progress(panel)
        panel.voice_updates.put("listening")
        Panel.voice_progress(panel, finished=True)
        panel.folder_origin = (100, 10)
        panel.voice_updates.put("listening")
        Panel.voice_progress(panel)
        panel.session.prepare_model.assert_not_called()
        panel.folder_origin = None
        for _ in range(2):
            panel.voice_updates.put("listening")
            Panel.voice_progress(panel)
        panel.session.prepare_model.assert_called_once_with(allow_wait=True)
        panel.busy = True
        panel.documents = panel.photos = panel.charts = panel.video = panel.review_frame = panel.countdown = None
        Panel.cancel(panel)
        panel.voice_preparation.cancel.assert_called_once_with()
        panel.stop.set.assert_called_once_with()

    def test_voice_preparation_respects_grants_and_exclusive_lease(self):
        for reason in ("default", "disabled", "resident", "failed", "busy", "stopped", "closing", "release_job"):
            with self.subTest(reason=reason):
                panel = self.voice_panel()
                self.config["ollama"]["prepare_on_voice"] = reason != "default"
                if reason == "disabled":
                    panel.ai.get.return_value = False
                elif reason == "resident":
                    panel.session.release_at = 10
                elif reason == "failed":
                    panel.session.models.failed.is_set.return_value = True
                elif reason == "busy":
                    panel.session.models.busy = True
                elif reason == "stopped":
                    panel.stop.is_set.return_value = True
                elif reason != "default":
                    setattr(panel, reason, True)
                Panel.prepare_voice_model(panel)
                panel.session.prepare_model.assert_not_called()

    def test_idle_preparation_is_one_insert_only_without_passing_input(self):
        panel = self.idle_panel()
        for action in ("-1", "0"):
            self.assertTrue(Panel.on_edit(panel, action))
        panel.session.prepare_model.assert_not_called()
        self.assertTrue(Panel.on_edit(panel, "1"))
        panel.preparing = None
        self.assertTrue(Panel.on_edit(panel, "1"))
        panel.session.prepare_model.assert_called_once_with(allow_wait=True)

    def test_idle_preparation_respects_cancellation_and_failed_cleanup(self):
        for reason in ("escape", "disabled", "off", "failed", "busy", "closing", "voice_open",
                       "drawing", "release_job", "preparing", "resident", "worker"):
            with self.subTest(reason=reason):
                panel = self.idle_panel()
                if reason == "escape":
                    panel.cancel_preparation.return_value = True
                    Panel.cancel(panel)
                elif reason == "disabled":
                    self.config["ollama"]["prepare_after_idle"] = False
                elif reason == "off":
                    panel.ai.get.return_value = False
                elif reason == "failed":
                    panel.session.models.failed.is_set.return_value = True
                elif reason == "resident":
                    panel.session.release_at = 1
                elif reason == "worker":
                    panel.session.models.busy = True
                else:
                    setattr(panel, reason, True)
                self.assertTrue(Panel.on_edit(panel, "1"))
                panel.session.prepare_model.assert_not_called()

    def test_insertion_during_idle_eviction_requires_same_successful_job(self):
        for reason in ("ok", "cancel", "failed", "escape", "delete", "program", "disabled",
                       "replaced", "busy", "voice", "manual", "off"):
            with self.subTest(reason=reason):
                panel = self.idle_panel()
                panel.documents = panel.next_due = panel.prepare_after_release = None
                panel.release_job = Future()
                if reason == "manual":
                    panel.resume_on_insert = False
                for _ in range(2):
                    self.assertTrue(Panel.on_edit(panel, "1"))
                    Panel.check_idle(panel)
                panel.session.prepare_model.assert_not_called()
                if reason == "escape":
                    panel.cancel_preparation.return_value = True
                    Panel.cancel(panel)
                elif reason in ("delete", "program"):
                    Panel.on_edit(panel, "0" if reason == "delete" else "-1")
                elif reason == "replaced":
                    panel.release_job = Future()
                elif reason == "busy":
                    panel.busy = True
                elif reason == "voice":
                    panel.voice_open = True
                elif reason == "off":
                    panel.ai.get.return_value = False
                elif reason == "disabled":
                    self.config["ollama"]["prepare_after_idle"] = False
                if reason == "failed":
                    panel.release_job.set_exception(ProbeError("eviction_failed"))
                elif reason == "cancel":
                    panel.release_job.cancel()
                else:
                    panel.release_job.set_result(None)
                Panel.check_idle(panel)
                Panel.check_idle(panel)
                self.assertIsNone(panel.prepare_after_release)
                if reason == "ok":
                    panel.session.prepare_model.assert_called_once_with(allow_wait=True)
                else:
                    panel.session.prepare_model.assert_not_called()

    def test_idle_preparation_failure_does_not_retry_on_each_character(self):
        panel = self.idle_panel()
        panel.session.prepare_model.side_effect = ProbeError("probe_busy")
        for _ in range(3):
            self.assertTrue(Panel.on_edit(panel, "1"))
        panel.session.prepare_model.assert_called_once()
        self.assertTrue(panel.preparation_error)

    def test_manual_prepare_allows_guarded_wait_without_enabling_ai(self):
        for documents in (None, Mock(busy=False)):
            panel = self.idle_panel()
            panel.documents = documents
            panel.cancel_preparation.return_value = False
            panel.ai.get.return_value = False
            Panel.toggle_preparation(panel)
            panel.session.prepare_model.assert_called_once_with(helpers=documents is None, allow_wait=True)
            panel.ai.set.assert_not_called()
            self.assertIs(panel.preparing, panel.session.prepare_model.return_value)
            self.assertFalse(panel.resume_on_insert)

    def test_manual_release_never_arms_idle_restart(self):
        panel = self.idle_panel()
        panel.documents = None
        panel.session.release_at = 20
        panel.cancel_preparation.return_value = False
        Panel.toggle_preparation(panel)
        panel.executor.submit.assert_called_once_with(panel.session.release_model)
        panel.release_job = None
        panel.session.release_at = None
        self.assertTrue(Panel.on_edit(panel, "1"))
        panel.session.prepare_model.assert_not_called()

    def test_prepare_on_enable_is_strictly_opt_in(self):
        panel = Mock(closing=False, busy=False, release_job=None)
        panel.start_preparation.side_effect = lambda: Panel.start_preparation(panel)
        panel.session.config = self.config
        panel.session.release_at = None
        panel.session.models.busy = False
        panel.session.models.failed.is_set.return_value = False
        panel.ai.get.return_value = True
        Panel.change_ai(panel)
        panel.session.task_badge.prepare.assert_called_once_with()
        panel.session.prepare_model.assert_not_called()
        panel.session.task_badge = None
        server = self.config["ollama"]
        self.assertFalse(server.pop("prepare_on_enable", False))
        validate_config(self.config)
        Panel.change_ai(panel)
        panel.session.prepare_model.assert_not_called()
        server["prepare_on_enable"] = 1
        with self.assertRaisesRegex(ValueError, "prepare_on_enable"):
            validate_config(self.config)
        server["prepare_on_enable"] = True
        panel.session.release_at = 1
        Panel.change_ai(panel)
        panel.session.prepare_model.assert_not_called()
        panel.session.release_at = None
        Panel.change_ai(panel)
        panel.session.prepare_model.assert_called_once_with(allow_wait=True)
        panel.ai.get.return_value = False
        Panel.change_ai(panel)
        panel.cancel_preparation.assert_called_once_with()

    def setUp(self):
        self.config = load_config(CONFIG)
        self.client = FakeOllama(self.config)
        self.tags = self.config["roles"]["reflex_router"]["candidates"]

    def test_policy_order_and_remote_exclusion(self):
        server = Mock()
        server.models.return_value = {self.tags[2]: {}, self.tags[1]: {"remote_model": "external"},
                                      self.tags[0]: {}, "unrequested": {}}
        self.assertEqual(inventory(server, self.config)["reflex_router"], [self.tags[0], self.tags[2]])
        server.models.assert_called_once_with("tags")
        server.call.assert_not_called()

    def test_inventory_is_not_admission_and_logs_only_counts(self):
        queue, stop = SimpleQueue(), ModelStop()
        with patch("skyfall.panel.Ollama", return_value=self.client) as factory:
            scan_inventory(self.config, stop, queue)
        self.assertEqual(factory.call_args.args[0]["timeout_s"], 1)
        self.assertEqual(self.client.calls, [("tags", None)])
        rows = []
        panel = SimpleNamespace(inventory_results=queue, session=SimpleNamespace(run=SimpleNamespace(emit=rows.append)))
        Panel.inventory_update(panel)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["matches"], 3)
        self.assertIn("3 router matches", panel.inventory_note)
        for row in rows:
            self.assertEqual(public_row({**row, "candidate": "sensitive"}), row)
        self.assertNotIn(self.tags[0], str(rows))

    def test_no_start_on_close_or_opt_out(self):
        for closed, enabled in ((True, True), (False, False)):
            self.config["ollama"]["panel_inventory"] = enabled
            with patch("skyfall.panel.Thread") as worker:
                Panel.start_inventory(SimpleNamespace(closing=closed, session=SimpleNamespace(config=self.config)))
                worker.assert_not_called()
        queue, stop = SimpleQueue(), ModelStop()
        stop.stop()
        with patch("skyfall.panel.Ollama") as client:
            scan_inventory(self.config, stop, queue)
            client.assert_not_called()
        self.assertTrue(queue.empty())

    def test_offline_is_advisory(self):
        queue = SimpleQueue()
        with patch("skyfall.panel.Ollama.models", side_effect=ProbeError("unavailable")):
            scan_inventory(self.config, ModelStop(), queue)
        self.assertIsNone(queue.get_nowait())

    def test_invalid_inventory_fails_closed(self):
        client = Ollama(self.config["ollama"])
        for endpoint in ("tags", "ps"):
            for models in ([{"name": ""}], [{"name": "x"}, {"name": "x"}]):
                with patch.object(client, "call", return_value={"models": models}):
                    with self.assertRaisesRegex(ProbeError, "bad_inventory"):
                        client.models(endpoint)
        with patch("skyfall.ollama.http.client.HTTPConnection") as connection:
            reply = connection.return_value.getresponse.return_value.__enter__.return_value
            reply.status, reply.length = 200, 0
            reply.read.return_value = b'{"models":[{"name":"busy"}],"models":[]}'
            with self.assertRaises(ProbeError):
                client.models("ps")

    def test_bad_first_sample_is_unloaded_without_second_generation(self):
        self.client.spill.add(self.tags[0])
        self.client.bad_json.add(self.tags[1])
        rows = []
        selected = sweep(self.client, self.config, rows.append)
        self.assertEqual(selected["reflex_router"], self.tags[2])
        for row in rows[:2]:
            self.assertIsNone(row["probe_ms"])
            self.assertIsNotNone(row["cold_ms"])
        requests = [b for op, b in self.client.calls if op == "generate"]
        self.assertEqual([b["keep_alive"] for b in requests[:4]], ["30s", 0, "30s", 0])
        self.assertFalse(self.client.running)

    def test_inventory_only_doctor_no_generation_even_with_auto_pull(self):
        with TemporaryDirectory() as temp, chdir(temp), redirect_stdout(StringIO()):
            self.config["ollama"]["auto_pull"] = True
            self.client.tags.clear()
            Path("config.yaml").write_text(json.dumps(self.config))
            with patch("skyfall.cli.panel_client", return_value=self.source()):
                self.assertEqual(main(["doctor"]), 0)
            self.assertEqual(self.client.calls, [("tags", None)])

    def test_bench_uses_the_same_reserved_private_source_without_pulls(self):
        with TemporaryDirectory() as temp, chdir(temp), redirect_stdout(StringIO()):
            self.client.tags.clear()
            with patch("skyfall.cli.panel_client", return_value=self.source()):
                self.assertEqual(main(["bench", "--config", str(CONFIG)]), 2)
            self.assertEqual(self.client.calls, [("tags", None)])

    @contextmanager
    def source(self):
        try:
            yield self.client
        finally:
            self.assertFalse(self.client.running)
            with self.assertRaisesRegex(ProbeError, "probe_busy"):
                with probe_lock(Path.cwd()):
                    self.fail("diagnostic slot released early")

    def test_both_sweep_commands_use_same_guarded_source(self):
        with TemporaryDirectory() as temp, chdir(temp), redirect_stdout(StringIO()):
            for command in (["start"], ["doctor", "--probe"]):
                with patch("skyfall.cli.panel_client", return_value=self.source()):
                    self.assertEqual(main([*command, "--config", str(CONFIG)]), 0)
            self.assertEqual(len(list(Path("artifacts/runs").glob("*/run.jsonl"))), 2)
            source = MagicMock()
            with probe_lock(Path.cwd()), patch("skyfall.cli.panel_client", return_value=source):
                self.assertEqual(main(["doctor", "--probe", "--config", str(CONFIG)]), 2)
            source.__enter__.assert_not_called()
