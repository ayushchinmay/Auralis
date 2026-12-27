"""Child process only. No file paths from the document or the caller."""
import io
import os
import subprocess
import sys


def cap_windows():
    import ctypes as c
    from ctypes import wintypes as w
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION on the bundled x64 runtime.
    class Limits(c.Structure):
        _fields_ = [("times", c.c_uint64 * 2), ("flags", w.DWORD),
                    ("working_set", c.c_size_t * 2), ("active", w.DWORD),
                    ("affinity", c.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
                    ("io", c.c_uint64 * 6), ("memory", c.c_size_t), ("unused", c.c_size_t * 3)]
    kernel = c.WinDLL("kernel32")
    kernel.CreateJobObjectW.restype = w.HANDLE
    job = w.HANDLE(kernel.CreateJobObjectW(None, None))
    limits = Limits(flags=0x100, memory=384 << 20)
    if (not job or c.sizeof(limits) != 144
            or not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, w.HANDLE(-1))):
        raise OSError("worker limit unavailable")


def read():
    if os.name == "nt":
        cap_windows()
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(8388609)), strict=True)
        if reader.is_encrypted or len(reader.pages) != 1:
            raise ValueError
        page = reader.pages[0]
        if page.rotation or page.get("/Annots"):
            raise ValueError
        data = page.extract_text(extraction_mode="layout", layout_mode_strip_rotated=False).encode()
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (384 << 20, 384 << 20))
        resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        data = subprocess.run(["/usr/bin/pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
                              stdout=subprocess.PIPE, check=True, env={"LANG": "C.UTF-8"}).stdout
        if not data.endswith(b"\f"):
            raise ValueError
        data = data[:-1]
    if len(data) > 65536 or b"\f" in data:
        raise ValueError
    sys.stdout.buffer.write(data)


if __name__ == "__main__":
    try:
        read()
    except Exception:
        sys.exit(1)
