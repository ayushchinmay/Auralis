"""Plan desired states once. Only the host may bind and change controls."""
import json
import re
from time import monotonic

from .interaction import sensitive


def authorized(goal, names):
    """Bound unattended changes to direct instructions with no extra payload."""
    text = goal.strip().rstrip(".!").casefold()
    if not re.match(r"^(?:please )?(?:turn|switch|set|check|uncheck|tick|untick|make sure|enable|disable)\b", text):
        return False
    for name in sorted(names, key=len, reverse=True):
        text, count = re.subn(r"(?<!\w)" + re.escape(name.casefold()) + r"(?!\w)", " ", text)
        if count != 1:
            return False
    allowed = {"please", "turn", "switch", "set", "check", "uncheck", "tick", "untick",
               "make", "sure", "enable", "disable", "the", "checkbox", "checkboxes",
               "and", "then", "on", "off", "to", "is", "are", "checked", "unchecked",
               "in", "this", "window"}
    return set(text.replace(",", " ").split()) <= allowed


def controls(screen):
    if (screen.get("status") != "ok" or not screen.get("revision")
            or not screen.get("hwnd") or not screen.get("pid")
            or screen.get("browser") or screen.get("fileDialog") or screen.get("protectedContent")):
        return {}
    return {(e["runtime"], e["label"]): e for e in screen["elements"]
            if e["role"] == "checkbox" and not e.get("content") and e.get("runtime")}


def plan(agent, goal, names):
    prompt = """Extract the requested final states of the named checkboxes in the current window.
Use request=set only for an explicit instruction to change or ensure checkbox states.
Use request=reject for questions, explanations, quoted examples, other apps or additional tasks.
For each numbered checkbox give its requested final state. On means checked, Off means unchecked.
Do not guess. Use unclear when the desired state is missing. Output JSON."""
    fields = {"request": {"enum": ["set", "reject"]}}
    fields.update({str(i): {"enum": ["On", "Off", "unclear"]} for i in range(len(names))})
    schema = dict(type="object", properties=fields, required=list(fields), additionalProperties=False)
    data = json.dumps({"goal": goal, "checkboxes": dict(enumerate(names))})
    try:
        result = json.loads(agent.chat(prompt, data, first=True, schema=schema, tokens=160))
    except json.JSONDecodeError:
        return None
    if (not isinstance(result, dict) or result.keys() != fields.keys()
            or result["request"] != "set"):
        return None
    states = [result[str(i)] for i in range(len(names))]
    return states if all(s in ("On", "Off") for s in states) else None


def run(agent, goal, initial, stop, report, budget):
    boxes = controls(initial)
    targets = [key for key in boxes if key[1].strip()
               and re.search(r"(?<!\w)" + re.escape(key[1]) + r"(?!\w)", goal, re.I)]
    if not targets:
        return None
    targets.sort(key=lambda key: goal.casefold().find(key[1].casefold()))
    trace = []
    names = [name for _, name in targets]
    if (len(targets) > min(6, budget) or len(set(n.casefold() for n in names)) != len(names)
            or not authorized(goal, names)
            or any(sensitive(n) or len(n) >= 160 for n in names)
            or any(boxes[k].get("state") not in ("On", "Off") for k in targets)):
        return False, "I couldn't safely identify every checkbox.", trace
    stop.check()
    states = plan(agent, goal, names)
    if not states:
        return False, "I couldn't determine all requested checkbox states.", trace
    host = agent.desktop
    expected = {key: e["state"] for key, e in boxes.items()}

    def observe():
        stop.check()
        view = host.snapshot()
        if any(view.get(k) != initial[k] for k in ("hwnd", "pid")):
            return view, {}, {}
        items = controls(view)
        return view, items, {key: e["state"] for key, e in items.items()}

    screen, current, actual = observe()
    if actual != expected:
        return False, "The window or controls changed during planning.", trace
    for key, wanted in zip(targets, states):
        if expected[key] == wanted:
            continue
        item = current[key]
        report(f"Setting {key[1]} to {wanted}…")
        agent.point(item, stop)
        stop.check()
        result = host.request("setCheck", revision=screen["revision"], id=str(item["id"]), value=wanted)
        trace.append(dict(action="setCheck", target=key[1], state=wanted, verified=False))
        if result.get("status") != "dispatched":
            return False, result.get("reason", "Checkbox action unconfirmed."), trace
        after = {**expected, key: wanted}
        deadline = monotonic() + 1.6
        while True:
            stop.cancelled.wait(.08)
            screen, current, actual = observe()
            if actual == after:
                expected = after
                trace[-1]["verified"] = True
                break
            if actual != expected or monotonic() >= deadline:
                return False, f"I couldn't verify {key[1]}. Stopped without retrying.", trace
    return True, ", ".join(f"{n} {s}" for n, s in zip(names, states)), trace
