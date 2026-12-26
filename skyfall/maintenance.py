"""Offline, per-user maintenance. This file also forms the standalone setup entry point."""
import base64
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from uuid import uuid4
import zlib


MARK = b"Open Computer Use desktop profile v1\n"
LEGACY_MARK = b"SkyFall desktop profile v1\n"
START = """import sys
sys.dont_write_bytecode = True
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from skyfall.maintenance import launch
launch(Path(__file__).resolve().parent.parent, sys.argv[1:])
"""


def require(ok, why="Unexpected installation contents. No replacement allowed."):
    if not ok:
        raise ValueError(why)


def profile():
    base = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else Path.home()
    require(base.is_absolute() and base.is_dir(), "User folder unavailable.")
    current = base / ("Open Computer Use" if os.name == "nt" else ".open-computer-use")
    legacy = base / ("SkyFall" if os.name == "nt" else ".skyfall-desktop")
    if not os.path.lexists(current) and os.path.lexists(legacy / ".owner"):
        return legacy
    return current


def safe(path, directory=False):
    item = path.lstat()
    require(not getattr(item, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    require(stat.S_ISDIR(item.st_mode) if directory else stat.S_ISREG(item.st_mode) and item.st_nlink == 1)
    if os.name != "nt":
        require(item.st_uid == os.getuid() and not item.st_mode & 0o022, "Use a private application folder.")
    return path


def put(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600), "wb") as handle:
        handle.write(data)


@contextmanager
def locked(root):
    safe(root, True)
    with safe(root / ".owner").open("r+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Close Open Computer Use and any other setup window first.") from None
        require(handle.read(128) in (MARK, LEGACY_MARK))
        safe(root / "data", True)
        yield


def number(version):
    require(re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", version))
    return tuple(map(int, version.split(".")))


def valid_names(names):
    require({"__init__.py", "cli.py", "maintenance.py", "panel.py"} <= set(names))
    require(len(set(n.lower() for n in names)) == len(names))
    for name in names:
        require(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,80}\.(?:py|cs|schema\.json)", name)
                and not re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)\..+", name))


def runtime_files(directory, prefix=""):
    """Walk the trusted runtime without following links or using manifest paths."""
    require(prefix.count("/") <= 12)
    for path in safe(directory, True).iterdir():
        require(re.fullmatch(r"[A-Za-z0-9_.+-]{1,100}", path.name) and not path.name.endswith("."))
        relative = prefix + path.name
        if stat.S_ISDIR(path.lstat().st_mode):
            yield from runtime_files(path, relative + "/")
        else:
            yield relative, safe(path)


def runtime_hashes(directory):
    files = {name: sha256(path.read_bytes()).hexdigest() for name, path in runtime_files(directory)}
    require({"python.exe", "pythonw.exe", "LICENSE.txt", "DLLs/_tkinter.pyd"} <= files.keys())
    return files


def inspect_app(app):
    safe(app, True)
    record = json.loads(safe(app / "release.json").read_bytes())
    title = "SkyFall" if (app / "SkyFall.pyw").is_file() else "Open Computer Use"
    expected = {"skyfall", title + ".pyw", "release.json"}
    if "runtime" in record:
        expected.update(("runtime", title + ".exe"))
        require(sha256(safe(app / (title + ".exe")).read_bytes()).hexdigest() == record["windows_launcher"])
        require(runtime_hashes(app / "runtime") == record["runtime"])
    require({p.name for p in app.iterdir()} == expected)
    number(record["version"])
    package = safe(app / "skyfall", True)
    hashes = record["files"]
    valid_names(hashes)
    require(set(hashes) == {p.name for p in package.iterdir()})
    for name, digest in hashes.items():
        require(sha256(safe(package / name).read_bytes()).hexdigest() == digest)
    require(sha256(safe(app / (title + ".pyw")).read_bytes()).hexdigest() == record["launcher"])
    return record["version"]


def stage(root, release):
    files = release["files"]
    valid_names(files)
    stage_dir = root / ("staging-" + uuid4().hex)
    stage_dir.mkdir(mode=0o700)
    package = stage_dir / "skyfall"
    package.mkdir(mode=0o700)
    hashes = {}
    for name, text in files.items():
        data = text.encode()
        put(package / name, data)
        hashes[name] = sha256(data).hexdigest()
    put(stage_dir / "Open Computer Use.pyw", START.encode())
    record = dict(version=release["version"], files=hashes, launcher=sha256(START.encode()).hexdigest())
    if "bundle" in release:
        source = release["bundle"]
        launcher = safe(source / "Open Computer Use.exe").read_bytes()
        require(sha256(launcher).hexdigest() == release["windows_launcher"])
        put(stage_dir / "Open Computer Use.exe", launcher)
        for name, path in runtime_files(source / "runtime"):
            dest = stage_dir / "runtime" / name
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            put(dest, path.read_bytes())
        record.update(runtime=release["runtime"], windows_launcher=release["windows_launcher"])
    put(stage_dir / "release.json", json.dumps(record).encode())
    inspect_app(stage_dir)
    return stage_dir


def maintain(root, release, action):
    require(action in ("install", "update", "uninstall", "status"))
    new = number(release["version"])
    app = root / "app"
    if not os.path.lexists(root):
        if action == "status":
            return "Not installed"
        require(action == "install", "Use Install first.")
        root.mkdir(mode=0o700)
        put(root / ".owner", MARK)
        (root / "data").mkdir(mode=0o700)
    with locked(root):
        previous = inspect_app(app) if os.path.lexists(app) else None
        if action == "status":
            return "Installed " + previous if previous else "Not installed"
        if action == "install":
            require(previous is None, "Already installed. Use a newer setup file to update.")
        else:
            require(previous is not None, "Use Install first.")
        if action == "update":
            require(new > number(previous), "Choose a newer Open Computer Use setup file.")
            require(not (app / "runtime").exists() or "bundle" in release,
                    "Use the Windows EXE edition to keep your bundled runtime.")
        if action != "uninstall":
            config = root / "data/config.yaml"
            if os.path.lexists(config):
                safe(config)
            else:
                put(config, release["config"].encode())
            staged = stage(root, release)
        if previous:
            backup = root / ("recovery-" + previous + "-" + uuid4().hex)
            app.rename(backup)
            if action == "uninstall":
                return "Uninstalled. Data retained. Previous app in " + backup.name
        try:
            staged.rename(app)
        except OSError:
            if previous and not os.path.lexists(app):
                backup.rename(app)
            raise
        return ("Updated to " if previous else "Installed ") + release["version"]


def launch(root, args):
    try:
        with locked(root):
            inspect_app(root / "app")
            os.chdir(root / "data")
            from skyfall.cli import main
            raise SystemExit(main(args or ["panel"]))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        if sys.stderr is not None:
            print("Open Computer Use cannot start. Close other sessions and verify the installation.", file=sys.stderr)
        else:
            from tkinter import messagebox
            messagebox.showerror("Open Computer Use", "Close other sessions and verify the installation.")
        raise SystemExit(2) from exc


def setup(payload, digest):
    require(sys.version_info >= (3, 11), "Use Python 3.11 or newer with Tk.")
    data = base64.b64decode(payload, validate=True)
    require(sha256(data).hexdigest() == digest, "Setup file is damaged.")
    release = json.loads(zlib.decompress(data))
    if "runtime" in release:
        require(os.name == "nt")
        release["bundle"] = Path(__file__).resolve().parent
    root = profile()
    if len(sys.argv) > 1:
        require(len(sys.argv) == 2, "Use install, update, status or uninstall.")
        print(maintain(root, release, sys.argv[1]))
        return
    import tkinter as tk
    from tkinter import messagebox
    win = tk.Tk()
    win.title("Open Computer Use Setup")
    win.configure(bg="#f2f6f5", padx=26, pady=22)
    win.resizable(False, False)
    def line(text, size=10, color="#26443e"):
        label = tk.Label(win, bg="#f2f6f5", fg=color, text=text, justify="left",
                         wraplength=500, font=("Segoe UI", size))
        label.pack(anchor="w", pady=4)
        return label
    line("Open Computer Use   /   " + release["version"], 19)
    try:
        current = maintain(root, release, "status")
    except (OSError, ValueError, TypeError, KeyError):
        current = "Close Open Computer Use and verify the installation before continuing."
    status = line(current, 12, "#147158")
    line(str(root))
    line("Install for this account. No administrator rights or downloads needed.\n"
         "Use a newer verified setup file to update. Close Open Computer Use first.")
    row = tk.Frame(win, bg=win["bg"])
    row.pack(anchor="w", pady=14)
    def perform(action):
        try:
            if action == "open":
                with locked(root):
                    inspect_app(root / "app")
                native = root / "app/Open Computer Use.exe"
                if native.exists():
                    subprocess.Popen([str(native)], cwd=native.parent)
                elif "bundle" in release or not (root / "app/Open Computer Use.pyw").is_file():
                    raise ValueError("Choose Update first or use your existing launcher.")
                else:
                    subprocess.Popen([sys.executable, "-I", "-B", str(root / "app/Open Computer Use.pyw")],
                                     cwd=root / "app")
                win.destroy()
                return
            if action == "uninstall" and not messagebox.askyesno(
                    "Uninstall Open Computer Use?", "Move the app to recovery? Settings, logs, models and documents stay in place.",
                    default="no", parent=win):
                return
            status.configure(text=maintain(root, release, action))
            refresh()
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            messagebox.showerror("Setup stopped", str(exc), parent=win)
    buttons = {}
    for key, title in (("install", "Install"), ("open", "Launch"), ("update", "Update"),
                       ("uninstall", "Uninstall")):
        buttons[key] = tk.Button(row, text=title, command=lambda k=key: perform(k),
                                 bg="#a6edce" if key in ("install", "open") else "white",
                                 fg="#173831", relief="flat", padx=12, pady=8)
        buttons[key].pack(side="left", padx=(0, 6))
    def refresh():
        installed = os.path.lexists(root / "app")
        for key, button in buttons.items():
            enabled = not installed if key == "install" else installed
            button.configure(state="normal" if enabled else "disabled")
    refresh()
    line("First steps", 12)
    line("1. Choose Install, then Launch. Try Next tab in Practice.\n"
         "2. Open Settings to configure local AI. Restart after saving.\n"
         "3. Optional: start Ollama with a supported model and choose Prepare AI.")
    line("Keep this setup file for maintenance. Uninstall retains your data and a recovery copy of the app.")
    win.mainloop()
