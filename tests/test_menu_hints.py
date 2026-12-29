"""Saved menu order cannot supply a command or authorize a connection."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from skyfall.ask import Workspace
from skyfall.menu_hints import MenuHints
from skyfall.page_goals import Search, _TOPICS
from skyfall.tree_navigation import _hint_key


class MenuOrder(TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.data = Path(home.name) / "profile" / "data"
        self.data.mkdir(mode=0o700, parents=True)

    def connect(self, path=r"C:\Private\Company\Mixer.exe"):
        work = Workspace(Mock())
        work.check = Mock()
        work.check.image_name.return_value = "Mixer.exe"
        work.check.image_path.return_value = path
        work.pid, work.handle, work.writable = 123, 456, True
        work.load_menu_hints(self.data)
        return work

    def test_saved_order_is_opt_in_app_specific_and_consumed_once(self):
        work = self.connect()
        goal = Search(("buffer size",), control=True)
        alias = Search(("buffer length",), control=True)
        store = work.category_hints
        self.assertIsNone(store.offer(work, goal))
        work.page_categories[_hint_key(goal)] = (1, 3)
        self.assertEqual(store.offer(work, alias), (store, alias, (1, 3), False))
        self.assertFalse(store.folder.exists())
        for approved, order in ((False, (1, 3)), (1, (1, 3)), (True, (2, 3)), (True, (True, 3))):
            with self.assertRaises(ValueError):
                store.change(work, goal, order, archive=False, approved=approved)
        store.change(work, goal, (1, 3), archive=False, approved=True)
        raw = (store.folder / "0001.json").read_text()
        for private in ("Mixer", "Private", "buffer", "Company", "window", "pid", "setting"):
            self.assertNotIn(private, raw)
        other = self.connect(r"D:\Other\Mixer.exe")
        self.assertIsNone(other.category_hints.take(other, goal))
        fresh = self.connect()
        self.assertFalse(fresh.page_categories or fresh.tree_replay or fresh.settings_dialog)
        self.assertEqual(fresh.category_hints.take(fresh, alias), (1, 3))
        self.assertIsNone(fresh.category_hints.take(fresh, goal))
        fresh.category_hints.change(fresh, goal, (1, 3), archive=True, approved=True)
        reopened = self.connect()
        self.assertIsNone(reopened.category_hints.take(reopened, goal))
        self.assertEqual((store.folder / "0001.json").read_text(), raw)

    def test_saved_order_rechecks_path_snapshot_and_bounds(self):
        import json
        work = self.connect()
        goal = Search(_TOPICS["audio output"])
        work.page_categories[_hint_key(goal)] = (4, 3)
        work.category_hints.change(work, goal, (4, 3), archive=False, approved=True)
        fresh = self.connect()
        fresh.check.image_path.return_value = r"D:\Other\Mixer.exe"
        self.assertIsNone(fresh.category_hints.take(fresh, goal))
        fresh = self.connect()
        record = work.category_hints.folder / "0001.json"
        row = json.loads(record.read_text())
        record.write_text(json.dumps(dict(row, tab=1)))
        self.assertIsNone(fresh.category_hints.take(fresh, goal))
        with self.assertRaises(ValueError):
            fresh.category_hints.change(fresh, goal, (4, 3), archive=True, approved=True)
        for invalid in (dict(tab=True), dict(tab=6), dict(category=16), dict(command="go")):
            record.write_text(json.dumps(dict(row, **invalid)))
            self.assertIsNone(self.connect().category_hints)

    def test_only_public_topics_share_order(self):
        work = self.connect()
        store = work.category_hints
        for goal in (Search(("lookahead",)), Search(("lookahead",), control=True),
                     Search(("sample rate", "buffer size"), control=True, read_audio=True),
                     Search(("buffer size", "output device"), control=True)):
            work.page_categories[_hint_key(goal)] = (1, 1)
            self.assertIsNone(store.offer(work, goal))
            self.assertIsNone(store.take(work, goal))
        pair = Search(("buffer size", "sample rate"), control=True)
        reverse = Search(("sampling rate", "buffer length"), control=True)
        self.assertTrue(store.key(pair))
        self.assertEqual(store.key(pair), store.key(reverse))
        self.assertNotEqual(store.key(pair), store.key(Search(_TOPICS["sample rate"])))
        self.assertFalse(store.folder.exists())

    def test_reopen_with_only_a_verified_heading_and_archive(self):
        first = self.connect()
        self.assertFalse((self.data / "menu_hints").exists())
        first.preference_heading = "edit"
        first.menu_hints.change(first, "edit", archive=False, approved=True)
        raw = (self.data / "menu_hints" / "0001.json").read_text()
        for private in ("Private", "Company", "Mixer.exe", "window", "pid"):
            self.assertNotIn(private, raw)
        fresh = self.connect()
        self.assertEqual(fresh.preference_heading, "edit")
        self.assertIsNone(fresh.settings_dialog)
        self.assertFalse(fresh.tree_replay)
        self.assertFalse(fresh.page_categories)
        self.assertIsNone(self.connect(r"D:\Other\Mixer.exe").preference_heading)
        fresh.menu_hints.change(fresh, "edit", archive=True, approved=True)
        self.assertIsNone(fresh.preference_heading)
        self.assertIsNone(self.connect().preference_heading)
        self.assertEqual((self.data / "menu_hints" / "0001.json").read_text(), raw)

    def test_reject_missing_permission_unverified_or_stale_order(self):
        first, second = self.connect(), self.connect()
        first.preference_heading = second.preference_heading = "edit"
        for heading, approval in (("edit", False), ("file", True), ("edit", 1), ("save", True)):
            with self.assertRaises(ValueError):
                first.menu_hints.change(first, heading, archive=False, approved=approval)
        first.menu_hints.change(first, "edit", archive=False, approved=True)
        with self.assertRaises(ValueError):
            second.menu_hints.change(second, "edit", archive=False, approved=True)
        first.check.image_path.return_value = r"D:\Other\Mixer.exe"
        with self.assertRaises(ValueError):
            first.menu_hints.change(first, "edit", archive=True, approved=True)
        self.assertEqual(self.connect().preference_heading, "edit")

    def test_corrupt_records_do_not_supply_a_menu_command(self):
        work = self.connect()
        folder = self.data / "menu_hints"
        folder.mkdir(mode=0o700)
        (folder / "0001.json").write_text(
            '{"action":"save","app":"' + work.menu_hints.app + '","heading":"invoke settings"}')
        with self.assertRaises(ValueError):
            MenuHints.read(self.data, work.check)
        self.assertIsNone(self.connect().menu_hints)
        self.assertIsNone(self.connect().preference_heading)
