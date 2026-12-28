"""Local routine records and planning only. No desktop, process startup or inference."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from skyfall.routines import Routine, Routines, from_command, lookup


class RoutineTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / "profile" / "data"
        self.data.mkdir(mode=0o700, parents=True)
        self.store = Routines(self.data)
        self.item = from_command("Morning setup", "Where is the task manager in Chrome?")

    def test_exact_navigation_round_trip_and_startup_scope(self):
        self.assertEqual(self.item.steps, (("chrome", False, ("tasks",)),))
        self.assertEqual(self.item.command(), "Open Browser Task Manager in Chrome")
        self.assertEqual(self.item.describe(), "Use running Chrome → Browser Task Manager")
        self.assertIn("Open Chrome → Browser Task Manager\nStarting apps", self.item.describe(startup=True))
        for command, steps in (
            ("Open Word", (("winword", True, ()),)),
            ("Open VS Code and File Explorer", (("code", True, ()), ("explorer", True, ()))),
            ("Open Chrome then open downloads then open Search in VS Code then Problems",
             (("chrome", True, ("downloads",)), ("code", False, ("find", "problems")))),
            ("Show me where downloads go in Chrome then show me compiler warnings in VS Code",
             (("chrome", False, ("downloadprefs",)), ("code", False, ("problems",)))),
            ("Open VS Code then open Search then Problems", (("code", True, ("find", "problems")),)),
        ):
            with self.subTest(command=command):
                item = from_command("Daily", command)
                self.assertEqual(item.steps, steps)
                self.assertEqual(from_command(item.name, item.command()), item)
                self.assertEqual("use the network" in item.describe(), any(s[1] for s in steps))

    def test_return_view_is_preserved_in_the_routine_preview(self):
        text = "Open Chrome and VS Code then switch back to Chrome and open Downloads"
        item = from_command("Research", text)
        self.assertEqual(item.command(), text)
        for startup in (False, True):
            self.assertIn("Switch back to Chrome → Downloads", item.describe(startup=startup))
        with self.assertRaises(ValueError):
            Routine("Bad", item.steps[:-1] + (("chrome", False, ("tasks",)),)).command()

    def test_return_round_trip_retains_focus_only(self):
        text = "Open Chrome and VS Code then switch back to Chrome"
        item = from_command("Research", text)
        self.assertEqual(item.command(), text)
        self.assertIn("Switch back to Chrome", item.describe(startup=True))
        self.assertEqual(item.steps[-1], ("chrome", False, ()))
        for app in ("code", "winword"):
            with self.assertRaises(ValueError):
                Routine("Bad", item.steps[:-1] + ((app, False, ()),)).command()

    def test_invalid_names_and_non_navigation_requests(self):
        for name in (None, "", " one", "one ", "one  two", "one\ntwo", "one two three four five",
                     "Résumé", "private key 1", "A"*33, "My Passwords", "api key", "user@example.org"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                from_command(name, "Open Chrome")
        for command in (None, "Open Search", "Open Chrome then run cmd", "Open Chrome https://example.org",
                        "Open Word then save", "Where can I change keys in VS Code?", "Hide minimap in VS Code",
                        "Open task manager in Chrome then open Edge", "Open Edge and Edge", "Open Word\n"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                from_command("Morning setup", command)

    def test_untrusted_steps_cannot_bypass_the_parser(self):
        for steps in ((), (("chrome", 1, ()),), (("chrome", 0, ("tasks",)),), (("chrome", False, ()),),
                      (("other", True, ()),), (("chrome", False, ("website",)),),
                      (("code", False, ("settings",)),), (("code", True, ["find"]),),
                      (("code", True, ("find", "find")),), (("chrome", True, ()),)*2,
                      tuple((app, True, ()) for app in ("chrome", "code", "excel", "winword", "msedge"))):
            item = Routine("Work", steps)
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                self.store.save(item, self.store.read(), approved=True)
        self.assertFalse(self.store.path.exists())

    def test_archive_is_reviewed_append_only_and_name_can_be_reused(self):
        zero = self.store.read()
        self.assertEqual(zero, (0, ()))
        with self.assertRaises(ValueError):
            self.store.save(self.item, zero, approved=1)
        self.assertFalse(self.store.path.exists())
        one = self.store.save(self.item, zero, approved=True)
        self.assertEqual(lookup(one[1], "MORNING setup"), self.item)
        self.assertIsNone(lookup(one[1], "Morning"))
        original = (self.store.path / "0001.json").read_bytes()
        self.assertEqual(json.loads(original), dict(name="Morning setup", action="save",
                                                    steps=[["chrome", False, ["tasks"]]]))
        other = from_command("morning setup", "Open Excel")
        for method, item, snapshot, approval in (
            (self.store.save, other, one, True), (self.store.archive, other, one, True),
            (self.store.archive, self.item, one, False), (self.store.archive, self.item, zero, True),
        ):
            with self.assertRaises(ValueError):
                method(item, snapshot, approved=approval)
        two = self.store.archive(self.item, one, approved=True)
        self.assertEqual(two, (2, ()))
        self.assertEqual((self.store.path / "0001.json").read_bytes(), original)
        with self.assertRaises(ValueError):
            self.store.save(other, zero, approved=True)
        self.assertEqual(self.store.save(other, two, approved=True), (3, (other,)))
        self.assertEqual(Routines(self.data).read(), (3, (other,)))

    def test_corrupt_history_fails_closed(self):
        self.store.path.mkdir(mode=0o700)
        file = self.store.path / "0001.json"
        entry = dict(name="Work", action="save", steps=[["chrome", True, []]])
        for change in (dict(extra="command"), dict(action="archive"), dict(action="run"), dict(steps="chrome"),
                       dict(steps=[["chrome", 1, []]]), dict(steps=[["chrome", True, ""]]),
                       dict(steps=[["chrome", False, ["website"]]]), dict(name="token")):
            file.write_text(json.dumps(entry | change), encoding="utf8")
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.store.read()
        file.write_text(json.dumps(entry), encoding="utf8")
        (self.store.path / "0002.json").write_text(json.dumps(entry | dict(name="WORK")), encoding="utf8")
        with self.assertRaises(ValueError):
            self.store.read()

    def test_active_limit_releases_one_slot_on_archive(self):
        snapshot = self.store.read()
        for letter in "ABCDEFGHIJKL":
            snapshot = self.store.save(from_command(letter, "Open Excel"), snapshot, approved=True)
        with self.assertRaises(ValueError):
            self.store.save(self.item, snapshot, approved=True)
        snapshot = self.store.archive(snapshot[1][0], snapshot, approved=True)
        revision, active = self.store.save(self.item, snapshot, approved=True)
        self.assertEqual((revision, len(active)), (14, 12))
