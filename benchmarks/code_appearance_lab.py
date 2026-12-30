"""Real VS Code View > Appearance changes on the inactive editor lab desktop."""
from collections import Counter
from contextlib import contextmanager, nullcontext
from dataclasses import replace
import json
from pathlib import Path
import re
from threading import Event
import time
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.voice import DEFAULTS, Draft, transcribe
from skyfall.windows import compiled_helper


# Independent of the agent's labels, menu paths and readback.
OPTIONS = {
    "minimap": ("the minimap in VS Code", "editor.minimap.enabled"),
    "breadcrumbs": ("breadcrumbs", "breadcrumbs.enabled"),
    "sticky": ("sticky scroll", "editor.stickyScroll.enabled"),
    "statusbar": ("status bar", "workbench.statusBar.visible"),
}
SEED = {key: True for _, key in OPTIONS.values()}
SEED.update({"editor.tabSize": 3, "editor.lineNumbers": "relative"})
UNDO = "Undo VS Code change"
SAMPLE = b"Sample heading\n" + b"    Synthetic text\n"*96
QUESTIONS = ("Is my minimap enabled", "Are breadcrumbs visible", "Is sticky scroll on", "Is the status bar visible")


def display_speech(run, image, phrases):
    """Recognize synthetic commands through the picked window's real grammar."""
    drafts = {}
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for phrase in dict.fromkeys(phrases):
            audio = synthesize(sample, phrase.lower(), "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser=image)
            check(draft.text == phrase and draft.outcome == "draft" and not draft.review_only,
                  f"speech mismatch for {phrase} ({draft.outcome})")
            drafts[phrase] = draft
    return drafts


def exercise_options(task, home, desk, name, panel, wait, speech=None):
    from skyfall import code_appearance

    keys = tuple(OPTIONS) if task in ("options", "options-follow") else (task.removeprefix("options-"),)
    layouts = ("options-layout", "options-pair", "options-toolbar", "options-remap")
    check(task == "options-baseline" or task in layouts or all(key in OPTIONS for key in keys), "unknown appearance trial")
    work = panel.work
    session = work.session
    pid, hwnd = work.pid, work.handle
    path = home / "profile/User/settings.json"
    check(home.name == name and home.parent.parent == Path("artifacts/runs").resolve(), "lab profile required")
    statuses = []

    def snapshot():
        lab.isolated(desk, name)
        check(dict(lab.windows(desk, pid)).get(hwnd) == name and path.resolve() == path, "fixture changed")
        if task != "options-baseline":
            check((home/"view-test.txt").read_bytes() == SAMPLE, "editor sample changed")
        # Compare the write time too. Even rewriting the same value on stale undo is a failure.
        return path.stat().st_mtime_ns, json.loads(path.read_text(encoding="utf-8-sig"))

    baseline = snapshot()[1]
    check(baseline["window.title"] == name and SEED.items() <= baseline.items(), "unexpected profile defaults")
    if task == "options-baseline":
        # Compare an untouched profile with the legacy auto-update flag to detect
        # VS Code's own configuration migrations in the absence of any menu action.
        deadline = time.monotonic() + 10
        while snapshot()[1]["extensions.autoUpdate"] is False and time.monotonic() < deadline:
            time.sleep(.15)
        after = snapshot()[1]
        check(after["extensions.autoUpdate"] in (False, "off"), "unexpected auto-update setting")
        check(after == dict(baseline, **{"extensions.autoUpdate": after["extensions.autoUpdate"]}),
              "unexpected baseline change")
        check(not any(row["event"] == "code_appearance" for row in session.run.events), "baseline action")
        return dict(menu_actions=0, migrated_on_startup=after["extensions.autoUpdate"] == "off")
    check(baseline["extensions.autoUpdate"] == "off", "unexpected update policy")

    def review(text):
        before = snapshot()
        if text == UNDO:
            panel.undo.invoke()
        else:
            panel.text.set(text)
            panel.preview()
        check(panel.text.get() == text and panel.navigation_action() == "Change VS Code"
              and not panel.automatic_action() and not panel.busy and panel.open_button.winfo_manager()
              and panel.open_button.cget("text") == "Change VS Code" and "sync" in panel.detail.cget("text")
              and panel.open_button.cget("state") == "normal", "missing explicit review")
        check(snapshot() == before, "review wrote to profile")

    def submit(status, *, setting=None, visible=None):
        before = snapshot()
        start = len(session.run.events)
        panel.open_button.invoke()
        wait()
        events = [e["status"] for e in session.run.events[start:] if e["event"] == "code_appearance"]
        if events != [status]:
            after = snapshot()[1]
            applied = bool(setting and after.get(setting, True) is visible)
            check(False, f"expected {status}, got {events} applied={applied} other={after != before[1]} "
                  f"({panel.summary.cget('text')})")
        statuses.append(status)
        check(not session.router and not work.pending and not work.ticket, "unexpected authority")
        if setting is None:
            check(snapshot() == before, status + " wrote to profile")
            return
        # Persisted preferences are an independent witness. VS Code can remove an
        # explicit override when restoring the shipped default (on).
        deadline = time.monotonic() + 3
        while True:
            try:
                current = snapshot()[1]
                if current.get(setting, True) is visible:
                    break
            except (FileNotFoundError, PermissionError, json.JSONDecodeError):
                pass
            check(time.monotonic() < deadline, "setting not persisted: " + setting)
            time.sleep(.04)
        prior = before[1].copy()
        prior.pop(setting, None)
        current.pop(setting, None)
        check(current == prior, "unrelated profile change")

    def change(key, visible):
        phrase, setting = OPTIONS[key]
        review(("Show " if visible else "Hide ") + phrase)
        submit("changed", setting=setting, visible=visible)
        receipt = work.code_receipt
        check(receipt and receipt.key == key and receipt.before == int(not visible) and receipt.after == int(visible)
              and re.fullmatch("[a-f0-9]{64}", receipt.identity), "unverified undo receipt")
        return receipt

    if task in layouts:
        from benchmarks.code_menu_lab import expand_fixture
        panel.auto_toggle.invoke()
        check(panel.panel_toggle.winfo_manager() and not panel.auto_panels.get(), "missing layout opt-in")
        panel.panel_toggle.invoke()
        trials = (("layout", "Show the side bar and panel"),) if task == "options-pair" else (
            ("sidebar", "Show primary side bar"), ("panel", "Show panel"))
        for key, phrase in trials:
            for expected in ("changed", "present"):
                panel.voice_draft(speech[phrase])
                wait()
                states = [e["status"] for e in session.run.events if e["event"] == "code_appearance"]
                check(states == statuses + [expected], f"{key} {expected}: {states} {panel.summary.cget('text')}")
                statuses.append(expected)
                check(snapshot()[1] == baseline and not session.router, "profile or model changed")
            if task == "options-pair":
                check((work.code_receipt.before, work.code_receipt.after) == (0, 3), "layout snapshot")
                check(expand_fixture(hwnd, pid, name, "layout")[0] == "sidebar=True panel=True", "layout mismatch")
                for text in ("Show primary side bar", "Show panel"):
                    panel.text.set(text)
                    submit("present")
            review(UNDO)
            submit("undone")
            if task == "options-pair":
                for text in ("Hide primary side bar", "Hide panel"):
                    panel.text.set(text)
                    submit("present")
                panel.text.set("Show only the side bar")
                submit("changed")
                check((work.code_receipt.before, work.code_receipt.after) == (0, 1), "single change")
                panel.voice_draft(speech["Show only the panel"])
                wait()
                statuses.append("changed")
                check([e["status"] for e in session.run.events if e["event"] == "code_appearance"] == statuses
                      and (work.code_receipt.before, work.code_receipt.after) == (1, 2), "mixed layout")
                review(UNDO)
                submit("undone")
                panel.text.set("Show only the side bar")
                submit("present")
                panel.text.set("Give me more room to code")
                submit("changed")
                check((work.code_receipt.before, work.code_receipt.after) == (1, 0), "focus layout")
        controls = expand_fixture(hwnd, pid, name, "layout")
        check(controls[0] == "sidebar=False panel=False", "unexpected restored layout")
        if task == "options-remap":
            check(len(controls) == 1, "layout controls still visible")
        if task == "options-toolbar":
            check("codicon-panel-right-off" in " ".join(controls), "sidebar did not move")
        return dict(statuses=statuses, speech=True, model_calls=0)

    first = keys[0]
    text = "Hide " + OPTIONS[first][0]
    panel.auto_toggle.invoke()
    check(panel.auto_open.get(), "automatic navigation unavailable")
    if task == "options-follow":
        from skyfall.display_turn import helper_process
        phases = []

        @contextmanager
        def traced(*args, **kwargs):
            with helper_process(*args, **kwargs) as (child, receive):
                def read(**kw):
                    line = receive(**kw)
                    phases.append((line or "exit").split(" ")[0])
                    return line
                yield child, read

        check(speech and set(speech) == {*QUESTIONS, "Turn it off"}, "missing offline speech")
        for key, question in zip(keys, QUESTIONS, strict=True):
            before = snapshot()
            with patch("skyfall.display_turn.helper_process", traced):
                panel.voice_draft(speech[question])
                wait()
            row = work.display_reading
            check(row and row.key == key and row.value == 1 and snapshot() == before,
                  f"read {key} failed {phases} {panel.summary.cget('text')} {panel.detail.cget('text')}")
            panel.voice_draft(speech["Turn it off"])
            check(not panel.busy and not panel.automatic_action() and panel.reviewed_display == (row, 0)
                  and panel.open_button.cget("text") == "Apply change"
                  and "sync" in panel.detail.cget("text") and snapshot() == before, "voice granted a change")
            submit("changed", setting=OPTIONS[key][1], visible=False)
            check(work.display_reading is None and work.code_receipt.key == key, "unbound receipt")
            review(UNDO)
            submit("undone", setting=OPTIONS[key][1], visible=True)
            check(row.identity not in str(session.run.events), "control identity in audit")
        panel.text.set("Check the minimap")
        panel.open_button.invoke()
        wait()
        stale = work.display_reading
        check(stale and stale.value == 1, "missing stale fixture")
        work.display_reading = replace(stale, identity="0"*64)
        panel.text.set("Hide it")
        panel.preview()
        submit("stale")
        check(work.code_receipt is None and not work.display_reading, "stale follow-up retained")
        return dict(verified=keys, statuses=Counter(statuses), voice_preview=True, speech=len(speech), stale=True,
                    restored=True, unrelated_unchanged=True, model_calls=0)
    before = snapshot()
    # The desktop is inactive. Test the real Enter handler without moving physical focus.
    with (patch.object(panel.root, "focus_get", return_value=panel.entry),
          patch.object(panel, "dispatch", side_effect=AssertionError("implicit dispatch"))):
        panel.text.set(text)
        panel.enter(None)
        panel.voice_draft(Draft(text, "draft", 800, 20, True))
        panel.open_destination(automatic=True)
        check(not panel.busy and not panel.automatic_action() and snapshot() == before, "unapproved change")

    safety = session.config["safety"]
    safety["max_batch"] = 6
    review(text)
    submit("limit")
    check(work.code_receipt is None, "receipt after budget refusal")
    safety["max_batch"] = 7
    for key in keys:
        receipt = change(key, False)
        review("Hide " + OPTIONS[key][0])
        submit("present")
        check(work.code_receipt == receipt, "repeat lost undo")
        review(UNDO)
        submit("undone", setting=OPTIONS[key][1], visible=True)
        check(work.code_receipt is None, "undo was not consumed")
        if key == first:
            # The original receipt cannot authorize any write after an intervening restore.
            work.code_receipt = receipt
            panel.controls()
            review(UNDO)
            submit("stale")
            check(work.code_receipt is None, "old receipt after a change")

    receipt = change(first, False)
    work.code_receipt = replace(receipt, identity="0"*64)
    review(UNDO)
    submit("stale")
    check(work.code_receipt is None, "stale undo was retained")
    change(first, True)
    panel.attach(None)
    wait()
    check(work.code_receipt is None and not panel.auto_open.get(), "connection retained a grant")
    panel.attach(pid, hwnd)
    wait()

    # Interrupt only after native menu discovery. The last trial may leave that menu open.
    ready = code_appearance.ready

    def interrupt(work, key, before, identity, stop):
        result = ready(work, key, before, identity, stop)
        stop.set()
        return result

    review(text)
    with patch.object(code_appearance, "ready", side_effect=interrupt) as gate:
        submit("interrupted")
        gate.assert_called_once()
    check(work.code_receipt is None, "receipt after interruption")
    check(not any(name in str(row) or receipt.identity in str(row) for row in session.run.events),
          "fixture identity in run log")
    return dict(verified=keys, statuses=Counter(statuses), voice_preview=True, enter_preview=True,
                restored=True, unrelated_unchanged=True, model_calls=0)
