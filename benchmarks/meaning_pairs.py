"""Compare live Open Computer Use hint lookups and a pinned matcher on the same synthetic requests."""

from contextlib import closing
import json
import os
from pathlib import Path
import sys
import time

from benchmarks.grounding_lab import COMMIT, FIXTURE, RESOLVER, read_reference
from benchmarks.linux_lab import check, overlay, owned_server, private_x11, process, reply, vanished
from benchmarks.meaning_cases import ADDITIONAL
from benchmarks import mixer_cases, transport_cases
from benchmarks.short_lab import CASES, LABELS, ROLES, snapshot, fixture
from skyfall import meaning
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.finder import parse_target
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session


def names(cases):
    return tuple(parse_target(text)[1] for key in cases for _, text, _ in cases[key])


def serve(child, *, additional=False, mixer=False):
    """A test-only pipe. Each eligible case index may be sent at most once, in order."""
    check(branch().startswith("lab/"), "lab only")
    check(not (additional and mixer), "choose one fixture")
    phrases = names(mixer_cases.CASES if mixer else ADDITIONAL if additional else CASES)
    run = Run()
    previous = -1
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        session._infer(lambda router: meaning.infer(router, ("unspecified toolbar control",)))
        child.stdin.write(b"ready\n")
        child.stdin.flush()
        while True:
            line = child.stdout.readline(8192)
            if line.startswith(b"skyfall-result "):
                result = json.loads(line[15:])
                check(child.wait(timeout=10) == 0, "lab failed")
                break
            check(line.startswith(b"skyfall-case ") and line.strip()[13:].isdigit(), "unexpected request")
            slot = int(line[13:])
            check(previous < slot < len(phrases), "out of order")
            previous = slot
            prompt = meaning.prompt((phrases[slot],))
            labels = session._infer(lambda router: router.labels(prompt, 1))
            child.stdin.write(json.dumps(labels).encode("ascii") + b"\n")
            child.stdin.flush()
    result["probes"] = [e for e in run.events if e["event"] == "probe"]
    run.finish(False)
    print(json.dumps(result, allow_nan=False))


class Relay:
    index = -1
    called = False

    def __init__(self, cases):
        self.cases = cases
        self.phrases = names(cases)

    def labels(self, prompt, count):
        check(count == 1 and not self.called and prompt == meaning.prompt((self.phrases[self.index],)),
              "unexpected prompt or call count")
        self.called = True
        print("skyfall-case", self.index, flush=True)
        labels = json.loads(sys.stdin.readline(256))
        check(isinstance(labels, list) and len(labels) == 1, "bad reply")
        return tuple(labels)


def trial(key, session, relay, matcher, server, display):
    from Xlib import X
    from Xlib.ext import shape

    labels, roles = (mixer_cases.LABELS, mixer_cases.ROLES) if key == "mixer" else (LABELS, ROLES)
    if key == "transport":
        labels, roles = transport_cases.LABELS, transport_cases.ROLES
    with process(sys.executable, "-m", "benchmarks.meaning_pairs", "--fixture", key) as app:
        ready, xid = reply(app).split()
        check(ready == "ready", "fixture not ready")
        owned_server(display, server)
        target = display.create_resource_object("window", int(xid))
        target.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        deadline = time.monotonic()+6
        while True:
            try:
                session.attach(app.pid, find=True)
                finder = session.backend
                nodes = snapshot(finder, key, labels, roles)
                break
            except (ProbeError, RuntimeError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.12)
        paths = {path: labels[key].index(cell["title"]) for path, cell in nodes}
        frame = [cell for _, cell in nodes]
        original, seen = finder._hint, []

        def observe(node, *args, **kwargs):
            seen.append(node.path)
            return original(node, *args, **kwargs)

        finder._hint = observe
        rows = []
        for _, text, _ in relay.cases[key]:
            relay.index += 1
            relay.called = False
            seen.clear()
            hit = matcher(text, frame)
            other = next(paths[p] for p, cell in nodes if cell is hit[0]) if hit else None
            start = time.perf_counter_ns()
            answer = session.preview(text, key != "transport")
            took = elapsed(start)
            actual = None
            if answer["result"] == "scheduled":
                check(len(seen) == 1, "wrong number of targets")
                actual = paths[seen[0]]
                if relay.called:
                    time.sleep(.42)
                layer = overlay(display, finder.guide.child)
                check(layer and not layer.shape_get_rectangles(shape.SK.Input).rectangles, "input shape")
                pos = display.screen().root.translate_coords(layer, 0, 0)
                cell = dict(nodes)[seen[0]]
                check((pos.x, pos.y) == (max(0, cell["x"]-126), max(0, cell["y"]-106)), "wrong origin")
                check(bool(answer.get("inferred")) == relay.called, "missing badge")
            else:
                check(answer["result"] in ("missing", "ambiguous") and not seen, "unexpected result")
            check(session.pending is None and display.get_input_focus().focus == target, "action or focus")
            session.discard()
            vanished(display, finder.guide.child)
            rows.append([actual, other, relay.called, took])
        check(snapshot(finder, key, labels, roles) == nodes and reply(app, "state") == "0", "fixture changed")
        session.disconnect()
        return dict(rows=rows, order=list(paths.values()), activations=0)


def main():
    if sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Use a disposable unprivileged Linux lab guest with the fixed case pipe.")
    if sys.argv[1:] == ["--fixture", "mixer"]:
        return fixture("mixer", mixer_cases.LABELS, mixer_cases.ROLES)
    if sys.argv[1:] == ["--fixture", "transport"]:
        return fixture("transport", transport_cases.LABELS, transport_cases.ROLES)
    if sys.argv[1:] == ["--transport"]:
        matcher, _, _ = read_reference()
        run = Run()
        with private_x11() as (server, display, _), closing(Session(load_config(Path("config.yaml")), run)) as session:
            os.environ.update(GSETTINGS_BACKEND="memory", GIO_USE_VFS="local")
            data = trial("transport", session, Relay(transport_cases.CASES), matcher, server, display)
            check(session.router is None, "unexpected inference")
        run.finish(False)
        print(json.dumps(dict(commit=COMMIT, resolver=RESOLVER, fixture=FIXTURE, transport=data)))
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--fixture" and sys.argv[2] in LABELS:
        return fixture(sys.argv[2])
    if sys.argv[1:] not in (["--pipe"], ["--pipe", "--additional"], ["--pipe", "--mixer"]):
        raise SystemExit("Select a supported fixed case pipe.")
    matcher, _, _ = read_reference()
    result = dict(commit=COMMIT, resolver=RESOLVER, fixture=FIXTURE)
    run = Run()
    check(sys.stdin.readline(10).strip() == "ready", "no host")
    with private_x11() as (server, display, _), closing(Session(load_config(Path("config.yaml")), run)) as session:
        os.environ.update(GSETTINGS_BACKEND="memory", GIO_USE_VFS="local")
        cases = mixer_cases.CASES if "--mixer" in sys.argv else ADDITIONAL if "--additional" in sys.argv else CASES
        relay = session.router = Relay(cases)
        for key in cases:
            result[key] = trial(key, session, relay, matcher, server, display)
    run.finish(False)
    print("skyfall-result", json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
