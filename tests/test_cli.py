from contextlib import redirect_stderr, redirect_stdout, chdir
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from skyfall.audit import packet
from skyfall.cli import main
from skyfall.ollama import ProbeError

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


class CliTests(unittest.TestCase):
    def test_packet_omits_untrusted_content(self):
        event = dict(event="probe", role="reflex_router", candidate="private-tag",
                     selected_model="private-tag", rank=2, status="private-error",
                     cold_ms="private-prompt", load_ms=3.5, probe_ms=100, vram_spill=False,
                     password="private-password")
        with patch("skyfall.audit.git", side_effect=[b"HEAD", b"2\t0\tprivate-path\0"]):
            report = packet([event])
        self.assertNotIn("private", report)
        self.assertIn("file 01   +2 -0", report)
        self.assertIn('"selected_model":2', report)

    def test_start_and_doctor_probe_write_diagnostics_when_offline(self):
        with (TemporaryDirectory() as temp, chdir(temp), redirect_stdout(StringIO()),
              patch("skyfall.local.offline", return_value=False),
              patch("skyfall.ollama.Ollama.call", side_effect=ProbeError("unavailable")) as call):
            for args in ([], ["doctor", "--probe", "--packet"]):
                self.assertEqual(main([*args, "--config", str(CONFIG)]), 2)
            self.assertEqual(call.call_count, 2)
            call.assert_called_with("tags")
            logs = list(Path("artifacts/runs").glob("*/run.jsonl"))
            self.assertEqual(len(logs), 2)
            self.assertEqual(json.loads(logs[0].read_text())["status"], "unavailable")
            self.assertIn("unavailable", Path("artifacts/critic_packet.md").read_text(encoding="utf-8"))

    def test_lab_requires_branch_and_cannot_contact_ollama(self):
        with (TemporaryDirectory() as temp, chdir(temp), redirect_stdout(StringIO()),
              redirect_stderr(StringIO()), patch("skyfall.cli.branch") as branch,
              patch("skyfall.ollama.Ollama.call") as call):
            args = ["lab", "--config", str(CONFIG), "--cycles", "2"]
            for name in ("main", "topic/a", ""):
                branch.return_value = name
                with self.assertRaises(SystemExit):
                    main(args)
            branch.return_value = "lab/offline"
            with self.assertRaises(SystemExit):
                main(args + ["--pull"])
            self.assertEqual(main(args), 0)
            call.assert_not_called()
            path = next(Path("artifacts/runs").glob("*/run.jsonl"))
            self.assertEqual(len(path.read_text().splitlines()), 7)
