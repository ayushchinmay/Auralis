import argparse
import json
from pathlib import Path
import sys

from .audit import Run, branch, timings
from .config import ROLES, load_config
from .local import panel_client
from .ollama import Ollama, ProbeError, admitted
from .probe import inventory, sweep


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ocu", description="Open Computer Use local diagnostics")
    parser.add_argument("command", choices=("start", "doctor", "bench", "lab", "tabs", "find", "filter", "views", "ask", "panel"),
                        nargs="?", default="start")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--probe", action="store_true", help="run smoke probes in doctor mode")
    parser.add_argument("--pull", action="store_true", help="opt in to policy-limited Ollama pulls")
    parser.add_argument("--packet", action="store_true", help="also update artifacts/critic_packet.md")
    parser.add_argument("--native", action="store_true", help="lab or bench on lab/*, use an isolated Windows viewer")
    parser.add_argument("--cycles", type=int, default=1, help="lab only, 1 to 100 fixture cycles")
    parser.add_argument("--tabs", action="store_true", help="lab only, run the separate Windows tab fixture")
    group = parser.add_argument_group("ask, tabs, filter, views and find commands")
    group.add_argument("--pid", type=int, help="one explicit application process ID")
    group.add_argument("--task", help="control, tab, setting or filtered result. In ask, combine supported steps with 'then'")
    group.add_argument("--query", help="literal filter text for the filter command only")
    group.add_argument("--apply", action="store_true", help="enable tab selection or interactive review in ask, filter and views")
    group.add_argument("--ai", action="store_true", help="suggest a position or control with a local model after a miss")
    args = parser.parse_args(argv)
    if args.query is not None and args.command != "filter":
        parser.error("--query requires filter")
    if args.command == "ask":
        if (args.pid is None or not 0 < args.pid < 2**31 or not args.task or args.pull or args.probe):
            parser.error("ask requires --pid and --task and never permits pulls or sweeps")
    elif args.command == "views":
        if (args.pid is None or not 0 < args.pid < 2**31 or not args.task or args.pull or args.probe):
            parser.error("views requires --pid and --task and never permits pulls or sweeps")
    elif args.command == "filter":
        if (args.pid is None or not 0 < args.pid < 2**31 or not args.task or not args.query
                or args.pull or args.probe):
            parser.error("filter requires --pid, --query and --task and never permits pulls or sweeps")
    elif args.command == "find":
        if (args.pid is None or not 0 < args.pid < 2**31 or not args.task
                or args.apply or args.pull or args.probe):
            parser.error("find requires --pid and --task and supports lookup only")
    elif args.command == "tabs":
        if args.pid is None or not 0 < args.pid < 2**31 or args.pull or args.probe:
            parser.error("tabs requires --pid and never permits pulls or model sweeps")
    elif args.pid is not None or args.task is not None or args.apply or args.ai:
        parser.error("use --pid, --task and --ai with ask, tabs, filter, views or find, and --apply only with ask, tabs, filter or views")
    if args.tabs and args.command != "lab":
        parser.error("--tabs is a lab fixture flag")
    if args.command == "panel" and (args.pull or args.probe):
        parser.error("panel never pulls models or runs full sweeps")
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
    custom = args.config is not None
    if not custom:
        local = Path("config.local.yaml")
        args.config = local if local.is_file() and args.command != "lab" else Path("config.yaml")
    try:
        if not custom and args.config.name == "config.local.yaml":
            from .maintenance import safe
            safe(args.config)
        config = load_config(args.config)
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        print("Invalid or missing config. Use the JSON subset of YAML in config.yaml.", file=sys.stderr)
        return 2

    run = Run()
    run.motion = config["overlay"]["motion"]
    run.preferences = None if custom else Path("config.local.yaml").absolute()
    selected = dict.fromkeys(ROLES)
    exit_code = 0
    try:
        if args.command in ("panel", "find", "filter", "views", "ask"):
            if args.command == "panel":
                from .panel import launch
                launch(config, run)
                status = "complete"
            else:
                if args.command == "ask":
                    from .ask import command
                elif args.command == "views":
                    from .views import command
                elif args.command == "filter":
                    from .filtering import command
                else:
                    from .finder import command
                ok = command(args, config, run)
                status, exit_code = ("complete", 0) if ok else ("degraded", 1)
            for row in run.events:
                if row.get("event") == "probe" and row.get("selected_model"):
                    selected[row["role"]] = row["selected_model"]
        elif args.command == "tabs":
            from .tabs import command

            selected["reflex_router"] = command(args, config, run)
            refused = any(e["status"] in ("abstain", "out_of_range") for e in run.events)
            status, exit_code = ("degraded", 1) if refused else ("complete", 0)
        elif args.command == "lab":
            from .lab import exercise

            exercise(config["safety"], args.cycles, run.emit)
            if args.native:
                from .windows import run_native

                run_native(config["safety"], args.cycles, run)
            if args.tabs:
                from .tabs import lab_tabs

                lab_tabs(args.cycles, run)
            status = "complete"
        else:
            client = Ollama(config["ollama"])
            if args.command == "bench":
                from .router import benchmark

                selected["reflex_router"], passed = benchmark(client, config, run, native=args.native)
                status = "complete" if passed else "degraded"
                exit_code = int(not passed)
            else:
                settings = config["ollama"]
                private = settings.get("windows_private_diagnostics", False)
                source = panel_client(settings) if private else None
                with admitted(None if private else client, run.directory.parent, source) as service:
                    if args.command == "doctor" and not args.probe:
                        for name, matches in inventory(service, config).items():
                            print(name, matches)
                        status = "inventory"
                    else:
                        selected = sweep(service, config, run.emit, pull=args.pull)
                        status = "complete" if all(selected.values()) else "degraded"
                        exit_code = int(status == "degraded")
    except ProbeError as exc:
        status, exit_code = str(exc), 2
    except KeyboardInterrupt:
        status, exit_code = "interrupted", 130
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
