"""Optional Windows offline English recognition. Fixed sources, no automatic network activity."""

from contextlib import contextmanager, ExitStack
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .maintenance import put, require, safe


NAME = "vosk-0.3.45-small-en-us-0.15-x64"
SOURCES = (
    ("https://files.pythonhosted.org/packages/c0/4c/deb0861f7da9696f8a255f1731bb73e9412cca29c4b3888a3fcb2a930a59/"
     "vosk-0.3.45-py3-none-win_amd64.whl", 13997596,
     "6994ddc68556c7e5730c3b6f6bad13320e3519b13ce3ed2aa25a86724e7c10ac"),
    ("https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip", 41205931,
     "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"),
)
FILES = {
    "libgcc_s_seh-1.dll": (606425, "201bf8a54ebb490f93ea4beb20740a483bf67036b90b5720f32d0c746a72d1e9"),
    "libstdc++-6.dll": (26619146, "a1d96a848a567d7657e152cfe92e2fd62da412968cc11ec8bdb04bf20ebc5747"),
    "libvosk.dll": (26447872, "9331c2f6a32cf77141af27c9750e79532718f51bbc2e3cea3c60f14ca4251e4e"),
    "libwinpthread-1.dll": (366907, "92caeb8a4ea281c674003462a233f3b445b685b0a6f93eb11254feda2dda9cde"),
    "en/am/final.mdl": (15962575, "75370a0137f9daf8f469dedd7daa4513ae7a621f03240c6e512e2b50b656a7b6"),
    "en/graph/disambig_tid.int": (102, "9ad87cc166d0998f08f758f47a6223a120dfffcbee805c4849c3aa5e6bb3c0fc"),
    "en/graph/HCLr.fst": (22416994, "5caafba3081e1646545ac6bff0dd7a318e53dcbdc86f237909ce1d2ac1293d34"),
    "en/graph/Gr.fst": (24013795, "023c8b7e30704a9e37765c635c252e608a02f361235bf94abdcf2a5225d85b20"),
    "en/graph/phones/word_boundary.int": (1761, "da199d9c991e0e84681ddbb34627b915b26302d50a8fdaa23c51e2bc3a50b5c3"),
    "en/conf/model.conf": (290, "8f14cb1eeb07c762c371db648c6be688d347236155ca0f64fb13b6567a8ce81f"),
    "en/conf/mfcc.conf": (131, "1e2228006d01d805ad1c267fee9f79709ca87ac51bd82b0e3f5c69ba543f0fc4"),
    "en/ivector/splice.conf": (35, "9f0c5f7c82d18eaf25d8bce470efa9f7741f88411fe428774bc0a9bb69a24756"),
    "en/ivector/final.dubm": (168048, "8c5d7dd69d2122313baaf19f61f35dd3fa18b70c62ac0687e311e1c46e6daca7"),
    "en/ivector/global_cmvn.stats": (1080, "33be09afcc80059847a275c3d043b51f1ab954c7c2438ddbbf4745e8ba144ff9"),
    "en/ivector/final.ie": (8288887, "3f37faf90c375b9e4740b569398b5829ed9cc07d19be6d441f72c3b71d7efcc6"),
    "en/ivector/online_cmvn.conf": (95, "a2f3571754b64297cb7efb2e7ca3df61995c5a45fcbb97188f90613552bb2dfe"),
    "en/ivector/final.mat": (44975, "ddd83586dc5f928cda8738b922c85ffe38fc789cb5f9151a712ca12f37265382"),
    "en/README": (199, "c0cf286e4f7783306c5f6469b37db69228fb16803b03cae661edb2d7bba64ebb"),
}


def location(base):
    """Use only the app's data directory. Never load a library named in config."""
    require(base.is_absolute() and base.resolve(strict=True) == base)
    safe(base, True)
    parent = base / "models"
    if os.path.lexists(parent):
        safe(parent, True)
    return parent / NAME


def _open_file(path):
    if os.name != "nt":
        return path.open("rb")
    # Deny writes and replacement for as long as native code uses the pack.
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt
    kernel = c.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE)
    create.restype = w.HANDLE
    handle = create(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
    if handle == w.HANDLE(-1).value:
        raise OSError("Voice file unavailable")
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        kernel.CloseHandle(w.HANDLE(handle))
        raise
    return os.fdopen(fd, "rb")


@contextmanager
def verified(folder):
    """Validate every file, reject links, duplicates and additions before loading the DLL."""
    with ExitStack() as stack:
        todo = [safe(folder, True)]
        seen = set()
        while todo:
            directory = todo.pop()
            for item in directory.iterdir():
                name = item.relative_to(folder).as_posix()
                if name not in FILES:
                    require(any(k.startswith(name + "/") for k in FILES))
                    todo.append(safe(item, True))
                    continue
                size, digest = FILES[name]
                require(name not in seen and safe(item).stat().st_size == size)
                reader = stack.enter_context(_open_file(item))
                require(os.fstat(reader.fileno()).st_nlink == 1)
                require(sha256(reader.read(size + 1)).hexdigest() == digest)
                seen.add(name)
        require(seen == FILES.keys())
        yield folder


def _download(url, size, cancelled, progress):
    from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler
    from time import monotonic

    class FixedOrigin(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("Unexpected redirect")

    deadline = monotonic() + 180
    client = build_opener(ProxyHandler({}), FixedOrigin())
    output = BytesIO()
    with client.open(url, timeout=18) as response:
        require(response.status == 200 and response.geturl() == url)
        while output.tell() <= size:
            require(not cancelled.is_set() and monotonic() < deadline)
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            output.write(chunk)
            progress(len(chunk))
    return output.getvalue()


def install(base, cancelled, progress):
    """User-initiated only. Extract known files by their pinned names into a new directory."""
    folder = location(base)
    if os.path.lexists(folder):
        with verified(folder):
            return
    folder.parent.mkdir(exist_ok=True)
    require(location(base) == folder)
    with TemporaryDirectory(prefix="speech-", dir=folder.parent) as temporary:
        stage = Path(temporary) / "pack"
        stage.mkdir()
        for index, (url, size, digest) in enumerate(SOURCES):
            require(not cancelled.is_set())
            raw = _download(url, size, cancelled, progress)
            require(len(raw) == size and sha256(raw).hexdigest() == digest)
            with ZipFile(BytesIO(raw)) as archive:
                for name, (length, pin) in FILES.items():
                    if name.startswith("en/") != bool(index):
                        continue
                    require(not cancelled.is_set())
                    source = ("vosk-model-small-en-us-0.15/" + name[3:] if index else "vosk/" + name)
                    require(archive.getinfo(source).file_size == length)
                    data = archive.read(source)
                    require(sha256(data).hexdigest() == pin)
                    path = stage / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    put(path, data)
            del raw
        with verified(stage):
            pass
        require(not cancelled.is_set() and location(base) == folder and not os.path.lexists(folder))
        stage.rename(folder)
