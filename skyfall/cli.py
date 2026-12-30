"""Windows app entry point. Importing the CLI never opens a window."""
import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ocu")
    parser.add_argument("command", nargs="?", default="panel", choices=("panel",))
    parser.parse_args(argv)
    if sys.platform != "win32":
        parser.error("Open Computer Use requires Windows")
    from .desktop_bar import launch
    launch()
    return 0
