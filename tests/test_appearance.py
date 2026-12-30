import unittest
from unittest.mock import Mock, patch

from skyfall.appearance import Change, Gnome, KEY, SCHEMA, State, TASK, Unavailable


class AppearanceTests(unittest.TestCase):
    def test_pinned_comparison_and_all_readbacks(self):
        import json
        from pathlib import Path
        from benchmarks.compare_short import elapsed
        folder = Path(__file__).parents[1]/"docs"
        data = json.loads((folder/"appearance-evidence.json").read_bytes())
        self.assertIn(data["wheel_sha256"]+"  open_computer_use-0.63.0-py3-none-any.whl",
                      (folder/"SHA256SUMS-0.63.0.txt").read_text().splitlines())
        self.assertEqual(data["reference"], {"skydive": [True, 9952, "voice"], "freefall": [True, 4913, "typed"]})
        for flag in ("input_stopped", "stale_stopped", "explicit_restored"):
            self.assertIs(data[flag], True)
        self.assertEqual(data["restored"], 10)
        self.assertEqual(len(data["runs"]), 10)
        for preview, saved, poll, verified in data["runs"]:
            for t in (preview, saved, poll, verified):
                elapsed(t)
            self.assertTrue(0 < preview <= saved <= poll <= verified and poll >= 249)

    def test_only_explicit_whole_request(self):
        for command in ("Turn on Dark Mode.", "please enable LIGHT mode", "Switch to system dark mode!"):
            self.assertIsNotNone(TASK.fullmatch(command))
        for command in ("dark", "turn on dark mode in Chrome", "turn on Dark Mode then reboot",
                        "disable light mode", "dark mode?", "turn on dark mode\n"):
            self.assertIsNone(TASK.fullmatch(command))
        with self.assertRaises(Unavailable):
            Change(Mock(), "other")
        with self.assertRaises(Unavailable):
            State("night", True)

    def test_no_write_before_review_or_after_expiry(self):
        preference = Mock()
        preference.read.return_value = State("default", False)
        guard = Mock()
        with patch("skyfall.appearance.monotonic", side_effect=[0, 30]):
            change = Change(preference, "dark")
            self.assertEqual(change.phase, "preview")
            with self.assertRaises(Unavailable):
                change.commit(guard)
        self.assertEqual(change.phase, "stale")
        preference.write.assert_not_called()
        guard.check.assert_not_called()

    def test_verified_one_shot_undo_preserves_override(self):
        for value, explicit in (("default", False), ("default", True), ("prefer-light", True)):
            preference = Mock()
            before = State(value, explicit)
            after = State("prefer-dark", True)
            preference.read.side_effect = [before, before, after, after, before]
            guard = Mock()
            change = Change(preference, "dark")
            preference.write.assert_not_called()
            change.commit(guard)
            preference.write.assert_called_once_with(after)
            with self.assertRaises(Unavailable):
                change.commit(guard)
            change.commit(guard, undo=True)
            preference.write.assert_called_with(before)
            self.assertEqual(change.phase, "restored")
            with self.assertRaises(Unavailable):
                change.commit(guard, undo=True)
            self.assertEqual(guard.check.call_count, 2)

    def test_no_repeated_or_interrupted_write(self):
        preference = Mock()
        preference.read.return_value = State("prefer-dark", True)
        with self.assertRaises(Unavailable):
            Change(preference, "dark").commit(Mock())
        stopped = Mock()
        stopped.check.side_effect = RuntimeError("physical input")
        with self.assertRaises(RuntimeError):
            Change(preference, "light").commit(stopped)
        preference.write.assert_not_called()

    def test_failed_verification_never_claims_success_or_retries(self):
        preference = Mock()
        preference.read.return_value = State("default", False)
        change = Change(preference, "dark")
        for undo in (False, False, True):
            with self.assertRaises(Unavailable):
                change.commit(Mock(), undo=undo)
        self.assertEqual(change.phase, "uncertain")
        self.assertEqual(preference.write.call_count, 1)

    def test_undo_declines_external_change(self):
        preference = Mock()
        old = State("default", False)
        preference.read.side_effect = [old, old, State("prefer-dark", True), State("prefer-light", True)]
        change = Change(preference, "dark")
        change.commit(Mock())
        with self.assertRaises(Unavailable):
            change.commit(Mock(), undo=True)
        self.assertEqual(change.phase, "stale")
        self.assertEqual(preference.write.call_count, 1)

    def test_fixed_key_and_no_shell(self):
        with patch("skyfall.appearance.subprocess.run") as run:
            for explicit in (False, True):
                Gnome.write(None, State("prefer-light", explicit))
                command = ["set", SCHEMA, KEY, "prefer-light"] if explicit else ["reset", SCHEMA, KEY]
                self.assertEqual(run.call_args.args[0], ["/usr/bin/gsettings", *command])
                self.assertFalse(run.call_args.kwargs.get("shell"))
                self.assertTrue(run.call_args.kwargs["check"])
                self.assertEqual(run.call_args.kwargs["timeout"], 2)

    def test_windows_only_opens_fixed_settings_page_when_requested(self):
        from skyfall.panel import Panel
        from skyfall.settings_pages import request, PAGES
        panel = Mock(busy=False, closing=False, target_image=None)
        panel.pid_text.get.return_value = ""
        dialog = Mock()
        with patch("skyfall.panel.input_boundary", return_value=(2, 5)):
            panel.work.pid = 42
            Panel.open_colors(panel, dialog)
            panel.dispatch_settings.assert_not_called()
            panel.work.pid = None
            Panel.open_colors(panel, dialog)
            panel.dispatch_settings.assert_called_once_with("Open Windows color settings", (2, 5), dialog)
            self.assertIs(request(panel.dispatch_settings.call_args.args[0]), PAGES["colors"])
