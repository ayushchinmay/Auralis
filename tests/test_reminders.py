from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest

from skyfall.ollama import ProbeError
from skyfall.reminders import parse, Reminders
from benchmarks.reminder_lab import REPORT, score


NOW = datetime(2028, 2, 28, 12, 30)
REQUEST = "Add a reminder 'Call the dentist' for tomorrow at 9 AM."


class ReminderTests(unittest.TestCase):
    def test_published_comparison(self):
        data = json.loads(REPORT.read_bytes())
        self.assertGreaterEqual(score(data)["verified_ms"], 250)
        data["runs"][0]["restart"] = False
        with self.assertRaises(RuntimeError):
            score(data)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / "profile" / "data"
        self.data.mkdir(parents=True, mode=0o700)
        self.store = Reminders(self.data)
        self.item = parse(REQUEST, NOW)

    def test_dates(self):
        self.assertEqual(self.item.title, "Call the dentist")
        self.assertEqual(self.item.due, datetime(2028, 2, 29, 9))
        for text, expected in (
                ("Remind me to check the mix today at 1:25 pm", datetime(2028, 2, 28, 13, 25)),
                ("Set reminder to pack tomorrow at 12 AM", datetime(2028, 2, 29)),
                ('Create a reminder "Mail forms" for 2029-01-31 at 12 PM', datetime(2029, 1, 31, 12)),
                ("Remind me to check EQ tomorrow at 16:42", datetime(2028, 2, 29, 16, 42))):
            self.assertEqual(parse(text, NOW).due, expected)
        self.assertEqual(parse(REQUEST, datetime(2028, 12, 31)).due, datetime(2029, 1, 1, 9))

    def test_refusal(self):
        for text in ("Check email", "Call today at 1 AM", "Call tomorrow at 8", "Call tomorrow at 25:30",
                     "Email password tomorrow at 9 AM", "Call daily at 8 AM", "Send tomorrow at 9 AM and 10 AM",
                     "Meet 2029-02-29 at 08:00", "Call tomorrow at 0 PM", "Call tomorrow at 9:60 AM",
                     "Call\nSam tomorrow at 9 AM", "Meet tomorrow at 9 AM then launch mail"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse("Remind me to " + text, NOW)
        self.assertFalse(self.store.path.exists())

    def save(self, item, snap, approved=True, now=NOW):
        return self.store.save(item, snap, approved=approved, now=now)

    def test_review_and_restart(self):
        before = self.store.read()
        for approval in (False, None, 1):
            with self.assertRaises(ValueError):
                self.save(self.item, before, approval)
        with self.assertRaises(ValueError):
            self.save(self.item, before, now=self.item.due)
        self.assertFalse(self.store.path.exists())
        after = self.save(self.item, before)
        self.assertEqual(Reminders(self.data).read(), (1, (self.item,)))
        self.assertNotIn("dentist", repr(self.item))
        with self.assertRaises(ValueError):
            self.save(self.item, after)
        with self.assertRaises(ValueError):
            self.save(replace(self.item, title="Other"), before)
        self.assertEqual(self.store.read(), after)
        prior = (self.store.path / "0001.json").read_bytes()
        done = self.save(replace(self.item, done=True), after)
        self.assertTrue(done[1][0].done)
        self.assertEqual(self.save(self.item, done), (3, (self.item,)))
        self.assertEqual((self.store.path / "0001.json").read_bytes(), prior)

    def test_conflict(self):
        self.store.path.mkdir(mode=0o700)
        path = self.store.path / "0001.json"
        path.write_bytes(b"unrelated data")
        with self.assertRaises((ValueError, ProbeError)):
            self.save(self.item, (0, ()))
        self.assertEqual(path.read_bytes(), b"unrelated data")
        self.assertEqual(list(self.store.path.iterdir()), [path])
