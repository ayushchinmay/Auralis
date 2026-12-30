"""Build from a fresh directory so stale build timestamps cannot hide source changes."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
from zipfile import ZipFile


def main():
    directory = Path("artifacts/distributions")
    directory.mkdir(parents=True, exist_ok=True)
    project = Path("pyproject.toml").read_bytes()
    version = tomllib.loads(project.decode())["project"]["version"]
    name = f"open_computer_use-{version}-py3-none-any.whl"
    files = {p.as_posix(): p.read_bytes() for p in Path("skyfall").iterdir()
             if p.is_file() and p.suffix in (".py", ".cs", ".json")}
    # These sources are pinned byte-for-byte in the installer. Git enforces
    # LF on checkout, so a CRLF working copy would fail clean-clone checks.
    if any(b"\r\n" in data for data in files.values()):
        raise ValueError("Use LF line endings for packaged sources, as specified in .gitattributes")
    with TemporaryDirectory(dir=directory) as folder:
        root = Path(folder).resolve()
        (root/"skyfall").mkdir()
        (root/"pyproject.toml").write_bytes(project)
        for path, data in files.items():
            (root/path).write_bytes(data)
        subprocess.run([sys.executable, "-I", "-B", "-m", "pip", "wheel", "--no-index", "--no-deps",
                        "--no-cache-dir", "--disable-pip-version-check", "--no-build-isolation",
                        "--wheel-dir", ".", "."], cwd=root, check=True)
        with ZipFile(root/name) as wheel:
            names = wheel.namelist()
            if (len(set(names)) != len(names) or wheel.testzip()
                    or {p: wheel.read(p) for p in names if p.startswith("skyfall/")} != files):
                raise RuntimeError("Wheel content differs from source")
        data = (root/name).read_bytes()
        target = directory/name
        if target.exists():
            if target.read_bytes() != data:
                raise FileExistsError("Choose a new version or move the old wheel before rebuilding")
        else:
            with target.open("xb") as out:
                out.write(data)
        print("Verified", len(files), "package files")
        print(sha256(data).hexdigest())


if __name__ == "__main__":
    main()
