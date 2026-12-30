import os
import unittest
from types import SimpleNamespace

from skyfall import chrome_status, guide_tools, launch, navigation, powertoys, settings_pages


class GuideToolTests(unittest.TestCase):
    def test_routes_are_unambiguous(self):
        seen = set()
        for name, rows in guide_tools.catalog():
            for row in rows:
                with self.subTest(name=name, key=row.key):
                    self.assertNotIn(row.command, seen)
                    seen.add(row.command)
                    if row.app == "windows":
                        self.assertEqual(settings_pages.request(row.command), settings_pages.PAGES[row.key])
                    elif row.app == "powertoys":
                        self.assertEqual(powertoys.request(row.command), row.key)
                        self.assertFalse(settings_pages.request(row.command))
                    elif row.app == "chrome" and row.key in chrome_status.CHECKS:
                        self.assertEqual(chrome_status.request(row.command), (row.key,))
                        self.assertEqual(navigation.named_app(row.command), row.app)
                        self.assertEqual(navigation.plan(row.command, "chrome.exe"), chrome_status.routes((row.key,)))
                    else:
                        self.assertFalse(launch.request(row.command))
                        self.assertEqual(navigation.named_app(row.command), row.app)
                        self.assertEqual(navigation.plan(row.command, row.app + ".exe"), ((row.app, row.key),))
        self.assertGreaterEqual(len(seen), 190)

    @unittest.skipUnless(os.name == "nt", "Windows Ask panel")
    def test_every_button_routes_without_ai(self):
        from skyfall.panel import Panel

        panel = Panel.__new__(Panel)
        panel.ask_mode = SimpleNamespace(get=lambda: True)
        panel.ai = SimpleNamespace(get=lambda: False)
        panel.work = SimpleNamespace(pid=None, sudoku_target=None)
        panel.target_image = None
        panel.pid_text = SimpleNamespace(get=lambda: "")
        for _, rows in guide_tools.catalog():
            for row in rows:
                panel.text = SimpleNamespace(get=lambda tool=row: tool.command)
                expected = "Open Settings" if row.app in ("windows", "powertoys") else "Open"
                self.assertEqual(panel.navigation_action(), expected, row.command)

    def test_windows_terms_only_select_catalog_commands(self):
        for words, key in (("Windows refresh rate", "advanceddisplay"), ("Windows apps and features", "installed"),
                           ("Windows PC specs", "about"), ("Windows disk space", "storage"),
                           ("Windows network adapters", "advancednetwork"), ("Windows mouse pointer speed", "mouse")):
            tools = [row for _, rows in guide_tools.browse(words) for row in rows if row.app == "windows"]
            self.assertIn(key, [row.key for row in tools])
            for tool in tools:
                self.assertIs(settings_pages.request(tool.command), settings_pages.PAGES[tool.key])
                self.assertNotIn("settings settings", tool.command.lower())

    def test_queries_only_filter_existing_routes(self):
        for words, key in (("VS Code git", "scm"), ("chrome TASK manager", "tasks"),
                           ("Chrome hardware acceleration", "readgraphics"), ("Chrome battery saver", "readenergy"),
                           ("chrome history", "history"),
                           ("Edge history", "history"),
                           ("Edge favorites", "favorites")):
            groups = guide_tools.browse(words)
            self.assertEqual(groups[0][1][0].key, key)
        self.assertFalse(guide_tools.browse("chrome downloads then delete my files"))
        self.assertFalse(guide_tools.browse("https://example.org/"))
