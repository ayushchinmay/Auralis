"""Test duplicate controls on a private Windows desktop with a real WPF Ribbon."""
from statistics import median
import subprocess

from skyfall.audit import Run, branch
from skyfall.windows import compiled_helper


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Use an isolated Windows lab branch.")
    run = Run()
    with compiled_helper(run, "ViewVisibility") as program:
        result = subprocess.run([program, "--ribbon"], stdin=subprocess.DEVNULL, capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW, timeout=36)
        if result.returncode:
            raise RuntimeError(f"Ribbon check failed at {result.returncode}")
        samples = [int(t)/1000 for t in result.stdout.splitlines()]
        if len(samples) != 13 or not all(0 < t < 3500 for t in samples):
            raise RuntimeError("Incomplete ribbon timings")
        print("Lookup ms", samples[:-2], "warm median", median(samples[1:-2]),
              "dismiss ms (rename, tab switch)", samples[-2:])
        print("Verified selected tab and group, overlay dismissal on rename and tab switch, "
              "duplicates and disabled groups. No activation.")
    run.finish(False)


if __name__ == "__main__":
    main()
