"""Closed VLC Tools menu commands and terminal dialog rules."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall import app_guide, app_sequence, editors, goal_views, launch, navigation, voice
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


class VlcNavigation(unittest.TestCase):
    def test_routes_round_trip_and_have_spoken_forms(self):
        commands = voice.vocabulary(False, ask=True, browser="named")
        self.assertNotIn("point to the next tab", commands)
        self.assertIn("point to the next tab", voice.vocabulary(False, ask=True, browser="vlc.exe"))
        self.assertEqual(len(editors.DESTINATIONS["vlc"]), 18)
        for key, item in editors.DESTINATIONS["vlc"].items():
            with self.subTest(key=key):
                route = (("vlc", key),)
                prompt = commands["open " + item.title.lower() + " in v l c"]
                self.assertEqual(navigation.named_app(prompt), "vlc")
                self.assertEqual(navigation.plan(prompt, "VLC.exe"), route)
                self.assertEqual(navigation.cost(route), 4 if key in editors.VLC_EFFECT_PAGES else
                                 3 if key == "vlcvideo" else 2)
                self.assertEqual(app_guide.lookup(None, item.title+" in VLC")[2], item.path)
                for alias in item.aliases:
                    self.assertEqual(navigation.plan("Open "+alias, "vlc.exe"), route)
                for command, explicit in ((prompt, False), ("Open VLC then open "+item.title, True)):
                    steps = (("vlc", explicit, (key,)),)
                    self.assertEqual(app_sequence.fixed_steps(command), steps)
                    self.assertEqual(app_sequence.fixed_steps(app_sequence.fixed_command(steps)), steps)

    def test_questions_reach_actual_tools_without_model(self):
        work = Workspace(Mock())
        work.check = Mock()
        work.check.image_name.return_value = "vlc.exe"
        for command, key in (
                ("Where can I find the equalizer in VLC?", "vlcequalizer"),
                ("Show me where to adjust the equalizer in VLC", "vlcequalizer"),
                ("Open rotation settings in VLC", "vlcgeometry"),
                ("Open advanced audio in VLC", "vlcaudioadvanced"),
                ("Open advanced video in VLC", "vlcvideoadvanced"),
                ("Where are Preferences in VLC?", "vlcprefs"),
                ("Where can I fix subtitle delay in VLC?", "vlcsync"),
                ("Where are the video effects in VLC?", "vlcvideo"),
                ("Open video filters in VLC", "vlcvideo"),
                ("Show me where to adjust video effects in VLC", "vlcvideo"),
                ("Show me where to sync audio with video in VLC", "vlcsync"),
                ("Where is the audio codec in VLC media player?", "vlccodec"),
                ("In VLC, show me which codec this video uses", "vlccodec"),
                ("Show me the video metadata in VLC", "vlcinfo"),
                ("Where can I change my toolbar layout in VLC?", "vlctoolbars")):
            with self.subTest(command=command), patch("skyfall.ask.os", SimpleNamespace(name="nt")):
                self.assertEqual(navigation.named_app(command), "vlc")
                self.assertEqual(navigation.plan(command, "vlc.exe"), (("vlc", key),))
                self.assertFalse(goal_views.groups(command))
                view = work.preview(command, ai=True)
                self.assertEqual(view.outcome, "preview")
                self.assertIn("Tools", view.detail)

    def test_model_is_scoped_and_changes_are_not_navigation(self):
        text = "Show me audio filters for my music in VLC"
        self.assertIsNone(navigation.named_app(text))
        self.assertEqual(navigation.named_app(text, ai=True), "vlc")
        item, = goal_views.single(text, "vlc.exe")
        self.assertEqual(list(dict(item.choices)), ["vlceffects"])
        for command in ("Enable compressor in VLC", "Open Advanced in VLC", "Crop my video in VLC",
                        "Where can I play a file in VLC?", "Open a network stream in VLC",
                        "Where can I type a password in VLC?", "Show me how to save settings in VLC",
                        "Change subtitle delay in VLC", "Open preferences in VLC then click Save",
                        "Open presets in VLC", "Play my video in VLC", "Open settings in VLC\n",
                        "Open Preferences in VLC then open Chrome", text+" then open Chrome",
                        "Open Codec Information then Media Information in VLC",
                        "Open VLC then open effects then open Chrome"):
            with self.subTest(command=command):
                self.assertIsNone(navigation.named_app(command, ai=True))
                self.assertIsNone(launch.request(command))
                self.assertFalse(app_sequence.parse(command, ai=True))
                with self.assertRaises(ValueError):
                    app_sequence.fixed_steps(command)
        self.assertTrue(app_sequence.parse("Open Chrome then open subtitle sync in VLC"))
        self.assertTrue(app_sequence.parse("Open VLC and Chrome"))

    def test_effects_require_the_correct_media_and_a_terminal_dialog(self):
        for phrase, expected in (("equalizer for my music", "vlcequalizer"),
                                 ("video filters for my movie", "vlcvideo"),
                                 ("audio filters for my music", "vlceffects")):
            purpose, = goal_views.single("Show me " + phrase + " in VLC", "vlc.exe")
            self.assertEqual(tuple(dict(purpose.choices)), (expected,))
        for text in ("Enable video effects in VLC", "Open video effects then save in VLC",
                     "Open Video Effects in VLC then open Word", "Apply video filters in VLC"):
            self.assertFalse(navigation.plan(text, "vlc.exe"))
            self.assertFalse(app_sequence.parse(text, ai=True))
        self.assertEqual(voice.vocabulary(False, ask=True, browser="vlc.exe")["open video effects"],
                         "Open Video Effects")

    def test_picked_process_must_match_the_verified_image(self):
        approved = Path("approved/vlc.exe")
        check = Mock()
        routes = (("vlc", "vlcprefs"),)
        with (patch("skyfall.launch.executable", return_value=nullcontext(approved)) as lease,
              patch("skyfall.named_window.Desktop", return_value="desktop"),
              patch("skyfall.target.bind", return_value=nullcontext(check)) as bind):
            check.image_path.return_value = str(approved)
            with navigation.checked_image(routes, 1, 2):
                pass
            bind.assert_called_once_with(1, 2)
            lease.assert_called_once_with("vlc", "desktop")
            check.image_path.return_value = "other/vlc.exe"
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"), navigation.checked_image(routes, 1, 2):
                self.fail("unexpected dispatch")
