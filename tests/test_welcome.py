from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from skyfall.welcome import MARKER, pending, remember


class WelcomeTests(TestCase):
    def test_skip_or_finish_is_local_to_one_profile(self):
        with TemporaryDirectory() as temp:
            base = Path(temp)
            prefs = base / "config.local.yaml"
            prefs.write_bytes(b"keep settings")
            self.assertTrue(pending(prefs))
            remember(prefs)
            self.assertFalse(pending(prefs))
            self.assertEqual(prefs.read_bytes(), b"keep settings")
            (base / "other").mkdir()
            self.assertTrue(pending(base / "other" / prefs.name))

    def test_replay_never_replaces_an_existing_file(self):
        with TemporaryDirectory() as temp:
            marker = Path(temp) / MARKER
            marker.write_bytes(b"existing")
            remember(marker.with_name("config.local.yaml"))
            self.assertEqual(marker.read_bytes(), b"existing")
        self.assertFalse(pending(None))
        remember(None)
