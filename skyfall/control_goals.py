"""Plan desired states once. Only the host may bind and change controls."""
import json
import re
from .interaction import sensitive
from .state_loop import Change, reconcile


def authorized(goal, names):
    """Bound unattended changes to direct instructions with no extra payload."""
    text = goal.strip().rstrip(".!").casefold()
    if not re.match(r"^(?:please )?(?:turn|switch|set|check|uncheck|tick|untick|make sure|enable|disable|select|choose)\b", text):
        return False
    for name in sorted(names, key=len, reverse=True):
        text, count = re.subn(r"(?<!\w)" + re.escape(name.casefold()) + r"(?!\w)", " ", text)
        if count != 1:
            return False
    allowed = {"please", "turn", "switch", "set", "check", "uncheck", "tick", "untick",
               "make", "sure", "enable", "disable", "the", "checkbox", "checkboxes",
               "and", "then", "on", "off", "to", "is", "are", "checked", "unchecked",
               "in", "this", "window", "select", "choose", "option", "selected"}
    return set(text.replace(",", " ").split()) <= allowed


def controls(screen):
    if (screen.get("status") != "ok" or not screen.get("revision")
            or not screen.get("hwnd") or not screen.get("pid")
            or screen.get("browser") or screen.get("fileDialog") or screen.get("protectedContent")):
        return {}
    rows = [e for e in screen["elements"] if e["role"] in ("checkbox", "radiobutton")
            and not e.get("content")]
    if any(not e.get("runtime") for e in rows) or len({e["runtime"] for e in rows}) != len(rows):
        return {}
    return {(e["runtime"], e["label"], e["role"]): e for e in rows}


def plan(agent, goal, targets):
    prompt = """Extract final states for the numbered controls in the current window.
Use request=set only for an explicit instruction to set controls.
Use request=reject for questions, explanations, quoted examples, other apps or additional tasks.
For a checkbox On means checked, Off means unchecked. A chosen radio button is selected.
Do not guess. Use unclear when the desired state is missing. Output JSON."""
    fields = {"request": {"enum": ["set", "reject"]}}
    for i, (_, _, role) in enumerate(targets):
        fields[str(i)] = {"enum": ["On", "Off", "unclear"] if role == "checkbox" else ["selected", "unclear"]}
    schema = dict(type="object", properties=fields, required=list(fields), additionalProperties=False)
    data = json.dumps({"goal": goal, "controls": {i:[role, label] for i, (_, label, role) in enumerate(targets)}})
    try:
        result = json.loads(agent.chat(prompt, data, first=True, schema=schema, tokens=160))
    except json.JSONDecodeError:
        return None
    if (not isinstance(result, dict) or result.keys() != fields.keys()
            or result["request"] != "set"):
        return None
    states = [result[str(i)] for i in range(len(targets))]
    return states if all(s in fields[str(i)]["enum"] for i,s in enumerate(states)) else None


def literal(goal, key):
    """Only a complete affirmative clause can fill in a missing model field."""
    label = r"(?:the )?" + re.escape(key[1])
    rules = (("selected", r"(?:choose|select) "),) if key[2] == "radiobutton" else (
        ("On", r"(?:check|tick|enable|turn on|switch on) "),
        ("Off", r"(?:uncheck|untick|disable|turn off|switch off) "))
    parts = re.split(r"\s+(?:and(?: then)?|then)\s+|,\s*", goal.strip().rstrip(".!"), flags=re.I)
    for clause in parts:
        for state, verb in rules:
            if re.fullmatch(r"(?:please )?" + verb + label + r"(?: in this window)?", clause, re.I):
                return state


def run(agent, goal, initial, stop, report, budget):
    boxes = controls(initial)
    targets = [key for key in boxes if key[1].strip()
               and re.search(r"(?<!\w)" + re.escape(key[1]) + r"(?!\w)", goal, re.I)]
    if not targets:
        return None
    targets.sort(key=lambda key: goal.casefold().find(key[1].casefold()))
    trace = []
    names = [name for _, name, _ in targets]
    radios = [k for k in boxes if k[2] == "radiobutton"]
    chosen = [k for k in targets if k in radios]
    if (len(targets) > min(6, budget) or len(set(n.casefold() for n in names)) != len(names)
            or not authorized(goal, names)
            or any(sensitive(n) or len(n) >= 160 for n in names)
            or any(boxes[k].get("state") not in ("On", "Off") for k in targets if k not in radios)
            or (chosen and (len(chosen) != 1 or len(radios) < 2
                            or sum(boxes[k]["state"] == "selected" for k in radios) != 1
                            or any(boxes[k]["state"] not in ("selected", "not selected") for k in radios)
                            or not re.search(r"\b(?:select|choose) (?:the )?" + re.escape(chosen[0][1]) + r"\b", goal, re.I)))):
        return False, "I couldn't safely identify every control.", trace
    stop.check()
    states = plan(agent, goal, targets)
    if not states:
        return False, "I couldn't determine the requested states.", trace
    changes = []
    for i, key in enumerate(targets):
        explicit = literal(goal, key)
        wanted = states[i]
        if wanted == "unclear":
            if not explicit:
                return False, "Incomplete request. Nothing sent.", trace
            states[i] = wanted = explicit
        elif explicit and wanted != explicit:
            return False, "Plan conflicts with the requested state.", trace
        if key in radios:
            changes.append(Change(key, "select", "", {k:"selected" if k == key else "not selected" for k in radios}))
        else:
            # A model may propose a state, but never invert a literal directive.
            label = re.escape(key[1])
            on = re.search(r"\b(?:check|tick|enable|turn on|switch on) (?:the )?" + label + r"\b", goal, re.I)
            off = re.search(r"\b(?:uncheck|untick|disable|turn off|switch off) (?:the )?" + label + r"\b", goal, re.I)
            if (on and wanted != "On") or (off and wanted != "Off"):
                return False, "Plan conflicts with the requested state.", trace
            changes.append(Change(key, "setCheck", wanted, {key:wanted}))
    return reconcile(agent, initial, controls, changes, stop, report,
                     ", ".join(f"{n} {s}" for n, s in zip(names, states)))
