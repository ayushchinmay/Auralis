"""Local, state-grounded desktop planning for the floating Windows bar."""
from dataclasses import dataclass
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import re

from . import launch, named_window, store_apps, target
from .ollama import ModelStop, ProbeError


@dataclass(frozen=True)
class Window:
    pid: int
    hwnd: int
    app: str
    image: str


def windows(desktop):
    """Z-order, no document titles, URLs, field values or screenshots."""
    found = []
    for pid, hwnd, _ in desktop.roots(None):
        if pid == os.getpid() or not (desktop.ready(hwnd) or desktop.restorable(hwnd)):
            continue
        try:
            with target.bind(pid, hwnd) as check:
                image = check.image_path()
                if not image:
                    continue
                app = Path(image).stem.lower()
                if not re.fullmatch(r"[a-z0-9][a-z0-9 ._-]{0,39}", app):
                    continue
                if app in ("shellexperiencehost", "searchhost", "startmenuexperiencehost",
                           "textinputhost", "lockapp", "applicationframehost", "dwm"):
                    continue
                if app in named_window.WINDOWS_APPS:
                    name = c.create_unicode_buffer(128)
                    desktop.window_class(hwnd, name, len(name))
                    if name.value != named_window.WINDOWS_APPS[app][0]:
                        continue
                    if app in store_apps.APPS and not store_apps.matches(app, image, check.package_identity()):
                        continue
                    if os.path.normcase(image) not in set(named_window._paths(app, desktop.folder)):
                        continue
                found.append(Window(pid, hwnd, app, image))
        except (ProbeError, OSError):
            continue
    user = c.WinDLL("user32")
    user.GetForegroundWindow.restype = w.HWND
    foreground = user.GetForegroundWindow()
    return sorted(found, key=lambda window: window.hwnd != foreground)


def label(app):
    return launch.CATALOG[app].title if app in launch.CATALOG else app


def generate(router, prompt, schema, limit):
    request = dict(router.request, options=dict(router.request["options"], num_predict=limit))
    result, _ = router._generate(prompt, schema, request)
    try:
        if result.get("done") is True:
            return json.loads(result["response"])
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    raise ProbeError("invalid_decision")


def plan(router, text, running, previous):
    apps = list(dict.fromkeys([*running, *launch.CATALOG]))
    actions = ["open", "switch", "minimize", "maximize", "other"]
    # Only grant mutating tools when the request provides positive evidence.
    # An app name alone (especially Paint) cannot authorize editing a document.
    words = text.casefold()
    if not re.search(r"\b(no|not|never|don.t|without|avoid|except)\b", words):
        if re.search(r"\b(draw|sketch|illustrate|doodle|render|trace)\b|\bpaint (?:me |a |an |the )|\b(picture|drawing|illustration|sketch) of\b", words):
            actions.append("draw")
        if any(close_requested(text, app, previous) for app in apps):
            actions.append("close")
    fields = {"action": {"type": "string", "enum": actions},
              "app": {"type": "string", "enum": [*apps, "none"]}}
    schema = {"type": "object", "properties": {"steps": {"type": "array", "minItems": 1,
              "maxItems": 4, "items": {"type": "object", "properties": fields,
              "required": list(fields), "additionalProperties": False}}},
              "required": ["steps"], "additionalProperties": False}
    prompt = (
        "Interpret one spoken Windows command. Return only requested actions in order. "
        "open means launch or focus; switch means bring an existing app forward. "
        "Use close ONLY if explicitly asked to close a window. Never infer closing when switching. "
        "Use only tools in this list: " + json.dumps(actions) + ". "
        + ("Use draw mspaint for an illustration. It launches Paint too. Omit redundant open. "
           if "draw" in actions else "") +
        "'open a website in Edge' => other none. 'bring up Excel' => open excel. "
        "Return other/none for website, settings, file, help or unrelated requests, "
        "negative instructions, missing capabilities or unclear targets. Never invent extra tasks. "
        "Application keys and display names: " + json.dumps({a:label(a) for a in apps}) +
        "\nRunning apps in front-to-back order: " + json.dumps(running) +
        "\nLast app used by assistant: " + json.dumps(previous) + "\nRequest: " + json.dumps(text))
    value = generate(router, prompt, schema, 108)
    steps = value.get("steps") if isinstance(value, dict) else None
    if not isinstance(steps, list) or not 1 <= len(steps) <= 4:
        raise ProbeError("invalid_decision")
    result = []
    for step in steps:
        if (not isinstance(step, dict) or step.get("action") not in actions or
                step.get("app") not in apps + ["none"]):
            raise ProbeError("invalid_decision")
        action, app = step["action"], step["app"]
        if action == "other" or app == "none":
            return []
        if action == "draw" and app != "mspaint":
            return []
        if action == "close" and not close_requested(text, app, previous):
            return []
        result.append((action, app))
    return result


def close_requested(text, app, previous):
    words = text.casefold()
    if (not re.search(r"\b(close|quit|exit|shut|dismiss)\b", words) or
            re.search(r"\b(no|not|never|don.t|without|except|avoid|all|tab|tabs|unsaved|discard)\b", words)):
        return False
    names = [name for name,key in launch.ALIASES.items() if key == app] + [app]
    return (any(re.search(r"\b" + re.escape(n) + r"\b", words) for n in names) or
            previous == app and re.search(r"\b(it|that|this window)\b", words))


def focus(desktop, hwnd, stop):
    """Restore first, then wait for the asynchronous foreground transition."""
    user = c.WinDLL("user32")
    user.GetForegroundWindow.restype = w.HWND
    if stop.is_set():
        raise ProbeError("tabs_cancelled")
    if desktop.iconic(hwnd):
        desktop.show_async(hwnd, 9)
        for _ in range(30):
            if not desktop.iconic(hwnd) or stop.wait(.02):
                break
    for attempt in range(2):
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        if user.GetForegroundWindow() != hwnd:
            if attempt:
                # Windows can deny a second voice switch after the first app
                # receives input. Refresh the pointer without moving or clicking.
                if any(user.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 4, 16, 17, 18, 27)):
                    raise ProbeError("tabs_cancelled")
                user.mouse_event(1, 0, 0, 0, 0)
                if stop.wait(.025):
                    raise ProbeError("tabs_cancelled")
            desktop.activate(hwnd)
        for _ in range(15):
            if user.GetForegroundWindow() == hwnd and desktop.ready(hwnd):
                return
            if stop.wait(.02):
                raise ProbeError("tabs_cancelled")
    raise ProbeError("named_focus")


def operate(desktop, window, action, stop):
    name, hwnd = label(window.app), window.hwnd
    with target.bind(window.pid, hwnd) as check:
        if check.image_path() != window.image or stop.is_set():
            raise ProbeError("tabs_cancelled")
        if action == "minimize":
            desktop.show_async(hwnd, 6)
            for _ in range(30):
                if desktop.iconic(hwnd):
                    return name + " minimized"
                if stop.wait(.03):
                    break
            raise ProbeError("named_focus")
        focus(desktop, hwnd, stop)
        if action in ("open", "switch"):
            return name + " is open"
        user = c.WinDLL("user32")
        check()
        if stop.is_set() or launch.input_boundary()[1] != hwnd:
            raise ProbeError("tabs_cancelled")
        if action == "maximize":
            desktop.show_async(hwnd, 3)
            for _ in range(30):
                if user.IsZoomed(w.HWND(hwnd)):
                    return name + " maximized"
                if stop.wait(.03):
                    break
            raise ProbeError("named_focus")
        if action != "close" or not user.PostMessageW(w.HWND(hwnd), 0x10, 0, 0):
            raise ProbeError("named_focus")
        # Request normal close. Never dismiss a prompt, discard, or kill a process.
        for _ in range(50):
            if not user.IsWindow(w.HWND(hwnd)) or not desktop.visible(hwnd):
                return name + " closed"
            if not desktop.enabled(hwnd) or stop.wait(.04):
                break
        return None


class Agent:
    def __init__(self, session):
        self.session = session
        self.previous = None
        self.last_window = None
        self.progress = ""
        self.model = None

    def infer(self, task, stop):
        def route(router):
            self.model = router.row["candidate"]
            return task(router)
        with ModelStop() as signal:
            signal.cancelled = stop
            return self.session._infer(route)

    def run(self, text, origin, stop):
        from . import paint_drawing
        desktop = named_window.Desktop()
        seen = windows(desktop)
        running = list(dict.fromkeys(win.app for win in seen))
        self.progress = "Planning locally…"
        steps = self.infer(lambda r: plan(r, text, running, self.previous), stop)
        if not steps:
            return None
        summary = ""
        for action, app in steps:
            if stop.is_set() or not store_apps._input_desktop():
                raise ProbeError("tabs_cancelled")
            live = [win for win in windows(desktop) if win.app == app]
            if action == "draw":
                self.progress = "Designing strokes…"
                strokes = self.infer(lambda router: paint_drawing.design(router, text), stop)
                self.progress = "Drawing in Paint…"
                summary = paint_drawing.draw(strokes, self.session.run, stop, desktop, live)
            elif live:
                window = live[0]
                if (action == "close" and launch.input_boundary()[1] == origin
                        and self.last_window in live):
                    window = self.last_window
                if action == "close" and (window not in seen or
                        len(live) > 1 and launch.input_boundary()[1] != window.hwnd and window != self.last_window):
                    return "Choose the window to close", "Bring it forward and ask again."
                summary = operate(desktop, window, action, stop)
                if summary is None:
                    return label(app) + " is waiting", "Check for a save prompt. Your changes were left alone."
            elif action == "open" and app in launch.CATALOG:
                self.progress = "Opening " + label(app) + "…"
                launch.open_only(app, origin, stop, foreground=launch.input_boundary()[1], activate=focus)
                summary = label(app) + " is open"
            else:
                return label(app) + " is not open", "Ask me to open it first."
            self.previous = None if action == "close" else app
            if self.previous is None:
                self.last_window = None
                continue
            front = launch.input_boundary()[1]
            self.last_window = next((w for w in windows(desktop)
                                     if w.hwnd == front and w.app == self.previous), None)
        return summary, ""
