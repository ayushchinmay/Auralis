"""Build read-only Python media from the local 3.14 Windows runtime. No app import."""
from pathlib import Path
from shutil import copyfile
import sys
import zipfile

if sys.version_info[:2] != (3, 14) or sys.platform != "win32":
    raise SystemExit("Expected Windows Python 3.14")
root = Path(sys.executable).parent
out = Path("build/route")
out.mkdir(parents=True, exist_ok=True)
files = ["python314.zip", "app.zip", "python314._pth", "check.py"]
for directory, names in [
    (root, "python.exe python3.dll python314.dll vcruntime140.dll vcruntime140_1.dll zlib.dll msvcp140.dll"),
    (root / "Library/bin", "ffi-8.dll ffi.dll libcrypto-3-x64.dll libssl-3-x64.dll"),
    (root / "DLLs", "_asyncio.pyd _overlapped.pyd _zstd.pyd _ctypes.pyd _decimal.pyd _hashlib.pyd _socket.pyd _ssl.pyd select.pyd _queue.pyd _uuid.pyd unicodedata.pyd _bz2.pyd _lzma.pyd _wmi.pyd pyexpat.pyd"),
]:
    for name in names.split():
        copyfile(directory / name, out / name)
        files.append(name)
(out / "python314._pth").write_text(".\npython314.zip\napp.zip\n", encoding="ascii")
copyfile("benchmarks/guest_smoke.py", out / "check.py")
lib = root / "Lib"
with zipfile.ZipFile(out / "python314.zip", "w") as archive:
    for entry in lib.iterdir():
        if entry.name in {"site-packages", "test", "idlelib", "ensurepip", "venv", "turtledemo"}:
            continue
        for path in entry.rglob("*.py") if entry.is_dir() else [entry]:
            if path.suffix == ".py" and "tests" not in path.parts:
                archive.write(path, path.relative_to(lib))
with zipfile.ZipFile(out / "app.zip", "w") as archive:
    for path in Path("skyfall").glob("*.py"):
        archive.write(path)
    for path in Path("tests").glob("test_compound*.py"):
        archive.write(path, path.name)
(out / "manifest.txt").write_text("\n".join(files), encoding="ascii")
