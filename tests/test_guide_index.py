"""Every chapter stays under an existing documentation root and has a distinct name."""
from dataclasses import FrozenInstanceError
import re
from unittest import TestCase
from urllib.parse import urlsplit

from skyfall.guide_index import INDEX, Chapter
from skyfall.web_guides import GUIDES, Guide, Page, _valid


class ChapterTests(TestCase):
    def test_catalog_and_paths(self):
        self.assertEqual(INDEX.keys(), GUIDES.keys())
        self.assertGreaterEqual(sum(map(len, INDEX.values())), 55)
        for site, chapters in INDEX.items():
            self.assertTrue(chapters)
            guide = Guide("chrome", site, ("Tutorial",))
            paths = set()
            for key, chapter in chapters.items():
                with self.subTest(site=site, key=key):
                    self.assertRegex(key, r"\A[a-z]{2,16}\Z")
                    self.assertNotEqual(key, "abstain")
                    self.assertIsInstance(chapter, Chapter)
                    # Exercise the production path validator, including reserved segments.
                    target = Page(guide, chapter.path).url
                    self.assertTrue(target.startswith("https://" + GUIDES[site][0]))
                    parts = urlsplit(target)
                    self.assertFalse(parts.query or parts.fragment or parts.username or parts.port)
                    self.assertNotIn(chapter.path.lower(), paths)
                    paths.add(chapter.path.lower())

    def test_routing_terms_are_bounded_and_unambiguous_per_guide(self):
        for site, chapters in INDEX.items():
            names = {}
            for key, chapter in chapters.items():
                with self.subTest(site=site, key=key):
                    self.assertRegex(chapter.title, r"\A[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+)*\Z")
                    self.assertTrue(2 <= len(chapter.title) <= 64)
                    self.assertIsInstance(chapter.aliases, tuple)
                    self.assertTrue(2 <= len(chapter.aliases) <= 6)
                    self.assertEqual(len(set(chapter.aliases)), len(chapter.aliases))
                    for label in chapter.aliases:
                        self.assertTrue(_valid(label), label)
                        self.assertEqual(label, label.lower())
                    for label in (chapter.title, *chapter.aliases):
                        name = re.sub("[ -]", " ", label.lower())
                        self.assertEqual(names.setdefault(name, key), key, label)
                    text = chapter.description
                    self.assertTrue(text.isascii() and text.isprintable() and 12 <= len(text) <= 128)
                    self.assertNotIn("://", text)
        with self.assertRaises(FrozenInstanceError):
            INDEX["Python"]["errors"].path = "other"

    def test_frequently_used_destinations(self):
        for site, key, alias, path in (
                ("VS Code", "pydebug", "debug python", "python/debugging"),
                ("VS Code", "bindings", "keyboard shortcuts", "configure/keybindings"),
                ("PowerToys", "zones", "window layouts", "fancyzones"),
                ("Python", "errors", "exception handling", "tutorial/errors.html"),
                ("KiCad", "pcb", "board layout", "10.0/en/pcbnew/pcbnew.html"),
                ("FL Studio", "mixer", "mixer", "html/mixer.htm")):
            with self.subTest(site=site, key=key):
                chapter = INDEX[site][key]
                self.assertIn(alias, chapter.aliases)
                self.assertEqual(chapter.path, path)
