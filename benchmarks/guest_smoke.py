"""Run from the guest-only smoke DVD. No personal profile or network required."""
import contextlib
import ctypes
import os
from pathlib import Path
from queue import SimpleQueue
import sys
import subprocess
import traceback
from threading import Event
import time
import unittest
from urllib.parse import parse_qs, urlsplit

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


def speech_goals():
    """Exercise the real CPU recognizer without a microphone or audio playback."""
    from skyfall import parakeet_cpu
    disc = Path(sys.executable).parent
    if not (disc / "parakeet_cpu.py").exists():
        return None
    # The isolated child requires a script path outside the application zip.
    parakeet_cpu.__file__ = str(disc / "parakeet_cpu.py")
    stop = Event()
    goals = []
    print("Starting offline speech")
    with parakeet_cpu.recognizer(disc, stop) as decode:
        for phrase in ("Hey cursor, open calculator. Multiply nine by seven.",
                       "Hey cursor, open Edge and search for YouTube."):
            audio = subprocess.check_output([str(disc / "Probe.exe"), "--pcm", phrase], timeout=30)
            audio = bytes(6400) + audio + bytes(32000)
            frames = (audio[i:i+640] for i in range(0, len(audio), 640))
            gate = Conversation("Hey cursor")
            parts = []
            for segment in parakeet_cpu.utterances(frames, stop, lambda _: None):
                transcript = decode(segment)
                print("Decoded", transcript)
                value = gate.accept(transcript)
                if value is None:
                    raise AssertionError(f"Wake gate rejected {transcript}")
                if value:
                    parts.append(value)
            goals.append(parts)
    return goals


try:
    spoken = speech_goals()
    if spoken:
        print("After wake gate", spoken)
        if not all(spoken):
            raise AssertionError(f"Wake gate rejected a phrase {spoken}")
except Exception:
    ctypes.windll.user32.MessageBoxW(0, traceback.format_exc()[-800:], "Speech failed", 0x50000)
    raise

def dispatch(desktop, parts):
    if len(parts) == 1:
        return session.open(desktop, Event(), parts[0])
    launch, tail = parts
    ticket = Event()
    if not session.defer(ticket, tail):
        raise AssertionError(f"Unexpected follow-up {tail}")
    ok, reply = session.open(desktop, ticket, launch)
    follow = session.take_followup(ticket, ok)
    if not follow:
        raise AssertionError(f"Launch did not bind follow-up {reply}")
    return session.open(desktop, Event(), follow)


with host.Desktop() as desktop:
    print("Chrome available", desktop.request("resolve", value="Chrome")["status"])
    for command, expected in [(spoken[0] if spoken else ["open calculator. Multiply 9 by 7"], "63"),
                              (["Multiply 8 by 6."], "48")]:
        try:
            ok, reply = dispatch(desktop, command)
        except Exception as error:
            ctypes.windll.user32.MessageBoxW(0, f"{spoken} {error}", "Routing failed", 0x50000)
            raise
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
    command = spoken[1] if spoken else ["open edge and search for youtube"]
    try:
        ok, reply = dispatch(desktop, command)
        screen = desktop.snapshot()
        edits = [e["value"] for e in screen.get("elements", []) if e["role"] == "edit" and not e["content"]]
        observed = any(parse_qs(urlsplit(url.casefold()).query).get("q") == ["youtube"] for url in edits)
        summary = f"{spoken or command}\n{ok} {reply}\n{screen.get('window')} browser={screen.get('browser')}\n{edits!s:.240}"
        passed = not ok and "Windows is offline" in reply and observed and screen.get("browser")
    except Exception as error:
        summary, passed = repr(error), False
    print(summary)
    ctypes.windll.user32.MessageBoxW(0, summary, "Offline Edge " + ("PASS" if passed else "FAIL"), 0x50000)
    if not passed:
        raise SystemExit("Browser address unverified")
print("PASS: calculator and offline Edge address. No online results tested.")
