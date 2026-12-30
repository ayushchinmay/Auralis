import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError
from skyfall.tables import parse, TASK, Tables, workbook


class TableTests(TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory())).absolute() / "sheets"
        base.mkdir(mode=0o700)
        self.source = base/"sales.pdf"
        self.source.write_bytes(b"%PDF-1.4 synthetic")
        self.dest = base/"sales-table.xlsx"
        self.store = Tables()
        self.guard = DispatchGuard(None)

    def preview(self):
        with patch("skyfall.tables.subprocess.run") as reader:
            reader.return_value.stdout = b"Item         Count\nBlue pen       10\n"
            review = self.store.preview(self.source)
            self.assertNotIn(str(self.source), reader.call_args.args[0])
            self.assertEqual(reader.call_args.kwargs["input"], self.source.read_bytes())
            self.assertEqual(reader.call_args.kwargs["timeout"], 6)
            return review

    def test_requests(self):
        self.assertEqual(TASK.fullmatch("Copy the table from sales.pdf into a new Numbers sheet.")["name"],
                         "sales.pdf")
        self.assertTrue(TASK.fullmatch("Convert a PDF table to Excel"))
        self.assertFalse(TASK.fullmatch("Convert a PDF table to Excel and email it"))
        self.assertFalse(TASK.fullmatch("Copy the table from ../sales.pdf into a new Numbers sheet."))

    def test_reject_ambiguous_layouts(self):
        for text in ("", "Item  Qty", "Item Qty\nBlue 2", "Item  Qty\nred",
                     "Name  Qty\nabcde  4", "Name  name\nA     B", "Item  Qty\n1  2  3",
                     "A  B\nX  Y\f", "A  B\nX  \u202e", "A  B\nX  _x000D_",
                     "A  B\n" + "1  2\n"*100):
            with self.subTest(text=text), self.assertRaises(ProbeError):
                parse(text)

    def test_literal_strings(self):
        rows = (("Label", "Value"), ("=1+1", "0004"), ("@SUM(A2)", "+42"), ("A & <B>", "22.50"),
                ("-cmd", "1234567890123456"), ("Count", "-42.5"))
        with ZipFile(io.BytesIO(workbook(rows))) as book:
            self.assertEqual(len(book.namelist()), 6)
            xml = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
            self.assertIsNone(xml.find(".//{*}f"))
            self.assertEqual([n.text for n in xml.iterfind(".//{*}t")], sum(map(list, rows), [])[:-1])
            self.assertEqual(xml.find(".//{*}v").text, "-42.5")

    def test_timeout(self):
        with patch("skyfall.tables.subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 6)):
            with self.assertRaisesRegex(ProbeError, "table_format"):
                self.store.preview(self.source)
        self.assertIsNone(self.store.pending)
        self.assertFalse(self.dest.exists())

    def test_copy_only(self):
        review = self.preview()
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.store.confirm(review, self.guard), self.dest)
        self.assertEqual(self.dest.read_bytes(), review.payload)
        self.assertEqual(self.source.read_bytes(), b"%PDF-1.4 synthetic")
        with self.assertRaises(ProbeError):
            self.store.confirm(review, self.guard)

    def test_collision(self):
        review = self.preview()
        self.dest.write_bytes(b"existing")
        with self.assertRaises(ProbeError):
            self.store.confirm(review, self.guard)
        self.assertEqual(self.dest.read_bytes(), b"existing")

    def test_changed_pdf(self):
        review = self.preview()
        self.source.write_bytes(b"%PDF-1.4 changed")
        with self.assertRaises(ProbeError):
            self.store.confirm(review, self.guard)
        self.assertFalse(self.dest.exists())

    def test_interrupted(self):
        review = self.preview()
        stop = Event()
        stop.set()
        with self.assertRaises(ProbeError):
            self.store.confirm(review, DispatchGuard(None, stop))
        self.assertFalse(self.dest.exists())
