import argparse
import json
from pathlib import Path
import sys

from .audit import Run, branch, timings
from .config import ROLES, load_config
from .ollama import Ollama, ProbeError, probe_lock
from .probe import sweep


def main(argv=None):
    parser = argparse.ArgumentParser(prog="skyfall", description="SkyFall local diagnostics")
    parser.add_argument("command", choices=("start", "doctor", "bench", "lab"), nargs="?", default="start")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--probe", action="store_true", help="run smoke probes in doctor mode")
    parser.add_argument("--pull", action="store_true", help="opt in to policy-limited Ollama pulls")
    parser.add_argument("--packet", action="store_true", help="also update artifacts/critic_packet.md")
    parser.add_argument("--native", action="store_true", help="lab or bench on lab/*, use an isolated Windows viewer")
    parser.add_argument("--cycles", type=int, default=1, help="lab only, 1 to 100 fixture cycles")
    args = parser.parse_args(argv)
    if args.native and (args.command not in ("lab", "bench") or not branch().startswith("lab/")):
        parser.error("--native requires lab or bench on a lab/* branch")
    if args.command == "lab":
        if args.pull or args.probe or not 1 <= args.cycles <= 100:
            parser.error("lab permits only bounded fixture tests")
        if not branch().startswith("lab/"):
            parser.error("lab requires a lab/* branch")
    elif args.command == "bench" and (args.pull or args.probe):
        parser.error("bench uses only installed router candidates")
    elif args.cycles != 1 or (args.command == "doctor" and args.pull and not args.probe):
        parser.error("use --cycles only with lab and --pull only with probes")
    try:
        config = load_config(args.config)
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        print("Invalid or missing config. Use the JSON subset of YAML in config.yaml.", file=sys.stderr)
        return 2

    run = Run()
    selected = dict.fromkeys(ROLES)
    exit_code = 0
    try:
        if args.command == "lab":
            from .lab import exercise

            exercise(config["safety"], args.cycles, run.emit)
            if args.native:
                from .windows import run_native

                run_native(config["safety"], args.cycles, run)
            status = "complete"
        else:
            client = Ollama(config["ollama"])
            if args.command == "bench":
                from .router import benchmark

                selected["reflex_router"], passed = benchmark(client, config, run, native=args.native)
                status = "complete" if passed else "degraded"
                exit_code = int(not passed)
            elif args.command == "doctor" and not args.probe:
                installed = client.models("tags")
                for name, policy in config["roles"].items():
                    print(name, [tag for tag in policy["candidates"] if tag in installed])
                status = "inventory"
            else:
                with probe_lock(run.directory.parent):
                    selected = sweep(client, config, run.emit, pull=args.pull)
                status = "complete" if all(selected.values()) else "degraded"
                exit_code = int(status == "degraded")
    except ProbeError as exc:
        status, exit_code = str(exc), 2
    except RuntimeError:
        status, exit_code = "failed", 2
    summary = {"event": "summary", "status": status, "selected_model": selected}
    if metrics := timings(run.events):
        summary["metrics"] = metrics
    run.emit(summary)
    run.finish(args.packet)
    print(json.dumps(summary))
    print(run.directory)
    return exit_code
