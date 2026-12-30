"""Offscreen local reminders on a temporary profile. No real OS reminders or application actions."""
from datetime import datetime, timedelta
from hashlib import sha1
import json
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.compare_directions import RESULTS_BLOB
from benchmarks.linux_lab import check
from skyfall.audit import branch
from skyfall.reminders import Reminders

TASK = "Add a reminder 'Call the dentist' for tomorrow at 9 AM."
REPORT = Path(__file__).resolve().parents[1] / "docs" / "reminder-evidence.json"


def reference(raw):
    check(sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == RESULTS_BLOB, "reference")
    data = json.loads(raw)
    check(data["method"]["readback_interval_ms"] == 250, "polling interval")
    refs = {}
    for r in data["results"]:
        key = r["tool"]
        if key in ("freefall", "skydive") and r["scenario_id"] == "reminder":
            check(key not in refs and r["instruction"] == TASK, "task")
            refs[key] = [r["pass"], r["ms"], r["input_mode"]]
    return refs


def score(data):
    check(data["reference"] == {"skydive": [True, 10439, "voice"], "freefall": [False, 180043, "typed"]}
          and data["blob"] == RESULTS_BLOB and data["instruction"] == TASK, "reference")
    rows = data["runs"]
    check(len(rows) == 10, "incomplete")
    for row in rows:
        for key in ("preview_ms", "save_ms", "poll_ms", "verified_ms"):
            check(type(row[key]) in (float, int) and 0 < row[key] < 180000, "bad time")
        check(row["preview_ms"] <= row["save_ms"] <= row["poll_ms"] <= row["verified_ms"]
              and row["poll_ms"] >= 250, "order")
        check(all(row[k] is True for k in ("revoked", "open", "restart", "done", "reopened", "badge")), "state")
    return {k: median(row[k] for row in rows) for k in ("preview_ms", "save_ms", "poll_ms", "verified_ms")}


def trial(root, home):
    from skyfall.maintenance import MARK, profile
    from skyfall.panel import Panel
    from skyfall.session import Session
    from skyfall.reminder_dialog import ReminderDialog
    import tkinter as tk

    base = profile()
    check(base.parent == home and not base.exists(), "unexpected profile")
    data = base / "data"
    data.mkdir(mode=0o700, parents=True)
    (base / ".owner").write_bytes(MARK)
    run = SimpleNamespace(preferences=data / "config.local.yaml")
    session = Session({"ollama": {}, "safety": {"max_batch": 6}}, run)
    panel = Panel(root, session)
    panel.ask_mode.set(True)
    try:
        panel.text.set(TASK)
        dialog = panel.preview_request()
        check(isinstance(dialog, ReminderDialog) and not dialog.win.winfo_ismapped(), "review")
        dialog.text.set("Changed")
        dialog.confirm()
        check(not (data / "reminders").exists(), "unapproved write")
        dialog.win.destroy()
        expected = (datetime.now().date() + timedelta(days=1)).isoformat() + "T09:00"
        start = perf_counter_ns()
        def elapsed():
            return (perf_counter_ns() - start) / 1e6
        panel.text.set(TASK)
        dialog = panel.preview_request()
        root.update_idletasks()
        check(not dialog.win.winfo_ismapped() and dialog.pending and not (data / "reminders").exists(), "dry run")
        row = dict(preview_ms=elapsed(), revoked=True)
        dialog.save.invoke()
        root.update_idletasks()
        row["save_ms"] = elapsed()
        sleep(max(0, (250 - elapsed()) / 1000))
        row["poll_ms"] = elapsed()
        record = json.loads((data / "reminders/0001.json").read_bytes())
        check(record == {"title": "Call the dentist", "due": expected, "done": False}, "stored data")
        check(dialog.rows.size() == 1 and dialog.rows.get(0).startswith("Open")
              and dialog.rows.get(0).endswith("Call the dentist") and "09:00" in dialog.rows.get(0), "UI")
        row.update(open=True, verified_ms=elapsed())
        dialog.win.destroy()
        panel.close()
        session.close()
        root = tk.Tk()
        root.withdraw()
        session = Session({"ollama": {}, "safety": {"max_batch": 6}}, run)
        panel = Panel(root, session)
        dialog = panel.open_reminders()
        check(dialog.rows.size() == 1 and panel.next_due.isoformat(timespec="minutes") == expected, "reload")
        row["restart"] = True
        with patch("datetime.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(expected)
            panel.update_due(panel.open_items)
            check(panel.reminder_button["text"] == "1 due", "due badge")
        row["badge"] = True
        for done in (True, False):
            dialog.rows.selection_set(0)
            dialog.select(None)
            dialog.action.invoke()
            dialog.save.invoke()
            check(Reminders(data).read()[1][0].done is done, "completion")
            row["done" if done else "reopened"] = True
        dialog.win.destroy()
        return row
    finally:
        panel.close()
        session.close()


def main():
    if not branch().startswith("lab/") or os.name != "nt":
        raise SystemExit("Run offscreen on a Windows lab branch.")
    import tkinter as tk
    ref = reference(Path(sys.argv[1]).read_bytes())
    runs = []
    for _ in range(10):
        with TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            root = tk.Tk()
            root.withdraw()
            runs.append(trial(root, Path(folder)))
    data = dict(blob=RESULTS_BLOB, reference=ref, instruction=TASK, runs=runs)
    print(score(data))
    with Path(sys.argv[2]).open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
