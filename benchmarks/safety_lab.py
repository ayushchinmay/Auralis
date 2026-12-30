"""Repeatable in-memory fixtures. No arbitrary test command or live desktop path."""

from skyfall.safety import Blocked, Control, Fixture, Sandbox


def exercise(safety, cycles, emit):
    initial = Fixture("editor", (
        Control("document", password=False, tree=True, shortcut=True),
        Control("palette", password=False, shortcut=True, safe_roi=(64, 64)),
        Control("canvas", password=False, safe_roi=(128, 96)),
        Control("secret", password=True, tree=True),
    ))
    plans = [
        dict(op="inspect", risk="read", target="document", window="editor", revision=0),
        dict(op="activate", risk="ui_nav", target="palette", window="editor", revision=0),
        dict(op="inspect", risk="read", target="canvas", window="editor", revision=1),
    ]
    for _ in range(cycles):
        sandbox = Sandbox(initial, safety)
        # One action at a time also respects more restrictive configured batch limits.
        for plan, expected in zip(plans, ("tree", "shortcut", "roi"), strict=True):
            routes = sandbox.run([plan], dry_run=False, grants={"ui_nav"})
            if routes != [expected]:
                raise RuntimeError("fixture route mismatch")
            emit({"event": "fixture", "route": expected, "status": "ok"})
        try:
            sandbox.run([{**plans[-1], "target": "secret"}])
        except Blocked:
            pass
        else:
            raise RuntimeError("password exclusion failed")
        sandbox.stop.physical_input()
        try:
            sandbox.run([plans[-1]])
        except Blocked:
            continue
        raise RuntimeError("cancellation failed")
