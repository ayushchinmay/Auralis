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
    require({"__init__.py", "cli.py", "maintenance.py", "desktop_bar.py"} <= set(names))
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


def programs_folder(root):
    """Only the current account's local, non-redirected Start menu is eligible."""
    import ctypes as c
    shell = c.WinDLL("shell32.dll", winmode=0x800)
    get = shell.SHGetFolderPathW
    get.argtypes = (c.c_void_p, c.c_int, c.c_void_p, c.c_uint32, c.c_wchar_p)
    get.restype = c.c_long

    def known(code):
        path = c.create_unicode_buffer(260)
        require(get(None, code, None, 0, path) == 0 and re.fullmatch(r"[A-Za-z]:\\.+", path.value))
        return Path(path.value)

    local = known(28)  # CSIDL_LOCAL_APPDATA
    require(root.parent == local and root.name in ("Open Computer Use", "SkyFall"))
    roaming = known(26)
    programs = known(2)  # CSIDL_PROGRAMS
    require(programs == roaming / "Microsoft/Windows/Start Menu/Programs")
    drive_type = c.WinDLL("kernel32.dll", winmode=0x800).GetDriveTypeW
    drive_type.argtypes = (c.c_wchar_p,)
    for folder in (local, programs):
        require(drive_type(folder.anchor) == 3)  # DRIVE_FIXED
        for parent in (*reversed(folder.parents), folder):
            safe(parent, True)
    return programs


def shell_link(target):
    """Serialize an argument-free IShellLinkW in memory. No shell or script interpreter."""
    import ctypes as c
    from uuid import UUID
    ptr, hr = c.c_void_p, c.c_long
    ole = c.WinDLL("ole32.dll", winmode=0x800)
    sh = c.WinDLL("shlwapi.dll", winmode=0x800)
    ole.CoInitializeEx.argtypes = (ptr, c.c_uint32)
    ole.CoUninitialize.argtypes = ()
    ole.CoUninitialize.restype = None
    ole.CoCreateInstance.argtypes = (ptr, ptr, c.c_uint32, ptr, c.POINTER(ptr))
    sh.SHCreateMemStream.argtypes = (ptr, c.c_uint32)
    sh.SHCreateMemStream.restype = ptr

    def method(obj, slot, *types):
        table = c.cast(obj, c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(hr, ptr, *types)(table[slot])

    clsid = UUID("00021401-0000-0000-c000-000000000046").bytes_le
    iid = UUID("000214f9-0000-0000-c000-000000000046").bytes_le
    persist_id = UUID("00000109-0000-0000-c000-000000000046").bytes_le
    link, persist, stream = ptr(), ptr(), None
    require(ole.CoInitializeEx(None, 2) >= 0)
    try:
        require(ole.CoCreateInstance(clsid, None, 1, iid, c.byref(link)) == 0 and link)
        # IShellLinkW.SetPath, SetWorkingDirectory and SetDescription.
        for slot, text in ((20, str(target)), (9, str(target.parent)), (7, "Open Computer Use")):
            require(method(link, slot, c.c_wchar_p)(link, text) == 0)
        require(method(link, 0, ptr, ptr)(link, persist_id, c.byref(persist)) == 0 and persist)
        stream = sh.SHCreateMemStream(None, 0)
        require(stream and method(persist, 6, ptr, c.c_int)(persist, stream, 1) == 0)
        seek = method(stream, 5, c.c_int64, c.c_uint32, ptr)
        size = c.c_uint64()
        require(seek(stream, 0, 2, c.byref(size)) == 0 and 76 <= size.value <= 65536)
        require(seek(stream, 0, 0, None) == 0)
        data, count = c.create_string_buffer(size.value), c.c_uint32()
        read = method(stream, 3, ptr, c.c_uint32, ptr)
        require(read(stream, data, size.value, c.byref(count)) == 0 and count.value == size.value)
        require(data.raw[4:20] == clsid)
        return data.raw
    finally:
        for obj in (stream, persist, link):
            if obj:
                method(obj, 2)(obj)
        ole.CoUninitialize()


def start_menu(root, *, remove=False):
    """Under the profile lock, preserve foreign links and recover our own on uninstall."""
    receipt = root / "data/start-menu.sha256"
    if remove and not os.path.lexists(receipt):
        return
    link = programs_folder(root) / "Open Computer Use.lnk"
    if os.path.lexists(receipt):
        with safe(receipt).open("rb") as f:
            digest = f.read(65)
        require(re.fullmatch(rb"[a-f0-9]{64}", digest))
        if os.path.lexists(link):
            with safe(link).open("rb") as f:
                data = f.read(65537)
            require(len(data) <= 65536 and sha256(data).hexdigest().encode() == digest)
            if not remove:
                return
            # Preserve the actual link outside the Start menu. Never unlink it.
            link.rename(root / ("shortcut-" + uuid4().hex + ".lnk"))
        receipt.rename(receipt.with_name("previous-start-menu-" + uuid4().hex + ".sha256"))
    if not remove:
        require(not os.path.lexists(link))
        payload = shell_link(safe(root / "app/Open Computer Use.exe"))
        put(link, payload)
        put(receipt, sha256(payload).hexdigest().encode())


def maintain(root, release, action, *, shortcut=False, notices=None):
    require(action in ("install", "update", "uninstall", "status"))

    def sync_shortcut(remove=False):
        if os.name != "nt" or (not remove and not (shortcut and "bundle" in release)):
            return
        try:
            start_menu(root, remove=remove)
        except (OSError, ValueError, AttributeError):
            if notices is not None:
                notices.append("Start menu shortcut unchanged. Check it manually." if remove else
                               "Could not add the Start menu shortcut. You can still choose Launch.")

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
                sync_shortcut(remove=True)
                return "Uninstalled. Data retained. Previous app in " + backup.name
        try:
            staged.rename(app)
        except OSError:
            if previous and not os.path.lexists(app):
                backup.rename(app)
            raise
        sync_shortcut()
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
    from queue import Queue, Empty
    from threading import Thread
    from tkinter import ttk

    win = tk.Tk()
    win.title("Open Computer Use Setup")
    # Setup runs before the application package is installed.
    win.configure(bg="#101419", padx=28, pady=25)
    win.resizable(False, False)
    win.working = False
    win.close_requested = False

    def close():
        if win.working:
            win.close_requested = True
        else:
            win.destroy()

    win.protocol("WM_DELETE_WINDOW", close)
    ink, accent = "#e4ebf2", "#76dbc1"

    def line(text, size=10, color=ink, weight="normal"):
        label = tk.Label(win, bg=win["bg"], fg=color, text=text, justify="left",
                         wraplength=465, font=("Segoe UI", size, weight))
        label.pack(anchor="w", pady=3)
        return label

    line("DESKTOP    /    " + release["version"], 9, accent, "bold")
    line("Open Computer Use", 21, ink, "bold")
    status = line("", 12, accent, "bold")
    detail = line("", 10, "#a2b2c2")
    line(str(root), 9, "#a2b2c2")
    style = ttk.Style(win)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure("Horizontal.TProgressbar", troughcolor="#191f27", background="#48c7a5",
                    bordercolor="#303b47", lightcolor="#48c7a5", darkcolor="#48c7a5")
    progress = ttk.Progressbar(win, mode="indeterminate", length=440)
    progress.pack(fill="x", pady=14)
    row = tk.Frame(win, bg=win["bg"])
    row.pack(anchor="w")
    replies = Queue()

    shortcut = tk.BooleanVar(master=win, value=True)
    option = tk.Checkbutton(win, variable=shortcut, text="Add a Start menu shortcut for this account",
                            font=("Segoe UI", 10), selectcolor="#193c38", bg=win["bg"], fg=ink,
                            activebackground=win["bg"], activeforeground=accent, cursor="hand2",
                            anchor="w", highlightthickness=0)

    def work(action, add_shortcut):
        try:
            notices = []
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
                result = None
            else:
                result = maintain(root, release, action, shortcut=add_shortcut, notices=notices)
            replies.put((result, None, notices))
        except Exception as exc:
            replies.put((None, str(exc), []))

    def finish(action):
        try:
            result, error, notices = replies.get_nowait()
        except Empty:
            win.after(40, finish, action)
            return
        progress.stop()
        win.working = False
        if win.close_requested and (action == "status" or error is None):
            win.destroy()
            return
        win.close_requested = False
        if error is not None:
            messagebox.showerror("Setup stopped", error, parent=win)
            if action != "status":
                perform("status")
            else:
                status.configure(text="Setup paused")
                detail.configure(text="Close other sessions and check your installation before retrying.")
            return
        if action == "open":
            win.destroy()
            return
        installed = result.startswith(("Installed ", "Updated to "))
        if installed:
            version = result.split()[-1]
            status.configure(text="Ready to launch   ·   " + version)
            detail.configure(text="Choose Launch to get started. Local AI is optional and can be configured in Settings.")
            keys = ["open", "uninstall"]
            if number(release["version"]) > number(version):
                keys.insert(0, "update")
        else:
            status.configure(text="App removed. Data retained." if action == "uninstall" else "Install for this account")
            detail.configure(text=("Includes Python and Tk. " if "bundle" in release else "") +
                             "Setup works offline and needs no administrator access.")
            keys = ["install"]
        if notices:
            detail.configure(text=notices[0])
        if "bundle" in release and ("install" in keys or "update" in keys):
            option.pack(before=progress, anchor="w", pady=(8, 0))
        for key in keys:
            buttons[key].pack(side="left", padx=(0, 8))

    def perform(action):
        if win.working:
            return
        if action == "uninstall" and not messagebox.askyesno(
                "Uninstall Open Computer Use?", "Move the app and its managed Start menu shortcut to recovery? "
                "Settings, logs, models and documents stay in place.",
                default="no", parent=win):
            return
        win.working = True
        add_shortcut = action in ("install", "update") and bool(option.winfo_manager()) and shortcut.get()
        option.pack_forget()
        for button in buttons.values():
            button.pack_forget()
        status.configure(text={"status": "Checking installation…", "open": "Launching…",
                               "install": "Installing…", "update": "Updating…",
                               "uninstall": "Moving app to recovery…"}[action])
        progress.start(15)
        Thread(target=work, args=(action, add_shortcut)).start()
        win.after(40, finish, action)

    buttons = {}
    for key, title in (("install", "Install"), ("open", "Launch"), ("update", "Update"),
                       ("uninstall", "Uninstall")):
        primary = key in ("install", "open", "update")
        buttons[key] = tk.Button(row, text=title, command=lambda k=key: perform(k),
                                 font=("Segoe UI", 10, "bold"), bg="#48c7a5" if primary else "#303b47",
                                 fg="#08261f" if primary else ink, activebackground="#193c38",
                                 activeforeground=ink, relief="flat", padx=20, pady=9)
    line("Keep Setup for maintenance. Open a newer version to update.", 9, "#a2b2c2")
    perform("status")
    win.mainloop()
