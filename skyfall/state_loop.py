"""Reconcile bounded UI goals from live observations. Never replay a write."""
from dataclasses import dataclass
from time import monotonic


@dataclass(frozen=True)
class Change:
    target: tuple
    op: str
    value: str
    # Complete set of allowed changes, including deselected peers.
    effects: dict


def reconcile(agent, initial, observe, changes, stop, report, summary, *, stable=1):
    trace = []
    def fail(message):
        return False, message, trace

    def read(view):
        if (view.get("status") != "ok" or not view.get("revision") or view.get("protectedContent")
                or view.get("fileDialog") or any(not view.get(k) or view[k] != initial[k]
                                               for k in ("hwnd", "pid"))):
            return {}, {}
        items = observe(view)
        return items, {key: e["state"] for key, e in items.items()}

    host = agent.desktop
    _, expected = read(initial)

    def observe_again():
        # A time-limited accessibility scan may return only a subset. Never
        # retry a different identity, a changed state or a lost window.
        for attempt in range(3):
            stop.check()
            view = host.snapshot()
            items, actual = read(view)
            if not actual or not actual.items() < expected.items() or attempt == 2:
                return view, items, actual
            stop.cancelled.wait(.12)

    desired = {}
    for step in changes:
        if (step.target not in step.effects or not step.effects.keys() <= expected.keys()
                or any(key in desired and desired[key] != value for key, value in step.effects.items())):
            return fail("Missing or conflicting targets. Nothing sent.")
        desired.update(step.effects)
    if not desired:
        return fail("No verifiable change requested.")
    stop.check()
    view, items, actual = observe_again()
    if actual != expected:
        return fail("The window or controls changed during planning.")
    pending = list(changes)
    while pending:
        stop.check()
        step = pending.pop(0)
        after = expected | step.effects
        if after == expected:
            continue
        item = items[step.target]
        report("Setting " + item["label"] + "…")
        agent.point(item, stop)
        stop.check()
        # UIA indices are valid for exactly one observation. Rebind after motion.
        view, items, actual = observe_again()
        if actual != expected:
            return fail("Controls changed before input.")
        target = items[step.target]
        params = dict(revision=view["revision"], id=str(target["id"]), value=step.value)
        if step.op == "tabAction":
            params["app"] = ""
        stop.check()
        result = host.request(step.op, **params)
        trace.append(dict(action=step.op, target=target["label"], runtime=target["runtime"],
                          state=step.effects[step.target], verified=False))
        if result.get("status") not in ("dispatched", "ok"):
            return fail(result.get("reason", "Action unconfirmed. Stopped."))
        deadline = monotonic() + 1.8
        matches = 0
        while True:
            stop.cancelled.wait(.09)
            stop.check()
            view = host.snapshot()
            items, actual = read(view)
            if actual == after:
                matches += 1
                if matches >= stable:
                    expected = after
                    trace[-1]["verified"] = True
                    break
            elif (actual and actual.keys() < expected.keys() and
                  (actual.items() <= expected.items() or actual.items() <= after.items()) and not matches):
                pass
            elif actual != expected or matches:
                return fail("Unexpected control change. No further input sent.")
            if monotonic() >= deadline:
                return fail("Could not verify the action. Stopped without retrying.")
    if not desired.items() <= actual.items():
        return fail("Required final state missing.")
    return True, summary, trace
