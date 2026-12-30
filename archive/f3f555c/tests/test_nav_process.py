"""Only disposable child processes. No desktop actions or accessibility access."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

from skyfall import nav_process
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class NavigationProcessTests(TestCase):
    def setUp(self):
        self.stop = ApprovalStop()
        self.start = [sys.executable, "-I", "-S", "-c"]
        self.enterContext(patch.object(subprocess, "CREATE_NO_WINDOW",
                                       getattr(subprocess, "CREATE_NO_WINDOW", 0), create=True))

    def test_pre_cancelled_does_not_spawn(self):
        self.stop.set()
        with patch.object(subprocess, "Popen") as start, self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            nav_process.run(["unused"], stop=self.stop, timeout=1)
        start.assert_not_called()

    def test_multiple_waits_keep_one_complete_reply(self):
        args = self.start + ["import time;print('open', end='', flush=True);time.sleep(.13);print('ed')"]
        with patch.object(subprocess, "Popen", wraps=subprocess.Popen) as start:
            result = nav_process.run(args, stop=self.stop, timeout=5)
        start.assert_called_once()
        self.assertEqual((result.returncode, result.stdout.strip()), (0, b"opened"))

    def test_timeout_does_not_return_a_partial_reply(self):
        with self.assertRaises(subprocess.TimeoutExpired) as expired:
            nav_process.run(self.start + ["import time;print('opened',flush=True);time.sleep(6)"],
                            stop=self.stop, timeout=.15)
        self.assertEqual(expired.exception.timeout, .15)

    def test_stalled_helper_stops_without_waiting_for_the_route_deadline(self):
        with TemporaryDirectory() as directory, ThreadPoolExecutor(1) as worker:
            ready = Path(directory) / "ready"
            args = self.start + ["import sys,time;print('opened',flush=True);"
                                 "open(sys.argv[1],'xb').close();time.sleep(8)", str(ready)]
            children = []

            class Child(subprocess.Popen):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    children.append(self)

            with patch.object(subprocess, "Popen", Child):
                job = worker.submit(nav_process.run, args, stop=self.stop, timeout=6)
                until = monotonic() + 4
                while not ready.exists() and not job.done() and monotonic() < until:
                    sleep(.01)
                self.stop.set()
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    job.result(timeout=2)
                self.assertTrue(ready.exists())
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].poll())
                self.assertTrue(children[0].stdout.closed)

    def test_classification_gate_precedes_read_and_consumes_only_ready(self):
        calls = []
        args = self.start + ["import sys;sys.stdout.buffer.write(b'ready\\r\\n');sys.stdout.flush();"
                             "assert sys.stdin.buffer.read(1)==b'1';print('2,123,45')"]
        reply = nav_process.run(args, stop=self.stop, timeout=4, on_ready=lambda: calls.append("focus"))
        self.assertEqual(calls, ["focus"])
        self.assertEqual((reply.returncode, reply.stdout.strip()), (0, b"2,123,45"))

    def test_task_manager_grant_requires_a_separate_verified_receipt(self):
        for line in (b"opened 123\r\n", b"present\r\n", b"manager 456\r\n"):
            calls = []
            args = self.start + [f"import sys;sys.stdout.buffer.write({line!r});sys.stdout.flush();"
                                 "assert sys.stdin.buffer.read(1)==b'1';print('2,123,45')"]
            reply = nav_process.run(args, stop=self.stop, timeout=4, on_task=calls.append)
            self.assertEqual(calls, [line[:-2].decode()])
            self.assertEqual((reply.returncode, reply.stdout.strip()), (0, b"2,123,45"))
        for line in (b"ready\r\n", b"opened\r\n", b"opened 0\r\n", b"opened -1\r\n",
                     b"present title\r\n", b"opened 42\n", b"opened 42 43\r\n", b"manager 0\r\n",
                     b"manager 12345678901234567890\r\n", b"manager 4 extra\r\n"):
            with self.subTest(line=line), self.assertRaisesRegex(ProbeError, "named_changed"):
                nav_process.run(self.start + [f"import sys;sys.stdout.buffer.write({line!r});"
                                              "sys.stdout.flush();sys.stdin.buffer.read(1)"],
                                stop=self.stop, timeout=4, on_task=self.fail)

    def test_task_read_withholds_permission_on_cancel_or_stale_receipt(self):
        with TemporaryDirectory() as tmp:
            marker = Path(tmp)/"read"
            args = self.start + ["import sys;print('opened 23',flush=True);"
                                 "assert sys.stdin.buffer.read(1)==b'1';open(sys.argv[1],'xb').close()", str(marker)]
            for cancel in (False, True):
                def authorize(receipt):
                    self.assertEqual(receipt, "opened 23")
                    if not cancel:
                        raise ProbeError("named_changed")
                    self.stop.set()
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled" if cancel else "named_changed"):
                    nav_process.run(args, stop=self.stop, timeout=4, on_task=authorize)
                self.assertFalse(marker.exists())

    def test_task_and_pair_handshakes_cannot_be_combined(self):
        with patch.object(subprocess, "Popen") as start, self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            nav_process.run(["unused"], stop=self.stop, timeout=1, on_ready=self.fail, on_task=self.fail)
        start.assert_not_called()

    def test_failed_classification_never_changes_focus(self):
        for line in (b"first", b"ready", b"ready extra\r\n", b"x"*80):
            with self.subTest(line=line), self.assertRaisesRegex(ProbeError, "named_changed"):
                nav_process.run(self.start + [f"import sys;sys.stdout.buffer.write({line!r})"],
                                stop=self.stop, timeout=4, on_ready=self.fail)

    def test_stalled_classification_times_out_without_focus(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            nav_process.run(self.start + ["import time;time.sleep(6)"], stop=self.stop,
                            timeout=.15, on_ready=self.fail)

    def test_stop_during_focus_withholds_read_grant(self):
        args = self.start + ["import sys;sys.stdout.buffer.write(b'ready\\r\\n');sys.stdout.flush();"
                             "sys.stdin.buffer.read(1)"]
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            nav_process.run(args, stop=self.stop, timeout=4, on_ready=self.stop.set)

    def test_stop_wins_over_late_success(self):
        def late_reply(timeout):
            self.stop.set()
            return b"opened", None

        with patch.object(subprocess, "Popen") as start:
            child = start.return_value.__enter__.return_value
            child.communicate.side_effect = late_reply
            child.poll.return_value = 0
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                nav_process.run(["fixture"], stop=self.stop, timeout=1)
            child.kill.assert_not_called()
