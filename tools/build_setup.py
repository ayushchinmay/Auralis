"""Produce one offline per-user setup program from a verified local wheel."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import tomllib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import zlib


def load_release():
    directory = Path("artifacts/distributions")
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
    package = Path("skyfall")
    files = {p.name: p.read_bytes() for p in sorted(package.iterdir())
             if p.suffix in (".py", ".cs", ".json") and p.is_file()}
    with ZipFile(directory / f"open_computer_use-{version}-py3-none-any.whl") as wheel:
        if wheel.testzip() or files != {p[8:]: wheel.read(p) for p in wheel.namelist() if p.startswith("skyfall/")}:
            raise ValueError("Verify wheel contents before packaging")
    release = dict(version=version, config=Path("config.yaml").read_text(encoding="utf8"),
                   files={k: v.decode() for k, v in files.items()})
    return release


def entrypoint(release):
    data = zlib.compress(json.dumps(release, sort_keys=True).encode(), 9)
    program = ("import sys\nif not sys.flags.isolated and sys.path:\n    del sys.path[0]\n"
               + release["files"]["maintenance.py"]
               + "\nif __name__ == '__main__':\n    try:\n"
               + f"        setup({base64.b64encode(data)!r}, '{sha256(data).hexdigest()}')\n"
               + "    except (OSError, ValueError, KeyError, TypeError, ImportError, zlib.error) as exc:\n"
               + "        if sys.stderr is None:\n"
               + "            from tkinter import messagebox\n"
               + "            messagebox.showerror('Setup stopped', str(exc))\n"
               + "        else:\n            print(str(exc), file=sys.stderr)\n"
               + "        raise SystemExit(2)\n").encode()
    compile(program, "<Open Computer Use Setup>", "exec")
    return program


def build():
    release = load_release()
    version = release["version"]
    program = entrypoint(release)
    directory = Path("artifacts/distributions")
    dest = directory / f"Open-Computer-Use-{version}-Setup.pyw"
    if not dest.exists():
        with dest.open("xb") as handle:
            handle.write(program)
    if dest.read_bytes() != program:
        raise FileExistsError("Choose a new version for changed setup contents")
    digest = sha256(program).hexdigest()
    print(dest, len(program), digest)
    bundle = dest.with_suffix(".zip")
    files = {dest.name: program, "Start here.md": Path("docs/setup.md").read_bytes(),
             "SHA256SUMS.txt": f"{digest}  {dest.name}\n".encode()}
    if not bundle.exists():
        with ZipFile(bundle, "x") as archive:
            for name, data in files.items():
                archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(bundle) as archive:
        if archive.testzip() or archive.namelist() != list(files) or any(
                archive.read(name) != data for name, data in files.items()):
            raise FileExistsError("Bundle verification failed. Inspect existing artifacts.")
    print(bundle, bundle.stat().st_size, sha256(bundle.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
