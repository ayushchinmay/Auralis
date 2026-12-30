"""Check HTML approval in the offscreen Windows panel or on private X11. No host browser."""

import argparse
from contextlib import closing, ExitStack, nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.linux_lab import check, private_x11
from benchmarks.page_lab import Readback, TASK
from benchmarks.photo_panel_lab import wait
from skyfall import pages
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.router import elapsed
from skyfall.session import Session


def exercise(panel, folder, ai, run):
    panel.document_button.invoke()
    dialog = panel.documents
    if os.name == "nt":
        dialog.win.geometry("+-8000+20")
    dialog.win.update()
    check(not dialog.page.get() and not dialog.browser.get(), "opt-in defaults")
    dialog.page_box.invoke()
    with patch("tkinter.filedialog.askdirectory", return_value=str(folder)):
        dialog.pick.invoke()
    check(dialog.target() == "Draft.html" and not dialog.writer.get(), "wrong initial suffix")
    target = folder / "fish.html"
    start = time.perf_counter_ns()
    if ai:
        dialog.task.set(TASK)
        dialog.generate.invoke()
        limit = time.monotonic() + 60
        while dialog.busy:
            dialog.win.update()
            check(time.monotonic() < limit, "model timeout")
            time.sleep(.01)
    else:
        dialog.name.set("fish")
        dialog.body.insert("1.0", "Fish facts\nTest & review\n<literal>\nA < B")
    wait(dialog)
    draft_ms = elapsed(start)
    lines = dialog.text().splitlines()
    check(dialog.target() == target.name and lines[0] == "Fish facts" and len(lines) == 4, "bad outline")
    check(dialog.reader.winfo_ismapped() and not dialog.browser.get(), "browser unexpectedly enabled")
    check(dialog.win.winfo_height() <= 720, "clipped window")

    def accept():
        dialog.inspect.invoke()
        wait(dialog)
        check(dialog.review and not dialog.accept.get() and dialog.save["state"] == "disabled"
              and not list(folder.iterdir()), "unreviewed write")
        dialog.accept_box.invoke()
        check(dialog.save["state"] == "normal", "review unavailable")

    def revoked():
        dialog.save.invoke()
        wait(dialog)
        check(not dialog.review and not dialog.accept.get() and not list(folder.iterdir()), "approval retained")

    accept()
    dialog.reader.invoke()
    revoked()
    accept()
    dialog.page_box.invoke()
    revoked()
    check(not dialog.browser.get() and dialog.target() == "fish.docx", "browser permission survived")
    dialog.page_box.invoke()
    accept()
    dialog.body.insert("end", "!")
    wait(dialog)
    revoked()
    dialog.body.delete("end-2c")
    wait(dialog)
    check(dialog.text().splitlines() == lines, "content lost")
    accept()
    with ExitStack() as stack:
        if os.name == "nt":
            frame = int(dialog.win.wm_frame(), 0)
            stack.enter_context(patch("skyfall.document_dialog.input_boundary", return_value=(10, frame)))
            stack.enter_context(patch("skyfall.interruption.input_reader", return_value=lambda: (10, frame)))
        else:
            dialog.win.focus_force()
            dialog.win.update()
        stack.enter_context(patch("skyfall.documents.subprocess.Popen", side_effect=AssertionError("launch")))
        dialog.save.invoke()
        wait(dialog)
    source = target.read_bytes()
    check(dialog.store.verified and not dialog.store.process and dialog.saved == dialog.text(), "save")
    Readback.verify(source.decode(), lines)
    check(source == pages.render(dialog.saved), "render changed")
    if ai:
        with (run.directory / "sample.html").open("xb") as out:
            out.write(source)
    dialog.inspect.invoke()
    wait(dialog)
    check(not dialog.review and target.read_bytes() == source and "already in use" in dialog.status["text"],
          "collision")
    dialog.close()
    return dict(ai=ai, draft_ms=draft_ms, items=len(lines)-1, exact=True, launched=False, collision=True,
                revocations=3, digest=sha256(source).hexdigest())


def main(ai=False):
    if not branch().startswith("lab/") or (ai and os.name != "nt"):
        raise SystemExit("Use a lab branch. Live model test here is Windows only.")
    run = Run()
    with (TemporaryDirectory() as temp, (nullcontext() if os.name == "nt" else private_x11()),
          closing(Session(load_config(Path("config.yaml")), run)) as session):
        folder = Path(temp).absolute() / "Private"
        folder.mkdir()
        root = tk.Tk()
        if os.name == "nt":
            root.geometry("+-8000+20")
        panel = Panel(root, session)
        try:
            root.update()
            result = exercise(panel, folder, ai, run)
            check(not any(k in str(run.events) for k in ("Fish facts", "fish.html", str(folder))), "private log")
        finally:
            with patch("tkinter.messagebox.askyesno", return_value=True):
                panel.close()
    run.finish(False)
    result["probes"] = [e for e in run.events if e["event"] == "probe"]
    print(run.directory.name, flush=True)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true")
    main(parser.parse_args().ai)
