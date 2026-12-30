"""Compare Windows installer sessions on identical, blank private KiCad desktops."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks import kicad_lab
from benchmarks.linux_lab import check
from skyfall.audit import branch
from skyfall.maintenance import inspect_app


def install(home, version):
    home.mkdir()
    filename = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
    data = (Path("artifacts/distributions")/filename).read_bytes()
    digest = sha256(data).hexdigest()
    check(digest+"  "+filename in Path(f"docs/SHA256SUMS-{version}.txt").read_text().splitlines(),
          "installer mismatch")
    installer = home/filename
    with installer.open("xb") as output:
        output.write(data)
    env = {k:v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE")}
    env.update(PATH=str(Path(os.environ["WINDIR"])/"System32"), TEMP=str(home), TMP=str(home),
               HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home), APPDATA=str(home))
    subprocess.run([installer, "install"], cwd=home, env=env, timeout=90, check=True, capture_output=True)
    app = home/"Open Computer Use"/"app"
    check(inspect_app(app) == version, "installed version")
    check((app/"runtime/bridges/ControlBridge.exe").exists() == (version != "0.60.0"), "installed helper")
    return app, digest


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    kicad_lab.lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
        if sys.argv[1:] == ["--schematic"]:
            package = install(Path(directory)/"private", "0.70.0")
            for schematic in (True, True, True, False):
                print(json.dumps(kicad_lab.trial(False, package, schematic=schematic)), flush=True)
            return
        check(len(sys.argv) == 1, "unexpected arguments")
        versions = ("0.60.0", "0.61.0")
        packages = [install(Path(directory)/v, v) for v in versions]
        for index in (0, 1, 1, 0, 1, 0, 0, 1):
            result = kicad_lab.trial(True, packages[index])
            print(json.dumps(dict(version=versions[index], **result)), flush=True)


if __name__ == "__main__":
    main()
