"""Synthetic request strings only. No paths are opened or enumerated."""
from dataclasses import FrozenInstanceError
from unittest import TestCase
from unittest.mock import patch

from skyfall import explorer_goals, voice
from skyfall.explorer_goals import EXTENSIONS, FOLDERS, Goal, request, safe_name, vocabulary


class ExplorerGoalTests(TestCase):
    def test_conversion_keeps_exact_names_filters_and_voice_folder_scope(self):
        parse = explorer_goals.conversion
        self.assertEqual(parse("Convert the table from Blue Pen.pdf in Documents to Excel"),
                         Goal("documents", "exact", name="Blue Pen.pdf"))
        self.assertEqual(parse('Convert the newest PDF matching "invoice" in Downloads to Excel'),
                         Goal("downloads", "newest", "pdf", fragment="invoice"))
        self.assertEqual(parse("Change the pie chart in Report.pptx on Desktop to a bar chart"),
                         Goal("desktop", "exact", name="Report.pptx"))
        phrases = voice.vocabulary(False, ask=True, browser="named")
        for command in explorer_goals.conversion_commands():
            goal = parse(phrases[command.lower()])
            self.assertEqual(goal.order, "newest")
            self.assertIn(goal.folder, command.lower())
        for bad in ("Convert the newest image in Downloads to Excel", "Convert Report.pptx in Documents to Excel",
                    "Change the pie chart in Report.pdf in Downloads to bars",
                    "Convert the latest PDF in Downloads to Excel then email it",
                    "Convert ../Budget.pdf in Documents to XLSX", "Convert the latest PDF to Excel"):
            self.assertIsNone(parse(bad), bad)

    def test_folder_requires_file_explorer_or_an_explicit_folder(self):
        self.assertEqual(FOLDERS, {"downloads", "documents", "pictures", "music", "videos", "desktop",
                                   "screenshots", "camera roll", "saved pictures"})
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
                     "Open the Downloads tab", "Open my Screenshots folder and open the first file", "Open my home folder"):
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

    def test_day_filters_are_ranked_only_and_keep_their_scope(self):
        target = Goal("downloads", "newest", "pdf", day="yesterday")
        for phrase in ("Find the latest PDF in Downloads from yesterday",
                       "Find the newest PDF modified yesterday in Downloads",
                       explorer_goals.with_folder("Show me my latest PDF from yesterday", "downloads")):
            self.assertEqual(request(phrase), target)
        self.assertEqual(request('Find the largest Photoshop file matching "Banner" in Pictures from today'),
                         Goal("pictures", "largest", "photoshop document", fragment="Banner", day="today"))
        self.assertEqual(request("Show me my second newest screenshot from yesterday"),
                         Goal("screenshots", "second newest", "image", day="yesterday"))
        for invalid in ("Select Demo.pdf in Downloads from today", "Open my latest screenshot from yesterday",
                        "Find the newest PDF from yesterday in Downloads from today",
                        "Select a PDF matching 'test' in Documents from yesterday",
                        "Find the newest PDF in Downloads from today then open it"):
            self.assertIsNone(request(invalid))
        for day in ("last month", None, "TODAY"):
            with self.assertRaises(ValueError):
                Goal("documents", "newest", "pdf", day=day)
        with self.assertRaises(ValueError):
            Goal("documents", day="today")

    def test_screenshot_and_copy_names_are_single_files(self):
        for words in ("Show me my latest screenshot", "Where is my last screen shot?",
                      "Select the most recent screenshot in File Explorer"):
            self.assertEqual(request(words), Goal("screenshots", "newest", "image"))
        self.assertEqual(request("Select Screenshot (23).png in Screenshots"),
                         Goal("screenshots", "exact", name="Screenshot (23).png"))
        self.assertTrue(safe_name("Draft (1).pdf"))
        for name in ("CON (1).pdf", "SecretKey (1).txt", "Passwords (5).png", "Draft (0).pdf",
                     "Draft(1).pdf", "Draft (12345).pdf", "Draft (2) (3).pdf", "Draft (one).pdf"):
            self.assertFalse(safe_name(name), name)
        for words in ("Open my last screenshot", "Show my latest screenshot then copy",
                      "Find the newest screenshot in Downloads", "Open my camera roll folder in Chrome"):
            self.assertIsNone(request(words))

    def test_quoted_filename_filters_require_one_safe_phrase(self):
        for words in ('Find the newest PDF matching "Invoice" in Downloads',
                      "Show my latest PDF with 'Invoice' in its name in Downloads",
                      'Select the latest PDF in Downloads with "Invoice" in the filename'):
            self.assertEqual(request(words), Goal("downloads", "newest", "pdf", fragment="Invoice"), words)
        goal = request("Find a project in Documents matching 'Drum loop'")
        self.assertEqual(goal, Goal("documents", "matching", "project", fragment="Drum loop"))
        self.assertNotIn("Drum", repr(goal))
        for bad in ("x", "*", "../path", "code.exe", "then upload", "private_key", "password", "A"*41):
            self.assertIsNone(request(f'Select the latest PDF matching "{bad}" in Downloads'))
            with self.assertRaises(ValueError):
                Goal("downloads", "matching", "pdf", fragment=bad)
        for words in ('Find a PDF matching "abc" in Downloads matching "def"',
                      'Find Draft.pdf in Downloads matching "Draft"', 'Select PDF matching abc in Downloads',
                      'Select all PDFs matching "abc" in Downloads', 'Open a PDF matching "abc" in Downloads'):
            self.assertIsNone(request(words))
        with self.assertRaises(ValueError):
            Goal("documents", "matching", "pdf")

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

    def test_scope_requires_one_explicit_folder_and_preserves_literal(self):
        for item in ("Can you show me my latest PDF?", "Please find Report (2).pdf",
                     'Find my oldest PDF matching "March Rent"', "Could you please locate my latest KiCad board?"):
            self.assertIsNone(request(item))
            self.assertTrue(explorer_goals.needs_folder(item), item)
            self.assertIsNone(explorer_goals.with_folder(item, "../downloads"))
            for folder in FOLDERS:
                self.assertEqual(request(explorer_goals.with_folder(item, folder)).folder, folder)
        self.assertEqual(request(explorer_goals.with_folder('Find my oldest PDF matching "March Rent"', "desktop")),
                         Goal("desktop", "oldest", "pdf", fragment="March Rent"))
        for bad in (None, 7, "Find my latest PDF in Downloads", "Open my latest PDF", "Find my last screenshot",
                    "Select private.pdf", "Find my latest PDF then print", "Find my latest PDF in Chrome",
                    "Delete the newest Excel workbook", "Show me my latest PDF\n", "Find the largest exe"):
            self.assertFalse(explorer_goals.needs_folder(bad), bad)

    def test_application_formats_only_narrow_existing_categories(self):
        generic = {ext for group in EXTENSIONS.values() for ext in group}
        for key, extension in explorer_goals.FORMATS.items():
            self.assertIn(extension, generic)
            self.assertEqual(request(f"Show me my latest {key} in Documents"), Goal("documents", "newest", key))
            for other in generic:
                self.assertEqual(safe_name("Example" + other, key), other == extension)
        self.assertEqual(request('Find an Excel workbook matching "Sales" in Documents'),
                         Goal("documents", "matching", "excel workbook", fragment="Sales"))
        self.assertIsNone(request("Find the latest Word macro in Documents"))
        self.assertEqual(request("Find the newest LTspice symbol in Documents"),
                         Goal("documents", "newest", "ltspice symbol"))
        self.assertFalse(safe_name("Export.asc"))
        self.assertFalse(safe_name("Scene.blend", "project"))
        self.assertFalse(safe_name("Poster.psd", "drawing"))

    def test_ordinal_selection_preserves_folder_and_quoted_filter(self):
        text = 'Find the third most recent PDF matching "Draft"'
        goal = Goal("documents", "third newest", "pdf", fragment="Draft")
        self.assertEqual(request(explorer_goals.with_folder(text, "documents")), goal)
        self.assertEqual(request("Show my second latest screenshot"), Goal("screenshots", "second newest", "image"))
        self.assertEqual(explorer_goals.sequence_file("Open Chrome then " + text + " in Documents"),
                         ("Open Chrome", goal))
        for bad in ("Select the third file in Documents", "Open my second newest screenshot",
                    "Select the second largest PDF in Downloads and upload it", "Select my third latest exe in Downloads",
                    "Find the second third newest PDF in Downloads", "Show my second last screenshot"):
            self.assertIsNone(request(bad))

    def test_rank_across_two_explicit_folders(self):
        text = 'Select the second largest PDF matching "board" across Documents and Downloads from yesterday'
        goal = Goal("documents", "second largest", "pdf", fragment="board", day="yesterday",
                    second_folder="downloads")
        self.assertEqual(request(text), goal)
        self.assertEqual(request(text.replace("across", "in")), goal)
        self.assertFalse(explorer_goals.needs_folder(text))
        self.assertEqual(explorer_goals.sequence_file("Open Chrome then " + text), ("Open Chrome", goal))
        self.assertIsNone(explorer_goals.sequence_file(text))
        self.assertEqual(explorer_goals.sequence_file(text + " then open Chrome"), ("", goal))
        complete = explorer_goals.with_documents_and_downloads
        self.assertEqual(complete("Find my latest PDF?"), "Find my latest PDF across Documents and Downloads")
        for other in (text, "Select Plan.pdf", "Find a PDF matching 'plan'", "Find my latest PDF in Music"):
            self.assertIsNone(complete(other))
        for bad in ("Documents and Documents", "Downloads and Music and Videos", "Desktop or Downloads",
                    "Documents and D:/temp", "Documents and Downloads then send", "Documents and private"):
            self.assertIsNone(request(text.replace("Documents and Downloads", bad)))
        for bad in ("Select sample.pdf", 'Find a PDF matching "test"', "Open folder", "Open newest PDF"):
            self.assertIsNone(request(bad + " across Desktop and Downloads"))
        with self.assertRaises(ValueError):
            Goal("documents", second_folder="desktop")

    def test_closed_voice_commands_fit_without_overriding_existing_grammar(self):
        aliases = tuple(chr(97 + i) * 32 for i in range(12))
        commands = vocabulary()
        self.assertEqual(len(commands), 29)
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
                if explorer_goals.needs_folder(draft):
                    self.assertIsNone(request(spoken))
                    self.assertIsNone(request(draft))
                    for folder in FOLDERS:
                        target = request(explorer_goals.with_folder(draft, folder))
                        self.assertEqual(target.folder, folder)
                        self.assertEqual(request(explorer_goals.with_folder(spoken, folder)), target)
                    continue
                self.assertEqual(request(spoken), request(draft))
                self.assertIn(request(draft).order, ("folder", *explorer_goals.RANKS))
