"""Planner authority lasts for one request and one observed window.

Only independently bound capabilities may change the target or close it.
"""
import re

from .runner import matching_app


def close_request(host, goal, ticket):
    text = goal.strip().rstrip(".!?")
    if re.match(r"^search (?:the web )?for ", text, re.I) or not re.search(r"\b(close|quit|exit|shut down)\b", text, re.I):
        return None
    match = re.fullmatch(r"(?:please )?close (?:the )?(?:(?:entire|whole) )?([\w .-]+?)(?: window)?", text, re.I)
    if not match:
        return False, "Please specify one window or the active tab."
    name = match[1].strip()
    tab = name.casefold() in ("this tab", "active tab", "current tab", "tab")
    if not tab:
        choice = host.request("resolve", value=name)
        if not matching_app(choice, name):
            return False, "I couldn't identify one installed app. Nothing closed."
    view = host.snapshot()
    if (ticket.is_set() or view.get("status") != "ok" or not view.get("revision")
            or view.get("protectedContent") or view.get("fileDialog")):
        return False, "No verified target. Nothing closed."
    if tab:
        items = [e for e in view["elements"] if not e.get("content")]
        tabs = [e for e in items if e["role"] == "tabitem"]
        active = [e["runtime"] for e in tabs if e.get("state") == "selected" and e.get("runtime")]
        buttons = [e for e in items if e["role"] == "button" and e.get("tab") in active
                   and e["label"].casefold() in ("close", "close tab")]
        if not view.get("browser") or len(tabs) < 2 or len(active) != 1 or len(buttons) != 1:
            return False, "I couldn't verify a single closable tab."
        op, params, label = "tabAction", dict(id=str(buttons[0]["id"]), app="", value="close"), "active tab"
    else:
        # CloseTarget checks the resolved app against the captured foreground
        # process and posts WM_CLOSE to that exact handle, never the next one.
        op, params, label = "close", dict(value=choice["app"]), choice["app"]
    if ticket.is_set():
        return False, "Stopped"
    result = host.request(op, revision=view["revision"], **params)
    if result.get("status") == "ok" and result.get("verified"):
        return True, f"Closed {label}."
    return False, result.get("reason", "Closure unconfirmed. I won't retry.")


class WindowScope:
    reads = {"catalog", "resolve", "windowOpen", "anchor", "windows", "front"}
    local = {"capture", "content", "observe", "observing", "pointLabel", "explorerPath",
             "blank", "checkControl", "pointerControl", "describe", "refocus", "setCheck",
             "select", "press", "tabAction", "scroll", "stroke", "drag", "keys", "typeAny"}
    keys = {"up", "down", "left", "right", "home", "end", "pageup", "pagedown", "tab", "shift+tab"}

    def __init__(self, host, stop):
        self.host, self.stop = host, stop
        self.target = self.view = None
        self.revoked = False

    def deny(self, message):
        self.revoked = True
        raise InterruptedError(message)

    def snapshot(self):
        self.stop.check()
        if self.revoked:
            self.deny("Action cancelled.")
        view = self.host.snapshot()
        target = view.get("hwnd"), view.get("pid")
        if (view.get("status") != "ok" or not all(target) or not view.get("revision")
                or view.get("protectedContent") or self.target and self.target != target):
            self.deny("The original window changed or became unavailable. Stopped.")
        self.target, self.view = target, view
        return view

    def act(self, screen, op, index, text=""):
        return self.request(op, revision=screen["revision"], id=str(index), value=text)

    def request(self, op, **params):
        self.stop.check()
        if self.revoked:
            self.deny("Action cancelled.")
        if op == "snapshot":
            return self.snapshot()
        if op in self.reads:
            return self.host.request(op, **params)
        if op not in self.local or not self.view or params.get("revision") != self.view["revision"]:
            self.deny("This action requires a separately verified target.")
        if ((op == "keys" and params.get("value", "").casefold() not in self.keys)
                or (op == "tabAction" and params.get("value") != "select")):
            self.deny("Shortcut or tab action outside the request scope.")
        if op in {"press", "select", "typeAny", "setCheck"}:
            item = next((e for e in self.view["elements"] if str(e.get("id")) == params.get("id")), None)
            if not item or re.search(r"\b(close|quit|exit|shut down)\b", item["label"], re.I):
                self.deny("Unverified control or close action. Stopped.")
            if self.view.get("browser") and item["role"] == "hyperlink":
                from .page_context import dispatch, verify_navigation
                if op != "press":
                    self.deny("Only verified link activation is allowed.")
                result = dispatch(self.host, self.view, item)
                if result.get("status") != "dispatched":
                    self.deny(result.get("reason", "Link activation unconfirmed."))
                verified, message = verify_navigation(self.host, self.view, item, self.stop)
                if not verified:
                    self.deny(message)
                self.view = None
                return result
            if op == "typeAny" and (item["role"] not in ("edit", "document") or item.get("value") != ""):
                self.deny("No empty editor verified.")
        return self.host.request(op, **params)
