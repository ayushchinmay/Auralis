from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from itertools import product
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import named_window, voice_target
from skyfall.ollama import ProbeError


EDITORS = (
    ("winword", "OpusApp", r"Microsoft Office\root\Office16\WINWORD.EXE"),
    ("excel", "XLMAIN", r"Microsoft Office\root\Office16\EXCEL.EXE"),
    ("powerpnt", "PPTFrameClass", r"Microsoft Office\root\Office16\POWERPNT.EXE"),
    ("pcbnew", "wxWindowNR", r"KiCad\10.0\bin\pcbnew.exe"),
    ("eeschema", "wxWindowNR", r"KiCad\10.0\bin\eeschema.exe"),
)


class VoiceTargetTests(unittest.TestCase):
    def setUp(self):
        self.pid, self.hwnd, self.thread = 80, 501, 17
        self.category = named_window.CHROMIUM
        self.desktop = Mock()
        self.desktop.identity.side_effect = self.identity
        self.desktop.window_class.side_effect = self.window_class
        self.desktop.folder.side_effect = {
            named_window.PROGRAMS: r"C:\Program Files",
            named_window.X86: r"C:\Program Files (x86)",
            named_window.LOCAL: r"C:\Lab\AppData\Local",
        }.get
        self.desktop.enabled.return_value = self.desktop.visible.return_value = True
        self.desktop.owner.return_value = self.desktop.iconic.return_value = 0
        self.desktop.attribute.return_value = 0
        desktop = named_window.Desktop
        self.desktop.uncloaked.side_effect = lambda hwnd: desktop.uncloaked(self.desktop, hwnd)
        self.desktop.restorable.side_effect = lambda hwnd: desktop.restorable(self.desktop, hwnd)
        self.desktop.shown.side_effect = lambda hwnd: desktop.shown(self.desktop, hwnd)
        self.desktop.ready.side_effect = lambda hwnd: desktop.ready(self.desktop, hwnd)
        self.check = Mock()
        self.chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        self.check.image_path.return_value = self.chrome
        self.released = Mock()
        self.guard = SimpleNamespace(stop=Event())
        self.enterContext(patch.object(voice_target, "os", SimpleNamespace(name="nt")))
        self.enterContext(patch.object(named_window, "Desktop", return_value=self.desktop))
        self.bind = self.enterContext(patch.object(voice_target.target, "bind", side_effect=self.binding))
        self.focus = self.enterContext(patch.object(voice_target.named_window, "focus_window"))

    def identity(self, hwnd, pid):
        self.assertEqual(hwnd, self.hwnd)
        pid._obj.value = self.pid
        return self.thread

    def window_class(self, hwnd, name, capacity):
        self.assertEqual(hwnd, self.hwnd)
        name.value = self.category
        return len(self.category)

    @contextmanager
    def binding(self, pid, hwnd):
        self.assertEqual((pid, hwnd), (self.pid, self.hwnd))
        try:
            yield self.check
        finally:
            self.released()

    def capture(self, *, tools=False):
        lease = voice_target.capture(self.hwnd, tools=tools)
        self.assertIsNotNone(lease)
        self.addCleanup(lease.close)
        return lease

    def test_exact_handle_accepts_existing_siblings_without_discovery(self):
        self.desktop.roots.return_value = [(self.pid, self.hwnd, 17), (self.pid, 502, 17)]
        for app, path in (
            ("chrome", self.chrome),
            ("msedge", r"C:\PROGRAM FILES (X86)\Microsoft\Edge\Application\MSEdge.exe"),
            ("code", r"C:\Lab\AppData\Local\Programs\Microsoft VS Code\Code.exe"),
        ):
            with self.subTest(app=app):
                self.check.image_path.return_value = path
                lease = self.capture()
                self.assertEqual((lease.app, lease.pid, lease.handle), (app, self.pid, self.hwnd))
                self.assertNotIn(path.lower(), repr(lease).lower())
                lease.verify(None)
                lease.close()
        self.assertEqual(self.released.call_count, 3)
        self.desktop.roots.assert_not_called()
        self.desktop.enum.assert_not_called()
        self.desktop.activate.assert_not_called()
        self.focus.assert_not_called()

    def test_only_well_formed_windows_handles(self):
        for tools in (None, 1, "yes", []):
            self.assertIsNone(voice_target.capture(self.hwnd, tools=tools))
        for hwnd in (0, -1, True, "501", 501.0, None, 2**64):
            self.assertIsNone(voice_target.capture(hwnd))
        voice_target.os.name = "posix"
        self.assertIsNone(voice_target.capture(self.hwnd))
        voice_target.named_window.Desktop.assert_not_called()

    def test_voice_and_typed_editors_require_their_own_class_path_and_publisher(self):
        for app, self.category, relative in EDITORS:
            for tools, root in product((False, True), (r"C:\Program Files", r"C:\Program Files (x86)")):
                with self.subTest(app=app, root=root, tools=tools):
                    path = root + "\\" + relative
                    self.check.image_path.return_value = path
                    lease = self.capture(tools=tools)
                    self.assertEqual((lease.app, lease.handle, lease.pid), (app, self.hwnd, self.pid))
                    kicad = app in ("pcbnew", "eeschema")
                    publisher = "KICAD SERVICES CORPORATION" if kicad else "Microsoft Corporation"
                    product_name = "kicad eda" if kicad else "microsoft office"
                    with (patch("skyfall.win_trust.locked_image") as lock,
                          patch("skyfall.win_trust.publisher", return_value=publisher) as signed,
                          patch("skyfall.win_trust.version_identity", return_value=(app + ".exe", product_name))):
                        with lease.trusted_image(self.guard.stop):
                            image, = lock.call_args.args
                            self.assertEqual(str(image), path.lower())
                            signed.assert_called_once_with(image, lock.return_value.__enter__.return_value)
                            lease.focus(self.guard)
                            lock.return_value.__exit__.assert_not_called()
                        lock.return_value.__exit__.assert_called_once()
                    lease.close()
        self.assertEqual(self.released.call_count, 20)
        self.desktop.roots.assert_not_called()
        self.desktop.enum.assert_not_called()

    def test_voice_and_typed_capture_reject_mismatched_class_shared_wx_and_untrusted_paths(self):
        for tools, (_, category, relative) in product((False, True), EDITORS):
            with self.subTest(relative=relative, tools=tools):
                self.check.image_path.return_value = "C:\\Program Files\\" + relative
                self.category = "XLMAIN" if category != "XLMAIN" else "OpusApp"
                self.assertIsNone(voice_target.capture(self.hwnd, tools=tools))
                self.category = category
                self.check.image_path.return_value = "C:\\Lab\\AppData\\Local\\" + relative
                self.assertIsNone(voice_target.capture(self.hwnd, tools=tools))
        self.category = named_window.WX
        self.check.image_path.return_value = r"C:\Program Files\Audacity\Audacity.exe"
        self.assertIsNone(voice_target.capture(self.hwnd))
        self.assertIsNone(voice_target.capture(self.hwnd, tools=True))
        self.assertEqual(self.released.call_count, 22)
        self.focus.assert_not_called()

    def test_voice_editor_identity_and_cancellation_are_rechecked_before_focus(self):
        for app, self.category, relative in EDITORS:
            with self.subTest(app=app):
                self.check.image_path.return_value = "C:\\Program Files\\" + relative
                lease = self.capture()
                with patch.object(self, "thread", 99), self.assertRaisesRegex(ProbeError, "named_changed"):
                    lease.focus(self.guard)
                lease = self.capture()
                self.guard.stop.set()
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    lease.focus(self.guard)
                self.guard.stop.clear()
        self.assertEqual(self.released.call_count, 10)
        self.focus.assert_not_called()

    def test_typed_class_is_pinned_across_capture_verification_and_focus(self):
        self.category = "OpusApp"
        word = r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"
        self.check.image_path.side_effect = lambda: setattr(self, "category", "XLMAIN") or word
        self.assertIsNone(voice_target.capture(self.hwnd, tools=True))
        self.check.image_path.side_effect = None
        self.check.image_path.return_value = word
        self.category = "OpusApp"
        lease = self.capture(tools=True)
        self.focus.side_effect = lambda *_: setattr(self, "category", "PPTFrameClass")
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            lease.focus(self.guard)
        self.assertEqual(self.released.call_count, 2)

    def test_typed_signer_and_original_file_are_both_required(self):
        self.category = named_window.WX
        self.check.image_path.return_value = r"C:\Program Files\KiCad\10.0\bin\pcbnew.exe"
        lease = self.capture(tools=True)
        with (patch("skyfall.win_trust.locked_image"),
              patch("skyfall.win_trust.publisher", return_value="Microsoft Corporation") as publisher,
              patch("skyfall.win_trust.version_identity", return_value=("pcbnew.exe", "kicad eda")) as version):
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"), lease.trusted_image(self.guard.stop):
                self.fail("wrong publisher")
            publisher.return_value = "KICAD SERVICES CORPORATION"
            version.return_value = ("eeschema.exe", "kicad eda")
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"), lease.trusted_image(self.guard.stop):
                self.fail("wrong editor")
        self.focus.assert_not_called()

    def test_only_a_post_focus_kicad_check_can_tolerate_an_owned_modal(self):
        self.category = named_window.WX
        self.check.image_path.return_value = r"C:\Program Files\KiCad\10.0\bin\eeschema.exe"
        child = 662
        modal = SimpleNamespace(pid=self.pid, thread=self.thread, category="#32770", owner=self.hwnd)

        def identity(hwnd, pid):
            if hwnd != child:
                return self.identity(hwnd, pid)
            pid._obj.value = modal.pid
            return modal.thread

        def window_class(hwnd, name, size):
            if hwnd != child:
                return self.window_class(hwnd, name, size)
            name.value = modal.category
            return len(modal.category)

        self.desktop.identity.side_effect = identity
        self.desktop.window_class.side_effect = window_class
        self.desktop.owner.side_effect = lambda h, op: {(self.hwnd, 6): child, (child, 4): modal.owner}.get((h, op), 0)
        before = self.capture(tools=True)
        for name, invalid in (("thread", 99), ("pid", 99), ("category", named_window.WX), ("owner", 0)):
            with self.subTest(change=name):
                lease = self.capture(tools=True)
                lease.focus(self.guard)
                with patch.object(self.desktop, "enabled", side_effect=lambda h: h == child):
                    lease.verify(None)
                    with patch.object(modal, name, invalid), self.assertRaisesRegex(ProbeError, "named_changed"):
                        lease.verify(None)
        lease = self.capture(tools=True)
        lease.focus(self.guard)
        with patch.object(self.desktop, "enabled", side_effect=lambda h: h == child):
            self.assertIsNone(voice_target.capture(self.hwnd))
            self.assertIsNone(voice_target.capture(self.hwnd, tools=True))
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                before.verify(None)
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                lease.verify(self.guard.stop)

    def test_reject_missing_identity_wrong_class_and_unavailable_process(self):
        for self.pid, self.thread, self.category in (
            (0, 17, named_window.CHROMIUM), (80, 0, named_window.CHROMIUM),
            (80, 17, "Other"), (80, 17, ""),
        ):
            self.assertIsNone(voice_target.capture(self.hwnd))
        self.bind.assert_not_called()
        self.category = named_window.CHROMIUM
        self.bind.side_effect = ProbeError("tabs_window")
        self.assertIsNone(voice_target.capture(self.hwnd))
        self.bind.assert_called_once_with(self.pid, self.hwnd)

    def test_reject_untrusted_images_and_release_after_partial_capture(self):
        for path in (None, r"C:\Lab\chrome.exe", "code.exe", r"C:\Program Files\VideoLAN\VLC\vlc.exe"):
            self.check.image_path.return_value = path
            self.assertIsNone(voice_target.capture(self.hwnd))
        self.check.image_path.side_effect = OSError()
        self.assertIsNone(voice_target.capture(self.hwnd))
        self.assertEqual(self.released.call_count, 5)

    def test_window_changed_during_capture(self):
        def change_thread():
            self.thread += 1
            return self.chrome

        self.check.image_path.side_effect = change_thread
        self.assertIsNone(voice_target.capture(self.hwnd))
        self.released.assert_called_once()

    def test_verify_rejects_changed_window_even_after_dispatch(self):
        for name, invalid in (("pid", 81), ("thread", 18), ("category", "Other")):
            lease = self.capture()
            with self.subTest(change=name), patch.object(self, name, invalid):
                with self.assertRaisesRegex(ProbeError, "named_changed"):
                    lease.verify(None)
            # A later match cannot revive a failed lease.
            with self.assertRaises(ProbeError):
                lease.focus(self.guard)
        self.focus.assert_not_called()

    def test_minimized_target_needs_explicit_restore_and_current_desktop(self):
        with patch.object(self.desktop, "iconic", return_value=True):
            self.assertTrue(self.desktop.restorable(self.hwnd))
            self.assertFalse(self.desktop.ready(self.hwnd))
            for name, invalid in (("owner", 510), ("enabled", False), ("visible", False), ("attribute", -1)):
                with self.subTest(change=name), patch.object(self.desktop, name, return_value=invalid):
                    self.assertFalse(self.desktop.restorable(self.hwnd))

    def test_ready_required_during_capture_and_verification(self):
        for name, invalid in (("owner", 510), ("enabled", False), ("visible", False),
                              ("iconic", True), ("attribute", -1)):
            lease = self.capture()
            with self.subTest(change=name), patch.object(self.desktop, name, return_value=invalid):
                self.assertIsNone(voice_target.capture(self.hwnd))
                with self.assertRaises(ProbeError):
                    lease.verify(self.guard.stop)

    def test_worker_verification_focus_and_idempotent_release(self):
        lease = self.capture()
        with ThreadPoolExecutor(max_workers=1) as worker:
            worker.submit(lease.verify, self.guard.stop).result()
            worker.submit(lease.focus, self.guard).result()
        self.focus.assert_called_once_with(self.desktop, self.hwnd, self.guard.stop, self.guard)
        self.bind.assert_called_once_with(self.pid, self.hwnd)
        self.released.assert_not_called()
        lease.close()
        lease.close()
        self.released.assert_called_once()
        self.check.reset_mock()
        with self.assertRaises(ProbeError):
            lease.verify(None)
        with self.assertRaises(ProbeError):
            lease.focus(self.guard)
        self.check.assert_not_called()
        self.assertIsNone(lease._path)

    def test_cancellation_and_process_exit_block_focus(self):
        lease = self.capture()
        self.guard.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            lease.focus(self.guard)
        self.guard.stop.clear()
        lease = self.capture()
        self.check.side_effect = ProbeError("tabs_window")
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            lease.focus(self.guard)
        self.focus.assert_not_called()

    def test_image_switch_to_other_allowed_path_during_focus_is_rejected(self):
        lease = self.capture()
        other = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
        self.focus.side_effect = lambda *_: setattr(self.check.image_path, "return_value", other)
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            lease.focus(self.guard)
        self.released.assert_called_once()

    def test_rejected_focus_cannot_be_retried(self):
        lease = self.capture()
        self.focus.side_effect = ProbeError("named_focus")
        with self.assertRaisesRegex(ProbeError, "named_focus"):
            lease.focus(self.guard)
        self.focus.side_effect = None
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            lease.focus(self.guard)
        self.focus.assert_called_once()
        self.released.assert_called_once()

    def test_signer_is_checked_while_holding_the_exact_file_before_focus(self):
        lease = self.capture()
        with (patch("skyfall.win_trust.locked_image") as lock,
              patch("skyfall.launch.verified", return_value=True) as signed):
            with lease.trusted_image(self.guard.stop):
                image, = lock.call_args.args
                self.assertEqual(str(image), self.chrome.lower())
                signed.assert_called_once_with("chrome", image, lock.return_value.__enter__.return_value)
                lock.return_value.__exit__.assert_not_called()
            lock.return_value.__exit__.assert_called_once()
        self.focus.assert_not_called()

    def test_signature_failure_or_window_replacement_during_check_never_transfers_focus(self):
        lease = self.capture()
        with (patch("skyfall.win_trust.locked_image") as lock,
              patch("skyfall.launch.verified", return_value=False) as signed):
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"), lease.trusted_image(self.guard.stop):
                self.fail("untrusted executable")
            lock.return_value.__exit__.assert_called_once()
            signed.side_effect = lambda *_: setattr(self, "thread", self.thread + 1) or True
            with self.assertRaisesRegex(ProbeError, "named_changed"), lease.trusted_image(self.guard.stop):
                self.fail("window replaced")
        self.focus.assert_not_called()
