"""Mock Windows queue only. Never register a desktop hotkey during tests."""

import ctypes as c
from queue import Empty, Queue
from threading import Event, get_ident
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import voice_shortcut as shortcut


class FakeWindows:
    def __init__(self):
        self.queue = Queue()
        self.keys = {key: 0x8000 for key in shortcut._CHORD}
        self.hwnd = 0x123400005678 if c.sizeof(c.c_void_p) == 8 else 0x1234
        self.now = 0x100000040
        self.handled = self.packet = None
        self.calls = []
        self.allowed = True
        self.closed = Event()

    def RegisterHotKey(self, *args):
        self.calls.append(("register", get_ident(), args))
        return self.allowed

    def UnregisterHotKey(self, *args):
        self.calls.append(("unregister", get_ident(), args))
        return True

    def CreateEventW(self, *args):
        return self.hwnd + 1

    def CloseHandle(self, handle):
        self.closed.set()
        return True

    def SetEvent(self, handle):
        self.queue.put((0, None, None))
        return True

    def MsgWaitForMultipleObjectsEx(self, count, handles, timeout, flags, mode):
        if self.handled:
            self.handled.set()
            self.handled = None
        try:
            result, self.packet, self.handled = self.queue.get(timeout=timeout / 1000)
        except Empty:
            return 258
        return result

    def PeekMessageW(self, message, hwnd, low, high, remove):
        if not self.packet or not remove:
            return False
        for key, value in self.packet.items():
            setattr(message._obj, key, value)
        return True

    def GetAsyncKeyState(self, key):
        return self.keys.get(key, 0)

    def GetForegroundWindow(self):
        return self.hwnd

    def GetTickCount64(self):
        return self.now

    def post(self, **changes):
        done = Event()
        fields = dict(hwnd=None, message=0x312, wParam=shortcut._ID, lParam=0x200003,
                      time=self.now & 0xffffffff)
        fields.update(changes)
        self.queue.put((1, fields, done))
        if not done.wait(2):
            raise AssertionError("worker did not return to its wait")


class SignatureTests(TestCase):
    def test_native_handle_and_message_layout(self):
        user, kernel = Mock(), Mock()
        # Call the undecorated loader so no mock DLL reaches the shared cache.
        with patch.object(c, "WinDLL", create=True, side_effect=[user, kernel]) as load:
            shortcut._api.__wrapped__()
        self.assertEqual([call.args for call in load.call_args_list], [("user32",), ("kernel32",)])
        self.assertIs(user.GetForegroundWindow.restype, c.c_void_p)
        self.assertEqual(user.SetForegroundWindow.argtypes, (c.c_void_p,))
        self.assertIs(user.GetAsyncKeyState.restype, c.c_short)
        self.assertIs(kernel.GetTickCount64.restype, c.c_uint64)
        self.assertIs(kernel.CreateEventW.restype, c.c_void_p)
        self.assertIs(user.MsgWaitForMultipleObjectsEx.argtypes[1], c.POINTER(c.c_void_p))
        self.assertEqual(c.sizeof(shortcut._Message), 48 if c.sizeof(c.c_void_p) == 8 else 32)


class VoiceShortcutTests(TestCase):
    def setUp(self):
        self.win = FakeWindows()
        self.api = self.enterContext(patch.object(shortcut, "_api", return_value=(self.win, self.win)))
        self.listener = shortcut.VoiceShortcut()
        self.addCleanup(self.listener.stop)

    def test_only_registers_on_request_and_unregisters_on_same_thread(self):
        self.assertFalse(self.listener.active)
        self.assertIsNone(self.listener.take())
        self.listener.stop()
        self.api.assert_not_called()
        self.assertTrue(self.listener.start())
        self.assertTrue(self.listener.start())
        self.assertTrue(self.listener.active)
        self.win.post()
        self.listener.stop()
        self.assertFalse(self.listener.active)
        self.assertTrue(self.win.closed.is_set())
        self.assertIsNone(self.listener.take())
        self.listener.stop()
        owner = self.win.calls[0][1]
        self.assertNotEqual(owner, get_ident())
        self.assertEqual(self.win.calls, [
            ("register", owner, (None, shortcut._ID, 0x4003, 0x20)),
            ("unregister", owner, (None, shortcut._ID)),
        ])

    def test_conflict_never_unregisters_another_owner_and_retry_is_explicit(self):
        self.win.allowed = False
        self.assertFalse(self.listener.start())
        self.assertFalse(self.listener.active)
        self.assertTrue(self.win.closed.is_set())
        self.assertEqual(len(self.win.calls), 1)
        self.win.allowed = True
        self.assertTrue(self.listener.start())
        self.win.post()
        self.assertEqual(self.listener.take(), self.win.hwnd)

    def test_press_is_single_use_with_no_repeat_or_backlog(self):
        self.assertTrue(self.listener.start())
        self.win.post()
        self.assertEqual(self.listener.take(), self.win.hwnd)
        self.assertIsNone(self.listener.take())
        self.win.post()
        self.win.now += 80
        self.win.post()
        self.assertIsNone(self.listener.take())
        self.win.now += 1000
        self.win.post(lParam=0x204003)
        self.win.now += 500
        self.win.post()
        self.win.now += 500
        self.assertIsNone(self.listener.take())  # The queued repeat did not refresh the grant.

    def test_timestamp_wrap_and_queue_age(self):
        self.assertTrue(self.listener.start())
        self.win.post(time=(self.win.now - 1001) & 0xffffffff)
        self.assertIsNone(self.listener.take())
        self.win.post(time=0xfffffff0)  # 80 ms before now, across the DWORD wrap.
        self.win.now += 919
        self.assertEqual(self.listener.take(), self.win.hwnd)
        self.win.post(time=(self.win.now - 400) & 0xffffffff)
        self.win.now += 600
        self.assertIsNone(self.listener.take())

    def test_rejects_unrelated_messages_and_mismatched_chord(self):
        self.assertTrue(self.listener.start())
        for override in (dict(hwnd=1), dict(wParam=12), dict(lParam=0x200007), dict(lParam=0x210003),
                         dict(message=0x111), dict(time=self.win.now+50)):
            self.win.post(**override)
            self.assertIsNone(self.listener.take())
        for key in shortcut._CHORD + shortcut._BLOCK:
            self.win.keys[key] = self.win.keys.get(key, 0) ^ 0x8000
            self.win.post()
            self.assertIsNone(self.listener.take())
            self.win.keys[key] ^= 0x8000
        self.win.post()
        self.assertEqual(self.listener.take(), self.win.hwnd)

    def test_changed_focus_consumes_press_and_failure_drops_grant(self):
        self.assertTrue(self.listener.start())
        self.win.post()
        self.win.hwnd += 1
        self.assertIsNone(self.listener.take())
        self.win.hwnd -= 1
        self.assertIsNone(self.listener.take())
        self.win.now += 1300
        self.win.post()
        self.win.queue.put((0xffffffff, None, None))  # WAIT_FAILED
        self.assertTrue(self.win.closed.wait(2))
        self.assertFalse(self.listener.active)
        self.assertIsNone(self.listener.take())

    def test_ready_uses_only_high_bit_for_each_key(self):
        self.win.keys = {key: 1 for key in (0x11, 0x12, 0x20, 0x1B, 0x10, 0x5B, 0x5C)}
        self.assertTrue(shortcut.ready_for_voice())
        for key in self.win.keys:
            self.win.keys[key] = -32767
            self.assertFalse(shortcut.ready_for_voice())
            self.win.keys[key] = 1
        self.win.keys[0x41] = -32768
        self.assertTrue(shortcut.ready_for_voice())

    def test_stop_between_hotkey_and_prompt_cannot_become_a_retry(self):
        self.assertTrue(self.listener.start())
        self.win.post()
        self.assertIs(shortcut.ready_for_voice(), False)
        self.win.keys[0x1B] = -32768
        self.assertIsNone(self.listener.take())
        self.assertIsNone(shortcut.ready_for_voice())
        self.win.keys.clear()
        self.assertTrue(shortcut.ready_for_voice())
        self.assertIsNone(self.listener.take())

    def test_focus_requires_the_requested_window_and_success(self):
        setter = self.win.SetForegroundWindow = Mock(return_value=True)
        for invalid in (True, -1, 0, 1 << 64, None):
            self.assertFalse(shortcut.bring_forward(invalid))
        setter.assert_not_called()
        self.assertTrue(shortcut.bring_forward(self.win.hwnd))
        setter.assert_called_once_with(self.win.hwnd)
        self.assertFalse(shortcut.bring_forward(self.win.hwnd + 1))
        setter.return_value = False
        self.assertFalse(shortcut.bring_forward(self.win.hwnd))

    def test_missing_windows_api_fails_closed(self):
        self.api.side_effect = OSError()
        self.assertFalse(self.listener.start())
        self.assertFalse(self.listener.active)
        self.assertFalse(shortcut.ready_for_voice())
        self.assertFalse(shortcut.bring_forward(self.win.hwnd))

    def test_signal_failure_still_joins_and_unregisters(self):
        self.win.SetEvent = Mock(side_effect=OSError())
        self.assertTrue(self.listener.start())
        self.listener.stop()
        self.assertFalse(self.listener.active)
        self.assertTrue(self.win.closed.is_set())
        self.assertEqual([call[0] for call in self.win.calls], ["register", "unregister"])
