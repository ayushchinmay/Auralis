"""Local, review-only text table import. No spreadsheet expressions or external links."""
import io
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

from .charts import ReviewedCopy
from .ollama import ProbeError

TASK = re.compile(r"(?:copy|convert) (?:the table from (?P<name>[a-z0-9][a-z0-9 _-]{0,47}\.pdf)|"
                  r"(?:a|this|the) PDF table) (?:into|to) (?:a new )?(?:Numbers sheet|Excel(?: sheet)?|"
                  r"spreadsheet|XLSX)[.!]?", re.I | re.ASCII)


def parse(text):
    lines = [s.rstrip(" ") for s in text.split("\n") if s.strip(" ")]
    if not 2 <= len(lines) <= 100:
        raise ProbeError("table_format")
    rows = []
    for line in lines:
        if len(line) > 640 or not line.isprintable() or "\ufffd" in line:
            raise ProbeError("table_format")
        cells = list(re.finditer(r"\S+(?: \S+)*", line))
        if not 2 <= len(cells) <= 12 or rows and len(cells) != len(rows[0]):
            raise ProbeError("table_format")
        if not rows:
            gaps = [(0, 640)] * (len(cells)-1)
        for i, (left, right) in enumerate(zip(cells, cells[1:])):
            low, high = gaps[i]
            gaps[i] = max(low, left.end()), min(high, right.start())
            if gaps[i][1] - gaps[i][0] < 2:
                raise ProbeError("table_format")
        row = tuple(c.group() for c in cells)
        if any(len(v) > 60 or re.search(r"_x[0-9a-f]{4}_", v, re.I) for v in row):
            raise ProbeError("table_format")
        rows.append(row)
    if len(set(v.casefold() for v in rows[0])) != len(rows[0]) or not all(
            any(c.isalpha() for c in v) for v in rows[0]):
        raise ProbeError("table_format")
    return tuple(rows)


def numeric(value):
    return bool(re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?", value)
                and value != "-0" and len(value.replace("-", "").replace(".", "")) <= 15)


def workbook(rows):
    base = "http://schemas.openxmlformats.org/"
    ns = base + "spreadsheetml/2006/main"
    rel = base + "officeDocument/2006/relationships"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    def links(*items):
        return (f'<Relationships xmlns="{base}package/2006/relationships">' +
                "".join(f'<Relationship Id="rId{i}" Type="{rel}/{kind}" Target="{path}"/>'
                        for i, (kind, path) in enumerate(items, 1)) + '</Relationships>')
    sheet = [f'<worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0">'
             '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
             '</sheetView></sheetViews><cols>']
    for i, column in enumerate(zip(*rows), 1):
        width = max(14, max(len(v) for v in column)*2+4)
        sheet.append(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>')
    sheet.append('</cols><sheetData>')
    for i, row in enumerate(rows, 1):
        sheet.append(f'<row r="{i}" ht="21" customHeight="1">')
        for j, v in enumerate(row):
            address = chr(65+j) + str(i)
            if i > 1 and numeric(v):
                sheet.append(f'<c r="{address}"><v>{v}</v></c>')
            else:
                sheet.append(f'<c r="{address}" t="inlineStr" s="{int(i==1)}"><is><t>{escape(v)}</t></is></c>')
        sheet.append('</row>')
    sheet.append('</sheetData></worksheet>')
    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f"""<Types xmlns="{base}package/2006/content-types">
        <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Default Extension="xml" ContentType="application/xml"/>
        <Override PartName="/xl/workbook.xml" ContentType="{mime}sheet.main+xml"/>
        <Override PartName="/xl/styles.xml" ContentType="{mime}styles+xml"/>
        <Override PartName="/xl/worksheets/sheet1.xml" ContentType="{mime}worksheet+xml"/></Types>""")
        z.writestr("_rels/.rels", links(("officeDocument", "xl/workbook.xml")))
        z.writestr("xl/_rels/workbook.xml.rels", links(("worksheet", "worksheets/sheet1.xml"),
                                                    ("styles", "styles.xml")))
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets>'
                   '<sheet name="Table" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/styles.xml", f"""<styleSheet xmlns="{ns}">
        <fonts count="2"><font><sz val="11"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/></font></fonts>
        <fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
        <fill><patternFill patternType="solid"><fgColor rgb="FF173653"/></patternFill></fill></fills>
        <borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>
        <cellXfs count="2"><xf xfId="0"/><xf xfId="0" fontId="1" fillId="2" applyFill="1" applyFont="1"/></cellXfs>
        <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>""")
        z.writestr("xl/worksheets/sheet1.xml", "".join(sheet))
    return out.getvalue()


class Tables(ReviewedCopy):
    extension = ".pdf"
    output = "-table.xlsx"

    def convert(self, raw):
        if not raw.startswith(b"%PDF-"):
            raise ProbeError("table_format")
        try:
            worker = Path(__file__).resolve().with_name("pdf_reader.py")
            result = subprocess.run([sys.executable, "-I", "-B", "-S", str(worker)], input=raw,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=6,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                    check=True)
            rows = parse(result.stdout.decode("utf-8"))
        except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
            raise ProbeError("table_format") from exc
        return workbook(rows), 1, rows
