import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from benchmarks.chart_lab import fixture
from skyfall.charts import C, Charts, TASK, convert
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError


KEY = "ppt/charts/chart1.xml"


def entries(data):
    with ZipFile(io.BytesIO(data)) as archive:
        return {k: archive.read(k) for k in archive.namelist()}


def changed(name, transform):
    parts = entries(fixture())
    parts[name] = transform(parts.get(name, b""))
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for key, data in parts.items():
            archive.writestr(key, data)
    return out.getvalue()


class ChartTests(TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory())).absolute() / "decks"
        base.mkdir(mode=0o700)
        self.source = base / "Region sales.pptx"
        self.raw = fixture()
        self.source.write_bytes(self.raw)
        self.dest = base / "Region sales-bars.pptx"
        self.store = Charts()
        self.guard = DispatchGuard(None)

    def test_request_requires_one_explicit_edit(self):
        self.assertTrue(TASK.fullmatch("Turn this pie chart into a bar chart and hide its legend."))
        self.assertTrue(TASK.fullmatch("Convert the pie chart to a horizontal bar chart and remove the legend"))
        for text in ("delete file", "don't turn the pie chart into a bar chart and hide its legend",
                     "turn the pie chart into a bar chart", "turn the pie chart into a bar chart and hide its legend then save"):
            self.assertFalse(TASK.fullmatch(text))

    def test_one_chart_no_other_parts_changed(self):
        data = fixture(("South", "A &amp; B", "West"), (1.2, 80, 0))
        before = entries(data)
        output, slide, rows = convert(data)
        after = entries(output)
        self.assertEqual(slide, 1)
        self.assertEqual(rows, (("South", "1.2"), ("A & B", "80"), ("West", "0")))
        chart = ET.fromstring(after.pop(KEY))
        before.pop(KEY)
        self.assertEqual(after, before)
        bar = chart.find(".//"+C+"barChart")
        self.assertEqual(bar.find(C+"barDir").get("val"), "bar")
        self.assertIsNone(chart.find(".//"+C+"legend"))
        self.assertIsNone(chart.find(".//"+C+"pieChart"))
        self.assertEqual([v.text for v in bar.iter(C+"v")], ["South", "A & B", "West", "1.2", "80", "0"])
        self.assertRaises(ProbeError, convert, output)

    def test_reject_malformed_linked_ambiguous_and_oversize(self):
        for blob in (b"not a deck", fixture(values=(1,)), fixture(values=("NaN", 4, 7)),
                     changed("../escape.xml", lambda _: b"<a/>"),
                     changed("ppt/vbaProject.bin", lambda _: b"x"),
                     changed("ppt/embeddings/object.xlsx", lambda _: b"x"),
                     changed("ppt/charts/chart2.xml", lambda _: b"<a/>"),
                     changed("ppt/slides/slide1.xml", lambda x: x.replace(b"rId1", b"rId2")),
                     changed("_rels/.rels", lambda x: x.replace(b'Target=', b'TargetMode="External" Target=')),
                     changed(KEY, lambda x: b"<!DOCTYPE test>"+x),
                     changed(KEY, lambda x: x.replace(b"c:legend", b"c:hidden")),
                     changed(KEY, lambda x: x+b" "*(2*1024*1024))):
            with self.assertRaises(ProbeError):
                convert(blob)

    def test_new_copy_only_with_exact_one_use_approval(self):
        r = self.store.preview(self.source)
        self.assertFalse(self.dest.exists())
        self.assertEqual(r.risk, "file_write")
        self.assertNotIn("East", repr(r))
        self.assertEqual(self.store.confirm(r, self.guard), self.dest)
        self.assertEqual(self.dest.read_bytes(), r.payload)
        self.assertEqual(self.source.read_bytes(), self.raw)
        self.assertRaises(ProbeError, self.store.confirm, r, self.guard)
        self.assertRaisesRegex(ProbeError, "document_exists", self.store.preview, self.source)

    def test_expiry_source_change_and_cancellation(self):
        r = self.store.preview(self.source)
        with patch("skyfall.charts.time.monotonic", return_value=r.expires):
            self.assertRaises(ProbeError, self.store.confirm, r, self.guard)
        r = self.store.preview(self.source)
        self.guard.stop.set()
        self.assertRaisesRegex(ProbeError, "tabs_cancelled", self.store.confirm, r, self.guard)
        r = self.store.preview(self.source)
        self.source.write_bytes(fixture(values=(7, 6, 5)))
        self.assertRaisesRegex(ProbeError, "document_stale", self.store.confirm, r, DispatchGuard(None))
        self.assertFalse(self.dest.exists())

    def test_hard_link_and_target_race(self):
        r = self.store.preview(self.source)
        self.dest.write_bytes(b"Do not change")
        self.assertRaises(ProbeError, self.store.confirm, r, self.guard)
        self.assertEqual(self.dest.read_bytes(), b"Do not change")
        link = self.source.with_name("Link.pptx")
        os.link(self.source, link)
        self.assertRaises(ProbeError, self.store.preview, link)

    def test_names(self):
        for name in ("Bad.pptm", "NUL.pptx", "a:b.pptx", "x..pptx", "document.zip"):
            self.assertRaises(ProbeError, self.store.preview, self.source.with_name(name))

    @skipUnless(os.name == "nt", "Windows download marking")
    def test_internet_zone_cannot_be_lost_by_copying(self):
        with open(str(self.source)+":Zone.Identifier", "xb") as stream:
            stream.write(b"[ZoneTransfer]\r\nZoneId=3\r\n")
        self.assertRaisesRegex(ProbeError, "chart_source", self.store.preview, self.source)
        self.assertFalse(self.dest.exists())
