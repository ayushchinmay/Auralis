"""No test opens a real browser, loads a model or sends input."""
from contextlib import closing, nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from skyfall.app_guide import EDITOR_MENUS, PROFILES, location, lookup, question, search, search_preview, search_web
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


class GuideTests(TestCase):
    def test_browser_fallback_preserves_only_the_explicit_public_topic(self):
        for key, name in (("chrome", "Chrome"), ("msedge", "Edge")):
            self.assertEqual(search_preview("  Audacity  ripple editing ", key),
                             f"Search Google for Audacity ripple editing Windows help in {name}")
        for terms in ("", "my notes", "user@example.org", "account number", "password reset",
                      "https://example.org", "music then open Reddit", "API key", "routing in Edge",
                      "foo\nbar", "name " * 19):
            self.assertIsNone(search_preview(terms, "chrome"), terms)
        self.assertIsNone(search_preview("ripple editing", "firefox"))

    def test_installed_windows_menu_paths_and_rejected_speech(self):
        import json
        from benchmarks.compare_browser_paths import REPORT, score
        data = json.loads(REPORT.read_bytes())
        scored = score(data)
        self.assertEqual(scored["speech"], {"correct": 22, "declined": 28})
        self.assertEqual([scored[name]["visible"] for name in ("Chrome", "Edge")], [5, 6])
        data["voice"]["drafts"][25+11+8+3] = "wrong"
        with self.assertRaisesRegex(RuntimeError, "unexpected draft"):
            score(data)
        data = json.loads(REPORT.read_bytes())
        data["windows"][0]["children"]["Find and edit"] = [["Find on page"]]
        with self.assertRaisesRegex(RuntimeError, "submenu"):
            score(data)

    def test_browser_menu_defaults_match_selected_browser_and_never_send_keys(self):
        from skyfall.finder import WindowsFinder
        process, reply = Mock(), Mock(return_value="scheduled")
        session = Mock(config={"safety": {"max_batch": 6}})
        session.backend = WindowsFinder(process, reply)
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            for browser, task, token, route in (
                ("chrome", "Where is the task manager?", "tasks", "More tools → Task manager"),
                ("msedge", "Circle task manager", "tasks", "More tools → Browser task manager"),
                ("chrome", "Find the find in page", "findpage", "Find and edit → Find"),
                ("msedge", "Where is Find on page?", "findpage", "Find on page"),
                ("msedge", "Where are favourites?", "favorites", "Favorites"),
                ("chrome", "Where is the extension manager?", "extensions", "Extensions → Manage extensions"),
            ):
                work.check.image_name.return_value = browser + ".exe"
                process.stdin.write.reset_mock()
                result = work.preview(task, True)
                self.assertIn("Menu → " + route, result.detail)
                self.assertIn("No keys sent", result.detail)
                self.assertFalse(work.pending or work.ticket)
                process.stdin.write.assert_called_once_with(f"browser {browser} {token}\n".encode())
            process.stdin.write.reset_mock()
            self.assertEqual(work.preview("Circle settings then click Print", True).outcome, "abstain")
            self.assertEqual(work.preview("Where are favorites in Edge?", True).kind, "reference")
            process.stdin.write.assert_not_called()
            session.preview.assert_not_called()
            session.model_call.assert_not_called()

    def test_packaged_browser_mark_targets(self):
        import json
        from benchmarks.compare_browser_marks import REPORT, score
        data = json.loads(REPORT.read_bytes())
        result = score(data)
        for platform, count in (("windows", 7), ("linux", 3)):
            self.assertEqual(result["0.82.8"][platform]["decoys"], count)
            current = result["0.82.9"][platform]
            self.assertEqual((current["hints"], current["references"], current["decoys"]), (12, 6, 0))
            rows = data["0.82.9"][platform][0]["rows"]
            slot = 3 if platform == "windows" else 2
            saved = rows[1][slot]
            rows[1][slot] = rows[2][slot]
            with self.assertRaises(RuntimeError):
                score(data)
            rows[1][slot] = saved

    def test_browser_drawings_use_only_native_toolbar_anchors(self):
        from skyfall.finder import WindowsFinder
        process, reply = Mock(), Mock()
        session = Mock(config={"safety": {"max_batch": 8}})
        session.backend = WindowsFinder(process, reply)
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            work.check.image_name.return_value = "chrome.exe"
            for phrase, wire in (("Circle Back", "back"), ("Highlight downloads", "downloads"),
                                 ("Point to the forward button", "forward point"),
                                 ("Please underline the URL bar!", "address pen"),
                                 ("Draw an arrow to reload", "reload arrow"),
                                 ("Show me history in Chrome", "history point"),
                                 ("Find Back", "back"), ("Locate the address bar", "address")):
                for status in ("scheduled", "missing", "ambiguous", "stale", "hidden", "budget"):
                    reply.return_value = status
                    process.stdin.write.reset_mock()
                    result = work.preview(phrase, True)
                    process.stdin.write.assert_called_once_with(f"browser chrome {wire}\n".encode())
                    self.assertEqual(result.kind, "find" if status == "scheduled" else "reference")
                    self.assertFalse(work.pending or work.ticket)
            process.stdin.write.reset_mock()
            other = work.preview("Circle Back in Edge", True)
            self.assertEqual((other.kind, other.outcome), ("reference", "preview"))
            self.assertIn("Microsoft Edge", other.title)
            for phrase in ("Circle Back then point to Next", "Next tab then underline Forward",
                           "Highlight Print and then circle Back in Chrome"):
                self.assertEqual(work.preview(phrase, True).outcome, "abstain")
                self.assertFalse(work.pending or work.ticket)
            with self.assertRaisesRegex(ProbeError, "control_query"):
                session.backend.browser_menu("chrome", "Back", None, "arrow\nvalidate")
            process.stdin.write.assert_not_called()
            session.preview.assert_not_called()
            session.model_call.assert_not_called()

    def test_browser_annotations_preserve_explicit_scope(self):
        from skyfall.app_guide import browser_location
        for text in ("Circle Back in the Navigation toolbar", "Circle Back then click",
                     "Do not circle Back", "Circle the second Back button", "Circle Back\nnow", "Click Back"):
            self.assertIsNone(browser_location(text, question(text), lambda: "chrome.exe"))
        self.assertIsNone(browser_location("Circle Back", None, lambda: "other.exe"))

    def test_browser_address_bar_in_installed_build(self):
        import json
        from benchmarks.compare_spoken_browser import DOCS, score
        data = json.loads((DOCS/"address-evidence.json").read_bytes())
        spoken = data[1::2]
        result = score(spoken, "0.82.7", address=True)
        self.assertEqual((result["hints"], result["text"], result["interrupted"]), (8, 2, 6))
        for typed, voice in zip(data[::2], spoken, strict=True):
            for field in ("app", "compact", "installer_sha256"):
                self.assertEqual(typed[field], voice[field])
            self.assertEqual(typed["address"], voice["targets"])
            self.assertEqual(len(typed["rows"]), 9)
            for row, timing in zip(typed["rows"][-2:], typed["timings"][-2:], strict=True):
                kind, status, scheduled, layers, key = row
                drawn, cleared = timing
                self.assertEqual(key, "Alt+D")
                self.assertTrue(0 < cleared < 500)
                if typed["compact"]:
                    self.assertEqual((kind, status, layers, drawn), ("reference", "preview", [], None))
                    continue
                self.assertEqual((kind, status), ("find", "scheduled"))
                self.assertTrue(0 < scheduled <= drawn)
                (left, top, end, base), = layers
                (x, y, right, bottom), = typed["address"]
                self.assertTrue(left <= x < end and top <= y < base < typed["decoy"][1])
                self.assertAlmostEqual(end-right, 631, delta=2)
                self.assertAlmostEqual(base-bottom, 143, delta=2)

    def test_navigation_installer_traces(self):
        import json
        from pathlib import Path
        from statistics import median
        docs = Path(__file__).parents[1]/"docs"
        data = json.loads((docs/"browser-navigation-evidence.json").read_bytes())
        keys = ["Ctrl+J", "Ctrl+H", "Ctrl+J", "Ctrl+H", "Alt+Left", "Alt+Right", "Ctrl+R"]
        medians = []
        for version in ("0.82.1", "0.82.3"):
            record = data[version]
            name = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
            self.assertIn(record["installer_sha256"]+"  "+name,
                          (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines())
            self.assertEqual([(t["app"], t["compact"]) for t in record["trials"]],
                             [("Chrome", False), ("Edge", False), ("Chrome", True)])
            warm = []
            for trial in record["trials"]:
                targets = [trial["toolbar"]]*4 + trial["navigation"]
                for i, (row, timing, target, expected) in enumerate(zip(
                        trial["rows"], trial["timings"], targets, keys, strict=True)):
                    kind, status, ms, layers, shortcut = row
                    drawn, cleared = timing
                    self.assertGreater(ms, 0)
                    self.assertTrue(0 < cleared < 1000)
                    if version == "0.82.1" and i >= 4:
                        self.assertIsNone(shortcut)
                        continue
                    self.assertEqual(shortcut, expected)
                    if trial["compact"]:
                        self.assertEqual((kind, status, layers, drawn, target),
                                         ("reference", "preview", [], None, []))
                        continue
                    self.assertEqual((kind, status), ("find", "scheduled"))
                    self.assertGreaterEqual(drawn, ms)
                    (x, y), = target
                    (left, top, right, bottom), = layers
                    self.assertTrue(left <= x < right and top <= y < bottom < trial["decoy"][1])
                    if 1 <= i <= 3:
                        warm.append(drawn)
            self.assertEqual(len(warm), 6)
            medians.append(round(median(warm)))
        self.assertEqual(medians, [723, 389])
        voice = data["0.82.3"]["voice"]
        self.assertEqual(voice["installer_sha256"], data["0.82.3"]["installer_sha256"])
        self.assertEqual((voice["phrases"], voice["payload_bytes"]), (1670, 66301))
        self.assertEqual(voice["drafts"], (["correct"]*6 + ["declined"]*6)*2)

    def test_cancel_as_browser_hint_is_scheduled(self):
        from threading import Event
        from skyfall.finder import WindowsFinder
        stop = Event()
        session = Mock(config={"safety": {"max_batch": 8}})
        def reply():
            stop.set()
            return "scheduled"
        session.backend = WindowsFinder(Mock(), reply)
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            work.check.image_name.return_value = "chrome.exe"
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                work.preview("Where is reload?", True, stop=stop)
            session.discard.assert_called_once()
            self.assertFalse(work.ticket or work.pending)
            session.model_call.assert_not_called()

    def test_installed_browser_guide_overlay_positions(self):
        import json
        from pathlib import Path
        docs = Path(__file__).parents[1]/"docs"
        data = json.loads((docs/"browser-guide-evidence.json").read_bytes())

        def covers(rect, point):
            x, y = point
            left, top, right, bottom = rect
            return left <= x < right and top <= y < bottom

        for version in ("0.82.0", "0.82.1"):
            record = data[version]
            name = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
            self.assertIn(record["installer_sha256"]+"  "+name,
                          (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines())
            self.assertEqual([(t["app"], t["compact"]) for t in record["trials"]],
                             [("Chrome", False), ("Edge", False), ("Chrome", True)])
            for trial in record["trials"]:
                self.assertEqual(len(trial["toolbar"]), int(not trial["compact"]))
                self.assertEqual(len(trial["rows"]), 4)
                for i, (kind, status, ms, layers, downloads, history) in enumerate(trial["rows"]):
                    self.assertGreater(ms, 0)
                    if version == "0.82.0":
                        if i in (0, 2):
                            self.assertEqual(len(layers), 1)
                            self.assertTrue(covers(layers[0], trial["decoy"]))
                        continue
                    self.assertEqual((downloads, history), (i % 2 == 0, i % 2 == 1))
                    if trial["compact"]:
                        self.assertEqual((kind, status, layers), ("reference", "preview", []))
                    else:
                        self.assertEqual((kind, status, len(layers)), ("find", "scheduled", 1))
                        self.assertTrue(covers(layers[0], trial["toolbar"][0]))
                        self.assertFalse(covers(layers[0], trial["decoy"]))

    def test_browser_guidance_never_targets_page_labels(self):
        from skyfall.finder import WindowsFinder
        session = Mock(config={"safety": {"max_batch": 8}})
        process, reply = Mock(), Mock()
        session.backend = WindowsFinder(process, reply)
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            for browser, question_text, token, keys in (
                    ("chrome", "Where are downloads in Chrome?", "downloads", "Ctrl+J"),
                    ("chrome", "Where is the bookmark manager?", "bookmarks", "Ctrl+Shift+O"),
                    ("chrome", "Where is the bookmarks bar?", "bar", "Ctrl+Shift+B"),
                    ("chrome", "Where is the refresh button?", "reload", "Ctrl+R"),
                    ("msedge", "Where is reload in Edge?", "reload", "Ctrl+R"),
                    ("msedge", "Where is the back button?", "back", "Alt+Left"),
                    ("chrome", "Where is forward in Chrome?", "forward", "Alt+Right"),
                    ("chrome", "Where is the address bar in Chrome?", "address", "Alt+D"),
                    ("msedge", "Where is the URL bar?", "address", "Alt+D"),
                    ("chrome", "Where is the omnibox?", "address", "Alt+D"),
                    ("msedge", "Where is the location bar in Edge?", "address", "Alt+D"),
                    ("msedge", "Where is History?", "history", "Ctrl+H"),
                    ("msedge", "Where is browsing history in Edge?", "history", "Ctrl+H")):
                work.check.image_name.return_value = browser + ".exe"
                for status in ("scheduled", "missing", "ambiguous", "hidden", "stale", "budget"):
                    reply.return_value = status
                    process.stdin.write.reset_mock()
                    review = work.preview(question_text, True)
                    process.stdin.write.assert_called_once_with(f"browser {browser} {token}\n".encode())
                    self.assertEqual(review.outcome, "scheduled" if status == "scheduled" else "preview")
                    self.assertIn(keys, review.detail)
                    if token in ("reload", "back", "forward", "address"):
                        self.assertNotIn("highlighted menu", review.detail)
                        self.assertEqual("unavailable" in review.detail, status != "scheduled")
                        self.assertIn("No keys sent", review.detail)
                    self.assertFalse(work.ticket or work.pending)
            process.stdin.write.reset_mock()
            work.preview("Where are downloads in Chrome?", True)
            process.stdin.write.assert_not_called()
            session.preview.assert_not_called()
            session.model_call.assert_not_called()

    def test_browser_protocol_rejects_unknown_and_cancelled_requests(self):
        from threading import Event
        from skyfall.finder import WindowsFinder
        process = Mock()
        backend = WindowsFinder(process, lambda: "unsupported")
        previous = backend.stop = Event()
        stop = Event()
        for app, command in (("chrome\n", "Downloads"), ("msedge", "Bookmarks bar"),
                             ("chrome", "Downloads\nvalidate")):
            with self.assertRaises(ProbeError):
                backend.browser_menu(app, command, stop)
        stop.set()
        with self.assertRaises(ProbeError):
            backend.browser_menu("chrome", "Downloads", stop)
        process.stdin.write.assert_not_called()
        stop.clear()
        with self.assertRaises(ProbeError):
            backend.browser_menu("chrome", "Downloads", stop)
        self.assertIs(backend.stop, previous)

    def test_code_menu_defaults_match_blank_windows_profile(self):
        import json
        from pathlib import Path
        from skyfall.app_guide import CODE_MENUS
        evidence = Path(__file__).parents[1]/"docs/code-guide-evidence.json"
        matches = json.loads(evidence.read_bytes())["menu_matches"]
        self.assertEqual(matches, [list(entry[:3]) for entry in CODE_MENUS])

    def test_partial_menu_hint_only_adds_the_matching_default_shortcut(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            work.check.image_name.return_value = "Code.exe"
            for label, keys in (("Reset Zoom", "Ctrl+NumPad0"), ("Secondary Side Bar", "Ctrl+Alt+B"),
                                ("Minimap", None)):
                path = ("View", "Appearance", label)
                for current, requested, expected in ((path[:1], path, keys), (path[:2], path, keys),
                                                     (path, path, None), (("File",), path, None),
                                                     (path[:1], ("View", "Other"), None)):
                    session.preview.return_value = dict(result="scheduled", menu_path=current,
                                                        requested_path=requested, shortcut="")
                    review = work.preview(f"Where is {label} in VS Code?", True)
                    self.assertEqual(review.outcome, "scheduled")
                    self.assertEqual("Windows default" in review.detail, bool(expected))
                    if expected:
                        self.assertIn(expected, review.detail)
                        self.assertIn("Still to verify", review.detail)
                    self.assertFalse(work.pending or work.ticket)
                    self.assertEqual(session.preview.call_args.args[1], False)
            session.model_call.assert_not_called()

    def test_code_questions_keep_the_menu_scope_and_discard_other_apps(self):
        from skyfall.app_guide import CODE_MENUS, default_note, named_location
        from skyfall.finder import menu_request
        self.assertEqual(len(CODE_MENUS), 20)
        for title, path, keys, aliases in CODE_MENUS:
            for term in (title, *filter(None, aliases.split("|"))):
                text = f"Where is the {term} in VS Code?"
                topic = question(text)
                with self.subTest(term=term):
                    default = lookup(None, topic)
                    self.assertEqual(default[1:], (title, keys or path))
                    self.assertIn(path, default_note(*default))
                    self.assertIsNone(named_location(text, topic, lambda: "notepad.exe"))
                    for binary in ("Code.exe", "Code - Insiders.exe"):
                        item = named_location(text, topic, lambda: binary)
                        self.assertTrue(item.menu_only)
                        self.assertEqual(" → ".join((*item.prefix, item.label)), path)
                        query = f"Where is the {item.label} menu item under " + " > ".join(item.prefix)
                        self.assertEqual(menu_request(query), (item.label, item.prefix))
        self.assertIn("Ctrl+Tab", default_note(*lookup(None, "recent editors in vscode")))
        self.assertIn(("Zen Mode", "Ctrl+K Z"), next(search("vscode appearance zen"))[1])

    def test_code_missing_menu_never_uses_a_document_label_or_sends_a_key(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            work.check.image_name.return_value = "Code.exe"
            session.preview.return_value = {"result": "missing", "menu_lookup": True}
            result = work.preview("Where is the minimap in Visual Studio Code?", True)
            session.preview.assert_called_once_with("Where is the Minimap menu item under View > Appearance",
                                                    False, cancelled=None)
            self.assertIn("No live match", result.detail)
            self.assertIn("View → Appearance → Minimap", result.detail)
            self.assertIsNone(work.pending)
            self.assertIsNone(work.ticket)
            session.model_call.assert_not_called()

    def test_fl_paths_include_export_submenus_and_stay_out_of_kicad(self):
        from skyfall.app_guide import FL_MENUS, default_note
        self.assertEqual(len(FL_MENUS), 17)
        for title, path, key, aliases in FL_MENUS:
            match = lookup(None, title+" in FL Studio")
            self.assertIn(path, default_note(*match))
            self.assertEqual(match[2], key or path)
            self.assertIsNone(lookup(None, title+" in KiCad"))
            for term in (title, *filter(None, aliases.split("|"))):
                item = location("Where is the "+term+"?", lambda: "fl64.exe")
                self.assertEqual(" → ".join((*item.prefix, item.label)), path)
                self.assertEqual(item.default, match)
        self.assertIsNone(location("Where is export?", lambda: "fl.exe"))

    def test_no_export_dispatch_or_unscoped_fallback(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        with closing(Workspace(session)) as work:
            with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
                work.connect(123, writable=True)
            work.check.image_name.return_value = "fl64.exe"
            session.preview.return_value = {"result": "missing", "menu_lookup": True}
            result = work.preview("Where is export wav in FL Studio?", True)
            session.preview.assert_called_once_with("Where is the Wave file menu item under File > Export",
                                                    False, cancelled=None)
            self.assertIn("No live match", result.detail)
            self.assertIn("File → Export → Wave file", result.detail)
            self.assertIn("Ctrl+R", result.detail)
            self.assertIsNone(work.ticket)
            self.assertIsNone(work.pending)
            session.model_call.assert_not_called()

    def test_packaged_named_menu_observations(self):
        import json
        from pathlib import Path
        from statistics import median
        from benchmarks.compare_short import elapsed
        from skyfall.app_guide import EDITOR_MENUS
        docs = Path(__file__).parents[1]/"docs"
        data = json.loads((docs/"named-menu-evidence.json").read_bytes())
        prior, release = data["windows"]
        for record, version in zip((prior, release), ("0.57.0", "0.58.0")):
            self.assertEqual(record["version"], version)
            self.assertIn(record["wheel_sha256"]+f"  open_computer_use-{version}-py3-none-any.whl",
                          (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines())
            self.assertEqual(record["activations"], 0)
            self.assertEqual(record["popups"], 0)
            self.assertEqual(len(record["draw_ms"]), 11)
            for ms in record["draw_ms"]:
                elapsed(ms)
        self.assertLess(median(release["draw_ms"][1:]), median(prior["draw_ms"][1:]))
        for key in ("named_ms", "dismiss_ms", "updated_ms"):
            self.assertLess(elapsed(release[key]), 1000)
        self.assertEqual(data["linux"]["wheel_sha256"], release["wheel_sha256"])
        for editor, menu in EDITOR_MENUS.items():
            samples = data["linux"][editor]
            self.assertEqual(len(samples), sum(map(len, menu.values())))
            for ms in samples:
                elapsed(ms)

    def test_named_location_only_reads_the_matching_profile(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        work = Workspace(session)
        self.addCleanup(work.close)
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(123, writable=True)
        work.check.image_name.return_value = "FL64.exe"
        session.preview.return_value = {"result": "hidden", "menu_path": ("View", "Mixer"), "shortcut": "F8"}
        for text in ("In FL Studio, where is the mixer?", "Where can I find audio mixer in FL Studio?",
                     "  in   FL   Studio,   HOW do I find the mixer?"):
            review = work.preview(text, True)
            self.assertEqual(review.title, "Menu path")
            self.assertIn("F8", review.detail)
            self.assertNotIn("F9", review.detail)
            self.assertIsNone(work.pending)
            self.assertIsNone(work.ticket)
            session.preview.assert_called_once_with("Where is the Mixer menu item under View", False, cancelled=None)
            session.preview.reset_mock()
        for text in ("Guide for mixer in FL Studio", "Shortcut for mixer in FL Studio",
                     "Where is mixer in Premiere?", "Where is history in ChatGPT?",
                     "In FL Studio, where is mixer then click it?", "Where is Audio Mixer in Geany?"):
            review = work.preview(text, True)
            self.assertEqual(review.kind, "reference")
        session.preview.assert_not_called()
        session.model_call.assert_not_called()

    def test_named_editor_does_not_cross_process_or_guess_duplicate(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        work = Workspace(session)
        self.addCleanup(work.close)
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(123)
        work.check.image_name.return_value = "geany"
        session.preview.return_value = {"result": "ambiguous", "menu_lookup": True}
        review = work.preview("Where is Properties in Geany?", True)
        self.assertIn("Project Properties", review.detail)
        self.assertEqual(review.outcome, "abstain")
        session.preview.reset_mock()
        review = work.preview("In Mousepad, where is Find Next?", True)
        self.assertEqual(review.outcome, "abstain")
        self.assertIn("Connect to Mousepad", review.detail)
        session.preview.assert_not_called()
        session.model_call.assert_not_called()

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
        self.assertEqual(len({app.title for app in PROFILES}), 120)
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
