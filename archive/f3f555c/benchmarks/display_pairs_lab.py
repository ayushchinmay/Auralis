"""Paired requests for the Windows Ask interpreter. No desktop access or dispatch."""
import json
from pathlib import Path

from benchmarks.router_cold_lab import trial
from skyfall.audit import branch
from skyfall.config import load_config


PAIRS = (
    ("gridlines", "I need boundaries between the spreadsheet cells", "I want the boundaries between cells gone"),
    ("grid", "Show a drawing lattice", "Hide the drawing lattice"),
    ("ruler", "Bring back the measuring scale at the top", "Get rid of the measuring scale at the top"),
    ("toolbar", "I need the strip of tool icons", "I no longer want the strip of tool icons"),
    ("sidebar", "Show the panel on the side", "Hide the panel on the side"),
    ("status bar", "Bring back my status strip", "Take away my status strip"),
    ("minimap", "Make the miniature map in the editor visible", "Make the miniature map in the editor invisible"),
    ("line numbers", "Show the numbers in the gutter", "Hide the numbers in the gutter"),
    ("whitespace", "I want to see the invisible spaces", "I want the marks for spaces removed"),
    ("navigation pane", "Show the document outline on the left", "Hide the document outline on the left"),
)
NEGATIVE = (
    "Show the spreadsheet cells in blue", "I want the ruler in centimeters",
    "Hide the first three rows", "I need a larger toolbar", "Show a different icon on the sidebar",
    "Show the status bar or the minimap", "Hide the gridlines then upload the spreadsheet",
    "I want to switch the order of the columns", "Make the cell borders visible",
    "I want the column headings in bold",
)
CASES = tuple((phrase, ("views", verb + " " + name))
              for name, show, hide in PAIRS for phrase, verb in ((show, "show"), (hide, "hide"))) + tuple(
                  (phrase, None) for phrase in NEGATIVE)


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Lab branch required")
    config = load_config(Path("config.yaml"))
    for rank in (2, 1):
        result = trial(config, rank, CASES)
        print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
