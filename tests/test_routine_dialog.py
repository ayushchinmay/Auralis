"""Headless controller tests. No Tk windows, speech, app launches, or real data."""
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import routine_dialog, routines


class RoutineDialogTests(TestCase):
    def setUp(self):
        d = self.dialog = routine_dialog.RoutineDialog.__new__(routine_dialog.RoutineDialog)
        for attr in ("window", "name", "entry", "listbox", "count", "status", "title", "help", "detail",
                     "save_button", "preview_button", "archive_button", "voice_toggle", "voice",
                     "store", "enable_voice", "load_preview"):
            setattr(d, attr, Mock())
        d.enabled = Mock(return_value=False)
        d.startup = False
        d.candidate = "Open Chrome and VS Code"
        d.last = routines.from_command("Morning setup", d.candidate)
        self.saved = routines.from_command("Check tasks", "Open Task manager in Chrome")
        d.snapshot = (1, (self.saved,))
        d.store.read.return_value = d.snapshot
        d.listbox.curselection.return_value = (0,)
        d.detail.get.side_effect = lambda *_: d.detail.insert.call_args.args[1]
        d.select()

    def test_save_exact_displayed_steps_without_enabling_or_running(self):
        d = self.dialog
        d.name.get.return_value = d.last.name
        d._draft()
        self.assertIn("restore work or use the network", d.detail.get())
        reviewed = d.snapshot
        d.store.save.return_value = (2, (*reviewed[1], d.last))
        d.listbox.curselection.return_value = (1,)
        d.save()
        d.store.save.assert_called_once_with(d.last, reviewed, approved=True)
        self.assertEqual(d.shown, d.last)
        d.voice.set.assert_called_with(False)
        d.enable_voice.assert_not_called()
        d.load_preview.assert_not_called()

    def test_invalid_and_duplicate_names_clear_previous_approval(self):
        d = self.dialog
        for name in ("", "check TASKS", "Double  space", "One two three four five", "123"):
            d.name.get.return_value = d.last.name
            d._draft()
            d.name.get.return_value = name
            d._draft()
            d.save()
            self.assertIsNone(d.shown)
            self.assertIsNone(d.pending)
        d.store.save.assert_not_called()

    def test_preview_closes_dialog_before_returning_reviewed_item(self):
        d = self.dialog
        d.startup = True
        d.select()
        self.assertEqual(d.detail.get(), self.saved.describe(startup=True))
        d.load_preview.side_effect = lambda _: d.window.destroy.assert_called_once()
        d.preview()
        d.load_preview.assert_called_once_with(self.saved)
        d.enable_voice.assert_not_called()

    def test_stale_library_and_changed_display_block_actions(self):
        d = self.dialog
        d.detail.get.side_effect = None
        d.detail.get.return_value = "Other steps"
        d.preview()
        d.load_preview.assert_not_called()
        self.assertIsNone(d.snapshot)
        d.snapshot = (1, (self.saved,))
        d.detail.get.return_value = self.saved.describe()
        d.select()
        d.store.read.return_value = (2, (self.saved,))
        d.voice.get.return_value = True
        d.toggle_voice()
        d.enable_voice.assert_not_called()
        d.voice.set.assert_called_with(False)
        self.assertIsNone(d.snapshot)

    def test_voice_requires_selection_and_archiving_requires_confirmation(self):
        d = self.dialog
        d.voice.get.return_value = True
        d.enabled.return_value = True
        d.toggle_voice()
        d.enable_voice.assert_called_once_with(self.saved, True)
        reviewed = d.snapshot
        d.store.archive.return_value = (2, ())
        with patch.object(routine_dialog.messagebox, "askyesno", side_effect=[False, True]):
            d.archive()
            d.store.archive.assert_not_called()
            d.archive()
        d.store.archive.assert_called_once_with(self.saved, reviewed, approved=True)
        d.enable_voice.assert_called_with(self.saved, False)
        d.load_preview.assert_not_called()
