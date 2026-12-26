from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.windows import PreparedHelpers, compiled_helper, materialize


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
