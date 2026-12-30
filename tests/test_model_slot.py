"""No live model, daemon, user input or desktop required."""

from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, patch

import skyfall
from skyfall.audit import Run
from skyfall.config import load_config
from skyfall.ollama import ProbeError, admitted, probe_lock
from skyfall.session import Session
from skyfall.vision import ground
from tests.test_router import CONFIG, ViewerClient


CHILD = """
import os, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from skyfall.ollama import ProbeError, probe_lock
try:
    with probe_lock(Path.cwd()):
        if sys.argv[2] == "exit":
            os._exit(17)
        print("acquired")
except ProbeError as exc:
    print(str(exc))
"""


class ModelSlotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.other = self.root / "other installation"
        self.other.mkdir()
        self.config = load_config(CONFIG)
        self.run = Run(self.root / "test")

    def child(self, mode="normal"):
        package = str(Path(skyfall.__file__).resolve().parents[1])
        return subprocess.run([sys.executable, "-I", "-c", CHILD, package, mode],
                              cwd=self.other, capture_output=True, timeout=10, text=True)

    def test_separate_process_and_directory_and_abrupt_exit(self):
        with probe_lock(self.root):
            blocked = self.child()
            self.assertEqual(blocked.returncode, 0, blocked.stderr)
            self.assertEqual(blocked.stdout.strip(), "probe_busy")
            self.assertFalse((self.other / "probe.lock").exists())
        self.assertEqual(self.child().stdout.strip(), "acquired")
        self.assertEqual(self.child("exit").returncode, 17)
        with probe_lock(self.root):
            pass

    def test_busy_before_daemon_start_and_no_delayed_request(self):
        session = Session(self.config, self.run)
        self.addCleanup(session.close)
        source = MagicMock()
        with probe_lock(self.other), patch("skyfall.session.panel_client", return_value=source):
            handle = session.prepare_model()
            self.assertTrue(handle.done.wait(3))
            self.assertEqual(handle.error, "probe_busy")
            self.assertEqual(session.preview("next tab", True)["target"], 2)
            with self.assertRaisesRegex(ProbeError, "probe_busy"):
                ground(None, self.config, self.run, Mock(), None, source=source)
        session.models.join()
        source.__enter__.assert_not_called()
        self.assertIsNone(session.router)
        self.assertFalse(session.models.failed.is_set())

    def test_lock_held_through_unload_and_server_shutdown_across_threads(self):
        client = ViewerClient(self.config)
        session = Session(self.config, self.run)
        self.addCleanup(session.close)
        seen = []

        @contextmanager
        def source():
            yield client
            self.assertFalse(client.running)
            with self.assertRaisesRegex(ProbeError, "probe_busy"):
                with probe_lock(self.other):
                    self.fail("released before private child shutdown")
            seen.append("stopped")

        with patch("skyfall.session.panel_client", return_value=source()):
            handle = session.prepare_model()
            self.assertTrue(handle.done.wait(3))
            self.assertIsNone(handle.error)
            self.assertTrue(client.running)
            session.release_model()
        self.assertEqual(seen, ["stopped"])
        with probe_lock(self.other):
            pass

    def test_startup_and_cleanup_failure_release_reservation(self):
        for method in ("__enter__", "__exit__"):
            source = MagicMock()
            getattr(source, method).side_effect = ProbeError("unavailable")
            with self.assertRaisesRegex(ProbeError, "unavailable"):
                with admitted(None, self.root, source):
                    pass
            with probe_lock(self.other):
                pass

    def test_contention_does_not_open_a_second_lock_file(self):
        with probe_lock(self.root):
            with self.assertRaisesRegex(ProbeError, "probe_busy"):
                with probe_lock(self.other):
                    self.fail("unexpected admission")
        self.assertFalse((self.other / "probe.lock").exists())

    def test_inaccessible_local_lock_releases_global_slot(self):
        with self.assertRaisesRegex(ProbeError, "probe_busy"):
            with probe_lock(self.root / "missing"):
                self.fail("missing run directory accepted")
        with probe_lock(self.root):
            pass
