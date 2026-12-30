"""Upgrade two checksum-pinned EXEs inside an empty, temporary user profile."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from benchmarks.linux_lab import check
from benchmarks.setup_lab import DRIVER
from skyfall.audit import branch
from skyfall.maintenance import inspect_app
from skyfall.routines import Routines, from_command


def installer(version):
    name = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
    rows = Path(f"docs/SHA256SUMS-{version}.txt").read_text().splitlines()
    expected, = [line.split("  ")[0] for line in rows if line.endswith("  " + name)]
    path = Path("artifacts/distributions", name).resolve(strict=True)
    check(sha256(path.read_bytes()).hexdigest() == expected, "installer checksum")
    return path


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--from-version", choices=("0.213.0", "0.217.0", "0.218.0", "0.219.0", "0.220.0", "0.221.0", "0.222.0", "0.223.0", "0.224.0", "0.225.0", "0.226.0", "0.227.0", "0.228.0", "0.229.0", "0.230.0", "0.231.0", "0.232.0", "0.233.0", "0.234.0", "0.235.0", "0.236.0", "0.237.0", "0.238.0"), default="0.238.0")
    previous = parser.parse_args().from_version
    prior, current = installer(previous), installer("0.243.0")
    with TemporaryDirectory(prefix="upgrade-", dir="artifacts/runs") as tmp:
        home = Path(tmp).resolve()
        root = home / "Open Computer Use"
        app = root / "app"
        env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE")}
        env.update(PATH=str(Path(os.environ["WINDIR"])/"System32"), TEMP=str(home), TMP=str(home),
                   HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home), APPDATA=str(home))

        def invoke(*args):
            subprocess.run(args, env=env, cwd=home, check=True, timeout=100)

        invoke(prior, "install")
        check(inspect_app(app) == previous, "prior build")
        note = root / "data" / "Synthetic user note.txt"
        note.write_bytes(b"keep this note")
        settings = root / "data" / "config.local.yaml"
        config = json.loads((root / "data" / "config.yaml").read_bytes())
        check(config["ollama"]["prepare_after_idle"] is False, "unexpected prior defaults")
        config["ollama"]["panel_inventory"] = False
        settings.write_text(json.dumps(config), encoding="utf8")
        before = settings.read_bytes()
        routines = Routines(root / "data")
        item = from_command("Morning setup", "Open downloads in Chrome then open Search in VS Code")
        snapshot = routines.save(item, routines.read(), approved=True)
        invoke(current, "update")
        check(inspect_app(app) == "0.243.0", "updated build")
        bridges = app / "runtime/bridges"
        for helper in ("WakeBridge", "VoiceInput"):
            check(b"VoiceBadge" in (bridges / (helper + ".exe")).read_bytes(), "missing voice badge")
        invoke(bridges / "Annotations.exe", "test")
        for generated, documented in (("voice-badge.png", "voice-prompts.png"), ("voice-review.png", "voice-review.png"),
                                      ("task-progress.png", "task-progress.png"),
                                      ("task-memory.png", "task-memory.png"), ("task-cpu.png", "task-cpu.png")):
            check((home / generated).read_bytes() == Path("docs", documented).read_bytes(), "overlay sample mismatch")
        recovery, = root.glob(f"recovery-{previous}-*")
        check(inspect_app(recovery) == previous, "prior version not recoverable")
        check(settings.read_bytes() == before, "profile changed during upgrade")
        check(routines.read() == snapshot, "routine changed during upgrade")
        for mode in ("settings", "restart"):
            invoke(app / "runtime/python.exe", "-I", "-B", "-S", "-c", DRIVER, app / "Open Computer Use.pyw", mode, root)
        saved = json.loads(settings.read_bytes())
        check(saved["overlay"]["task_badge"] is False, "progress setting not saved")
        check(saved["ollama"]["prepare_on_voice"] is True, "voice preparation not saved")
        check(saved["voice"]["silence_ms"] == 620, "voice pause not saved")
        check(saved["voice"]["cursor_badge"] is False, "cursor badge preference not saved")
        check(saved["ollama"]["prepare_after_idle"] is True and saved["ollama"]["prepare_on_enable"] is True,
              "new preparation preferences")
        invoke(current, "uninstall")
        check(routines.read() == snapshot, "routine changed during uninstall")
        check(not app.exists() and note.read_bytes() == b"keep this note"
              and json.loads(settings.read_bytes()) == saved and inspect_app(recovery) == previous, "retention")
        print(f"Verified {previous} to 0.243.0, recovery, preferences, routine retention, restart, uninstall and note retention.")


if __name__ == "__main__":
    main()
