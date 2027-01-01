"""Guest-only cross-application smoke."""
import contextlib
import ctypes
import os
from pathlib import Path
import sys
import time
import traceback
from queue import SimpleQueue
from threading import Event
import unittest

disc = Path(sys.executable).parent
if os.environ.get("AURALIS_GUEST_PROBE") != "1" or disc != Path(__file__).parent:
    raise SystemExit("Launch via VirtualBox")
sys.stdout.reconfigure(line_buffering=True)
print("Cross-app transfer")
from skyfall import host, preview
import test_compound
host.compiled_helper = lambda *_: contextlib.nullcontext(str(disc / "DesktopHost.exe"))


def describe(screen):
    return [(e["role"], e["label"][:25], e["state"], e["focused"], len(e["value"]), e["runtime"])
            for e in screen["elements"] if e["role"] in ("edit","document","tabitem")]


def smoke(desktop):
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_compound)
    tests = unittest.TextTestRunner().run(suite)
    if not tests.wasSuccessful():
        raise AssertionError("Regression checks failed")
    opened = desktop.request("open", value="Notepad")
    print(opened)
    screen = desktop.snapshot()
    if screen.get("hwnd") != opened["hwnd"] or screen["protectedContent"]:
        raise AssertionError("Notepad unavailable")
    before = describe(screen)
    print("Before", before)
    check = desktop.request("inspect", value="Notepad")
    from skyfall import transfer
    if not transfer.document(check):
        raise AssertionError((check.get("reason"), check.get("pid"), describe(check) if "elements" in check else None))
    session = preview.Preview(SimpleQueue(), general=True)
    def unexpected(*args, **kwargs):
        raise AssertionError("Unexpected planner fallback")
    session.agent.chat = unexpected
    command = "Open Calculator and multiply 12 by 7 then write the result in Notepad"
    raw = desktop.request
    evidence = []
    def record(op, **params):
        if op == "switch":
            view = raw("snapshot")
            evidence.append([e["label"] for e in view["elements"] if e["role"] == "text"])
            print("Source", evidence[-1])
            time.sleep(5)
        return raw(op, **params)
    desktop.request = record
    ok, reply = session.open(desktop, Event(), command)
    desktop.request = raw
    after = desktop.snapshot()
    fields = [e for e in after["elements"] if e["role"] == "document"]
    print(reply, describe(after))
    if (not ok or len(evidence)!=1 or "Display is 84" not in evidence[0]
            or after["hwnd"]!=opened["hwnd"] or len(fields)!=1 or fields[0]["value"]!="84"):
        raise AssertionError((reply, describe(after)))
    time.sleep(6)
    undone = desktop.act(after, "undoTyping", fields[0]["id"])
    if not undone.get("verified"):
        raise AssertionError("Could not verify cleanup")
    blank = desktop.snapshot()
    if transfer.document(blank) != transfer.document(check):
        raise AssertionError("Original blank document not restored")
    diverted = []
    def divert(op, **params):
        if op in ("type", "typeAny", "typeFocused"):
            raise AssertionError("Write attempted after focus change")
        if op != "switch":
            return raw(op, **params)
        calculator = raw("snapshot")
        answer = raw(op, **params)
        if answer.get("hwnd") != opened["hwnd"]:
            raise AssertionError("Did not reach Notepad")
        changed = raw("switch", value="Calculator", hwnd=str(calculator["hwnd"]))
        if changed.get("hwnd") != calculator["hwnd"]:
            raise AssertionError("Could not divert focus")
        diverted.append(changed["hwnd"])
        return answer

    desktop.request = divert
    try:
        ok, reply = session.open(desktop, Event(),
            "Open Calculator and add 19 to 6 then type the answer into Notepad")
    finally:
        desktop.request = raw
    calc = desktop.snapshot()
    if (ok or diverted != [calc.get("hwnd")] or "destination changed" not in reply
            or "Display is 25" not in [e["label"] for e in calc["elements"]]):
        raise AssertionError((reply, diverted))
    restored = desktop.request("switch", value="Notepad", hwnd=str(opened["hwnd"]))
    if restored.get("hwnd") != opened["hwnd"] or transfer.document(desktop.snapshot()) != transfer.document(check):
        raise AssertionError("Document changed after interruption")
    return (f"PASS {tests.testsRun} checks\nCalculator 84, Notepad 84, insertion undone.\n"
            "Calculator 25, focus changed, no write attempted. Notepad blank.")


try:
    with host.Desktop() as desktop:
        result = smoke(desktop)
except Exception:
    result = traceback.format_exc()[-650:]
    print(result)
    ctypes.windll.user32.MessageBoxW(0, result, "Transfer failure", 0x50000)
    raise
print(result)
ctypes.windll.user32.MessageBoxW(0, result, "Transfer verified", 0x50000)
