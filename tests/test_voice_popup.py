"""Voice prompt behavior without starting a UI, microphone or keyboard hook."""

import tkinter as tk
from unittest import TestCase
from unittest.mock import Mock

from skyfall.voice import vocabulary
from skyfall.voice_popup import VoicePopup, _position, _STAGES


class VoicePopupTests(TestCase):
    def review_prompt(self, app="chrome"):
        p = VoicePopup(Mock(), Mock())
        p.win, p.here_app = Mock(), app
        p._icon, p._title, p._detail, p._button, p._copy, p._open = (Mock() for _ in range(6))
        p._fonts = Mock(), Mock()
        for face in p._fonts:
            face.measure.side_effect = len
        p._readable = 48
        p.stage("working")
        return p

    def test_browser_reviews_show_the_exact_recognized_target_and_cannot_grant_undo(self):
        for task, button in (("switch", "Switch"), ("find", "Find"), ("find_tab", "Find"),
                             ("next", "Find"), ("previous", "Find")):
            p = self.review_prompt("msedge")
            p.review("Public example", Mock(), browser=task)
            p._detail.configure.assert_called_with(text="Public example")
            self.assertTrue(p._title.configure.call_args.kwargs["text"].endswith(" in Edge?"))
            self.assertEqual(p._open.configure.call_args.kwargs["text"], button)
        for args in (dict(browser="undo_tab"), dict(browser="switch", puzzle="solve")):
            with self.assertRaises(ValueError):
                self.review_prompt().review("Example", Mock(), **args)
        with self.assertRaises(ValueError):
            self.review_prompt("code").review("Example", Mock(), browser="switch")

    def test_scoped_puzzle_review_discloses_writes_and_confirms_once(self):
        for app, name in (("chrome", "Chrome"), ("msedge", "Edge")):
            for task, title, detail, button in (
                ("solve", "Solve Sudoku", "Fill empty cells", "Fill"),
                ("step", "Next Sudoku move", "Fill one empty cell", "Fill"),
                ("hint", "Sudoku hint", "Explain one move", "Hint"),
                ("check", "Check Sudoku", "Check for mistakes", "Check"),
            ):
                with self.subTest(app=app, task=task):
                    p = self.review_prompt(app)
                    confirm = Mock()
                    p.review(detail, confirm, puzzle=task)
                    self.assertEqual(p._stage, "review")
                    p._title.configure.assert_called_with(text=f"{title} in {name}?")
                    warning = " · The site may see edits" if task in ("solve", "step") else ""
                    p._detail.configure.assert_called_with(text=detail + warning)
                    options = p._open.configure.call_args.kwargs
                    self.assertEqual(options["text"], button)
                    confirm.assert_not_called()
                    options["command"]()
                    options["command"]()
                    confirm.assert_called_once_with()

    def test_review_refuses_wrong_task_app_stage_or_clipped_warning(self):
        for task in ("undo", "resume", "repair", "correct", "unknown", [], False):
            p = self.review_prompt()
            with self.assertRaises(ValueError):
                p.review("Sudoku", Mock(), puzzle=task)
            p._open.pack.assert_not_called()
        p = self.review_prompt("code")
        with self.assertRaises(ValueError):
            p.review("Sudoku", Mock(), puzzle="solve")
        p.review("Source Control", Mock())
        self.assertEqual(p._open.configure.call_args.kwargs["text"], "Open")
        p = self.review_prompt()
        p._readable = 30
        with self.assertRaises(ValueError):
            p.review("Fill empty cells", Mock(), puzzle="solve")
        p.stage("listening")
        with self.assertRaises(ValueError):
            p.review("Explain one move", Mock(), puzzle="hint")
        p._open.pack.assert_not_called()

    def test_puzzle_review_cannot_approve_after_cancel_close_or_loss_of_visibility(self):
        for action in ("cancel", "close", "hidden"):
            p, confirm = self.review_prompt(), Mock()
            p.review("Fill empty cells", confirm, puzzle="solve")
            approve = p._open.configure.call_args.kwargs["command"]
            if action == "close":
                p.close()
            elif action == "cancel":
                p._stop()
            else:
                p._open.winfo_viewable.return_value = False
            approve()
            confirm.assert_not_called()

    def test_positions_are_relative_to_the_monitor_work_area(self):
        self.assertEqual(_position((-1920, 60, 0, 1080), 440, 78, 1), (-1180, 84))
        self.assertEqual(_position((60, -1440, 2620, 0), 880, 156, 2), (900, -1392))
        self.assertEqual(_position((0, 0, 440, 80), 440, 78, 1.25), (0, 2))
        for size in ((441, 78), (440, 81)):
            with self.assertRaises(ValueError):
                _position((0, 0, 440, 80), *size, 1)

    def test_only_live_stage_uses_warm_mic_and_example(self):
        popup = VoicePopup(Mock(), Mock())
        popup.win = Mock()
        popup._icon, popup._title, popup._detail, popup._button = (Mock() for _ in range(4))
        for name in ("release", "preparing", "listening", "processing", "working", "cancelling"):
            popup.stage(name)
            title, detail = _STAGES[name]
            self.assertEqual(popup._title.configure.call_args.kwargs["text"], title)
            self.assertEqual(popup._detail.configure.call_args.kwargs["text"], detail)
            self.assertEqual("Chrome" in detail, name == "listening")
            warm = popup._icon.itemconfigure.call_args.kwargs["outline"] == "#ffa88a"
            self.assertEqual(warm, name == "listening")
        example = _STAGES["listening"][1].split("“")[1].split("”")[0].lower()
        self.assertIn(example, vocabulary(False, ask=True, browser="named"))

    def test_escape_and_cancel_share_one_callback_and_ignore_late_stages(self):
        cancel = Mock()
        popup = VoicePopup(Mock(), cancel)
        popup.stage("preparing")
        self.assertFalse(popup.visible())
        with self.assertRaises(RuntimeError):
            popup.hwnd()
        popup.win = window = Mock()
        popup._icon, popup._title, popup._detail, popup._button = (Mock() for _ in range(4))
        self.assertEqual(popup._stop(Mock()), "break")
        popup._stop()
        popup.stage("listening")
        self.assertEqual(popup._stage, "cancelling")
        cancel.assert_called_once_with()
        popup._button.configure.assert_called_once_with(state="disabled")
        window.destroy.side_effect = tk.TclError("owner already closed")
        popup.close()
        popup.close()
        popup.stage("working")
        self.assertFalse(popup.visible())
        window.destroy.assert_called_once_with()
