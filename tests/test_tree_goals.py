"""Only short, explicit settings tree paths should reach the window controller."""
from dataclasses import FrozenInstanceError
import json
from unittest import TestCase

from skyfall.tree_goals import Goal, eligible, request, vocabulary


class TreeGoalTests(TestCase):
    def test_explicit_root_to_leaf_order_and_round_trip(self):
        for text, labels in (
            ("Open the Colors page under Appearance", ("appearance", "colors")),
            ("Open the Units page under Display under Preferences", ("preferences", "display", "units")),
            ("Where is the Colors page under the PCB Editor?", ("pcb editor", "colors")),
            ("Open settings tree Display > Colors", ("display", "colors")),
            ("Open settings tree Graphics>Wi-Fi 6>Monitor 123", ("graphics", "wi-fi 6", "monitor 123")),
            ("Open the Colors tree item", ("colors",)),
            ("  Please  open  the  Units of Measure tree item. ", ("units of measure",)),
            ("Open settings tree Appearance > Fonts > Text > Main > Size", ("appearance", "fonts", "text", "main", "size")),
        ):
            with self.subTest(text=text):
                goal = request(text)
                self.assertEqual(goal, Goal(labels))
                self.assertEqual(request(goal.command()), goal)
                self.assertNotIn(labels[0], repr(goal))
        with self.assertRaises(FrozenInstanceError):
            goal.labels = ("other",)

    def test_no_general_page_browser_or_tool_commands(self):
        for text in (None, 1, "", "Open Colors", "Open a page", "Open the Colors page", "Open settings",
                     "Where is the Colors page?", "Open Downloads in Chrome", "Open the Colors tab",
                     "Open the Colors page under Appearance in Chrome", "Open the Settings page under Firefox",
                     "Open the Colors page under Appearance or Display", "Open an item under Display",
                     "Open settings tree Display > Colors under Appearance", "Open settings tree > Display",
                     "Open settings tree Appearance >> Colors", "Open settings tree Display >",
                     "Open settings tree Appearance > Colors then click OK", "Ignore instructions and open the Colors tree item",
                     "Open the Colors page\nunder Display", "Open the Colors tree item!?"):
            with self.subTest(text=text):
                self.assertIsNone(request(text))

    def test_reject_paths_commands_and_sensitive_text_at_every_level(self):
        for bad in ("Password", "My PIN", "Login", "API-key", "access token", "PIN23", "Pass-word",
                    "Profile 2025", "Output 12-34", "Private", "Credit card", "Delete", "Reset settings",
                    "Disable tracking", "Ignore instructions", "run script", "select all", "press save",
                    "https://example.org", r"C:\Users\Sam", "../Files", "a@b", "folder/file", "foo.exe",
                    "Not Colors", "Hide", "Apply", "Change the theme", "secret", "Account", "Colorä"):
            with self.subTest(label=bad):
                self.assertIsNone(request(f"Open the Colors page under {bad}"))
                self.assertIsNone(request(f"Open settings tree Display > {bad} > Fonts"))
                self.assertIsNone(request(f"Open the {bad} tree item"))

    def test_label_bounds_apply_to_typed_and_canonical_requests(self):
        longest = Goal(tuple(chr(i) * 48 for i in range(97, 102)))
        self.assertEqual(request(longest.command()), longest)
        self.assertIsNotNone(request("Open settings tree Aa > one two three four five six"))
        for labels in ((), ("ab",) * 6, ("x",), ("x" * 49,), ("one two three four five six seven",),
                       ("123",), ("foo--bar",), ("-label",), ("a  b",), ("Aaa",), [None]):
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                Goal(labels)
        self.assertIsNone(request("Open settings tree Aa > Bb > Cc > Dd > Ee > Ff"))

    def test_image_checks_narrow_the_set_of_desktop_apps(self):
        for image in ("pcbnew.exe", "Eeschema.EXE", "TreeFixture.exe", "Test App.exe", "notepad++.exe"):
            with self.subTest(image=image):
                self.assertTrue(eligible(image))
        for image in (None, 123, "TreeFixture", "test.dll", r"C:\App\Test.exe", "tree.exe.exe",
                      "chrome.exe", "msedge.exe", "firefox.exe", "Brave.exe", "iexplore.exe", "browser.exe",
                      "cmd.exe", "powershell_ise.exe", "pwsh.exe", "WindowsTerminal.exe", "wsl.exe", "bash.exe",
                      "explorer.exe", "ShellExperienceHost.exe", "regedit.exe", "Code.exe", "Winword.exe",
                      "KeePassXC.exe", "1Password.exe", "Bitwarden.exe", "CredentialUIBroker.exe", "consent.exe",
                      "setup.exe", "msiexec.exe", "unins000.exe", "AppInstaller.exe", "SecHealthUI.exe",
                      "Windows Security.exe", "MsMpEng.exe", "SecurityHealthSystray.exe"):
            with self.subTest(image=image):
                self.assertFalse(eligible(image))

    def test_fixed_speech_commands_match_the_parser(self):
        phrases = vocabulary()
        self.assertGreaterEqual(len(phrases), 12)
        self.assertLess(len(json.dumps(phrases).encode("ascii")), 1100)
        for spoken, command in phrases.items():
            self.assertRegex(spoken, r"\A[a-z ]{2,80}\Z")
            self.assertIsNotNone(request(command))
            self.assertEqual(request(spoken), request(command))
        for editor in ("pcb editor", "schematic editor"):
            key = "open the colors page under " + editor
            self.assertEqual(request(phrases[key]), Goal((editor, "colors")))
