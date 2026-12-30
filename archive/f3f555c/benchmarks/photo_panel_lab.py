"""Check the Photos panel on a fresh lab folder. No global Windows input or screen capture."""

from contextlib import ExitStack, nullcontext
import ctypes
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.linux_lab import check, owned_server, private_x11
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session


def wait(dialog, until=None):
    end = time.monotonic() + 10
    while True:
        dialog.win.update()
        if (until() if until else not dialog.busy):
            return
        check(time.monotonic() < end, "dialog timeout")
        time.sleep(.01)


def exercise(panel, directory, server):
    folder = directory / "sample"
    folder.mkdir()
    before = {f"DSC_{idx}.jpg": bytes([idx]) * 10 for idx in range(3)}
    for name, data in before.items():
        (folder/name).write_bytes(data)

    def files():
        return {path.name: path.read_bytes() for path in folder.iterdir()}

    panel.photo_button.invoke()
    dialog = panel.photos
    check(dialog and panel.busy, "dialog unavailable")
    if os.name == "nt":
        dialog.win.geometry("+-8000+20")
    dialog.win.update()
    check(dialog.win.winfo_width() <= 1000 and dialog.win.winfo_height() <= 700, "window size")
    with patch("tkinter.filedialog.askdirectory", return_value=str(folder)):
        dialog.pick.invoke()
    dialog.preview_button.invoke()
    wait(dialog)
    check(dialog.review and str(dialog.apply["state"]) == "disabled", "unapproved preview")
    check("DSC_0.jpg" in dialog.listing.get("1.0", "end"), "missing names")
    task = dialog.text.get()
    dialog.consent.invoke()
    dialog.text.set("rename the photos")
    dialog.apply.invoke()
    check(not dialog.review and not dialog.accept.get() and files() == before, "changed text")
    dialog.text.set(task)
    dialog.preview_button.invoke()
    wait(dialog)
    dialog.consent.invoke()
    receipt = folder.parent/dialog.review.receipt
    with ExitStack() as stack:
        if os.name == "nt":
            # Keep the real user's desktop out of this offscreen dialog wiring test.
            frame = int(dialog.win.wm_frame(), 0)
            ancestor = ctypes.windll.user32.GetAncestor
            ancestor.argtypes, ancestor.restype = (ctypes.c_void_p, ctypes.c_uint), ctypes.c_void_p
            check(frame == ancestor(dialog.win.winfo_id(), 2), "Tk frame mismatch")
            stack.enter_context(patch("skyfall.photo_dialog.input_boundary", return_value=(12, frame)))
            stack.enter_context(patch("skyfall.interruption.input_reader", return_value=lambda: (12, frame)))
        else:
            dialog.win.focus_force()
            dialog.win.update()
        dialog.apply.invoke()
        wait(dialog, lambda: dialog.session.completed >= 1 or not dialog.busy)
        check(dialog.busy and receipt.is_file(), "first move blocked")
        if os.name == "nt":
            dialog.win.event_generate("<Escape>")
        else:
            from Xlib import X
            from Xlib.ext import xtest
            xvfb, display, _ = server
            owned_server(display, xvfb)
            xtest.fake_input(display, X.MotionNotify, x=58, y=61)
            display.sync()
        wait(dialog)
        check(dialog.session.completed == 1 and (folder/"lake-01.jpg").is_file(), "input failed to stop")
        check(not dialog.review and not dialog.accept.get(), "stop must revoke approval")
        with patch("tkinter.filedialog.askopenfilename", return_value=str(receipt)):
            dialog.restore.invoke()
        wait(dialog)
        check(dialog.review and dialog.review.undo and len(dialog.review.moves) == 1, "partial undo preview")
        dialog.consent.invoke()
        dialog.apply.invoke()
        wait(dialog)
        check(files() == before, "partial restore")
        dialog.preview_button.invoke()
        wait(dialog)
        dialog.consent.invoke()
        dialog.apply.invoke()
        wait(dialog)
        check(files() == {f"lake-0{i+1}.jpg": data for i, data in enumerate(before.values())}, "all names")
        check("Verified 3" in dialog.status["text"], "verification missing")
    print("Dialog size", dialog.win.winfo_width(), dialog.win.winfo_height(), "input stop, restore and rename passed")
    dialog.close()
    check(panel.photos is None and not panel.busy, "panel remained locked")


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab/* branch.")
    run = Run()
    app = Session(load_config(Path("config.yaml")), run)
    with TemporaryDirectory() as folder, (nullcontext() if os.name == "nt" else private_x11()) as server:
        root = tk.Tk()
        if os.name == "nt":
            root.geometry("+-8000+20")
        panel = Panel(root, app)
        try:
            root.update()
            exercise(panel, Path(folder).absolute(), server)
            check("DSC_" not in str(run.events) and "lake" not in str(run.events)
                  and folder not in str(run.events), "name or path in log")
        finally:
            if panel.photos and panel.photos.busy:
                panel.photos.cancel()
                wait(panel.photos)
            panel.close()
            app.close()


if __name__ == "__main__":
    main()
