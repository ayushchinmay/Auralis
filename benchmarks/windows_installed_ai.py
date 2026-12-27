"""Exercise read-only Ask previews in the actual Windows Setup runtime."""
from contextlib import redirect_stdout
from io import StringIO
import json
from math import isfinite
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks.installed_menu_lab import install
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch, public_row


VERSION = "0.84.1"
DOCS = Path(__file__).resolve().parents[1]/"docs"
REPORT = DOCS/"windows-ai-831-evidence.json"
CURRENT = DOCS/"windows-ai-841-evidence.json"


def score(data, version="0.83.1"):
    check(version in ("0.83.1", VERSION), "unknown build")
    sums = (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines()
    check(data["installer"] + f"  Open-Computer-Use-{version}-Windows-x64-Setup.exe" in sums, "wrong installer")
    probes = [p for p in data["probes"] if p["status"] == "ok"]
    check(len(probes) == 1 and probes[0]["role"] == "reflex_router" and probes[0]["schema_ok"] is True
          and probes[0]["vram_spill"] is False and probes[0]["num_ctx"] == 2048
          and 0 < probes[0]["probe_ms"] < 1000, "model admission")
    rows = data["previews"]
    check([r["case"] for r in rows] == list(range(1, 17)), "case coverage")
    for row in rows:
        check(row["event"] == "ask_ground" and row["status"] == "verified"
              and row["abstained"] is (row["case"] in (4, 9, 13)), "preview miss")
        check(isfinite(row["ground_ms"]) and row["ground_ms"] > 0, "preview timing")
    return dict(count=len(rows), median_ms=median(r["ground_ms"] for r in rows),
                max_ms=max(r["ground_ms"] for r in rows), cold_ms=probes[0]["cold_ms"])


def child(app):
    import skyfall
    from benchmarks.ask_lab import grounding
    from skyfall.config import load_config
    from skyfall.windows import bundled_helpers

    check(Path(skyfall.__file__).resolve().parent == app/"skyfall" and bundled_helpers()
          and Path(sys.executable).resolve() == app/"runtime/python.exe", "wrong runtime")
    cfg = load_config(app.parent/"data/config.yaml")
    check(cfg["ollama"]["url"] == "http://127.0.0.1:11434" and not cfg["ollama"]["auto_pull"]
          and cfg["hardware"]["max_loaded_models"] == 1 and cfg["hardware"]["vram_mib"] == 6144,
          "local model policy")
    run = Run()
    with redirect_stdout(StringIO()):
        grounding(run, cfg)
    run.finish(False)
    print(json.dumps(dict(probes=[public_row(e) for e in run.events if e["event"] == "probe"],
                          previews=[e for e in run.events if e["event"] == "ask_ground"]), allow_nan=False))


def main():
    if sys.argv[1:] == ["--score"]:
        print(json.dumps({"0.83.1": score(json.loads(REPORT.read_bytes())),
                          VERSION: score(json.loads(CURRENT.read_bytes()), VERSION)}))
        return
    check(len(sys.argv) == 1, "unexpected arguments")
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
        app, digest = install(Path(directory)/"private", VERSION)
        script = ("import sys,pathlib;sys.path[:0]=[sys.argv[1],str(pathlib.Path.cwd())];"
                  "from benchmarks.windows_installed_ai import child;child(pathlib.Path(sys.argv[1]))")
        result = subprocess.check_output([app/"runtime/python.exe", "-I", "-B", "-S", "-c", script, app],
                                         timeout=210)
        data = json.loads(result)
        report = dict(installer=digest, **data)
        print(json.dumps(report), flush=True)
        score(report, VERSION)


if __name__ == "__main__":
    main()
