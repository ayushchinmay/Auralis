"""Paired Windows annotation requests in isolated browsers with local decoys."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.installed_menu_lab import install
from benchmarks.linux_lab import check
from skyfall.audit import branch


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    check(sys.argv[1:] in ([], ["--previous"]), "unexpected arguments")
    lab.api()
    version = "0.82.8" if len(sys.argv) == 2 else "0.82.9"
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package, digest = install(Path(tmp)/"private", version)
        for app, compact in (("Chrome", False), ("Edge", False), ("Chrome", True)):
            report = trial(app, (package, digest), compact, marks=True)
            print(json.dumps(dict(installer=digest, **report)), flush=True)


if __name__ == "__main__":
    main()
