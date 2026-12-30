"""Exercise local guide navigation without opening a browser or connecting to an app."""
from contextlib import nullcontext
import os
import tkinter as tk

from benchmarks.linux_lab import check, private_x11
from skyfall.app_guide import GuideDialog, PCB_MENUS, SCHEMATIC_MENUS
from skyfall.audit import branch


def exercise():
    root = tk.Tk()
    try:
        if os.name == "nt":
            root.geometry("+-8000+10")
        root.update()
        guide = GuideDialog(root, "KiCad")
        win = guide.win
        if os.name == "nt":
            win.geometry("+-8000+10")
        win.update()
        view = guide.viewport
        def labels(widget):
            if isinstance(widget, tk.Label):
                yield widget
            for child in widget.winfo_children():
                yield from labels(child)
        def items():
            return {label["text"]:label for label in labels(view)}
        all_rows = items()
        for title, path, key, _ in PCB_MENUS:
            for value in (title, path, key or path):
                check(value in all_rows, "missing entry "+title)
                label = all_rows[value]
                check(label.winfo_width() >= label.winfo_reqwidth(), "clipped "+title)
        check(view.yview()[0] == 0 and view.yview()[1] < 1, "initial viewport")
        if os.name == "nt":
            view.event_generate("<MouseWheel>", delta=-120)
        else:
            view.event_generate("<Button-5>")
        win.update()
        check(view.yview()[0] > 0, "wheel")
        view.yview_moveto(1)
        win.update()
        last = all_rows[PCB_MENUS[-1][0]]
        y = last.winfo_rooty()-view.winfo_rooty()
        check(0 <= y and y+last.winfo_height() <= view.winfo_height(), "last entry")
        guide.query.set("Eeschema")
        win.update()
        schematic = items()
        check(view.yview()[0] == 0 and "Zone Manager" not in schematic, "editor switch")
        for title, path, key, _ in SCHEMATIC_MENUS:
            for value in (title, path, key or path):
                label = schematic[value]
                check(label.winfo_width() >= label.winfo_reqwidth(), "clipped "+title)
        view.yview_moveto(1)
        win.update()
        last = schematic[SCHEMATIC_MENUS[-1][0]]
        y = last.winfo_rooty()-view.winfo_rooty()
        check(0 <= y and y+last.winfo_height() <= view.winfo_height(), "last schematic entry")
        guide.query.set("KiCad DRC")
        win.update()
        check(view.yview()[0] == 0 and "Design Rules Checker" in items() and "Zone Manager" not in items(), "filter")
        if os.name == "nt":
            from skyfall.voice import guide_vocabulary
            from skyfall.app_guide import lookup, question
            phrases = guide_vocabulary()
            for query, command in (("File Explorer Preview", "Preview pane"), ("FL Studio Mixer", "Mixer"),
                                   ("KiCad DRC", "Design Rules Checker"), ("KiCad ERC", "Electrical Rules Checker")):
                guide.query.set(query)
                win.update()
                hint, = (text for text in items() if text.startswith("In Ask → Voice"))
                words = hint.split("“")[1].split("?")[0].lower()
                check(lookup(None, question(phrases[words]))[1] == command, "wrong spoken example")
            print("Verified Windows speech hints against the filtered guide.")
        print("Verified PCB and schematic command rows, menu paths, wheel scrolling, final entry and filter reset.")
    finally:
        root.destroy()


def main():
    check(branch().startswith("lab/"), "lab only")
    with nullcontext() if os.name == "nt" else private_x11():
        exercise()


if __name__ == "__main__":
    main()
