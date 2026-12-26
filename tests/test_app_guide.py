"""No test opens a real browser, loads a model or sends input."""
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from skyfall.app_guide import PROFILES, lookup, question, search, search_web
from skyfall.ask import Workspace


class GuideTests(TestCase):
    def test_offline_coverage_and_every_example(self):
        self.assertEqual(len({app.title for app in PROFILES}), 100)
        self.assertEqual(sum(bool(app.website) for app in PROFILES), 50)
        images = set()
        for app in PROFILES:
            self.assertTrue(app.commands)
            self.assertEqual(bool(app.website), not bool(app.binaries))
            self.assertIn(app, [match for match, _ in search(app.title)])
            for binary in app.binaries:
                self.assertNotIn(binary, images)
                images.add(binary)
            for command, keys, synonyms in app.commands:
                with self.subTest(profile=app.title, command=command):
                    self.assertTrue(keys.strip())
                    topic = question(f"Guide for {command.lower()} in {app.title}")
                    self.assertEqual(lookup(None, topic), (app, command, keys))
                    for binary in app.binaries:
                        self.assertEqual(lookup(binary.upper(), command), (app, command, keys))
                        for alias in filter(None, synonyms.split("|")):
                            self.assertEqual(lookup(binary, alias), (app, command, keys))

    def test_explicit_website_and_same_label_in_different_apps(self):
        self.assertEqual(lookup("FL64.exe", "the mixer")[2], "F9")
        self.assertEqual(lookup("Adobe Premiere Pro.exe", "mixer")[2], "Shift+6")
        self.assertEqual(lookup("Chrome.exe", "history in ChatGPT")[2], "Ctrl+K")
        self.assertEqual(lookup("Chrome.exe", "history")[2], "Ctrl+H")
        self.assertIsNone(lookup("Chrome.exe", "history in missing site"))
        self.assertIsNone(lookup("C:/Spoof/FL64.exe", "mixer"))
        self.assertIsNone(lookup(None, "mixer"))
        self.assertEqual(lookup(None, question("What's the shortcut for commands in VSCode?"))[2], "Ctrl+Shift+P")
        self.assertEqual(len(list(search("FL Studio mixer"))), 1)
        self.assertEqual(next(search("Google Docs"))[0].title, "Google Docs")
        self.assertEqual(lookup(None, question("Where is the mixer in FL Studio?"))[2], "F9")
        self.assertIsNone(question("Where is the Zoom In menu item?"))
        self.assertEqual(list(search("not in catalog")), [])

    def test_advice_discards_tickets_and_never_dispatches(self):
        session = Mock()
        workspace = Workspace(session)
        workspace.check = Mock()
        workspace.check.image_name.return_value = "fl64.exe"
        workspace.pending = workspace.ticket = object()
        workspace.writable = True
        with patch("webbrowser.open_new_tab") as tab:
            result = workspace.preview("Shortcut for mixer", ai=True)
            self.assertIn("F9", result.detail)
            self.assertIsNone(workspace.ticket)
            self.assertIsNone(workspace.pending)
            self.assertEqual(workspace.preview("Guide for unknown tool").outcome, "abstain")
            self.assertEqual(workspace.preview("Guide for projects in Claude").outcome, "preview")
            tab.assert_not_called()
        session._infer.assert_not_called()
        session.attach.assert_not_called()

    @patch("webbrowser.open_new_tab")
    def test_browser_search_requires_review_and_has_no_hidden_parameters(self, tab):
        for reply in (False, None, 1):
            self.assertEqual(search_web("example topic", lambda q: reply), "cancelled")
        for value in ("", " ", "secret key", "foo@example.com", "example.com", "abc\nxyz",
                      "C:\\personal", "passcode", "12345678", "--x&x", "task?query", "a"*101):
            self.assertEqual(search_web(value, self.fail), "invalid")
        tab.assert_not_called()
        approve = Mock(return_value=True)
        tab.return_value = True
        self.assertEqual(search_web("C++ editor layout", approve), "requested")
        approve.assert_called_once_with("C++ editor layout Windows help")
        tab.assert_called_once()
        url = urlsplit(tab.call_args.args[0])
        self.assertEqual((url.scheme, url.netloc, url.path, url.fragment), ("https", "www.google.com", "/search", ""))
        self.assertEqual(parse_qs(url.query), {"q": [approve.call_args.args[0]]})
        tab.side_effect = OSError()
        self.assertEqual(search_web("sample app", approve), "failed")
