"""Desktop entry for the system-managed Linux package."""
import os
from pathlib import Path
import sys

package = Path(__file__).resolve().parent
sys.path.insert(0, str(package))
from skyfall.maintenance import MARK, locked, profile, put, safe


def start():
    if os.geteuid() == 0:
        raise ValueError("Use a desktop account.")
    root = profile()
    if not os.path.lexists(root):
        root.mkdir(mode=0o700)
        put(root / ".owner", MARK)
        (root / "data").mkdir(mode=0o700)
    with locked(root):
        config = root / "data/config.yaml"
        if not os.path.lexists(config):
            put(config, (package / "config.yaml").read_bytes())
        safe(config)
        os.chdir(config.parent)
        from skyfall.cli import main
        return main(["panel"])


if __name__ == "__main__":
    try:
        sys.exit(start())
    except (OSError, ValueError, ImportError, TypeError, KeyError):
        from tkinter import messagebox
        messagebox.showerror("Open Computer Use", "Use a desktop account, close other sessions and verify your profile.")
        sys.exit(2)
