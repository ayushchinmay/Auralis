"""Build and run the self-contained Windows fixture with the local .NET Framework."""

from contextlib import contextmanager
import math
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from .audit import branch
from .ollama import ProbeError


def parse_step(line, index, number):
    fields = line.split()
    if len(fields) != 4 or fields[:2] != ["step", str(index)]:
        raise ProbeError("native_incomplete")
    try:
        tree, action = map(float, fields[2:])
    except ValueError:
        raise ProbeError("native_incomplete") from None
    if not math.isfinite(action) or not 0 <= tree <= action <= 120000:
        raise ProbeError("native_incomplete")
    return dict(event="uia", status="ok", step=number, tree_ms=tree, action_ms=action)


def parse_steps(output, cycles):
    """Accept complete, ordered fixture evidence only. Never forward native output."""
    lines = output.splitlines()
    if len(lines) != cycles * 4 + 1 or lines[-1] != "guards ok":
        raise ProbeError("native_incomplete")
    return [parse_step(line, (0, 1, 0, 2)[i % 4], i + 1) for i, line in enumerate(lines[:-1])]


@contextmanager
def compiled_viewer(run):
    if not branch().startswith("lab/"):
        raise ProbeError("native_blocked")
    with compiled_helper(run, "ViewerFixture") as program:
        yield program


@contextmanager
def compiled_helper(run, name, *, offscreen_controls=False):
    if offscreen_controls and (name != "ControlBridge" or not branch().startswith("lab/")):
        raise ProbeError("native_blocked")
    if name not in ("ViewerFixture", "TabBridge", "Annotations", "ControlBridge", "ControlFixture",
                    "ReactionLab", "VisionFixture", "InkDemo", "FilterBridge", "SearchFixture",
                    "SpeechBridge", "SpeechSample", "VoiceInput", "VoiceFixture", "ViewBridge", "ViewFixture",
                    "ViewVisibility"):
        raise ProbeError("native_blocked")
    lab = ("ControlFixture", "ReactionLab", "VisionFixture", "InkDemo", "SearchFixture",
           "SpeechSample", "VoiceFixture", "ViewFixture", "ViewVisibility")
    if name in lab and not branch().startswith("lab/"):
        raise ProbeError("native_blocked")
    if os.name != "nt":
        raise ProbeError("windows_required")
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    references = ["System.Drawing.dll", "System.Windows.Forms.dll"]
    references.extend(str(framework / "WPF" / f"{name}.dll")
                      for name in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase"))
    source = Path(__file__).with_name(name + ".cs")
    if name in ("SpeechBridge", "SpeechSample", "VoiceFixture"):
        references.append(str(framework / "WPF/System.Speech.dll"))
    if name in ("TabBridge", "FilterBridge", "SearchFixture", "ViewFixture", "ViewVisibility"):
        references.extend([str(framework / "WPF/PresentationCore.dll"),
                           str(framework / "WPF/PresentationFramework.dll"), "System.Xaml.dll"])
    ink = ("TabBridge", "Annotations", "ControlBridge", "ViewBridge", "ViewFixture", "ViewVisibility")
    extras = [str(source.with_name("Guide.cs"))] if name in ink else []
    if name == "ViewFixture":
        extras.extend(["/define:VIEW_LAB", str(source.with_name("ViewBridge.cs"))])
    if name == "ViewVisibility":
        extras.extend(["/main:ViewVisibility", str(source.with_name("ViewBridge.cs")),
                       str(source.with_name("ControlBridge.cs")), str(source.with_name("CanvasCrop.cs"))])
    if name == "SearchFixture":
        extras = ["/define:SEARCH_LAB", str(source.with_name("FilterBridge.cs"))]
    if name == "VoiceFixture":
        extras = ["/define:VOICE_FIXTURE", str(source.with_name("VoiceInput.cs"))]
    if name == "ReactionLab":
        extras = ["/main:ReactionLab", str(source.with_name("Guide.cs")), str(source.with_name("ControlBridge.cs"))]
    if name == "InkDemo":
        references.extend([str(framework / "WPF/PresentationCore.dll"), "System.Xaml.dll"])
        extras = ["/main:InkDemo", str(source.with_name("Guide.cs")), str(source.with_name("Annotations.cs"))]
    if name in ("ControlBridge", "ReactionLab"):
        extras.append(str(source.with_name("CanvasCrop.cs")))
    if offscreen_controls:
        extras.append("/define:OFFSCREEN_FIXTURE")
    try:
        with TemporaryDirectory(dir=run.directory) as temp:
            program = Path(temp).resolve() / (name + ".exe")
            args = [str(framework / "csc.exe"), "/nologo", "/target:exe", "/out:" + str(program),
                    *("/r:" + ref for ref in references), str(source), *extras]
            options = dict(stdin=subprocess.DEVNULL, capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            if name == "ControlBridge":
                # Missing WinRT metadata must never disable the accessibility path.
                metadata = Path(os.environ["WINDIR"]) / "System32/WinMetadata"
                winrt = [framework / ref for ref in ("System.Runtime.dll", "System.Runtime.WindowsRuntime.dll",
                         "System.Runtime.InteropServices.WindowsRuntime.dll")]
                winrt += [metadata / f"Windows.{ref}.winmd" for ref in
                          ("Foundation", "Graphics", "Media", "Storage", "Globalization")]
                if all(p.is_file() for p in winrt):
                    ocr = [*args, "/define:LOCAL_OCR", *("/r:" + str(p) for p in winrt)]
                    if not subprocess.run(ocr, timeout=30, **options).returncode:
                        yield str(program)
                        return
            if subprocess.run(args, timeout=30, **options).returncode:
                raise ProbeError("native_build_failed")
            yield str(program)
    except subprocess.TimeoutExpired:
        raise ProbeError("native_timeout") from None
    except OSError:
        raise ProbeError("native_unavailable") from None


def run_native(safety, cycles, run):
    if not 1 <= cycles <= 100:
        raise ProbeError("native_blocked")
    with compiled_viewer(run) as program:
        result = subprocess.run([program, str(cycles), str(safety["double_esc_ms"])],
                                timeout=30 + cycles, stdin=subprocess.DEVNULL, capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            code = result.stderr.strip().decode("ascii", "replace")
            if code in {"password", "unverified", "grounding", "overlay", "cancelled",
                        "barge_in", "repeat", "postcondition", "invoke", "stale",
                        "target", "owner", "bounds", "post"}:
                raise ProbeError("native_" + code)
            raise ProbeError("native_failed")
        steps = parse_steps(result.stdout.decode("ascii", "replace"), cycles)
    for step in steps:
        run.emit(step)
    run.emit({"event": "native_guards", "status": "ok"})


@contextmanager
def helper_process(program, *args):
    """Wait only for the helper we launched. Termination never targets the observed app."""
    with subprocess.Popen(
        [program, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        lines = Queue()

        def read_lines():
            for data in process.stdout:
                lines.put(data.decode("ascii", "replace").strip())
                del data  # Do not retain a previous crop while waiting for the next response.
            lines.put(None)

        def receive():
            try:
                line = lines.get(timeout=10)
            except Empty:
                raise ProbeError("native_timeout") from None
            if line is None:
                raise ProbeError("native_incomplete")
            return line

        reader = Thread(target=read_lines, daemon=True)
        reader.start()
        try:
            yield process, receive
            if not process.stdin.closed:
                process.stdin.close()
            if process.wait(timeout=5) != 0:
                raise ProbeError("native_failed")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            reader.join(timeout=2)


@contextmanager
def viewer_session(safety, run):
    """One temporary viewer with bounded replies, no shell or external target selector."""
    with compiled_viewer(run) as program, helper_process(
        program, "0", str(safety["double_esc_ms"])
    ) as (process, receive):
        count = 0

        def invoke(target):
            nonlocal count
            if target not in ("next", "previous", "home") or count >= 20:
                raise ProbeError("native_blocked")
            index = ("next", "previous", "home").index(target)
            process.stdin.write(f"{index}\n".encode("ascii"))
            process.stdin.flush()
            count += 1
            return parse_step(receive(), index, count)

        if receive() != "ready":
            raise ProbeError("native_incomplete")
        yield invoke
        process.stdin.close()
        if receive() != "guards ok" or process.wait(timeout=5) != 0:
            raise ProbeError("native_incomplete")
        run.emit({"event": "native_guards", "status": "ok"})
