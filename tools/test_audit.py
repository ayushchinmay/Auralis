"""Offline tests of outgoing Git object inspection."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_history import issues


class AuditTests(unittest.TestCase):
    def test_object_types(self):
        for name in (b".env", b"runs", b"capture.jsonl", b"secret.pem", b"data.gguf", b"credentials.json",
                     b"menu_hints", b"page_hints", b"category_hints", b"clip.MP4", b"Sales.PDF", b"sales-table.xlsx"):
            tree = b"100644 README.md\0" + bytes(20) + b"100644 " + name + b"\0" + bytes(20)
            self.assertTrue(list(issues(b"tree", tree)))
        self.assertTrue(list(issues(b"tree", b"120000 link\0" + bytes(20))))
        self.assertFalse(list(issues(b"tree", b"100644 demo.py\0" + bytes(20))))

    def test_secrets(self):
        for data in (b"ghp_" + b"X"*36, b"-----BEGIN " + b"PRIVATE KEY-----",
                     b"https://" + b"user:password" + b"@example.com"):
            self.assertTrue(list(issues(b"blob", data)))
        self.assertFalse(list(issues(b"blob", b"ordinary source")))


if __name__ == "__main__":
    unittest.main()
