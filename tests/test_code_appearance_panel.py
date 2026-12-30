"""Exercise the VS Code controller without starting Tk or touching a real window."""
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import code_appearance, panel, voice


class Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class CodeAppearancePanelTests(TestCase):
    def setUp(self):
        self.enterContext(patch.object(panel, "os", SimpleNamespace(name="nt")))
        self.boundary = self.enterContext(patch.object(panel, "input_boundary", return_value=(17, 33)))
        p = self.p = panel.Panel.__new__(panel.Panel)
        p.approved_routines, p.routine_button, p.tool_toggle = {}, Mock(), Mock()
        p.work = Mock(pid=18, handle=24, writable=True, tab_replay="", app_replay=None, menu_hints=None,
                      can_undo=False, can_replay=False, code_receipt=None)
        p.session = Mock()
        p.target_image, p.pid_text = "code.exe", Value("18")
        p.text = Value("Show minimap")
        p.ask_mode, p.ai = Value(True), Value(True)
        p.auto_open, p.auto_sites, p.auto_sudoku, p.allow_start = (Value(True) for _ in range(4))
        p.auto_panels = Value(False)
        p.find_mode, p.view_mode, p.move_mode = (Value(False) for _ in range(3))
        p.busy = p.closing = p.drawing = False
        p.plan = p.review_ticket = p.review_hint = None
        p.stop = Event()
        p.message = Mock()
        p.dispatch = Mock(side_effect=lambda job, done, **options: done(job()))
        for name in ("entry", "root", "detail", "pid", "auto_toggle", "launch_toggle", "site_toggle",
                     "sudoku_toggle", "checkbox", "mode_button", "ask_button", "view_button",
                     "crop_button", "caption", "open_button", "undo", "replay", "apply",
                     "remember", "forget", "forget_plan_button", "menu_hint_button", "plan_button", "model_controls", "app_choices"):
            setattr(p, name, Mock())
        p.root.focus_get.return_value = p.entry
        p.crop_button.winfo_manager.return_value = ""
        p.shortcuts, p.swatches = [], []
        p.buttons = [p.open_button, p.undo, p.replay, p.apply]

    def test_voice_and_enter_preview_without_panel_opt_in(self):
        p = self.p
        commands = voice.vocabulary(False, ask=True, browser="code.exe")
        voice.grammar_frame(commands)
        for phrase in code_appearance.COMMANDS:
            with self.subTest(phrase=phrase):
                p.voice_draft(SimpleNamespace(text=commands[phrase]))
                self.assertEqual(p.navigation_action(), "Change VS Code")
                self.assertFalse(p.automatic_action())
                p.enter(None)
                p.open_destination(automatic=True)
                p.open_destination(preview=True)
                if phrase.startswith("undo"):
                    self.assertEqual(p.message.call_args.args[0], "Nothing to undo")
                else:
                    self.assertIn("sync", p.message.call_args.args[1])
                    self.assertIn("beyond this window", p.message.call_args.args[1])
        self.boundary.assert_not_called()
        p.dispatch.assert_not_called()
        for browser in ("named", "chrome.exe", "msedge.exe", None):
            self.assertTrue(code_appearance.COMMANDS.keys().isdisjoint(voice.vocabulary(False, ask=True, browser=browser)))

    def test_auto_panels_only_runs_layout_commands(self):
        p = self.p
        p.auto_panels.set(True)
        for text in ("Open the sidebar", "Close the panel", "Show primary side bar"):
            p.text.set(text)
            self.assertTrue(p.automatic_action())
            p.enter(None)
            self.assertEqual(p.work.code_appearance.call_args.args, (text,))
        for text in ("Hide status bar", "Show breadcrumbs", "Hide minimap", "Undo VS Code change"):
            p.text.set(text)
            self.assertFalse(p.automatic_action())
            p.enter(None)
        self.assertEqual(p.work.code_appearance.call_count, 3)

    def test_explicit_click_only_dispatches_the_requested_change(self):
        p = self.p
        p.text.set("Turn off sticky scroll in VS Code")
        p.controls()
        p.tool_toggle.pack_forget.assert_called()
        p.tool_toggle.pack.assert_not_called()
        p.open_button.configure.assert_any_call(text="Change VS Code")
        p.undo.configure.assert_called_with(state="disabled")
        p.open_destination()
        p.work.code_appearance.assert_called_once_with(p.text.get(), boundary=(17, 33), stop=p.stop)
        p.dispatch.assert_called_once()
        p.work.preview.assert_not_called()
        p.work.navigate.assert_not_called()

    def test_undo_review_requires_a_second_confirmation_and_a_receipt(self):
        p = self.p
        p.work.code_receipt = code_appearance.Receipt("minimap", 0, 1, "a" * 64)
        p.controls()
        p.undo.configure.assert_called_with(state="normal")
        p.quick("undo")
        self.assertEqual(p.text.get(), "Undo VS Code change")
        self.assertIn("Hide minimap", p.message.call_args.args[1])
        p.enter(None)
        p.dispatch.assert_not_called()
        p.open_destination()
        p.work.code_appearance.assert_called_once_with("Undo VS Code change", boundary=(17, 33), stop=p.stop)
        with patch.object(p, "reset"):
            p.pid_changed()
        self.assertIsNone(p.work.code_receipt)
        p.controls()
        p.open_button.configure.assert_called_with(state="disabled")
        p.work.can_undo = True
        p.quick("undo")
        self.assertEqual(p.text.get(), "Undo VS Code change")
        p.open_destination()
        self.assertEqual(p.message.call_args.args[0], "Nothing to undo")
        p.dispatch.assert_called_once()

    def test_invalid_or_missing_pick_never_falls_through_to_generic_planning(self):
        p = self.p
        for obj, name, value in ((p.work, "pid", None), (p.work, "handle", 0), (p.work, "writable", False),
                                 (p, "pid_text", Value("22")), (p, "target_image", None)):
            with self.subTest(name=name), patch.object(obj, name, value):
                self.assertIsNone(p.navigation_action())
                p.enter(None)
                self.assertEqual(p.message.call_args.args[0], "Pick a VS Code window")
        p.work.pid = p.target_image = None
        p.pid_text.set("")
        for phrase in ("Show minimap", "Enable breadcrumbs", "Disable sticky scroll", "Hide VS Code minimap"):
            p.text.set(phrase)
            self.assertIsNone(p.navigation_action())
            p.preview()
            self.assertEqual(p.message.call_args.args[0], "Pick a VS Code window")
        p.dispatch.assert_not_called()
        p.work.preview.assert_not_called()

    def test_unscoped_minimap_remains_available_in_another_picked_app(self):
        p = self.p
        p.target_image = "fixture.exe"
        self.assertIsNone(panel._code_task(p))
        p.text.set("Enable minimap in Visual Studio Code")
        p.preview()
        self.assertEqual(p.message.call_args.args[0], "Pick a VS Code window")
        p.dispatch.assert_not_called()
        p.ask_mode.set(False)
        self.assertIsNone(panel._code_task(p))
