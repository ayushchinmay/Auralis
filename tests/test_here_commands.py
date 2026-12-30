from contextlib import nullcontext
import io
from threading import Event
import unittest
from unittest.mock import Mock, patch

from skyfall import here_commands as here, navigation, voice
from tests.voice_wire import expand


APPS = ("chrome", "msedge", "code")


class HereCommandsTests(unittest.TestCase):
    def test_spoken_goal_routes_are_scoped_and_unlisted_phrasings_need_review(self):
        for app, phrase, keys in (
                ("chrome", "which tab is using the most memory here", ("tasks",)),
                ("chrome", "show me where to save battery in this browser", ("performance",)),
                ("msedge", "show me where to save battery here", ("system",)),
                ("code", "show me my uncommitted changes then show me compiler warnings here",
                 ("scm", "problems"))):
            words = voice.vocabulary(False, ask=True, browser="named", here_app=app)
            draft, review = voice.decode_natural(("match 98 " + phrase).encode(), words, 70, True)
            self.assertFalse(review)
            self.assertEqual(here.for_window(app, draft), tuple((app, key) for key in keys))
        self.assertEqual(voice.decode_natural(b"match 98 which tabs are hogging all my memory here",
                                              {}, 70, True), ("Which tabs are hogging all my memory here", True))

    def test_explicit_app_uses_same_window_only_for_an_allowed_direct_tool(self):
        grammar = voice.vocabulary(False, ask=True, browser="named", here_app="chrome")
        browser = grammar["where is the task manager in chrome"]
        self.assertEqual(here.for_window("chrome", browser), (("chrome", "tasks"),))
        self.assertEqual(here.for_window("msedge", grammar["open extensions in edge"]),
                         (("msedge", "extensions"),))
        self.assertEqual(here.for_window("code", grammar["open source control in vs code"]),
                         (("code", "scm"),))
        self.assertFalse(here.for_window("msedge", browser))
        for text in ("Open Chrome", "Open Settings", "Open Downloads in Edge", "Open Chrome then open Downloads",
                     "Open History in Chrome then Open Downloads", "Open youtube in Chrome",
                     "Open camera permissions in Chrome", "Is the Home button on in Chrome?",
                     "Turn on the Home button in Chrome", "Open file in Chrome", "Now open Downloads"):
            self.assertFalse(here.for_window("chrome", text), text)

    def test_exact_aliases_use_only_verified_same_app_navigation(self):
        for app in APPS:
            forms = here.commands(app)
            self.assertEqual(len(forms), 48 if app == "code" else 63)
            for phrase, draft in forms.items():
                self.assertTrue(draft.endswith(" here"))
                self.assertTrue(phrase.endswith((" here", " in this window", " in this browser")))
                steps = here.routes(app, phrase)
                self.assertIn(len(steps), (1, 2))
                self.assertTrue(all(owner == app for owner, _ in steps))
                self.assertEqual(steps, here.routes(app, draft))
                if metric := here.measurement(app, phrase):
                    self.assertEqual(steps, ((app, "tasks"),))
                    self.assertEqual(here.measurement(app, draft), metric)
                else:
                    self.assertFalse(here.measurement(app, draft))
                    self.assertEqual(steps, navigation.plan(draft.removesuffix(" here"), app + ".exe"))
                self.assertIsNone(navigation.named_app(draft))
        self.assertEqual(here.routes("chrome", "open extensions then open task manager here"),
                         (("chrome", "extensions"), ("chrome", "tasks")))
        self.assertEqual(here.routes("msedge", "open downloads in this window"), (("msedge", "downloads"),))
        self.assertEqual(here.routes("code", "Open Source Control then open Problems here"),
                         (("code", "scm"), ("code", "problems")))
        self.assertEqual(here.routes("code", "open extensions here"), (("code", "addons"),))
        self.assertEqual(here.commands("chrome")["where is the task manager in this browser"],
                         "Open Task Manager here")
        self.assertEqual(here.commands("msedge")["where are my downloads here"], "Open Downloads here")
        self.assertEqual(here.commands("code")["where is the problems panel in this window"],
                         "Open Problems here")
        self.assertFalse(here.routes("code", "where are the extensions in this browser"))
        with patch.object(navigation, "plan", return_value=(("chrome", "history"),)):
            self.assertFalse(here.routes("chrome", "open task manager here"))
            self.assertNotIn("open task manager here", here.commands("chrome"))

    def test_no_fallback_to_unscoped_or_unlisted_requests(self):
        for app in (None, 1, [], "Chrome", "chrome.exe", "edge", "vscode", "explorer"):
            self.assertFalse(here.commands(app))
            self.assertFalse(here.routes(app, "open extensions here"))
        for app in APPS:
            for text in (None, [], "open extensions", "open extensions here ", "open  extensions here",
                         "open extensions here\n", "open extensions in Chrome here", "open github here",
                         "open downloads folder here", "open file here", "open chrome here", "read history here",
                         "turn on minimap here", "open extensions here then open settings", "open extensions\there",
                         "type hello here", "open settings then open extensions here", "open password manager here",
                         "upload my file here", "open " + "x" * 100 + " here"):
                self.assertFalse(here.routes(app, text))
        self.assertFalse(here.routes("code", "open downloads here"))
        self.assertFalse(here.routes("chrome", "open source control here"))
        self.assertFalse(here.routes("msedge", "open bookmarks here"))

    def test_only_explicit_named_ask_expands_the_grammar(self):
        for finder, ask, browser in ((True, True, "named"), (False, False, "named"), (False, True, None),
                                     (False, True, "puzzle"), (False, True, "chrome.exe"),
                                     (False, True, "desktop-tabs"), (False, False, "folder-answer")):
            base = voice.vocabulary(finder, ask=ask, browser=browser)
            self.assertEqual(base, voice.vocabulary(finder, ask=ask, browser=browser, here_app="chrome"))
        base = voice.vocabulary(False, ask=True, browser="named")
        self.assertEqual(base, voice.vocabulary(False, ask=True, browser="named", here_app="chrome.exe"))
        self.assertNotIn("open task manager here", base)
        for app in APPS:
            scoped = voice.vocabulary(False, ask=True, browser="named", here_app=app)
            extra = list(here.commands(app).items())
            if app in ("chrome", "msedge"):
                extra.extend((text.lower(), text) for text in (
                    "Solve Sudoku here", "Next Sudoku move here", "Sudoku hint here", "Check my Sudoku here"))
            self.assertEqual(list(scoped.items()), list(base.items()) + extra)

    def test_only_exact_browser_sudoku_phrases_include_the_window_grant(self):
        for app in ("chrome", "msedge"):
            words = voice.vocabulary(False, ask=True, browser="named", here_app=app)
            for draft in voice.PUZZLE_HERE:
                spoken = draft.lower()
                self.assertEqual(voice.decode_natural(("match 97 " + spoken).encode(), words, 70, True),
                                 (draft, False))
                self.assertEqual(voice.decode_natural(("match 80 " + spoken).encode(), words, 70, True),
                                 (draft, True))
                self.assertFalse(here.for_window(app, draft))
                unscoped = spoken.removesuffix(" here")
                self.assertNotIn(unscoped, words)
                self.assertIsNone(voice.decode_natural(("match 99 " + unscoped).encode(), words, 70, True)[0])
            for phrase in ("undo sudoku here", "resume sudoku here", "fix sudoku mistakes here",
                           "fix and solve sudoku here", "solve sudoku here then open downloads"):
                self.assertNotIn(phrase, words)
                self.assertIsNone(voice.decode_natural(("match 99 " + phrase).encode(), words, 70, True)[0])

    def test_windows_grammar_can_reject_missing_here_without_shifting_command_indices(self):
        names = tuple("a" * 31 + c for c in "abcdefghijkl")
        words = voice.vocabulary(False, ask=True, browser="named", here_app="chrome", routine_names=names)
        frames = [int(3000).to_bytes(2, "little") * 320] * 10 + [bytes(640)] * 26
        for index, text in ((list(words).index("solve sudoku here"), "Solve Sudoku here"), (len(words), None)):
            process = Mock()
            process.stdout = io.BytesIO(f"ready\nspeech\nmatch {index} 99\n".encode())
            process.wait.return_value = 0
            with patch.object(voice, "child", return_value=nullcontext(process)):
                draft = voice.transcribe("bridge", lambda: nullcontext(iter(frames)), False, voice.DEFAULTS,
                                         Event(), ask=True, browser="named", here_app="chrome", routine_names=names)
            self.assertEqual(draft.text, text)
            frame = process.stdin.write.call_args_list[0].args[0]
            entries = expand(frame)
            self.assertEqual(entries[:len(words)], list(words))
            self.assertEqual(entries[len(words):], ["solve sudoku", "next sudoku move", "sudoku hint",
                                                     "check my sudoku", "solve this sudoku", "check sudoku",
                                                     *here.missing_scope("chrome", words)])

    def test_wire_preserves_all_indices_with_twelve_routines(self):
        for app in APPS:
            for size in (14, 32):
                names = tuple("a" * (size - 1) + c for c in "abcdefghijkl")
                words = voice.vocabulary(False, ask=True, browser="named", here_app=app, routine_names=names)
                frame = voice.grammar_frame(words)
                self.assertLessEqual(len(frame) - 4, voice.MAX_GRAMMAR_BYTES)
                self.assertLessEqual(len(frame[4:].split(b"|")), voice.MAX_ENTRIES)
                self.assertEqual(expand(frame), list(words))
                for name in names:
                    self.assertIn("run routine " + name, words)

    def test_missing_scope_and_uncertain_dictation_require_review(self):
        from skyfall.panel import Panel
        regular = voice.vocabulary(False, ask=True, browser="named")
        scoped = voice.vocabulary(False, ask=True, browser="named", here_app="chrome")
        self.assertEqual(voice.decode_natural(b"match 98 open task manager here", scoped, 70, True),
                         ("Open Task Manager here", False))
        for grammar, reply in ((regular, b"match 98 open task manager here"),
                               (scoped, b"match 85 open task manager here"),
                               (scoped, b"match 99 open source control here")):
            text, review = voice.decode_natural(reply, grammar, 70, True)
            self.assertIs(review, True)
            panel = Mock()
            Panel.voice_draft(panel, voice.Draft(text, "draft", 700, 1, True, review_only=review))
            panel.automatic_action.assert_not_called()
            panel.open_destination.assert_not_called()

    def test_listen_passes_only_the_opted_in_grammar_to_the_bridge(self):
        words = voice.vocabulary(False, ask=True, browser="named", here_app="code")
        index = list(words).index("open source control in this window")
        process = Mock()
        process.stdout = io.BytesIO(f"ready\nspeech\nmatch {index} 98\n".encode())
        process.wait.return_value = 0
        frames = [int(3000).to_bytes(2, "little") * 320] * 10 + [bytes(640)] * 26
        with (patch.object(voice, "compiled_helper", side_effect=lambda _, name: nullcontext(name)),
              patch.object(voice, "child", return_value=nullcontext(process)),
              patch.object(voice, "microphone", return_value=nullcontext(frames))):
            draft = voice.listen(Mock(), {}, approved=True, finder=False, focus=42, update=Mock(), stop=Event(),
                                 ask=True, browser="named", here_app="code")
        self.assertEqual(draft.text, "Open Source Control here")
        self.assertFalse(draft.review_only)
        for word in tuple(here.missing_scope("code", words)):
            words.setdefault(word, None)
        self.assertEqual(process.stdin.write.call_args_list[0].args[0], voice.grammar_frame(words))
