"""Double-click from a trusted Windows checkout. No installer or service required."""

from pathlib import Path
import os

from skyfall.cli import main

os.chdir(Path(__file__).resolve().parent)
raise SystemExit(main(["panel"]))
