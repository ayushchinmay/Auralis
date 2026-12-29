"""Settings shortcuts can reuse only an approved, verified topic."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import page_goals, page_intent, tree_goals, tree_navigation
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


class SavedTopics(TestCase):
    phrase = "Where can I make rendering use more GPU power?"
    topic = "hardware acceleration"

    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.data = Path(root) / "profile" / "data"
        self.data.mkdir(mode=0o700, parents=True)
        self.purpose = tree_goals.request(self.phrase, "Mixer.exe")
        self.resolve = self.enterContext(patch.object(page_intent, "resolve",
            return_value=page_goals.Search(page_goals._TOPICS[self.topic])))
        self.navigate = self.enterContext(patch.object(tree_navigation, "navigate", return_value="opened"))

    def connect(self, path=r"C:\Private\Mixer.exe"):
        work = Workspace(Mock())
        work.check = Mock()
        work.check.image_name.return_value = "Mixer.exe"
        work.check.image_path.return_value = path
        work.pid, work.handle, work.writable = 123, 456, True
        work.load_menu_hints(self.data)
        return work

    def ask(self, work, ai=True):
        return work.navigate_tree(self.phrase, boundary=(12, 34), stop=Event(), ai=ai)

    def save(self):
        work = self.connect()
        self.assertTrue(self.ask(work).inferred)
        self.assertFalse((self.data / "page_hints").exists())
        work.page_hints.change(work, self.purpose, False, self.topic, archive=False, approved=True)
        return work

    def test_control_hint_rechecks_the_selector_and_cannot_downgrade_to_a_page(self):
        self.phrase = "Find the control to make the lettering easier to read"
        self.purpose = tree_goals.request(self.phrase, "Mixer.exe")
        self.topic = "font size"
        goal = page_goals.Search((self.topic,), control=True, locate_controls=True)
        self.resolve.return_value = goal
        self.save()
        raw = (self.data / "page_hints" / "0001.json").read_text()
        self.assertNotIn("lettering", raw)
        work = self.connect()
        page = page_intent.question("where can i " + self.purpose.phrase)
        self.assertNotEqual(page.key(False), self.purpose.key(False))
        self.assertIsNone(work.known_page(page, False))
        self.assertEqual(work.known_page(self.purpose, False), goal)
        self.assertFalse(self.ask(work).inferred)
        self.assertEqual(self.navigate.call_args.args[1], goal)
        self.resolve.assert_called_once()
        work.page_hints.change(work, self.purpose, False, self.topic, archive=True, approved=True)
        self.assertIsNone(self.connect().known_page(self.purpose, False))

    def test_reconnect_is_scoped_and_rechecks_live_controls(self):
        self.save()
        raw = (self.data / "page_hints" / "0001.json").read_text()
        for term in ("Private", "Mixer", "processor", "rendering", "pid", "window"):
            self.assertNotIn(term, raw)
        work = self.connect()
        self.assertFalse(work.can_replay)
        self.assertIsNone(work.known_page(self.purpose, True))
        self.assertIsNone(work.known_page(self.purpose, False, continuing=True))
        self.assertIsNone(self.connect(r"D:\Other\Mixer.exe").known_page(self.purpose, False))
        self.assertEqual(self.ask(work, ai=False).outcome, "abstain")
        self.assertFalse(self.ask(work).inferred)
        self.resolve.assert_called_once()
        self.assertEqual(self.navigate.call_count, 2)
        self.assertEqual(self.navigate.call_args.args[1].labels[0], self.topic)
        self.navigate.return_value = "missing"
        self.assertEqual(self.ask(work).outcome, "missing")
        self.assertFalse(work.can_replay)
        self.assertIsNone(work.known_page(self.purpose, False))
        self.assertTrue(self.ask(work).inferred)
        self.assertEqual(self.resolve.call_count, 2)

    def test_requires_verification_and_explicit_approval(self):
        work = self.connect()
        def save(topic, approved):
            work.page_hints.change(work, self.purpose, False, topic, archive=False, approved=approved)
        with self.assertRaises(ValueError):
            save(self.topic, True)
        self.ask(work)
        for topic, approved in ((self.topic, False), (self.topic, 1), ("vertical sync", True), ("audio input", True)):
            with self.assertRaises(ValueError):
                save(topic, approved)
        work.check.image_path.return_value = r"D:\Other\Mixer.exe"
        with self.assertRaises(ValueError):
            save(self.topic, True)
        self.assertFalse((self.data / "page_hints").exists())

    def test_archive_invalidates_other_readers_before_dispatch(self):
        first = self.save()
        second = self.connect()
        first.page_hints.change(first, self.purpose, False, self.topic, archive=True, approved=True)
        self.assertIsNone(first.known_page(self.purpose, False))
        self.assertIsNone(self.connect().known_page(self.purpose, False))
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.ask(second)
        self.navigate.assert_called_once()
        self.resolve.assert_called_once()

    def test_new_direct_route_keeps_old_shortcut_archivable_only(self):
        from skyfall.panel import Panel, TopicOffer
        work = self.connect()
        phrase = "Where can I use my graphics processor to speed up rendering?"
        old = page_intent.question(phrase.lower().rstrip("?"))
        with patch.object(work, "session_page", return_value=page_goals.Search(page_goals._TOPICS["frame rate"])):
            work.page_hints.change(work, old, False, "frame rate", archive=False, approved=True)
        panel = Mock(work=work, target_image="Mixer.exe", busy=False, closing=False, applying=False)
        panel.text.get.return_value = phrase
        with patch("skyfall.panel._tree_window", return_value=True):
            offer = Panel.topic_offer(panel)
            self.assertEqual(offer, TopicOffer(work.page_hints, old, False, "frame rate", saved=True, retired=True))
            panel.topic_offer.return_value = offer
            Panel.topic_controls(panel)
            panel.topic_use.pack.assert_not_called()
            Panel.preview_topic(panel)
            panel.text.set.assert_not_called()
            work.navigate_tree(phrase, boundary=(12, 34), stop=Event(), ai=True)
            self.assertEqual(self.navigate.call_args.args[1].labels[0], "hardware acceleration")
            self.resolve.assert_not_called()
            work.page_hints.change(work, old, False, "frame rate", archive=True, approved=True)
            self.assertIsNone(Panel.topic_offer(panel))

    def test_invalid_record_never_becomes_an_action(self):
        self.save()
        path = self.data / "page_hints" / "0001.json"
        original = path.read_text()
        for topic in ("audio input", "click save", "invoke", "open preferences"):
            path.write_text(original.replace(self.topic, topic))
            self.assertIsNone(self.connect().known_page(self.purpose, False))
