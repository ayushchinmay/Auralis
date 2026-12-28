"""Load the actual editor helper in a disposable Windows ribbon host."""
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
from threading import Event

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.windows import compiled_helper


def exercise_ribbon(name, home, task):
    check(branch().startswith("lab/") and task in ("tabs", "menus", "nested", "guards", "voice"), "office lab request")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab required")
    run = Run()
    if task == "voice":
        from benchmarks.voice_lab import chunks, synthesize
        from skyfall.navigation import named_app, plan
        from skyfall.voice import DEFAULTS, transcribe
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            for words, app, key in (
                ("where are the margins in word", "winword", "menumargins"),
                ("open conditional formatting in excel", "excel", "menuconditionalformatting"),
                ("open data bars in excel", "excel", "menudatabars"),
                ("open slide size in power point", "powerpnt", "menuslidesize"),
            ):
                audio = synthesize(sample, words, "Zira")
                result = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                    Event(), ask=True, browser="named")
                check(named_app(result.text) == app and plan(result.text, app+".exe") == ((app, key),),
                      "voice mismatch " + app)
        run.finish(False)
        return "four spoken routes verified"
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    references = [framework/"WPF"/(key+".dll") for key in ("PresentationCore", "PresentationFramework",
                  "WindowsBase", "UIAutomationClient", "UIAutomationProvider", "UIAutomationTypes", "System.Windows.Controls.Ribbon")]
    with compiled_helper(run, "EditorNav") as program:
        image = home/"EditorNav.exe"
        with image.open("xb") as out:
            out.write(Path(program).read_bytes())
    host = home/"RibbonHost.exe"
    cmd = [framework/"csc.exe", "/nologo", "/target:exe", "/out:"+str(host), "/r:System.Xaml.dll",
           "/r:"+str(image), *("/r:"+str(p) for p in references), Path("benchmarks/OfficeFixture.cs").resolve()]
    build = subprocess.run(cmd, capture_output=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not build.returncode, "fixture " + build.stdout.decode("ascii", "ignore")[:115])
    with lab.launch(desk, name, [host, name, task], home) as child:
        check(lab.kernel.WaitForSingleObject(child.process, 45000) == 0, "fixture timeout")
        if not (home/"result.txt").exists():
            import ctypes
            status = ctypes.c_ulong()
            lab.kernel.GetExitCodeProcess(child.process, ctypes.byref(status))
            raise RuntimeError("ribbon host exit " + hex(status.value))
    report = (home/"result.txt").read_text(encoding="utf-8-sig")
    check(report.startswith("ok "), report[:130])
    run.finish(False)
    return report[3:]
