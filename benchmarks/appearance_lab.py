"""Compare the published appearance request only on a fresh private X11 desktop and bus."""
import json
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep

from benchmarks.chart_lab import reference
from benchmarks.linux_lab import check, private_x11
from skyfall.appearance import KEY, SCHEMA, TASK
from skyfall.audit import Run, branch


def observe():
    result = subprocess.check_output(["/usr/bin/gsettings", "get", SCHEMA, KEY], timeout=3)
    check(result.strip() in (b"'default'", b"'prefer-light'", b"'prefer-dark'"), "unknown scheme")
    return result.strip() == b"'prefer-dark'"


def override():
    return subprocess.check_output(["/usr/bin/dconf", "read", "/org/gnome/desktop/interface/color-scheme"],
                                   timeout=3).strip()


def main():
    import tkinter as tk
    from skyfall.config import load_config
    from skyfall.panel import Panel
    from skyfall.session import Session
    check(branch().startswith("lab/"), "lab only")
    if os.name == "nt":
        from unittest.mock import patch
        from skyfall.appearance import AppearanceDialog
        root = tk.Tk()
        root.geometry("+-8000+10")
        root.update()
        try:
            with patch.object(Panel, "open_colors") as launch:
                for mode in ("light", "dark"):
                    dialog = AppearanceDialog(root, mode, on_colors=launch)
                    dialog.win.geometry("+-8000+10")
                    root.update()
                    check(dialog.change is None and dialog.action["text"] == "Open Colors"
                          and mode.title() in dialog.note["text"], "unexpected Windows preview")
                    launch.assert_not_called()
                    dialog.action.invoke()
                    launch.assert_called_once_with(dialog)
                    dialog.win.destroy()
                    launch.reset_mock()
                print("Verified both guidance dialogs with Windows Settings launch mocked.")
        finally:
            root.destroy()
        return
    task, refs = reference(Path("everyday.json").read_bytes(), "dark-mode", TASK)
    with private_x11() as (_, dpy, _):
        os.environ.update(XDG_CURRENT_DESKTOP="GNOME", GSETTINGS_BACKEND="dconf")
        check(not override() and not observe(), "unexpected initial state")
        session = Session(load_config(Path("config.yaml")), Run())
        session.config["ollama"]["panel_inventory"] = False
        panel = Panel(tk.Tk(), session)
        panel.ask_mode.set(True)
        panel.root.update()
        rows = []

        def review(before=b""):
            panel.text.set(task)
            dialog = panel.preview_request()
            panel.root.update()
            dialog.win.focus_force()
            panel.root.update()
            check(dialog.change and dialog.change.phase == "preview" and override() == before, "preview mutated")
            return dialog

        # No approved write should survive an intervening X11 input.
        from Xlib import X
        from Xlib.ext import xtest
        from unittest.mock import patch
        dialog = review()
        original = dialog.change.commit
        def cancel(guard, **kwargs):
            cancel.guard = guard
            xtest.fake_input(dpy, X.MotionNotify, x=30, y=40)
            dpy.sync()
            return original(guard, **kwargs)
        with patch.object(dialog.change, "commit", side_effect=cancel):
            dialog.action.invoke()
        check(cancel.guard.cancelled and dialog.change.phase == "preview" and not override()
              and not observe(), "input ignored")
        dialog.win.destroy()

        def outside(value):
            subprocess.run(["/usr/bin/gsettings", "set", SCHEMA, KEY, value], timeout=3, check=True)
            check(override() == repr(value).encode(), "external change failed")

        dialog = review()
        outside("default")
        dialog.action.invoke()
        check(dialog.change.phase == "stale" and override() == b"'default'", "explicit default lost")
        dialog.win.destroy()
        dialog = review(b"'default'")
        dialog.action.invoke()
        check(dialog.change.phase == "applied" and observe(), "setup failed")
        dialog.action.invoke()
        check(dialog.change.phase == "restored" and override() == b"'default'", "explicit undo failed")
        dialog.win.destroy()
        dialog = review(b"'default'")
        dialog.action.invoke()
        check(dialog.change.phase == "applied" and observe(), "second setup failed")
        outside("prefer-light")
        dialog.action.invoke()
        check(dialog.change.phase == "stale" and override() == b"'prefer-light'", "outside change lost")
        dialog.win.destroy()
        subprocess.run(["/usr/bin/gsettings", "reset", SCHEMA, KEY], timeout=3, check=True)
        for _ in range(10):
            panel.root.update()
            check(not observe() and not override(), "unexpected start")
            start = monotonic()
            dialog = review()
            preview = monotonic()
            dialog.action.invoke()
            saved = monotonic()
            check(dialog.change.phase == "applied", "apply failed")
            sleep(max(0, start+.250-monotonic()))
            poll = monotonic()
            check(observe() and override() == b"'prefer-dark'", "observer")
            seen = monotonic()
            dialog.action.invoke()
            check(dialog.change.phase == "restored" and not override() and not observe(), "undo failed")
            rows.append([round((t-start)*1000, 3) for t in (preview, saved, poll, seen)])
            dialog.win.destroy()
        check(not session.router and not session.pending, "unexpected dispatch")
        panel.close()
        session.close()
        print(json.dumps(dict(reference=refs, input_stopped=True, stale_stopped=True,
                              explicit_restored=True, restored=len(rows), runs=rows)))


if __name__ == "__main__":
    main()
