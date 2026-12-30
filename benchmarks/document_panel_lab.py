"""Exercise a single private synthetic document with an offscreen Windows panel or Xvfb."""

from contextlib import closing, ExitStack, nullcontext
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from benchmarks.letter_lab import TASK
from benchmarks.linux_lab import check, private_x11
from benchmarks.photo_panel_lab import wait
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session


def exercise(panel, folder, ai, quick=False):
    panel.document_button.invoke()
    dialog = panel.documents
    if os.name == "nt":
        dialog.win.geometry("+-8000+20")
    dialog.win.update()
    check(dialog.win.winfo_height() <= 700 and not dialog.writer.get(), "initial editor state")
    with patch("tkinter.filedialog.askdirectory", return_value=str(folder)):
        dialog.pick.invoke()
    if quick:
        dialog.page_box.invoke()
        dialog.task.set(TASK)
        check(dialog.quick["state"] == "disabled", "HTML template enabled")
        dialog.page_box.invoke()
        for refused in ("Write a report", "Thank Ada for her API key"):
            dialog.task.set(refused)
            dialog.quick.invoke()
            check(not dialog.text() and not dialog.review and dialog.save["state"] == "disabled"
                  and not list(folder.iterdir()), "unsafe quick draft")
    dialog.task.set(TASK)
    dialog.name.set("Sample")
    target = folder / "Sample.docx"
    start = time.perf_counter_ns()
    if quick:
        dialog.quick.invoke()
        check("Alex" in dialog.text() and "Friday's demo at 3 PM" in dialog.text(), "quick draft")
        check(not panel.session.router and not panel.session.models.busy, "unexpected model")
    elif ai:
        dialog.generate.invoke()
        limit = time.monotonic() + 60
        while dialog.busy:
            dialog.win.update()
            check(time.monotonic() < limit, "model timeout")
            time.sleep(.01)
        text = dialog.text()
        check(all(w in text for w in ("Alex", "Friday", "3", "demo")), "incomplete local draft")
    else:
        dialog.body.insert("1.0", "Welcome to the rehearsal.")
    wait(dialog)
    draft_ms = round((time.perf_counter_ns()-start) / 1e6, 3)
    check(dialog.generate["state"] == dialog.quick["state"] == "disabled", "draft overwrite possible")
    original = dialog.text()
    dialog.quick.invoke()
    check(dialog.text() == original, "quick overwrite")
    dialog.inspect.invoke()
    wait(dialog)
    check(not target.exists() and not dialog.accept.get() and dialog.save["state"] == "disabled", "premature save")
    dialog.accept_box.invoke()
    dialog.body.insert("end", "\nSee you there!")
    dialog.save.invoke()
    wait(dialog)
    check(not target.exists() and not dialog.review and not dialog.accept.get(), "stale consent")
    with patch("tkinter.messagebox.askyesno", return_value=False):
        dialog.close()
        check(panel.documents is dialog and dialog.text().endswith("there!"), "lost edits")
    dialog.inspect.invoke()
    wait(dialog)
    dialog.accept_box.invoke()
    dialog.name.set("New")
    dialog.save.invoke()
    check(not dialog.review and not list(folder.iterdir()), "path change")
    dialog.name.set("Sample")
    dialog.inspect.invoke()
    wait(dialog)
    dialog.accept_box.invoke()
    panel.cancel()
    check(not dialog.review and not dialog.accept.get() and dialog.text(), "cancel")
    dialog.inspect.invoke()
    wait(dialog)
    dialog.accept_box.invoke()
    with ExitStack() as stack:
        if os.name == "nt":
            frame = int(dialog.win.wm_frame(), 0)
            # Use an offscreen focus token instead of taking over the user's active desktop.
            stack.enter_context(patch("skyfall.document_dialog.input_boundary", return_value=(10, frame)))
            stack.enter_context(patch("skyfall.interruption.input_reader", return_value=lambda: (10, frame)))
        else:
            dialog.win.focus_force()
            dialog.win.update()
        dialog.save.invoke()
        wait(dialog)
    check(dialog.store.verified and target.is_file(), "no verified file")
    with ZipFile(target) as z:
        paragraphs = ET.fromstring(z.read("word/document.xml")).findall(".//{*}p")
        lines = ["".join(p.itertext()) for p in paragraphs]
    check("\n".join(lines) == dialog.text() == dialog.saved, "readback")
    dialog.inspect.invoke()
    wait(dialog)
    check(not dialog.review and "already in use" in dialog.status["text"], "collision")
    dialog.close()
    check(not panel.busy and panel.documents is None, "panel remained locked")
    return dict(ai=ai, draft_ms=draft_ms, lines=len(lines), exact=True, collision=True, revocations=3)


def main(ai=False, quick=False):
    if not branch().startswith("lab/") or (ai and os.name != "nt"):
        raise SystemExit("Requires a lab branch. Live local AI here is Windows only.")
    run = Run()
    with (TemporaryDirectory() as parent, (nullcontext() if os.name == "nt" else private_x11()),
          closing(Session(load_config(Path("config.yaml")), run)) as session):
        folder = Path(parent).absolute() / "Private"
        folder.mkdir()
        root = tk.Tk()
        if os.name == "nt":
            root.geometry("+-8000+20")
        panel = Panel(root, session)
        try:
            root.update()
            result = exercise(panel, folder, ai, quick)
            check(not any(v in str(run.events) for v in ("Alex", "Friday", "Sample.docx", str(folder))), "private log")
        finally:
            with patch("tkinter.messagebox.askyesno", return_value=True):
                panel.close()
    run.finish(False)
    result["probes"] = [e for e in run.events if e["event"] == "probe"]
    print(run.directory.name, flush=True)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    import sys
    main(quick=sys.argv[1:] == ["--quick"])
