"""An app's menu may lead to one settings dialog. Never trust proposed arbitrary commands."""
from io import BytesIO
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import page_goals, page_intent, tree_goals, voice
from skyfall.menu_preferences import MenuGuard
from skyfall.ollama import ProbeError


class MenuRequests(TestCase):
    def test_explicit_menu_and_deterministic_replay(self):
        for group in page_goals._GROUPS:
            goal = page_goals.Search(group)
            self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Editor.exe"), goal)
        for text in ("Open preferences and find the buffer size", "Open settings then show me buffer size",
                     "Open app options to change the buffer size"):
            self.assertEqual(tree_goals.request(text, "Mixer.exe").labels[0], "buffer size")
        exact = tree_goals.request("Open settings and find the Routing page", "Mixer.exe")
        self.assertEqual(exact.labels, ("routing",))
        self.assertEqual(tree_goals.request(tree_goals.menu_command(exact), "Mixer.exe"), exact)
        self.assertIsNone(tree_goals.menu_body("Where can I change the buffer size?", "Mixer.exe"))
        self.assertIsInstance(tree_goals.request("Open preferences to reduce audio latency", "Mixer.exe"),
                              page_intent.Purpose)

    def test_no_menu_without_a_compatible_picked_target(self):
        text = "Open preferences and find the buffer size"
        for image in (None, "", "chrome.exe", "editor.exe.exe", "bitwarden.exe", "powershell.exe",
                      "systemsettings.exe", "word.exe.exe", "pcbnew.exe", "eeschema.exe", "Code.exe"):
            self.assertIsNone(tree_goals.request(text, image), image)
        for text in ("Open preferences and find the password page",
                     "Open preferences and find the Hotkeys page then press OK",
                     "Open settings and find the Security page", "Open settings and reset all preferences",
                     "Open settings to enable the microphone", "Open preferences and find audio devices and save",
                     "Open preferences to change the audio buffer and exit",
                     "Open preferences and find the settings tree audio > devices"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"), text)

    def test_speech_for_picked_desktop_only(self):
        words = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        key = "open preferences to reduce audio latency"
        self.assertIsInstance(tree_goals.request(words[key], "Mixer.exe"), page_intent.Purpose)
        self.assertNotIn(key, voice.vocabulary(False, ask=True, browser="named"))


class MenuController(TestCase):
    def setUp(self):
        self.d = Mock()
        self.d.owner.return_value = 0
        self.d.enabled.return_value = self.d.shown.return_value = True
        self.child = SimpleNamespace(stdin=BytesIO())
        self.stop = Event()
        self.guard = MenuGuard((60, 70), self.stop, self.d, 45, 80)

    def exchange(self, lines, *, limit=6, progress=None):
        def verify():
            if self.stop.is_set():
                raise ProbeError("tabs_cancelled")
        replies = iter(lines)
        return self.guard.exchange(self.child, lambda **kw: next(replies), limit, verify, progress)

    def test_charge_for_route_and_invocation(self):
        steps = []
        result = self.exchange(["inspect edit", "invoke preferences", "dispatched"],
                               progress=lambda n, _, label: steps.append(label))
        self.assertEqual(result, (None, 4))
        self.assertEqual(self.guard.command, "preferences")
        self.assertEqual(steps, ["Checking Edit", "Opening Preferences"])
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 6", b"go", b"go"])

    def test_invalid_action_receives_no_approval(self):
        for lines, allowed in ((["invoke preferences"], 0), (["dispatched"], 0), (["inspect file"], 0),
                               (["inspect tools", "invoke apply"], 1), (["inspect tools", "inspect edit"], 1),
                               (["inspect tools", "missing"], 1), (["inspect edit", "dispatched"], 1),
                               (["inspect toolbar", "invoke options", "invoke settings"], 2)):
            with self.subTest(lines=lines):
                self.child.stdin = BytesIO()
                with self.assertRaises(ProbeError):
                    self.exchange(lines)
                self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"go"), allowed)

    def test_reserve_one_page_move_and_honor_interruption(self):
        with self.assertRaises(ProbeError):
            self.exchange(["inspect tools", "invoke preferences"], limit=2)
        self.assertEqual(self.child.stdin.getvalue(), b"")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["inspect tools", "invoke options"], progress=lambda n, *_: self.stop.set() if n == 2 else None)
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 6", b"go"])

    def test_transfers_only_after_dispatch_to_correct_popup(self):
        def identity(h, ref):
            ref._obj.value = 45
            return 100
        self.d.identity.side_effect = identity
        self.d.owner.side_effect = lambda h, k: {(80, 6): 91, (91, 4): 80}.get((h, k), 0)
        self.guard.boundary = (60, 80)
        with patch("skyfall.menu_preferences._caption", return_value="Options") as title:
            self.assertFalse(self.guard._allows_focus(91))
            self.guard.command = "preferences"
            self.assertFalse(self.guard._allows_focus(91))
            title.return_value = "Preferences"
            self.assertFalse(self.guard._allows_focus(92))
            self.assertTrue(self.guard._allows_focus(91))
            with self.assertRaises(ProbeError):
                self.guard.check_dialog()
            self.d.enabled.side_effect = lambda h: h == 91
            self.guard.check_dialog()
            title.return_value = "Save changes"
            with self.assertRaises(ProbeError):
                self.guard.check_dialog()
            with self.assertRaises(ProbeError):
                MenuGuard((60,70), self.stop, self.d, 45, 80)
