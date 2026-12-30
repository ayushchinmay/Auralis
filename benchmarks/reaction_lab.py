"""Measure reveal-to-activation time inside a separate offscreen Windows process."""

import argparse
from pathlib import Path
import re
import subprocess

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.ollama import ProbeError
from skyfall.windows import compiled_helper, compiled_viewer


def evidence(lines, returncode, trials):
    """Reject truncated, extra, reordered and malformed timing reports."""
    if not 1 <= trials <= 100:
        raise ProbeError("native_blocked")
    if returncode not in (0, 6, 12):
        raise ProbeError("native_failed")
    raw = lines.splitlines()
    if (returncode == 0 and len(raw) != trials) or len(raw) > trials:
        raise ProbeError("native_incomplete")
    events = []
    for number, line in enumerate(raw, 1):
        match = re.fullmatch(rb"ok ([1-9][0-9]{0,2}) ([0-9]{1,5}\.[0-9]{3}) ([1-9][0-9]{0,3})", line)
        if not match or int(match[1]) != number or not 0 < float(match[2]) < 10000:
            raise ProbeError("native_incomplete")
        events.append(dict(event="reaction", status="verified", trial=number,
                           reaction_ms=float(match[2]), scans=int(match[3])))
    return events


def stop_evidence(lines, trials):
    raw = lines.splitlines()
    if not 1 <= trials <= 100 or len(raw) != trials:
        raise ProbeError("native_incomplete")
    for number, line in enumerate(raw, 1):
        match = re.fullmatch(rb"stop ([1-9][0-9]{0,2}) ([0-9]{1,4}\.[0-9]{6}) ([0-9]{1,4}\.[0-9]{6})", line)
        if (not match or int(match[1]) != number
                or not all(0 < float(ms) <= 1500 for ms in match.groups()[1:])):
            raise ProbeError("native_incomplete")
        yield dict(event="interrupt_lab", status="verified", trial=number,
                   esc_ms=float(match[2]), mouse_ms=float(match[3]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=20)
    args = parser.parse_args()
    if not branch().startswith("lab/") or not 1 <= args.trials <= 100:
        parser.error("Use 1 to 100 trials on a lab/* branch.")
    run = Run()
    status = "failed"
    try:
        with compiled_helper(run, "ReactionLab") as program:
            result = subprocess.run([program, str(args.trials)], timeout=15 + args.trials * 2,
                                    stdin=subprocess.DEVNULL, capture_output=True,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        for row in evidence(result.stdout, result.returncode, args.trials):
            run.emit(row)
        status = "interrupted" if result.returncode in (6, 12) else "complete"
        if status == "complete":
            status = "failed"
            gap = load_config(Path("config.yaml"))["safety"]["double_esc_ms"]
            with compiled_viewer(run) as program:
                stops = subprocess.run([program, str(args.trials), str(gap), "interrupt"],
                                       timeout=15 + args.trials, stdin=subprocess.DEVNULL,
                                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if stops.returncode != 0:
                raise ProbeError("native_barge_in")
            for row in list(stop_evidence(stops.stdout, args.trials)):
                run.emit(row)
            status = "complete"
    except ProbeError as error:
        status = str(error)
    finally:
        metrics = timings(run.events)
        run.emit(dict(event="summary", status=status, trials=args.trials, metrics=metrics))
        run.finish(False)
        print(run.directory, status, metrics)
    return {"complete": 0, "interrupted": 130}.get(status, 2)


if __name__ == "__main__":
    raise SystemExit(main())
