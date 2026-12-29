from contextlib import ExitStack, contextmanager
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import tree_standby
from skyfall.ollama import ProbeError


class TreeStandbyTests(TestCase):
    def setUp(self):
        self.run = SimpleNamespace(motion="standard")
        self.closed = Event()
        self.process = Mock()
        self.process.poll.return_value = None
        self.receive = Mock(return_value="ready")
        self.channel = self.process, self.receive

        @contextmanager
        def image(run, name):
            self.assertEqual((run, name), (self.run, "TreeNav"))
            yield "verified"

        @contextmanager
        def child(program, *args, run):
            self.assertEqual((program, args, run), ("verified", ("standby",), self.run))
            try:
                yield self.channel
            finally:
                self.closed.set()

        self.enterContext(patch.object(tree_standby, "compiled_helper", image))
        self.enterContext(patch.object(tree_standby, "helper_process", child))
        self.digest = self.enterContext(patch.object(tree_standby, "tree_image_digest", return_value="first"))
        self.owner = self.enterContext(ExitStack())
        self.stop = Event()

    def prepare(self, timeout=10):
        idle = tree_standby.TreeStandby(self.run)
        idle.delay_seconds = 0
        idle.idle_seconds = timeout
        idle.start()
        self.addCleanup(idle.close)
        self.assertTrue(idle.ready.wait(3))
        self.process.stdin.write.assert_not_called()
        return idle

    def test_repeated_preview_reuses_one_target_free_helper_and_replaces_expired_one(self):
        work = SimpleNamespace(session=SimpleNamespace(run=self.run), tree_standby=None)
        with patch.object(tree_standby.TreeStandby, "delay_seconds", 0):
            tree_standby.prepare(work)
            first = work.tree_standby
            self.addCleanup(first.close)
            self.assertTrue(first.ready.wait(3))
            tree_standby.prepare(work)
            self.assertIs(first, work.tree_standby)
            self.receive.assert_called_once()
            first.close()
            tree_standby.prepare(work)
            second = work.tree_standby
            self.addCleanup(second.close)
            self.assertIsNot(first, second)
            self.assertTrue(second.ready.wait(3))
            self.process.stdin.write.assert_not_called()

    def test_preview_prepares_only_eligible_settings_requests(self):
        from skyfall.panel import Panel
        panel = Mock(busy=False, closing=False, target_image="studio.exe")
        panel.ask_mode.get.return_value = True
        panel.work = Mock(pid=12, handle=45, writable=True)
        panel.pid_text.get.return_value = "12"
        panel.work.known_page.return_value = None
        with patch("skyfall.panel.os", SimpleNamespace(name="nt")), patch.object(tree_standby, "prepare") as prepare:
            for text, ai, expected in (
                ("Where is the buffer size?", False, True),
                ("Find the Units page in settings", False, False),
                ("Find the buffer size setting in preferences", True, True),
                ("Where are Lookahead and Threshold in preferences?", False, True),
                ("Read sample rate and buffer size in preferences", False, False),
                ("Where can I adjust audio volume?", False, False),
                ("Where can I adjust audio volume?", True, True),
                ("Open preferences", False, True),
            ):
                panel.ai.get.return_value = ai
                panel.text.get.return_value = text
                Panel.preview_tree(panel)
                if expected:
                    prepare.assert_called_once_with(panel.work)
                else:
                    prepare.assert_not_called()
                prepare.reset_mock()
            panel.text.get.return_value = "Where is the buffer size?"
            for busy, closing, writable in ((True, False, True), (False, True, True), (False, False, False)):
                panel.busy, panel.closing, panel.work.writable = busy, closing, writable
                Panel.preview_tree(panel)
                prepare.assert_not_called()
        panel.work.navigate_tree.assert_not_called()

    def test_preparation_failure_leaves_normal_launch_available(self):
        work = SimpleNamespace(session=SimpleNamespace(run=self.run), tree_standby=None)
        with patch.object(tree_standby.TreeStandby, "start", side_effect=RuntimeError):
            tree_standby.prepare(work)
        self.assertIsNone(work.tree_standby)

    def test_transfer_once_keeps_locks_until_foreground_dispatch_finishes(self):
        idle = self.prepare()
        self.assertIs(idle.take(self.owner, "verified", self.run, self.stop), self.channel)
        self.assertIsNone(idle.take(self.owner, "verified", self.run, self.stop))
        idle.close()
        self.assertFalse(self.closed.is_set())
        self.owner.close()
        self.assertTrue(self.closed.is_set())

    def test_immediate_dispatch_cancels_delay_before_foreground_compilation(self):
        idle = tree_standby.TreeStandby(self.run)
        idle.delay_seconds = 10
        idle.start()
        self.addCleanup(idle.close)
        idle.cancel_if_deferred()
        self.assertTrue(idle.ready.wait(1))
        self.digest.assert_not_called()
        self.receive.assert_not_called()
        self.assertIsNone(idle.take(self.owner, "verified", self.run, self.stop))

    def test_dispatch_keeps_already_prepared_channel(self):
        idle = self.prepare()
        idle.cancel_if_deferred()
        self.assertIs(idle.take(self.owner, "verified", self.run, self.stop), self.channel)

    def test_rapid_request_cancels_idle_launch_without_waiting(self):
        idle = tree_standby.TreeStandby(self.run)
        idle.delay_seconds = 10
        idle.start()
        self.addCleanup(idle.close)
        self.assertIsNone(idle.take(self.owner, "verified", self.run, self.stop))
        idle.close()
        self.digest.assert_not_called()
        self.receive.assert_not_called()

    def test_expired_process_cannot_receive_a_request(self):
        idle = self.prepare(timeout=.01)
        self.assertTrue(self.closed.wait(2))
        self.assertIsNone(idle.take(self.owner, "verified", self.run, self.stop))

    def test_changed_helper_or_preferences_or_input_abandon_preparation(self):
        for reason in ("image", "motion", "stop", "exit", "invalid", "cancelled"):
            with self.subTest(reason=reason):
                self.closed.clear()
                self.digest.return_value = "first"
                self.process.poll.return_value = None
                self.run.motion = "standard"
                self.stop.clear()
                self.receive.return_value = "invalid" if reason == "invalid" else "ready"
                self.receive.side_effect = ProbeError("control_cancelled") if reason == "cancelled" else None
                idle = self.prepare()
                if reason == "image":
                    self.digest.return_value = "second"
                if reason == "motion":
                    self.run.motion = "instant"
                if reason == "stop":
                    self.stop.set()
                if reason == "exit":
                    self.process.poll.return_value = 1
                self.assertIsNone(idle.take(self.owner, "verified", self.run, self.stop))
                idle.close()
                self.assertTrue(self.closed.is_set())
                self.process.stdin.write.assert_not_called()
