"""Windows helpers. Use pinned binaries when packaged and compile only from trusted sources in development."""
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .ollama import ProbeError

BUNDLE_NAMES = ("VoiceInput", "DesktopHost")

# Replaced only in the Windows EXE build. Never discover binaries from a
# writable preference, PATH, run directory or adjacent manifest.
_BUNDLED = {}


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


@contextmanager
def compiled_helper(run, name, *, fresh=False):
    if name not in BUNDLE_NAMES or os.name != "nt":
        raise ProbeError("native_blocked")
    if bundled_helpers() and not fresh:
        with _installed_helper(name) as program:
            yield program
        return
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    compiler = framework / "csc.exe"
    source = Path(__file__).resolve().with_name(name + ".cs")
    extras = []
    if name == "DesktopHost":
        extras.extend(["/platform:x64", "/r:System.Core.dll", "/r:System.Web.Extensions.dll",
                       "/r:Microsoft.CSharp.dll", "/r:System.Drawing.dll", source.with_name("DesktopElements.cs"),
                       source.with_name("DesktopActions.cs")])
        extras.extend("/r:" + str(framework / "WPF" / (ref + ".dll"))
                      for ref in ("WindowsBase", "UIAutomationClient", "UIAutomationTypes"))
    with TemporaryDirectory(dir=run.directory if run else None) as folder:
        exe = Path(folder).resolve() / (name + ".exe")
        subprocess.run([compiler, "/nologo", "/noconfig", "/r:System.dll", "/target:exe", "/out:" + str(exe), source, *extras],
                       stdin=subprocess.DEVNULL, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                       cwd=folder, timeout=25, check=True)
        yield str(exe)
