"""Exercise a cold start with the actual Windows selector and disposable app profiles."""
from contextlib import ExitStack, closing, nullcontext
import json
import os
from pathlib import Path
import subprocess
import time
import tkinter as tk
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.editor_navigation_lab import check_code
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import launch, named_window
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


def profile_flags(app, home, name, *, hidden_bar=False):
    kicad = app in ("pcbnew", "eeschema")
    profile = home/"blank"
    (profile/"User").mkdir(parents=True)
    (home/"extensions").mkdir()
    (home/"tmp").mkdir(exist_ok=kicad)
    flags = ["--user-data-dir="+str(profile), "--disable-extensions", "--disable-gpu", "--new-window",
             "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
             "--proxy-server=127.0.0.1:1"]
    if kicad:
        flags = []
    elif app == "code":
        settings = {"window.title": name, "window.titleBarStyle": "custom", "window.menuBarVisibility": "visible",
                    "window.newWindowDimensions": "maximized", "window.restoreWindows": "none",
                    "workbench.startupEditor": "none", "telemetry.telemetryLevel": "off",
                    "update.mode": "none", "extensions.autoUpdate": False, "extensions.autoCheckUpdates": False,
                    "workbench.enableExperiments": False, "chat.disableAIFeatures": True}
        if hidden_bar:
            settings["workbench.activityBar.location"] = "hidden"
        (profile/"User/settings.json").write_text(json.dumps(settings))
        flags += ["--extensions-dir="+str(home/"extensions"), "--disable-telemetry", "--disable-updates",
                  "--disable-crash-reporter", "--skip-welcome", "--skip-release-notes"]
    else:
        flags += ["--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-background-mode",
                  "--disable-component-update", "--disable-default-apps", "--no-pings",
                  "--window-size=1440,900", "about:blank"]
    return flags


DESIGN = ("sequence-design", "sequence-design-voice")
INSPECTIONS = {
    "sequence-rank-review": ("Open VS Code to check Git changes then open Chrome to rank top three tabs by RAM",
                             ("code", "chrome"), ("scm", "tasks")),
    "sequence-rank-edge": ("Open Edge to show the top three tabs by memory", ("msedge",), ("tasks",)),
    "sequence-review": ("Open VS Code to prepare for code review then open Chrome to check tab RAM usage",
                        ("code", "chrome"), ("scm", "problems", "tasks")),
    "sequence-edge-memory": ("Open Edge to investigate high memory usage", ("msedge",), ("system", "tasks")),
    "sequence-cpu-stop": ("Open Chrome to check tab CPU usage", ("chrome",), ("tasks",)),
    "sequence-cpu": ("Open Chrome to check tab CPU usage", ("chrome",), ("tasks",)),
    "sequence-edge-cpu": ("Open Edge to check tab CPU usage", ("msedge",), ("tasks",)),
    "sequence-tabs-ai": ("Open Chrome to inspect which tabs are hogging RAM", ("chrome",), ("tasks",)),
    "sequence-memory": ("Open Chrome to investigate high memory usage", ("chrome",), ("performance", "tasks")),
    "sequence-build": ("Open VS Code to investigate a failed build", ("code",), ("output", "problems")),
    "sequence-downloads": ("Open Chrome to troubleshoot missing downloads", ("chrome",), ("downloads", "downloadprefs")),
    "sequence-extensions": ("Open VS Code to troubleshoot extensions", ("code",), ("addons", "output")),
}
SWITCH_TASKS = {"sequence-switch-edge": ("chrome", "msedge"), "sequence-switch-rank": ("chrome",)}
SEQUENCES = (*DESIGN, *INSPECTIONS, *SWITCH_TASKS, "sequence-choice-start", "sequence-guide", "sequence-files", "sequence-file-ai", "sequence", "sequence-return", "sequence-return-view", "sequence-stop", "sequence-remaining", "sequence-voice", "sequence-ai", "sequence-goals", "sequence-recover",
             "sequence-late", "sequence-focus", "sequence-discovery-ai", "sequence-permission-ai", "sequence-routines", "sequence-plan", "sequence-plan-stop", "sequence-purpose-launch", "sequence-purpose-ai")


def switch_plan(panel, children, requested, run, wait, task, desk):
    from skyfall.chrome_status import CONDITIONAL_SPOKEN
    rank = task == "sequence-switch-rank"
    words = CONDITIONAL_SPOKEN[1 if rank else 3]
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, words.lower(), "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
    check(draft.text == words and not draft.review_only, "switch condition speech")

    def actions():
        return [(r["browser"], r["action"]) for r in run.events if r["event"] == "browser_navigation"]

    with patch.object(panel.session, "model_call", side_effect=AssertionError("unexpected model")):
        panel.text.set(words)
        panel.preview()
        detail = panel.detail.cget("text")
        check(panel.navigation_action() == "Run tools" and "Only if" in detail and
              "No settings will change" in detail and not children and not requested, "preview " + detail)
        panel.auto_toggle.invoke()
        panel.launch_toggle.invoke()
        if rank:
            panel.voice_draft(draft)
            wait()
            detail = panel.detail.cget("text")
            check(actions() == [("chrome", "performance"), ("chrome", "tasks")] and
                  len(requested) == len(children) == 1 and "Memory Saver Off" in detail and
                  "Top 3 of" in detail and detail.count("MiB") == 3, "rank " + detail[:100])
            check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "manager")
            check(not panel.work.tab_context and "Sample" not in detail + str(run.events), "tab data")
        else:
            panel.text.set("Open Chrome and Edge")
            panel.open_button.invoke()
            wait()
            check(len(children) == len(requested) == 2, "launch pair")
            chrome, edge = requested
            requested.clear()
            before = dict(lab.windows(desk, children[1].pid))[edge]
            panel.text.set("If the download prompt is on in Chrome, open download settings in Edge")
            panel.open_button.invoke()
            wait()
            check(requested == [chrome] and panel.summary.cget("text") == "Condition not met"
                  and "Download prompt Off" in panel.detail.cget("text") and
                  dict(lab.windows(desk, children[1].pid))[edge] == before and
                  actions() == [("chrome", "downloadprefs")], "false condition " + panel.detail.cget("text")[:100])
            requested.clear()
            panel.voice_draft(draft)
            wait()
            check(requested == [chrome, edge] and len(children) == 2 and "Download prompt Off" in panel.detail.cget("text")
                  and actions() == [("chrome", "downloadprefs")]*2 + [("msedge", "downloadprefs")]
                  and panel.summary.cget("text") == "Verified 2 apps", "handoff " + panel.detail.cget("text")[:100])
        requested.clear()
        panel.replay.invoke()
        check(not requested and not panel.busy and "then if off" in panel.text.get(), "lost condition")
        check("readprompt" not in str(run.events) and "readmemory" not in str(run.events), "switch ID in audit")
        return dict(verified=actions(), speech=True, replay_preserved=True, false_branch=not rank, model_calls=0)


def permission_plan(panel, children, requested, run, wait):
    """Run an inferred conditional view and repeat with the model disabled."""
    panel.text.set("Open Chrome and VS Code")
    panel.open_button.invoke()
    wait()
    check(len(children) == len(requested) == 2, "initial app launch")
    chrome, code = requested
    requested.clear()
    panel.checkbox.invoke()
    wait()
    panel.auto_toggle.invoke()
    text = "Check microphone permissions in Chrome then if blocked show me files with pending Git edits in VS Code"
    with patch.object(panel.session, "model_call", wraps=panel.session.model_call) as inference:
        panel.text.set(text)
        panel.preview()
        detail = panel.detail.cget("text")
        check(panel.navigation_action() == "Run tools" and not panel.automatic_action()
              and "Only if" in detail and "Microphone default" in detail
              and not inference.called and not requested, "conditional preview")
        panel.open_button.invoke()
        wait()
        check(requested == [chrome, code] and inference.call_count == 1 and
              "Microphone Block" in panel.detail.cget("text"), "conditional result " + panel.detail.cget("text"))
        model = panel.session.router.row["selected_model"]
        check_code(code, children[1].pid, "scm")
        requested.clear()
        panel.checkbox.invoke()
        wait()
        panel.replay.invoke()
        check(panel.text.get() == "check microphone permissions in chrome then if blocked open source control in vs code"
              and not requested, "condition lost")
        panel.open_button.invoke()
        wait()
        actions = [e["action"] for e in run.events if e["event"] in ("browser_navigation", "editor_navigation")
                   and e["status"] in ("present", "opened")]
        check(requested == [chrome, code] and actions == ["micprefs", "scm"] * 2 and inference.call_count == 1
              and "Microphone Block" in panel.detail.cget("text"), "wrong offline replay")
        check_code(code, children[1].pid, "scm")
        check("Microphone Block" not in str(run.events) and "pending git edits" not in str(run.events).lower(),
              "private reading in audit")
        return dict(model=model, calls=inference.call_count, verified=actions, replay_without_model=True)


def routine_trial(panel, children, requested, run, desk, wait, data):
    """Save a verified sequence, then reopen it with a separate panel, session and store."""
    from skyfall.routines import Routines, from_command

    name = "Morning setup"
    command = "Open Downloads in Chrome then Open Search in VS Code then Open Problems"
    from skyfall.system_status import Capacity
    phrase = "Run routine " + name
    spoken = "if free ram exceeds eight gigabytes run routine " + name.lower()
    expected = ["downloads", "find", "problems"]
    away = ["settings", "explorer", "output"]
    with compiled_helper(run, "SpeechSample") as sample:
        audio = synthesize(sample, phrase.lower(), "Zira")
        gated_audio = synthesize(sample, spoken, "Zira")
        choice_audio = synthesize(sample, "if free ram exceeds eight gigabytes run morning setup otherwise sound setup", "Zira")
    data.mkdir()
    panel.routine_store = Routines(data)

    def actions():
        rows = [r for r in run.events if r["event"] in ("browser_navigation", "editor_navigation")]
        check(all(r["status"] in ("present", "opened") for r in rows), "unverified navigation " + str(rows[-1:]))
        return [r["action"] for r in rows]

    times = []

    def verified(current, count, begin):
        wait(current)
        times.append(round(1000 * (time.perf_counter() - begin)))
        planned = expected * count if count < 3 else expected * 2 + away + expected
        check(len(children) == len(requested) == 2 and actions() == planned,
              f"routine pass {count} {actions()} {current.summary.cget('text')}")
        check(not current.work.pid and not current.work.check, "routine retained a window lease")
        chrome, code = requested
        check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Download history"), "wrong Chrome page")
        check_code(code, children[1].pid, "find")
        check_code(code, children[1].pid, "problems")
        requested.clear()  # The next independent approval comes from the panel.

    def arm(dialog):
        check(dialog.listbox.size() == 1, "missing saved sequence")
        dialog.listbox.selection_set(0)
        dialog.select()
        detail = dialog.detail.get("1.0", "end")
        check(all(label in detail for label in ("Downloads", "Search", "Problems")), "missing routine steps")
        check(not dialog.voice.get(), "automatic permission survived a new session")
        dialog.voice_toggle.invoke()
        check(dialog.voice.get(), "routine approval unavailable")
        dialog.close()

    with patch.object(Session, "model_call", side_effect=RuntimeError("unexpected inference")) as inference:
        wait()
        panel.text.set(command)
        panel.preview()
        check(not children and not requested and not panel.allow_start.get()
              and panel.navigation_action() == "Run tools", "unexpected startup permission")
        panel.open_button.invoke()
        wait()
        check(not children and not requested and not actions() and not panel.work.app_replay, "implicit startup")
        panel.launch_toggle.invoke()
        begin = time.perf_counter()
        panel.open_button.invoke()
        verified(panel, 1, begin)
        check(panel.work.app_replay == command, "missing verified replay")
        dialog = panel.open_routines()
        dialog.name.set(name)
        wait()
        button = dialog.save_button
        check(button.winfo_viewable() and button.winfo_width() >= button.winfo_reqwidth()
              and button.winfo_height() >= button.winfo_reqheight(), "save button clipped")
        dialog.save_button.invoke()
        arm(dialog)
        check(not requested and actions() == expected, "saving executed the routine")

        with (closing(Session(panel.session.config, run)) as session,
              closing(Panel(tk.Toplevel(panel.root), session, start_in_ask=True)) as fresh):
            fresh.routine_store = Routines(data)
            wait(fresh)
            origin = fresh.root.winfo_id()
            check(fresh.routine_store.read() == (1, (from_command(name, command),)), "saved plan changed")
            check(not fresh.work.app_replay and not fresh.auto_open.get() and not fresh.allow_start.get(),
                  "new panel retained permissions")
            # Use the same isolated input clock with the new panel's own HWND.
            with patch("skyfall.interruption.input_reader", return_value=lambda:
                       (70, requested[-1] if requested else origin)):
                library = fresh.open_routines()
                wait(fresh)
                check(not library.voice.get() and library.listbox.get(0) == name, "missing routine in new panel")
                library.preview_button.invoke()
                check(fresh.text.get() == phrase and not requested and not fresh.busy, "routine preview ran")
                fresh.text.set(phrase)
                fresh.preview()
                check(not fresh.busy and not requested and fresh.navigation_action() == "Run routine"
                      and all(label in fresh.detail.cget("text") for label in ("Downloads", "Search", "Problems")),
                      "incomplete routine preview")
                fresh.auto_toggle.invoke()
                with patch.object(fresh.root, "focus_get", return_value=fresh.entry):
                    fresh.enter(None)
                check(not fresh.automatic_action() and not fresh.busy and not requested, "implicit Enter approval")

                with compiled_helper(run, "SpeechBridge") as engine:
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named",
                                       routine_names=tuple(item.name for item in fresh.routine_items()))
                    gated = transcribe(engine, lambda: nullcontext(chunks(gated_audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named", routine_names=(name,))
                check(gated.text == "If free RAM exceeds 8 GB, run routine " + name, "conditional speech")
                check(draft.text == phrase, "routine speech recognition")
                fresh.voice_draft(draft)
                check(not fresh.busy and not requested and actions() == expected, "implicit voice approval")
                begin = time.perf_counter()
                fresh.open_button.invoke()
                verified(fresh, 2, begin)

                fresh.auto_toggle.invoke()
                arm(fresh.open_routines())
                fresh.voice_draft(draft)
                check(not fresh.auto_open.get() and not fresh.busy and not requested and actions() == expected*2,
                      "routine approval bypassed general permission")
                # Move all three views elsewhere. This replay must navigate, even
                # though the previously saved destinations were all present.
                fresh.text.set("Open Settings in Chrome then Open Explorer in VS Code then Open Output")
                fresh.open_button.invoke()
                wait(fresh)
                check(actions() == expected*2 + away and len(requested) == 2, "preparing different views")
                check(dict(lab.windows(desk, children[0].pid))[requested[0]].startswith("Settings"), "wrong page")
                check_code(requested[1], children[1].pid, "explorer")
                check_code(requested[1], children[1].pid, "output")
                requested.clear()
                fresh.auto_toggle.invoke()
                begin = time.perf_counter()
                readings = [Capacity("ram", 32*10**9, n*10**9) for n in (9, 8)]
                with patch("skyfall.system_status.read", side_effect=readings) as sample_ram:
                    fresh.voice_draft(gated)
                    verified(fresh, 3, begin)
                    check(fresh.work.app_replay == gated.text, "lost routine condition")
                    fresh.replay.invoke()
                    check(fresh.text.get() == gated.text and sample_ram.call_count == 1
                          and "8 GB" in fresh.detail.cget("text"), "routine preview lost condition")
                    fresh.open_button.invoke()
                    wait(fresh)
                    check(not requested and not fresh.work.app_replay and sample_ram.call_count == 2
                          and fresh.summary.cget("text") == "Routine skipped", "routine reused stale reading")
                results = [r["status"] for r in run.events if r["event"] in ("browser_navigation", "editor_navigation")]
                check(results[-3:] == ["opened"]*3, "replay did not navigate")
                check(not fresh.allow_start.get(), "unexpected launch permission")

                emit = run.emit

                def stop_after_chrome(row):
                    emit(row)
                    if row["event"] == "browser_navigation":
                        fresh.stop.set()

                with patch.object(run, "emit", side_effect=stop_after_chrome):
                    fresh.voice_draft(draft)
                    wait(fresh)
                stopped = expected*2 + away + expected + ["downloads"]
                check(fresh.stop.is_set() and len(requested) == 1 and len(children) == 2
                      and actions() == stopped, "routine continued after cancellation")
                # Simulate another panel replacing the saved steps under the same alias.
                # This append-only fixture history lives inside the disposable lab directory.
                requested.clear()
                other = Routines(data)
                snapshot = other.read()
                item, = snapshot[1]
                updated = other.archive(item, snapshot, approved=True)
                other.save(from_command(name, "Open Downloads in Chrome then Open Search in VS Code"),
                           updated, approved=True)
                fresh.voice_draft(draft)
                wait(fresh)
                check(fresh.summary.cget("text") == "Routine changed" and not fresh.routine_enabled(item)
                      and not requested and actions() == stopped, "stale approval reused")
                # A device check must survive another app taking focus and
                # a routine round trip. Count fresh reads, including on a page
                # already open, without touching either permission control.
                command = "Check microphone permissions in Chrome then Open Search in VS Code"
                fresh.text.set(command)
                fresh.preview()
                check("Microphone default" in fresh.detail.cget("text") and not requested, "device preview")
                fresh.open_button.invoke()
                wait(fresh)
                check(fresh.work.app_replay == command and "Microphone Block" in fresh.detail.cget("text")
                      and len(requested) == 2, "missing device result " + fresh.summary.cget("text"))
                requested.clear()
                other.save(from_command("Sound setup", fresh.work.app_replay), other.read(), approved=True)
                fresh.text.set("Run routine Sound setup")
                fresh.preview()
                check("Read Microphone default" in fresh.detail.cget("text") and not requested, "lost check")
                fresh.open_button.invoke()
                wait(fresh)
                check("Microphone Block" in fresh.detail.cget("text") and len(requested) == 2
                      and actions() == stopped + ["micprefs", "find"] * 2, "device routine replay")
                requested.clear()
                with compiled_helper(run, "SpeechBridge") as engine:
                    choice = transcribe(engine, lambda: nullcontext(chunks(choice_audio, False)), False, DEFAULTS,
                                        Event(), ask=True, browser="named", routine_names=(name, "Sound setup"))
                check(choice.text == gated.text + ", otherwise run routine Sound setup", "wrong conditional draft")
                with patch("skyfall.system_status.read", side_effect=[
                        Capacity("ram", 32*10**9, n*10**9) for n in (8, 9)]) as sample:
                    fresh.voice_draft(choice)
                    check(not fresh.busy and not requested and sample.call_count == 0 and
                          all(word in fresh.detail.cget("text") for word in (name, "Sound setup", "Downloads", "Microphone")),
                          "missing choice preview or premature dispatch")
                    fresh.open_button.invoke()
                    wait(fresh)
                    check(fresh.work.app_replay == choice.text and len(requested) == 2 and
                          actions() == stopped + ["micprefs", "find"] * 3, "wrong low capacity branch")
                    requested.clear()
                    fresh.replay.invoke()
                    check(sample.call_count == 1 and fresh.text.get() == choice.text, "lost choice on replay")
                    fresh.open_button.invoke()
                    wait(fresh)
                    check(sample.call_count == 2 and len(requested) == 2 and fresh.work.app_replay == choice.text and
                          actions() == stopped + ["micprefs", "find"] * 3 + ["downloads", "find"],
                          "replay did not change branches")
                for topic, condition, expected in (
                    ("microphone", "set to ask", ["micprefs"]),
                    ("microphone", "blocked", ["micprefs", "find"]),
                    ("JavaScript", "blocked", ["jsprefs"]),
                    ("JavaScript", "allowed", ["jsprefs", "find"]),
                    ("pop-ups", "blocked", ["popupprefs", "find"]),
                ):
                    requested.clear()
                    prior = actions()
                    gated_view = f"Check {topic} permissions in Chrome then if {condition} open Search in VS Code"
                    fresh.text.set(gated_view)
                    fresh.preview()
                    check("Only if" in fresh.detail.cget("text") and not requested, "missing conditional preview")
                    fresh.open_button.invoke()
                    wait(fresh)
                    check(actions() == prior + expected and len(requested) == len(expected)
                          and fresh.work.app_replay == gated_view.lower(), "wrong permission branch " +
                          fresh.summary.cget("text") + str(actions()[len(prior):]))
                saved = [json.loads(path.read_bytes()) for path in other.path.glob("*.json")]
                check("Microphone Block" not in str(run.events) and
                      any(row["steps"] == [["chrome", False, ["checkmic"]], ["code", False, ["find"]]]
                          for row in saved) and "block" not in str(saved).lower(), "private reading persisted")
                check(not inference.called and session.router is None and panel.session.router is None,
                      "unexpected routine inference")
                check(name.casefold() not in str(run.events).casefold(), "routine name in run log")
                return dict(saved=True, reloaded=True, voice=True, device_check=True, permission_gate=True, content_gate=True,
                            conditional=True, branch_replay=True, permission_checked=True, stale_blocked=True,
                            cold_ms=times[0], present_ms=times[1], replay_ms=times[2],
                            starts=len(children), calls=inference.call_count, verified=actions(),
                            stopped_after="downloads")


def purposes(panel, children, requested, run, desk, wait, *, recover):
    """Recognize familiar goals without model access, including a missing Activity Bar."""
    def actions():
        rows = [e for e in run.events if e["event"] in ("browser_navigation", "editor_navigation")]
        check(all(e["status"] in ("present", "opened") for e in rows),
              "unverified navigation "+panel.detail.cget("text"))
        return [e["action"] for e in rows]

    target, view, title = (("local changes", "scm", "Source Control") if recover
                           else ("compiler warnings", "problems", "Problems"))
    phrase = "show me where downloads go in chrome then show me "+target+" in vs code"
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, phrase, "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
    check(draft.text and draft.text.lower() == phrase, "purpose recognition")
    check(not panel.ai.get() and not panel.auto_open.get() and not panel.allow_start.get(), "initial permissions")
    with patch.object(panel.session, "model_call", side_effect=RuntimeError("unexpected inference")) as inference:
        # Startup permission alone must still show the resolved destinations for review.
        for startup in (False, True):
            if startup:
                panel.launch_toggle.invoke()
            panel.voice_draft(draft)
            detail = panel.detail.cget("text")
            check(panel.navigation_action() == "Run tools" and panel.allow_start.get() == startup
                  and not panel.automatic_action() and not panel.busy and not children and not requested
                  and panel.summary.cget("text") == "2 apps · Preview"
                  and "Download settings" in detail and title in detail and "Local AI" not in detail,
                  "purpose preview "+detail)
        panel.launch_toggle.invoke()
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(panel.automatic_action() and not panel.allow_start.get() and not children
              and not requested and not actions() and not panel.work.app_replay, "implicit startup")

        panel.launch_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        expected = ["downloadprefs", view]
        check(actions() == expected and len(children) == len(requested) == 2
              and panel.summary.cget("text") == "Verified 2 apps",
              "voice plan "+str(actions())+" "+panel.detail.cget("text"))
        chrome, code = requested
        check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Settings"), "settings window")
        check_code(code, children[1].pid, view, hidden=recover)
        requested.clear()
        panel.replay.invoke()
        check(panel.text.get() == "Open Download settings in Chrome then Open "+title+" in VS Code"
              and not panel.busy and not requested and actions() == expected, "purpose replay preview")
        panel.open_button.invoke()
        wait()
        expected *= 2
        check(requested == [chrome, code] and actions() == expected and panel.summary.cget("text") == "Verified 2 apps",
              "replay "+str(actions())+" "+panel.detail.cget("text"))
        if recover:
            route = [(e.get("via"),e["status"]) for e in run.events if e["event"] == "editor_navigation"]
            check(route == [("view","opened"), (None,"present")], "unexpected menu dispatch "+str(route))
            check_code(code, children[1].pid, view, hidden=True)
        else:
            for command, sidebar in (
                    ("In VS Code, show me files with unstaged changes then show me compiler warnings", "scm"),
                    ("In VS Code, help me find project files then show me the build errors", "explorer")):
                requested.clear()
                panel.text.set(command)
                panel.open_button.invoke()
                wait()
                expected.extend((sidebar, "problems"))
                check(requested == [code] and actions() == expected, "editor goals "+panel.detail.cget("text"))
                check_code(code, children[1].pid, sidebar)
                check_code(code, children[1].pid, "problems")
            requested.clear()
            panel.text.set("Show me which tabs are using the most memory in Chrome")
            panel.open_button.invoke()
            wait()
            check(requested == [chrome] and actions() == expected + ["tasks"],
                  "tab usage "+str(actions())+" "+panel.detail.cget("text"))
            check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "no Task Manager")
        check(len(children) == 2 and not panel.work.pid and not panel.work.check, "unexpected startup or connection")
        check(not panel.ai.get() and not inference.called and panel.session.router is None
              and not any(e["event"] == "probe" for e in run.events), "unexpected model access")
        return dict(model=None, voice=True, calls=inference.call_count, preview=True, startup_opt_in=True,
                    replay_without_model=True, verified=actions(),
                    via_view=sum(e.get("via") == "view" for e in run.events if e["event"] == "editor_navigation"))


def workspace_plan(panel, children, requested, run, desk, wait, *, explicit=False, interrupt=False):
    """One real local routing decision followed by inference-free verified navigation."""
    def actions():
        rows = [row for row in run.events if row["event"] in ("browser_navigation", "editor_navigation")]
        check(all(row["status"] in ("present", "opened") for row in rows), "unverified navigation")
        return [row["action"] for row in rows]

    phrase = "help me review my local changes and check for compiler warnings"
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, phrase, "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
        if hasattr(panel, "plan_button") and not explicit:
            audio = synthesize(sample, "run my plan", "Zira")
            repeat = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                Event(), ask=True, browser="named")
            check(repeat.text == "Run my plan", "plan recognition")
    check(draft.text and draft.text.lower() == phrase, "workspace speech")
    text = "Set me up to see where my downloaded items land in Chrome and inspect files with pending Git edits"
    if explicit:
        text = ("Open Chrome to see where my downloaded items land then start VS Code to inspect files with pending Git edits"
                if interrupt else
                "Open Chrome and show me where my downloaded items land then start VS Code and inspect files with pending Git edits")
    panel.text.set(text)
    panel.preview()
    check(panel.navigation_action() == "Run plan" and panel.open_button.cget("state") == "disabled"
          and "VS Code" in panel.detail.cget("text"), "unknown plan or AI permission")
    panel.checkbox.invoke()
    wait()
    panel.launch_toggle.invoke()
    panel.auto_toggle.invoke()
    with patch.object(panel.session, "model_call", wraps=panel.session.model_call) as inference:
        with patch.object(panel.root, "focus_get", return_value=panel.entry):
            panel.enter(None)
        check(not panel.busy and not panel.automatic_action() and not requested and not children
              and not inference.called, "preview started a model or an app")
        if interrupt:
            emit = run.emit

            def after_page(row):
                emit(row)
                if row["event"] == "browser_navigation":
                    panel.stop.set()

            with patch.object(run, "emit", side_effect=after_page):
                panel.open_button.invoke()
                wait()
            check(actions() == ["downloadprefs"] and len(children) == len(requested) == 1
                  and panel.stop.is_set() and not panel.work.plan_memory.last and not panel.work.app_replay
                  and panel.remaining_button.winfo_ismapped(), "missing AI handoff " + panel.detail.cget("text"))
            model = panel.session.router.row["selected_model"]
            requested.clear()  # simulate the user bringing the panel forward
            panel.remaining_button.invoke()
            wait()
            check(panel.text.get() == "Open VS Code then Open Source Control" and not requested
                  and len(children) == 1 and inference.call_count == 1, "unsafe remaining preview")
            panel.checkbox.invoke()
            wait()
            panel.launch_toggle.invoke()
            check(not panel.ai.get() and not panel.allow_start.get(), "permissions still enabled")
            panel.open_button.invoke()
            wait()
            check(actions() == ["downloadprefs", "scm"] and len(requested) == 1 and len(children) == 2
                  and inference.call_count == 1 and not panel.work.plan_memory.last,
                  "remaining request " + panel.detail.cget("text"))
            check_code(requested[0], children[1].pid, "scm")
            return dict(verified=actions(), model=model, calls=inference.call_count, resumed_offline=True)

        panel.open_button.invoke()
        wait()
        expected = ["downloadprefs", "scm"]
        check(actions() == expected and len(children) == len(requested) == 2 and inference.call_count == 1,
              "plan "+str(actions())+" "+panel.detail.cget("text"))
        chrome, code = requested
        check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Settings"), "wrong Chrome page")
        check_code(code, children[1].pid, "scm")
        model = panel.session.router.row["selected_model"]
        requested.clear()
        panel.replay.invoke()
        replay = ("Open Chrome then Open Download settings then Open VS Code then Open Source Control"
                  if explicit else "Open Download settings in Chrome then Open Source Control in VS Code")
        check(panel.text.get() == replay
              and not panel.busy and not requested, "unverified replay")
        panel.checkbox.invoke()
        wait()
        panel.launch_toggle.invoke()
        panel.open_button.invoke()
        wait()
        check(requested == [chrome, code] and actions() == expected*2, "fixed replay")
        requested.clear()
        from skyfall.workspace_plan import PlanMemory
        combined = hasattr(PlanMemory, "prefill")
        prefix = expected*2
        if combined:
            reordered = ("Open VS Code to inspect files with pending Git edits then open Chrome to see where my downloaded items land"
                         if explicit else "Help me inspect files with pending Git edits then see where my downloaded items land in Chrome")
            panel.text.set(reordered)
            panel.preview()
            check(panel.summary.cget("text") == "Reusing verified views" and not panel.automatic_action()
                  and not panel.ai.get() and not requested, "reordered plan must require manual review")
            panel.open_button.invoke()
            wait()
            prefix += expected[::-1]
            check(requested == [code, chrome] and actions() == prefix and inference.call_count == 1,
                  "reordered plan inferred or skipped verification")
            requested.clear()
        panel.text.set(text)
        panel.preview()
        check(panel.summary.cget("text") == ("Reusing verified views" if combined else "Verified earlier this session")
              and all(item in panel.detail.cget("text") for item in ("Download settings", "Source Control"))
              and panel.open_button.cget("state") == "normal" and not panel.ai.get()
              and not panel.automatic_action() and not requested, "missing verified plan")
        with patch.object(panel.root, "focus_get", return_value=panel.entry):
            panel.enter(None)
        check(not panel.busy and not requested, "cached plan ran without review")
        panel.open_button.invoke()
        wait()
        prefix += expected
        check(requested == [chrome, code] and actions() == prefix and inference.call_count == 1,
              "repeated request inferred or skipped verification")
        requested.clear()
        shortcut = hasattr(panel, "plan_button") and not explicit
        if shortcut:
            check(panel.plan_button.winfo_ismapped(), "missing plan shortcut")
            panel.plan_button.invoke()
            check(panel.text.get() == "Run my plan" and panel.automatic_action() and not panel.busy
                  and not requested, "shortcut dispatched before request")
            panel.voice_draft(repeat)
            wait()
            prefix += expected
            check(requested == [chrome, code] and actions() == prefix and inference.call_count == 1
                  and len(children) == 2, "voice repeat changed apps or inferred")
            check_code(code, children[1].pid, "scm")
            requested.clear()
            panel.launch_toggle.invoke()
            panel.launch_toggle.invoke()
            check(not panel.work.plan_memory.enabled and not panel.automatic_action(), "startup scope survived")
            panel.voice_draft(repeat)
            wait()
            check(not requested and actions() == prefix, "expired plan ran")
            panel.text.set(text)
            panel.preview()
        panel.forget_plan_button.invoke()
        check(not panel.forget_plan_button.winfo_manager() and not panel.work.app_replay
              and panel.open_button.cget("state") == "disabled", "forgotten plan still usable")
        panel.voice_draft(draft)
        wait()
        check(requested == [code] and actions() == prefix+["scm","problems"], "voice workspace")
        check_code(code, children[1].pid, "scm")
        check_code(code, children[1].pid, "problems")
        requested.clear()
        prefix += ["scm", "problems"]
        if not explicit:
            panel.text.set("Open Chrome downloads and VS Code problems")
            panel.preview()
            with patch.object(panel.root, "focus_get", return_value=panel.entry):
                panel.enter(None)
            wait()
            prefix += ["downloads", "problems"]
            check(requested == [chrome, code] and actions() == prefix and inference.call_count == 1,
                  "shared verb request " + panel.detail.cget("text"))
            check_code(code, children[1].pid, "problems")
            requested.clear()
        panel.text.set("Show me which tabs use the most memory in Chrome and review my Git changes")
        with patch.object(panel.root, "focus_get", return_value=panel.entry):
            panel.enter(None)
        wait()
        check(requested == [code, chrome] and actions() == prefix+["scm","tasks"],
              "order "+str(actions())+" "+panel.detail.cget("text"))
        check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "missing dialog")
        check(len(children) == 2 and inference.call_count == 1 and not panel.ai.get() and not panel.allow_start.get()
              and not panel.work.pid and not panel.work.check, "unexpected startup, inference or connection")
        check("pending git edits" not in str(run.events).lower(), "prompt in events")
        return dict(model=model, calls=inference.call_count, voice=True, replay=True, repeated=True, reordered=combined, forgot=True, voice_shortcut=shortcut,
                    verified=actions())


def check_busy_tab(hwnd, detail):
    """Independent read of the lab-only page identity, never a tab name in the report."""
    import re
    pid = re.search(r"\bPID ([1-9][0-9]*)\b", detail)
    usage = re.search(r"\b([0-9]+\.[0-9])% CPU", detail)
    check(pid and usage and float(usage[1]) > 0, "no active tab counter")
    script = r"""
    $ErrorActionPreference = 'Stop'
    Add-Type -AssemblyName UIAutomationClient
    $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW_ID)
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ClassNameProperty, 'TableView')
    $grid = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)
    $children = [System.Windows.Automation.TreeScope]::Children
    $filter = [System.Windows.Automation.Automation]::ControlViewCondition
    $matchesFound = 0
    foreach ($row in $grid.FindAll($children, $filter)) {
        $cells = $row.FindAll($children, $filter)
        if ($cells.Count -eq 5 -and $cells[0].Current.Name -eq 'Tab: SampleBusy' -and
            $cells[4].Current.Name -eq 'EXPECTED_PID') { $matchesFound++ }
    }
    if ($matchesFound -ne 1) { exit 1 }
    """
    shell = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("WINDOW_ID", str(int(hwnd))).replace("EXPECTED_PID", pid[1])],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=12)
    check(result.returncode == 0, "reported PID did not match the busy test tab")


def inspection(panel, children, requested, run, desk, wait, task):
    from skyfall.navigation import LABELS
    phrase, apps, expected = INSPECTIONS[task]
    if task == "sequence-tabs-ai":
        from skyfall import system_status
        words = "if ram usage is above eighty percent check chrome tab memory usage"
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            audio = synthesize(sample, words, "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        check(draft.text == system_status.CHECKS[words] and not draft.review_only, "conditional speech")
        panel.text.set(phrase)
        panel.preview()
        check(panel.navigation_action() == "Run plan" and "Compare visible tab memory" in panel.detail.cget("text")
              and not requested and not children, "missing measurement disclosure")
        panel.checkbox.invoke()
        wait()
        panel.launch_toggle.invoke()
        panel.auto_toggle.invoke()
        with patch.object(panel.session, "model_call", wraps=panel.session.model_call) as inference:
            check(not panel.automatic_action(), "inference cannot run automatically")
            panel.open_button.invoke()
            wait()
            detail = panel.detail.cget("text")
            check(inference.call_count == 1 and len(children) == 1 and "PID" in detail and "MiB" in detail,
                  "missing inferred reading "+detail[-140:])
            model = panel.session.router.row["selected_model"]
            check(panel.work.app_replay == "Which Chrome tab uses the most memory?", "wrong replay")
            requested.clear()
            panel.checkbox.invoke()
            wait()
            panel.open_button.invoke()
            wait()
            detail = panel.detail.cget("text")
            check(inference.call_count == 1 and len(children) == 1 and len(requested) == 1
                  and "PID" in detail and "MiB" in detail, "failed route reuse "+detail[-140:])
            check("SampleA" not in detail + str(run.events) and "SampleB" not in detail + str(run.events)
                  and "hogging" not in str(run.events).lower(), "private text escaped")
        requested.clear()
        panel.auto_toggle.invoke()
        with patch.object(system_status, "read", side_effect=[
                system_status.Capacity("ram", 100, 19), system_status.Capacity("ram", 100, 20)]) as sample_ram, patch.object(
                panel.session, "model_call", side_effect=AssertionError("unexpected inference")):
            panel.voice_draft(draft)
            wait()
            check(not sample_ram.called and not requested and "80%" in panel.detail.cget("text")
                  and panel.navigation_action() == "Run check", "implicit check")
            panel.auto_toggle.invoke()
            panel.voice_draft(draft)
            wait()
            detail = panel.detail.cget("text")
            check(len(requested) == 1 and len(children) == 1 and "81.00%" in detail and "MiB" in detail
                  and panel.work.app_replay == draft.text, "conditional comparison " + detail[-140:])
            requested.clear()
            panel.replay.invoke()
            check(panel.text.get() == draft.text and sample_ram.call_count == 1, "lost condition on preview")
            panel.open_button.invoke()
            wait()
            check(not requested and sample_ram.call_count == 2 and not panel.work.app_replay
                  and panel.summary.cget("text") == "Condition not met", "replayed stale reading")
        return dict(model=model, model_calls=1, verified=expected, comparisons=3, launches=1, conditional=True)
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, phrase.lower(), "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
    check(draft.text == phrase, "inspection speech")
    panel.auto_toggle.invoke()
    panel.voice_draft(draft)
    wait()
    preview = panel.detail.cget("text")
    check(panel.navigation_action() == "Run plan" and not children and not requested
          and all(LABELS[key] in preview for key in expected), "incomplete preview")
    panel.launch_toggle.invoke()
    with patch.object(panel.session, "model_call", side_effect=AssertionError("unexpected inference")):
        panel.voice_draft(draft)
        wait()
    rows = [e for e in run.events if e["event"] in ("editor_navigation", "browser_navigation")]
    if task == "sequence-cpu-stop":
        check(len(children) == 1 and len(requested) == 1 and not panel.work.app_replay
              and "% CPU" not in panel.detail.cget("text"), "continued after input")
        return dict(interrupted=True)
    check(tuple(e["action"] for e in rows) == expected and all(e["status"] in ("opened", "present") for e in rows),
          "inspection destinations " + str([(e["action"], e["status"]) for e in rows]) + panel.detail.cget("text"))
    check(len(children) == len(requested) == len(apps), "duplicate launch")
    if "code" in apps:
        if task != "sequence-rank-review":
            check_code(requested[0], children[0].pid, expected[1])
        if expected[0] == "scm":
            check_code(requested[0], children[0].pid, "scm")
    if apps[-1] in ("chrome", "msedge"):
        windows = dict(lab.windows(desk, children[-1].pid))
        if expected[-1] == "tasks":
            title = "Browser Task Manager" if apps[-1] == "msedge" else "Task Manager - Google Chrome"
            check(title in windows.values(), "task window")
            if task in ("sequence-cpu", "sequence-edge-cpu"):
                detail = panel.detail.cget("text")
                check("Compare visible tab CPU" in preview and "% CPU" in detail and "PID" in detail, detail[-140:])
                check_busy_tab(next(h for h, name in windows.items() if name == title), detail)
                check("SampleBusy" not in detail + str(run.events) and "SampleIdle" not in detail + str(run.events),
                      "tab name escaped")
            if task in ("sequence-rank-review", "sequence-rank-edge"):
                detail = panel.detail.cget("text")
                check("memory (top three)" in preview and "Top 3 of" in detail and detail.count("MiB") == 3
                      and detail.count("PID") == 3, "ranking "+detail[-180:])
                check(all(label not in detail + str(run.events) for label in ("SampleA", "SampleB", "SampleC")),
                      "tab title escaped")
            if task in ("sequence-memory", "sequence-edge-memory"):
                detail = panel.detail.cget("text")
                check("visible tabs" in detail and "MiB" in detail and "PID" in detail, detail[-140:])
                check("SampleA" not in detail + str(run.events) and "SampleB" not in detail + str(run.events),
                      "tab name escaped")
        else:
            check(windows[requested[-1]].startswith("Settings"), "download settings")
    check(panel.work.app_replay and not panel.session.router, "missing verified replay")
    if task in ("sequence-rank-review", "sequence-rank-edge"):
        manager, = [h for h, caption in windows.items() if caption == title]
        requested.clear()
        panel.text.set("Show the top three by CPU")
        panel.preview()
        check(not requested and panel.automatic_action() and "CPU (top three)" in panel.detail.cget("text"),
              "missing pinned ranking preview "+panel.detail.cget("text")[-110:])
        with patch.object(panel.session, "model_call", side_effect=AssertionError("unexpected inference")):
            panel.open_button.invoke()
            wait()
        detail = panel.detail.cget("text")
        check(requested == [manager] and len(children) == len(apps) and detail.count("% CPU") == 3 and
              "MiB" not in detail and panel.work.app_replay == "Which three "+("Chrome" if apps[-1] == "chrome" else "Edge")+" tabs use the most CPU?",
              "ranked follow-up "+detail[-170:])
        return dict(speech=True, verified=expected, pinned=True, memory_rows=3, cpu_rows=3, model_calls=0)
    if task == "sequence-review":
        check("MiB" in panel.detail.cget("text"), "missing initial measurement")
        requested.clear()
        panel.replay.invoke()
        check(not requested and panel.navigation_action() == "Run plan"
              and "Compare visible tab memory" in panel.detail.cget("text"), "incomplete replay preview")
        from skyfall import navigation
        with patch.object(navigation, "tab_usage", wraps=navigation.tab_usage) as measure, patch.object(
                panel.session, "model_call", side_effect=AssertionError("unexpected inference")):
            panel.open_button.invoke()
            wait()
        detail = panel.detail.cget("text")
        check(measure.call_count == 1 and "MiB" in detail and "PID" in detail and len(children) == 2
              and len(requested) == 2, "missing fresh measurement " + detail[-140:])
        return dict(speech=True, verified=expected, replay=True, comparisons=2, model_calls=0)
    return dict(speech=True, verified=expected, preview=True, replay=True, model_calls=0)


def launch_by_purpose(panel, children, requested, run, desk, wait):
    from skyfall.workspace_plan import LAUNCH_SPOKEN
    phrase = LAUNCH_SPOKEN[1]
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, phrase.lower(), "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
    check(draft.text == phrase, "purpose voice mismatch")
    panel.auto_toggle.invoke()
    panel.voice_draft(draft)
    wait()
    check(not children and not requested and panel.navigation_action() == "Run plan"
          and "Download settings" in panel.detail.cget("text") and "Source Control" in panel.detail.cget("text"),
          "preview or startup permission")
    panel.launch_toggle.invoke()
    panel.voice_draft(draft)
    wait()
    check(len(requested) == len(children) == 2 and panel.summary.cget("text") == "Verified 2 apps",
          "purpose launch " + panel.detail.cget("text"))
    chrome, code = requested
    check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Settings"), "wrong Chrome page")
    check_code(code, children[1].pid, "scm")
    requested.clear()
    panel.replay.invoke()
    check(panel.text.get() == "Open Chrome then Open Download settings then Open VS Code then Open Source Control"
          and not panel.busy and not requested, "purpose replay")
    panel.text.set(LAUNCH_SPOKEN[0])
    with patch.object(panel.root, "focus_get", return_value=panel.entry):
        panel.enter(None)
    wait()
    check(requested == [code, chrome] and len(children) == 2, "existing apps were not reused")
    check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "missing dialog")
    check(not panel.session.router and not panel.work.pid and not panel.work.check, "unexpected inference or connection")
    return dict(voice=True, startup=True, replay=True, reused=True, task_manager=True)


def guide_trial(panel, children, requested, desk, wait):
    def select(query, app, key, action):
        guide = panel.open_guide()
        guide.mode.set("Tools")
        guide.query.set("unmatched private search")
        check(not guide.tool_buttons, "stale tools")
        guide.query.set(query)
        guide.win.update()
        guide.tool_buttons[app, key][action].invoke()
        wait()

    wait()
    with patch.object(Session, "model_call", side_effect=AssertionError("unexpected inference")):
        select("chrome downloads", "chrome", "downloads", "Preview")
        check(not children and not requested and "Chrome" in panel.text.get(), "unsafe preview")
        if not panel.allow_start.get():
            panel.launch_toggle.invoke()
        select("chrome downloads", "chrome", "downloads", "Open")
        check(len(requested) == 1, "Chrome not activated")
        check(dict(lab.windows(desk, children[0].pid))[requested[0]].startswith("Download history"), "Chrome page")
        requested.clear()  # Return foreground to Ask for a second independent click.
        select("VS Code git", "code", "scm", "Open")
        check(len(requested) == 1 and len(children) == 2, "Code not activated "+panel.detail.cget("text"))
        check_code(requested[0], children[1].pid, "scm")
    return {"tools": 2, "preview": True, "model_calls": 0}


def inferred_file(panel, children, requested, run, desk, wait, home):
    """Real local router and two private apps. Never contact the interactive Explorer shell."""
    from skyfall import explorer, goal_views

    folder = home / "synthetic-documents"
    folder.mkdir()
    pdf = folder / "BoardRev.pdf"
    with pdf.open("xb") as out:
        out.write(b"fixture")
    wait()
    panel.text.set("Open Chrome to see where my downloaded items land then start VS Code to inspect "
                   "files with pending Git edits then select BoardRev.pdf in Documents")
    panel.preview()
    check(panel.navigation_action() == "Run plan" and panel.open_button.cget("state") == "disabled"
          and pdf.name not in panel.detail.cget("text"), "AI/file preview")
    panel.checkbox.invoke()
    wait()
    panel.launch_toggle.invoke()
    panel.auto_toggle.invoke()
    choose = goal_views._choose

    def route(router, questions):
        check([p.phrase for p in questions] == ["where my downloaded items land", "files with pending git edits"],
              "non-tool clause in inference")
        return choose(router, questions)

    def intercept(log, directory, selected, stop, boundary, verify):
        check(directory == folder and selected == pdf and len(children) == len(requested) == 2 and
              boundary == (70, requested[1]), "file handoff")
        verify()
        return "verified"

    with (patch.object(explorer, "_folder", return_value=folder) as lookup,
          patch.object(launch, "_shell_pid", return_value=1024),
          patch.object(explorer, "_launch", side_effect=intercept) as handoff,
          patch.object(goal_views, "_choose", side_effect=route) as calls):
        with patch.object(panel.root, "focus_get", return_value=panel.entry):
            panel.enter(None)
        check(not panel.busy and not panel.automatic_action() and not children and not lookup.called
              and not calls.called, "automatic AI/file action")
        panel.open_button.invoke()
        wait()
        check(panel.summary.cget("text") == "Verified 3 apps" and calls.call_count == handoff.call_count == 1,
              "file plan " + panel.detail.cget("text"))
        check(dict(lab.windows(desk, children[0].pid))[requested[0]].startswith("Settings"), "browser view")
        check_code(requested[1], children[1].pid, "scm")
        check(not panel.work.app_replay and not panel.work.plan_memory.last and
              "boardrev" not in str(run.events).lower() and str(folder) not in str(run.events), "file retained")
        model = panel.session.router.row["selected_model"]
        check(panel.session.router.row["vram_spill"] is False, "model spill")
        requested.clear()
        panel.checkbox.invoke()
        wait()
        pdf = folder / "Revised.pdf"
        with pdf.open("xb") as out:
            out.write(b"second fixture")
        panel.text.set(panel.text.get().replace("BoardRev.pdf", pdf.name))
        panel.preview()
        check(not panel.ai.get() and not panel.automatic_action() and not panel.needs_plan_model()
              and "Reusing verified views" == panel.summary.cget("text")
              and pdf.name not in panel.detail.cget("text"), "offline file preview")
        with patch.object(panel.root, "focus_get", return_value=panel.entry):
            panel.enter(None)
        check(not panel.busy and not requested and handoff.call_count == 1, "cached automatic action")
        panel.open_button.invoke()
        wait()
        check(panel.summary.cget("text") == "Verified 3 apps" and calls.call_count == 1
              and handoff.call_count == 2 and len(children) == 2, "offline handoff " + panel.detail.cget("text"))
        check(not panel.work.app_replay and not panel.work.plan_memory.last and
              "revised.pdf" not in str(run.events).lower(), "private repeat")
        panel.forget_plan()
        check(panel.needs_plan_model(), "forgotten views reused")
    return dict(verified=["downloadprefs", "scm"], model=model, offline_second=True,
                calls=calls.call_count, shell_mocked=True, replay=False)


def file_sequence(panel, children, requested, run, desk, wait, home):
    """Use a real private Chrome. Substitute the folder, shell PID and final Explorer handoff."""
    from skyfall import explorer
    folder = home / "test-downloads"
    folder.mkdir()
    older = folder / "Invoice May.pdf"
    newest = folder / "Invoice June (2).pdf"
    words = "open downloads in chrome then select the newest p d f in downloads"
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, words, "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
        audio = synthesize(sample, "open chrome to investigate missing downloads then find newest p d f in downloads", "Zira")
        workflow = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                              Event(), ask=True, browser="named")
    check(draft.text == "Open Downloads in Chrome then select the newest PDF in Downloads", "speech mismatch")
    check(workflow.text == "Open Chrome to investigate missing downloads then select the newest PDF in Downloads",
          "workflow speech mismatch")
    received = []
    expected_page = "Download history"

    def intercept(log, directory, selected, stop, boundary, verify):
        check(directory == folder and selected == newest and boundary == (70, requested[-1]), "wrong handoff")
        check(dict(lab.windows(desk, children[0].pid))[requested[-1]].startswith(expected_page),
              "wrong Chrome page")
        verify()
        received.append(selected)
        return "verified"

    with (patch.object(explorer, "_folder", return_value=folder) as lookup,
          patch.object(launch, "_shell_pid", return_value=1024),
          patch.object(explorer, "_launch", side_effect=intercept) as handoff,
          patch.object(Session, "model_call", side_effect=AssertionError("unexpected inference"))):
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(not panel.automatic_action() and not children and not lookup.called and
              "File Explorer" in panel.detail.cget("text"), "preview or startup permission")
        panel.launch_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(not children and not requested and not handoff.called and
              panel.summary.cget("text") == "File unavailable", "missing file allowed startup " + panel.detail.cget("text"))
        for i, path in enumerate((older, newest)):
            with path.open("xb") as stream:
                stream.write(b"synthetic")
            os.utime(path, (1700000000+i, 1700000000+i))
        panel.voice_draft(draft)
        wait()
        check(len(children) == len(requested) == 1 and received == [newest] and
              panel.summary.cget("text") == "Verified 2 apps", "mixed navigation " + panel.detail.cget("text"))
        check(not panel.work.app_replay and not panel.work.pid and not panel.work.check, "private replay")
        requested.clear()
        expected_page = "Settings"
        before = len(run.events)
        panel.voice_draft(workflow)
        wait()
        actions = [row["action"] for row in run.events[before:] if row["event"] == "browser_navigation"]
        check(actions == ["downloads", "downloadprefs"] and received == [newest, newest] and
              not panel.work.app_replay and len(children) == 1, "workflow " + str(actions) + panel.detail.cget("text"))
        requested.clear()
        expected_page = "Download history"
        original = run.emit

        def rerank(row):
            original(row)
            if row["event"] == "browser_navigation":
                os.utime(older, (1700000002, 1700000002))

        with patch.object(run, "emit", side_effect=rerank):
            panel.voice_draft(draft)
            wait()
        check(panel.summary.cget("text") == "Folder changed" and received == [newest, newest],
              "rerank " + str([(r["action"], r["status"]) for r in run.events if r["event"] == "browser_navigation"][-2:]))
        os.utime(older, (1700000000, 1700000000))
        requested.clear()
        calls_before_stop = handoff.call_count

        def interrupt(row):
            original(row)
            if row["event"] == "browser_navigation":
                panel.stop.set()

        with patch.object(run, "emit", side_effect=interrupt):
            panel.text.set('Open Downloads in Chrome then find the newest PDF matching "Invoice" in Downloads')
            panel.open_button.invoke()
            wait()
        check(panel.stop.is_set() and handoff.call_count == calls_before_stop and len(children) == 1 and not panel.work.app_replay,
              "Explorer dispatch after stop")
        check("Invoice" not in str(run.events) and str(folder) not in str(run.events), "file logged")
    return dict(chrome_downloads=True, workflow=True, speech=True, preview=True, preflight=True, shell_mocked=True,
                stale_blocked=True, interrupted=True, replay=False)


def sequence(panel, task, children, requested, run, desk, wait):
    """Cold start two different apps, then reuse them in reverse order."""
    wait()
    if task == "sequence-choice-start":
        query = "Open Downloads in my browser then open Problems"
        panel.allow_start.set(False)
        panel.text.set(query)
        panel.open_button.invoke()
        wait()
        for key, label in (("chrome", "Chrome"), ("code", "VS Code")):
            button = panel.tool_buttons[key]
            check(not children and not requested and button.winfo_ismapped()
                  and button.cget("text") == "Start " + label and panel.text.get() == query,
                  "missing launch choice " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
            button.invoke()
            wait()
        check(len(children) == len(requested) == 2 and panel.summary.cget("text") == "Verified 2 apps"
              and not panel.allow_start.get() and not panel.work.app_replay and not panel.tool_offer,
              "one-time start " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
        check(dict(lab.windows(desk, children[0].pid))[requested[0]].startswith("Download history"), "downloads")
        check_code(requested[1], children[1].pid, "problems")
        return dict(verified=["downloads", "problems"], startup_saved=False, launches=len(children))
    command = "Open Chrome then open Downloads then start VS Code then open Search then Problems"
    panel.text.set(command + " then run a terminal")
    check(not panel.navigation_action(), "partial command")
    panel.text.set(command)
    panel.preview()
    check(not children and not requested and "VS Code" in panel.detail.cget("text"), "preview activated apps")
    if task == "sequence-focus":
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            def hear_switch(phrase):
                audio = synthesize(sample, phrase, "Zira")
                return transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                  Event(), ask=True, browser="named")
            draft = hear_switch("switch to chrome")
            browser_draft = hear_switch("switch to chrome then open extensions")
            editor_draft = hear_switch("switch to visual studio code then open problems")
        check(draft.text == "Switch to Google Chrome" and not draft.review_only, "switch speech")
        check(browser_draft.text == "Switch to Google Chrome then open Extensions" and
              not browser_draft.review_only, "Chrome tool speech " + str(browser_draft.text))
        check(editor_draft.text == "Switch to Visual Studio Code then open Problems" and
              not editor_draft.review_only, "editor tool speech " + str(editor_draft.text))
    if task in ("sequence-plan", "sequence-purpose-ai", "sequence-plan-stop"):
        return workspace_plan(panel, children, requested, run, desk, wait, explicit=task != "sequence-plan",
                              interrupt=task == "sequence-plan-stop")
    if task in INSPECTIONS:
        return inspection(panel, children, requested, run, desk, wait, task)
    if task == "sequence-purpose-launch":
        return launch_by_purpose(panel, children, requested, run, desk, wait)
    if task in ("sequence-goals", "sequence-recover"):
        return purposes(panel, children, requested, run, desk, wait, recover=task == "sequence-recover")
    if task in DESIGN:
        spoken = task == "sequence-design-voice"
        panel.auto_toggle.invoke()
        panel.launch_toggle.invoke()
        if spoken:
            words = "help me review git changes and check the number of pads"
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                audio = synthesize(sample, words, "Zira")
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="named")
            check(draft.text and draft.text.lower() == words, "unexpected design draft")
            panel.voice_draft(draft)
            wait()
        else:
            panel.checkbox.invoke()
            wait()
            panel.text.set("Open VS Code to inspect files with pending Git edits "
                           "then open KiCad PCB Editor to check counts of pads")
            panel.preview()
        check(panel.navigation_action() == "Run plan" and not panel.automatic_action()
              and not children and not requested, "unapproved startup")
        with patch.object(panel.session, "model_call", wraps=panel.session.model_call) as calls:
            panel.open_button.invoke()
            wait()
            check(calls.call_count == int(not spoken) and panel.summary.cget("text") == "Verified 2 apps",
                  "design plan " + panel.detail.cget("text"))
        check(len(children) == len(requested) == 2, "design targets")
        check_code(requested[0], children[0].pid, "scm")
        check("Board Statistics" in dict(lab.windows(desk, children[1].pid)).values(), "statistics dialog")
        expected = ("Open Source Control in VS Code then Open Board statistics in KiCad PCB Editor" if spoken else
                    "Open VS Code then Open Source Control then Open KiCad PCB Editor then Open Board statistics")
        check(panel.work.app_replay == expected, "design replay")
        model = None
        if not spoken:
            model = panel.session.router.row["selected_model"]
            panel.checkbox.invoke()
            wait()
        check(panel.session.router is None, "model not released")
        return dict(model=model, model_calls=calls.call_count, speech=spoken, verified=["scm", "stats"], starts=2)
    if task in ("sequence-return", "sequence-return-view"):
        words = "open chrome and vs code then switch back to chrome"
        if task == "sequence-return-view":
            words += " and open downloads"
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            audio = synthesize(sample, words.replace("vs code", "visual studio code"), "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        check(draft.text and draft.text.lower() == words, "unexpected voice draft " + str(draft.text))
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(not children and not requested and "Switch back to Chrome" in panel.detail.cget("text"),
              "preview or permission")
        panel.launch_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(len(children) == 2 and len(requested) == 3 and requested[0] == requested[2] != requested[1]
              and "Returned to Chrome" in panel.detail.cget("text"), "return " + panel.detail.cget("text"))
        chrome, code, _ = requested
        requested.clear()
        panel.replay.invoke()
        check(panel.text.get().lower() == words and not requested, "replay draft")
        if task == "sequence-return-view":
            check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Download history"),
                  "return did not open Downloads")
            panel.text.set("Open Search in VS Code then open Extensions in Chrome then switch back to VS Code and open Source Control")
            panel.preview()
            check(not requested and "Source Control" in panel.detail.cget("text"), "missing return preview")
            with patch.object(Session, "model_call", side_effect=RuntimeError("unexpected inference")):
                panel.open_button.invoke()
                wait()
            check(requested == [code, chrome, code] and len(children) == 2,
                  "wrong return window " + panel.detail.cget("text"))
            check_code(code, children[1].pid, "scm")
            check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Extensions"), "wrong browser view")
            check("Source Control" in panel.work.app_replay, "return view lost")
            requested.clear()
            panel.text.set("Now open the previous view")
            panel.open_button.invoke()
            wait()
            check(requested == [code] and len(children) == 2, "lost earlier VS Code window")
            check_code(code, children[1].pid, "find")
            return dict(spoken=True, starts=len(children), returned=["downloads", "scm"], previous="find")
        panel.text.set("Open Downloads in Chrome then open Search in VS Code then switch back to Chrome")
        panel.open_button.invoke()
        wait()
        check(requested == [chrome, code, chrome] and len(children) == 2 and
              "Returned to Chrome" in panel.detail.cget("text"), "navigation " + panel.detail.cget("text"))
        check(dict(lab.windows(desk, children[0].pid))[chrome].startswith("Download history"), "wrong page")
        check_code(code, children[1].pid, "find")
        # Save through the actual dialog, then read a new store without retaining session grants.
        from skyfall.routines import Routines, from_command
        requested.clear()
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as temporary:
            data = Path(temporary)
            panel.routine_store = Routines(data)
            name = "Research"
            command = panel.work.app_replay
            check(command and command.endswith("then switch back to Chrome"), "missing return in replay")
            library = panel.open_routines()
            library.name.set(name)
            wait()
            library.save_button.invoke()
            wait()
            library.close()
            panel.routine_store = Routines(data)
            check(panel.routine_store.read() == (1, (from_command(name, command),)), "saved return changed")
            panel.launch_toggle.invoke()
            panel.text.set("Run routine " + name)
            panel.preview()
            wait()
            check(not panel.allow_start.get() and not requested and not panel.automatic_action() and
                  "Switch back to Chrome" in panel.detail.cget("text"), "routine preview or grant")
            with patch.object(Session, "model_call", side_effect=RuntimeError("unexpected inference")):
                panel.open_button.invoke()
                wait()
            check(requested == [chrome, code, chrome] and len(children) == 2 and
                  "Returned to Chrome" in panel.detail.cget("text"), "routine " + panel.detail.cget("text"))
            panel.routine_store = None
        return dict(spoken=True, verified=2, starts=len(children), returned=True, replay_preview=True,
                    saved_return=True)
    if task == "sequence-voice":
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            audio = synthesize(sample, "open chrome and visual studio code", "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        check(draft.text == "Open Chrome and VS Code", "pair recognition")
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(not children and not panel.busy and not panel.automatic_action(), "implicit startup permission")
        panel.launch_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(len(children) == len(requested) == 2 and panel.summary.cget("text") == "Verified 2 apps",
              "pair startup " + panel.detail.cget("text"))
        return dict(spoken=True, verified=2, dry_run=True)
    if task == "sequence-ai":
        panel.checkbox.invoke()
        wait()
        panel.launch_toggle.invoke()
        panel.text.set("Open downloads in Chrome then where can I change the keys for commands in VS Code?")
        check(panel.navigation_action() == "Run tools", "unrecognized AI route")
    original = run.emit

    def emit(row):
        original(row)
        if task in ("sequence-stop", "sequence-remaining") and row["event"] == "browser_navigation":
            panel.stop.set()

    with patch.object(run, "emit", side_effect=emit):
        panel.open_button.invoke()
        wait()
    check(not panel.work.pid and not panel.work.check, "leaked connection")
    keys = [e["action"] for e in run.events if e["event"] in ("browser_navigation", "editor_navigation")
            and e["status"] in ("present", "opened")]
    if not keys or keys[0] != "downloads":
        windows = dict(lab.windows(desk, children[0].pid)) if children else {}
        reached = bool(requested and windows.get(requested[0], "").startswith("Download history"))
        raise RuntimeError(f"missing first step, windows={len(windows)}, downloads_title={reached} " +
                           panel.detail.cget("text"))
    check(dict(lab.windows(desk, children[0].pid))[requested[0]].startswith("Download history"), "wrong page")
    if task in ("sequence-stop", "sequence-remaining"):
        check(keys == ["downloads"] and len(children) == len(requested) == 1 and panel.stop.is_set(),
              "second application started after stop")
        check(panel.summary.cget("text") == "Stopped after 1 of 2 apps", "interruption summary")
        if task == "sequence-stop":
            return dict(stopped_after=keys, second_started=False)
        check(panel.remaining_button.winfo_manager() and panel.remaining_button.cget("text") == "Review remaining steps"
              and not panel.work.app_replay, "missing review or unsafe replay")
        panel.remaining_button.invoke()
        wait()
        check(panel.text.get() == "Open VS Code then Open Search then Open Problems"
              and len(children) == len(requested) == 1 and not panel.remaining_button.winfo_manager(),
              "review repeated Chrome or started the editor")
        # The click returns focus to the panel on a real desktop.
        requested.clear()
        panel.open_button.invoke()
        wait()
        completed = [e["action"] for e in run.events if e["event"] in ("browser_navigation", "editor_navigation")
                     and e["status"] in ("present", "opened")]
        check(completed == ["downloads", "find", "problems"] and len(children) == 2 and len(requested) == 1,
              "wrong remaining steps " + str(completed) + panel.detail.cget("text"))
        check_code(requested[0], children[1].pid, "problems")
        return dict(stopped_after=keys, second_started_before_approval=False, verified=completed)
    expected = ["downloads", "bindings"] if task == "sequence-ai" else ["downloads", "find", "problems"]
    check(keys == expected and len(children) == len(requested) == 2, "actions "+str(keys)+" "+panel.detail.cget("text"))
    check(panel.summary.cget("text") == "Verified 2 apps", "result")
    check_code(requested[1], children[1].pid, expected[-1])
    if task == "sequence-late":
        return dict(verified=keys, starts=len(children), late_window_reused=True)
    if task == "sequence-focus":
        handles = requested.copy()
        requested.clear()
        panel.voice_draft(draft)
        wait()
        check(not requested and not panel.allow_start.get() and panel.navigation_action() == "Switch app"
              and "No startup" in panel.detail.cget("text"), "switch preview " + panel.detail.cget("text"))
        panel.auto_toggle.invoke()
        panel.voice_draft(draft)
        wait()
        check(requested == handles[:1], "voice switch " + panel.detail.cget("text"))
        requested.clear()
        panel.shortcut(0)
        found = False
        for group in panel.switch_menu.winfo_children():
            for i in range(group.index("end")+1):
                if group.entrycget(i, "label") == "Visual Studio Code":
                    group.invoke(i)
                    found = True
        check(found and panel.text.get() == "Switch to Visual Studio Code" and not requested and not panel.busy,
              "app picker should only preview")
        panel.open_button.invoke()
        wait()
        check(requested == handles[1:] and len(children) == 2 and
              panel.summary.cget("text") == "Switched to Visual Studio Code", "editor switch " + panel.detail.cget("text"))
        check_code(handles[1], children[1].pid, "problems")
        requested.clear()
        panel.text.set("Switch to VS Code then open Explorer then open Source Control")
        panel.preview()
        check(panel.navigation_action() == "Switch and open" and not requested and not panel.busy,
              "switch tools preview " + panel.detail.cget("text"))
        panel.open_button.invoke()
        wait()
        opened = [e["action"] for e in run.events if e["event"] == "editor_navigation"
                  and e["status"] in ("opened", "present")]
        check(requested == handles[1:] and len(children) == 2 and opened[-2:] == ["explorer", "scm"],
              "switch tools " + panel.detail.cget("text"))
        check_code(handles[1], children[1].pid, "scm")
        requested.clear()
        panel.auto_toggle.invoke()
        panel.voice_draft(browser_draft)
        wait()
        check(not requested and panel.navigation_action() == "Switch and open", "tool speech preview")
        panel.auto_toggle.invoke()
        panel.voice_draft(browser_draft)
        wait()
        check(requested == handles[:1] and
              dict(lab.windows(desk, children[0].pid))[handles[0]].startswith("Extensions"),
              "Chrome voice navigation " + panel.detail.cget("text"))
        requested.clear()
        panel.voice_draft(editor_draft)
        wait()
        check(requested == handles[1:] and len(children) == 2 and not panel.session.router,
              "editor voice navigation " + panel.detail.cget("text"))
        check_code(handles[1], children[1].pid, "problems")
        requested.clear()
        panel.text.set("Open Downloads in Edge or Chrome then open Search in VS Code")
        panel.preview()
        check(panel.navigation_action() == "Run choice" and not requested and not panel.busy,
              "choice preview " + panel.detail.cget("text"))
        panel.open_button.invoke()
        wait()
        check(requested == handles and len(children) == 2 and
              dict(lab.windows(desk, children[0].pid))[handles[0]].startswith("Download history"),
              "app fallback " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
        check_code(handles[1], children[1].pid, "find")
        requested.clear()
        panel.text.set("Open Extensions in my browser then open Problems")
        panel.preview()
        check(panel.navigation_action() == "Run choice" and not requested, "discovery preview")
        panel.open_button.invoke()
        wait()
        check(requested == handles and len(children) == 2 and not panel.session.router and
              dict(lab.windows(desk, children[0].pid))[handles[0]].startswith("Extensions"),
              "discovery " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
        check_code(handles[1], children[1].pid, "problems")
        requested.clear()
        panel.text.set("Open Extensions in a running app then open Problems")
        panel.preview()
        panel.open_button.invoke()
        wait()
        check(not requested and panel.summary.cget("text") == "Which app?",
              "ambiguous discovery " + panel.detail.cget("text"))
        check(panel.tool_options.winfo_ismapped() and set(panel.tool_offer[1]) == {"chrome", "code"},
              "missing tool choices")
        panel.text.set("Open Extensions in a running app then open Search")
        panel.tool_buttons["chrome"].invoke()
        check(not panel.tool_offer and not panel.busy and not requested, "edited draft retained old choices")
        panel.open_button.invoke()
        wait()
        panel.tool_buttons["chrome"].invoke()
        wait()
        check(requested == handles and len(children) == 2 and not panel.session.router and
              dict(lab.windows(desk, children[0].pid))[handles[0]].startswith("Extensions"),
              "choice continuation " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
        check_code(handles[1], children[1].pid, "find")
        return dict(spoken=True, switches=5, fallback=["chrome", "code"], discovered=["extensions", "problems"],
                    chosen="chrome",
                    extra_starts=0, tools=opened[-2:],
                    spoken_tools=["extensions", "problems"])
    if task == "sequence-ai":
        model = panel.session.router.row["selected_model"]
        requested.clear()
        panel.replay.invoke()
        check(panel.text.get() == "Open Downloads in Chrome then Open Keyboard Shortcuts in VS Code"
              and not panel.busy and not requested, "unsafe replay draft")
        with patch.object(panel.session, "model_call", side_effect=RuntimeError("repeated inference")):
            panel.open_button.invoke()
            wait()
        check(panel.summary.cget("text") == "Verified 2 apps" and len(children) == len(requested) == 2,
              "replay failed " + panel.detail.cget("text"))
        check_code(requested[1], children[1].pid, "bindings")
        return dict(verified=keys, model=model, replay_without_model=True)
    if task == "sequence-discovery-ai":
        from benchmarks.cursor_preview_lab import children as widgets
        from tkinter import Button
        panel.tour()
        panel.root.update()
        for caption in ("Preview example", "Start sample", "Stop sample", "Next", "Check local AI",
                        "Enable local AI in Ask"):
            deadline = time.monotonic() + 65
            while True:
                panel.root.update()
                dialog = panel.root.grab_current()
                check(dialog and not panel.ai.get(), "unexpected activation")
                buttons = [b for b in widgets(dialog) if isinstance(b, Button) and b.winfo_ismapped()
                           and b.cget("text") == caption]
                if buttons:
                    button, = buttons
                    button.invoke()
                    break
                check(time.monotonic() < deadline, "missing setup action " + caption)
                time.sleep(.03)
        wait()
        check(panel.ai.get() and not panel.root.grab_current(), "tour did not enable AI")
        handles = requested.copy()
        requested.clear()
        panel.text.set("Where can I change the folder for downloads in a running app "
                       "then show me files with pending Git edits?")
        panel.preview()
        check(panel.navigation_action() == "Run choice" and not panel.busy and not requested,
              "local tool discovery preview " + panel.detail.cget("text"))
        offset = len(run.events)
        with patch.object(panel.session, "model_call", wraps=panel.session.model_call) as calls:
            panel.open_button.invoke()
            wait()
        actions = [e["action"] for e in run.events[offset:] if e["event"] in
                   ("browser_navigation", "editor_navigation") and e["status"] in ("present", "opened")]
        check(calls.call_count == 1 and requested == handles and len(children) == 2 and
              actions == ["downloadprefs", "scm"] and panel.summary.cget("text") == "Verified 2 apps",
              "app discovery " + str(actions) + " " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
        check_code(requested[1], children[1].pid, "scm")
        return dict(verified=keys, model=panel.session.router.row["selected_model"], discovered=actions,
                    discovery_calls=calls.call_count, tour_activation=True)
    # Return the simulated foreground to the panel for a fresh request.
    handles = requested.copy()
    requested.clear()
    panel.text.set("Open Explorer in VS Code then open Task Manager in Chrome")
    panel.open_button.invoke()
    wait()
    check(requested == handles[::-1] and len(children) == 2, "reuse " + panel.detail.cget("text"))
    check(panel.summary.cget("text") == "Verified 2 apps", "second result")
    check_code(handles[1], children[1].pid, "explorer")
    check("Task Manager - Google Chrome" in dict(lab.windows(desk, children[0].pid)).values(), "missing task window")
    return dict(verified=keys, reused=["explorer", "tasks"], starts=len(children))


def exercise_start(name, home, job, task):
    bar_test = task == "command-bar"
    if bar_test:
        task = "app"
    trace = task == "chrome-trace"
    motion = trace or task == "chrome-motion"
    shortcut = task == "chrome-shortcut"
    if motion or shortcut:
        task = "chrome"
    previous_view = task == "previous-view"
    if previous_view:
        task = "follow-ai"
    check(branch().startswith("lab/") and task in ("chrome","msedge","code","app","stop","ai","follow-ai","pcbnew","eeschema",
                                                "puzzle-chrome", "puzzle-msedge", "fresh-chrome", "fresh-msedge", "fresh-patterns-msedge", "fresh-chain-chrome",
                                                "fresh-proof-chrome",
                                                "image-chrome", "image-msedge", "image-mixed-chrome",
                                                "image-screen-chrome", "image-screen-msedge",
                                                "store-voice", *SEQUENCES), "lab request")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab required")
    if task == "store-voice":
        # Store activation may escape a private desktop. Only resolve registrations
        # and recognize synthesized audio here. Never invoke the activation broker.
        from skyfall import app_sequence, store_apps
        check(not store_apps._input_desktop(), "Store activation must be blocked on a private desktop")
        run = Run()
        desktop = named_window.Desktop()
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            for words, apps in (("open paint", ["mspaint"]), ("open notepad", ["notepad"]),
                                ("open paint and notepad", ["mspaint", "notepad"])):
                audio = synthesize(sample, words, "Zira")
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="named")
                check(draft.text and draft.text.lower() == words, "unexpected draft for " + words)
                if len(apps) == 1:
                    check(launch.request(draft.text) == (apps[0], ""), "wrong application")
                    with launch.executable(apps[0], desktop) as path:
                        check(path.name == apps[0]+".exe", "wrong package")
                else:
                    check([s.app for s in app_sequence.parse(draft.text)] == apps, "wrong sequence")
        run.finish(False)
        return "two registrations and three voice requests verified without activation"
    scan = task.startswith("image-")
    fresh = scan or task.startswith("fresh-")
    generated = []
    puzzle = fresh or task.startswith("puzzle-")
    app = task.rsplit("-", 1)[-1] if puzzle else {"app": "chrome", "stop": "chrome", "ai": "code", "follow-ai": "code"}.get(task, task)
    kicad = app in ("pcbnew", "eeschema")
    if kicad or task in DESIGN:
        from benchmarks.kicad_lab import observe
        # Seed a local first-run profile before the cold launch. The product
        # itself never accepts a setup prompt or dismisses any dialogs.
        observe(name, home, False, schematic=app == "eeschema", exercise=lambda *_: True)
    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    desktop = named_window.Desktop()
    requested, children, images = [], [], []
    apps = ("chrome", "code") if task in SEQUENCES else (app,)
    if task in SWITCH_TASKS:
        apps = SWITCH_TASKS[task]
    if task in INSPECTIONS:
        apps = INSPECTIONS[task][1]
    profiles = {key: home/key if task in SEQUENCES else home for key in apps}
    if task in DESIGN:
        apps = ("code", "pcbnew")
        profiles = {"code": home/"code", "pcbnew": home}
        config["ollama"].update(panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    flags = {key: profile_flags(key, path, name, hidden_bar=task == "sequence-recover") for key, path in profiles.items()}
    if task in ("sequence-focus", "sequence-choice-start"):
        # An inactive lab desktop is always occluded. Keep Chrome rendering
        # the document so its URL is available to the normal UIA verifier.
        flags["chrome"].insert(0, "--disable-backgrounding-occluded-windows")
    if task in SWITCH_TASKS:
        config["ollama"].update(panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
        for key in apps:
            flags[key].insert(0, "--disable-backgrounding-occluded-windows")
        default = profiles["chrome"] / "blank" / "Default"
        default.mkdir()
        with (default / "Preferences").open("x", encoding="utf8") as output:
            json.dump({"download": {"prompt_for_download": False}}, output)
    if task in ("sequence-routines", "sequence-permission-ai"):
        default = profiles["chrome"] / "blank" / "Default"
        default.mkdir()
        with (default / "Preferences").open("x", encoding="utf8") as output:
            json.dump({"profile": {"default_content_setting_values": {"media_stream_mic": 2}}}, output)
        flags["chrome"].insert(0, "--disable-backgrounding-occluded-windows")
    if task in ("sequence-tabs-ai", "sequence-permission-ai"):
        config["ollama"].update(panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    if task in ("sequence-rank-review", "sequence-rank-edge", "sequence-switch-rank"):
        flags[apps[-1]].extend("data:text/html,<title>Sample"+label+"</title>" for label in "ABC")
    if task in ("sequence-memory", "sequence-edge-memory", "sequence-tabs-ai", "sequence-review"):
        flags[apps[-1]].extend(["data:text/html,<title>SampleA</title>", "data:text/html,<title>SampleB</title>"])
    if task in ("sequence-memory", "sequence-edge-memory"):
        # Keep the Settings document exposed on the inactive test desktop.
        flags[apps[-1]].insert(0, "--disable-backgrounding-occluded-windows")
    if task in ("sequence-cpu", "sequence-edge-cpu"):
        # Isolated tab with a bounded CPU pulse. No page resources or network access.
        from base64 import b64encode
        page = (b"<title>SampleBusy</title><script>const until=performance.now()+18000;"
                b"function pulse(){const t=performance.now();if(t>=until)return;"
                b"while(performance.now()-t<12){}setTimeout(pulse,20)}pulse()</script>")
        flags[apps[0]].extend(["--disable-background-timer-throttling", "data:text/html,<title>SampleIdle</title>",
                               "data:text/html;base64," + b64encode(page).decode("ascii")])
    if task in ("sequence-return", "sequence-return-view"):
        # Chrome cannot actually become foreground on an inactive desktop.
        flags["chrome"].insert(0, "--disable-backgrounding-occluded-windows")

    if motion:
        flags["chrome"].insert(0, "--disable-backgrounding-occluded-windows")
        run.motion = "standard"
    with ExitStack() as stack, closing(Session(config, run)) as session:
        if motion:
            from benchmarks.chrome_motion import recorder
            stack.enter_context(recorder(run, desk, name, children, trace))
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)
        root.update()
        origin = root.winfo_id()
        renderers, senders = [], []
        surfaces, locations = set(), {}

        class ObservePointer(subprocess.Popen):
            def __init__(self, args, *extra, **options):
                super().__init__(args, *extra, **options)
                if not isinstance(args, list):
                    return
                if args[1:2] == ["pointer"]:
                    renderers.append(self)
                elif options.get("env", {}).get("OCU_POINTER_STREAM"):
                    senders.append(args[3])

        if task in ("sequence-cpu", "sequence-edge-cpu"):
            browser = "Chrome" if apps[0] == "chrome" else "Edge"
            phrase = f"Which {browser} tabs use the most CPU and memory"
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                audio = synthesize(sample, phrase.lower(), "Zira")
                combined_draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                            Event(), ask=True, browser="named")
                follow_audio = synthesize(sample, "what about memory", "Zira")
                follow_draft = transcribe(engine, lambda: nullcontext(chunks(follow_audio, False)), False, DEFAULTS,
                                         Event(), ask=True, browser="named")
                rank_audio = synthesize(sample, "show the top three", "Zira")
                rank_draft = transcribe(engine, lambda: nullcontext(chunks(rank_audio, False)), False, DEFAULTS,
                                        Event(), ask=True, browser="named")
            check(rank_draft.text == "Show the top three" and not rank_draft.review_only, "ranking speech")
            check(follow_draft.text == "What about memory" and not follow_draft.review_only, "follow speech")
            check(combined_draft.text == phrase and not combined_draft.review_only, "combined speech")

        if task == "follow-ai":
            follow_drafts = []
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                phrases = ["Now show me the files changed with Git",
                           "Now show me the files changed with Git then open Output",
                           "Now show me compiler warnings"]
                if previous_view:
                    phrases.append("Now open the previous view")
                for phrase in phrases:
                    audio = synthesize(sample, phrase.lower(), "Zira")
                    heard = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named",
                                       routine_names=tuple("A"*31+c for c in "abcdefghijkl"))
                    check(heard.text == phrase and not heard.review_only, "follow-up recognition "+str(heard.text))
                    follow_drafts.append(heard)

        if task in ("app", "code"):
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                audio = synthesize(sample, "now open extensions", "Zira")
                next_draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                        Event(), ask=True, browser="named")
            check(next_draft.text == "Now open extensions" and not next_draft.review_only, "follow-up speech")

        if task in ("sequence-review", "sequence-stop"):
            stack.enter_context(patch.object(subprocess, "Popen", ObservePointer))

        def wait(target=panel):
            until = time.monotonic()+65
            while target.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < until, "app timeout")
                root.update()
                if renderers and senders and renderers[-1].poll() is None:
                    owner = renderers[-1].pid
                    positions = lab.layers(desk, owner)
                    if positions:
                        surfaces.update((owner, h) for h, _ in lab.windows(desk, owner)
                                        if lab.user.GetWindowLongW(h, -20) & 0x8080020 == 0x8080020)
                        locations.setdefault((owner, senders[-1]), set()).update(positions)
                time.sleep(.008 if renderers else .02)
            root.update()

        def activate(hwnd):
            lab.isolated(desk, name)
            check(any(h == hwnd and pid == child.pid for child, image in zip(children, images, strict=True)
                      for h,pid,_ in owned(desk, job, image)), "wrong focus request")
            if task in ("sequence-return", "sequence-return-view", "sequence-switch-edge"):
                # Emulate the foreground z-order change on the private desktop only.
                lab.user.SetWindowPos.argtypes = [lab.w.HWND, lab.w.HWND, *([lab.c.c_int]*4), lab.w.UINT]
                check(lab.user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0013), "private z-order")
            requested.append(hwnd)
            return True

        def private_launch(args, **options):
            lab.isolated(desk, name)
            check(args[0] == options["executable"] and not options["shell"], "unsafe handoff")
            exe = Path(args[0])
            if puzzle:
                from skyfall.sudoku import sheet
                from benchmarks.sudoku_lab import SECOND
                private = "--incognito" if app == "chrome" else "--inprivate"
                if fresh:
                    check(not children and len(generated) == 1 and args[1:] ==
                          [private, "--new-window", sheet(generated[0])], "wrong fresh puzzle arguments")
                else:
                    check(len(children) < 3 and args[1:] == [private, "--new-window",
                          sheet(SECOND) if len(children) == 1 else sheet()], "wrong practice arguments")
                key = app
                # On the last launch, substitute a different legitimate offline
                # board. A matching browser and page template cannot authorize it.
                page = sheet(SECOND) if len(children) == 2 else args[-1]
                # Chromium can suspend the UIA document on a hidden desktop
                # after loading the offline sheet. Only the lab sets this flag.
                command = [exe, *flags[key][:-1], "--disable-backgrounding-occluded-windows", private, page]
            else:
                check(len(children) < len(apps) and len(args) == 1, "duplicate or arguments")
                key = apps[len(children)]
                command = [exe, *flags[key]]
            check(exe.stem.lower() == key and exe.is_file() and
                  (key != "code" or not (exe.parent/"data").exists()), "wrong executable")
            home = profiles[key]
            images.append(exe)
            # The only executable comes from the production signature gate.
            # Replace the normal profile and launch on the explicitly inactive desktop.
            env = {k: v for k,v in options["env"].items() if k.upper() in
                   ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
            env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(home/"tmp"), TMP=str(home/"tmp"),
                       HOME=str(home), USERPROFILE=str(home), APPDATA=str(home/"roaming"), LOCALAPPDATA=str(home/"local"),
                       HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
            if key in ("pcbnew", "eeschema"):
                for key in ("APPDATA","LOCALAPPDATA","TEMP","TMP","USERPROFILE","HOME",
                            "KICAD_CONFIG_HOME","KICAD_DOCUMENTS_HOME","KICAD_CACHE_HOME"):
                    check((home/key).is_dir(), "profile directory")
                    env[key] = str(home/key)
                env["PATH"] = str(exe.parent)+";"+env["PATH"]
                env["PYTHONNOUSERSITE"] = "1"
            with patch.dict(os.environ, env, clear=True):
                child = stack.enter_context(lab.launch(desk, name, command, home))
            children.append(child)
            if motion:
                # Let the new browser finish resizing before sampling its toolbar.
                until = time.monotonic() + 6
                while not lab.windows(desk, child.pid):
                    check(time.monotonic() < until, "missing lab Chrome window")
                    time.sleep(.05)
                time.sleep(1)
            if task == "stop":
                panel.stop.set()
            return child

        desktop.activate = activate
        stack.enter_context(patch.object(named_window, "Desktop", return_value=desktop))
        task_focus = []
        interrupted_read = Event()

        def sample_input():
            if interrupted_read.is_set() and not requested:
                return 71, origin
            # No physical activation on an inactive desktop. Simulate Windows
            # moving focus to the real new native Task Manager as soon as it appears.
            if task in ("sequence-cpu", "sequence-edge-cpu", "sequence-cpu-stop", "sequence-tabs-ai",
                        "sequence-rank-review", "sequence-rank-edge", "sequence-switch-rank") and requested and children:
                title = "Browser Task Manager" if apps[-1] == "msedge" else "Task Manager - Google Chrome"
                for hwnd, caption in lab.windows(desk, children[-1].pid):
                    if caption == title:
                        if not task_focus:
                            task_focus.append(hwnd)
                        return (71 if task == "sequence-cpu-stop" or interrupted_read.is_set() else 70), hwnd
            return 70, requested[-1] if requested else origin

        stack.enter_context(patch("skyfall.interruption.input_reader", return_value=sample_input))
        stack.enter_context(patch.object(launch, "subprocess", SimpleNamespace(
            DEVNULL=subprocess.DEVNULL, Popen=private_launch)))
        if task == "sequence-late":
            original_start = launch._start_checked

            def late_start(key, desktop, path, boundary, stop, verify_source):
                if key == "code":
                    # Simulate VS Code finishing an independent launch after
                    # preflight. Use only the disposable profile and desktop.
                    child = launch._spawn(path)
                    launch._wait(desktop, key, path, {child.pid}, boundary, stop)
                return original_start(key, desktop, path, boundary, stop, verify_source)

            stack.enter_context(patch.object(launch, "_start_checked", late_start))
        try:
            check(not panel.allow_start.get() and panel.launch_toggle.winfo_ismapped(), "initial permission")
            if bar_test:
                from skyfall.desktop_bar import DesktopBar
                from skyfall.parakeet_cpu import recognizer
                from skyfall import store_apps
                check(not store_apps._input_desktop(), "private desktop only")
                bar = DesktopBar(panel, mic=False)
                root.update()
                bar.user.GetForegroundWindow = lambda: bar.hwnd
                check(bar.frame.winfo_ismapped() and not panel.body.winfo_ismapped(), "bar layout")
                check(root.winfo_width() == bar.width and root.winfo_height() == bar.height,
                      f"unexpected bar size {root.winfo_width()}x{root.winfo_height()}")
                from benchmarks.bar_capture import capture
                import ctypes as native
                gdi = native.WinDLL("gdi32")
                gdi.CreateRectRgn.restype = native.c_void_p
                region = native.c_void_p(gdi.CreateRectRgn(0, 0, 1, 1))
                try:
                    check(bar.user.GetWindowRgn(native.c_void_p(bar.hwnd), region) > 1, "window clip")
                    check(not gdi.PtInRegion(region, 0, 0) and
                          gdi.PtInRegion(region, bar.width//2, bar.height//2), "pill corner")
                finally:
                    gdi.DeleteObject(region)
                bar.muted, bar.listening = False, True
                bar.refresh_icon()
                root.update_idletasks()
                capture(bar, run.directory / "desktop-bar.bmp")
                bar.muted, bar.listening = True, False
                check(bar.gear.winfo_x() + bar.gear.winfo_width() < bar.entry.winfo_x(), "left settings")
                bar.gear.invoke()
                root.update()
                check(bar.options.winfo_ismapped(), "settings")
                bar.gear.invoke()
                root.update()
                check(not bar.options.winfo_ismapped() and root.winfo_height() == bar.height, "collapse settings")
                # Inject only synthesized audio. Never start a real microphone on the lab desktop.
                from skyfall.parakeet_cpu import utterances
                bar.available = lambda: bar.ticket is not None
                bar.mic.invoke()
                check(bar.direct and not bar.muted, "one-click conversation")
                ticket = bar.ticket = Event()
                with compiled_helper(run, "SpeechSample") as sample, recognizer(Path("artifacts/runs/parakeet-cpu"), Event()) as decode:
                    audio = b"".join(synthesize(sample, phrase, "Zira") + bytes(32000)
                                     for phrase in ("open paint", "draw a house"))
                    frames = (audio[i:i+640] for i in range(0, len(audio)-639, 640))
                    spoken = [decode(data) for data in utterances(frames, ticket, lambda _: None)]
                    check(len(spoken) == 2, "continuous transcription " + str(spoken))
                    # The private desktop cannot activate Store apps. Test the real
                    # transcription queue here, independently of the live desktop.
                    def dispatch(text, origin, signal):
                        check(origin == bar.hwnd and not signal.is_set(), "command origin")
                        if text.casefold() == "open paint":
                            return "Paint is open", ""
                        check(text.casefold() == "draw a house", "second transcript")
                        return "Drawing requested", ""
                    with patch.object(bar.agent, "run", side_effect=dispatch) as agent:
                        bar.events.put((ticket, "text", spoken[0]))
                        bar.poll()
                        bar.user.GetForegroundWindow = lambda: 77
                        bar.events.put((ticket, "text", spoken[1]))
                        bar.poll()
                        check(bar.followups and bar.ticket is ticket, "follow-up during work")
                        wait()
                        bar.poll()
                        wait()
                        bar.poll()
                        check(agent.call_count == 2, "expected two plans")
                        check(panel.summary.cget("text") == "Drawing requested", "command not recognized " + str(spoken))
                        check(bar.direct and bar.ticket is ticket, "conversation lost")
                        bar.direct_until = 0
                        bar.events.put((ticket, "text", "Open Paint"))
                        bar.poll()
                        check(not bar.direct and not panel.busy, "idle must require wake")
                        bar.events.put((ticket, "text", "Hey cursor"))
                        bar.poll()
                        check(bar.direct, "wake to resume")
                        bar.mic.invoke()
                        check(bar.muted and ticket.is_set(), "mute")
                        bar.user.GetForegroundWindow = lambda: bar.hwnd
                # The inactive desktop cannot gain foreground. Its Chrome window is real.
                def foreground():
                    for child in children:
                        for pid, hwnd, _ in desktop.roots(named_window.CHROMIUM):
                            if pid == child.pid:
                                return 99, hwnd
                    return 70, bar.hwnd
                def chrome(text, origin, signal):
                    check(text == "Open Chrome", "Chrome request")
                    return launch.open_only("chrome", origin, signal) + " is open", ""
                with patch.object(launch, "input_boundary", foreground), patch.object(bar.agent, "run", chrome):
                    bar.poll()
                    bar.text.set("Open Chrome")
                    bar.mic.invoke()
                    wait()
                    check(len(children) == 1 and panel.summary.cget("text") == "Chrome is open",
                          "Chrome launch " + panel.detail.cget("text"))
                bar.lifetime.set()
                return dict(synthetic_paint=True, continuous_house=True, store_activation=False, chrome=True, mic=False)
            if puzzle:
                from skyfall import puzzle_window
                from benchmarks.sudoku_lab import named_puzzle
                stack.enter_context(patch.object(puzzle_window, "subprocess", SimpleNamespace(
                    DEVNULL=subprocess.DEVNULL, Popen=private_launch, CREATE_NO_WINDOW=subprocess.CREATE_NO_WINDOW)))
                if scan:
                    from benchmarks.sudoku_lab import image_puzzle
                    return image_puzzle(panel, app, children, requested, wait, generated, home,
                                        mixed=task == "image-mixed-chrome", screen=task.startswith("image-screen-"))
                if fresh:
                    from benchmarks.sudoku_lab import fresh_puzzle
                    return fresh_puzzle(panel, app, children, requested, run, wait, generated,
                                        patterns=task == "fresh-patterns-msedge", chain=task == "fresh-chain-chrome",
                                        proof=task == "fresh-proof-chrome")
                return named_puzzle(panel, app, children, requested, run, wait,
                                    lambda: owned(desk, job, images[0]))
            if task == "sequence-guide":
                return guide_trial(panel, children, requested, desk, wait)
            if task == "sequence-file-ai":
                return inferred_file(panel, children, requested, run, desk, wait, home)
            if task == "sequence-files":
                return file_sequence(panel, children, requested, run, desk, wait, home)
            if task in SWITCH_TASKS:
                return switch_plan(panel, children, requested, run, wait, task, desk)
            if task == "sequence-permission-ai":
                return permission_plan(panel, children, requested, run, wait)
            if task == "sequence-routines":
                return routine_trial(panel, children, requested, run, desk, wait, home/"routine-data")
            if task in SEQUENCES:
                if task in ("sequence-cpu", "sequence-edge-cpu", "sequence-cpu-stop"):
                    from inspect import signature
                    from skyfall import nav_process
                    from skyfall.windows import bundled_helpers
                    original_run = nav_process.run
                    legacy = bundled_helpers() and "on_task" not in signature(original_run).parameters
                    reports, grants, timings = [], [], []

                    def observe_open(args, **kwargs):
                        reports.append(args[4])
                        if legacy:
                            return original_run(args, **kwargs)
                        started = time.perf_counter()
                        authorize = kwargs["on_task"]
                        def grant(receipt):
                            authorize(receipt)
                            grants.append(time.perf_counter())
                        kwargs["on_task"] = grant
                        reply = original_run(args, **kwargs)
                        if grants:
                            timings.append((round(1000 * (grants[0] - started)),
                                            round(1000 * (time.perf_counter() - grants[0]))))
                        return reply

                    with patch.object(nav_process, "run", observe_open):
                        result = sequence(panel, task, children, requested, run, desk, wait)
                    if task == "sequence-cpu-stop":
                        check(task_focus and not grants and reports == (["tasks"] if legacy else ["opentabcpu"]),
                              "input did not interrupt before measurement")
                        return dict(result, grants=len(grants))
                    if legacy:
                        check(reports == ["tasks", "tabcpu"], "unexpected installed helpers " + str(reports))
                    else:
                        check(len(grants) == len(timings) == 1 and reports == ["opentabcpu"],
                              "expected a single gated task report " + str(reports))
                        result.update(open_ms=timings[0][0], after_grant_ms=timings[0][1])
                    result["open_and_read_helpers"] = len(reports)
                else:
                    result = sequence(panel, task, children, requested, run, desk, wait)
                if task in ("sequence-cpu", "sequence-edge-cpu"):
                    check(task_focus and task_focus[0] != requested[-1], "missing Task Manager focus transfer")
                    result["task_focus"] = True
                    # Simulate returning to Ask with the browser and its real
                    # Task Manager still open. A second question must reuse it.
                    requested.clear()
                    browser = "Chrome" if apps[0] == "chrome" else "Edge"
                    panel.replay.invoke()
                    check(panel.text.get() == f"Which {browser} tab uses the most CPU?" and not panel.busy
                          and not requested, "metric replay")
                    timers = []
                    def timed_read(args, **kwargs):
                        before = time.perf_counter()
                        try:
                            return original_run(args, **kwargs)
                        finally:
                            timers.append((args[4], round(1000 * (time.perf_counter() - before))))
                    started = time.perf_counter()
                    with patch.object(nav_process, "run", timed_read):
                        panel.voice_draft(follow_draft)
                        wait()
                    check([mode for mode, _ in timers] == ["pairedmemory"], "duplicate follow-up helper")
                    result["read_helpers_ms"] = timers.copy()
                    result["memory_ms"] = round(1000 * (time.perf_counter() - started))
                    check(len(children) == 1 and requested == task_focus and
                          "MiB" in panel.detail.cget("text") and "PID" in panel.detail.cget("text"),
                          "repeat lookup failed " + panel.detail.cget("text")[-110:])
                    check("Check both again" in panel.detail.cget("text"), "follow-up hint")
                    result["reuse"] = result["spoken_follow_up"] = True
                    requested.clear()
                    panel.voice_draft(rank_draft)
                    wait()
                    detail = panel.detail.cget("text")
                    check(requested == task_focus and len(children) == 1 and detail.count("MiB") >= 2
                          and "visible tab readings" in detail and not session.router
                          and panel.work.app_replay == f"Which three {browser} tabs use the most memory?",
                          "ranked follow-up " + detail[-160:])
                    panel.replay.invoke()
                    check(panel.text.get() == panel.work.app_replay and not panel.busy, "ranking replay")
                    requested.clear()
                    panel.open_button.invoke()
                    wait()
                    detail = panel.detail.cget("text")
                    check(requested == task_focus and detail.count("MiB") >= 2 and len(children) == 1
                          and "SampleBusy" not in detail and "SampleIdle" not in detail, "ranking replay result")
                    result["ranked_memory_rows"] = detail.count("MiB")
                    requested.clear()
                    # The earlier launch grant is for explicit startup commands.
                    # Exercise the hands-free running-window path with it off.
                    check(panel.allow_start.get(), "missing startup permission")
                    panel.launch_toggle.invoke()
                    timers.clear()
                    expected = ["taskpair", "existingboth"] if legacy else ["locateboth"]
                    with (patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")),
                          patch.object(nav_process, "run", timed_read)):
                        started = time.perf_counter()
                        panel.voice_draft(combined_draft)
                        wait()
                        result["combined_ms"] = round(1000 * (time.perf_counter() - started))
                    check([mode for mode, _ in timers] == expected, "combined helpers " + str(timers))
                    result["combined_helpers"] = len(timers)
                    detail = panel.detail.cget("text")
                    check(len(children) == 1 and requested == task_focus and detail.count("PID") == 2
                          and "% CPU" in detail and "MiB" in detail, "combined lookup failed " + detail[-160:])
                    check("SampleBusy" not in detail + str(run.events) and "SampleIdle" not in detail + str(run.events),
                          "tab name escaped combined lookup")
                    result["combined"] = True
                    requested.clear()
                    panel.voice_draft(rank_draft)
                    wait()
                    check(not requested and "Show the top three by CPU" in panel.detail.cget("text"),
                          "ambiguous rank should ask for metric")
                    panel.text.set("Show the top three by CPU")
                    panel.open_button.invoke()
                    wait()
                    detail = panel.detail.cget("text")
                    check(requested == task_focus and "visible tab readings" in detail
                          and 1 <= detail.count("% CPU") <= 3 and len(children) == 1
                          and not session.router and "SampleBusy" not in detail and "SampleIdle" not in detail,
                          "CPU ranking " + detail[-150:])
                    result["ranked_cpu_rows"] = detail.count("% CPU")
                    requested.clear()
                    commands = []

                    class InterruptRead(subprocess.Popen):
                        def __init__(self, args, *extra, **options):
                            super().__init__(args, *extra, **options)
                            if isinstance(args, list) and args[4:5] in (["taskpair"], ["tasks"], ["existingboth"],
                                                                      ["pairedboth"], ["locateboth"]):
                                commands.append(args[4])
                                # Simulate a physical input after the read process
                                # starts. No real input is sent to either desktop.
                                if args[4] in ("pairedboth", "existingboth"):
                                    interrupted_read.set()

                    panel.text.set("Check both again")
                    with patch.object(subprocess, "Popen", InterruptRead):
                        panel.open_button.invoke()
                        wait()
                    detail = panel.detail.cget("text")
                    check(interrupted_read.is_set() and commands == ["pairedboth"]
                          and len(children) == 1 and not requested and "% CPU" not in detail
                          and "MiB" not in detail and "PID" not in detail, "reuse interruption " + str(commands))
                    result["before_focus_interrupted"] = True
                    # A new named question has no pinned manager. Preserve the
                    # separate interruption test after its focus handoff.
                    commands.clear()
                    interrupted_read.clear()
                    panel.text.set(phrase)
                    original_focus = named_window.focus_window
                    def interrupt_focus(*args, **kwargs):
                        original_focus(*args, **kwargs)
                        if not legacy:
                            check(requested == task_focus, "unclassified handoff")
                            interrupted_read.set()
                    with (patch.object(subprocess, "Popen", InterruptRead),
                          patch.object(named_window, "focus_window", interrupt_focus)):
                        panel.open_button.invoke()
                        wait()
                    detail = panel.detail.cget("text")
                    check(interrupted_read.is_set() and commands == expected
                          and len(children) == 1 and requested == task_focus and "% CPU" not in detail
                          and "MiB" not in detail and "PID" not in detail, "read interruption " + str(commands))
                    result["reuse_interrupted"] = True
                if task == "sequence-stop":
                    check(len(renderers) == 1 and senders == ["chrome"] and len(surfaces) == 1,
                          "missing pointer before stop")
                    check(renderers[0].poll() == 0 and not lab.layers(desk, renderers[0].pid), "stale pointer")
                    result.update(pointer_stopped=True)
                if task == "sequence-review":
                    # Reuse the open Task Manager on replay without another menu animation.
                    check(len(renderers) == 2 and senders == ["code", "code", "chrome", "code", "code"],
                          "unexpected pointer sequence " + str(senders))
                    first, second = (r.pid for r in renderers)
                    counts = [len(locations.get(key, ())) for key in
                              ((first, "code"), (first, "chrome"), (second, "code"))]
                    # Both editor views may already be visible. In that case there
                    # is no cursor movement to sample on the second run.
                    editor = [e["status"] for e in run.events if e["event"] == "editor_navigation"]
                    check(sum(pid == first for pid, _ in surfaces) == 1 and min(counts[:2]) >= 2
                          and sum(pid == second for pid, _ in surfaces) <= 1
                          and (counts[2] >= 2 or editor[2:] == ["present", "present"]),
                          "handoff " + str((len(surfaces), counts, editor)))
                    check(all(r.poll() == 0 and not lab.layers(desk, r.pid) for r in renderers), "pointer leaked")
                    result.update(pointer_windows=len(surfaces), positions=counts)
                return result
            panel.shortcuts[0].invoke()
            root.update()
            choices = {button.cget("text"): button for button in panel.app_choices.winfo_children()
                       if button.winfo_class() == "Button"}
            expected_choices = {item.title for item in launch.CATALOG.values()} | {
                "Downloads folder", "Documents folder", "Pictures folder", "Screenshots folder",
                "Camera Roll folder", "Saved Pictures folder", "Windows Settings", "Sound settings", "Display settings"}
            check(set(choices) == expected_choices and all(b.winfo_ismapped() for b in choices.values()), "app choices")
            size = (root.winfo_width(), root.winfo_height())
            choices["Chrome"].invoke()
            root.update()
            check(not children and panel.text.get() == "Open Chrome" and not panel.app_choices.winfo_ismapped()
                  and panel.note.winfo_ismapped()
                  and panel.navigation_action() == "Open app", "app menu should only prepare a request")
            panel.text.set("Start Chrome then run a terminal")
            check(not panel.navigation_action(), "unsupported tail")
            if shortcut:
                from benchmarks.voice_shortcut_lab import Shortcut
                from skyfall import quick_voice, voice

                # Only the notification, keyboard, physical audio source and
                # inactive desktop's foreground are simulated. Run the normal
                # speech recognizer, panel dispatch and Chrome UIA route.
                def take_focus(hwnd):
                    nonlocal origin
                    lab.isolated(desk, name)
                    popup = panel.shortcut_popup
                    check(popup.visible() and popup.hwnd() == hwnd and hwnd in dict(lab.windows(desk, os.getpid())),
                          "wrong prompt handle")
                    popup.win.focus_force()
                    origin = hwnd
                    return True

                def sound(device, hwnd, stop, update, badge=None):
                    check(hwnd == origin and not stop.is_set(), "wrong speech grant")
                    update("listening")
                    return nullcontext(chunks(audio, False))

                with compiled_helper(run, "SpeechSample") as sample:
                    audio = synthesize(sample, "open task manager in chrome", "Zira")
                key = Shortcut()
                stack.enter_context(patch.object(quick_voice, "VoiceShortcut", return_value=key))
                stack.enter_context(patch.object(quick_voice, "bring_forward", side_effect=take_focus))
                stack.enter_context(patch.object(quick_voice, "ready_for_voice", return_value=True))
                device = stack.enter_context(patch.object(voice, "microphone", side_effect=sound))
                panel.auto_toggle.invoke()
                panel.launch_toggle.invoke()
                panel.offer_voice()
                panel.shortcut_toggle.invoke()
                check(key.active and not panel.busy, "shortcut unavailable")
                root.iconify()
                root.update()
                panel.shortcut_pressed(origin)
                check(panel.busy and panel.shortcut_popup and root.state() == "iconic", "prompt not running")
            elif task in ("chrome", "app"):
                words = "open chrome" if task == "app" else "where is the task manager in chrome"
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    audio = synthesize(sample, words, "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named")
                    check(draft.text and panel.ask_mode.get(), "voice draft")
                panel.auto_toggle.invoke()
                panel.voice_draft(draft)
                wait()
                check(not children, "implicit launch permission")
                panel.launch_toggle.invoke()
                panel.voice_draft(draft)
            else:
                if task == "ai":
                    panel.checkbox.invoke()
                    wait()
                text = {"code": "Start VS Code then open Search then Problems",
                        "follow-ai": "Open Search in VS Code",
                        "msedge": "Open Edge and open privacy settings",
                        "pcbnew": "Open board statistics in KiCad",
                        "eeschema": "Open the electrical rules checker in KiCad Schematic Editor",
                        "ai": "Where can I change the keys for commands in VS Code?",
                        "stop": "Open Chrome then open task manager"}[task]
                panel.text.set(text)
                panel.launch_toggle.invoke()
                panel.preview()
                check(not children and not panel.busy, "preview launched")
                panel.open_button.invoke()
            wait()
            if shortcut:
                device.assert_called_once()
                check(panel.shortcut_popup is None and root.state() == "iconic" and not session.router,
                      "shortcut retained focus or ran a model")
                check(panel.text.get().casefold() == "open task manager in chrome", "incorrect voice command")
            actions = [e for e in run.events if e["event"] in ("application","browser_navigation","editor_navigation")]
            keys = [e.get("action", "app") for e in actions]
            check(len(children)==1, "launch "+panel.detail.cget("text"))
            check(not panel.work.pid and not panel.work.check, "stale connection")
            if task == "stop":
                check(not actions and not requested and panel.stop.is_set(), "action after stop")
                return dict(started=app, stopped=True)
            expected = {"app":["app"],"chrome":["tasks"],"msedge":["privacy"],
                        "pcbnew":["stats"],"eeschema":["erc"],
                        "code":["find","problems"],"ai":["bindings"],"follow-ai":["find"]}[task]
            check(keys == expected and all(e["status"] in ("opened","present") for e in actions),
                  str([(e.get("action"), e["status"]) for e in actions])+panel.detail.cget("text"))
            check(len(requested)==1, "no confirmed focus")
            pid = children[0].pid
            titles = dict(lab.windows(desk, pid))
            if app == "code":
                check_code(requested[0],pid,keys[-1])
            elif kicad:
                title = "Board Statistics" if app == "pcbnew" else "Electrical Rules Checker"
                check(title in titles.values(), "dialog not verified")
            elif task == "chrome":
                check("Task Manager - Google Chrome" in titles.values(), "task window")
                if shortcut:
                    return dict(shortcut=True, synthetic_speech=True, verified=keys, panel_minimized=True, model=None)
                if motion:
                    report = dict(folder=run.directory.name, verified=keys, speech=True)
                    if trace:
                        from benchmarks.chrome_motion import summarize_trace
                        report.update(summarize_trace(run.directory))
                    return report
            elif task == "msedge":
                check(titles[requested[0]].startswith("Settings"), "settings window")
            elif task == "app":
                panel.open_button.invoke()
                wait()
                check(len(children)==1 and "Switched" in panel.detail.cget("text"), "duplicate startup")
            if task in ("app", "code"):
                original = requested[0]
                requested.clear()
                panel.text.set(next_draft.text)
                panel.preview()
                check(not requested and "same window" in panel.detail.cget("text"), "follow-up preview")
                if not panel.auto_open.get():
                    panel.auto_toggle.invoke()
                with patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")):
                    panel.voice_draft(next_draft)
                    wait()
                check(requested == [original] and len(children) == 1, "wrong window " + panel.detail.cget("text"))
                if task == "code":
                    check_code(original, pid, "addons")
                    panel.text.set("Now open Source Control then Output")
                    panel.open_button.invoke()
                    wait()
                    check_code(original, pid, "scm")
                    check_code(original, pid, "output")
                    keys.extend(["addons", "scm", "output"])
                else:
                    check(dict(lab.windows(desk, pid))[original].startswith("Extensions"), "wrong browser page")
                    keys.append("extensions")
                check(len(children) == 1 and all(h == original for h in requested), "unexpected launch")
            if task == "follow-ai":
                original = requested[0]
                panel.voice_draft(follow_drafts[0])
                check(not panel.navigation_action() and "Enable local AI" in panel.detail.cget("text"),
                      "AI should be opt-in")
                panel.checkbox.invoke()
                wait()
                panel.auto_toggle.invoke()
                with patch.object(session, "model_call", side_effect=AssertionError("implicit inference")):
                    panel.voice_draft(follow_drafts[0])
                    check("Source Control" in panel.detail.cget("text"), "missing speech choices")
                check(not panel.busy and panel.auto_open.get() and panel.navigation_action() == "Open with AI"
                      and not panel.automatic_action(), "missing manual review")
                with patch.object(session, "model_call", side_effect=AssertionError("preview inference")):
                    panel.preview()
                    check(not panel.busy and all(word in panel.detail.cget("text") for word in
                          ("same window", "Explorer", "Search", "Source Control")), "scope preview")
                requested.clear()
                panel.open_button.invoke()
                wait()
                check(requested == [original] and len(children) == 1, "window " + panel.detail.cget("text"))
                check_code(original, pid, "scm")
                keys.append("scm")
                selected = session.router.row["selected_model"]
                panel.checkbox.invoke()
                wait()
                check(not panel.ai.get(), "local AI still enabled")
                with patch.object(session, "model_call", side_effect=AssertionError("repeat inference")):
                    requested.clear()  # Simulate the user returning focus to Ask.
                    if previous_view:
                        panel.text.set(follow_drafts[3].text)
                        panel.preview()
                        check("Search" in panel.detail.cget("text") and not requested, "previous view preview")
                        panel.voice_draft(follow_drafts[3])
                    else:
                        panel.text.set("Now open Search")
                        panel.open_button.invoke()
                    wait()
                    check(requested == [original], "wrong search window")
                    check_code(original, pid, "find")
                    requested.clear()
                    panel.voice_draft(follow_drafts[1])
                    check(panel.navigation_action() == "Reuse views" and not panel.automatic_action(),
                          "missing replay review")
                    check("Source Control then Output" in panel.detail.cget("text"), "wrong replay preview")
                    panel.open_button.invoke()
                    wait()
                    check_code(original, pid, "scm")
                    check_code(original, pid, "output")
                    check(len(children) == 1 and requested == [original], "wrong replay window")
                    keys.extend(["find", "scm", "output"])
                    check(panel.forget_plan_button.winfo_manager(), "forget unavailable")
                    panel.forget_plan_button.invoke()
                    check(not panel.navigation_action() and not panel.work.tool_context.choices
                          and (not previous_view or not panel.work.tool_context.views), "replay retained")
                    requested.clear()
                    panel.voice_draft(follow_drafts[2])
                    wait()
                    check(requested == [original] and len(children) == 1, "wrong automatic speech window")
                    check_code(original, pid, "problems")
                    keys.append("problems")
            panel.practice()
            wait()
            check(not panel.allow_start.get() and not panel.auto_open.get(), "start permission survived")
            return dict(started=app, verified=keys, menu=size,
                        model=selected if task == "follow-ai" else session.router.row["selected_model"] if session.router else None)
        finally:
            panel.close()
            lab.isolated(desk, name)
            for exe in set(images):
                for hwnd, _, _ in owned(desk, job, exe):
                    lab.user.PostMessageW(hwnd,0x10,0,0)
                until = time.monotonic()+4
                while owned(desk, job, exe) and time.monotonic()<until:
                    time.sleep(.05)
            for child in children:
                lab.kernel.WaitForSingleObject(child.process, 15000 if puzzle else 1500)
