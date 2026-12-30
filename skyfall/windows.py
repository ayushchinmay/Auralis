"""Build and run the self-contained Windows fixture with the local .NET Framework."""

from contextlib import ExitStack, contextmanager
from hashlib import sha256
import math
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import stat
from time import monotonic
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from weakref import WeakKeyDictionary

from .audit import Run, branch
from .ollama import ProbeError


# Replaced only in the Windows EXE build. Never discover binaries from a
# writable preference, PATH, run directory or adjacent manifest.
_BUNDLED = {}
VOICE_HELPERS = ("SpeechBridge", "VoiceInput", "WakeBridge")


def bundled_helpers():
    return bool(_BUNDLED)


@contextmanager
def _installed_helper(name):
    """Keep the checked file open without write/delete sharing through child exit."""
    import _winapi
    from .maintenance import safe

    if name not in BUNDLE_NAMES or set(_BUNDLED) != set(BUNDLE_NAMES):
        raise ProbeError("native_blocked")
    app = Path(__file__).absolute().parent.parent
    folder = app / "runtime" / "bridges"
    program = folder / (name + ".exe")
    with ExitStack() as locks:
        try:
            # OPEN_REPARSE_POINT, plus BACKUP_SEMANTICS for directory handles.
            for directory in (app, folder.parent, folder):
                handle = _winapi.CreateFile(str(directory), 0, 3, 0, _winapi.OPEN_EXISTING, 0x02200000, 0)
                locks.callback(_winapi.CloseHandle, handle)
                safe(directory, True)
            if {p.name for p in folder.iterdir()} != {n + ".exe" for n in _BUNDLED}:
                raise ProbeError("native_blocked")
            handle = _winapi.CreateFile(str(program), _winapi.GENERIC_READ, 1, 0,
                                        _winapi.OPEN_EXISTING, 0x00200000, 0)
            locks.callback(_winapi.CloseHandle, handle)
            if not 0 < safe(program).lstat().st_size <= 2**20:
                raise ProbeError("native_blocked")
            if sha256(program.read_bytes()).hexdigest() != _BUNDLED[name]:
                raise ProbeError("native_blocked")
        except (ValueError, OSError):
            raise ProbeError("native_blocked") from None
        yield str(program)


def _read_image(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not 0 < info.st_size <= 2**20):
        return None
    with path.open("rb") as source:
        if not os.path.samestat(info, os.fstat(source.fileno())):
            return None
        image = source.read(info.st_size + 1)
    if len(image) == info.st_size and image.startswith(b"MZ"):
        return image


# Source runs only. Keep one image per navigator in RAM until its Run goes away.
# Bind it to all source files and embedded resources, never to a saved file path.
_NAVIGATORS = ("BrowserNav", "EditorNav", "TreeNav", "SettingsPage", "FolderNav", "SudokuImage")
_navigation_images = WeakKeyDictionary()
_image_lock = Lock()


def tree_image_digest(run, program):
    """Compare only inside compiled_helper, after its source or installed checks."""
    if bundled_helpers():
        return _BUNDLED["TreeNav"]
    if isinstance(run, Run):
        with _image_lock:
            _, image = _navigation_images.get(run, {}).get("TreeNav", (None, None))
        if image is not None:
            return sha256(image).hexdigest()
    return sha256(Path(program).read_bytes()).hexdigest()


def _navigation_key(source, extras):
    digest = sha256()
    for arg in [str(source), *extras]:
        if arg.startswith("/define:"):
            data = arg.encode()
        else:
            path = arg.removeprefix("/resource:").rsplit(",", 1)[0] if arg.startswith("/resource:") else arg
            data = Path(path).read_bytes()
        digest.update(sha256(data).digest())
    return digest.digest()


class PreparedHelpers:
    """One sequential compiler worker. A missing build always takes the normal path."""

    names = ("ControlBridge", "TabBridge", "ViewBridge", "FilterBridge", "Annotations")

    def __init__(self, run, cancelled):
        self.run, self.cancelled = run, cancelled
        self.lock, self.stop = Lock(), Event()
        self.images = {}
        self.thread = Thread(target=self._build, name="skyfall-compiler", daemon=False)

    def start(self):
        self.thread.start()

    def get(self, name):
        with self.lock:
            if not self.cancelled.is_set() and not self.stop.is_set():
                return self.images.get(name)

    def close(self):
        self.stop.set()
        with self.lock:
            self.images.clear()
        if self.thread.ident is not None:
            self.thread.join()

    def _build(self):
        for name in self.names:
            if self.cancelled.is_set() or self.stop.is_set():
                return
            try:
                with compiled_helper(self.run, name, fresh=True) as program:
                    image = _read_image(Path(program))
                    if image is None:
                        continue
                with self.lock:
                    if self.cancelled.is_set() or self.stop.is_set():
                        return
                    self.images[name] = image
            except (ProbeError, OSError):
                continue


# Compilation for a source install's Prepare AI stays independent of voice.
BUNDLE_NAMES = PreparedHelpers.names + VOICE_HELPERS + _NAVIGATORS + ("PaintCanvas",)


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
def compiled_helper(run, name, *, offscreen_controls=False, fresh=False):
    if offscreen_controls and (name not in ("ControlBridge", "TabBridge") or not branch().startswith("lab/")):
        raise ProbeError("native_blocked")
    if name not in ("PaintCanvas", "ViewerFixture", "TabBridge", "Annotations", "ControlBridge", "ControlFixture", "BrowserNav", "EditorNav", "TreeNav",
                    "ReactionLab", "VisionFixture", "InkDemo", "FilterBridge", "SearchFixture",
                    "SpeechBridge", "SpeechSample", "VoiceInput", "VoiceFixture", "ViewBridge", "ViewFixture",
                    "ViewVisibility", "WakeBridge", "WakeSample", "TabExploreFixture", "SettingsPage", "FolderNav", "SudokuImage"):
        raise ProbeError("native_blocked")
    lab = ("ControlFixture", "ReactionLab", "VisionFixture", "InkDemo", "SearchFixture",
           "SpeechSample", "VoiceFixture", "ViewFixture", "ViewVisibility", "WakeSample", "TabExploreFixture")
    if name in lab and not branch().startswith("lab/"):
        raise ProbeError("native_blocked")
    if os.name != "nt":
        raise ProbeError("windows_required")
    if bundled_helpers() and name in BUNDLE_NAMES and not offscreen_controls and not fresh:
        with _installed_helper(name) as program:
            yield program
        return
    prepared = getattr(run, "prepared_helpers", None)
    if (not fresh and not offscreen_controls and name in PreparedHelpers.names
            and isinstance(prepared, PreparedHelpers)):
        image = prepared.get(name)
        if image is not None:
            with materialize(run, name, image) as program:
                yield program
            return
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    references = ["System.Drawing.dll", "System.Windows.Forms.dll"]
    references.extend(str(framework / "WPF" / f"{name}.dll")
                      for name in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase"))
    source = Path(__file__).with_name(name + ".cs")
    if name in ("SpeechBridge", "SpeechSample", "VoiceFixture", "WakeBridge", "WakeSample"):
        references.append(str(framework / "WPF/System.Speech.dll"))
    if name in ("TabBridge", "TabExploreFixture", "FilterBridge", "SearchFixture", "ViewFixture", "ViewVisibility"):
        references.extend([str(framework / "WPF/PresentationCore.dll"),
                           str(framework / "WPF/PresentationFramework.dll"), "System.Xaml.dll"])
    ink = ("TabBridge", "Annotations", "ControlBridge", "ViewBridge", "ViewFixture", "ViewVisibility", "BrowserNav", "EditorNav", "TreeNav")
    extras = [str(source.with_name("Guide.cs"))] if name in ink else []
    if name == "TabBridge":
        extras.extend(("/define:TAB_BRIDGE", str(source.with_name("PassiveValue.cs")),
                       str(source.with_name("TabExplore.cs")), str(source.with_name("PaintedTabs.cs"))))
    if name in ("TabBridge", "ControlBridge"):
        extras.append(str(source.with_name("LocalOcr.cs")))
    if name == "TreeNav":
        references.append("Accessibility.dll")
        extras.extend(("/define:TREE_NAV", str(source.with_name("PassiveValue.cs"))))
        extras.append(str(source.with_name("PreferencesTree.cs")))
        extras.append(str(source.with_name("DiscoverPage.cs")))
        extras.append(str(source.with_name("PreferenceTabs.cs")))
        extras.append(str(source.with_name("PreferenceMenu.cs")))
        extras.append(str(source.with_name("NativePreferences.cs")))
        extras.append(str(source.with_name("AutomationMenu.cs")))
    if name == "EditorNav":
        references.append("Accessibility.dll")
        extras.append("/define:EDITOR_NAV")
        extras.extend(str(source.with_name(n)) for n in (
            "CodeNav.cs", "CodeAppearance.cs", "KiCadNav.cs", "OfficeNav.cs", "VlcTools.cs", "PassiveValue.cs"))
    if name == "BrowserNav":
        extras.append(str(source.with_name("BrowserTabs.cs")))
        extras.append(str(source.with_name("Website.cs")))
        extras.append(str(source.with_name("WebGuide.cs")))
        extras.append(str(source.with_name("SearchResults.cs")))
        extras.append(str(source.with_name("BrowserPages.cs")))
        extras.append(str(source.with_name("DestinationWait.cs")))
        extras.append(str(source.with_name("ChromeAppearance.cs")))
        extras.append(str(source.with_name("Sudoku.cs")))
        extras.append(str(source.with_name("RuleEditor.cs")))
        extras.append(str(source.with_name("PassiveValue.cs")))
    if name == "WakeSample":
        source = source.with_name("WakeBridge.cs")
        extras = ["/define:WAKE_SAMPLE"]
    if name == "ViewFixture":
        extras.extend(["/define:VIEW_LAB", str(source.with_name("ViewBridge.cs"))])
    if name == "ViewVisibility":
        references.append(str(framework / "WPF/System.Windows.Controls.Ribbon.dll"))
        extras.append(str(source.with_name("RibbonLab.cs")))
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
    if name in ("VoiceInput", "WakeBridge"):
        extras.append(str(source.with_name("Guide.cs")))
    if name in ("VoiceInput", "WakeBridge", "Annotations", "InkDemo"):
        extras.append(str(source.with_name("VoiceBadge.cs")))
    if name in ("ControlBridge", "ReactionLab", "ViewVisibility"):
        extras.append(str(source.with_name("TabRelation.cs")))
    if name in ("ControlBridge", "ReactionLab"):
        extras.append(str(source.with_name("CanvasCrop.cs")))
    if offscreen_controls:
        extras.append("/define:OFFSCREEN_FIXTURE")
    try:
        with TemporaryDirectory(dir=run.directory) as temp:
            program = Path(temp).resolve() / (name + ".exe")
            if name == "SettingsPage":
                from .settings_pages import catalog_resource
                pages = program.with_name("settings.txt")
                pages.write_bytes(catalog_resource())
                extras.append("/resource:" + str(pages) + ",settings.pages")
            if name == "FolderNav":
                from .explorer_goals import EXTENSIONS
                extensions = program.with_name("extensions.txt")
                values = sorted({suffix for group in EXTENSIONS.values() for suffix in group})
                extensions.write_bytes("\n".join(values).encode("ascii"))
                extras.extend([str(source.with_name("FolderView.cs")),
                               "/resource:" + str(extensions) + ",explorer.extensions"])
            if name in ("SettingsPage", "FolderNav"):
                metadata = Path(os.environ["WINDIR"]) / "System32/WinMetadata"
                references.extend(str(framework / ref) for ref in
                                  ("System.Runtime.dll", "System.Runtime.WindowsRuntime.dll"))
                references.extend(str(metadata / f"Windows.{ref}.winmd") for ref in
                                  ("Foundation", "System", "Storage"))
            if name == "EditorNav":
                from .editors import office_resource
                routes = program.with_name("ribbon.txt")
                routes.write_bytes(office_resource())
                extras.append("/resource:" + str(routes) + ",OfficeRoutes")
            key = None
            if name in _NAVIGATORS and not fresh and not bundled_helpers() and isinstance(run, Run):
                key = _navigation_key(source, extras)
                with _image_lock:
                    prior, image = _navigation_images.get(run, {}).get(name, (None, None))
                if prior == key:
                    with program.open("xb") as target:
                        target.write(image)
                    yield str(program)
                    return
            args = [str(framework / "csc.exe"), "/nologo", "/target:exe", "/out:" + str(program),
                    *("/r:" + ref for ref in references), str(source), *extras]
            options = dict(stdin=subprocess.DEVNULL, capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            timeout = 6 if fresh and name in PreparedHelpers.names and prepared is not None else 30
            if name in ("ControlBridge", "TabBridge"):
                # Missing WinRT metadata must never disable the accessibility path.
                metadata = Path(os.environ["WINDIR"]) / "System32/WinMetadata"
                winrt = [framework / ref for ref in ("System.Runtime.dll", "System.Runtime.WindowsRuntime.dll",
                         "System.Runtime.InteropServices.WindowsRuntime.dll")]
                winrt += [metadata / f"Windows.{ref}.winmd" for ref in
                          ("Foundation", "Graphics", "Media", "Storage", "Globalization")]
                if all(p.is_file() for p in winrt):
                    ocr = [*args, "/define:LOCAL_OCR", *("/r:" + str(p) for p in winrt)]
                    if not subprocess.run(ocr, timeout=timeout, **options).returncode:
                        yield str(program)
                        return
            if subprocess.run(args, timeout=timeout, **options).returncode:
                raise ProbeError("native_build_failed")
            if key is not None and key == _navigation_key(source, extras):
                image = _read_image(program)
                if image is None:
                    raise ProbeError("native_build_failed")
                with _image_lock:
                    _navigation_images.setdefault(run, {})[name] = (key, image)
            yield str(program)
    except subprocess.TimeoutExpired:
        raise ProbeError("native_timeout") from None
    except OSError:
        raise ProbeError("native_unavailable") from None


@contextmanager
def materialize(run, name, image):
    if name not in PreparedHelpers.names:
        raise ProbeError("native_blocked")
    try:
        with TemporaryDirectory(dir=run.directory) as temp:
            path = Path(temp).resolve() / (name + ".exe")
            with path.open("xb") as target:
                target.write(image)
            yield str(path)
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
def helper_process(program, *args, run=None):
    """Wait only for the helper we launched. Termination never targets the observed app."""
    with subprocess.Popen(
        [program, *args], env=dict(os.environ, OCU_GUIDE_MOTION=getattr(run, "motion", "standard")),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        lines = Queue()

        def read_lines():
            for data in process.stdout:
                lines.put(data.decode("ascii", "replace").strip())
                del data  # Do not retain a previous crop while waiting for the next response.
            lines.put(None)

        interrupted = False
        exit_stop = None

        def check_stop(cancelled):
            nonlocal interrupted
            if interrupted or (cancelled is not None and cancelled.is_set()):
                interrupted = True
                raise ProbeError("control_cancelled")

        def receive(*, cancelled=None, eof=False):
            nonlocal exit_stop
            deadline = monotonic() + 10
            while True:
                check_stop(cancelled)
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise ProbeError("native_timeout")
                try:
                    line = lines.get(timeout=remaining if cancelled is None else min(.01, remaining))
                    break
                except Empty:
                    continue
            check_stop(cancelled)  # Input may have arrived alongside the reply.
            if eof and line is not None:
                raise ProbeError("native_failed")
            if not eof and line is None:
                raise ProbeError("native_incomplete")
            if eof and cancelled is not None:
                exit_stop = cancelled
            return line

        reader = Thread(target=read_lines, daemon=True)
        reader.start()
        try:
            yield process, receive
            # A controller can translate cancellation into a normal return
            # before its ExitStack unwinds. Skip graceful shutdown in that
            # case so the finally block immediately retires our helper.
            if interrupted:
                return
            if not process.stdin.closed:
                process.stdin.close()
            # EOF is not proof of exit. A helper can stall in teardown
            # after closing stdout. Keep the caller's cancellation boundary
            # through this final wait without extending the original timeout.
            if exit_stop is None:
                status = process.wait(timeout=5)
            else:
                deadline = monotonic() + 5
                while True:
                    check_stop(exit_stop)
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(process.args, 5)
                    try:
                        status = process.wait(timeout=min(.01, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
                check_stop(exit_stop)
            if status != 0:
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
