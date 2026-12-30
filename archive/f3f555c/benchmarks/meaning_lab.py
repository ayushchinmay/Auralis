"""Local inference, independent identity checks, batching and replay on offscreen Windows fixtures."""

import argparse
from contextlib import closing, ExitStack
import json
import os
from pathlib import Path
import time

from benchmarks.control_lab import SEMANTIC, FRESH, check
from benchmarks.meaning_cases import STUDIO, BATCHES
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.finder import parse_target, WindowsFinder
from skyfall.meaning import infer
from skyfall.router import elapsed
from skyfall.session import Session, guidance
from skyfall.windows import compiled_helper, helper_process


def batch(session):
    def measure(phrases, joint):
        start = time.perf_counter_ns()
        if joint:
            values = session._infer(lambda r: infer(r, phrases))
        else:
            values = tuple(session._infer(lambda r: infer(r, (p,)))[0] for p in phrases)
        return values, elapsed(start)

    rows = []
    for i, indices in enumerate(BATCHES):
        phrases = tuple(parse_target(STUDIO[j][0])[1] for j in indices)
        expected = tuple(STUDIO[j][1] for j in indices)
        row = {}
        for joint in (bool(i%2), not bool(i%2)):
            values, ms = measure(phrases, joint)
            row["joint" if joint else "separate"] = [[v == k for v, k in zip(values, expected, strict=True)], ms]
        rows.append(row)
    return rows


def exercise(run, session, program, studio, *, test_phrases=False):
    cases = STUDIO if studio else SEMANTIC + FRESH
    rows, replay = [], []
    with helper_process(program, "studio" if studio else "standard") as (fixture, reply), ExitStack() as stack:
        check(reply() == "ready", "fixture startup")
        if test_phrases:
            helper = stack.enter_context(compiled_helper(run, "ControlBridge", offscreen_controls=True))
            child, ready = stack.enter_context(helper_process(helper, str(fixture.pid), "0"))
            check(ready() == "ready", "offscreen bridge startup")
            session.finding, session.pid = True, fixture.pid
            session.backend = WindowsFinder(child, ready)
        else:
            session.attach(fixture.pid, find=True)
        bridge = session.backend

        def send(command):
            fixture.stdin.write((command+"\n").encode("ascii"))
            fixture.stdin.flush()
            return reply()

        def confirm(role, label, slot):
            check(bridge.find(role, label).state == "found", "candidate absent")
            check(send(f"mute {slot}") == "ok", "mute")
            try:
                check(bridge.show("point") == "stale", "wrong identity")
                check(bridge.find(role, label).state == "missing", "wrong control")
            finally:
                check(send("unmute") == "ok", "restore")

        for i, (query, expected, slot) in enumerate(cases):
            direct = session.preview(query, False)
            matched = test_phrases and direct["result"] == "hidden" and direct.get("partial")
            check(matched or direct["result"] in ("missing", "ambiguous"), "unexpected direct lookup")
            start = time.perf_counter_ns()
            answer = session.preview(query, True)
            ms = elapsed(start)
            check(session.pending is None and session.can_undo is False, "armed an action")
            if matched:
                check(expected is not None and direct == answer and session.to_review is None, "wrong direct match")
                role = parse_target(guidance(query)[1])[0]
                confirm(role, expected, slot)
                check(send(f"mute {slot}") == "ok", "mute direct")
                try:
                    check(session.preview(query, False)["result"] == "missing", "wrong partial control")
                finally:
                    check(send("unmute") == "ok", "restore direct")
                check(session.preview(query, False) == direct, "direct identity not restored")
                status = "direct"
            elif answer["result"] in ("missing", "ambiguous"):
                status = "refused" if expected is None else "miss"
            elif answer["result"] == "hidden" and answer.get("inferred"):
                status = "wrong"
                if expected is not None and answer["suggestion"] == expected:
                    role = parse_target(guidance(query)[1])[0]
                    confirm(role, expected, slot)
                    status = "verified"
                    if studio:
                        session.remember_hint(session.to_review)
                        replay.append((i, role, expected, slot))
            else:
                raise RuntimeError("unexpected offscreen state")
            run.emit(dict(event="control_lab", status="ok" if status in ("verified", "refused", "direct") else "wrong",
                          lookup_ms=ms))
            rows.append([status, ms])
        check(send("count") == "0", "activation during inference")
        if studio:
            grouped = batch(session)
            session.release_model()
            check(session.router is None and session.release_at is None, "router retained")
            for i, role, expected, slot in replay:
                start = time.perf_counter_ns()
                result = session.preview(cases[i][0], False)
                ms = elapsed(start)
                check(session.router is None and result.get("replayed") and result["result"] == "hidden"
                      and result["suggestion"] == expected, "bad replay")
                confirm(role, expected, slot)
                run.emit(dict(event="control_replay", status="ok", first_lookup_ms=rows[i][1], replay_ms=ms))
                rows[i].append(ms)
            session.forget_hints()
            check(send("count") == "0", "activation during replay")
        session.disconnect()
    return (rows, grouped) if studio else rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phrases", action="store_true", help="Test alternate labels on offscreen fixtures.")
    args = parser.parse_args()
    if os.name != "nt" or not branch().startswith("lab/"):
        raise SystemExit("Run only on an offline Windows lab/* branch.")
    run = Run()
    print(run.directory.name, flush=True)
    with compiled_helper(run, "ControlFixture") as program, closing(Session(
            load_config(Path("config.yaml")), run)) as session:
        start = time.perf_counter_ns()
        session._infer(lambda router: infer(router, ("unspecified toolbar control",)))
        cold = elapsed(start)
        print("Router ready", session.router.row, flush=True)
        standard = exercise(run, session, program, False, test_phrases=args.phrases)
        print("Standard decisions", [i for i, r in enumerate(standard) if r[0] in ("wrong", "miss")], flush=True)
        studio, batches = exercise(run, session, program, True, test_phrases=args.phrases)
    check(sum(row["event"] == "probe" and row["status"] == "ok" for row in run.events) == 1, "router changed")
    probes = [row for row in run.events if row["event"] == "probe"]
    run.finish(False)
    print(json.dumps(dict(standard=standard, studio=studio, batches=batches, first_ms=cold, probes=probes,
                          activations=0), allow_nan=False))


if __name__ == "__main__":
    main()
