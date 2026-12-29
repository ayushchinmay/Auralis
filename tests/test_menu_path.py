from contextlib import nullcontext
from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import menu_path, voice
from skyfall.ollama import ProbeError


APP = "treefixture.exe"
PATH = "Open menu View > Appearance"


class MenuPathTests(TestCase):
    def setUp(self):
        self.work = Mock(pid=10, handle=20, writable=True, last_menu=None)
        self.work.check.image_name.return_value = APP
        self.work.session.config = {"safety": {"max_batch": 4}}
        self.guard = Mock(boundary=(1, 20))
        self.desktop = Mock(owner=Mock(return_value=0), enabled=Mock(return_value=True))
        self.focus = Mock()
        self.launch = Mock()
        self.pipe = BytesIO()

    def navigate(self, replies=(), *, text=PATH, progress=None):
        steps = iter(replies)
        self.launch.return_value = nullcontext((
            SimpleNamespace(stdin=self.pipe), lambda **opts: None if opts.get("eof") else next(steps)))
        with (patch.object(menu_path, "os", SimpleNamespace(name="nt")),
              patch.object(menu_path.named_window, "Desktop", return_value=self.desktop),
              patch.object(menu_path.named_window, "focus_window", self.focus),
              patch.object(menu_path, "DispatchGuard", return_value=nullcontext(self.guard)),
              patch.object(menu_path, "compiled_helper", return_value=nullcontext("helper")),
              patch.object(menu_path, "helper_process", self.launch)):
            return menu_path.navigate(self.work, text, (1, 30), Mock(), progress)

    def test_explicit_names_and_scoped_speech(self):
        for text in (PATH, "Open the Appearance submenu of View", "Please open Appearance submenu under the View."):
            self.assertEqual(menu_path.request(text, APP), ("view", "appearance"))
        desktop = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        chrome = voice.vocabulary(False, ask=True, browser="chrome.exe")
        voice.grammar_frame(desktop)
        for command, labels in (("open the view menu", ("view",)),
                                ("open the color themes submenu", ("", "color themes")),
                                ("reopen that menu", ("",)), ("open that menu again", ("",))):
            self.assertEqual(menu_path.request(desktop[command], APP), labels)
            self.assertNotIn(command, chrome)

    def test_rejects_other_apps_compound_actions_and_unsafe_paths(self):
        for image in ("chrome.exe", "msedge.exe", "explorer.exe", "powershell.exe", "KeePass.exe", ""):
            self.assertIsNone(menu_path.request(PATH, image))
        for text in ("Open View", "Open the View menu and run Help", "Open menu View > > Zoom",
                     "Open menu View > Zoom > View", "Open menu File > Recent", "Open menu Options > Passwords",
                     "Open menu File > Export then Delete", "Open menu View\n> Other", "Open menu View or Help",
                     "Open menu View > Zoom > Theme > Dark > Night", "Open menu View > C:\\files"):
            self.assertIsNone(menu_path.request(text, APP), text)

    def test_trail_is_private_bounded_and_bound_to_grant(self):
        work = self.work
        labels = ("view", "appearance")
        trail = work.last_menu = menu_path.Trail(work.check, 10, 20, labels, 100)
        self.assertNotIn("appearance", repr(trail))
        with patch.object(menu_path, "monotonic", return_value=219.99):
            self.assertEqual(menu_path.resolve(work, ("",)), labels)
            self.assertEqual(menu_path.resolve(work, ("", "zoom")), labels + ("zoom",))
            self.assertIsNone(menu_path.resolve(work, ("", "view")))
            for attr, value in (("handle", 30), ("pid", 11), ("check", Mock()), ("writable", False)):
                with patch.object(work, attr, value):
                    self.assertIsNone(menu_path.resolve(work, ("",)))
        for now in (99, 220):
            with patch.object(menu_path, "monotonic", return_value=now):
                self.assertIsNone(menu_path.resolve(work, ("",)))

    def test_invalid_or_expired_request_cannot_change_focus(self):
        self.assertEqual(self.navigate(text="Open that menu again"), "expired")
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.navigate(), "budget")
        self.work.writable = False
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.navigate()
        self.focus.assert_not_called()
        self.launch.assert_not_called()

    def test_ordered_approval_and_verified_replay_only(self):
        replies = ["branch 1", "branch 2", "opened"]
        self.assertEqual(self.navigate(replies), "opened")
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 2)
        self.assertNotIn("appearance", str(self.launch.call_args))
        self.assertNotIn("YXBwZWFyYW5jZQ==", str(self.launch.call_args))
        self.assertEqual(self.work.last_menu.labels, ("view", "appearance"))
        self.assertEqual(self.navigate(["branch 1", "missing"], text="Open that menu again"), "missing")
        self.assertIsNone(self.work.last_menu)

    def test_unexpected_or_incomplete_dispatch_cannot_authorize_replay(self):
        for replies in (["opened"], ["branch 2"], ["branch 1", "branch 1"], ["branch 1", "present"],
                        ["branch 1", "branch 2", "branch 3"]):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(replies)
            self.assertIsNone(self.work.last_menu)

    def test_recheck_before_every_expansion(self):
        def revoke(index, total, label):
            if index == 2:
                self.work.check = Mock()
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate(["branch 1", "branch 2"], progress=revoke)
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 1)
        self.assertIsNone(self.work.last_menu)

    def test_stop_or_wrong_focus_never_grants_expansion(self):
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.navigate(["interrupted"])
        self.guard.boundary = (1, 30)
        with self.assertRaisesRegex(ProbeError, "named_focus"):
            self.navigate()
        self.assertNotIn(b"go\n", self.pipe.getvalue())
        self.assertIsNone(self.work.last_menu)
