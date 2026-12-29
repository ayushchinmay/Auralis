from itertools import permutations
import unittest
from unittest.mock import patch

from skyfall import navigation
from skyfall.tool_choices import _TOOLS, choices, resolve, routes, row_for


APPS = ("chrome", "msedge", "code")


class ToolChoiceTests(unittest.TestCase):
    def assertDestination(self, app, query, *keys):
        rows = choices(app, query)
        self.assertEqual(len(rows), 1, (app, query, rows))
        label, command = rows[0]
        self.assertTrue(label and len(label) <= 60)
        self.assertEqual(len(label.split(" → ")), len(keys))
        self.assertLessEqual(len(command), 120)
        self.assertEqual(resolve(app, query), command)
        self.assertEqual(resolve(app, command), command)
        self.assertEqual(routes(app, command), tuple((app, key) for key in keys))
        self.assertEqual(routes(app, command), navigation.plan(command, app + ".exe"))
        self.assertEqual(row_for(app, routes(app, command)), rows[0])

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

    def test_whole_terms_compose_in_order_with_explicit_then(self):
        for app in APPS[:2]:
            self.assertDestination(app, "Downloads then Extensions", "downloads", "extensions")
            self.assertDestination(app, "Open extensions, then open Task Manager here", "extensions", "tasks")
            self.assertDestination(app, "open extensions then open settings", "extensions", "settings")
            self.assertDestination(app, "Downloads then extensions then task manager", "downloads", "extensions", "tasks")
        self.assertDestination("msedge", "Download settings then default browser then system and performance",
                               "downloadprefs", "defaultbrowser", "system")
        self.assertDestination("code", "Open Source Control then open Problems", "scm", "problems")
        self.assertDestination("code", "Git and then errors in this window", "scm", "problems")
        self.assertDestination("code", "Problems then Output", "problems", "output")
        self.assertDestination("code", "Search then Problems", "find", "problems")
        self.assertDestination("code", "Source Control then Output", "scm", "output")
        self.assertDestination("code", "Errors then git", "problems", "scm")
        self.assertDestination("code", "Git then errors then Output", "scm", "problems", "output")
        self.assertDestination("code", "Open Source Control then open Settings", "scm", "codeprefs")
        self.assertDestination("code", "open git, then open errors and then the command palette here",
                               "scm", "problems", "palette")

    def test_no_partial_ambiguous_duplicate_or_unsafe_chains(self):
        for app in APPS:
            for query in ("open downloads then open", "downloads then ext", "downloads and extensions",
                          "downloads then delete history", "git then errors then out", "git then not errors",
                          "open git then open pro", "git then errors then output then search", "git then git",
                          "git then errors then source control", "settings then preferences", "git then find",
                          "download then extensions", "downloads then extensions then", "settings or extensions",
                          "downloads then Chrome extensions", "git then open extensions in Chrome",
                          "open downloads then task manager then extensions", "find on page then downloads",
                          "downloads then find on page", "open settings then privacy", "settings then appearance",
                          "settings then source control", "command palette then problems", "quick open then errors",
                          "git then keyboard shortcuts then output", "git then terminal", "git then format on save",
                          "open settings then execute a command", "open extensions here then settings"):
                self.assertRejected(app, query)

    def test_row_for_only_accepts_exact_catalog_tuples(self):
        valid = (("code", "scm"), ("code", "problems"), ("code", "output"))
        self.assertEqual(row_for("code", valid), ("Source Control → Problems → Output",
                                                 "Open Source Control then open Problems then open Output"))
        for bad in (None, [], list(valid), (), "git", ("code", "scm"), (["code", "scm"],),
                    (None,), (([], "scm"),), (("code", []),), (("code", "scm", "extra"),),
                    valid + (("code", "find"),), valid[:2] + valid[:1], (("code", "git"),),
                    (("code", "terminal"),), (("code", "codefontsize"),), (("code", "codeautosave"),),
                    (("code", "scm"), ("chrome", "extensions")), (("code", "palette"), ("code", "output"))):
            self.assertIsNone(row_for("code", bad))
        for bad in ("chrome", "msedge", None, [], "code.exe"):
            self.assertIsNone(row_for(bad, valid))
        for keys in (("settings", "performance"), ("tasks", "downloads"), ("findpage", "history"),
                     ("downloads", "siteprefs"), ("cameraprefs",), ("website",), ("tabtitle",)):
            self.assertIsNone(row_for("chrome", tuple(("chrome", key) for key in keys)))

    def test_all_routes_counted_before_caller_budget(self):
        # These count parser-approved tuples, not windows visited or app availability.
        counts = {"chrome": (19, 277, 3980), "msedge": (15, 161, 1688), "code": (19, 126, 714)}
        for app, expected in counts.items():
            steps = tuple((app, key) for key in _TOOLS[app])
            for length, count in enumerate(expected, 1):
                rows = [row for plan in permutations(steps, length) if (row := row_for(app, plan))]
                self.assertEqual(len(rows), count, (app, length))
                self.assertEqual(len(set(rows)), count)

    def test_only_canonical_sequences_reach_navigation(self):
        steps = (("code", "scm"), ("code", "problems"), ("code", "output"))
        command = "Open Source Control then open Problems then open Output"
        choices("code", "")
        with patch.object(navigation, "plan", wraps=navigation.plan) as parser:
            self.assertEqual(resolve("code", "Please open git then errors then output here"), command)
            parser.assert_called_once_with(command, "code.exe")
        for wrong in (steps[:-1], tuple(reversed(steps)), (("chrome", "tasks"),), ()):
            with patch.object(navigation, "plan", return_value=wrong):
                self.assertIsNone(row_for("code", steps))
                self.assertRejected("code", command)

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
                     "Open Source Control then open settings", "Open Source Control in VS Code",
                     "Open Source Control then Problems", "Open git then open Problems", "Open " + "x" * 116):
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
