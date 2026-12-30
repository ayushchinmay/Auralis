"""Installed typed and paced speech trials on an inactive Windows desktop."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.installed_menu_lab import install
from benchmarks.linux_lab import check
from skyfall.audit import branch


def main():
    check(sys.platform == "win32" and branch().startswith("lab/") and not sys.argv[1:], "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package = install(Path(tmp)/"private", "0.82.7")
        for app, compact in (("Chrome", False), ("Edge", False), ("Chrome", True)):
            for spoken in (False, True):
                data = trial(app, package, compact, address_voice=spoken)
                print(json.dumps(dict(installer_sha256=package[1], **data)), flush=True)


if __name__ == "__main__":
    main()
