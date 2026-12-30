"""Run Ask conversions on blank, redirected folders in the private Windows lab."""
from contextlib import closing
from pathlib import Path
import sys
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks import chart_lab, table_lab
from benchmarks.linux_lab import check
from skyfall import explorer, tables, theme
from skyfall.audit import Run
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session


def exercise(home):
    # Source Python lacks the embedded PDF reader. Use the released runtime
    # only for the isolated PDF worker, keeping the current app under test.
    python = Path(sys.executable)
    from skyfall.windows import bundled_helpers
    if not bundled_helpers():
        from benchmarks.installed_menu_lab import install
        app, _ = install(home / "private", "0.229.0")
        python = app / "runtime" / "python.exe"
    folders = {name: home / name for name in ("downloads", "documents")}
    for folder in folders.values():
        folder.mkdir()
    run, config = Run(), load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False)
    focus = 42

    def pump():
        deadline = time.monotonic() + 15
        while dialog.busy:
            check(time.monotonic() < deadline, "conversion timeout")
            panel.root.update()
            time.sleep(.01)
        panel.root.update()

    with (patch.object(tables, "sys", SimpleNamespace(executable=str(python))),
          patch.object(explorer, "_folder", side_effect=folders.__getitem__),
          patch("skyfall.interruption.input_reader", return_value=lambda: (100, focus)),
          patch("tkinter.filedialog.askopenfilename", side_effect=AssertionError("unexpected picker")),
          closing(Session(config, run)) as session,
          patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")),
          closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        panel.root.update()
        for request, folder, filename, data, output in (
                ("Convert the latest PDF in Downloads to Excel", "downloads", "Sample.pdf",
                 table_lab.fixture(), "Sample-table.xlsx"),
                ("Change the pie chart in my latest PowerPoint in Documents to bars", "documents",
                 "Sample.pptx", chart_lab.fixture(), "Sample-bars.pptx")):
            source, target = folders[folder] / filename, folders[folder] / output
            source.write_bytes(data)
            panel.text.set(request)
            check(panel.navigation_action() == "Preview copy", "conversion classification")
            with patch.object(panel.root, "focus_get", return_value=panel.entry):
                panel.enter(None)
            dialog = panel.charts
            check(dialog is not None, "no preview")
            pump()
            check(dialog.review and dialog.review.path == source and not target.exists()
                  and dialog.save.cget("state") == "disabled", dialog.status.cget("text"))
            check(dialog.preview.cget("bg") == theme.SURFACE, "light preview")
            if dialog.table:
                check(dialog.review.rows == table_lab.ROWS, "wrong cells")
            else:
                check(dialog.review.rows[0] == ("East", "13"), "wrong chart")
            focus = int(dialog.win.wm_frame(), 0)
            dialog.consent.invoke()
            dialog.save.invoke()
            pump()
            check(target.is_file() and source.read_bytes() == data, dialog.status.cget("text"))
            with ZipFile(target) as archive:
                if dialog.table:
                    check(b"Blue pen" in archive.read("xl/worksheets/sheet1.xml"), "missing data")
                else:
                    check(b"barChart" in archive.read("ppt/charts/chart1.xml"), "missing bars")
            dialog.close()
            panel.root.update()
            focus = 42
        check("Sample" not in str(run.events), "filename in audit")
    run.finish(False)
    return dict(workbook=True, bars=True, originals_unchanged=True, model_calls=0)
