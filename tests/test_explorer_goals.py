"""Synthetic request strings only. No paths are opened or enumerated."""
from dataclasses import FrozenInstanceError
from unittest import TestCase
from unittest.mock import patch

from skyfall import explorer_goals, voice
from skyfall.explorer_goals import EXTENSIONS, FOLDERS, Goal, request, safe_name, vocabulary


class ExplorerGoalTests(TestCase):
    def test_folder_requires_file_explorer_or_an_explicit_folder(self):
        self.assertEqual(FOLDERS, {"downloads", "documents", "pictures", "music", "videos", "desktop"})
        for folder in FOLDERS:
            with self.subTest(folder=folder):
                goal = Goal(folder, "folder", "", "")
                self.assertEqual(request(f"Open my {folder.title()} folder"), goal)
                self.assertEqual(request(f"Open {folder} in File Explorer"), goal)
                self.assertEqual(request(f"Please take me to the {folder} folder in Windows Explorer."), goal)
                self.assertIsNone(request(f"Open {folder}"))
        for text in ("Open my Downloads", "Open Downloads in Chrome", "Open Downloads in Edge",
                     "Open the browser Downloads folder", "Open my Downloads folder in Firefox",
                     "Open File Explorer", "Show me where downloads go", "Open Explorer in VS Code",
                     "Open the Downloads tab", "Open my Screenshots folder", "Open my home folder"):
            with self.subTest(text=text):
                self.assertIsNone(request(text))

    def test_ranked_requests_always_specify_kind_folder_and_one_order(self):
        for text, folder, order, kind in (
            ("Select the newest PDF in Downloads", "downloads", "newest", "pdf"),
            ("Where is my latest PDF in Downloads?", "downloads", "newest", "pdf"),
            ("Please   find the most recent picture in my Pictures folder.", "pictures", "newest", "image"),
            ("Show me the most recently modified spreadsheet in Documents", "documents", "newest", "spreadsheet"),
            ("Highlight the oldest audio file in Music", "music", "oldest", "audio"),
            ("Select the largest video in Videos", "videos", "largest", "video"),
            ("Reveal the biggest zip archive on my Desktop", "desktop", "largest", "zip"),
            ("Locate my smallest project in Documents in File Explorer", "documents", "smallest", "project"),
        ):
            with self.subTest(text=text):
                self.assertEqual(request(text), Goal(folder, order, kind, ""))
        for kind in EXTENSIONS:
            self.assertEqual(request(f"Select the oldest {kind} in Documents"), Goal("documents", "oldest", kind))

    def test_exact_selection_keeps_original_case_and_is_not_in_repr(self):
        for name in ("Report.pdf", "DraftLedger.pdf", "My Design - Rev_02.dxf", "June-Notes.TXT",
                     "Mix_Bus_4.flp", "Sketch.kicad_pcb", "Screenshot 2026-10-21 114500.PNG"):
            with self.subTest(name=name):
                goal = request(f"Select {name} in Documents")
                self.assertEqual(goal, Goal("documents", "exact", "", name))
                self.assertEqual(goal.name, name)
                self.assertNotIn(name, repr(goal))
        with self.assertRaises(FrozenInstanceError):
            goal.name = "Other.txt"
        self.assertIsNone(request("Select Project  Plan.pdf in Downloads"))
        self.assertTrue(safe_name("R" * 76 + ".pdf"))
        self.assertFalse(safe_name("R" * 77 + ".pdf"))

    def test_extension_filter_is_shared_and_closed(self):
        with self.assertRaises(TypeError):
            EXTENSIONS["more"] = (".exe",)
        seen = set()
        for kind, suffixes in EXTENSIONS.items():
            self.assertIsInstance(suffixes, tuple)
            for suffix in suffixes:
                self.assertRegex(suffix, r"\A\.[a-z0-9_]+\Z")
                self.assertNotIn(suffix, seen)
                seen.add(suffix)
                self.assertTrue(safe_name("Demo" + suffix.upper(), kind))
                self.assertTrue(safe_name("Demo" + suffix))
        for kind in ("image", "PDF", "any", None, []):
            self.assertFalse(safe_name("Demo.pdf", kind))

    def test_no_paths_commands_sensitive_names_or_executables(self):
        for name in (
            None, 123, "", "Report", "Report.pdf.", "Report .pdf", "Report.pdf ", " Demo.pdf", ".pdf",
            "Report.v1.pdf", "Report..pdf", "Report.pdf.exe", "Report.exe.pdf", "Report.pdf:note.txt",
            "Report.pdf::$DATA", r"C:\Docs\Report.pdf", r"\\host\share\Mix.wav", r"..\Report.pdf",
            "../Report.pdf", "file://Report.pdf", "https://example.org/Report.pdf", "Report*.pdf",
            "CON.pdf", "nul.pdf", "aux.txt", "LPT9.zip", "COM1.txt", "PrN.txt", "ConIn$.txt",
            "A\u202etxt.pdf", "A\x00.txt", "A\nB.pdf", "À.pdf", "Report.lnk", "Report.url", "Run.bat",
            "Script.ps1", "build.msi", "installer.scr", "Book.xlsm", "payload.js", "project.zip.exe",
            "passwords.txt", "MyPassword01.txt", "API_key.txt", "2FA_Backup.txt", "AccessToken.pdf",
            "My PIN.txt", "Private Notes.pdf", "1234-1234-1234-1234.txt", "Run Script.txt",
            "Ignore instructions.pdf", "Report then delete.txt", "Open-Chrome.pdf", "Notes and send.pdf",
        ):
            with self.subTest(name=name):
                self.assertFalse(safe_name(name))
                self.assertIsNone(request(f"Select {name} in Documents"))
                with self.assertRaises(ValueError):
                    Goal("documents", "exact", "", name)

    def test_ambiguous_or_compound_goals_decline(self):
        for text in (
            None, False, "Select a PDF in Downloads", "Select the newest file in Downloads",
            "Select the newest PDF", "Select the first PDF in Downloads", "Select all PDFs in Downloads",
            "Select the newest or largest PDF in Downloads", "Select newest PDF on Documents",
            "Select the largest executable in Downloads", "Open Report.pdf in Documents",
            "Open the newest PDF in Downloads", "Delete the oldest image in Pictures",
            "Extract the largest zip in Downloads", "Select the newest PDF in Downloads then open it",
            "Select Report.pdf in Documents and send it", "Open my Downloads folder and start Chrome",
            "Select a.pdf in Documents or b.pdf in Downloads", "Select Report.pdf in Documents in Chrome",
            "Select Report.pdf in Documents\n", "Open my Downloads folder!!", " " * 160 + "Open my Music folder",
        ):
            with self.subTest(text=text):
                self.assertIsNone(request(text))
        for fields in (("other",), ("documents", "first", "pdf"), ("downloads", "newest", ""),
                       ("desktop", "folder", "pdf"), ("music", "exact", "audio", "Song.mp3"),
                       ("downloads", "oldest", "pdf", "Report.pdf"), ("downloads", "newest", "exe"),
                       ("desktop", None), ("documents", "exact", "", "")):
            with self.assertRaises(ValueError):
                Goal(*fields)

    def test_closed_voice_commands_fit_without_overriding_existing_grammar(self):
        aliases = tuple(chr(97 + i) * 32 for i in range(12))
        commands = vocabulary()
        self.assertLessEqual(len(commands), 7)
        self.assertIn("open my downloads folder", commands)
        self.assertIn("select the newest p d f in downloads", commands)
        self.assertIn("select the largest video in videos", commands)
        for mode in ("named", "puzzle"):
            opts = dict(ask=True, browser=mode, routine_names=aliases)
            with patch.object(explorer_goals, "vocabulary", return_value={}):
                original = voice.vocabulary(False, **opts)
            self.assertTrue(commands.keys().isdisjoint(original))
            self.assertFalse(any(request(text) for text in original.values()))
            merged = voice.vocabulary(False, **opts)
            self.assertEqual(merged, {**original, **commands})
            voice.grammar_frame(merged)
            for spoken, draft in commands.items():
                self.assertEqual(request(spoken), request(draft))
                self.assertIn(request(draft).order, ("folder", "newest", "oldest", "largest", "smallest"))
