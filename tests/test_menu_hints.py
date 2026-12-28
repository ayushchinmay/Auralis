"""Saved menu order cannot supply a command or authorize a connection."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from skyfall.ask import Workspace
from skyfall.menu_hints import MenuHints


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
