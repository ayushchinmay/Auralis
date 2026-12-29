"""Offscreen Win32 layer checks and deterministic illustration. No screen capture."""

import argparse
import os
import subprocess

from skyfall.audit import Run, branch
from skyfall.annotations import Annotations
from skyfall.windows import compiled_helper


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motion", action="store_true", help="also export a synthetic animated guide")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Run on a lab/* branch.")
    run = Run()
    with compiled_helper(run, "Annotations") as program:
        result = subprocess.run(
            [program, "test"], cwd=run.directory, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode or result.stdout.strip() != b"pass":
            raise RuntimeError(f"Offscreen ink checks failed ({result.returncode}) {result.stderr[:200]!r}")
        for mode, duration in (("slow", 420), ("standard", 280), ("fast", 140), ("instant", 0)):
            result = subprocess.run(
                [program, "motion-test"], cwd=run.directory, stdin=subprocess.DEVNULL,
                env=dict(os.environ, OCU_GUIDE_MOTION=mode), capture_output=True,
                timeout=15, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            rows = [tuple(map(int, line.split())) for line in result.stdout.splitlines()]
            if len(rows) != 3 or not all(initial == (duration == 0) and duration <= elapsed < duration+500
                                         and 0 <= clear < 500 for initial, elapsed, clear in rows):
                raise RuntimeError((mode, rows))
            print(mode, "first frame complete / draw ms / dismissal ms", rows)
    ink = Annotations(run)
    try:
        ink.open()
        ink.undo()
        ink.clear()
    finally:
        ink.close()
    if args.motion:
        with compiled_helper(run, "InkDemo") as program:
            subprocess.run([program], cwd=run.directory, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=45, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        print("Cursor close-up", run.directory / "cursor-detail.gif")
        print("Travel between drawings", run.directory / "guide-travel.gif")
        print("Normal speed", run.directory / "cursor-live.gif")
        print("Edge stroke", run.directory / "edge-motion.gif")
        print("Mint cursor", run.directory / "mint-halo.png")
        print("Animated demo", run.directory / "guide.gif")
        print("Activity badges", run.directory / "activity.gif")
        print("Result captions", run.directory / "result.gif")
        print("Task motion", run.directory / "task-motion.gif")
        print("Menu motion", run.directory / "menu-motion.gif")
        print("Mid-flight turn", run.directory / "menu-redirect.gif")
    run.emit(dict(event="ink", status="ok"))
    run.emit(dict(event="summary", status="complete"))
    run.finish(False)
    print("Offscreen ink checks passed.", run.directory / "guide.png")


if __name__ == "__main__":
    main()
