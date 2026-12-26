"""Offscreen Win32 layer checks and deterministic illustration. No screen capture."""

import argparse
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
            raise RuntimeError(f"Offscreen ink checks failed ({result.returncode})")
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
        print("Animated demo", run.directory / "guide.gif")
    run.emit(dict(event="ink", status="ok"))
    run.emit(dict(event="summary", status="complete"))
    run.finish(False)
    print("Offscreen ink checks passed.", run.directory / "guide.png")


if __name__ == "__main__":
    main()
