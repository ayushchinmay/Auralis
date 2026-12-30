"""Exercise a single checksum-pinned Windows install on sequential private desktops."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
from unittest.mock import patch

from benchmarks import browser_guide_lab, editor_navigation_lab
from benchmarks.installed_menu_lab import install
from benchmarks.linux_lab import check
from skyfall.audit import branch


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    browser_guide_lab.lab.api()
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package = install(Path(tmp)/"private", version)
        print(json.dumps({"version": version, "sha256": package[1]}), flush=True)
        # Each trial closes its helper processes and session before the next
        # model request. Do not run AI fixtures concurrently on a 6 GB GPU.
        for app, task in (("setup", "cursor"),
                          ("tree", "menu-uia-path-option-spoken"),
                          ("tree", "menu-uia-path-option-unknown-voice"),
                          ("tree", "menu-uia-path-option-mark-voice"),
                          ("tree", "menu-uia-path-option-mark-drift"),
                          ("tree", "menu-uia-scan-return-command"),
                          ("tree", "menu-uia-scan-return-toggle"),
                          ("tree", "menu-uia-path-option-unknown-renamed"),
                          ("tree", "menu-uia-path-find-unknown-crowded"),
                          ("tree", "menu-uia-path-option-unknown-crowded"),
                          ("tree", "menu-uia-path-find-unknown-budget"),
                          ("tree", "menu-uia-path-option-becomes-command"),
                          ("tree", "menu-uia-path-option-becomes-toggle"),
                          ("tree", "menu-native-natural"),
                          ("tree", "menu-native-stale"),
                          ("tree", "menu-native-generic"),
                          ("tree", "sidebar-lettering-spoken"),
                          ("launch", "sequence-routines"),
                          ("launch", "sequence-file-ai"),
                          ("tree", "sidebar-routing-control-pair"),
                          ("tree", "menu-uia-sidebar-routing-control-pair"),
                          ("code", "picked-ai")):
            result = editor_navigation_lab.trial(app, task, package)
            print(json.dumps([app, task, result]), flush=True)
        with patch.dict(os.environ, OCU_PERMISSION_TRIAL="1"):
            report = browser_guide_lab.trial("Chrome", package, paths=3)
            check(len(report.get("verified", [])) == 10, "incomplete permissions trial")
            print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
