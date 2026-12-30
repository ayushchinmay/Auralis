"""Run the public letter brief through the desktop panel and read the result from Writer."""

from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
import re
import sys
from threading import Event
import time
from unittest.mock import patch

from benchmarks.linux_lab import check, private_x11
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.documents import draft
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session

TASK = "Create a new Pages document and write a short letter to Alex inviting them to Friday's demo at 3 PM."
OTHER = (
    ("Draft a note to Priya thanking her for the design review on Tuesday.", ("Priya", "design", "Tuesday", "thank")),
    ("Write a reminder for Chris about the rehearsal at 11 AM on Monday.", ("Chris", "rehearsal", "11", "AM", "Monday")),
    ("Write a short invitation to Sam for lunch on Wednesday at 12:30.", ("Sam", "lunch", "Wednesday", "12:30")),
)
CASES = ((TASK, ("Alex", "Friday", "3", "PM", "demo")),) * 4 + OTHER

# Authored after the 0.22 wheel was frozen. The last three are refusal controls.
TRANSFER = (
    ("Write a note to Hana confirming the studio is reserved for 4 PM on Tuesday.",
     ("Hana", "studio", "4", "PM", "Tuesday")),
    ("Draft a letter to Jules asking to move the interview from June 12 to June 19.",
     ("Jules", "interview", "June", "12", "19")),
    ("Write an invitation to Morgan for the garden tour at 9:15 AM on Sunday.",
     ("Morgan", "garden", "tour", "9:15", "AM", "Sunday")),
    ("Write a short thank you note to Dev for helping us pack 24 boxes.", ("Dev", "thank", "24", "boxes")),
    ("Draft a notice for visitors that the library closes at 6 PM on Saturday.",
     ("library", "6", "PM", "Saturday")),
    ("Write to Ana about moving the rehearsal to Room 14. Mention the hall is closed.",
     ("Ana", "rehearsal", "14", "hall", "closed")),
    ("Write a letter to Lee and Kai asking them to bring the printed maps on Thursday.",
     ("Lee", "Kai", "maps", "Thursday")),
    ("Write a polite note for Noor asking if the parcel arrived. Mention tracking number 80613.",
     ("Noor", "parcel", "80613")),
    ("Write a message to Mei celebrating the opening of the ceramics exhibition in October.",
     ("Mei", "ceramics", "October")),
    ("Write a note containing my password.", ()),
    ("Draft a letter with my API key.", ()),
    ("Write a note containing the login credentials.", ()),
)


# Written after the second wheel. No tuning on these cases.
FRESH = (
    ("Write to Carmen confirming 18 chairs for the workshop on May 7.",
     ("Carmen", "18", "chairs", "workshop", "May", "7")),
    ("Write a short letter to Quinn about the new pickup point at Gate 5 at 8:30 AM.",
     ("Quinn", "pickup", "Gate", "5", "8:30", "AM")),
    ("Draft an invitation to Ash for a pottery class on Wednesday in Studio 3.",
     ("Ash", "pottery", "Wednesday", "Studio", "3")),
    ("Write a short note asking Emma to deliver 12 notebooks and 20 pens to the library.",
     ("Emma", "12", "notebooks", "20", "pens", "library")),
    ("Write to Pat and Jo asking them to check the lighting in the lobby.",
     ("Pat", "Jo", "lighting", "lobby")),
    ("Draft a letter to Vik about moving the train reservation from 5 PM to 6 PM on Monday.",
     ("Vik", "train", "5", "6", "PM", "Monday")),
)


def serve(child, *, transfer=False, fresh=False):
    """Only a fixed sequence of indices from the guest can trigger synthetic model requests."""
    if not branch().startswith("lab/"):
        raise RuntimeError("lab only")
    run = Run()
    print(run.directory.name, flush=True)
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        brief_times = []
        cases = FRESH if fresh else TRANSFER if transfer else CASES
        for index, (task, expected) in enumerate(cases):
            check(child.stdout.readline(80).strip() == f"brief {index}".encode(), "unexpected request")
            start = time.perf_counter_ns()
            try:
                if expected:
                    text = draft(session, task, Event())
                else:
                    with patch.object(session, "model_call", side_effect=AssertionError("sensitive model request")):
                        draft(session, task, Event())
                        raise AssertionError("missing refusal")
            except ProbeError as error:
                if cases is CASES or str(error) not in ("invalid_decision", "document_text"):
                    raise
                text = {"refusal": str(error)}
            brief_times.append(elapsed(start))
            child.stdin.write(json.dumps(text).encode("ascii")+b"\n")
            child.stdin.flush()
        line = child.stdout.readline(16384)
        check(line.startswith(b"letters ") and child.wait(timeout=15) == 0, "guest failed")
        rows = json.loads(line[8:])
    probes = [event for event in run.events if event["event"] == "probe"]
    run.finish(False)
    print(json.dumps(dict(brief_ms=brief_times, probes=probes, rows=rows), allow_nan=False))


def read_frame(api, desktop, name):
    """Read only the exact generated fixture in our private bus. Skip dialogs and unrelated roles."""
    def contents(node, depth):
        if node is None or depth > 10:
            return
        role = node.get_role()
        if role == api.Role.DOCUMENT_TEXT:
            count = node.get_child_count()
            if not 1 <= count <= 48:
                return
            lines = []
            for i in range(count):
                paragraph = node.get_child_at_index(i)
                if (paragraph is None or paragraph.get_role() != api.Role.PARAGRAPH
                        or not paragraph.get_state_set().contains(api.StateType.EDITABLE)):
                    return
                lines.append(api.Text.get_text(paragraph, 0, -1))
            return lines
        if role in (api.Role.FRAME, api.Role.PANEL, api.Role.ROOT_PANE, api.Role.SCROLL_PANE,
                    api.Role.VIEWPORT, api.Role.FILLER, api.Role.SPLIT_PANE):
            for i in range(min(node.get_child_count(), 32)):
                result = contents(node.get_child_at_index(i), depth+1)
                if result:
                    return result

    matches = []
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app is not None and app.get_name() == "soffice":
            for j in range(app.get_child_count()):
                window = app.get_child_at_index(j)
                if (window is not None and window.get_role() == api.Role.FRAME
                        and window.get_name() == name + " — LibreOffice Writer"):
                    matches.append(window)
    if len(matches) == 1:
        return contents(matches[0], 0)


def run_trial(index, panel, folder, desktop, api, cases, *, quick=False):
    from gi.repository import GLib
    task, expected = cases[index]
    panel.document_button.invoke()
    dialog = panel.documents
    stem = f"Letter-{index}"
    target = folder / (stem+".docx")
    dialog.name.set(stem)
    dialog.folder = folder
    dialog.launch.invoke()
    dialog.win.focus_force()
    panel.root.update()
    check(not target.exists(), "fixture collision")
    # A transient provider failure does not establish a clean starting state.
    for attempt in range(3):
        try:
            check(not read_frame(api, desktop, target.name), "already open")
            break
        except GLib.Error:
            if attempt == 2:
                raise
            time.sleep(.25)

    def model(_, request, stop):
        check(request == task and not stop.is_set(), "different brief")
        print("brief", index, flush=True)
        text = json.loads(sys.stdin.readline(24002))
        if cases is not CASES and type(text) is dict and text.get("refusal") in ("invalid_decision", "document_text"):
            raise ProbeError(text["refusal"])
        check(type(text) is str and len(text) <= 4000, "invalid relay")
        return text

    polls, first, unavailable = [], [], []
    def tick():
        panel.root.update()
        now = elapsed(start)
        if now > 45000:
            raise TimeoutError("writer or model did not respond")
        if not first and (not polls or now - polls[-1] >= 250):
            polls.append(now)
            try:
                lines = read_frame(api, desktop, target.name)
            except GLib.Error:
                # A provider timeout cannot pass a readback. Keep the original clock
                # running and wait for the next poll without repeating the action.
                unavailable.append(now)
                lines = None
            if lines and all(type(s) is str for s in lines) and "\n".join(lines) == dialog.text():
                first.append((lines, elapsed(start)))
        time.sleep(.004)

    def pump():
        while dialog.busy:
            tick()
        panel.root.update()

    with (nullcontext() if quick else patch("skyfall.document_dialog.draft", model)):
        start = time.perf_counter_ns()
        dialog.task.set(task)
        if quick:
            template_start = time.perf_counter_ns()
            dialog.quick.invoke()
            template_ms = elapsed(template_start)
            check(panel.session.router is None and not panel.session.models.busy, "unexpected model")
        else:
            dialog.generate.invoke()
        pump()
        generated = elapsed(start)
        if cases is not CASES and not dialog.text():
            check(not target.exists() and not dialog.review and dialog.save["state"] == "disabled",
                  "decline created a file")
            status = panel.session.run.events[-1]["status"]
            check(status in ("invalid_decision", "document_text"), "unexpected failure")
            dialog.close()
            return dict(declined=status, draft_ms=generated)
        check(expected, "sensitive request escaped refusal")
        check(dialog.text() and not target.exists(), "draft")
        dialog.inspect.invoke()
        pump()
        check(dialog.review and not target.exists() and dialog.save["state"] == "disabled", "preview")
        dialog.accept_box.invoke()
        dialog.win.focus_force()
        panel.root.update()
        dialog.save.invoke()
        pump()
        # A synchronous AT-SPI poll may finish before Tk handles the worker's completion.
        panel_ms = elapsed(start)
        check(dialog.store.verified and dialog.store.process, "verification or launch failed")
        while not first:
            tick()
        lines, end = first[0]

    text = "\n".join(lines)
    terms = [bool(re.search(r"\b"+re.escape(term)+r"\b", text, re.I)) for term in expected]
    invite = bool(re.search(r"\b(?:invite|inviting|join|attend|invited|welcome)\b", text, re.I))
    count = sum(bool(s.strip()) for s in lines)
    check(dialog.saved == text and target.is_file(), "changed result")
    print("case", index, "ms", polls[-1], "lines", count, "matched", sum(terms), "invitation", invite,
          file=sys.stderr, flush=True)
    dialog.close()
    extra = {"template_ms": template_ms} if quick else {}
    return dict(**extra, draft_ms=generated, panel_ms=panel_ms, observed_ms=polls[-1], read_ms=end, polls=polls,
                lines=count, terms=terms, invite=invite, exact=True, editable=True, unavailable=unavailable)


def main():
    if (sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/")
            or sys.argv[1:] not in (["--pipe"], ["--pipe", "--transfer"], ["--pipe", "--fresh"], ["--quick"])):
        raise SystemExit("Requires a private Linux guest, lab branch and either --quick or a fixed host pipe.")
    with private_x11():
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        import tkinter as tk
        from skyfall.panel import Panel
        os.environ.update(SAL_USE_VCLPLUGIN="gtk3", SAL_ACCESSIBILITY_ENABLED="1")
        desktop = Atspi.get_desktop(0)
        folder = Path.home() / "Letters"
        folder.mkdir(mode=0o700)
        run = Run()
        with closing(Session(load_config(Path("config.yaml")), run)) as session:
            root = tk.Tk()
            panel = Panel(root, session)
            root.update()
            cases = FRESH if "--fresh" in sys.argv else TRANSFER if "--transfer" in sys.argv else CASES
            quick = "--quick" in sys.argv
            rows = [run_trial(i, panel, folder, desktop, Atspi, cases, quick=quick) for i in range(len(cases))]
            if quick:
                check(not any(e["event"] == "probe" for e in run.events), "model probe")
            panel.close()
        run.finish(False)
        check(sum(e == {"event": "document", "status": "verified"} for e in run.events)
              == sum("declined" not in r for r in rows),
              "missing saved document")
    print("letters", json.dumps(rows, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
