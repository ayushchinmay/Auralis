import io
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from skyfall import speech_pack as pack, speech_worker, voice
from skyfall.config import load_config, validate_config
from skyfall.ollama import ProbeError
from skyfall.panel import Panel


class SpeechTests(unittest.TestCase):
    def test_opt_in_only_and_old_settings(self):
        config = load_config(Path(__file__).resolve().parents[1]/"config.yaml")
        self.assertIs(config["voice"].pop("vosk"), False)
        self.assertIs(validate_config(config)["voice"]["vosk"], False)
        for value in ("true", "model.dll", 1, None):
            config["voice"]["vosk"] = value
            with self.assertRaises(ValueError):
                validate_config(config)

    def test_single_segment_and_word_confidence(self):
        part = dict(text="open downloads", result=[dict(word="open", conf=.97), dict(word="downloads", conf=.8)])
        self.assertEqual(speech_worker.result([part]), "match 80 open downloads")
        for parts in ([], [part, part], [dict(part, text="open")], [dict(part, text="open [unk]")]):
            self.assertEqual(speech_worker.result(parts), "abstain")
        for value in (float("nan"), True, -1, 1.1):
            part["result"][0]["conf"] = value
            self.assertEqual(speech_worker.result([part]), "abstain")

    def test_exact_match_or_independent_confirmation(self):
        words = {"next tab": "Next tab", "open downloads": "Open downloads"}
        confirm = Mock(return_value="Next tab")
        for score, answer, invoke in ((49, (None, False), False), (50, ("Next tab", False), True),
                                      (89, ("Next tab", False), True), (90, ("Next tab", False), False)):
            confirm.reset_mock()
            self.assertEqual(voice.decode_natural(f"match {score} next tab".encode(), words, 65, True, confirm), answer)
            self.assertEqual(confirm.called, invoke)
        confirm.return_value = "Open downloads"
        self.assertEqual(voice.decode_natural(b"match 50 next tab", words, 65, True, confirm), (None, False))
        self.assertEqual(voice.decode_natural(b"match 80 next tab", words, 65, True, confirm), ("Next tab", True))
        self.assertEqual(voice.decode_natural(b"match 80 next tab", words, 65, False), ("Next tab", True))
        self.assertEqual(voice.decode_natural(b"match 89 next tab", words, 90, False), (None, False))

    def test_new_phrasing_is_limited_to_reviewed_navigation(self):
        confirm = Mock()
        for question in ("where is my password", "how do i delete this", "open login", "send email",
                         "where is the buy button", "go to my credit card", "approve payment", "run routine mix"):
            self.assertEqual(voice.decode_natural(("match 99 "+question).encode(), {}, 65, True, confirm), (None, False))
        phrase = b"match 100 where do i choose the audio output"
        self.assertEqual(voice.decode_natural(phrase, {}, 65, False, confirm), (None, False))
        self.assertEqual(voice.decode_natural(phrase, {}, 65, True, confirm),
                         ("Where do I choose the audio output", True))
        confirm.assert_not_called()
        for value in (b"match 102 open app", b"match 1 next\nmatch 1 first", b"match 99 open a.exe",
                      b"match 90 open "+b"x"*141, b"match 90 open"+b" it"*24, b"match 90 open \xff"):
            with self.assertRaises(ProbeError):
                voice.decode_natural(value, {}, 65, True)

    def test_review_precedes_even_automatic_routines_and_sites(self):
        for text in ("Open downloads", "Run routine Mix", "Open Chrome", "Open YouTube", "Solve Sudoku"):
            panel = Mock()
            panel.automatic_action.return_value = True
            Panel.voice_draft(panel, voice.Draft(text, "draft", 1400, 35, True, review_only=True))
            panel.text.set.assert_called_once_with(text)
            panel.message.assert_called_once()
            panel.automatic_action.assert_not_called()
            panel.request_routine.assert_not_called()
            panel.open_destination.assert_not_called()
            panel.preview_visit.assert_not_called()

    def test_no_custom_engine_or_missing_preferences(self):
        with patch.object(voice, "compiled_helper") as compile_helper, self.assertRaisesRegex(ProbeError, "voice_pack"):
            voice.listen(Mock(preferences=None), {"voice": dict(voice.DEFAULTS, vosk=True)}, approved=True,
                         focus=1, finder=False, stop=Event(), update=Mock())
        compile_helper.assert_not_called()


class PackTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.cancel = Event()
        files = {}
        sources = []
        self.payloads = {}
        for name, member in (("abc.dll", "vosk/abc.dll"), ("en/conf/m", "vosk-model-small-en-us-0.15/conf/m")):
            buf = io.BytesIO()
            content = name.encode()
            files[name] = len(content), sha256(content).hexdigest()
            with ZipFile(buf, "w") as archive:
                archive.writestr(member, content)
                archive.writestr("../ignored", b"never extract")
            raw = self.payloads[name] = buf.getvalue()
            sources.append((name, len(raw), sha256(raw).hexdigest()))
        self.enterContext(patch.multiple(pack, FILES=files, SOURCES=sources))
        self.download = self.enterContext(patch.object(pack, "_download", side_effect=lambda url, *_: self.payloads[url]))
        self.folder = pack.location(self.base)

    def install(self):
        pack.install(self.base, self.cancel, lambda _: None)

    def test_verified_contents_reused_without_network_or_overwrite(self):
        self.install()
        self.assertEqual({p.relative_to(self.folder).as_posix() for p in self.base.rglob("*") if p.is_file()},
                         set(pack.FILES))
        self.install()
        self.assertEqual(self.download.call_count, 2)
        extra = self.folder / "unexpected.dll"
        extra.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(extra.read_bytes(), b"keep")
        self.assertEqual(self.download.call_count, 2)

    def test_changed_library_and_hardlinks_block_load(self):
        self.install()
        library = self.folder / "abc.dll"
        (self.base/"other").hardlink_to(library)
        with self.assertRaises(ValueError):
            self.install()
        (self.base/"other").unlink()
        library.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(library.read_bytes(), b"changed")

    def test_cancel_and_damaged_download_never_publish(self):
        self.cancel.set()
        with self.assertRaises(ValueError):
            self.install()
        self.download.assert_not_called()
        self.cancel.clear()
        self.payloads["en/conf/m"] = bytes(len(self.payloads["en/conf/m"]))
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.folder.exists())
        self.assertFalse(list(self.folder.parent.iterdir()))
