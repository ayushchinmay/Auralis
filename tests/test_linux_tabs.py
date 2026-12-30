"""No desktop, process inspection or X11 dependency is needed here."""

from dataclasses import replace
import json
import socket
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock, patch

from skyfall.audit import LINUX_TAB_METRICS, public_row, timings
from skyfall.linux_input import X11Boundary, X11Guard
from skyfall.linux_tabs import Snapshot, X11Tabs
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.tabs import Strip


def boundary():
    monitor = X11Boundary.__new__(X11Boundary)
    monitor.connection = Mock()
    monitor.focus = object()
    monitor.connection.get_input_focus.return_value.focus = monitor.focus
    monitor.connection.pending_events.return_value = 0
    monitor.used = monitor.failed = False
    monitor.started = time.monotonic()
    return monitor


class GuardTest(unittest.TestCase):
    def test_pause_cancels_without_consuming_input_or_waiting_for_another_reply(self):
        for mode in ("event", "closed", "invalid"):
            b = boundary()
            with self.subTest(mode=mode):
                receiver, sender = socket.socketpair()
                with receiver, sender, X11Guard(b) as guard:
                    display = b.connection
                    display.fileno.side_effect = receiver.fileno
                    if mode == "event":
                        sender.sendall(b"x")
                    elif mode == "closed":
                        sender.close()
                    else:
                        receiver.close()
                    with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                        guard.dwell(.1)
                    self.assertTrue(guard.cancelled and guard.stop.is_set())
                    with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                        guard.check()
                    self.assertEqual(display.get_input_focus.call_count, 2)
                    display.next_event.assert_not_called()
                    if mode == "event":
                        self.assertEqual(receiver.recv(1), b"x")

    def test_quiet_pause_preserves_duration_and_revalidates_before_return(self):
        b = boundary()
        receiver, sender = socket.socketpair()
        with receiver, sender, X11Guard(b) as guard:
            b.connection.fileno.side_effect = receiver.fileno
            start = time.monotonic()
            guard.dwell(.025)
            self.assertGreaterEqual(time.monotonic()-start, .025)
            self.assertEqual(b.connection.get_input_focus.call_count, 3)
            self.assertFalse(guard.stop.is_set())

    def test_input_failure_focus_expiry_and_event_presence_deny_without_reading_keys(self):
        for reason in ("expired", "changed", "events", "failure", "socket"):
            with self.subTest(reason=reason):
                b = boundary()
                display = b.connection
                if reason == "expired":
                    b.started -= 31
                elif reason == "changed":
                    display.get_input_focus.return_value.focus = object()
                elif reason == "events":
                    display.pending_events.return_value = 1
                elif reason == "failure":
                    b._fail()
                else:
                    display.pending_events.side_effect = OSError
                guard = X11Guard(b)
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"), guard:
                    self.fail("allowed dispatch")
                self.assertTrue(guard.stop.is_set())
                display.next_event.assert_not_called()
                display.close.assert_called_once()
                b.close()
                with self.assertRaisesRegex(ProbeError, "tabs_input_unavailable"):
                    X11Guard(b)

    def test_stop_during_round_trip(self):
        b = boundary()
        with X11Guard(b) as guard:
            b.connection.pending_events.side_effect = lambda: guard.stop.set() or 0
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.dwell(.01)

    def test_external_stop_while_socket_is_quiet(self):
        b = boundary()
        with X11Guard(b) as guard:
            def wait(read, write, errors, timeout):
                self.assertEqual((read, write, errors), ([b.connection], [], [b.connection]))
                self.assertTrue(0 < timeout <= .002)
                guard.stop.set()
                return [], [], []
            with patch("skyfall.linux_input.select.select", side_effect=wait) as blocked:
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    guard.dwell(.8)
            blocked.assert_called_once()
            self.assertTrue(guard.cancelled)
            b.connection.next_event.assert_not_called()

    def test_subscription_or_panel_focus_error_closes_connection(self):
        with patch("skyfall.linux_input.local_display") as display, patch.object(
                X11Boundary, "_subscribe", side_effect=RuntimeError("sensitive")):
            with self.assertRaisesRegex(ProbeError, "^tabs_input_unavailable$"):
                X11Boundary(panel=9)
            display.return_value.close.assert_called_once()


class TabTest(unittest.TestCase):
    def setUp(self):
        self.before = Snapshot(Strip(2, 1), 22, object(), Mock(), (Mock(), Mock()),
                               ((0, 0, 40, 40), (41, 0, 40, 40)))
        b = self.backend = X11Tabs.__new__(X11Tabs)
        b.guide, b.pid, b.display = Mock(), 99, Mock()
        b.observed, b.restore, b.replay = self.before, None, None
        b.api = Mock()
        b._owner = Mock()
        b._snapshot = Mock(return_value=self.before)
        item = self.before.items[1]
        item.get_process_id.return_value = b.pid
        item.get_extents.return_value = SimpleNamespace(x=41, y=0, width=40, height=40)
        item.get_state_set.return_value.contains.side_effect = lambda x: x == b.api.StateType.ENABLED
        item.get_role.return_value = b.api.Role.PAGE_TAB
        strip = self.before.strip
        strip.get_selected_child.return_value = self.before.items[0]
        strip.get_accessible_at_point.return_value = strip.get_child_at_index.return_value = item
        self.guard = X11Guard(boundary())
        self.addCleanup(self.guard.boundary.close)

    def test_grant_is_explicit_and_connection_specific(self):
        session = Session({}, Mock())
        with patch("skyfall.session.os.name", "posix"), patch("skyfall.linux_tabs.X11Tabs") as writable:
            with patch("skyfall.atspi.LinuxTabs") as readonly:
                session.attach(32, writable=1)
                readonly.assert_called_once_with(32, run=session.run)
            session.attach(None, writable=True)
            self.assertIsNone(session.backend)
            writable.assert_not_called()
            session.attach(32, writable=True)
            writable.assert_called_once_with(32, run=session.run)
            self.assertTrue(session.linux_actions)
            session.disconnect()
            self.assertFalse(session.linux_actions)
            writable.return_value.close.assert_called_once()

    def test_approval_binds_to_identity_order_window_and_geometry(self):
        b = self.backend
        for field, value in dict(app=object(), window=23, strip=Mock(),
                                 items=self.before.items[::-1], boxes=self.before.boxes[::-1]).items():
            with self.subTest(field=field):
                b._snapshot.return_value = self.before
                b.prepare((2,))
                b._snapshot.return_value = replace(self.before, **{field: value})
                with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                    b.guarded((2,), 0, self.guard)
                self.assertIsNone(b.approval)
        self.before.strip.select_child.assert_not_called()

    def test_expiry_occlusion_and_replaced_child(self):
        b = self.backend
        with patch("skyfall.linux_tabs.visible_owner", return_value=22) as owner:
            b.prepare((2,))
            b.approval = replace(b.approval, expires=0)
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                b.guarded((2,), 0, self.guard)
            owner.return_value = None
            b.prepare((2,))
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                b.guarded((2,), 0, self.guard)
            owner.return_value = 22
            b.prepare((2,))
            self.before.strip.get_accessible_at_point.return_value = Mock()
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                b.guarded((2,), 0, self.guard)
        self.before.strip.select_child.assert_not_called()

    def test_ambiguous_outcome_is_never_retried(self):
        b = self.backend
        b.prepare((2,))
        self.before.strip.select_child.side_effect = RuntimeError("secret")
        with patch("skyfall.linux_tabs.visible_owner", return_value=22):
            with self.assertRaisesRegex(ProbeError, "^tabs_provider$"):
                b.guarded((2,), 0, self.guard)
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                b.guarded((2,), 0, self.guard)
        self.before.strip.select_child.assert_called_once_with(1)
        self.assertIsNone(b.restore)

    def test_loop_cannot_switch_guard_after_one_step(self):
        b = self.backend
        b.prepare((2, 1))
        after = replace(self.before, view=Strip(2, 2))
        with patch.object(b, "_select", return_value=after) as select:
            self.assertEqual(b.guarded((2, 1), 0, self.guard), 2)
            with X11Guard(boundary()) as other, self.assertRaisesRegex(ProbeError, "tabs_stale"):
                b.guarded((2, 1), 1, other)
            select.assert_called_once()
        self.assertEqual(b.restore, (after, 1))
        self.assertIsNone(b.replay)

    def test_redacted_evidence(self):
        row = dict(event="linux_tabs_lab", status="verified", linux_motion_ms=True,
                   linux_escape_ms=float("inf"), linux_tab_ms=7, pid=2, name="private", key="x")
        self.assertEqual(public_row(row), dict(event="linux_tabs_lab", status="verified", linux_tab_ms=7))
        self.assertFalse(timings([dict(row, status="failed")]))
        path = Path(__file__).resolve().parents[1] / "docs" / "linux-tabs-evidence.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"samples", "metrics"})
        self.assertEqual(data["samples"], [public_row(sample) for sample in data["samples"]])
        self.assertEqual(data["metrics"], timings(data["samples"]))
        self.assertEqual(set(data["metrics"]), set(LINUX_TAB_METRICS))
        for metric in data["metrics"].values():
            self.assertEqual(metric["correct"], 20)
            self.assertEqual(metric["n"], len(data["samples"]))
