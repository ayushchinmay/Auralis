"""Deterministic browser intents. User text never reaches the native helper."""
import re
import subprocess

from .interruption import DispatchGuard
from .windows import compiled_helper


APPLICATIONS = {"chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge"}
LABELS = {"tasks": "Browser Task Manager", "extensions": "Extensions", "settings": "Settings",
          "downloads": "Downloads"}
COMMAND = re.compile(
    r"(?:please )?(?:open|go to|take me to|bring up|where(?: is| are|'s)|where can i find) "
    r"(?:(?:the|my) )?(?:(?P<prefix>(?:google )?chrome|(?:microsoft )?edge)(?:'s)? )?"
    r"(?:browser )?(?:(?P<tasks>task manager)|(?P<settings>settings)|"
    r"(?P<extensions>(?:manage )?extensions|extension manager)|(?P<downloads>downloads))"
    r"(?: (?:in|on|for) (?P<suffix>(?:google )?chrome|(?:microsoft )?edge))?[?.!]?"
)


def intent(text, image):
    if not isinstance(text, str) or not text.isprintable() or len(text) > 160 or not image:
        return None
    browser = {"chrome.exe": "chrome", "msedge.exe": "msedge"}.get(image.lower())
    match = COMMAND.fullmatch(" ".join(text.lower().replace("’", "'").split()))
    if not browser or not match or match["prefix"] and match["suffix"]:
        return None
    app = match["prefix"] or match["suffix"]
    if app and APPLICATIONS[app] != browser:
        return None
    action = next(key for key in LABELS if match[key])
    if browser == "msedge" and action == "downloads":
        return None  # Edge uses a flyout, not a verified page.
    return browser, action


def navigate(run, pid, handle, route, boundary, stop, verify):
    browser, action = route
    with (DispatchGuard(boundary, stop, target_focus=handle) as guard,
          compiled_helper(run, "BrowserNav") as program):
        verify(stop)
        guard.check()
        try:
            result = subprocess.run([program, str(pid), str(handle), browser, action, guard.signal.key],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
        except subprocess.TimeoutExpired:
            return "timeout"
        state = result.stdout.strip().decode("ascii", "ignore")
        if result.returncode == 0 and state in ("opened", "present"):
            verify(None)
            return state
        guard.check()
        return state if state in ("window", "toolbar", "menu", "submenu", "verify") else "unavailable"
