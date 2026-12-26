"""Offscreen panel tests. Only the child fixture started in this file may be attached."""

from pathlib import Path
import os
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.finder import Label
from skyfall.panel import Panel, input_boundary
from skyfall.session import Session
from skyfall.voice import Draft
from skyfall.windows import compiled_helper, helper_process


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def pump(panel, *, wait_for_review=False):
    stop = time.monotonic() + 18
    while True:
        panel.root.update()
        if (panel.review_frame is not None if wait_for_review else not panel.busy):
            return
        if time.monotonic() > stop:
            raise TimeoutError("panel test timeout")
        time.sleep(.01)


def cancel_wait(panel):
    """Prove the UI accepts a new direct command before a blocked model replies."""
    started, unblock = Event(), Event()

    def slow(_):
        started.set()
        unblock.wait(8)
        return "last"

    with patch.object(panel.session, "_suggest", side_effect=slow):
        try:
            panel.ai.set(True)
            panel.quick("go somewhere unfamiliar")
            deadline = time.monotonic() + 3
            while not started.wait(.01):
                panel.root.update()
                check(time.monotonic() < deadline, "no inference started")
            start = time.perf_counter_ns()
            panel.cancel()
            pump(panel)
            elapsed_ms = (time.perf_counter_ns() - start) / 1e6
            check(panel.plan is None and panel.apply["state"] == "disabled", "cancelled proposal")
            panel.quick("next tab")
            pump(panel)
            check(panel.session.models.busy and panel.plan and panel.plan["target"] == 2, "blocked direct command")
        finally:
            unblock.set()
            panel.session.models.join()
            panel.ai.set(False)
    panel.root.update()
    check(panel.plan["target"] == 2 and panel.session.backend.read().active == 1, "stale model result")
    panel.cancel()
    print("Cancelled blocked practice inference in", round(elapsed_ms, 3), "ms")


def verify(panel):
    for text in ("circle tab 1", "underline the last tab", "point to tab 2", "draw an arrow to tab 4"):
        panel.quick(text)
        pump(panel)
        check(panel.plan is None and panel.apply["state"] == "disabled", "guidance selected")
        check("No overlay shown" in panel.detail["text"], "offscreen suppression")
    panel.quick("next tab")
    panel.cancel()
    pump(panel)
    check(panel.plan is None, "ignore cancelled reply")
    panel.quick("next tab")
    pump(panel)
    check(panel.plan and panel.plan["target"] == 2, "preview")
    panel.cancel()
    panel.confirm()
    check(panel.session.backend.read().active == 1, "cancel")
    panel.quick("next tab")
    pump(panel)
    panel.text.set("last tab")
    panel.confirm()
    check(panel.session.backend.read().active == 1, "changed text")
    panel.preview()
    pump(panel)
    panel.apply.invoke()
    pump(panel)
    check(panel.session.backend.read().active == 5, "apply")
    panel.undo.invoke()
    pump(panel)
    panel.confirm()
    pump(panel)
    check(panel.session.backend.read().active == 1, "undo")
    panel.quick("close all tabs")
    pump(panel)
    check(panel.plan is None and panel.session.backend.read().active == 1, "refusal")
    panel.quick("tab 2 then last tab then previous tab")
    pump(panel)
    check(panel.plan["targets"] == (2, 5, 4) and panel.apply["text"] == "Apply 3 moves", "route plan")
    panel.apply.invoke()
    pump(panel)
    check(panel.session.backend.read().active == 4 and panel.session.completed == 3, "sequence")
    panel.undo.invoke()
    pump(panel)
    panel.apply.invoke()
    pump(panel)
    check(panel.session.backend.read().active == 1, "sequence undo")
    panel.replay.invoke()
    pump(panel)
    check(panel.plan["replayed"] and panel.session.backend.read().active == 1, "replay approval")
    panel.apply.invoke()
    deadline = time.monotonic() + 8
    while panel.busy and "Verified 1 of 3" != panel.summary["text"] and time.monotonic() < deadline:
        panel.root.update()
        time.sleep(.01)
    panel.cancel()
    pump(panel)
    check(panel.session.completed == 1 and panel.session.backend.read().active == 2, "stop replay")
    panel.undo.invoke()
    pump(panel)
    panel.apply.invoke()
    pump(panel)
    check(panel.session.backend.read().active == 1, "interrupted sequence undo")


def voice(panel):
    """Exercise the real voice UI with a substitute for the entire input worker."""
    with (patch("skyfall.panel.listen") as hear, patch("skyfall.panel.input_boundary", return_value=(0, 41)) as focus,
          patch("skyfall.session.panel_client") as inference):
        panel.quick("next tab")
        pump(panel)
        check(panel.plan and panel.plan["target"] == 2, "missing initial plan")
        panel.voice_button.invoke()
        panel.root.update()
        check(panel.plan is None and panel.apply["state"] == "disabled", "voice retained proposal")
        check(panel.voice_card.winfo_ismapped() and not panel.note.winfo_ismapped(), "voice consent card")
        panel.cancel()
        pump(panel)
        hear.assert_not_called()
        check(not panel.voice_open and panel.note.winfo_ismapped(), "consent cancel")

        def run(action):
            started = Event()

            def respond(*_, approved, focus, finder, stop, update):
                check(approved and focus == 41 and not finder, "wrong voice scope")
                update("listening")
                started.set()
                if action in ("cancel", "blur"):
                    check(stop.wait(3), "no voice cancellation")
                update("processing")
                if action == "empty":
                    return Draft(None, "empty", 3000, 0, False)
                return Draft("circle tab 3", "draft", 1800, 20, True)

            hear.side_effect = respond
            focus.return_value = (0, 41)
            panel.voice_button.invoke()
            panel.root.update()
            panel.voice_start.invoke()
            panel.voice_start.invoke()
            check(started.wait(3), "voice did not start")
            if action == "cancel":
                panel.cancel()
            if action == "blur":
                focus.return_value = (0, 99)
            pump(panel)
            check(panel.voice_focus is None and not panel.voice_open and panel.note.winfo_ismapped(),
                  "voice still armed")
            check(panel.plan is None and panel.session.pending is None and
                  panel.apply["state"] == "disabled", "voice may only draft")

        for action in ("cancel", "blur", "empty"):
            run(action)
            check(panel.text.get() == "next tab", "stale speech changed draft")
        run("ok")
        check(panel.text.get() == "circle tab 3" and panel.summary["text"] == "Review what I heard",
              "speech draft missing")
        check(hear.call_count == 4 and panel.session.backend.read().active == 1, "unexpected speech effect")
        inference.assert_not_called()


def palette(panel):
    panel.toggle.invoke()
    pump(panel)
    check(panel.drawing and panel.caption.winfo_ismapped(), "open palette")
    print("Palette", panel.root.winfo_width(), panel.root.winfo_height())
    panel.caption.insert(0, "Meet here")
    panel.color.set("coral")
    # Verify button routing without opening an interactive surface on the host display.
    with patch.object(panel.session.ink, "draw") as draw:
        for name, button in panel.tool_buttons.items():
            button.invoke()
            pump(panel)
            draw.assert_called_with(name, "coral", "Meet here")
        check(draw.call_count == 5, "tool buttons")
    panel.undo_mark()
    pump(panel)
    panel.cancel()
    pump(panel)
    panel.toggle.invoke()
    pump(panel)
    check(not panel.drawing and panel.entry.winfo_ismapped(), "close palette")


def finder(panel, run):
    panel.quick("next tab")
    pump(panel)
    panel.mode_button.invoke()
    pump(panel)
    check(panel.find_mode.get() and panel.plan is None, "finder did not clear proposal")
    with (compiled_helper(run, "ControlFixture") as program, helper_process(program) as (app, ready)):
        check(ready() == "ready", "control fixture")
        panel.attach(app.pid)
        pump(panel)
        check(panel.session.finding and panel.session.pid == app.pid, "finder attach")
        panel.shortcuts[1].invoke()
        panel.entry.insert("end", "the Print button")
        panel.preview()
        pump(panel)
        check(panel.summary["text"] == "Found button" and panel.apply["state"] == "disabled", "button hint")
        panel.ai.set(True)
        with patch.object(panel.session, "_suggest", return_value="print") as infer:
            panel.quick("show me the paper output")
            pump(panel)
            check(panel.remember["state"] == "normal", "no review button")
            panel.remember.invoke()
            pump(panel)
            panel.ai.set(False)
            panel.quick("show me the paper output")
            pump(panel)
            check(panel.summary["text"] == "Remembered · Print" and infer.call_count == 1, "replay")
            panel.forget.invoke()
            pump(panel)
            check(not panel.session.hints, "forget hints")
        panel.quick("circle Export")
        pump(panel)
        check(panel.summary["text"] == "Multiple matches", "ambiguous hint")
        panel.quick("point to Password")
        pump(panel)
        check(panel.summary["text"] == "No eligible match", "password hint")
        check(not panel.names_button.winfo_ismapped(), "protected request offered labels")
        options = (Label(0, "button", "Print"), Label(1, "button", "Save"))
        with (patch.object(panel.session.backend, "choices", return_value=options),
              patch.object(panel.session.backend, "choice", return_value="hidden") as draw,
              patch.object(panel.session, "_infer", return_value=options[0]) as model):
            for approved in (False, True):
                panel.quick("circle paper output")
                pump(panel)
                check(panel.names_button.winfo_ismapped(), "missing label review")
                panel.names_button.invoke()
                pump(panel, wait_for_review=True)
                model.assert_not_called()
                panel.finish_review(approved)
                pump(panel)
            check(panel.summary["text"] == "Suggested control", "no control hint")
            check(model.call_count == 1, "approval mismatch")
            draw.assert_called_once_with("ring", options[0])
        panel.quick("Print")
        panel.cancel()
        pump(panel)
        check(panel.plan is None and not panel.session.guiding, "cancelled control lookup")
        panel.practice()
        pump(panel)
        check(not panel.session.finding and panel.session.pid is None, "return to practice")


def crop_preview(panel, run):
    with (compiled_helper(run, "VisionFixture") as program, helper_process(program) as (app, ready),
          patch("skyfall.session.panel_client") as local):
        check(ready() == "ready", "vision fixture")
        panel.mode_button.invoke()
        pump(panel)
        panel.attach(app.pid)
        pump(panel)
        panel.quick("circle Publish")
        pump(panel)
        check(panel.crop_button.winfo_ismapped(), "missing review option")
        panel.crop_button.invoke()
        panel.cancel()
        pump(panel)
        check(not panel.crop_button.winfo_ismapped(), "stale crop offer")
        for confirm in (False, True):
            panel.quick("circle Publish")
            pump(panel)
            panel.pick_crop(0)
            pump(panel, wait_for_review=True)
            check(not panel.vision_opt_in.get(), "vision must be optional")
            check(panel.apply["state"] == "disabled", "review armed action")
            if confirm:
                panel.finish_review(True)
                pump(panel)
                check(panel.summary["text"] == "Windows OCR", "wrong recognition path")
            else:
                panel.cancel()
                pump(panel)
            check(panel.review_frame is None and panel.navigator.winfo_ismapped(), "crop not closed")
        local.assert_not_called()
        panel.practice()
        pump(panel)


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Run on a lab/* branch.")
    run = Run()
    session = Session(load_config(Path("config.yaml")), run)
    root = tk.Tk()
    root.geometry("+-8000+20")
    panel = Panel(root, session)
    try:
        pump(panel)
        print("Panel", root.winfo_width(), root.winfo_height())
        cancel_wait(panel)
        verify(panel)
        if os.name == "nt":
            check(session.ink.pipe is not None, "practice guide pipe")
            voice(panel)
            palette(panel)
            finder(panel, run)
            crop_preview(panel, run)
            with (compiled_helper(run, "TabBridge") as program,
                  helper_process(program, "fixture") as (app, ready)):
                check(ready() == "ready", "test window")
                panel.attach(app.pid)
                pump(panel)
                check(session.pid == app.pid, "attach")
                panel.quick("next tab")
                pump(panel)
                tick, window = input_boundary()
                with patch("skyfall.panel.input_boundary", return_value=(tick, window ^ 1)):
                    panel.apply.invoke()
                    pump(panel)
                check("Input changed" in panel.detail["text"], "changed input boundary")
                check(session.backend.read().active == 1, "changed input moved tab")
                verify(panel)
                panel.attach(None)
                pump(panel)
        print("Panel checks passed")
    finally:
        panel.close()
        session.close()
    run.emit(dict(event="summary", status="complete"))
    run.finish(False)


if __name__ == "__main__":
    main()
