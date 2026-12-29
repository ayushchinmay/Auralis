import ctypes
import sys
from threading import Event, current_thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.audit import packet, public_row, timings
from skyfall.interruption import ApprovalStop, DispatchGuard, HandoffStop
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.tabs import Strip, WinTabs, sequence


class HandoffStopTests(unittest.TestCase):
    def test_focus_may_move_but_input_latches_stop(self):
        stop = ApprovalStop()
        api = Mock()
        def sample(buffer):
            buffer._obj[1] = tick
            return True
        api.GetLastInputInfo.side_effect = sample
        with patch("skyfall.interruption.ctypes.WinDLL", create=True, return_value=api):
            tick = 2**32 - 1
            waiting = HandoffStop(stop, tick)
            self.assertFalse(waiting.is_set())
            tick = 0
            self.assertTrue(waiting.is_set())
            self.assertTrue(stop.is_set())
            self.assertTrue(waiting.is_set())
        api.GetForegroundWindow.assert_not_called()
        self.assertEqual(api.GetLastInputInfo.call_count, 2)

    def test_missing_input_and_stop_both_end_observation(self):
        with patch("skyfall.interruption.ctypes.WinDLL", create=True) as load:
            stop = Event()
            stop.set()
            self.assertTrue(HandoffStop(stop, 1).is_set())
            load.assert_not_called()
            load.return_value.GetLastInputInfo.return_value = False
            stop = Event()
            self.assertTrue(HandoffStop(stop, 1).is_set())
            self.assertTrue(stop.is_set())


class ApprovalStopTests(unittest.TestCase):
    def test_stop_stays_latched_until_native_guard_closes(self):
        stop = ApprovalStop()
        with patch("skyfall.interruption.Thread"), patch("skyfall.interruption.StopSignal") as factory, \
                patch("skyfall.interruption.input_reader", return_value=lambda: (1, 2)):
            signal = factory.return_value
            with DispatchGuard((1, 2), stop) as guard:
                stop.set()
                signal.set.assert_called_once()
                stop.clear()
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    guard.check()
            signal.close.assert_called_once()
            signal.set.reset_mock()
            stop.clear()
            self.assertFalse(stop.is_set())
            stop.set()
            signal.set.assert_not_called()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                with DispatchGuard((1, 2), stop):
                    self.fail("pre-cancelled guard entered")
            self.assertEqual(signal.close.call_count, 2)
            stop.clear()
            self.assertFalse(stop.is_set())

    @unittest.skipUnless(sys.platform == "win32", "Windows kernel event")
    def test_native_stop_while_watcher_is_blocked(self):
        stop, blocked, release = ApprovalStop(), Event(), Event()
        owner = current_thread()

        def sample():
            if current_thread() is not owner:
                blocked.set()
                release.wait(3)
            return (1, 2)

        with patch("skyfall.interruption.input_reader", return_value=sample):
            with DispatchGuard((1, 2), stop) as guard:
                try:
                    self.assertTrue(blocked.wait(1))
                    wait = guard.signal.api.WaitForSingleObject
                    handle = ctypes.c_void_p(guard.signal.handle)
                    self.assertEqual(wait(handle, 0), 258)
                    stop.set()
                    self.assertEqual(wait(handle, 0), 0)
                    self.assertFalse(guard.cancelled)
                finally:
                    release.set()


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.s = Session({"safety": {"max_batch": 4, "step_pause_ms": 0}}, Mock())
        self.addCleanup(self.s.close)

    def test_relative_positions_are_evaluated_in_order(self):
        self.assertEqual(sequence("next tab then previous tab then tab 3", 3, Strip(5, 5)), (1, 5, 3))
        self.assertEqual(sequence("the second tab THEN last tab", 3, Strip(5, 1)), (2, 5))

    def test_no_partial_dispatch_or_inference(self):
        for text in ("next tab then delete", "tab 2 then tab 99", "tab 2 then undo", "then",
                     "circle tab 2 then last tab", "next then last then first then next then previous",
                     "tab 2 then tab 2", "tab 2 then \ntab 3", "tab 2 then please paste", "tab 1 then 2"):
            with self.subTest(text=text), patch.object(self.s, "_suggest") as ai:
                with self.assertRaises(ProbeError):
                    self.s.preview(text, True)
                self.assertIsNone(self.s.pending)
                self.assertEqual(self.s.backend.read(), Strip(5, 1))
                ai.assert_not_called()

    def test_consume_one_proposal_restore_start_and_reapprove_replay(self):
        result = self.s.preview("next tab then tab 4 then previous", False)
        self.assertEqual(result["targets"], (2, 4, 3))
        proposal = self.s.pending
        result["targets"] = (4, 5)
        self.assertEqual(self.s.backend.read().active, 1)
        self.assertEqual(self.s.confirm(proposal).active, 3)
        with self.assertRaises(ProbeError):
            self.s.confirm(proposal)
        with self.assertRaisesRegex(ProbeError, "replay_stale"):
            self.s.preview("replay", False)
        self.s.preview("undo", False)
        self.assertEqual(self.s.confirm(self.s.pending).active, 1)
        with patch.object(self.s, "_suggest") as model:
            replay = self.s.preview("replay", True)
            self.assertTrue(replay["replayed"])
            self.assertEqual(replay["targets"], (2, 4, 3))
            self.assertEqual(self.s.backend.active, 1)
            self.assertEqual(self.s.confirm(self.s.pending).active, 3)
            model.assert_not_called()
        self.s.attach(None)
        self.assertIsNone(self.s.last_route)

    def test_stop_latches_without_automatically_reversing_user_input(self):
        for n in (0, 1, 2):
            self.s.attach(None)
            self.s.preview("tab 2 then last tab then first tab", False)
            stop = Event()
            if n == 0:
                stop.set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.s.confirm(self.s.pending, stop=stop, progress=lambda _, i, total: stop.set() if i == n else None)
            self.assertEqual(self.s.backend.active, (1, 2, 5)[n])
            self.assertIsNone(self.s.pending)
            self.assertIsNone(self.s.last_route)
            self.assertEqual(self.s.completed, n)
            if n:
                self.s.preview("undo", False)
                self.assertEqual(self.s.confirm(self.s.pending).active, 1)

    def test_abort_when_starting_view_changes(self):
        self.s.preview("tab 2 then last tab", False)
        self.s.backend.active = 4
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.s.confirm(self.s.pending)
        self.assertEqual(self.s.backend.active, 4)

    def test_final_stop_blocks_promotion_even_after_verified_selection(self):
        self.s.preview("tab 2 then tab 3", False)
        stop = Event()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.s.confirm(self.s.pending, stop=stop,
                           progress=lambda _, i, total: stop.set() if i == total else None)
        self.assertEqual((self.s.backend.active, self.s.completed), (3, 2))
        self.assertIsNone(self.s.last_route)
        self.assertTrue(self.s.can_undo)
        self.s.preview("undo", False)
        self.assertEqual(self.s.confirm(self.s.pending).active, 1)

    def test_unarmed_expired_nested_and_reused_guards_fail_closed(self):
        from skyfall.linux_input import X11Boundary, X11Guard
        b = Mock(spec=X11Boundary)
        b.used = False
        native = DispatchGuard((1, 2))
        with self.assertRaisesRegex(ProbeError, "tabs_input_unavailable"):
            native.check()
        with (patch("skyfall.interruption.input_reader", return_value=lambda: (1, 2)),
              patch("skyfall.interruption.StopSignal") as signal):
            for guard in (native, X11Guard(b)):
                with guard:
                    with self.assertRaisesRegex(ProbeError, "tabs_input_unavailable"), guard:
                        self.fail("nested")
                    guard.check()
                with self.assertRaisesRegex(ProbeError, "tabs_input_unavailable"), guard:
                    self.fail("reused")
            with self.assertRaisesRegex(ProbeError, "tabs_input_unavailable"):
                native.check()
            signal.assert_called_once()
            signal.return_value.close.assert_called_once()
            b.close.assert_called_once()

    def test_stop_inside_timestamp_read_is_latched_before_return(self):
        stop = Event()
        reader = Mock(side_effect=lambda: stop.set() or (1, 2))
        with (patch("skyfall.interruption.input_reader", return_value=reader),
              patch("skyfall.interruption.StopSignal") as signal,
              self.assertRaisesRegex(ProbeError, "tabs_cancelled"), DispatchGuard((1, 2), stop)):
            self.fail("late stop ignored")
        signal.return_value.set.assert_called_once()
        signal.return_value.close.assert_called_once()

    def test_only_verified_replay_gets_reviewed_pause(self):
        safety = self.s.config["safety"]
        safety.update(step_pause_ms=800, replay_pause_ms=400)
        with patch.object(DispatchGuard, "dwell") as dwell:
            self.s.preview("tab 2 then tab 3", False)
            self.s.confirm(self.s.pending)
            dwell.assert_called_once_with(.8)
            self.s.preview("undo", False)
            self.s.confirm(self.s.pending)
            replay = self.s.preview("replay", True)
            self.assertEqual(replay["replay_pause_ms"], 400)
            replay["replay_pause_ms"] = safety["replay_pause_ms"] = 300
            self.s.confirm(self.s.pending)
            dwell.assert_called_with(.4)
            self.assertEqual(dwell.call_count, 2)

    def test_interrupted_replay_drops_route_but_preserves_undo(self):
        self.s.preview("tab 2 then tab 3", False)
        self.s.confirm(self.s.pending)
        self.s.preview("undo", False)
        self.s.confirm(self.s.pending)
        self.s.preview("replay", False)
        stop = Event()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.s.confirm(self.s.pending, stop=stop, progress=lambda *_: stop.set())
        self.assertTrue(self.s.can_undo)
        self.assertIsNone(self.s.last_route)
        self.s.preview("undo", False)
        self.assertEqual(self.s.confirm(self.s.pending).active, 1)
        with self.assertRaisesRegex(ProbeError, "replay_stale"):
            self.s.preview("replay", False)

    def test_clearing_external_stop_cannot_rearm_a_guard(self):
        from skyfall.linux_input import X11Boundary, X11Guard
        boundary = Mock(spec=X11Boundary)
        boundary.used = False
        for guard in (DispatchGuard(None), X11Guard(boundary)):
            with guard:
                guard.stop.set()
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    guard.check()
                guard.stop.clear()
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    guard.dwell(0)

    def test_guard_never_rearms_or_observes_a_key_identity(self):
        for sample in ((13, 20), (12, 21), ProbeError("tabs_input_unavailable")):
            observed = Mock(side_effect=[(12, 20), sample, (12, 20)])
            signal = Mock()
            with (patch("skyfall.interruption.input_reader", return_value=observed),
                  patch("skyfall.interruption.StopSignal", return_value=signal),
                  patch("skyfall.interruption.Thread"),
                  DispatchGuard((12, 20)) as guard):
                for _ in range(2):
                    with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                        guard.check()
                signal.set.assert_called()
                self.assertTrue(guard.stop.is_set())
            signal.close.assert_called_once()
            self.assertEqual(observed.call_count, 2)

    def test_watcher_can_wake_pause_while_consumer_sleeps(self):
        tick = Event()
        def reader():
            return (int(tick.is_set()), 20)
        with (patch("skyfall.interruption.input_reader", return_value=reader),
              patch("skyfall.interruption.StopSignal") as signal,
              DispatchGuard((0, 20)) as guard):
            tick.set()
            self.assertTrue(guard.stop.wait(1))
            with self.assertRaisesRegex(ProbeError, "cancelled"):
                guard.dwell(10)
        signal.return_value.set.assert_called()

    def test_guard_protocol_rejects_injected_data_before_write(self):
        guard = SimpleNamespace(boundary=(7, 8), signal=SimpleNamespace(key="a"*32), check=Mock())
        process = Mock()
        bridge = WinTabs(process, lambda: "selected 3")
        for value in ((), ("undo", 1), (True,), ("1\nselect 2",), (1,)*17, [3]):
            with self.assertRaises(ProbeError):
                bridge.guarded(value, 0, guard)
        with self.assertRaises(ProbeError):
            bridge.guarded((3,), True, guard)
        process.stdin.write.assert_not_called()
        self.assertEqual(bridge.guarded((2, 3), 1, guard), 3)
        process.stdin.write.assert_called_once_with(b"guard " + b"a"*32 + b" 7 8 1 2,3\n")
        guard.signal.key = "x"*32
        with self.assertRaises(ProbeError):
            bridge.guarded((3,), 0, guard)
        self.assertEqual(process.stdin.write.call_count, 1)

    def test_no_late_native_acknowledgement_can_be_reused(self):
        child = Mock()
        child.poll.return_value = None
        bridge = WinTabs(child, Mock(side_effect=[ProbeError("native_timeout"), "view 5 3"]))
        with self.assertRaisesRegex(ProbeError, "native_timeout"):
            bridge.read()
        child.kill.assert_called_once()
        with self.assertRaisesRegex(ProbeError, "tabs_provider"):
            bridge.read()
        self.assertEqual(child.stdin.write.call_count, 1)

    def test_audit_contains_only_verified_counts(self):
        row = dict(event="batch", status="interrupted", completed=2, steps=3, batch_ms=99999,
                   destinations="secret", event_key="private")
        self.assertEqual(public_row(row), dict(event="batch", status="interrupted", completed=2, steps=3))
        self.assertEqual(timings([row]), {})
        with patch("skyfall.audit.redacted_diff", return_value=""):
            report = packet([row])
        self.assertNotIn("secret", report)
        self.assertNotIn("private", report)
