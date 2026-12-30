"""Offline tests for voice navigation to a verified Office or KiCad window."""
from contextlib import nullcontext
import io
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import here_commands as here, navigation, tool_choices, voice, voice_popup
from tests.voice_wire import expand


EXAMPLES = {
    "excel": ("menufreezepanes", "Open Freeze Panes in Excel", "where are freeze panes here"),
    "winword": ("menumargins", "Open Margins in Word", "where are the margins here"),
    "powerpnt": ("tabanimations", "Open Animations tab in PowerPoint", "where are the animations here"),
    "pcbnew": ("board", "Open Board Setup in KiCad PCB Editor", "where is board setup in this window"),
    "eeschema": ("schematicsetup", "Open Schematic Setup in KiCad Schematic Editor",
                 "where is schematic setup here"),
}


def vocabulary(app, names=()):
    return voice.vocabulary(False, ask=True, browser="named", here_app=app, routine_names=names)


class EditorHereTests(TestCase):
    def test_listening_examples_and_questions_share_the_exact_shortcut_destination(self):
        base = vocabulary(None)
        for app, (key, named, question) in EXAMPLES.items():
            with self.subTest(app=app):
                example = voice_popup._HERE[app][1].lower()
                words = vocabulary(app)
                self.assertNotIn(example, base)
                self.assertNotIn(question, base)
                self.assertEqual(words[example], words[question])
                self.assertIn(named, words.values())
                self.assertEqual(here.for_window(app, named), ((app, key),))
                self.assertEqual(here.for_window(app, words[question]), ((app, key),))
                self.assertEqual(voice.decode_natural(b"match 98 " + example.encode(), words, 70, True),
                                 (words[question], False))
                self.assertTrue(voice.decode_natural(b"match 80 " + example.encode(), words, 70, True)[1])
                for other in EXAMPLES.keys() - {app}:
                    self.assertFalse(here.for_window(other, words[question]))
                    self.assertFalse(here.for_window(other, named))

    def test_only_five_single_navigation_destinations_per_editor(self):
        for app in EXAMPLES:
            destinations = set()
            for phrase, draft in here.commands(app).items():
                steps = here.routes(app, phrase)
                self.assertEqual(len(steps), 1)
                self.assertEqual(steps[0][0], app)
                self.assertEqual(steps, here.routes(app, draft))
                self.assertEqual(steps, tool_choices.routes(app, draft.removesuffix(" here")))
                self.assertIn(steps[0][1], navigation.LABELS)
                self.assertFalse(here.for_window(app, draft.removesuffix(" here")))
                destinations.add(steps)
            self.assertEqual(len(destinations), 5)
            for text in ("Open Chrome here", "Open Freeze Panes then save here", "Open Terminal here",
                         "Freeze the top row here", "Insert page number here", "Save here",
                         "Apply changes here", "Open schematic setup here\n",
                         "Open Insert tab here then open Review tab here", "Run design rules here",
                         "Open PowerPoint then open Layout", "Open symbols here", "Open Preferences here"):
                self.assertFalse(here.for_window(app, text))
        with patch.object(navigation, "plan", return_value=(("excel", "tabinsert"),)):
            self.assertNotIn("open freeze panes here", here.commands("excel"))
            self.assertFalse(here.for_window("excel", "Open Freeze Panes menu here"))

    def test_windows_frames_preserve_indices_and_include_noncommands_for_missing_scope(self):
        for size in (14, 32):
            names = tuple("a" * (size-1) + c for c in "abcdefghijkl")
            for app in EXAMPLES:
                with self.subTest(app=app, length=size):
                    words = vocabulary(app, names)
                    extra = list(here.missing_scope(app, words))
                    self.assertIn(voice_popup._HERE[app][1].lower().removesuffix(" here"), extra)
                    self.assertFalse(words.keys() & set(extra))
                    extended = dict(words, **dict.fromkeys(extra))
                    frame = voice.grammar_frame(extended)
                    self.assertEqual(expand(frame), list(extended))
                    self.assertLessEqual(len(frame[4:].split(b"|")), voice.MAX_ENTRIES)
                    self.assertLessEqual(len(frame) - 4, voice.MAX_GRAMMAR_BYTES)
                    self.assertIsNone(voice.decode(f"match {len(words)} 99".encode(), extended, 70))

    def test_speech_bridge_cannot_turn_a_rejection_index_into_an_action(self):
        words = vocabulary("excel")
        samples = [int(3000).to_bytes(2, "little") * 320] * 10 + [bytes(640)] * 26
        for index, expected in ((list(words).index("open freeze panes here"), "Open Freeze Panes menu here"),
                                (len(words), None)):
            process = Mock()
            process.stdout = io.BytesIO(f"ready\nspeech\nmatch {index} 98\n".encode())
            process.wait.return_value = 0
            with patch.object(voice, "child", return_value=nullcontext(process)):
                draft = voice.transcribe("bridge", lambda: nullcontext(iter(samples)), False, voice.DEFAULTS,
                                         Event(), ask=True, browser="named", here_app="excel")
            self.assertEqual(draft.text, expected)
            sent = expand(process.stdin.write.call_args_list[0].args[0])
            self.assertEqual(sent[:len(words)], list(words))
            self.assertIn("open freeze panes", sent[len(words):])
