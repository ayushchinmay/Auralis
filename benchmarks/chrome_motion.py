"""Record only the new lab-owned blank Chrome window and its navigation layers."""
from contextlib import contextmanager
import os
import re
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from benchmarks.rule_build import BROWSER_SOURCES
from skyfall import navigation
from skyfall.audit import branch


def build(program, sources):
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    libs = ("UIAutomationClient", "UIAutomationTypes", "WindowsBase", "PresentationCore")
    args = [framework/"csc.exe", "/nologo", "/target:exe", "/out:"+str(program),
            "/define:CHROME_MOTION_LAB", "/r:System.Xaml.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll",
            *("/r:"+str(framework/"WPF"/(lib+".dll")) for lib in libs), *sources]
    result = subprocess.run(args, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
    check(result.returncode == 0, result.stdout.decode("ascii", "replace")[:440])


@contextmanager
def recorder(run, desk, name, children):
    lab.isolated(desk, name)
    check(branch().startswith("lab/") and run.directory.resolve().parent == Path("artifacts/runs").resolve()
          and not children, "fresh lab only")

    @contextmanager
    def compile_private(owner, helper):
        lab.isolated(desk, name)
        check(owner is run and len(children) == 1 and helper == "BrowserNav", "wrong lab child")
        pid = children[0].pid
        check(pid > 0 and lab.windows(desk, pid), "no lab window")
        with TemporaryDirectory(dir=run.directory) as temp:
            program = Path(temp).resolve() / "BrowserNav.exe"
            pin = program.with_suffix(".cs")
            pin.write_text('static partial class BrowserNav { const int LabPid = '+str(pid)+
                           '; const string LabDesktop = "'+name+'"; }', encoding="ascii")
            build(program, [*(Path("skyfall", s+".cs") for s in BROWSER_SOURCES),
                            pin, Path("benchmarks/ChromeMotion.cs")])
            lab.isolated(desk, name)
            yield str(program)

    with patch.object(navigation, "compiled_helper", compile_private):
        yield


def encode(name):
    check(re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}", name), "invalid run")
    folder = Path("artifacts/runs", name).resolve(strict=True)
    check(branch().startswith("lab/") and folder.parent == Path("artifacts/runs").resolve(), "private run")
    with TemporaryDirectory(dir=folder) as tmp:
        program = Path(tmp)/"Replay.exe"
        build(program, [Path("skyfall/InkDemo.cs"), Path("benchmarks/ChromeReplay.cs")])
        subprocess.run([program], cwd=folder, check=True, timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
    return dict(folder=folder.name, samples=len(list(folder.glob("ink_*.png"))),
                size=(folder/"chrome-motion.gif").stat().st_size)
