"""Fixed-folder file primitives for reviewed photo names. No replace or delete fallback."""

from contextlib import ExitStack
import ctypes as c
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import sys

from .ollama import ProbeError


MAX_BYTES = 32 * 1024 * 1024
MAX_RECEIPT = 16384
PHOTO = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}\.(?:jpe?g|png|webp|heic)", re.ASCII | re.I)
RECEIPT = re.compile(r"(?:SkyFall|Open-Computer-Use)-undo-[0-9a-f]{32}\.json")


def require(condition):
    if not condition:
        raise ProbeError("photo_changed")


def check_name(name):
    require(type(name) is str and PHOTO.fullmatch(name) and not Path(name).stem.endswith(" ")
            and not re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", Path(name).stem.upper()))


def identity(info):
    require(info.st_ino and not getattr(info, "st_file_attributes", 0) & 0x1406)  # reparse, offline, hidden, system
    return info.st_dev, info.st_ino


def regular(info, limit):
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= limit)
    return (*identity(info), info.st_size, info.st_mtime_ns)


def _win_open(path, *, directory):
    import msvcrt
    kernel = c.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [c.c_wchar_p, c.c_uint, c.c_uint, c.c_void_p, c.c_uint, c.c_uint, c.c_void_p]
    create.restype = c.c_void_p
    # Include FILE_LIST_DIRECTORY. Attribute-only handles do not participate
    # in Windows share checks and would let an ancestor be renamed.
    access, share, flags = (0x81, 3, 0x02000000) if directory else (0x80010000, 1, 0)
    handle = create(str(path), access, share, None, 3, flags | 0x00200000, None)
    if handle == c.c_void_p(-1).value:
        raise OSError(c.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(c.c_void_p(handle))
        raise


def _win_move(fd, dest):
    import msvcrt
    class Rename(c.Structure):
        _fields_ = [("replace", c.c_uint32), ("root", c.c_void_p), ("size", c.c_uint32),
                    ("name", c.c_wchar * 260)]

    data = Rename(0, None, len(str(dest).encode("utf-16-le")), str(dest))
    change = c.WinDLL("kernel32", use_last_error=True).SetFileInformationByHandle
    change.argtypes = [c.c_void_p, c.c_int, c.c_void_p, c.c_uint]
    if not change(msvcrt.get_osfhandle(fd), 3, c.byref(data), c.sizeof(data)):
        raise OSError(c.get_last_error())


def _linux_move(directory, source, dest):
    libc = c.CDLL(None, use_errno=True)
    args = (directory, os.fsencode(source), directory, os.fsencode(dest), 1)  # RENAME_NOREPLACE
    if hasattr(libc, "renameat2"):
        result = libc.renameat2(*args)
    else:
        # musl may expose only the kernel syscall. Refuse unknown ABIs.
        number = {"x86_64": 316, "aarch64": 276}.get(os.uname().machine)
        require(number and c.sizeof(c.c_long) == 8)
        result = libc.syscall(number, *args)
    if result:
        raise OSError(c.get_errno())


class Folder(ExitStack):
    """Pin the selected directory and the adjacent recovery location for one operation."""

    def __init__(self, folder):
        super().__init__()
        self.path = Path(folder)

    def __enter__(self):
        path = self.path
        require(path.is_absolute() and len(path.parts) >= 3 and ".." not in path.parts
                and str(path).isprintable() and len(str(path)) <= 180)
        try:
            if os.name == "nt":
                require(re.fullmatch("[A-Za-z]:", path.drive)
                        and all(":" not in part and not part.endswith((" ", ".")) for part in path.parts[1:])
                        and c.windll.kernel32.GetDriveTypeW(c.c_wchar_p(path.anchor)) == 3)
                for component in [*reversed(path.parents), path]:
                    if component == Path(path.anchor):
                        continue
                    info = component.lstat()
                    require(stat.S_ISDIR(info.st_mode) and not info.st_file_attributes & 0x400)
                    fd = _win_open(component, directory=True)
                    self.callback(os.close, fd)
                    require(os.path.samestat(info, os.fstat(fd)))
                self.parent = self.directory = None
            else:
                require(sys.platform == "linux" and path.anchor == "/")
                fd = None
                for part in path.parts:
                    parent = fd
                    fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                    self.callback(os.close, fd)
                self.parent, self.directory = parent, fd
                for handle in (parent, fd):
                    info = os.fstat(handle)
                    require(info.st_uid == os.geteuid() and not info.st_mode & 0o022)
                    buf = (c.c_long * 64)()
                    require(c.CDLL(None).fstatfs(handle, c.byref(buf)) == 0
                            and buf[0] & 0xffffffff in (0xef53, 0x01021994, 0x9123683e, 0x58465342))
            self.key = identity(self._stat_dir())
            self.parent_key = identity(path.parent.lstat())
            self.verify()
            return self
        except BaseException:
            self.close()
            raise

    def _stat_dir(self):
        return self.path.lstat() if self.directory is None else os.fstat(self.directory)

    def verify(self):
        require(identity(self.path.lstat()) == self.key and identity(self.path.parent.lstat()) == self.parent_key)
        if self.parent is not None:
            require(identity(os.fstat(self.parent)) == self.parent_key)

    def names(self, limit):
        self.verify()
        names = []
        with os.scandir(self.path if self.directory is None else self.directory) as entries:
            for entry in entries:
                check_name(entry.name)
                require(len(names) < limit)
                names.append(entry.name)
        require(len(set(name.lower() for name in names)) == len(names))
        return sorted(names, key=str.lower)

    def _file(self, name, *, receipt=False):
        if receipt:
            require(type(name) is str and RECEIPT.fullmatch(name))
            return (self.path.parent / name if self.parent is None else name), self.parent
        check_name(name)
        return (self.path / name if self.directory is None else name), self.directory

    def info(self, name):
        path, handle = self._file(name)
        return regular(os.stat(path, dir_fd=handle, follow_symlinks=False), MAX_BYTES)

    def _read(self, name, *, receipt=False, move=False):
        path, handle = self._file(name, receipt=receipt)
        limit = MAX_RECEIPT if receipt else MAX_BYTES
        before = regular(os.stat(path, dir_fd=handle, follow_symlinks=False), limit)
        if move and os.name == "nt":
            fd = _win_open(path, directory=False)
        else:
            flags = os.O_RDONLY | (os.O_BINARY if os.name == "nt" else os.O_NOFOLLOW | os.O_NONBLOCK)
            fd = os.open(path, flags, dir_fd=handle)
        try:
            require(regular(os.fstat(fd), limit) == before)
            return fd
        except BaseException:
            os.close(fd)
            raise

    def fingerprint(self, name, guard=None, *, dest=None, expected=None):
        fd = self._read(name, move=dest is not None)
        with os.fdopen(fd, "rb") as photo:
            stamp = regular(os.fstat(fd), MAX_BYTES)
            digest = sha256()
            remaining = stamp[2]
            while remaining:
                if guard:
                    guard.check()
                chunk = photo.read(min(remaining, 1024 * 1024))
                require(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
            result = (*stamp, digest.hexdigest())
            require(regular(os.fstat(fd), MAX_BYTES) == stamp)
            if dest is not None:
                check_name(dest)
                require(result == expected and guard is not None)
                self.verify()
                if os.name == "nt":
                    guard.check()
                    _win_move(fd, self.path / dest)
                else:
                    require(self.info(name) == stamp)
                    guard.check()
                    _linux_move(self.directory, name, dest)
            return result

    def read_receipt(self, name):
        with os.fdopen(self._read(name, receipt=True), "rb") as file:
            return file.read(MAX_RECEIPT + 1)

    def save_receipt(self, name, payload, guard):
        self.verify()
        path, parent = self._file(name, receipt=True)
        require(0 < len(payload) <= MAX_RECEIPT)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
        guard.check()
        with os.fdopen(os.open(path, flags, 0o600, dir_fd=parent), "wb") as file:
            require(file.write(payload) == len(payload))
            file.flush()
            os.fsync(file.fileno())
        if parent is not None:
            os.fsync(parent)
        require(self.read_receipt(name) == payload)
