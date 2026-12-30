"""Read-only capacity check for the local Windows Ollama model store."""
from contextlib import ExitStack
import ctypes as c
import os
from pathlib import PureWindowsPath
import re
import stat

from .ollama import ProbeError


def _store():
    configured = os.environ.get("OLLAMA_MODELS")
    if configured:
        path = PureWindowsPath(configured)
    else:
        path = PureWindowsPath(os.environ.get("USERPROFILE", "")) / ".ollama" / "models"
    # Parse without resolving anything. In particular, do not stat UNC paths,
    # device namespaces, drive-relative paths or ambiguous Win32 filenames.
    if not path.is_absolute() or not re.fullmatch(r"[a-zA-Z]:", path.drive):
        raise ProbeError("disk_unknown")
    for part in path.parts[1:]:
        if (part.endswith((".", " ")) or re.search(r'[\x00-\x1f<>:"|?*]', part)
                or re.fullmatch(r"con|aux|nul|prn|conin\$|conout\$|(?:com|lpt)[0-9¹²³]",
                                part.split(".", 1)[0].rstrip(), re.I)):
            raise ProbeError("disk_unknown")
    return path


def _native():
    import _winapi
    return c.WinDLL("kernel32.dll", winmode=0x800), _winapi


def free_disk():
    """Return caller-available bytes, rejecting redirects before descending."""
    if os.name != "nt":
        raise ProbeError("disk_unknown")
    try:
        base = _store()
        api, files = _native()
        # Resolve only the DOS device name first. A mapped network drive or
        # SUBST alias must not get a filesystem query, even via a drive letter.
        device = c.create_unicode_buffer(1024)
        if (not api.QueryDosDeviceW(base.drive, device, len(device))
                or not re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", device.value, re.I)
                or api.GetDriveTypeW(base.anchor) != 3):  # DRIVE_FIXED
            raise ProbeError("disk_unknown")

        with ExitStack() as locks:
            def directory(path):
                # OPEN_REPARSE_POINT | BACKUP_SEMANTICS. Hold each existing
                # parent against rename until the capacity reading is complete.
                try:
                    handle = files.CreateFile(str(path), 0, 3, 0, files.OPEN_EXISTING, 0x02200000, 0)
                except FileNotFoundError:
                    return False
                locks.callback(files.CloseHandle, handle)
                attributes = api.GetFileAttributesW(str(path))
                if (attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                        or not attributes & stat.FILE_ATTRIBUTE_DIRECTORY):
                    raise ProbeError("disk_unknown")
                return True

            current = PureWindowsPath(base.anchor)
            for part in base.parts[1:]:
                current /= part
                if not directory(current):
                    break  # First setup can precede creation of the store.
            else:
                directory(base / "blobs")
                directory(base / "manifests")

            available = c.c_uint64()
            if not api.GetDiskFreeSpaceExW(base.anchor, c.byref(available), None, None):
                raise ProbeError("disk_unknown")
            return available.value
    except (OSError, AttributeError, ValueError, TypeError, c.ArgumentError):
        raise ProbeError("disk_unknown") from None
