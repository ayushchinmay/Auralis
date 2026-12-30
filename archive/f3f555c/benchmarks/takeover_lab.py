"""Compare cancellation decisions on a fixed set of untagged events. Run only in a disposable guest."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from benchmarks.linux_lab import check, desktop, owned_server, reply
from skyfall.audit import branch
from skyfall.linux_input import X11Boundary, X11Guard
from skyfall.ollama import ProbeError


COMMIT = "855d3eeb535fd69f07bb223c2dac695e5e71addf"
SOURCE = "a61e392211c09142875e2e5a6e807a1ba0be5e3b0ec8b61bc8e1284a497b40ff"
TRACES = {
    "quiet": (),
    "one_move": (("motion", 0),),
    "two_moves": (("motion", 0), ("motion", 90)),
    "three_quick": (("motion", 0), ("motion", 80), ("motion", 160)),
    "three_slow": (("motion", 0), ("motion", 180), ("motion", 360)),
    "button": (("button", 0),),
    "wheel": (("scroll", 0),),
    "key": (("key", 0),),
    "escape": (("escape", 0),),
    "double_escape": (("escape", 0), ("escape", 170)),
}


def reference():
    # The only external source accepted here is the reviewed, content-pinned file.
    raw = Path("safety.rs").read_bytes()
    check(sha256(raw).hexdigest() == SOURCE, "unexpected public source")
    src = raw.decode()
    selected = src[src.index("/// Tag put"):src.index("/// What a client without UI")]
    # Alpine 3.22 uses Rust 1.87. Desugar one let-chain in the Escape timer for that compiler.
    # The complete InputArbiter implementation is unchanged.
    start = selected.index("if let Some(last) = self.last_escape")
    end = selected.index("{", start)
    condition = selected[start:end].split("&&", 1)[1].strip()
    compat = selected[:start] + f"if self.last_escape.is_some_and(|last| {condition}) " + selected[end:]
    check(compat.split("impl InputArbiter")[1] == selected.split("impl InputArbiter")[1], "arbiter changed")
    adapter = r"""
fn main() {
    use std::io::{self, BufRead};
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut fields = line.split_whitespace();
        let busy = fields.next().unwrap() == "busy";
        let mut arbiter = InputArbiter::new();
        let mut first = 0;
        let mut all = false;
        for (i, raw) in fields.enumerate() {
            let (word, when) = raw.split_once('@').unwrap();
            let kind = match word {
                "motion" => UserEventKind::MouseMove,
                "button" => UserEventKind::MouseDown,
                "scroll" => UserEventKind::Scroll,
                "key" | "escape" => UserEventKind::KeyDown{escape: word == "escape"},
                _ => unreachable!(),
            };
            let event = UserEvent{kind, tag: 0, t: when.parse::<f64>().unwrap()/1000.0};
            let decision = arbiter.observe(event, busy && first == 0);
            if decision != Decision::Ignore && first == 0 { first = i+1; }
            all |= decision == Decision::KillAll;
        }
        println!("{} {}", first, all);
    }
}
"""
    with TemporaryDirectory() as folder:
        path = Path(folder)
        program = path / "compare"
        (path/"compare.rs").write_text(compat + adapter)
        subprocess.run(["rustc", "--edition=2021", "-o", program, path/"compare.rs"],
                       check=True, timeout=30)
        results = {}
        for mode, busy in [("drive", "busy"), ("guide", "idle")]:
            lines = [busy + " " + " ".join(f"{k}@{ms}" for k, ms in seq) for seq in TRACES.values()]
            response = subprocess.run([program], input="\n".join(lines)+"\n", text=True,
                                      capture_output=True, check=True, timeout=10)
            rows = response.stdout.splitlines()
            check(len(rows) == len(TRACES), "incomplete decisions")
            results[mode] = {}
            for name, row in zip(TRACES, rows):
                index, all_stopped = row.split()
                check((all_stopped == "true") == (name == "double_escape"), "Escape latch")
                results[mode][name] = int(index)
    return results


def inject(server, display, event, seq):
    from Xlib import X, XK
    from Xlib.ext import xtest
    owned_server(display, server)
    if event == "motion":
        xtest.fake_input(display, X.MotionNotify, x=34+seq, y=30+seq)
    else:
        if event in ("button", "scroll"):
            down, up, detail = X.ButtonPress, X.ButtonRelease, 1 if event == "button" else 4
        else:
            down, up = X.KeyPress, X.KeyRelease
            detail = display.keysym_to_keycode(XK.XK_Escape if event == "escape" else XK.XK_F8)
        xtest.fake_input(display, down, detail)
        xtest.fake_input(display, up, detail)
    display.sync()


def replay(server, display, app, xid):
    from Xlib import X
    owned_server(display, server)
    target = display.create_resource_object("window", xid)
    target.set_input_focus(X.RevertToParent, X.CurrentTime)
    display.sync()
    results = {}
    for name, trace in TRACES.items():
        inject(server, display, "motion", 0)  # reset to an empty part of this private screen
        first = 0
        with X11Guard(X11Boundary()) as guard:
            start = time.monotonic()
            if not trace:
                guard.dwell(.4)
            for index, (kind, ms) in enumerate(trace, 1):
                time.sleep(max(0, start + ms/1000 - time.monotonic()))
                inject(server, display, kind, index)
                try:
                    guard.check()
                    check(not first, "cancelled guard rearmed")
                except ProbeError as error:
                    check(str(error) == "tabs_cancelled", "unexpected input error")
                    first = first or index
        check(display.get_input_focus().focus == target, "test changed focus")
        results[name] = first
    check(reply(app, "state") == "state 1 0", "unexpected action")
    return results


def compare(data):
    check(data["reference"] == COMMIT and data["source_sha256"] == SOURCE, "reference changed")
    check(data["traces"] == {key: [list(e) for e in value] for key, value in TRACES.items()}, "event mismatch")
    report = {}
    for mode in ("drive", "guide", "skyfall"):
        results = data[mode]
        check(set(results) == set(TRACES), "missing trace")
        for name, index in results.items():
            check(type(index) is int and 0 <= index <= len(TRACES[name]), "invalid event index")
        report[mode] = {"first": sum(i == 1 for i in results.values()),
                        "eventual": sum(i > 0 for i in results.values()), "active": len(TRACES)-1,
                        "quiet_continued": results["quiet"] == 0}
    return report


def main():
    if (not branch().startswith("lab/") or sys.platform != "linux" or os.getuid() == 0):
        raise SystemExit("Run unprivileged on a Linux lab/* branch.")
    outcomes = reference()
    with desktop() as lab:
        outcomes["skyfall"] = replay(*lab)
    result = dict(reference=COMMIT, source_sha256=SOURCE, traces=TRACES, **outcomes)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
