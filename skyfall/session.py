"""Short-lived references for follow-ups. Previous turns never authorize a new action."""
from time import monotonic
import json
import re

from .interaction import sensitive


def scope(screen):
    if not screen.get("hwnd") or screen.get("protectedContent"):
        return None
    tab = ""
    if screen.get("browser"):
        selected = [e for e in screen["elements"] if e["role"] == "tabitem"
                    and not e.get("content") and e.get("state") == "selected"]
        if len(selected) != 1 or not selected[0].get("tab"):
            return None
        tab = selected[0]["tab"]
    return screen["hwnd"], screen.get("pid"), tab


class VerifiedContext:
    """One-use reference to state we actually observed, never model prose."""
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.clear()

    def clear(self):
        self.identity, self.effects, self.until = None, (), 0

    @staticmethod
    def identity_of(view):
        if (view.get("status") != "ok" or not view.get("pid") or view.get("fileDialog")
                or not scope(view)):
            return None
        tabs = [e for e in view["elements"] if e["role"] == "tabitem" and not e.get("content")]
        selected = [e.get("runtime") for e in tabs if e.get("state") == "selected"]
        if tabs and (len(selected) != 1 or not selected[0]):
            return None
        return scope(view), tuple(selected)

    def remember(self, view, trace):
        self.clear()
        if not trace or not all(e.get("verified") and e.get("runtime") and
                                e.get("action") in ("setCheck", "select", "tabAction") for e in trace):
            return
        self.identity = self.identity_of(view)
        self.effects = tuple((e["runtime"], e["target"], e["state"]) for e in trace)
        self.until = self.clock() + 90

    def consume(self, view):
        identity, effects, until = self.identity, self.effects, self.until
        self.clear()
        if not identity or self.clock() >= until or self.identity_of(view) != identity:
            return ()
        live = {(e.get("runtime"), e.get("label"), e.get("state")) for e in view["elements"]}
        if not all(effect in live for effect in effects):
            return ()
        return tuple(("Verified control", f"{name}: {state}") for _,name,state in effects)


class Memory:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.clear()

    def clear(self):
        self.key = None
        self.until = 0
        self.turns = ()

    def recall(self, screen):
        if self.clock() >= self.until or self.key != scope(screen) or self.key is None:
            self.clear()
        return self.turns

    def remember(self, screen, request, operations):
        self.recall(screen)
        key = scope(screen)
        if (not key or not operations or sensitive(request) or
                any(op in {"write", "type", "search", "goto", "say", "close"} for op in operations)):
            self.clear()
            return
        self.key = key
        self.until = self.clock() + 90
        self.turns = (*self.turns[-2:], (request[:180], tuple(operations[-6:])))

    def prompt(self, request, screen):
        history = self.recall(screen)
        if not history:
            return request
        return ("Earlier requests and actions on this same target, for pronouns only. "
                "Do not replay these actions: " + json.dumps(history, ensure_ascii=False)
                + "\nCurrent request: " + request)


def tab_scope(request):
    # Negative boundary on the window capability, independent of any model response.
    return bool(re.search(r"\btabs?\b", request, re.IGNORECASE))


def tab_operation(agent, screen, goal, operation, stop, progress, named):
    """Select a tab by runtime identity. Closing requires its own verified child button."""
    from .operations import focus
    if not screen.get("browser") or not scope(screen):
        return False, "Bring the browser tab you mean to the front."
    tabs = [t for t in screen["elements"] if t["role"] == "tabitem" and not t.get("content")]
    selected = next(t for t in tabs if t.get("state") == "selected")
    verb, _, app = operation.strip().partition(" ")
    if verb == "close" and len(tabs) < 2:
        return False, "That’s the last tab. I left the window open."
    # Resolve a pronoun only against the tab we selected ourselves on the previous turn.
    # A changed window, process, selection, or expired session invalidates this binding.
    recent = agent.memory.recall(screen)
    follows_tab = bool(recent and recent[-1][1][-1] == "tab")
    if not tab_scope(goal) and not follows_tab:
        return False, "Which tab do you mean?"
    if app and not named(app, goal):
        if follows_tab:
            app = ""
        elif app.casefold() in screen.get("window", "").casefold():
            # Treat a model-supplied name matching the already-foreground browser as implicit context.
            app = ""
        else:
            return False, "I couldn’t verify which browser you mean."
    if verb == "close":
        controls = [t for t in screen["elements"] if t["role"] == "button" and not t.get("content")
                    and t.get("tab") == selected["tab"] and t["label"].casefold() in ("close", "close tab")]
        if len(controls) != 1:
            return False, "I couldn’t identify this tab’s close button. The window stays open."
        item, action = controls[0], "close"
        progress("Closing the active tab…")
    elif verb in ("next", "previous"):
        if len(tabs) < 2:
            return False, "There’s no other tab."
        delta = 1 if verb == "next" else -1
        item, action = tabs[(tabs.index(selected)+delta) % len(tabs)], "select"
        progress("Switching tabs…")
    else:
        return False, "I couldn’t identify which tab action you meant."
    focus(agent.desktop, screen, stop)
    agent.point(item, stop)
    stop.check()
    result = agent.desktop.request("tabAction", revision=screen["revision"], id=str(item["id"]),
                                   value=action, app=app)
    if not result.get("verified"):
        return False, result.get("reason", "Tab change unverified.")
    return True, "Closed the active tab" if action == "close" else "Switched tabs"
