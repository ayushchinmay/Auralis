"""No package activation, personal applications or UI input in these tests."""
from contextlib import nullcontext
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, launch, named_window, store_apps
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class StoreTests(TestCase):
    programs = r"C:\Program Files"
    full = "Microsoft.Paint_11.2609.441.0_x64__8wekyb3d8bbwe"
    folder = programs + "\\WindowsApps\\" + full
    image = folder + r"\PaintApp\mspaint.exe"
    identity = (full, "Microsoft.Paint_8wekyb3d8bbwe!App")

    def test_fixed_scope(self):
        for command in ("Open MS Paint", "Launch Microsoft Paint", "Start Paint"):
            self.assertEqual(launch.request(command), ("mspaint", ""))
        self.assertEqual(launch.request("Open Windows Notepad"), ("notepad", ""))
        self.assertEqual([step.app for step in app_sequence.parse("Open Paint and Notepad")],
                         ["mspaint", "notepad"])
        for command in ("Open Paint file", "Open Paint then save", "Open Notepad then open settings",
                        "Open Notepad notes.txt", "Open Paint and Notepad then type hello", "Open Paint.exe"):
            self.assertIsNone(launch.request(command))
            self.assertFalse(app_sequence.parse(command))

    def test_store_origin_and_exact_versioned_location(self):
        self.assertEqual(store_apps._main("mspaint", [self.full]), self.full)
        for names in ([], [self.full, self.full.replace("441", "442")],
                      [self.full.replace("Paint", "PaintXYZ")], [self.full.replace("x64", "arm64")],
                      [self.full.replace("8wekyb3d8bbwe", "untrusted")]):
            with self.assertRaises(ProbeError):
                store_apps._main("mspaint", names)
        for origin in range(7):
            if origin != 3:
                with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
                    store_apps._checked_path("mspaint", self.programs, self.full, origin, self.folder)
        with self.assertRaises(ProbeError):
            store_apps._checked_path("mspaint", self.programs, self.full, 3, self.folder + "X")
        self.assertEqual(store_apps._checked_path("mspaint", self.programs, self.full, 3, self.folder),
                         self.image.lower())

    def test_same_class_and_path_cannot_replace_package_identity(self):
        desktop, lease = Mock(), Mock()
        desktop.roots.return_value = [(21, 42, 63)]
        lease.image_path.return_value = self.image
        with patch.object(named_window, "bind", return_value=nullcontext(lease)):
            for identity in (None, (self.full, "other!App"), ("old", self.identity[1]), self.identity):
                lease.package_identity.return_value = identity
                args = desktop, "mspaint", {self.image.lower()}, ApprovalStop()
                if identity == self.identity:
                    self.assertEqual(named_window._single(*args), (21, 42, 63))
                else:
                    with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
                        named_window._single(*args)

    def test_activation_boundary_and_returned_pid(self):
        for outcome in ("cancel", "update", "start"):
            stop, boundary, activate = ApprovalStop(), (33, 77), Mock(return_value=512)
            path = Path(self.image)
            second = self.image if outcome != "update" else self.image.replace("441", "442")
            with (patch.object(launch, "DispatchGuard", return_value=nullcontext(Mock())),
                  patch.object(launch, "input_boundary", side_effect=[boundary, (34, 77) if outcome == "cancel" else boundary]),
                  patch.object(store_apps, "path", side_effect=[self.image, second]),
                  patch.object(store_apps, "manager", return_value=nullcontext(activate)),
                  patch.object(launch, "_spawn") as spawn, patch.object(launch, "_wait") as wait,
                  patch.object(named_window, "_single", side_effect=ProbeError("named_missing"))):
                desktop = Mock()
                args = "mspaint", desktop, path, boundary, stop, Mock()
                if outcome == "start":
                    launch._start_checked(*args)
                    activate.assert_called_once_with("mspaint")
                    wait.assert_called_once_with(desktop, "mspaint", path, {512}, boundary, stop)
                else:
                    with self.assertRaisesRegex(ProbeError, "tabs_cancelled" if outcome == "cancel" else "named_changed"):
                        launch._start_checked(*args)
                    activate.assert_not_called()
                    wait.assert_not_called()
                spawn.assert_not_called()
