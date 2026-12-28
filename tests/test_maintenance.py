from contextlib import chdir, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from skyfall.cli import main
from skyfall.config import load_config
from skyfall.maintenance import inspect_app, locked, maintain, runtime_hashes, valid_names
from skyfall.preferences import save, snapshot


CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.home / "profile"
        self.app = self.root / "app"
        self.path = self.root / "data/config.local.yaml"
        self.settings = load_config(CONFIG)
        self.release = dict(version="0.29.0", files={k+".py": "# example" for k in (
            "panel", "maintenance", "__init__", "cli")}, config=CONFIG.read_text(encoding="utf8"))
        self.update = dict(self.release, version="0.30.0")

    def run_action(self, action, release=None):
        return maintain(self.root, release or self.release, action)

    def test_lifecycle_preserves_data_and_recovery(self):
        self.assertEqual(self.run_action("status"), "Not installed")
        self.assertFalse(self.root.exists())
        self.run_action("install")
        self.assertEqual(inspect_app(self.app), "0.29.0")
        note = self.path.with_name("personal note")
        note.write_bytes(b"private")
        self.settings["safety"]["max_batch"] = 3
        save(self.path, None, self.settings)
        with self.assertRaises(ValueError):
            self.run_action("update")
        self.run_action("update", self.update)
        self.assertEqual(self.run_action("status"), "Installed 0.30.0")
        with self.assertRaises(ValueError):
            self.run_action("update")
        self.run_action("uninstall")
        self.assertFalse(self.app.exists())
        self.assertEqual({inspect_app(p) for p in self.root.glob("recovery-*")}, {"0.29.0", "0.30.0"})
        self.run_action("install")
        self.assertEqual(load_config(self.path), self.settings)
        self.assertEqual(note.read_bytes(), b"private")

    def test_refuse_unknown_profile_and_extra_files(self):
        self.root.mkdir()
        with self.assertRaises(OSError):
            self.run_action("install")
        self.root = self.home / "owned"
        self.app = self.root / "app"
        self.run_action("install")
        note = self.app / "personal note"
        note.write_bytes(b"untouched")
        for action in ("uninstall", "update"):
            with self.assertRaises(ValueError):
                self.run_action(action, self.update)
        self.assertEqual(note.read_bytes(), b"untouched")

    def test_refuse_mutations_and_locked_install(self):
        self.run_action("install")
        with locked(self.root), self.assertRaises(ValueError):
            self.run_action("uninstall")
        (self.app / "skyfall/panel.py").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.run_action("uninstall")

    def test_failed_switch_restores_old_version(self):
        self.run_action("install")
        rename = Path.rename
        def fail(stage, destination):
            if stage.name.startswith("staging-"):
                raise OSError
            return rename(stage, destination)
        with patch.object(Path, "rename", fail), self.assertRaises(OSError):
            self.run_action("update", self.update)
        self.assertEqual(inspect_app(self.app), "0.29.0")

    def test_no_escape_or_case_collisions(self):
        for name in ("../file.py", "x/y.py", "x\\y.py", "NUL.py", "x.py:stream", "PANEL.py", "foreign.exe"):
            with self.subTest(name), self.assertRaises(ValueError):
                valid_names([*self.release["files"], name])

    def test_preferences_backups_and_protections(self):
        self.run_action("install")
        save(self.path, None, self.settings)
        original = snapshot(self.path)
        for part, key, bad in (("safety", "dry_run", False), ("safety", "exclude_password_fields", False),
                               ("hardware", "max_loaded_models", 2), ("ollama", "url", "https://external.invalid")):
            invalid = deepcopy(self.settings)
            invalid[part][key] = bad
            with self.assertRaises(ValueError):
                save(self.path, original, invalid)
            self.assertEqual(snapshot(self.path), original)
        self.settings["roles"]["reflex_router"]["num_ctx"] = 1024
        save(self.path, original, self.settings)
        self.assertEqual(next(self.path.parent.glob("previous-*")).read_bytes(), original)
        with self.assertRaises(ValueError):
            save(self.path, original, self.settings)
        with chdir(self.path.parent), patch("skyfall.panel.launch") as panel, redirect_stdout(StringIO()):
            self.assertEqual(main(["panel"]), 0)
            self.assertEqual(panel.call_args.args[0], self.settings)
            self.assertEqual(main(["panel", "--config", "config.yaml"]), 0)
            self.assertIsNone(panel.call_args.args[1].preferences)
            self.assertEqual(panel.call_args.args[0], json.loads(self.release["config"]))

    def test_refuse_hardlinks(self):
        self.run_action("install")
        self.path.hardlink_to(self.path.with_name("config.yaml"))
        with self.assertRaises(ValueError):
            snapshot(self.path)
        self.assertEqual(self.path.read_text(encoding="utf8"), self.release["config"])

    def bundle(self):
        source = self.home / "bundle"
        runtime = source / "runtime"
        (runtime / "DLLs").mkdir(mode=0o700, parents=True)
        for name in ("python.exe", "pythonw.exe", "LICENSE.txt", "DLLs/_tkinter.pyd"):
            (runtime/name).write_bytes(b"synthetic")
        (source/"Open Computer Use.exe").write_bytes(b"stub")
        return dict(self.update, bundle=source, runtime=runtime_hashes(runtime),
                    windows_launcher=sha256(b"stub").hexdigest())

    @unittest.skipUnless(os.name == "nt", "Windows Shell links")
    def test_start_menu_install_recovery_and_collision(self):
        programs = self.home / "Fixture Programs"
        programs.mkdir()
        link = programs / "Open Computer Use.lnk"
        receipt = self.root / "data/start-menu.sha256"
        incoming = self.bundle()
        later = dict(incoming, version="0.31.0")
        notices = []
        with patch("skyfall.maintenance.programs_folder", return_value=programs) as folder:
            maintain(self.root, incoming, "install")
            folder.assert_not_called()
            self.assertFalse(link.exists())
            maintain(self.root, later, "update", shortcut=True, notices=notices)
            original = link.read_bytes()
            self.assertEqual(original[:4], b"L\0\0\0")
            self.assertEqual(receipt.read_text(), sha256(original).hexdigest())
            maintain(self.root, dict(later, version="0.32.0"), "update", shortcut=True, notices=notices)
            self.assertEqual(link.read_bytes(), original)
            self.run_action("uninstall")
            self.assertFalse(link.exists() or receipt.exists())
            self.assertEqual(next(self.root.glob("shortcut-*.lnk")).read_bytes(), original)
            self.assertEqual(notices, [])
            link.write_bytes(b"personal shortcut")
            maintain(self.root, later, "install", shortcut=True, notices=notices)
            self.assertEqual(len(notices), 1)
            self.assertFalse(receipt.exists())
            self.run_action("uninstall")
            self.assertEqual(link.read_bytes(), b"personal shortcut")

    @unittest.skipUnless(os.name == "nt", "Windows Shell links")
    def test_edited_start_menu_link_survives_uninstall(self):
        link = self.home / "Open Computer Use.lnk"
        with patch("skyfall.maintenance.programs_folder", return_value=self.home):
            maintain(self.root, self.bundle(), "install", shortcut=True)
            self.assertTrue(link.exists())
            link.write_bytes(b"customized by owner")
            notes = []
            maintain(self.root, self.release, "uninstall", notices=notes)
            self.assertEqual(link.read_bytes(), b"customized by owner")
            self.assertEqual(len(notes), 1)

    def test_runtime_update_is_checked_before_switch(self):
        self.run_action("install")
        update = self.bundle()
        (update["bundle"]/"runtime/pythonw.exe").write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.run_action("update", update)
        self.assertEqual(inspect_app(self.app), "0.29.0")
        self.assertFalse(list(self.root.glob("recovery-*")))

    def test_runtime_retention_and_unexpected_module(self):
        self.run_action("install", self.bundle())
        with self.assertRaisesRegex(ValueError, "Windows EXE"):
            self.run_action("update", dict(self.release, version="0.31.0"))
        unexpected = self.app/"runtime/startup.py"
        unexpected.write_bytes(b"preserve")
        with self.assertRaises(ValueError):
            self.run_action("uninstall")
        self.assertEqual(unexpected.read_bytes(), b"preserve")

    def test_manifest_does_not_supply_runtime_paths(self):
        bundle = self.bundle()
        bundle["runtime"]["../personal.txt"] = sha256(b"").hexdigest()
        with self.assertRaises(ValueError):
            self.run_action("install", bundle)
        self.assertFalse(self.app.exists())
        self.assertFalse(list(self.root.rglob("personal.txt")))
