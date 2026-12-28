"""Audacity commands may open the verified dialog and select one known page."""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, editors, goal_views, navigation, routines, tree_navigation, voice
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.menu_preferences import MenuGuard, audio_dialog
from skyfall.ollama import ProbeError


class AudacityCommands(TestCase):
    def test_every_page_and_dialog_reparse_without_inference(self):
        self.assertEqual(len(editors.AUDACITY_CAPTIONS), 13)
        for key, item in editors.AUDACITY.items():
            with self.subTest(key=key):
                path = item.path.split(" → ")
                self.assertEqual(path[:2], ["Edit", "Preferences"])
                self.assertEqual(item.cost, 2 if key == "audprefs" else 3)
                request = "Open " + item.title + " in Audacity"
                routes = (("audacity", key),)
                self.assertEqual(navigation.plan(request, "Audacity.exe"), routes)
                self.assertIs(navigation.preference_page(routes), item)
                self.assertEqual(navigation.cost(routes), len(path))
                routine = routines.from_command("Sound setup", request)
                self.assertEqual(routine.steps, (("audacity", False, (key,)),))
                self.assertEqual(app_sequence.fixed_steps(routine.command()), routine.steps)
        self.assertEqual(app_sequence.fixed_steps("Open Audacity then open MIDI devices"),
                         (("audacity", True, ("audmidi",)),))

    def test_audio_timing_requires_explicit_scope_and_fresh_numbers(self):
        from skyfall.tree_goals import Goal
        text = "What is my buffer length in Audacity?"
        self.assertEqual(voice.vocabulary(False, ask=True, browser="named")[text[:-1].lower()], text)
        self.assertEqual(navigation.named_app(text), "audacity")
        self.assertEqual(navigation.plan(text, "audacity.exe"), (("audacity", "audtiming"),))
        self.assertIsNone(navigation.named_app("What is my buffer length?"))
        for unsafe in ("Set buffer length to 20 in Audacity", text + " then record", "Read my password in Audacity"):
            self.assertFalse(navigation.plan(unsafe, "audacity.exe"))
        def exchange(reply, timing):
            return tree_navigation.exchange(SimpleNamespace(stdin=BytesIO()), lambda **kw: reply,
                                            Goal(("audio settings",)), 3, Mock(), ApprovalStop(), None,
                                            allow_tabs=False, timing=timing)
        samples = []
        self.assertEqual(exchange("present timing 48000 44100 50", samples), "present")
        self.assertEqual(samples, [tree_navigation.AudacityTiming(48000, 44100, 50)])
        self.assertNotIn("48000", repr(samples))
        with self.assertRaises(ProbeError):
            exchange("present timing 48000 44100 50", None)
        for reply in ("present", "present timing 48000 44100 0", "present timing 48000 999999 100",
                      "present timing 48000 44100 -130", "present timing 48000 44100 50 extra"):
            with self.assertRaises(ProbeError):
                exchange(reply, [])

    def test_voice_and_picked_window(self):
        for context in ("named", "audacity.exe"):
            words = voice.vocabulary(False, ask=True, browser=context)
            voice.grammar_frame(words)
            for goal in ("adjust the buffer size", "reduce audio latency", "choose my headphones",
                         "reduce latency for audio recordings", "lower recording latency", "reduce playback latency",
                         "choose my microphone", "change the sample rate"):
                text = words["where can i " + goal + (" in audacity" if context == "named" else "")]
                self.assertEqual(navigation.plan(text, "audacity.exe"), (("audacity", "auddevice"),))
                self.assertEqual(navigation.named_app(text), "audacity" if context == "named" else None)
        for text in ("Open preferences and find the buffer size", "Open preferences to reduce audio latency",
                     "In Audacity, show me where to pick my headphones"):
            self.assertEqual(navigation.plan(text, "audacity.exe"), (("audacity", "auddevice"),))
        work = Workspace(Mock())
        work.check = Mock()
        work.check.image_name.return_value = "Audacity.exe"
        with patch("skyfall.ask.os", SimpleNamespace(name="nt")):
            self.assertIn("Edit → Preferences → Audio Settings", work.preview("Open buffer size").detail)

    def test_user_scope_and_terminal_dialog(self):
        text = "In Audacity, show me where to route the sound to my headphones"
        self.assertIsNone(navigation.named_app(text))
        self.assertEqual(navigation.named_app(text, ai=True), "audacity")
        purpose, = goal_views.single(text, "audacity.exe")
        self.assertEqual(list(dict(purpose.choices)), ["auddevice"])
        self.assertFalse(goal_views.single(text, "vlc.exe"))
        for text in ("Where can I start recording in Audacity?", "Open preferences in Audacity then open Chrome",
                     "Open recording settings in Audacity then press OK", "Save my audio in Audacity",
                     "Where can I delete recording files in Audacity?", "Show me how to export recordings in Audacity",
                     "Open audio settings in Audacity then open playback settings", "Open settings in Audacity and apply",
                     "Open a password in Audacity", "Set the buffer size to 64 in Audacity"):
            with self.subTest(text=text):
                self.assertIsNone(navigation.named_app(text, ai=True))
                self.assertFalse(app_sequence.parse(text, ai=True))
                with self.assertRaises(ValueError):
                    app_sequence.fixed_steps(text)
        with self.assertRaises(ProbeError):
            navigation.preference_page((("audacity", "audprefs"), ("audacity", "auddevice")))

    def test_budget_applies_before_launch(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 2}}))
        with patch("skyfall.ask.os", SimpleNamespace(name="nt")), patch("skyfall.launch.acquire") as acquire:
            review = work.navigate_named("Open Audacity then open playback settings", boundary=(7, 8),
                                         stop=ApprovalStop(), allow_start=True)
            self.assertEqual(review.outcome, "abstain")
            acquire.assert_not_called()


class AudacityHandoff(TestCase):
    def test_only_edit_preferences_can_receive_both_approvals(self):
        desktop = Mock()
        desktop.owner.return_value = 0
        for lines, count in ((["inspect tools"], 0), (["inspect toolbar"], 0),
                             (["inspect edit", "invoke settings"], 1), (["inspect edit", "invoke record"], 1),
                             (["inspect edit", "invoke preferences", "dispatched"], 2)):
            with self.subTest(lines=lines):
                guard = MenuGuard((1, 2), ApprovalStop(), desktop, 44, 97, audacity=True)
                child = SimpleNamespace(stdin=BytesIO())
                replies = iter(lines)
                args = child, lambda **kw: next(replies), 2, Mock(), None
                if count == 2:
                    self.assertEqual(guard.exchange(*args), (None, 0))
                else:
                    with self.assertRaises(ProbeError):
                        guard.exchange(*args)
                self.assertEqual(child.stdin.getvalue().splitlines().count(b"go"), count)

    def test_modal_requires_correct_owner_class_caption_and_thread(self):
        desktop = Mock()
        desktop.owner.side_effect = lambda h, k: {(97, 6): 98, (98, 4): 97}.get((h, k), 0)

        def identity(h, pid):
            pid._obj.value = 44
            return 12
        desktop.identity.side_effect = identity
        with (patch("skyfall.preference_window._class", side_effect=lambda d,h: "wxWindowNR" if h == 97 else "#32770"),
              patch("skyfall.menu_preferences._caption", return_value="Preferences: Import / Export") as title):
            self.assertTrue(audio_dialog(desktop, 97, 44, 98))
            self.assertFalse(audio_dialog(desktop, 97, 44, 99))
            self.assertFalse(audio_dialog(desktop, 97, 45, 98))
            for caption in ("Preferences", "Preferences: Preferences", "Preferences: Playback - project", "Save"):
                title.return_value = caption
                self.assertFalse(audio_dialog(desktop, 97, 44, 98))
            title.return_value = "Preferences: Playback"
            desktop.identity.side_effect = lambda h, pid: identity(h, pid) + h
            self.assertFalse(audio_dialog(desktop, 97, 44, 98))

    def test_wrong_image_blocks_even_dialog_only_before_focus(self):
        lease, focus = Mock(), Mock()
        lease.image_path.return_value = "other/audacity.exe"
        with (patch("skyfall.tree_navigation.os", SimpleNamespace(name="nt")),
              patch("skyfall.target.bind", return_value=nullcontext(lease)),
              patch("skyfall.named_window.Desktop"),
              patch("skyfall.launch.executable", return_value=nullcontext(Path("approved/audacity.exe")))):
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                tree_navigation.navigate_preference(Mock(), "audacity", editors.AUDACITY["audprefs"],
                                                     44, 97, (1, 2), ApprovalStop(), Mock(), focus)
        focus.assert_not_called()
