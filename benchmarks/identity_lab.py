"""Measure inventory rechecks on the synthetic three-button viewer. Never touch the desktop."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def measure(version):
    check(sys.platform == "win32" and version in ("0.66.0", "0.67.0"), "Windows release pair only")
    package = Path(f"artifacts/distributions/open_computer_use-{version}-py3-none-any.whl").resolve(strict=True)
    digest = sha256(package.read_bytes()).hexdigest()
    check(digest + "  " + package.name in Path(f"docs/SHA256SUMS-{version}.txt").read_text().splitlines(),
          "wheel mismatch")
    sys.path.insert(0, str(package))
    import skyfall
    check(Path(skyfall.__file__).parents[1] == package, "wrong import")
    from skyfall.audit import Run, branch
    from skyfall.config import load_config
    from skyfall.local import offline, private_server
    from skyfall.ollama import ProbeError
    from skyfall.router import router_session, VIEWER, CASES, elapsed
    from skyfall.safety import BargeIn
    from skyfall.startup import vram_monitor

    check(branch().startswith("lab/"), "lab branch required")
    config = load_config(Path("config.yaml"))
    exe = Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe"
    check(exe.is_absolute() and exe.is_file(), "missing local daemon")
    report = dict(version=version, wheel_sha256=digest, empty=False, rows=[])
    run = Run()

    @contextmanager
    def owned():
        check(offline(11434), "shared daemon present")
        with vram_monitor() as read:
            check(read and read() > 4600*1024**2, "insufficient free VRAM")
        with private_server(config["ollama"], exe) as client:
            check(not client.models("ps"), "busy at start")
            try:
                yield client
            finally:
                report["empty"] = not client.models("ps")
                check(report["empty"], "failed cleanup")

    try:
        with router_session(None, config, run.directory.parent, run.emit, BargeIn(350), source=owned()) as router:
            tag = router.row["candidate"]
            check(router.row["vram_spill"] is False and router.row["num_ctx"] == 2048, "unsafe model")
            check(router.client.models("tags")[tag]["digest"] == router.client.models("ps")[tag]["digest"],
                  "identity mismatch")
            for task, expected in CASES:
                start = perf_counter_ns()
                action, generation = router.propose(task, VIEWER)
                report["rows"].append([elapsed(start), generation,
                                       (action.target if action else "abstain") == expected])
            report["min_free_bytes"] = router.row["min_free_resident_bytes"]
    except ProbeError as error:
        if str(error) != "no_router":
            raise
    report["probes"] = [row for row in run.events if row["event"] == "probe"]
    run.finish(False)
    return report


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1]), allow_nan=False))
