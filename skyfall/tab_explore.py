"""Select pages in a picked desktop tab strip. Only an exact target label enters the bridge."""

from base64 import b64encode
from dataclasses import dataclass, replace
from hashlib import sha256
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

# Only for "where I can ..." requests. Never translate a literal tab or control name.
# The result names a button to look for, never an operation to perform on that button.
_VIEW = r"(?:things|everything|it|(?:the |this |my )?(?:page|view|screen))"
_FILE = r"(?:a |an existing |the |this |my )?(?:file|document)"
_TEXT = r"(?:(?:the |this |my )?(?:selected )?text|(?:the |my )selection)"
_BUTTONS = {name: re.compile(pattern) for name, pattern in {
    "zoom in": rf"make {_VIEW} (?:bigger|larger)|magnify {_VIEW}|increase (?:the )?zoom|zoom in on {_VIEW}",
    "zoom out": rf"make {_VIEW} smaller|shrink {_VIEW}|(?:decrease|reduce) (?:the )?zoom|zoom out of {_VIEW}",
    "save": rf"save (?:{_FILE}|(?:my |the )?(?:work|changes))",
    "open": rf"(?:open|load) {_FILE}",
    "print": rf"print (?:{_FILE}|(?:the |this )?page)",
    "copy": rf"copy {_TEXT}",
    "cut": rf"cut {_TEXT}",
    "paste": r"paste (?:text|from (?:the )?clipboard)",
    "undo": r"(?:undo|reverse) (?:the |my )?last (?:change|edit|action)",
    "redo": r"(?:redo|reapply) (?:the |my )?last (?:change|edit|action)",
    "search": r"find (?:text|a word)|search for (?:text|a word)|search (?:the |this )?(?:document|page)",
    "refresh": r"reload|(?:refresh|reload) (?:the |this )?(?:page|view)",
    "settings": r"(?:open|change|adjust) (?:the |my )?(?:settings|preferences)",
    "help": r"(?:get|find|open) help",
    "previous": r"go (?:back )?to (?:the )?previous (?:page|item)",
    "next": r"go to (?:the )?next (?:page|item)",
    "bold": rf"make {_TEXT} bold",
    "italic": rf"make {_TEXT} italic|italicize {_TEXT}",
    "underline": rf"underline {_TEXT}",
}.items()}


def _button_goal(phrase):
    if phrase in meaning.OPERATIONS:
        return None if phrase == "abstain" else Goal("button", phrase)
    matches = [label for label, pattern in _BUTTONS.items() if pattern.fullmatch(phrase)]
    if matches:
        return Goal("button", matches[0]) if len(matches) == 1 else None
    # A model should not choose a direction or one half of a compound request.
    words = set(re.findall("[a-z]+", phrase))
    if (words & {"before", "after", "plus", "also", "either", "neither", "nor", "no", "avoid"}
            or len(words.intersection(meaning.OPERATIONS)) > 1):
        return None
    larger = words & {"magnify", "enlarge", "increase", "bigger", "larger"}
    smaller = words & {"shrink", "reduce", "decrease", "smaller"}
    if "zoom" in words:
        larger |= words & {"in"}
        smaller |= words & {"out"}
        if not larger and not smaller:
            return None
    if larger and smaller:
        return None
    return Goal("button", phrase, inferred=True)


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
    question: str = ""
    desired: bool | None = None
    tab: str = ""
    second_tab: str = ""
    match_state: str = ""
    painted: bool = False

    def command(self):
        if self.painted:
            return replace(self, painted=False).command() + " using windows ocr"
        if self.match_state:
            role = "radio button" if self.role == "radio" else self.role
            state = "not selected" if self.match_state == "unselected" else self.match_state
            return f"open the tab where the {self.label} {role} is {state}"
        if self.second_tab:
            role = "radio button" if self.role == "radio" else self.role
            return f"compare the {self.label} {role} on the {self.tab} and {self.second_tab} tabs"
        if self.tab:
            suffix = f" on the {self.tab} tab"
            if self.question or self.desired is not None or self.inferred:
                return replace(self, tab="").command() + suffix
            role = "radio button" if self.role == "radio" else self.role
            return f"find the {self.label} {role}" + suffix
        if self.inferred and self.role == "checkbox":
            return "find a setting to " + self.label
        if self.desired is not None:
            return f"find and turn {'on' if self.desired else 'off'} {self.label}"
        if self.role == "tab":
            return f"open the {self.label} tab"
        role = "radio button" if self.role == "radio" else self.role
        if self.question:
            state = "not selected" if self.question == "unselected" else self.question
            return f"find out if the {self.label} {role} is {state}"
        return f"open the tab with the {self.label} {role}"


def _display_goal(phrase, infer=None):
    from . import requests, views
    action = requests.resolve(phrase, windows=True, limit=1, infer=infer)
    if action is None and infer is None and requests.display_candidate(phrase):
        return Goal("checkbox", phrase, inferred=True)
    if not action or action.kind != "views":
        return None
    commands, _ = views.parse(action.text, 1)
    return Goal("checkbox", commands[0][0], desired=commands[0][1]) if len(commands) == 1 else None


def request(text):
    if (type(text) is not str or not 1 <= len(text) <= 140
            or not text.isascii() or not text.isprintable() or SENSITIVE.search(text)):
        return None
    phrase = " ".join(text.lower().split()).rstrip(".!?")
    suffix = " using windows ocr"
    if not phrase.endswith(suffix):
        return _parse(phrase)
    # Only the literal headings in a read-only request can be matched
    # against OCR. No cross-tab search, AI substitution or setting change.
    base = phrase.removesuffix(suffix)
    goal = _parse(base)
    if (not goal or goal.inferred or goal.desired is not None or goal.match_state
            or re.search(r"\b(?:ocr|account|accounts|security|privacy|payment|sign in|then)\b", base)):
        return None
    if goal.role == "tab":
        if not re.fullmatch(r"(?:please )?open (?:the )?" + re.escape(goal.label) + " tab", base):
            return None
        names = [goal.label]
    elif goal.tab:
        names = [goal.tab] + ([goal.second_tab] if goal.second_tab else [])
    else:
        return None
    if any(not 3 <= len(name) <= 32 or not re.fullmatch(r"[a-z]+(?: [a-z]+){0,3}", name)
           or "and" in name.split() for name in names):
        return None
    result = replace(goal, painted=True)
    return result if len(result.command()) <= 140 else None


def _parse(phrase):
    conditional = re.fullmatch(
        r"(?:please )?(?:open|find|show me|switch to|go to) the tab where (?:the )?(.+?) is "
        r"(checked|unchecked|on|off|selected|not selected)", phrase)
    if conditional:
        subject, state = conditional.groups()
        if not subject.endswith((" checkbox", " check box", " radio button")):
            if state not in ("checked", "unchecked") or re.search(r"\b(?:button|box|tab|checkbox|radio)\b", subject):
                return None
            subject += " checkbox"
        # Use the same role, sensitive-label and state checks as an inquiry.
        inquiry = _plain(f"find out if the {subject} is {state}")
        if not inquiry or not inquiry.question:
            return None
        result = Goal(inquiry.role, inquiry.label, match_state=inquiry.question)
        return result if len(result.command()) <= 140 else None
    pair = re.fullmatch(r"(?:please )?compare (?:the )?(.+?) (radio button|check ?box) "
                        r"on (?:the )?(.+?) and (?:the )?(.+?) tabs", phrase)
    if pair:
        label, role, first, second = pair.groups()
        if first == second or any(_plain("open the " + name + " tab") != Goal("tab", name)
                                  for name in (first, second)):
            return None
        if _plain(f"open the tab with the {label} {role}") != Goal(_ROLES[role], label):
            return None
        result = Goal(_ROLES[role], label, tab=first, second_tab=second)
        return result if len(result.command()) <= 140 else None
    scoped = re.fullmatch(r"(?:please )?((?:find|is|where is) .+) on (?:the )?(.+) tab", phrase)
    if scoped:
        action, name = scoped.groups()
        page = _plain("open the " + name + " tab")
        if not page or page.role != "tab" or page.label != name:
            return None
        if action.startswith("is "):
            # Only a named page authorizes leaving the current view for a direct question.
            from .control_questions import parse
            question = parse(action)
            if not question or question.role not in ("checkbox", "radio"):
                return None
            if (question.role == "checkbox" and not action.endswith((" checked", " unchecked"))
                    and not re.search(r" check ?box (?:on|off)$", action)):
                return None
            role = "checkbox" if question.role == "checkbox" else "radio button"
            state = "not selected" if question.goal == "unselected" else question.goal
            goal = _plain(f"find out if the {question.name} {role} is {state}")
        elif action.startswith("where is "):
            if not action.endswith((" button", " checkbox", " check box")):
                return None
            goal = _plain("open the tab with " + action.removeprefix("where is "))
        elif action.startswith(("find out ", "find and ", "find a setting to ", "find the setting to ")):
            goal = _plain(action)
        elif action.endswith((" button", " checkbox", " check box")):
            goal = _plain("open the tab with " + action.removeprefix("find "))
        else:
            return None
        if not goal or (goal.inferred and goal.role != "checkbox") or goal.role == "tab":
            return None
        result = replace(goal, tab=name)
        return result if len(result.command()) <= 140 else None
    return _plain(phrase)


def _plain(phrase):
    purpose = re.fullmatch(r"(?:please )?find (?:a|the) setting to ([a-z' -]{4,120})", phrase)
    if purpose:
        return _display_goal(purpose[1])
    change = re.fullmatch(r"(?:please )?find and ((?:turn |switch |show |hide |enable |disable |set ).+)", phrase)
    if change:
        from .views import parse
        commands, _ = parse(change[1], 1)
        return Goal("checkbox", commands[0][0], desired=commands[0][1]) if commands else None
    question = ""
    inquiry = re.fullmatch(r"(?:please )?find out (?:if|whether) (.+? (?:check ?box|radio button)) is "
                           r"(checked|unchecked|on|off|selected|not selected)", phrase)
    if inquiry:
        from .control_questions import parse
        parsed = parse(f"is {inquiry[1]} {inquiry[2]}")
        if not parsed:
            return None
        question = parsed.goal
        phrase = f"open the tab with {inquiry[1]}"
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
    return _button_goal(label) if inferred else Goal(role, label, question=question)


def resolve(session, goal, guard):
    """Only user words reach inference. A proposed display change needs separate approval."""
    if not goal.inferred:
        return goal
    if goal.role == "checkbox":
        if request(goal.command()) != goal:
            return None
        def infer(operation):
            return session.model_call(lambda: session._infer(operation), check=guard.check)
        proposal = _display_goal(goal.label, infer)
        guard.check()
        if proposal and goal.tab:
            proposal = replace(proposal, tab=goal.tab)
        return proposal if proposal and request(proposal.command()) == proposal else None
    labels = session.model_call(
        lambda: session._infer(lambda router: meaning.infer(router, (goal.label,))), check=guard.check)
    guard.check()
    if type(labels) is not tuple or len(labels) != 1 or not meaning.accepted(goal.label, labels[0]):
        return None
    proposal = Goal("button", labels[0])
    return proposal if request(proposal.command()) == proposal else None


def _compare(bridge, command, role, origin, limit, handle, guard, verify, progress):
    """Approve only the two resolved pages and a return to the starting page."""
    def exchange(message):
        verify(guard.stop)
        guard.check()
        line = bridge._ask(message, cancelled=guard.stop)
        guard.check()
        return line

    reply = exchange(command)
    path = []
    moves = 0
    current = origin.active
    early_return = False
    if plan := re.fullmatch(r"pair ([1-9][0-9]?) ([1-9][0-9]?)", reply):
        first, second = (Strip(origin.count, int(n)).active for n in plan.groups())
        if first == second:
            raise ProbeError("tabs_unverified")
        path = [n for n in (first, second) if n != current] + [current]
        if len(path) > limit:
            raise ProbeError("tabs_unverified")
        reply = exchange("continue")
        while step := re.fullmatch(r"step ([1-9][0-9]?)", reply):
            target = int(step[1])
            if moves == 1 and len(path) == 3 and target == origin.active:
                early_return = True
            elif early_return or moves >= len(path) or target != path[moves]:
                raise ProbeError("tabs_unverified")
            moves += 1
            if progress:
                progress(moves, len(path), "Returning to the starting tab" if target == origin.active
                         else f"Checking tab {target}")
            current = target
            reply = exchange("continue")
    if current != origin.active:
        raise ProbeError("tabs_postcondition")
    result = reply
    if reply.startswith("compared "):
        states = reply.split(" ")[1:]
        allowed = ("checked", "unchecked", "mixed") if role == "checkbox" else ("selected", "unselected")
        if not path or moves != len(path) or len(states) != 2 or any(s not in allowed for s in states):
            raise ProbeError("tabs_unverified")
        result = tuple(states)
    elif reply not in ("missing", "ambiguous", "unreadable") and not (reply == "limit" and not path and limit < 3):
        raise ProbeError("tabs_unverified")
    verify(guard.stop)
    guard.check()
    if bridge.validate(verified=True) != f"window {handle}" or bridge.read() != origin:
        raise ProbeError("tabs_stale")
    guard.check()
    verify(guard.stop)
    return result, origin, moves


def seek(bridge, goal, origin, limit, handle, guard, verify, progress=None, *, ocr_approved=False):
    """Acknowledge exactly one move at a time, including the return trip on a miss."""
    if (goal.inferred or request(goal.command()) != goal or type(limit) is not int or not 1 <= limit <= 16
            or type(ocr_approved) is not bool or goal.painted is not ocr_approved):
        raise ProbeError("tabs_invalid_request")
    if guard.signal is None or not re.fullmatch("[a-f0-9]{32}", guard.signal.key):
        raise ProbeError("tabs_input_unavailable")
    label = b64encode(goal.label.encode("ascii")).decode("ascii")
    mode = "display" if goal.desired is not None else ("read-" if goal.question else "") + goal.role
    if goal.match_state:
        mode = "match-" + goal.match_state
    if goal.second_tab:
        mode = "compare-" + mode
    if goal.painted:
        mode = "painted-" + mode
    command = f"seek {mode} {label} {limit} {guard.signal.key} {boundary_string(guard.boundary)}"
    if goal.second_tab:
        names = " ".join(b64encode(name.encode("ascii")).decode("ascii") for name in (goal.tab, goal.second_tab))
        command += " " + names
        return _compare(bridge, command, goal.role, origin, limit, handle, guard, verify, progress)
    key = None
    preferred = 0
    route = None
    if not (goal.tab or goal.question or goal.match_state or goal.desired is not None or goal.role == "tab"):
        key = sha256(goal.command().encode("ascii")).digest()
        prior = bridge.control_routes.pop(key, None)
        if prior:
            index, token = prior
            if index <= origin.count and index != origin.active and limit >= 2:
                preferred = index
                command += f" @{index}:{token}"
    if goal.tab:
        command += " " + b64encode(goal.tab.encode("ascii")).decode("ascii")
    direct = goal.role == "tab"
    required = 2 if goal.tab else origin.count
    order = [n for n in range(1, origin.count+1) if n != origin.active]
    current = origin
    jumped = False
    moves = 0
    while True:
        verify(guard.stop)
        guard.check()
        reply = bridge._ask(command, cancelled=guard.stop)
        guard.check()
        match = re.fullmatch(r"(step|jump|found|missing|ambiguous|limit|unreadable) ([1-9][0-9]?)"
                             r"(?: ([a-z]+)(?: ([A-Za-z0-9+/]{43}=))?)?", reply)
        if not match:
            raise ProbeError("tabs_unverified")
        state, destination = match[1], Strip(origin.count, int(match[2]))
        reading = match[3]
        if state == "unreadable" and not (goal.match_state or (goal.question and goal.tab)):
            raise ProbeError("tabs_unverified")
        if goal.match_state and state == "found":
            if reading != goal.match_state or match[4]:
                raise ProbeError("tabs_unverified")
        elif goal.desired is not None and state == "found":
            if reading not in ("checked", "unchecked", "mixed") or not match[4]:
                raise ProbeError("tabs_unverified")
            reading = (reading, match[4])
        elif state == "found" and key and reading == "route" and match[4]:
            route, reading = match[4], None
        elif match[4]:
            raise ProbeError("tabs_unverified")
        elif goal.question and state == "found":
            allowed = ("checked", "unchecked", "mixed") if goal.role == "checkbox" else ("selected", "unselected")
            if reading not in allowed:
                raise ProbeError("tabs_unverified")
        elif reading:
            raise ProbeError("tabs_unverified")
        if state == "jump":
            if moves or destination.active != preferred:
                raise ProbeError("tabs_unverified")
            jumped = True
            order.remove(preferred)
            order.insert(0, preferred)
        elif state != "step":
            break
        if current == destination or moves >= limit or (moves and (current == origin or direct)):
            raise ProbeError("tabs_unverified")
        if goal.tab:
            if limit < 2 or (moves and destination != origin):
                raise ProbeError("tabs_unverified")
        elif jumped and origin.count > limit:
            if moves and destination != origin:
                raise ProbeError("tabs_unverified")
        elif not direct and (origin.count > limit or (destination != origin and
                (moves >= len(order) or destination.active != order[moves]))):
            raise ProbeError("tabs_unverified")
        moves += 1
        if progress:
            label = "Returning to the starting tab" if destination == origin else f"Checking tab {destination.active}"
            progress(moves, 1 if direct else 2 if jumped and required > limit else required, label)
        current = destination
        command = "continue"
    if (current != destination or (state != "found" and current != origin)
            or (state == "found" and moves and current == origin)
            or (state == "limit" and (direct or (moves and not jumped) or required <= limit or origin.count == 1))
            or (state == "missing" and not goal.tab and not direct and origin.count > 1 and moves != origin.count)):
        raise ProbeError("tabs_postcondition")
    verify(guard.stop)
    guard.check()
    if bridge.validate(verified=True) != f"window {handle}" or bridge.read() != current:
        raise ProbeError("tabs_stale")
    guard.check()
    verify(guard.stop)
    if route and not guard.stop.is_set():
        bridge.control_routes[key] = (current.active, route)
        if len(bridge.control_routes) > 16:
            bridge.control_routes.pop(next(iter(bridge.control_routes)))
    return reading or state, current, moves
