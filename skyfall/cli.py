"""The GUI and command line share a single, local Windows command boundary."""
import argparse
import json
import sys


def display(screen):
    print("Window", screen["window"])
    for row in screen["elements"]:
        print(f'#{row["id"]}', row["role"], json.dumps(row["label"], ensure_ascii=False),
              "(focused)" if row["focused"] else "")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ocu")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("panel")
    for command in ("open", "resolve"):
        commands.add_parser(command).add_argument("app")
    question = commands.add_parser("ask", help="Find a control in an already open window, without acting")
    question.add_argument("request")
    question.add_argument("--app", default="", help="An installed app with a visible window")
    commands.add_parser("do").add_argument("request")
    commands.add_parser("snapshot")
    commands.add_parser("act").add_argument("action", help='press #2 or type #4 "hello"')
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        parser.error("Open Computer Use requires Windows")
    if args.command in (None, "panel"):
        from .desktop_bar import launch
        launch()
        return 0

    if args.command in ("do", "ask"):
        from .agent import Agent
        from .ollama import ModelStop, ProbeError

        def confirm(message):
            return sys.stdin.isatty() and input(message + " [y/N] ").strip().casefold() == "y"

        agent = Agent()
        try:
            with ModelStop() as stop:
                if args.command == "ask":
                    print(agent.ask(args.request, stop, app=args.app))
                else:
                    print(agent.run(args.request, stop, lambda value: print(value, flush=True), confirm))
            return 0 if agent.verified else 1
        except (OSError, RuntimeError, ProbeError) as exc:
            print("Stopped.", exc, file=sys.stderr)
            return 1
        finally:
            agent.close()

    from .host import Desktop
    with Desktop() as host:
        if args.command in ("resolve", "open"):
            result = host.request(args.command, value=args.app)
        else:
            result = host.snapshot()
            if result["status"] == "ok":
                if args.command == "snapshot":
                    display(result)
                    return 0
                parts = args.action.split(maxsplit=2)
                if not ((len(parts) == 2 and parts[0] == "press") or
                        (len(parts) == 3 and parts[0] == "type")):
                    parser.error('expected press #N or type #N "text"')
                try:
                    index = int(parts[1].removeprefix("#"))
                    value = json.loads(parts[2]) if len(parts) == 3 else ""
                    if not isinstance(value, str) or not 1 <= index <= len(result["elements"]):
                        raise ValueError()
                except ValueError:
                    parser.error("Use an existing element number and quoted text.")
                row = result["elements"][index-1]
                print(result["window"], row["role"], json.dumps(row["label"], ensure_ascii=False))
                if not sys.stdin.isatty() or input("Use this control? [y/N] ").strip().casefold() != "y":
                    return 1
                result = host.act(result, parts[0], index, value)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] == "ok" else 1
