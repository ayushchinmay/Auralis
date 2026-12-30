from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.audit import Run
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.windows import BUNDLE_NAMES, PreparedHelpers, compiled_helper, materialize


class PreparedTests(unittest.TestCase):
    def setUp(self):
        self.run_dir = SimpleNamespace(directory=Path(self.enterContext(TemporaryDirectory())))
        self.cancel = Event()
        self.cache = PreparedHelpers(self.run_dir, self.cancel)
        self.addCleanup(self.cache.close)

    @contextmanager
    def compiler(self, run, name, *, fresh):
        self.assertTrue(fresh)
        with TemporaryDirectory(dir=run.directory) as folder:
            path = Path(folder)/name
            path.write_bytes(b"MZ" + name.encode())
            yield path

    def test_lifetime_and_isolation(self):
        with patch("skyfall.windows.compiled_helper", self.compiler):
            self.cache._build()
        self.assertEqual(tuple(self.cache.images), self.cache.names)
        self.assertIsNone(self.cache.get("ControlFixture"))
        self.assertFalse(list(self.run_dir.directory.iterdir()))
        name = "ControlBridge"
        image = self.cache.get(name)
        with materialize(self.run_dir, name, image) as first:
            Path(first).write_bytes(b"modified")
            with materialize(self.run_dir, name, image) as second:
                self.assertNotEqual(first, second)
                self.assertEqual(Path(second).read_bytes(), b"MZControlBridge")
        self.assertFalse(list(self.run_dir.directory.iterdir()))
        self.cache.close()
        self.assertFalse(self.cache.images)
        with self.assertRaises(ProbeError), materialize(self.run_dir, "ControlFixture", image):
            self.fail()

    @unittest.skipUnless(os.name == "nt", "Windows source navigator cache")
    def test_navigation_reuses_only_unchanged_source_in_same_run(self):
        root = self.run_dir.directory / "source, test"
        root.mkdir()
        run = Run(root)
        for name in ("EditorNav", "Guide", "CodeNav", "CodeAppearance", "KiCadNav", "OfficeNav",
                     "VlcTools", "PassiveValue"):
            (root / (name + ".cs")).write_text(name)

        def build(args, **kwargs):
            path = Path(next(arg[5:] for arg in args if arg.startswith("/out:")))
            path.write_bytes(b"MZ" + str(compiler.call_count).encode())
            return SimpleNamespace(returncode=0)

        def use(expected, owner=run, **kwargs):
            with compiled_helper(owner, "EditorNav", **kwargs) as exe:
                self.assertEqual(Path(exe).read_bytes(), b"MZ" + str(expected).encode())
                Path(exe).write_bytes(b"modified after build")
            self.assertFalse(Path(exe).exists())

        with (patch("skyfall.windows.__file__", str(root / "windows.py")),
              patch("skyfall.windows._BUNDLED", {}),
              patch("skyfall.editors.office_resource", return_value=b"routes") as routes,
              patch("skyfall.windows.subprocess.run", side_effect=build) as compiler):
            use(1)
            use(1)
            use(2, fresh=True)
            use(1)
            use(3, Run(root))
            (root / "Guide.cs").write_text("updated")
            use(4)
            routes.return_value = b"new routes"
            use(5)
            use(5)
            self.assertEqual(compiler.call_count, 5)

    def test_installed_menu_evidence(self):
        import json
        from benchmarks.compare_short import elapsed
        from benchmarks.menu_phrases import QUESTIONS, AMBIGUOUS
        docs = Path(__file__).parents[1]/"docs"
        sessions = json.loads((docs/"installed-menu-evidence.json").read_bytes())
        versions = ("0.60.0", "0.61.0")
        order = (0, 1, 1, 0, 1, 0, 0, 1)
        for row, index in zip(sessions, order, strict=True):
            version = versions[index]
            self.assertEqual(row["version"], version)
            hashes = (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines()
            name = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
            self.assertIn(row["installer_sha256"]+"  "+name, hashes)
            self.assertIs(row["checked_bindings"], True)
            self.assertIs(row["wrong_app_declined"], True)
            self.assertEqual(row["clarifications"], len(AMBIGUOUS))
            self.assertEqual(len(row["draw_ms"]), len(QUESTIONS))
            for sample in row["draw_ms"]:
                elapsed(sample)

    def test_no_late_publish_or_blocking_on_cache_miss(self):
        entered, release = Event(), Event()

        @contextmanager
        def slow(*args, **kwargs):
            with self.compiler(*args, **kwargs) as path:
                entered.set()
                release.wait(3)
                yield path

        with patch("skyfall.windows.compiled_helper", side_effect=slow) as compiler:
            self.cache.start()
            try:
                self.assertTrue(entered.wait(2))
                self.assertIsNone(self.cache.get("ControlBridge"))
                self.cancel.set()
            finally:
                release.set()
                self.cache.thread.join(4)
            compiler.assert_called_once()
            self.assertFalse(self.cache.images)

    def test_fixture_and_offscreen_builds_bypass_cache(self):
        self.run_dir.prepared_helpers = self.cache
        with (patch("skyfall.windows.os") as system, patch("skyfall.windows.branch", return_value="lab/test"),
              patch("skyfall.windows.subprocess.CREATE_NO_WINDOW", 0, create=True),
              patch.object(self.cache, "get") as lookup, patch("skyfall.windows.subprocess.run") as build):
            system.name = "nt"
            system.environ = {"WINDIR": str(self.run_dir.directory)}
            build.return_value.returncode = 0
            for name, kwargs in (("ControlFixture", {}), ("ControlBridge", {"offscreen_controls": True}),
                                 ("TabBridge", {"fresh": True})):
                with self.subTest(name=name), compiled_helper(self.run_dir, name, **kwargs):
                    lookup.assert_not_called()
            self.assertEqual(build.call_count, 3)
            self.assertIn("/define:OFFSCREEN_FIXTURE", build.call_args_list[1].args[0])

    @unittest.skipUnless(os.name == "nt", "Windows file sharing")
    def test_installed_binaries_fail_closed(self):
        app = self.run_dir.directory.resolve()
        folder = app/"runtime"/"bridges"
        folder.mkdir(parents=True)
        pins = {}
        for name in BUNDLE_NAMES:
            image = b"MZ"+name.encode()
            (folder/(name+".exe")).write_bytes(image)
            pins[name] = sha256(image).hexdigest()
        path = folder/"ControlBridge.exe"
        original = path.read_bytes()
        with (patch("skyfall.windows.__file__", str(app/"skyfall/windows.py")),
              patch("skyfall.windows._BUNDLED", pins),
              patch("skyfall.windows.subprocess.run") as compiler):
            def refused():
                with self.assertRaisesRegex(ProbeError, "native_blocked"):
                    with compiled_helper(self.run_dir, "ControlBridge"):
                        self.fail("untrusted program returned")

            with compiled_helper(self.run_dir, "ControlBridge") as result:
                self.assertEqual(Path(result), path)
                with self.assertRaises(PermissionError), path.open("ab"):
                    self.fail("executable writable during use")
            path.write_bytes(original[::-1])
            refused()
            path.write_bytes(original)
            other = app/"alias"
            other.hardlink_to(path)
            refused()
            other.unlink()
            (folder/"ControlBridge.exe.config").touch()
            refused()
            (folder/"ControlBridge.exe.config").unlink()
            path.rename(app/"moved")
            refused()
            compiler.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows file sharing")
    def test_standby_holds_the_installed_image_lock_through_transfer(self):
        from contextlib import ExitStack
        from skyfall.tree_standby import TreeStandby
        app = self.run_dir.directory.resolve()
        folder = app/"runtime"/"bridges"
        folder.mkdir(parents=True)
        pins = {}
        for name in BUNDLE_NAMES:
            image = b"MZ" + name.encode()
            (folder/(name+".exe")).write_bytes(image)
            pins[name] = sha256(image).hexdigest()
        path = folder/"TreeNav.exe"
        process = Mock()
        process.poll.return_value = None

        @contextmanager
        def child(program, mode, run):
            self.assertEqual((program, mode), (str(path), "standby"))
            yield process, Mock(return_value="ready")

        with (patch("skyfall.windows.__file__", str(app/"skyfall/windows.py")),
              patch("skyfall.windows._BUNDLED", pins), patch("skyfall.tree_standby.helper_process", child)):
            idle = TreeStandby(self.run_dir)
            idle.delay_seconds = 0
            idle.start()
            try:
                with ExitStack() as owner:
                    self.assertTrue(idle.ready.wait(4))
                    with self.assertRaises(PermissionError), path.open("ab"):
                        self.fail("standby image was writable")
                    with compiled_helper(self.run_dir, "TreeNav") as program:
                        channel = idle.take(owner, program, self.run_dir, self.cancel)
                        self.assertIs(channel[0], process)
                    idle.close()
                    with self.assertRaises(PermissionError), path.open("ab"):
                        self.fail("image unlocked during foreground use")
                with path.open("ab"):
                    pass
            finally:
                idle.close()

    def test_skip_failed_malformed_oversize_and_linked_inputs(self):
        @contextmanager
        def malformed(run, name, **kwargs):
            if name == self.cache.names[0]:
                raise ProbeError("native_build_failed")
            with self.compiler(run, name, **kwargs) as path:
                if name == self.cache.names[1]:
                    path.write_bytes(b"not a build")
                elif name == self.cache.names[2]:
                    path.write_bytes(b"MZ"+bytes(2**20))
                elif name == self.cache.names[3]:
                    path.with_suffix(".copy").hardlink_to(path)
                yield path

        with patch("skyfall.windows.compiled_helper", side_effect=malformed):
            self.cache._build()
        self.assertEqual(tuple(self.cache.images), ("Annotations",))

    def test_eviction_before_join_even_on_failure(self):
        session = Session({}, self.run_dir)
        order = []
        session.helpers = self.run_dir.prepared_helpers = Mock()
        session.helpers.close.side_effect = lambda: order.append("join")
        def release():
            order.append("evict")
            raise ProbeError("eviction_failed")
        session.inference.callback(release)
        with self.assertRaises(ProbeError):
            session.release_model()
        self.assertEqual(order, ["evict", "join"])
        self.assertIsNone(self.run_dir.prepared_helpers)
        self.assertTrue(session.models.failed.is_set())
