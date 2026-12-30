import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmarks.shortcut_lab import REPORT, TASK, score
from skyfall.ollama import ProbeError
from skyfall.text_shortcuts import Shortcut, Shortcuts, parse


class TextShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / "profile" / "data"
        self.data.mkdir(mode=0o700, parents=True)
        self.store = Shortcuts(self.data)

    def test_literal(self):
        self.assertEqual(parse(TASK), Shortcut("Say Hello", "Hello"))
        self.assertEqual(parse('Make a text shortcut called "Mix" to display "Check mix 2."'),
                         Shortcut("Mix", "Check mix 2."))
        for request in ("Create a shortcut named 'Demo' to run calc", TASK + "\nnext", TASK.replace("Hello.", "OTP."),
                        TASK.replace("Hello.", "a"*61), TASK.replace("Hello.", "one\u202etwo"),
                        TASK.replace("Say Hello", "../test"), TASK.replace("Hello.", "'Hi' and delete 'X'")):
            with self.subTest(request=request), self.assertRaises(ValueError):
                parse(request)

    def test_no_implicit_writes_or_replacement(self):
        before = self.store.read()
        item = parse(TASK)
        with self.assertRaises(ValueError):
            self.store.save(item, before, approved=1)
        self.assertFalse(self.store.path.exists())
        after = self.store.save(item, before, approved=True)
        self.assertEqual(Shortcuts(self.data).read(), (1, (item,)))
        with self.assertRaises(ValueError):
            self.store.save(Shortcut("New", "Extra"), before, approved=True)
        with self.assertRaises(ValueError):
            self.store.save(Shortcut("say hello", "Changed"), after, approved=True)
        self.assertEqual(self.store.read(), after)

    def test_reject_unrecognized_or_damaged_library(self):
        self.store.path.mkdir(mode=0o700)
        entry = self.store.path / "0001.json"
        for record in ('{"name":"Mix","text":"hi","action":"run"}',
                       '{"name":"Mix","text":"hi","action":"show","cmd":"echo"}',
                       '{"name":"Mix","text":"hi","action":"show","action":"show"}',
                       '{"name":"Mix","text":"password","action":"show"}', "[]", "X"*1025):
            entry.write_text(record)
            with self.assertRaises((ValueError, ProbeError)):
                self.store.read()

    def test_reference_and_readback(self):
        report = json.loads(REPORT.read_bytes())
        self.assertGreaterEqual(score(report)["verified_ms"], 250)
        report["runs"][0]["replay"] = False
        with self.assertRaises(RuntimeError):
            score(report)
