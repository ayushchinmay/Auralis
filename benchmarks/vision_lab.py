"""Score pixel locations against synthetic controls. Never attach to a user-supplied process."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import time
from unittest.mock import patch

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.local import panel_client
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.vision import Request, Review
from skyfall.windows import compiled_helper, helper_process


# Layout, requested label, independent answer key. One positive per grid position.
CASES = ((0, "Publish", 0), (3, "Zoom", 1), (5, "Open", 2),
         (0, "History", 3), (4, "Cancel", 4), (0, "Refresh", 5),
         (1, "Export", None), (7, "Publish", None))
FRESH = ((9, "Reset", 1), (9, "Layout", 4), (10, "Browse", 0), (10, "Options", 2),
         (10, "Stop", 5), (9, "Help", None))
MIXED = ((11, "Export", 0), (11, "Export All", 1), (11, "Solo", 2), (11, "Solo Safe", 3),
         (12, "Print", 4), (12, "Print Preview", 5), (12, "Save", None), (12, "Preview", None),
         (13, "Export", None), (11, "Canvas tools", None))
COMPACT = ((14, "Piano roll", 0), (14, "Channel rack", 1), (14, "Mixer", 2),
           (15, "Piano roll", 3), (15, "Channel rack", 4), (15, "Mixer", 5),
           (14, "Mute group", 5), (15, "Mute", 1), (16, "Mute", None),
           (14, "Channel", None), (15, "Track", None), (14, "Playlist", None))
WRAPPED = ((18, "Load", 0), (18, "Save As", 1), (18, "Mute", 2), (18, "Mute Track", 3),
           (18, "Print", 4), (18, "Print Preview", 5), (18, "Save", None), (18, "Preview", None),
           (19, "Mute", None), (18, "Canvas tools", None))
LIGHT = ((17, "New layer", 0), (17, "New", 1), (17, "Select all", 2), (17, "Deselect", 3),
         (17, "Crop", 4), (17, "Crop image", 5), (17, "Select", None), (17, "Image", None))


def require(value, message):
    if not value:
        raise RuntimeError(message)


def inside(slot, point, layout):
    if slot is None or point is None:
        return slot is point
    x, y = point
    left, top = 18 + slot % 3 * 151, 52 + slot // 3 * 89
    width, height = 140, 72
    if layout == 9:
        left, top, width, height = 31 + slot % 2 * 218, 42 + slot // 2 * 65, 201, 54
    elif layout == 10:
        left, top, width, height = 128, 40 + slot * 33, 224, 28
    elif layout >= 18:
        left, top, width, height = ((16,48,98,46), (125,48,180,46), (316,48,148,46),
                                    (16,106,215,46), (242,106,222,46), (16,170,448,46))[slot]
    elif layout >= 11:
        left, width = ((16, 137), (166, 298))[slot % 2]
        top, height = ((48, 43), (102, 58), (171, 52))[slot // 2]
    return left <= x < left + width and top <= y < top + height


def suite(session, fixture, receive, ai, cases, *, reuse=False):
    def send(command):
        fixture.stdin.write((command + "\n").encode("ascii"))
        fixture.stdin.flush()
        require(receive() == "ok", "fixture mutation")

    def capture(name):
        result = session.preview("circle the " + name + " button", False)
        require(result == {"result": "missing"} and session.fallback_request, "expected a UIA miss")
        return session.capture_crop(session.fallback_request)

    def rejected(job, reason):
        try:
            job()
        except ProbeError as exc:
            require(str(exc) == reason, "unexpected refusal")
            return
        raise RuntimeError("expected refusal")

    bridge = session.backend
    rejected(bridge.capture, "control_provider")
    for command in ("protect", "8"):
        send(command)
        rejected(lambda: capture("Zoom"), "crop_blocked")
        send("unprotect" if command == "protect" else "0")
    for command in ("move", "protect", "1"):
        review = capture("Publish")
        send(command)
        rejected(lambda: session.analyze_crop(review, approved=True), "crop_stale")
        send("unprotect" if command == "protect" else "0")
    review = capture("Publish")
    bridge.ocr(review)
    send("2")
    require(bridge.mark("point", (88, 88)) == "stale", "changed pixels at mark")
    session.discard()
    correct = 0
    connection = panel_client(session.config["ollama"]) if ai else nullcontext(None)
    with connection as client, patch("skyfall.session.panel_client", side_effect=lambda _: nullcontext(client)):
        original = bridge.ocr

        def force_miss(review):
            # Keep native identity and digest checks, withhold OCR output from the model.
            absent = Request("Fixture sentinel", review.request.tool)
            response = original(Review(absent, review.crop, review.expires))
            if layout >= 11:
                grid = response[2]
                require(grid is not None and grid.columns == (None if layout >= 18 else 2) and len(grid.centers) == 6 and
                        all(inside(i, point, layout) for i, point in enumerate(grid.centers)), "mixed grid")
            return response

        for case, (layout, label, expected) in enumerate(cases, 1):
            if not reuse:
                # Keep the cold-vision suite independent of the prior transcription.
                session.forget_hints()
            send(str(layout))
            review = capture(label)
            require((review.crop.width, review.crop.height) == (480, 240), "unexpected dimensions")
            with (patch.object(bridge, "ocr", side_effect=force_miss if ai else original),
                  patch.object(bridge, "mark", wraps=bridge.mark) as mark):
                start = time.perf_counter_ns()
                event_start = len(session.run.events)
                result = session.analyze_crop(review, approved=True, ai=ai)
                ms = elapsed(start)
                point = mark.call_args.args[1] if mark.called else None
                state = result["result"]
                ok = inside(expected, point, layout) and (
                    state == "hidden" if expected is not None else state in ("ambiguous", "missing", "abstain"))
                require(not session.pending and not session.can_undo and not session.guiding, "armed action")
                if client:
                    require(not client.models("ps"), "vision was not evicted")
                    probes = [r for r in session.run.events[event_start:] if r.get("selected_model")]
                    if reuse and case > 1:
                        require(result["source"] == "reused" and not probes, "replay loaded another model")
                    else:
                        require(result["source"] == "vision" and len(probes) == 1
                                and probes[0].get("evicted") is True and probes[0].get("vram_spill") is False,
                                "missing vision residency evidence")
                correct += int(ok)
                mode = result["source"]
                if mode == "reused":
                    session.run.emit({"event": "vision_lab", "status": "verified" if ok else "wrong", "vision_reuse_ms": ms})
                else:
                    session.run.emit({"event": mode + "_lab", "status": "verified" if ok else "wrong",
                                      mode + "_turn_ms": ms})
                print(case, result["source"], state, "ok" if ok else "wrong", ms, flush=True)
    return correct == len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true", help="exercise installed visual models on synthetic crops")
    parser.add_argument("--candidate", help="isolate one configured vision candidate without fallback or pulls")
    layouts = parser.add_mutually_exclusive_group()
    layouts.add_argument("--fresh", action="store_true", help="alternate labels, sizes, rows and columns")
    layouts.add_argument("--mixed", action="store_true", help="uneven buttons and overlapping labels")
    layouts.add_argument("--compact", action="store_true", help="small light labels on dark mixer controls")
    layouts.add_argument("--light", action="store_true", help="small dark labels on light toolbar controls")
    layouts.add_argument("--wrapped", action="store_true", help="unequal button counts on each row")
    layouts.add_argument("--reuse", action="store_true", help="recheck the same wrapped grid after model eviction")
    layouts.add_argument("--all", action="store_true", help="run all layouts in one session")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Run on a lab/* branch.")
    if args.reuse and not args.ai:
        parser.error("--reuse requires --ai")
    config = load_config(Path("config.yaml"))
    policy = config["roles"]["roi_grounder"]
    if args.candidate is not None:
        if not args.ai or args.candidate not in policy["candidates"]:
            parser.error("--candidate requires --ai and a configured roi_grounder tag")
        policy["candidates"] = [args.candidate]
        policy["allow_pull"] = False
    run = Run()
    session = Session(config, run)
    passed = False
    try:
        with compiled_helper(run, "VisionFixture") as program, helper_process(program) as (app, ready):
            require(ready() == "ready", "offscreen fixture")
            try:
                session.attach(app.pid, find=True)
                cases = MIXED if args.mixed else FRESH if args.fresh else CASES
                if args.compact:
                    cases = COMPACT
                if args.light:
                    cases = LIGHT
                if args.wrapped:
                    cases = WRAPPED
                if args.all:
                    cases = CASES + FRESH + MIXED + COMPACT + LIGHT + WRAPPED
                if args.reuse:
                    cases = tuple(WRAPPED[i] for i in (3, 2, 6, 5))
                passed = suite(session, app, ready, args.ai, cases, reuse=args.reuse)
            finally:
                session.close()
    finally:
        run.emit(dict(event="summary", status="complete" if passed else "failed"))
        run.finish(False)
        print(run.directory, json.dumps(timings(run.events)))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
