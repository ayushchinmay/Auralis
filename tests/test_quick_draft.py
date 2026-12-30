import json
import unittest

from benchmarks.compare_templates import EVIDENCE, score
from benchmarks.letter_lab import CASES
from skyfall.documents import quick_draft
from skyfall.ollama import ProbeError


class QuickDraft(unittest.TestCase):
    def test_recorded_writer_checks(self):
        data = json.loads(EVIDENCE.read_bytes())
        result = score(data)
        self.assertEqual([result[key]["n"] for key in ("cold", "warm", "additional")], [3, 9, 9])
        self.assertLess(result["cold"]["read_ms"], min(row["ms"] for row in result["reference"].values()))
        for key, bad in (("editable", False), ("exact", False), ("invite", False),
                         ("read_ms", 1), ("template_ms", float("nan"))):
            data = json.loads(EVIDENCE.read_bytes())
            data["sessions"][0][0][key] = bad
            with self.assertRaises(RuntimeError):
                score(data)

    def test_user_supplied_details(self):
        for brief, terms in CASES:
            with self.subTest(brief=brief):
                result = quick_draft(brief)
                self.assertEqual(len(result.splitlines()), 2)
                for term in terms:
                    self.assertIn(term.lower(), result.lower())

    def test_other_names_and_events(self):
        for task, greeting, body in (
            ("Invite Zoë to the spring fair on May 2 at 09:30.", "Zoë", "Please join me for the spring fair on May 2 at 09:30."),
            ("Remind Jean-Luc about Room 6 at 8 PM", "Jean-Luc", "Just a reminder about Room 6 at 8 PM."),
            ("Thank O’Neill for packing 28 boxes", "O’Neill", "Thank you for packing 28 boxes."),
            ("Compose a brief thank-you note to Jo for helping out.", "Jo", "Thank you for helping out."),
        ):
            self.assertTrue(quick_draft(task).startswith(f"Hi {greeting},\n{body} "))

    def test_unsupported_and_ambiguous(self):
        for brief in ("Remind me about lunch", "Invite Ada and Jo to lunch", "Write a report",
                      "Invite Ada to dinner. Send it.", "Thank Jo for lunch then delete it",
                      "Invite Ada to dinner and email everyone", "Invite Kai to https://example.org",
                      "Thank Lee for <invite>", "Invite Jo to 1234", "Send it"):
            self.assertIsNone(quick_draft(brief))

    def test_sensitive_or_invalid(self):
        for brief in ("Invite Jo to a password reset", "Thank Ann for the API key",
                      "Invite Cy to a demo\nSend it", "Invite Mia to " + "a"*481, None):
            with self.assertRaisesRegex(ProbeError, "document_text"):
                quick_draft(brief)
