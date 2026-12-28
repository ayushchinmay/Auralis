"""Check verified release ZIPs without using the desktop user's profile."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from skyfall.audit import branch
from skyfall.maintenance import inspect_app


def test_bundle(private=False):
    windows = os.name == "nt"
    platform = "Windows-x64" if windows else "Linux"
    package = Path(f"artifacts/distributions/Open-Computer-Use-0.134.0-{platform}.zip")
    if not branch().startswith("lab/") or sha256(package.read_bytes()).hexdigest() != sys.argv[1]:
        raise ValueError("Expected lab branch and verified release digest")
    with TemporaryDirectory(prefix="OCU test ") as temp:
        home = Path(temp).resolve()
        folder = home / "setup files"
        with ZipFile(package) as archive:
            archive.extractall(folder)
        env = dict(os.environ, HOME=temp, USERPROFILE=temp, LOCALAPPDATA=temp,
                   APPDATA=temp, TEMP=temp, TMP=temp, TMPDIR=temp)
        if windows:
            system = Path(os.environ["WINDIR"]) / "System32"
            env["PATH"] = str(system) if private else os.pathsep.join([str(Path(sys.executable).parent), env["PATH"]])
            command = [system / "WindowsPowerShell/v1.0/powershell.exe", "-NoProfile",
                       "-NonInteractive", "-File", folder / "Install.ps1", "-NoLaunch"]
        else:
            command = ["/bin/sh", folder / "install.sh", "--no-launch"]
        root = home / ("Open Computer Use" if windows else ".open-computer-use")
        setup = next(folder.glob("*-Setup.pyw"))
        original = setup.read_bytes()

        def run():
            return subprocess.run(command, cwd=home, env=env, timeout=120, capture_output=True,
                                  stdin=subprocess.DEVNULL, text=True)

        setup.write_bytes(original + b"# tampered")
        result = run()
        if not result.returncode or root.exists() or "checksum mismatch" not in result.stderr:
            raise ValueError(result.stderr[-500:])
        setup.write_bytes(original)
        for _ in range(2):
            result = run()
            if result.returncode:
                raise ValueError(result.stdout[-300:] + result.stderr[-500:])
            app = root / "app"
            if inspect_app(app) != "0.134.0" or (app / "runtime").exists() != private:
                raise ValueError(result.stdout[-300:])
        print(platform, "private" if private else "existing", "Python, checksum refusal, install and rerun verified")


if __name__ == "__main__":
    test_bundle()
    if os.name == "nt":
        test_bundle(True)
