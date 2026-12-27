"""No test opens a real browser, loads a model or sends input."""
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from skyfall.app_guide import EDITOR_MENUS, PROFILES, location, lookup, question, search, search_web
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


class GuideTests(TestCase):
    def test_location_is_exact_and_bound_to_the_connected_profile(self):
        for binary, query, label, path in (
                ("FL64.exe", "Where is the mixer?", "Mixer", ("View",)),
                ("fl.exe", "Where's the channels?", "Channel rack", ("View",)),
                ("Adobe Premiere Pro.exe", "Where is the mixer?", "Audio clip mixer", ()),
                ("notepad.exe", "How can I find headers?", "Page Setup", ("File",)),
                ("vlc.exe", "Where is settings?", "Preferences", ("Tools",))):
            item = location(query, lambda: binary)
            self.assertEqual((item.label, item.prefix), (label, path))
        for text in ("where is the mixer in FL Studio?", "where is the password?", "shortcut for mixer",
                     "Where is the Mixer then click it?", "Where is mixer or playlist?", "Where is History?"):
            self.assertIsNone(location(text, self.fail))
        for binary in ("fake/fl64.exe", "chrome.exe", None, "fl64.exe.bak"):
            self.assertIsNone(location("Where is the mixer?", lambda: binary))
        for binary, paths in EDITOR_MENUS.items():
            for prefix, labels in paths.items():
                for label in labels:
                    item = location(f"Where is {prefix[0]} {label}?", lambda: binary)
                    self.assertEqual((item.label, item.prefix, item.default), (label, prefix, None))
        self.assertEqual(location("Where is properties?", lambda: "geany").alternatives,
                         ("File Properties", "Project Properties"))

    def test_live_location_never_arms_input_or_falls_back_on_uncertainty(self):
        for state in ("stale", "ambiguous", "missing"):
            session = Mock(config={"safety": {"max_batch": 8}})
            workspace = Workspace(session)
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                workspace.connect(123, writable=True)
            workspace.check.image_name.return_value = "fl64.exe"
            workspace.ticket = workspace.pending = object()
            session.preview.side_effect = [{"result": state, "menu_lookup": True},
                                           {"result": "missing", "literal": True}]
            result = workspace.preview("Where is the mixer?", ai=True)
            self.assertIsNone(workspace.ticket)
            self.assertIsNone(workspace.pending)
            if state == "missing":
                self.assertIn("View → Mixer", result.detail)
                self.assertIn("No live match", result.detail)
                self.assertIn("F9", result.detail)
                self.assertEqual(session.preview.call_args.args, ('"Mixer"', False))
            else:
                self.assertEqual(result.outcome, "abstain")
                self.assertNotIn("F9", result.detail)
                self.assertEqual(session.preview.call_count, 1)
            self.assertEqual(session.preview.call_args_list[0].args, ("Where is the Mixer menu item under View", False))
            session.model_call.assert_not_called()
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                workspace.confirm(result, None)

    def test_location_rechecks_process_before_any_fallback(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        work = Workspace(session)
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(123)
        work.check.image_name.return_value = "fl64.exe"
        def changed(*args, **kwargs):
            work.check.side_effect = ProbeError("tabs_window")
            return {"result": "missing", "menu_lookup": True}
        session.preview.side_effect = changed
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            work.preview("Where is the mixer?")
        self.assertEqual(session.preview.call_count, 1)
        self.assertIsNone(work.pending)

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
