"""Select pages in a picked desktop tab strip. Only a user-supplied label enters the bridge."""

from base64 import b64encode
from dataclasses import dataclass
import re

from . import editors, meaning
from .advice import SENSITIVE
from .ollama import ProbeError
from .tabs import Strip, boundary_string, intent


_EXCLUDED = frozenset({
    "chrome", "msedge", "msedgewebview2", "firefox", "brave", "opera", "vivaldi", "iexplore",
    "chromium", "waterfox", "librewolf", "arc", "zen", "tor", "browser", "1password", "keepass",
    "keepassxc", "bitwarden", "lastpass", "dashlane", "credentialuibroker", "logonui", "consent",
    "windowssecurity", "sechealthui", "wsl", "cmd", "windowsterminal", "powershell", "pwsh",
})
_ROLES = {"radio button": "radio", "check box": "checkbox", "checkbox": "checkbox", "button": "button"}


def eligible(image):
    """Exclude dedicated handlers and common sensitive apps. The grant still requires a window lease."""
    if type(image) is not str or not image.isprintable() or any(c in image for c in "/\\:"):
        return False
    name = image.casefold()
    return (4 < len(name) <= 128 and name.endswith(".exe") and name not in editors.IMAGES
            and name[:-4] not in _EXCLUDED)


@dataclass(frozen=True, repr=False)
class Goal:
    role: str
    label: str
    inferred: bool = False

    def command(self):
        if self.role == "tab":
            return f"open the {self.label} tab"
        role = "radio button" if self.role == "radio" else self.role
        return f"open the tab with the {self.label} {role}"


def request(text):
    if (type(text) is not str or not 1 <= len(text) <= 140
            or not text.isascii() or not text.isprintable() or SENSITIVE.search(text)):
        return None
    phrase = " ".join(text.lower().split()).rstrip(".!?")
    prefix = r"(?:(?:please|could you|can you) )?(?:open|select|show(?: me)?|switch to|go to|where is) (?:the )?"
    match = re.fullmatch(prefix + r"(.+)", phrase)
    if not match:
        return None
    subject = match[1]
    inferred = False
    control = re.fullmatch(r"tab (?:with|containing|that has) (?:(?:the|a) )?(.+?) (radio button|check ?box|button)", subject)
    if control:
        role, label = _ROLES[control[2]], control[1]
    elif match := re.fullmatch(r"tab (?:where i can|with the button to) (.+)", subject):
        role, label, inferred = "button", match[1], True
    elif subject.endswith(" tab") and intent(subject) is None:
        role, label = "tab", subject[:-4]
    else:
        return None
    if (not 2 <= len(label) <= 48 or not re.fullmatch(r"[a-z][a-z0-9]*(?:[ -][a-z0-9]+){0,5}", label)
            or re.search(r"[0-9]{4}|\b(?:tab|new|close|switch|select|navigate|remove|reset|disable|enable|unlock|auth|key)\b", label)
            or not meaning.permitted(label if inferred else re.sub("[0-9]", "x", label))):
        return None
    return Goal(role, label, inferred)


def resolve(session, goal, guard):
    """The local model proposes a label only. It never receives UI information or chooses actions."""
    if not goal.inferred:
        return goal
    labels = session.model_call(
        lambda: session._infer(lambda router: meaning.infer(router, (goal.label,))), check=guard.check)
    guard.check()
    if type(labels) is not tuple or len(labels) != 1 or not meaning.accepted(goal.label, labels[0]):
        return None
    proposal = Goal("button", labels[0])
    return proposal if request(proposal.command()) == proposal else None


def seek(bridge, goal, origin, limit, handle, guard, verify, progress=None):
    """Acknowledge exactly one move at a time, including the return trip on a miss."""
    if (goal.inferred or request(goal.command()) != goal or type(limit) is not int or not 1 <= limit <= 16):
        raise ProbeError("tabs_invalid_request")
    if guard.signal is None or not re.fullmatch("[a-f0-9]{32}", guard.signal.key):
        raise ProbeError("tabs_input_unavailable")
    label = b64encode(goal.label.encode("ascii")).decode("ascii")
    command = f"seek {goal.role} {label} {limit} {guard.signal.key} {boundary_string(guard.boundary)}"
    direct = goal.role == "tab"
    order = [n for n in range(1, origin.count+1) if n != origin.active]
    current = origin
    moves = 0
    while True:
        verify(guard.stop)
        guard.check()
        reply = bridge._ask(command, cancelled=guard.stop)
        guard.check()
        match = re.fullmatch(r"(step|found|missing|ambiguous|limit) ([1-9][0-9]?)", reply)
        if not match:
            raise ProbeError("tabs_unverified")
        state, destination = match[1], Strip(origin.count, int(match[2]))
        if state != "step":
            break
        if current == destination or moves >= limit or (moves and (current == origin or direct)):
            raise ProbeError("tabs_unverified")
        if not direct and (origin.count > limit or (destination != origin and
                (moves >= len(order) or destination.active != order[moves]))):
            raise ProbeError("tabs_unverified")
        moves += 1
        if progress:
            label = "Returning to the starting tab" if destination == origin else f"Checking tab {destination.active}"
            progress(moves, 1 if direct else origin.count, label)
        current = destination
        command = "continue"
    if (current != destination or (state != "found" and current != origin)
            or (state == "found" and moves and current == origin)
            or (state == "limit" and (direct or moves or origin.count <= limit))
            or (state == "missing" and not direct and origin.count > 1 and moves != origin.count)):
        raise ProbeError("tabs_postcondition")
    verify(guard.stop)
    guard.check()
    if bridge.validate(verified=True) != f"window {handle}" or bridge.read() != current:
        raise ProbeError("tabs_stale")
    guard.check()
    verify(guard.stop)
    return state, current, moves
