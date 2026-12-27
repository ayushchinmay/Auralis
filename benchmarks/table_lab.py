"""Temporary text-only sales PDFs, private panel, independent XLSX and Calc readback."""
import csv
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from benchmarks.chart_lab import reference
from benchmarks.linux_lab import check, private_x11
from skyfall.audit import branch, Run
from skyfall.config import load_config
from skyfall.session import Session
from skyfall.tables import TASK

ROWS = (("Product", "Units", "Sales"), ("Blue pen", "12", "42.75"),
        ("Paper", "6", "33"), ("Folder", "19", "57"))


def fixture():
    """Small uncompressed PDF with a cross-reference table for the offline Windows lab."""
    stream = "".join(f"BT /F1 12 Tf {72+155*j} {730-28*i} Td ({v}) Tj ET\n"
                     for i, row in enumerate(ROWS) for j, v in enumerate(row))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources "
               "<< /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               f"<< /Length {len(stream)} >>\nstream\n{stream}endstream"]
    data = "%PDF-1.4\n"
    refs = "xref\n0 6\n0000000000 65535 f \n"
    for i, obj in enumerate(objects, 1):
        refs += f"{len(data):010d} 00000 n \n"
        data += f"{i} 0 obj\n{obj}\nendobj\n"
    return (data+refs+f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(data)}\n%%EOF\n").encode()


def sales(index, rows):
    from reportlab.pdfgen.canvas import Canvas
    stream = io.BytesIO()
    pdf = Canvas(stream, invariant=1)
    pdf.setFont(("Helvetica", "Courier", "Times-Roman")[index % 3], 11+index)
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            draw = pdf.drawRightString if index % 2 and j else pdf.drawString
            draw(65+j*(150+index*9), 735-i*(22+index), value)
    pdf.save()
    return stream.getvalue()


def trial(panel, root, task, index):
    from openpyxl import load_workbook
    rows = ROWS[:2] + (("Item " + str(index), str(index+3), str(20+index)),) + ROWS[3:]
    if index == 4:
        rows = rows[:3] + (("=1+1", "007", "4.50"),)
    if index == 0:
        rows = ROWS
    raw = sales(index, rows) if index else fixture()
    source = root/"sales.pdf"
    source.write_bytes(raw)
    output = root/"sales-table.xlsx"
    start = time.monotonic()

    def ms():
        return round(1000*(time.monotonic()-start), 3)

    def pump():
        while dialog.busy:
            check(ms() < 20000, "timeout")
            panel.root.update()
            time.sleep(.002)
        panel.root.update()

    panel.text.set(task)
    dialog = panel.preview_request()
    with patch("tkinter.filedialog.askopenfilename", return_value=str(source)):
        dialog.pick.invoke()
    pump()
    check(dialog.review and not output.exists() and dialog.save["state"] == "disabled", dialog.status["text"])
    check(dialog.review.rows == rows, "wrong cell")
    texts = [dialog.preview.itemcget(k, "text") for k in dialog.preview.find_all()
             if dialog.preview.type(k) == "text"]
    check(texts == sum(map(list, rows), []), "preview mismatch")
    result = {"preview_ms": ms()}
    dialog.consent.invoke()
    dialog.win.focus_force()
    panel.root.update()
    dialog.save.invoke()
    pump()
    check(dialog.title["text"] == "Copy verified" and output.is_file(), dialog.status["text"])
    result["save_ms"] = ms()
    check(source.read_bytes() == raw, "source changed")
    book = load_workbook(output)
    sheet = book.active
    check(sheet.freeze_panes == "A2" and sheet["B2"].data_type == "n", "spreadsheet format")
    check(tuple(tuple(str(c.value) for c in r) for r in sheet) == rows, "values")
    check(all(c.data_type != "f" for r in sheet for c in r), "formula")
    book.close()
    result["readback_ms"] = ms()
    dialog.close()
    subprocess.run(["/usr/bin/libreoffice", "-env:UserInstallation="+(root/"profile").as_uri(),
                    "--headless", "--convert-to", "csv", "--outdir", str(root), str(output)],
                   timeout=35, check=True)
    with output.with_suffix(".csv").open(encoding="utf8", newline="") as f:
        check(tuple(map(tuple, csv.reader(f))) == rows, "Calc readback")
    result["calc_ms"] = ms()
    return result


def main():
    import tkinter as tk
    from skyfall.panel import Panel
    check(branch().startswith("lab/"), "lab branch required")
    task, refs = reference(Path("everyday.json").read_bytes(), "pdf-to-sheet", TASK)
    with private_x11(), TemporaryDirectory() as folder:
        session = Session(load_config(Path("config.yaml")), Run())
        session.config["ollama"]["panel_inventory"] = False
        panel = Panel(tk.Tk(), session)
        panel.root.update()
        runs = []
        for i in range(5):
            root = Path(folder)/str(i)
            root.mkdir(mode=0o700)
            runs.append(trial(panel, root, task, i))
        check(not any("sales.pdf" in str(e) or "Blue pen" in str(e) for e in session.run.events), "leak")
        panel.close()
        session.close()
        print(json.dumps(dict(reference=refs, runs=runs, cells_per_run=12)))


if __name__ == "__main__":
    main()
