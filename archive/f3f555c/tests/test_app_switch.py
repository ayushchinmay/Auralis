from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import app_switch, panel, voice
from skyfall.ollama import ProbeError


class SwitchTests(unittest.TestCase):
    def test_spoken_tools_select_one_running_app_and_one_destination(self):
        from tests.voice_wire import expand
        from skyfall import here_commands
        shortcuts = dict(app_switch.spoken_tools())
        self.assertEqual(len(shortcuts), 40)
        names = tuple("a" * (14 if c == "a" else 13) + c for c in "abcdefghijkl")
        words = voice.vocabulary(False, ask=True, browser="named", here_app="msedge", routine_names=names)
        for spoken, text in shortcuts.items():
            self.assertEqual(words[spoken], text)
            title, phrase, routes = app_switch.tool_request(text)
            self.assertIsNone(phrase)
            self.assertEqual(len(routes), 1)
            self.assertEqual(app_switch.APPS[title][0], routes[0][0] + ".exe")
            self.assertIsNone(app_switch.request(text))
        for rejected in ("switch to chrome then open", "switch to word then open downloads",
                         "switch to chrome window titled work then open settings"):
            self.assertNotIn(rejected, words)
        for extra in (*voice.PUZZLE_HERE, "solve this sudoku", "check sudoku"):
            words.setdefault(extra.lower().removesuffix(" here"), None)
        for extra in tuple(here_commands.missing_scope("msedge", words)):
            words.setdefault(extra, None)
        self.assertEqual(expand(voice.grammar_frame(words)), list(words))

    def test_named_typed_and_spoken_grammar(self):
        p = Mock(target_image=None)
        p.ask_mode.get.return_value = True
        p.work.pid = p.work.check = p.work.tool_context = p.work.tab_context = None
        p.pid_text.get.return_value = ""
        p.ai.get.return_value = False
        phrases = voice.vocabulary(False, ask=True, browser="named")
        words = app_switch.voice_commands()
        self.assertEqual(set(words.values()), {"Switch to " + name for name in app_switch.APPS})
        with patch.object(panel, "os", SimpleNamespace(name="nt")):
            for spoken, cmd in words.items():
                self.assertEqual(phrases[spoken], cmd)
                self.assertEqual(app_switch.request(spoken), app_switch.request(cmd))
                p.text.get.return_value = cmd
                self.assertEqual(panel.Panel.navigation_action(p), "Switch app", cmd)
        self.assertEqual(app_switch.request("Bring Fusion 360 to the front"), "Autodesk Fusion")
        for text in ("Start Steam", "Switch to GitHub tab in Chrome", "Switch to Chrome and close",
                     "switch to steam.exe", "Switch to Photoshop\n", "Switch to Chrome then type hello"):
            self.assertIsNone(app_switch.request(text))

    def setUp(self):
        self.stop = Event()
        self.desktop = Mock()
        self.desktop.folder.return_value = r"C:\Program Files"
        self.row = (123456789, 44, 3)
        self.desktop.roots.return_value = [self.row]
        self.check = Mock()
        self.check.image_path.return_value = r"C:\Program Files\Image-Line\FL Studio 26\FL64.exe"
        self.guard = Mock(boundary=(11, 22))
        self.focus = Mock()
        self.work = SimpleNamespace(pid=None, check=None)

    def switch(self, text="Switch to FL Studio", *, tools=False):
        with (patch.object(app_switch, "os", SimpleNamespace(name="nt", getpid=lambda: 99)),
              patch.object(app_switch.named_window, "Desktop", return_value=self.desktop),
              patch.object(app_switch.target, "caller", return_value=nullcontext(Mock())),
              patch.object(app_switch.target, "bind", side_effect=lambda *_: nullcontext(self.check)),
              patch.object(app_switch, "DispatchGuard", return_value=nullcontext(self.guard)),
              patch.object(app_switch.named_window, "focus_window", self.focus)):
            return app_switch.run(self.work, text, (11, 22), self.stop, tools=tools)

    def test_resolve_entire_tool_request_before_focus(self):
        request = "Switch to Chrome window titled Project Atlas then open "
        self.assertEqual(app_switch.tool_request(request + "Downloads")[1:],
                         ("project atlas", (("chrome", "downloads"),)))
        for tail in ("", "Downloads then delete", "Downloads in Edge", "Downloads then open Bogus",
                     "Downloads\n", "Downloads then switch to Steam"):
            self.assertIsNone(app_switch.tool_request(request + tail), tail)
        self.assertIsNone(app_switch.tool_request("Switch to Steam then open Downloads"))
        self.work.session = SimpleNamespace(config={"safety": {"max_batch": 1}})
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.switch(request + "Downloads", tools=True)
        self.desktop.roots.assert_not_called()
        self.focus.assert_not_called()

    def test_recheck_title_at_navigation_handoff(self):
        path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        self.check.image_path.return_value = path
        self.desktop.window_title.return_value = "Project Atlas"
        self.focus.side_effect = lambda *_: setattr(self.guard, "boundary", (11, 44))
        window = Mock(app="chrome", pid=self.row[0], handle=44)
        self.work.session = SimpleNamespace(config={"safety": {"max_batch": 8}})
        self.work.discard = Mock()

        def navigate(prepared, pid, hwnd, verify, boundary, stop, focus, *, spare):
            self.desktop.window_title.return_value = "Project Atlas 2"
            focus(self.guard)

        self.work._navigate = navigate
        with (patch("skyfall.launch.executable", return_value=nullcontext(path)),
              patch("skyfall.voice_target.capture", return_value=window),
              self.assertRaisesRegex(ProbeError, "named_changed")):
            self.switch("Switch to Chrome window titled Project Atlas then open Downloads", tools=True)
        window.focus.assert_not_called()
        window.close.assert_called_once()

    def test_restore_once_without_title_access(self):
        self.desktop.ready.side_effect = [False, False, True, True, True]
        self.desktop.restorable.return_value = True
        self.focus.side_effect = lambda *args: setattr(self.guard, "boundary", (11, 44))
        self.assertEqual(self.switch(), "FL Studio")
        self.desktop.show_async.assert_called_once_with(44, 9)
        self.desktop.window_title.assert_not_called()
        self.focus.assert_called_once()

    def test_recheck_caption_after_restore_before_focus(self):
        self.desktop.ready.side_effect = [False, True]
        self.desktop.restorable.return_value = True
        self.desktop.window_title.side_effect = ["Project Atlas - FL Studio"] * 2 + ["Project Atlas 2 - FL Studio"]
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.switch("Switch to FL Studio window titled Project Atlas")
        self.desktop.show_async.assert_called_once_with(44, 9)
        self.focus.assert_not_called()

    def test_title_matches_whole_words_and_one_window(self):
        self.desktop.roots.return_value = [self.row, (123456789, 55, 4)]
        self.desktop.window_title.side_effect = lambda hwnd: "Track 1.flp" if hwnd == 44 else "Track 10.flp"
        self.focus.side_effect = lambda *args: setattr(self.guard, "boundary", (11, 44))
        self.assertEqual(self.switch("Bring FL Studio window titled Track 1 to the front"), "FL Studio")
        self.assertEqual(self.focus.call_args.args[1], 44)
        for query in ("", "A", "password", "launch then delete", "s.*", "123456abc", "Task\n"):
            self.assertIsNone(app_switch.request("Switch to Chrome window titled " + query))

    def test_no_focus_if_interrupted_during_restore(self):
        self.desktop.ready.return_value = False
        self.desktop.restorable.return_value = True
        def cancel(*_):
            self.guard.check.side_effect = ProbeError("tabs_cancelled")
            return True
        self.desktop.show_async.side_effect = cancel
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.switch()
        self.desktop.show_async.assert_called_once()
        self.focus.assert_not_called()

    def test_requires_unique_stable_window(self):
        for second, reason in (([], "switch_missing"), ([self.row, (123456789, 45, 3)], "switch_ambiguous"),
                               ([(123456789, 44, 4)], "named_changed")):
            self.desktop.roots.side_effect = [[self.row], second]
            with self.assertRaisesRegex(ProbeError, reason):
                self.switch()
        self.focus.assert_not_called()

    def test_untrusted_location_hidden_and_interrupted(self):
        self.check.image_path.return_value = r"C:\Program Files Fake\FL64.exe"
        with self.assertRaisesRegex(ProbeError, "named_unavailable"):
            self.switch()
        self.check.image_path.return_value = r"C:\Program Files\Image-Line\FL64.exe"
        self.desktop.ready.return_value = False
        with self.assertRaisesRegex(ProbeError, "named_hidden"):
            self.switch()
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.switch()
        self.focus.assert_not_called()

    def test_verifies_after_focus_and_never_retries(self):
        self.focus.side_effect = lambda *args: setattr(self.guard, "boundary", (11, 44))
        self.desktop.roots.side_effect = [[self.row], [self.row], []]
        with self.assertRaisesRegex(ProbeError, "switch_missing"):
            self.switch()
        self.focus.assert_called_once()
