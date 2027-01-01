"""Run from the guest-only smoke DVD. No personal profile or network required."""
import contextlib
import ctypes
import os
from pathlib import Path
from queue import SimpleQueue
import sys
from threading import Event
import time
import unittest

if os.environ.get("AURALIS_GUEST_PROBE") != "1" or Path(sys.executable).parent != Path(__file__).parent:
    raise SystemExit("Launch via the VirtualBox probe")
sys.stdout.reconfigure(line_buffering=True)
print("Loading Preview")
from skyfall import host, preview
from skyfall.activation import Conversation
import test_compound

result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(test_compound))
if not result.wasSuccessful():
    raise SystemExit("Regression tests failed")
host.compiled_helper = lambda *_: contextlib.nullcontext(str(Path(sys.executable).with_name("DesktopHost.exe")))
session = preview.Preview(SimpleQueue(), general=True)


def unexpected(*args, **kwargs):
    raise AssertionError("Unexpected inference on a literal request")


session.agent.chat = unexpected
with host.Desktop() as desktop:
    print("Chrome available", desktop.request("resolve", value="Chrome")["status"])
    for command, expected in [("open calculator. Multiply 9 by 7", "63"),
                              ("Multiply 8 by 6.", "48")]:
        goal = Conversation("Hey cursor").accept("Hey cursor, " + command)
        ok, reply = session.open(desktop, Event(), goal)
        snapshot = desktop.snapshot()
        display = [e["label"] for e in snapshot.get("elements", []) if e["role"] == "text"]
        verified = snapshot.get("window") == "Calculator" and "Display is " + expected in display
        print(command, ok, reply, "display", display)
        if not (ok and verified) and snapshot.get("window") == "Calculator":
            controls = "\n".join(f"{e['role']} {e['label']} {'focused' if e['focused'] else ''}"
                                 for e in snapshot["elements"] if e["focused"] or e["role"] in ("button", "text"))
            ctypes.windll.user32.MessageBoxW(0, reply + "\n" + controls, "Readback failure", 0x40000)
        time.sleep(6)
        if not (ok and verified):
            raise SystemExit("Failed readback")
print("PASS: two calculator results. Browser routing fixture only.")
ctypes.windll.user32.MessageBoxW(0, "5 routing checks and live Calculator readbacks 63, 48 passed. Browser mocked.", "Guest smoke", 0x40000)
