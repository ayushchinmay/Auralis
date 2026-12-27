"""Offline Windows Authenticode check for a locked application image."""
from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import stat
from uuid import UUID

from .ollama import ProbeError


class _File(c.Structure):
    _fields_ = [("size", w.DWORD), ("path", w.LPCWSTR), ("handle", w.HANDLE), ("subject", c.c_void_p)]


class _Trust(c.Structure):
    _fields_ = [
        ("size", w.DWORD), ("policy", c.c_void_p), ("client", c.c_void_p),
        ("ui", w.DWORD), ("revocation", w.DWORD), ("kind", w.DWORD), ("file", c.POINTER(_File)),
        ("action", w.DWORD), ("state", w.HANDLE), ("url", w.LPCWSTR), ("flags", w.DWORD),
        ("context", w.DWORD), ("settings", c.c_void_p),
    ]


class _Certificate(c.Structure):
    # Only the common prefix of CRYPT_PROVIDER_CERT is needed.
    _fields_ = [("size", w.DWORD), ("context", c.c_void_p)]


def _api(fn, result, *args):
    fn.restype, fn.argtypes = result, args
    return fn


def publisher(path, handle):
    """Use the signer Windows actually verified, not the file's version strings."""
    trust = c.WinDLL("wintrust.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    crypto = c.WinDLL("crypt32.dll", winmode=0x800)
    verify = _api(trust.WinVerifyTrust, w.LONG, w.HWND, c.c_void_p, c.POINTER(_Trust))
    data = _api(trust.WTHelperProvDataFromStateData, c.c_void_p, w.HANDLE)
    signer = _api(trust.WTHelperGetProvSignerFromChain, c.c_void_p, c.c_void_p, w.DWORD, w.BOOL, w.DWORD)
    cert = _api(trust.WTHelperGetProvCertFromChain, c.POINTER(_Certificate), c.c_void_p, w.DWORD)
    name = _api(crypto.CertGetNameStringW, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, c.c_void_p, w.LPWSTR, w.DWORD)
    policy = c.create_string_buffer(UUID("00aac56b-cd44-11d0-8cc2-00c04fc295ee").bytes_le)
    file = _File(c.sizeof(_File), str(path), handle, None)
    # WTD_UI_NONE, WTD_CHOICE_FILE, WTD_STATEACTION_VERIFY, cache-only retrieval.
    request = _Trust(size=c.sizeof(_Trust), ui=2, kind=1, file=c.pointer(file), action=1, flags=0x1000)
    try:
        if verify(-1, policy, c.byref(request)) != 0 or not request.state:
            return None
        provider = data(request.state)
        principal = signer(provider, 0, False, 0) if provider else None
        leaf = cert(principal, 0) if principal else None
        if not leaf or leaf.contents.size < c.sizeof(_Certificate) or not leaf.contents.context:
            return None
        title = c.create_unicode_buffer(256)
        # CERT_NAME_ATTR_TYPE, subject common name.
        n = name(leaf.contents.context, 3, 0, c.c_char_p(b"2.5.4.3"), title, len(title))
        if 1 < n < len(title) and n == len(title.value)+1:
            return title.value
    finally:
        request.action = 2  # WTD_STATEACTION_CLOSE, even after verification fails.
        verify(-1, policy, c.byref(request))


def version_identity(path):
    """Read the signed image's neutral version resource, never an adjacent MUI file."""
    lib = c.WinDLL("version.dll", winmode=0x800)
    size = _api(lib.GetFileVersionInfoSizeExW, w.DWORD, w.DWORD, w.LPCWSTR, c.POINTER(w.DWORD))
    load = _api(lib.GetFileVersionInfoExW, w.BOOL, w.DWORD, w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p)
    query = _api(lib.VerQueryValueW, w.BOOL, c.c_void_p, w.LPCWSTR, c.POINTER(c.c_void_p), c.POINTER(w.UINT))
    length = size(2, str(path), None)  # FILE_VER_GET_NEUTRAL
    if not 0 < length <= 1024 * 1024:
        return None
    blob = c.create_string_buffer(length)
    if not load(2, str(path), 0, length, blob):
        return None
    value, n = c.c_void_p(), w.UINT()
    if not query(blob, r"\VarFileInfo\Translation", c.byref(value), c.byref(n)) or n.value < 4:
        return None
    lang, page = c.cast(value, c.POINTER(w.WORD))[:2]

    def field(key):
        name = fr"\StringFileInfo\{lang:04x}{page:04x}\{key}"
        if query(blob, name, c.byref(value), c.byref(n)) and 1 < n.value < 256:
            return c.wstring_at(value.value, n.value).rstrip("\0").casefold()

    return field("OriginalFilename"), field("ProductName")


@contextmanager
def locked_image(path):
    """Prevent rename or replacement of the image and its parents through CreateProcess."""
    if os.name != "nt" or not isinstance(path, Path) or not path.is_absolute() or len(path.drive) != 2:
        raise ProbeError("launch_untrusted")
    import _winapi
    with ExitStack() as lock:
        for folder in reversed(path.parents):
            if folder == folder.parent:
                continue
            fd = _winapi.CreateFile(str(folder), 0, 3, 0, _winapi.OPEN_EXISTING, 0x02200000, 0)
            lock.callback(_winapi.CloseHandle, fd)
            info = folder.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ProbeError("launch_untrusted")
        fd = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 1, 0, _winapi.OPEN_EXISTING, 0x00200000, 0)
        lock.callback(_winapi.CloseHandle, fd)
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or path.resolve(strict=True) != path):
            raise ProbeError("launch_untrusted")
        yield fd
