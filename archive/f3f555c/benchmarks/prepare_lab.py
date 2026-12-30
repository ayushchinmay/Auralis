"""Check the Prepare AI button without applying a command, choosing a folder or saving a file."""

import argparse
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.letter_lab import TASK
from benchmarks.linux_lab import check, private_x11
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import Ollama, probe_lock
from skyfall.panel import Panel
from skyfall.router import elapsed
from skyfall.session import Session


def wait(root, condition, seconds=15):
    limit = time.monotonic() + seconds
    while True:
        root.update()
        if condition():
            return
        check(time.monotonic() < limit, "preparation timeout")
        time.sleep(.01)


def inventory_test(panel):
    entered, release = Event(), Event()

    def slow(endpoint):
        check(endpoint == "tags", "unexpected request")
        entered.set()
        check(release.wait(15), "inventory blocked")
        return {panel.session.config["roles"]["reflex_router"]["candidates"][0]: {}}

    with patch.object(Ollama, "models", side_effect=slow):
        try:
            panel.start_inventory()
            wait(panel.root, entered.is_set)
            panel.quick("next tab")
            wait(panel.root, lambda: not panel.busy)
            check(panel.plan and panel.plan["target"] == 2, "inventory stalled preview")
            panel.cancel()
        finally:
            release.set()
        wait(panel.root, lambda: panel.inventory_note)
        check("1 router match." in panel.inventory_note and not panel.ai.get(), "inventory state")
        check(panel.session.backend.read().active == 1, "unexpected dispatch")


def stop_test(panel, hold, entered):
    panel.prepare_button.invoke()
    wait(panel.root, entered.is_set)
    handle = panel.preparing
    panel.cancel()
    check(handle.signal.cancelled.is_set(), "Escape did not cancel")
    hold.set()
    wait(panel.root, lambda: not panel.preparing and not panel.session.models.busy)
    check(not panel.session.router and not panel.session.release_at, "late result accepted")
    hold.clear()
    entered.clear()


def waiting_draft(panel, dialog, hold, entered, calls):
    """Stop a draft inside the manual preparation wait before sending user text."""
    handle = panel.preparing
    waiting = Event()
    original = handle.done.wait

    def track(timeout=None):
        waiting.set()
        return original(timeout)

    with patch.object(handle.done, "wait", track):
        dialog.generate.invoke()
        wait(panel.root, lambda: waiting.is_set() or not dialog.busy)
        check(waiting.is_set() and dialog.busy and calls == ["probe"], "draft did not wait")
        dialog.cancel()
        wait(panel.root, lambda: not dialog.busy)
        check(handle.signal.cancelled.is_set() and not handle.done.is_set(), "blocked on load")
    hold.set()
    wait(panel.root, lambda: not panel.preparing and not panel.session.models.busy)
    check(not dialog.text() and calls == ["probe", "release", "empty"], "late draft or missing release")
    hold.clear()
    entered.clear()
    calls.clear()
    dialog.prepare_button.invoke()
    wait(panel.root, entered.is_set)
    check(not panel.ai.get() and dialog.task.get() == TASK, "lost request or changed consent")
    dialog.generate.invoke()
    check(dialog.busy and calls == ["probe"], "unexpected work before admission")


def exercise(panel, ai, hold, entered, calls):
    root, session = panel.root, panel.session
    if not ai:
        inventory_test(panel)
        stop_test(panel, hold, entered)
        check(calls == ["probe", "release", "empty"], "incomplete cancelled release")
        calls.clear()
    begin = time.perf_counter_ns()
    panel.prepare_button.invoke()
    check(panel.preparing and not panel.ai.get(), "unexpected AI activation")
    if not ai:
        wait(root, entered.is_set)
    start = time.perf_counter_ns()
    panel.quick("next tab")
    wait(root, lambda: not panel.busy)
    direct_ms = elapsed(start)
    check(session.models.busy and panel.plan and panel.plan["target"] == 2, "blocked direct preview")
    check(session.backend.read().active == 1 and not panel.ai.get(), "unexpected action")
    panel.reset()
    panel.document_button.invoke()
    dialog = panel.documents
    if os.name == "nt":
        dialog.win.geometry("+-8000+20")
    dialog.task.set(TASK)
    root.update()
    check(dialog.prepare_button["text"].startswith("Loading") and not dialog.busy, "loading state")
    if ai:
        wait(root, lambda: not panel.preparing and not session.models.busy, 60)
        ready_ms = elapsed(begin)
        check(session.release_at and dialog.prepare_button["text"].startswith("Release"), "not ready")
        check(not dialog.text() and dialog.task.get() == TASK and calls == ["probe", "probe"], "unexpected work")
        start = time.perf_counter_ns()
        dialog.generate.invoke()
    else:
        waiting_draft(panel, dialog, hold, entered, calls)
        ready_ms = None
        start = time.perf_counter_ns()
        hold.set()
    wait(root, lambda: not dialog.busy, 60)
    draft_ms = elapsed(start)
    text = dialog.text().lower()
    check(all(word in text for word in ("alex", "friday", "3 pm", "demo")), "incomplete draft")
    check(not dialog.accept.get() and not dialog.review and not panel.ai.get(), "unexpected approval")
    check(calls == ["probe", "probe", "draft"], "unexpected inference")
    wait(root, lambda: session.release_at is None and panel.release_job is None)
    idle_ms = elapsed(start) - draft_ms
    check(dialog.prepare_button["text"] == "Prepare AI" and not session.router, "missing release")
    check(calls[-2:] == ["release", "empty"] and not session.models.failed.is_set(), "failed eviction")
    check(dialog.text().lower() == text, "draft lost")
    flow = calls.copy()
    if not ai:
        dialog.prepare_button.invoke()
        wait(root, lambda: not panel.preparing and not session.models.busy)
        dialog.prepare_button.invoke()
        wait(root, lambda: panel.release_job is None)
        check(not session.router and calls[len(flow):] == ["probe", "probe", "release", "empty"],
              "manual release failed")
    return dict(ai=ai, ready_ms=ready_ms, direct_ms=direct_ms, draft_ms=draft_ms,
                idle_ms=round(idle_ms, 3), calls=flow, preview_only=True, verified=True)


def early_preview(panel, overlap, calls, *, manual=False):
    """Submit during preparation. Only the in-memory practice tabs are connected."""
    session, root = panel.session, panel.root
    check(not panel.ai.get() and not session.pid and not session.router, "unexpected initial target")
    begin = time.perf_counter_ns()
    if manual:
        panel.prepare_button.invoke()
        check(panel.preparing and not panel.ai.get(), "manual preparation enabled AI")
    panel.checkbox.invoke()
    check(panel.ai.get() and bool(panel.preparing) == overlap, "opt-in state")
    start = time.perf_counter_ns()
    panel.quick("next tab")
    wait(root, lambda: not panel.busy)
    direct_ms = elapsed(start)
    check(panel.plan and panel.plan["target"] == 2 and session.backend.read().active == 1, "direct preview")
    panel.reset()
    # Give both modes the same amount of simulated typing time.
    panel.text.set("Switch to the tab immediately after this one")
    wait(root, lambda: elapsed(begin) >= 3000)
    check(all(item == "probe" for item in calls), "unexpected work before submission")
    during_load = session.models.busy
    start = time.perf_counter_ns()
    panel.preview()
    wait(root, lambda: not panel.busy, 60)
    preview_ms = elapsed(start)
    total_ms = elapsed(begin)
    check(panel.plan and panel.plan["target"] == 2 and session.backend.read().active == 1,
          "missing suggestion or unexpected selection")
    check(calls == ["probe", "probe", "route"], "expected exactly one load and one task")
    panel.checkbox.invoke()
    wait(root, lambda: not panel.busy and not session.models.busy and not session.router)
    check(calls[-2:] == ["release", "empty"] and not session.models.failed.is_set(), "release failed")
    return dict(overlap=overlap, manual=manual, during_load=during_load,
                direct_ms=direct_ms, preview_ms=preview_ms, total_ms=total_ms,
                calls=calls, preview_only=True)


def after_idle(panel, overlap, calls):
    """Use a real idle eviction and a three-second edit interval on practice tabs."""
    root, session = panel.root, panel.session
    panel.checkbox.invoke()
    wait(root, lambda: not panel.preparing and not session.models.busy, 60)
    check(session.router and panel.ai.get() and not session.pid, "no prepared practice session")
    wait(root, lambda: session.release_at is None and panel.release_job is None)
    check(not session.router and calls == ["probe", "probe", "release", "empty"], "idle eviction")
    with probe_lock(session.run.directory.parent):
        pass
    calls.clear()
    panel.text.set("next tab")
    panel.entry.delete(0, "end")
    root.update()
    check(not panel.preparing, "programmatic update or deletion restarted AI")
    check(panel.resume_on_insert == overlap, "idle state not armed")
    check(not overlap or panel.entry.cget("validate") == "key", "validation disabled")
    begin = time.perf_counter_ns()
    panel.entry.insert(0, "Switch to the tab ")
    check(bool(panel.preparing or session.router) == overlap, "wrong opt-in state")
    wait(root, lambda: elapsed(begin) >= 1500)
    panel.entry.insert("end", "immediately after this one")
    wait(root, lambda: elapsed(begin) >= 3000)
    check(all(item == "probe" for item in calls), "premature inference")
    start = time.perf_counter_ns()
    panel.preview()
    wait(root, lambda: not panel.busy, 60)
    preview_ms, total_ms = elapsed(start), elapsed(begin)
    check(panel.plan and panel.plan["target"] == 2 and session.backend.read().active == 1, "practice preview")
    check(calls == ["probe", "probe", "route"], "extra model activity")
    panel.checkbox.invoke()
    wait(root, lambda: not panel.busy and not session.models.busy and not session.router)
    check(calls[-2:] == ["release", "empty"] and not session.models.failed.is_set(), "final release")
    return dict(overlap=overlap, preview_ms=preview_ms, total_ms=total_ms, calls=calls, preview_only=True)


def paste_during_release(panel, calls):
    """Hold a simulated eviction open across a single paste. No desktop actions."""
    root, session = panel.root, panel.session
    entered, resume = Event(), Event()
    release = session.release_model

    def delayed():
        entered.set()
        check(resume.wait(8), "missing release signal")
        release()

    panel.entry.delete(0, "end")
    panel.checkbox.invoke()
    wait(root, lambda: not panel.preparing and not session.models.busy)
    check(session.router and panel.ai.get() and not session.pid, "practice preparation")
    with patch.object(session, "release_model", delayed):
        try:
            wait(root, entered.is_set)
            panel.entry.insert(0, "Switch to the tab immediately after this one")
            root.update()
            check(panel.prepare_after_release is panel.release_job and panel.release_job is not None and
                  not panel.preparing and calls == ["probe", "probe"], "overlapping load")
        finally:
            resume.set()
        wait(root, lambda: panel.release_job is None and not panel.preparing and not session.models.busy)
    check(calls == ["probe", "probe", "release", "empty", "probe", "probe"], "missing or repeated load")
    panel.preview()
    wait(root, lambda: not panel.busy)
    check(panel.plan and panel.plan["target"] == 2 and session.backend.read().active == 1, "practice preview")
    panel.checkbox.invoke()
    wait(root, lambda: not panel.busy and not session.models.busy and not session.router)
    check(calls[6:] == ["route", "release", "empty"], "unexpected model activity")
    return dict(calls=calls, preview_only=True, paste_during_release=True)


def presets(home):
    from skyfall.preferences import SettingsDialog
    path = home / "config.local.yaml"
    check(not path.exists(), "blank settings required")
    root = tk.Tk()
    try:
        config = load_config(Path("config.yaml"))
        dialog = SettingsDialog(root, config, path)
        dialog.select("Limits & safety")
        root.update()
        def buttons(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Button):
                    yield child
                yield from buttons(child)
        ttl = dialog.fields["reflex_router", "keep_alive"]
        for text, value in (("10s · Save VRAM", "10s"), ("30s · Default", "30s"),
                            ("3m · Faster follow-ups", "180s")):
            button, = [w for w in buttons(dialog.pages["Limits & safety"]) if w.cget("text") == text]
            check(button.winfo_ismapped() and button.winfo_width() >= button.winfo_reqwidth(), "clipped preset")
            button.invoke()
            check(ttl.get() == value and not path.exists(), "unexpected draft")
        dialog.save_button.invoke()
        saved = load_config(path)
        check(saved["roles"]["reflex_router"]["keep_alive"] == "180s", "preset did not persist")
        saved["roles"]["reflex_router"]["keep_alive"] = "30s"
        check(saved == config, "unrelated setting changed")
        return dict(presets=3, persisted=True)
    finally:
        root.destroy()


def follow_up():
    """Exercise a real idle gap without attaching to an app or submitting desktop input."""
    from skyfall.config import validate_config
    from skyfall.menu_intent import Purpose, resolve
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    run, config = Run(), load_config(Path("config.yaml"))
    config["roles"]["reflex_router"]["keep_alive"] = "180s"
    config["overlay"]["task_badge"] = False
    config["ollama"]["auto_pull"] = False
    validate_config(config)
    calls = []
    original = Ollama.call

    def observe(client, endpoint, body=None):
        result = original(client, endpoint, body)
        if endpoint == "generate":
            calls.append(body["keep_alive"])
        elif endpoint == "ps" and calls and calls[-1] == 0 and not result["models"]:
            calls.append("empty")
        return result

    with patch.object(Ollama, "call", observe), closing(Session(config, run)) as session:
        def ask(phrase, expected):
            start = time.perf_counter_ns()
            check(expected in resolve(session, Purpose(phrase, True), lambda: None), "wrong label")
            return elapsed(start)

        first = ask("wrap long lines", "word wrap")
        router = session.router
        check(router.row["vram_spill"] is False, "unexpected spill")
        time.sleep(65)
        second = ask("adjusting line spacing in the editor", "line spacing")
        check(session.router is router, "router replaced")
    check(calls == ["180s", "180s", "180s", "180s", 0, "empty"], str(calls))
    run.finish(False)
    print(json.dumps(dict(first_ms=first, follow_up_ms=second, idle_s=65, model=router.row["selected_model"],
                          vram_spill=router.row["vram_spill"], released=True)))


def main(ai=False, mode=None):
    if mode == "follow-up":
        check(ai, "use --ai for the live idle gap")
        return follow_up()
    if ai and mode == "idle-paste":
        raise SystemExit("The delayed release test requires the fixture model.")
    if not branch().startswith("lab/") or (ai and os.name != "nt"):
        raise SystemExit("Requires a lab branch. Live local AI here is Windows only.")
    run, config = Run(), load_config(Path("config.yaml"))
    if mode:
        config["ollama"]["prepare_on_enable"] = mode not in ("baseline", "manual")
        config["ollama"]["prepare_after_idle"] = mode in ("idle-overlap", "idle-paste")
    config["roles"]["reflex_router"]["keep_alive"] = "5s"
    hold, entered, calls = Event(), Event(), []
    if not ai:
        from tests.test_router import ViewerClient
        fake = ViewerClient(config)
    cls = Ollama if ai else type(fake)
    original = cls.call

    def call(client, endpoint, body=None):
        result = original(client, endpoint, body)
        if endpoint == "generate":
            if body["keep_alive"] == 0:
                calls.append("release")
            elif "target" in body["format"]["properties"]:
                calls.append("route")
            elif "text" in body["format"]["properties"]:
                calls.append("draft")
                if not ai:
                    result["response"] = json.dumps({"text": "Hi Alex,\nPlease join Friday's demo at 3 PM."})
            else:
                calls.append("probe")
                if not ai:
                    entered.set()
                    check(hold.wait(15), "missing test signal")
        elif endpoint == "ps" and calls and calls[-1] == "release" and not result["models"]:
            calls.append("empty")
        return result

    with (nullcontext() if os.name == "nt" else private_x11(),
          nullcontext() if ai else patch("skyfall.session.panel_client", return_value=nullcontext(fake)),
          patch.object(cls, "call", call), closing(Session(config, run)) as session):
        root = tk.Tk()
        if os.name == "nt":
            root.geometry("+-8000+20")
        panel = Panel(root, session)
        try:
            root.update()
            if mode:
                hold.set()
                if mode == "idle-paste":
                    result = paste_during_release(panel, calls)
                elif mode.startswith("idle-"):
                    result = after_idle(panel, mode == "idle-overlap", calls)
                else:
                    result = early_preview(panel, mode in ("overlap", "manual"), calls, manual=mode == "manual")
            else:
                result = exercise(panel, ai, hold, entered, calls)
            check(not any(v in str(run.events) for v in ("Alex", "Friday")), "private log")
        finally:
            hold.set()
            with patch("tkinter.messagebox.askyesno", return_value=True):
                panel.close()
    with probe_lock(run.directory.parent):
        pass
    run.finish(False)
    result["probes"] = [e for e in run.events if e["event"] == "probe"]
    print(run.directory.name, flush=True)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true")
    parser.add_argument("--typing", choices=("baseline", "manual", "overlap", "idle-baseline", "idle-overlap", "idle-paste", "follow-up"))
    args = parser.parse_args()
    main(args.ai, args.typing)
