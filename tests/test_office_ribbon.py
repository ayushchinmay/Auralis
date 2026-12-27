"""Exercise Ask through the actual finder protocol with synthetic UIA replies only."""
from base64 import b64encode
from contextlib import nullcontext
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall.app_guide import OFFICE_HOME, location
from skyfall.ask import Workspace
from skyfall.finder import WindowsFinder, locate
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.tours import parse


def encode(label):
    return b64encode(label.encode()).decode()


class RibbonTests(TestCase):
    def workspace(self, exe, replies):
        session = Session({"safety": {"max_batch": 8}}, Mock())
        self.addCleanup(session.close)
        work = Workspace(session)
        self.addCleanup(work.close)
        proc = Mock(stdin=BytesIO())
        with patch("skyfall.ask.target.bind", return_value=nullcontext(Mock())):
            work.connect(101, writable=True)
        work.check.image_name.return_value = exe
        work.kind = "find"
        session.finding = True
        session.backend = WindowsFinder(proc, Mock(side_effect=replies))
        return work, proc.stdin

    def test_exact_office_guide_through_session_to_bridge(self):
        for exe in ("WINWORD.EXE", "Excel.exe", "powerpnt.exe"):
            for label, path, aliases in OFFICE_HOME:
                for phrase in (label, *aliases.split("|")):
                    with self.subTest(exe=exe, phrase=phrase):
                        work, stream = self.workspace(exe, ["found button -", "scheduled"])
                        review = work.preview(f"Where is the {phrase}?", True)
                        self.assertEqual(review.outcome, "scheduled")
                        self.assertIn(path, review.detail)
                        self.assertEqual(stream.getvalue().decode().splitlines(), [
                            f"within button {encode(label)} group {encode('Clipboard')} tab {encode('Home')}",
                            "show point"])
                        self.assertIsNone(work.pending)
                        self.assertIsNone(work.session.router)
                        self.assertIsNone(work.session.fallback_request)

    def test_uncertainty_never_searches_outside_the_tab(self):
        for state in ("ambiguous", "stale", "missing"):
            work, stream = self.workspace("winword.exe", [state])
            review = work.preview("Where's the Copy button?", True)
            self.assertEqual(len(stream.getvalue().splitlines()), 1)
            self.assertEqual(review.outcome, "preview" if state == "missing" else "abstain")
            self.assertEqual("Default" in review.title, state == "missing")
            self.assertIsNone(work.pending)
            self.assertIsNone(work.session.fallback_request)

    def test_named_office_requires_the_right_program_and_ribbon(self):
        for exe, title in (("WINWORD.EXE", "Word"), ("excel.exe", "Microsoft Excel"),
                           ("powerpnt.exe", "PowerPoint")):
            work, stream = self.workspace(exe, ["found button -", "scheduled", "ambiguous"])
            live = work.preview(f"In {title}, where can I find copy formatting?", True)
            self.assertEqual(live.title, "Ribbon path")
            self.assertIn("Home → Clipboard → Format Painter", live.detail)
            self.assertEqual(work.preview(f"Where is Copy in {title}?", True).outcome, "abstain")
            self.assertEqual(len(stream.getvalue().splitlines()), 3)
            self.assertIsNone(work.pending)
            self.assertIsNone(work.session.router)
        work, stream = self.workspace("EXCEL.EXE", [])
        self.assertEqual(work.preview("Where is Copy in Word?", True).kind, "reference")
        self.assertFalse(stream.getvalue())

    def test_wrong_program_and_private_labels(self):
        self.assertIsNone(location("Where is the Format Painter?", lambda: "fake-winword.exe"))
        finder = WindowsFinder(Mock(), self.fail)
        for scope in (("group", "Clipboard", "Password"), ("toolbar", "File", "Home"),
                      ("group", "Clipboard", "Home", "Extra"), ("group", "Settings", "Clipboard")):
            with self.assertRaises(ProbeError):
                finder.find("button", "Copy", within=scope)
        self.assertEqual(locate(finder, "Copy button in Clipboard group on Password tab", "ring",
                                suggest=self.fail), {"result": "missing", "scoped": True})
        finder.process.stdin.write.assert_not_called()

    def test_tour_keeps_both_parents(self):
        steps = parse("Circle Copy button in Clipboard group on Home tab then "
                      "underline Paste button in Clipboard group on Home tab", 3)
        self.assertEqual([s.within for s in steps], [("group", "clipboard", "home")]*2)

    def test_explicit_roles_use_same_scope_and_reject_wrong_provider_role(self):
        for title, role in (("check box", "checkbox"), ("radio button", "radio"), ("link", "link")):
            work, stream = self.workspace("local.exe", ["found " + role + " -", "scheduled"])
            query = f"Circle Preview {title} in Options group on Home tab"
            self.assertEqual(work.preview(query, True).outcome, "scheduled")
            self.assertEqual(stream.getvalue().decode().splitlines(), [
                f"within {role} {encode('preview')} group {encode('options')} tab {encode('home')}",
                "show ring"])
            provider = WindowsFinder(Mock(), lambda: "found button -")
            with self.assertRaisesRegex(ProbeError, "control_provider"):
                locate(provider, query.removeprefix("Circle "), "ring")
