"""Exercise Explorer requests with disposable files and no Windows shell handoff."""

from contextlib import closing, nullcontext
from datetime import date, timedelta
import os
from pathlib import Path
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import explorer, explorer_goals, launch
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper, helper_process


def prepare_only(run, folder, file):
    # Request a real OS folder object and shell item ID. Close the pipe
    # without ever supplying a dispatch line, including on failure.
    with compiled_helper(run, "FolderNav") as program:
        for path in (None, file, folder/"Invalid.exe", folder/"Missing.pdf"):
            with helper_process(program, run=run) as (child, receive):
                child.stdin.write(explorer._prepared(folder, path))
                child.stdin.close()
                if path is None or path == file:
                    check(receive() == "ready" and receive() == "cancelled", "Explorer failed closed-pipe check")
                else:
                    check(receive() == "unavailable", "ineligible shell item")
                receive(eof=True)


EXACT = "Select DraftLedger.pdf in Documents"
LATEST = "Where is my latest PDF in Downloads?"
MISSING = "Select AbsentLedger.pdf in Documents"
SPEECH = (
    ("open my downloads folder", "downloads", "folder", ""),
    ("select the newest p d f in downloads", "downloads", "newest", "pdf"),
    ("select the largest video in videos", "videos", "largest", "video"),
    ("show me my latest screenshot", "screenshots", "newest", "image"),
    ("show me my second newest screenshot", "screenshots", "second newest", "image"),
    ("select the second largest video in videos", "videos", "second largest", "video"),
    ("open my screenshots folder", "screenshots", "folder", ""),
    ("open my camera roll folder", "camera roll", "folder", ""),
    ("select the newest photo in camera roll", "camera roll", "newest", "image"),
    ("show me my latest p d f", None, "newest", "pdf"),
    ("find my latest f l studio project", None, "newest", "fl studio project"),
    ("find my latest f l studio project in documents", "documents", "newest", "fl studio project"),
)
TITLES = {
    "accepted": "Check File Explorer", "uncertain": "Check File Explorer", "cancelled": "Stopped",
    "missing": "File unavailable", "ambiguous": "Several matches", "changed": "Folder changed",
    "failed": "File unavailable",
}


DATED_SPEECH = (
    ("show me my latest screenshot from yesterday", "screenshots", "newest", "image"),
    ("select the newest p d f in downloads from today", "downloads", "newest", "pdf"),
    ("find my latest blender project in documents", "documents", "newest", "blender project"),
    ("find my latest photoshop document in pictures", "pictures", "newest", "photoshop document"),
)


def recognize(run, commands):
    drafts = []
    with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for words, folder, order, kind in commands:
            pcm = synthesize(speaker, words, "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
            text = draft.text
            if folder is None:
                check(explorer_goals.needs_folder(text), "expected a folder prompt for " + kind)
                folder = "documents"
                text = explorer_goals.with_folder(text, folder)
            day = words.split()[-1] if words.endswith(("from today", "from yesterday")) else ""
            second = words.split(" and ")[-1] if " across " in words else ""
            check(text and explorer_goals.request(text) == explorer_goals.Goal(folder, order, kind, day=day,
                                                                               second_folder=second),
                  "Explorer speech mismatch "+order)
            drafts.append(draft)
    return drafts


def exercise_explorer(name, home, job, task):
    check(os.name == "nt" and branch().startswith("lab/") and job and task in ("navigation", "dated"), "Windows Explorer lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab directory required")
    folders = {key: home/("lab-"+key) for key in ("downloads", "documents", "videos", "screenshots", "camera roll", "pictures")}
    for folder in folders.values():
        folder.mkdir()
    fingerprints = {}

    def metadata(path):
        info = path.lstat()
        check(path.resolve() == path and info.st_nlink == 1, "invalid synthetic file")
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    def stamp(path, seconds):
        check(metadata(path) == fingerprints[path], "fixture changed unexpectedly")
        os.utime(path, (seconds, seconds))
        fingerprints[path] = metadata(path)

    def create(key, filename, size, seconds):
        path = folders[key]/filename
        with path.open("xb") as out:
            out.write(b"x" * size)
        fingerprints[path] = metadata(path)
        stamp(path, seconds)
        return path

    # Selection must respect both extension and ordering. The largest video
    # predates the smaller one, and neither folder's newest file is relevant.
    base = 1_700_000_000
    older = create("downloads", "EarlierDraft.pdf", 128, base)
    newest = create("downloads", "LaterDraft.pdf", 64, base+60)
    create("downloads", "DraftNotes.txt", 256, base+180)
    largest = create("videos", "LongDemo.mp4", 512, base)
    smaller = create("videos", "ShortDemo.mp4", 64, base+60)
    create("videos", "DemoNotes.txt", 1024, base+180)
    studio = create("documents", "Demo track.flp", 48, base)
    create("documents", "Newer track.als", 96, base+120)
    exact = create("documents", "DraftLedger.pdf", 32, base)
    create("documents", "OtherLedger.pdf", 512, base+60)
    create("downloads", "Studio Invoice.pdf", 24, base-90)
    invoice = create("downloads", "Studio Invoice (2).pdf", 80, base-60)
    previous = create("screenshots", "Screenshot (1).png", 32, base)
    shot = create("screenshots", "Screenshot (12).png", 32, base+60)
    create("screenshots", "Password list.png", 24, base+120)
    create("screenshots", "Fake (2).exe.png", 24, base+180)
    photo = create("camera roll", "Camera 2026.jpg", 20, base)

    run, config = Run(), load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False)
    prepare_only(run, folders["downloads"], newest)
    prepare_only(run, folders["screenshots"], shot)
    commands = SPEECH
    if task == "dated":
        commands += DATED_SPEECH
        if hasattr(explorer_goals.Goal, "second_folder"):
            commands += (("find my latest f l studio project across documents and downloads",
                          "documents", "newest", "fl studio project"),)
            latest_track = create("downloads", "Studio demo.flp", 22, base+120)
            prepare_only(run, folders["downloads"], latest_track)
        blend = create("documents", "Scene.blend", 20, base)
        create("documents", "Newer scene.aep", 20, base+90)
        create("documents", "Scene.blend.exe", 20, base+120)
        poster = create("pictures", "Demo poster.psd", 25, base)
        create("pictures", "Other poster.ai", 30, base+60)
        symbol = create("documents", "Amplifier.asy", 34, base)
        prepare_only(run, folders["documents"], blend)
        prepare_only(run, folders["documents"], symbol)
        stamp(previous, base - 86400)
    (folder_voice, pdf_voice, video_voice, shot_voice, previous_voice, smaller_voice,
     shots, camera, picture, pdf_prompt, studio_prompt, studio_scoped, *extra) = recognize(run, commands)
    waiting, stale = Event(), Event()
    pending = None
    statuses = []

    def resolve(key):
        lab.isolated(desk, name)
        check(pending and key in pending[3] and key in folders, "unapproved folder lookup")
        return folders[key]

    def intercept(run, folder, selected, stop, boundary, verify):
        lab.isolated(desk, name)
        check(pending and run is session.run and boundary == approval and stop is panel.stop
              and not stop.is_set(), "unapproved Explorer handoff")
        key, expected, status, _ = pending
        check(folder == folders[key] and selected == expected, "wrong Explorer selection")
        verify()
        if status == "changed":
            # Alter the competitor, never the selected file held by the agent.
            check(selected == newest, "unexpected stale-selection setup")
            stamp(older, base+120)
            try:
                verify()
            except ProbeError:
                stale.set()
                raise
            raise RuntimeError("stale file ranking accepted")
        if status == "cancelled":
            waiting.set()
            check(stop.wait(5), "cancellation was not forwarded")
        return status

    with (patch.object(explorer, "_folder", side_effect=resolve) as lookup,
          patch.object(explorer, "_launch", side_effect=intercept) as handoff,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected app launch")) as spawn,
          closing(Session(config, run)) as session,
          patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")) as model,
          closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        root = panel.root
        root.update()
        approval = (70, root.winfo_id())

        def wait(*, cancel=False):
            deadline = time.monotonic() + 12
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "Explorer panel timeout")
                if cancel and waiting.is_set() and not panel.stop.is_set():
                    panel.cancel()
                root.update()
                time.sleep(.01)
            root.update()

        def enter():
            with patch.object(root, "focus_get", return_value=panel.entry):
                panel.enter(None)

        def preview(action):
            check(not panel.busy and not lookup.called and not handoff.called and panel.navigation_action() == action
                  and panel.open_button.winfo_manager() and panel.open_button.cget("text") == action
                  and panel.summary.cget("text") == "File Explorer · Preview", "unsafe preview "+action)

        def submit(key, expected, status, trigger, other=None):
            nonlocal pending
            check(pending is None, "overlapping cases")
            before, start = handoff.call_count, len(run.events)
            pending = key, expected, status, (key, other)
            trigger()
            wait(cancel=status == "cancelled")
            pending = None
            events = [e["status"] for e in run.events[start:] if e["event"] == "explorer_navigation"]
            title = ("File selected" if expected else "Folder confirmed") if status == "verified" else TITLES[status]
            permitted = int(status not in ("missing", "ambiguous"))
            check(handoff.call_count == before + permitted, "unexpected shell handoff count for "+status)
            check(events == [status], "unexpected audit status for "+status)
            check(panel.summary.cget("text") == title, "unexpected panel feedback for "+status)
            statuses.append(status)
            check(not panel.work.pid and not panel.work.check and not panel.work.ticket, "retained permission")

        # Preserve the real caller lease on the panel's HWND. Only the input
        # clock is synthetic because this desktop cannot receive foreground.
        with patch("skyfall.interruption.input_reader", return_value=lambda: approval):
            wait()
            check(not panel.auto_open.get() and not panel.allow_start.get() and not panel.ai.get(), "initial grants")
            for title in ("Downloads folder", "Documents folder", "Pictures folder",
                          "Screenshots folder", "Camera Roll folder", "Saved Pictures folder"):
                panel.shortcuts[0].invoke()
                root.update()
                button, = (b for b in panel.app_choices.winfo_children()
                           if b.winfo_class() == "Button" and b.cget("text") == title)
                check(button.winfo_ismapped(), "missing folder shortcut")
                button.invoke()
                root.update()
                check(panel.text.get() == "Open " + title, "folder shortcut mismatch")
                preview("Open folder")
            stopped = Event()
            stopped.set()
            refusal = panel.work.show_in_explorer(EXACT, boundary=approval, stop=stopped)
            check(refusal.outcome == "cancelled" and not lookup.called and not handoff.called,
                  "pre-cancelled request reached the folder")
            for text in (r"Select ..\DraftLedger.pdf in Documents", "Select Tool.exe in Downloads",
                         "Open my Downloads folder then delete everything"):
                panel.text.set(text)
                check(panel.navigation_action() not in ("Open folder", "Show file"), "unsafe Explorer command")
            panel.pid_text.set(str(os.getpid()))
            panel.text.set(EXACT)
            check(panel.navigation_action() != "Show file", "PID entry accepted")
            panel.pid_text.set("")
            panel.text.set(LATEST)
            panel.preview()
            preview("Show file")
            enter()
            preview("Show file")
            panel.voice_draft(folder_voice)
            preview("Open folder")
            for toggle in (panel.auto_toggle, panel.launch_toggle):
                toggle.invoke()
                panel.voice_draft(pdf_voice)
                preview("Show file")
                check(not panel.automatic_action(), "single permission allowed a launch")
                toggle.invoke()
            panel.text.set(EXACT)
            panel.preview()
            preview("Show file")
            submit("documents", exact, "verified", panel.open_button.invoke)
            panel.auto_toggle.invoke()
            panel.launch_toggle.invoke()
            # Drive both Listen and the one optional answer through the real recognizer.
            with compiled_helper(run, "SpeechSample") as speaker:
                question = synthesize(speaker, "find my latest f l studio project", "Zira")
                answer = synthesize(speaker, "in documents", "Zira")

            def start_turn():
                panel.offer_voice()
                root.update()
                check(panel.folder_toggle.winfo_ismapped() and not panel.folder_consent.get(),
                      "missing opt-in or retained microphone permission")
                panel.folder_toggle.invoke()
                panel.voice_start.invoke()

            def audio(device, focus, stop, update, badge):
                check(focus == approval[1] and samples, "unexpected microphone activation")
                check(badge == ("folder-meter" if samples[0] is answer else "meter"), "wrong cursor prompt")
                update("listening")
                return nullcontext(chunks(samples.pop(0), False))

            samples = [question, answer]
            with patch("skyfall.voice.microphone", side_effect=audio) as capture:
                submit("documents", studio, "verified", start_turn)
                check(not samples and capture.call_count == 2 and not panel.folder_consent.get()
                      and not panel.folder_origin and not panel.voice_open, "voice follow-up lifetime")
                before = lookup.call_count
                samples = [question]
                panel.offer_voice()
                root.update()
                check(not panel.folder_consent.get(), "opt-in carried over")
                panel.voice_start.invoke()
                wait()
                check(capture.call_count == 3 and lookup.call_count == before and panel.folder_options.winfo_ismapped(),
                      "unsolicited second listen or file lookup")
            panel.voice_draft(pdf_prompt)
            wait()
            choices = {w.cget("text"): w for w in panel.folder_options.winfo_children()}
            paired = "Documents and Downloads"
            check(len(choices) == (10 if hasattr(panel, "paired_folders") else 9) and panel.folder_options.winfo_ismapped() and not panel.automatic_action()
                  and panel.navigation_action() == "Choose folder", "missing folder prompt")
            enter()
            panel.open_button.invoke()
            wait()
            check(lookup.call_count == before and not panel.busy, "folder inferred without approval")
            panel.text.set(EXACT)
            choices["Downloads"].invoke()
            check(not panel.busy and lookup.call_count == before, "stale folder click")
            panel.voice_draft(pdf_prompt)
            wait()
            submit("downloads", newest, "verified", choices["Downloads"].invoke)
            panel.voice_draft(studio_prompt)
            wait()
            submit("documents", studio, "verified", choices["Documents"].invoke)
            submit("documents", studio, "verified", lambda: panel.voice_draft(studio_scoped))
            panel.text.set('Could you find the latest PDF matching "invoice"?')
            wait()
            submit("downloads", invoice, "verified", choices["Downloads"].invoke)
            submit("downloads", None, "verified", lambda: panel.voice_draft(folder_voice))
            submit("downloads", newest, "verified", lambda: panel.voice_draft(pdf_voice))
            submit("videos", largest, "verified", lambda: panel.voice_draft(video_voice))
            submit("screenshots", None, "verified", lambda: panel.voice_draft(shots))
            submit("screenshots", shot, "verified", lambda: panel.voice_draft(shot_voice))
            submit("screenshots", previous, "verified", lambda: panel.voice_draft(previous_voice))
            submit("videos", smaller, "verified", lambda: panel.voice_draft(smaller_voice))
            submit("camera roll", None, "verified", lambda: panel.voice_draft(camera))
            submit("camera roll", photo, "verified", lambda: panel.voice_draft(picture))
            if extra:
                yesterday, today, blender, photoshop, *pair = extra
                if pair:
                    panel.voice_draft(studio_prompt)
                    wait()
                    check(choices[paired].winfo_ismapped(), "two-folder option unavailable")
                    submit("downloads", latest_track, "verified", choices[paired].invoke, "documents")
                    submit("downloads", latest_track, "verified", lambda: panel.voice_draft(pair[0]), "documents")
                    panel.text.set("Select the newest PDF across Documents and Downloads")
                    submit("documents", None, "ambiguous", enter, "downloads")
                with patch.object(explorer, "date", wraps=date) as clock:
                    clock.today.return_value = date.fromtimestamp(base)
                    submit("screenshots", previous, "verified", lambda: panel.voice_draft(yesterday))
                    submit("downloads", newest, "verified", lambda: panel.voice_draft(today))
                    submit("documents", blend, "verified", lambda: panel.voice_draft(blender))
                    submit("pictures", poster, "verified", lambda: panel.voice_draft(photoshop))
                    panel.text.set("Find the newest LTspice symbol in Documents")
                    submit("documents", symbol, "verified", enter)
                    clock.today.return_value += timedelta(days=3)
                    submit("downloads", None, "missing", lambda: panel.voice_draft(today))
            panel.text.set('Find the latest PDF matching "invoice" in Downloads')
            submit("downloads", invoice, "verified", enter)
            panel.text.set('Find a PDF in Downloads with "Invoice" in its name')
            submit("downloads", None, "ambiguous", enter)
            check(panel.file_options.winfo_ismapped(), "no refinement options")
            largest_match, = [w for w in panel.file_options.winfo_children() if w.cget("text") == "Largest"]
            submit("downloads", invoice, "verified", largest_match.invoke)
            check(not panel.file_options.winfo_ismapped() and not panel.file_choice, "retained match choice")
            panel.text.set('Find a PDF matching "Invoice" in Downloads')
            submit("downloads", None, "ambiguous", enter)
            panel.text.set('Find a PDF in Documents matching "Draft"')
            before = handoff.call_count
            largest_match.invoke()
            check(not panel.busy and handoff.call_count == before and not panel.file_choice, "stale match choice")
            submit("documents", exact, "verified", enter)

            panel.text.set(MISSING)
            submit("documents", None, "missing", enter)
            panel.text.set(LATEST)
            submit("downloads", newest, "changed", enter)
            check(stale.is_set(), "missed ranking change")
            submit("downloads", older, "verified", enter)
            stamp(older, base+60)
            submit("downloads", None, "ambiguous", lambda: panel.voice_draft(pdf_voice))
            panel.text.set(EXACT)
            for status in ("accepted", "failed", "uncertain", "cancelled"):
                submit("documents", exact, status, enter)
            check(waiting.is_set() and panel.stop.is_set() and not spawn.called and not model.called
                  and session.router is None, "unapproved fallback or missed stop")

    check({path: metadata(path) for folder in folders.values() for path in folder.iterdir()} == fingerprints,
          "fixture files changed")
    run.finish(False)
    audit = "\n".join((run.directory/file).read_text(encoding="utf-8") for file in ("run.jsonl", "critic_packet.md"))
    private = [name, str(home), "invoice", "AbsentLedger.pdf", EXACT, LATEST, *(p.name for p in folders.values()),
               *(p.name for p in fingerprints)]
    audit = audit.casefold()
    check(not any(value.casefold() in audit for value in private), "private data in Explorer audit")
    return dict(voice_follow_up=True, folder_choice=True, app_format=True, native_prepare=True, native_launch_mocked=True, speech=len(commands), preview=True, model_calls=0, stale_blocked=True,
                files_unchanged=True, audit_redacted=True, statuses=statuses)
