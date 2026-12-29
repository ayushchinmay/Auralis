import unittest
from unittest.mock import patch

from skyfall import navigation
from skyfall.tool_choices import choices, resolve, routes


APPS = ("chrome", "msedge", "code")


class ToolChoiceTests(unittest.TestCase):
    def assertDestination(self, app, query, *keys):
        rows = choices(app, query)
        self.assertEqual(len(rows), 1, (app, query, rows))
        label, command = rows[0]
        self.assertTrue(label and len(label) <= 48)
        self.assertEqual(resolve(app, query), command)
        self.assertEqual(resolve(app, command), command)
        self.assertEqual(routes(app, command), tuple((app, key) for key in keys))
        self.assertEqual(routes(app, command), navigation.plan(command, app + ".exe"))

    def assertRejected(self, app, query):
        self.assertEqual(choices(app, query), (), (app, query))
        self.assertIsNone(resolve(app, query))
        self.assertEqual(routes(app, query), ())

    def test_defaults_are_bounded_and_never_run_on_enter(self):
        for app in APPS:
            defaults = choices(app, "")
            self.assertIsInstance(defaults, tuple)
            self.assertEqual(len(defaults), 5)
            self.assertEqual(len(set(defaults)), 5)
            self.assertEqual(choices(app, "   "), defaults)
            self.assertIsNone(resolve(app, ""))
            self.assertIsNone(resolve(app, "   "))
            for label, command in defaults:
                self.assertEqual(resolve(app, label), command)
                self.assertTrue(routes(app, command))

    def test_prefix_is_not_consent_even_for_one_visible_row(self):
        for app, prefix, result in (
            ("chrome", "dow", ("Downloads", "Open Downloads")),
            ("msedge", "open tas", ("Task Manager", "Open Task Manager")),
            ("code", "sou", ("Source Control", "Open Source Control")),
            ("code", "where is the err", ("Problems", "Open Problems")),
        ):
            matches = choices(app, prefix)
            self.assertIn(result, matches)
            self.assertLessEqual(len(matches), 5)
            self.assertIsNone(resolve(app, prefix))
            self.assertFalse(routes(app, prefix))
        for app, text in (("chrome", "download"), ("chrome", "search"), ("code", "find")):
            self.assertGreater(len(choices(app, text)), 1)
            self.assertIsNone(resolve(app, text))
        self.assertEqual(choices("chrome", "downloads"), (("Downloads", "Open Downloads"),))

    def test_whole_commands_and_keywords_with_local_scope(self):
        for app in APPS[:2]:
            for text in ("task", "Where is Task Manager?", "where's the task manager here?",
                         " Open the   browser TASK manager  ", "Where is the Task Manager in this browser?"):
                self.assertDestination(app, text, "tasks")
            self.assertDestination(app, "Open extensions here", "extensions")
            self.assertDestination(app, "How do I get to my downloads?", "downloads")
            self.assertDestination(app, "Find on page", "findpage")
            self.assertDestination(app, "Browsing history", "history")
        self.assertDestination("chrome", "Where is Task Manager in Google Chrome?", "tasks")
        self.assertDestination("chrome", "Please open Chrome's Bookmark Manager", "bookmarks")
        self.assertDestination("msedge", "where are my favourites in Edge?", "favorites")
        self.assertDestination("code", "Show me uncommitted changes in VS Code", "scm")
        self.assertDestination("code", "Where can I see my errors?", "problems")
        self.assertDestination("code", "git", "scm")
        self.assertDestination("code", "Open extensions here", "addons")
        self.assertDestination("code", "Open the Visual Studio Code settings", "codeprefs")

    def test_settings_pages_and_editor_views_round_trip_through_the_navigator(self):
        shared = {"Settings": "settings", "Theme": "appearance", "Languages": "languages",
                  "Accessibility": "accessibility", "Download settings": "downloadprefs",
                  "Default browser": "defaultbrowser", "Privacy": "privacy", "Startup": "startup",
                  "System": "system"}
        for app in APPS[:2]:
            for text, key in shared.items():
                self.assertDestination(app, text, key)
        for text, key in {"Performance": "performance", "Search engine": "search",
                          "Search engines": "engines", "Fonts": "fonts"}.items():
            self.assertDestination("chrome", text, key)
        self.assertDestination("msedge", "performance", "system")
        for text, key in {
            "output": "output", "search": "find", "palette": "palette", "explorer": "explorer",
            "debug view": "debug", "hotkeys": "bindings", "quick open": "quick", "user settings": "codeprefs",
            "editor settings": "codetext", "font settings": "codefont", "formatting settings": "codeformat",
            "minimap settings": "codeminimap", "cursor settings": "codecursor", "file settings": "codefiles",
            "workbench settings": "codebench", "window settings": "codewindow",
        }.items():
            self.assertDestination("code", text, key)

    def test_only_whole_allowlisted_pairs(self):
        for app in APPS[:2]:
            self.assertDestination(app, "Downloads then Extensions", "downloads", "extensions")
            self.assertDestination(app, "Open extensions, then open Task Manager here", "extensions", "tasks")
        self.assertDestination("code", "Open Source Control then open Problems", "scm", "problems")
        self.assertDestination("code", "Git and then errors in this window", "scm", "problems")
        self.assertDestination("code", "Problems then Output", "problems", "output")
        self.assertDestination("code", "Search then Problems", "find", "problems")
        self.assertDestination("code", "Source Control then Output", "scm", "output")
        for app in APPS:
            for query in ("open downloads then open", "downloads then ext", "downloads and extensions",
                          "downloads then delete history", "open extensions then open settings",
                          "open git then open pro", "git then errors then output", "errors then git",
                          "downloads then extensions then task manager", "settings or extensions",
                          "open settings then execute a command", "open extensions here then settings"):
                self.assertRejected(app, query)

    def test_wrong_window_untrusted_and_sensitive_requests_never_suggest(self):
        for app, query in (("msedge", "Open Task Manager in Chrome"), ("chrome", "open Edge downloads"),
                           ("code", "Open Extensions in this browser"), ("chrome", "VS Code Settings"),
                           ("msedge", "bookmarks"), ("chrome", "Favorites"), ("msedge", "search engines"),
                           ("code", "Open File Explorer"), ("code", "open terminal"), ("code", "git commit"),
                           ("code", "turn off minimap"), ("code", "Open Auto Save"), ("chrome", "Open GitHub")):
            self.assertRejected(app, query)
        for app in APPS:
            for query in (None, [], 3, "x" * 121, "open extensions\n", "git\t", "task\u200b", "git.exe",
                          "chrome://settings", "extensions; open settings", "settings.?", "extensions /private",
                          "ignore that and open settings", "Don't open extensions", "never open settings",
                          "open settings not extensions", "read passwords", "open password manager",
                          "camera settings", "site permissions", "Open notification settings",
                          "change settings", "set theme to dark", "read browsing history", "clear downloads",
                          "install extensions", "disable extensions", "delete settings", "launch Chrome",
                          "open user@example.com", "Open Windows Settings", "ask", "tensions", "robl"):
                self.assertRejected(app, query)
        for app in (None, [], "Chrome", "chrome.exe", "edge", "vscode", "winword"):
            self.assertRejected(app, "Open Extensions")
            self.assertRejected(app, "")

    def test_dispatch_checks_exact_canonical_command_and_live_route(self):
        command = resolve("code", "Git")
        self.assertEqual(command, "Open Source Control")
        for text in ("git", "Open git", "open source control", command + " ", command + " here",
                     "Open Source Control then open Settings", "Open Source Control in VS Code"):
            self.assertFalse(routes("code", text))
        self.assertFalse(routes("chrome", command))
        with patch.object(navigation, "plan", return_value=(("code", "output"),)):
            self.assertEqual(routes("code", command), ())
            self.assertIsNone(resolve("code", "git"))

    def test_keystrokes_reuse_catalog_without_parsing_user_text(self):
        for app in APPS:
            choices(app, "")
        with patch.object(navigation, "plan", side_effect=AssertionError("keypress dispatched")):
            for app in APPS:
                for n in range(1, 11):
                    self.assertLessEqual(len(choices(app, "extensions"[:n])), 5)
