from dataclasses import replace
from hashlib import sha256
from base64 import b64encode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

from benchmarks.page_lab import Readback
from skyfall import documents, pages
from skyfall.audit import packet
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError


TEXT = "Gardens & light\nPick a sunny spot.\nWater regularly."
BROWSER = ("/usr/bin/firefox", "--private-window")


class OutlineTests(unittest.TestCase):
    def test_browser_evidence_requires_matching_file_and_visible_text(self):
        from benchmarks.compare_pages import REPORT, score
        outcome = score(json.loads(REPORT.read_bytes()))
        self.assertEqual(outcome["warm"]["observed_ms"]["n"], 9)
        for field, value in (("uri", False), ("exact", False), ("heading", False),
                             ("visible", False), ("items", 2), ("observed_ms", 2)):
            data = json.loads(REPORT.read_bytes())
            data["sessions"][0]["rows"][0][field] = value
            with self.assertRaises(RuntimeError):
                score(data)

    def test_heading_and_counts(self):
        for phrase, heading, count in (
            ('Write a page titled "A bird\'s nest" with two items', "A bird's nest", 2),
            ("Give a heading of ‘Today's work’ and 5 bullet points.", "Today's work", 5),
            ('One page headed “A & B” with eight tips', 'A & B', 8),
            ("Write simple advice about pottery", None, None),
        ):
            self.assertEqual(pages.constraints(phrase), (heading, count))

    def test_static_style_and_escaped_text(self):
        text = ('A < B & "C" — 愛\n</li><script>alert(1)</script>\n'
                '<img src="https://example.org/path" onerror="alert(1)">\n</style><a href="file:///tmp">')
        html = pages.render(text).decode()
        Readback.verify(html, text.splitlines())
        for tag in ("<script", "<img", "<a ", "<iframe", "<base", "unsafe-inline", "url("):
            self.assertNotIn(tag, html)
        css = html.split("<style>")[1].split("</style>")[0]
        digest = b64encode(sha256(css.encode()).digest()).decode()
        self.assertIn(f"default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-{digest}'", html)
        self.assertLess(html.index("Content-Security-Policy"), html.index("<title>"))

    def test_no_blank_duplicate_oversized_or_control_lines(self):
        for text in ("a\nb\nB", "a\n", "\nb", "a\nb\n", "a\n b", "a\nb\u202ec", "a\nb\r",
                     "h"*97+"\nx", "h\n"+"x"*321, "h\n"+"\n".join(map(str, range(9))),
                     "a\npassword", "a\n\ud800"):
            with self.subTest(text=text), self.assertRaises(ProbeError):
                pages.render(text)

    def test_simple_explicit_filename_only(self):
        self.assertEqual(pages.suggest_name('Save it as "a-test_2.html".'), "a-test_2")
        self.assertEqual(pages.suggest_name("Save as garden.html."), "garden")
        for text in ("../other.html", "a.html or save as b.html", "NUL.html", "COM4.html",
                     "index.html.exe", "x.html:stream", "other.bat.html", "file:///example.html"):
            self.assertIsNone(pages.suggest_name("Save as " + text))

    def test_reject_before_model_access(self):
        session = Mock()
        for task in ("Use my password", "credentials", "Nine items", "Use 0 facts", "Title 'one' and heading 'two'",
                     "Give me two tips and 4 list items", "Make a page\nwith bullets"):
            with self.subTest(task=task), self.assertRaises(ProbeError):
                documents.draft_page(session, task, Event())
        session.model_call.assert_not_called()

    def test_model_only_controls_plain_text(self):
        router = Mock(request={"options": {"num_ctx": 2048}, "keep_alive": "30s"})
        valid = dict(heading="Gardens & light", items=TEXT.splitlines()[1:])
        def parse(text, reason="stop"):
            router._generate.return_value = (dict(done=True, response=text, done_reason=reason), 2)
            return pages.compose(router, "task", valid["heading"], 2)
        self.assertEqual(parse(json.dumps(valid)), TEXT)
        _, schema, req = router._generate.call_args.args
        self.assertEqual(set(schema["properties"]), {"heading", "items"})
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual((req["options"]["num_ctx"], req["keep_alive"]), (2048, "30s"))
        for extra in (dict(path="../other"), dict(open=True), dict(heading="Gardens"),
                      dict(items=["a", "b\nc"]), dict(items=["a"]), dict(items=["<img>", "b"]),
                      dict(items=["password", "b"]), dict(items=[None, "b"]), dict(items="ab"),
                      dict(items=["a", "https://example.org"]), dict(items=["a", "a"])):
            with self.assertRaises(ProbeError):
                parse(json.dumps({**valid, **extra}))
        with self.assertRaises(ProbeError):
            parse('{"items": [],' + json.dumps(valid)[1:])
        with self.assertRaises(ProbeError):
            parse(json.dumps(valid), "length")


class PageStoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).absolute() / "A & B #2"
        self.folder.mkdir()
        self.target = self.folder/"example.html"
        self.guard = DispatchGuard(None)
        self.docs = documents.Documents()
        browser = patch.object(pages, "browser", return_value=BROWSER)
        self.browser = browser.start()
        self.addCleanup(browser.stop)
        launch = patch("skyfall.documents.subprocess.Popen")
        self.launch = launch.start()
        self.addCleanup(launch.stop)

    def preview(self, browser=True):
        return self.docs.preview(self.folder, self.target.name, TEXT, page=True, browser=browser)

    def test_explicit_review_and_local_uri(self):
        r = self.preview()
        self.assertEqual(r.risk, "file_write")
        self.assertNotIn(TEXT, repr(r))
        self.assertFalse(self.target.exists())
        self.launch.assert_not_called()
        self.assertEqual(self.docs.confirm(r, self.guard), self.target)
        self.assertTrue(self.docs.verified)
        self.assertEqual(self.launch.call_args.args, ([*BROWSER, self.target.as_uri()],))
        self.assertNotIn("shell", self.launch.call_args.kwargs)
        Readback.verify(self.target.read_text(encoding="utf-8"), TEXT.splitlines())
        with self.assertRaisesRegex(ProbeError, "document_stale"):
            self.docs.confirm(r, self.guard)

    def test_viewer_off_and_no_overwrite(self):
        self.docs.confirm(self.preview(False), self.guard)
        self.launch.assert_not_called()
        with self.assertRaisesRegex(ProbeError, "document_exists"):
            self.preview()
        self.assertEqual(self.target.read_bytes(), pages.render(TEXT))

    def test_preview_does_not_authorize_any_other_format_or_launch(self):
        for name, opts in (("x.html", {}), ("x.docx", dict(page=True)), ("x.docx", dict(browser=True)),
                           ("x.html", dict(page=True, writer=True)), ("x.html", dict(page=1)),
                           ("../x.html", dict(page=True)), ("x.html", dict(page=True, browser=1)),
                           ("x.html.html", dict(page=True)), ("aux.html", dict(page=True))):
            with self.assertRaises(ProbeError):
                self.docs.preview(self.folder, name, TEXT, **opts)
        with self.assertRaisesRegex(ProbeError, "document_stale"):
            self.docs.confirm(replace(self.preview(False), browser=BROWSER), self.guard)
        self.assertFalse(self.target.exists())
        self.launch.assert_not_called()

    def test_interruption_between_verification_and_launch(self):
        guard = Mock()
        guard.check.side_effect = [None, None, ProbeError("tabs_cancelled")]
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.docs.confirm(self.preview(), guard)
        self.assertTrue(self.docs.verified and self.target.is_file())
        self.launch.assert_not_called()

    def test_racing_creation_and_changed_browser(self):
        r = self.preview()
        self.target.write_bytes(b"original")
        with self.assertRaisesRegex(ProbeError, "document_exists"):
            self.docs.confirm(r, self.guard)
        self.assertEqual(self.target.read_bytes(), b"original")
        self.target = self.folder / "new.html"
        r = self.preview()
        self.browser.return_value = None
        with self.assertRaisesRegex(ProbeError, "page_browser"):
            self.docs.confirm(r, self.guard)
        self.assertTrue(self.docs.verified and self.target.is_file())
        self.launch.assert_not_called()

    def test_changed_readback_never_launches(self):
        with patch("skyfall.documents._verified", side_effect=ProbeError("document_unverified")):
            with self.assertRaisesRegex(ProbeError, "document_unverified"):
                self.docs.confirm(self.preview(), self.guard)
        self.assertTrue(self.docs.created and self.target.is_file())
        self.assertFalse(self.docs.verified)
        self.launch.assert_not_called()

    def test_change_during_browser_discovery_prevents_launch(self):
        review = self.preview()
        def discovery():
            self.target.write_bytes(b"changed")
            return BROWSER
        self.browser.side_effect = discovery
        with self.assertRaises(ProbeError):
            self.docs.confirm(review, self.guard)
        self.launch.assert_not_called()
        self.assertEqual(self.target.read_bytes(), b"changed")
        self.assertFalse(self.docs.verified)

    def test_redaction(self):
        with patch("skyfall.audit.redacted_diff", return_value=""):
            report = packet([dict(event="document", status="page_outline", text=TEXT, path=str(self.target))])
        self.assertIn("page_outline", report)
        self.assertNotIn("Gardens", report)
        self.assertNotIn("example.html", report)
