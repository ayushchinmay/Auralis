"""Offline check of a Windows release against its committed hashes and build inputs.

Run from a clean checkout of the release commit. Does not run the installer,
extract files to disk, sign code, contact GitHub or access credentials.
"""
import ast
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import unpack_from
import subprocess
import sys
from zipfile import ZipFile

from build_setup import entrypoint, load_release
from build_windows import runtime


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def verify_payload(image, release, bridges):
    """Check the embedded resource without loading the executable as an assembly."""
    files = runtime()
    with ZipFile(BytesIO(image)) as archive:
        names = [f"runtime/{path}" for path in files]
        names.extend(f"runtime/bridges/{name}.exe" for name in bridges)
        names.extend(["Open Computer Use.exe", "Setup.pyw"])
        require(archive.namelist() == names, "Missing, duplicate, unexpected or reordered payload member")
        start = archive.infolist()[0].header_offset
        end = image.rfind(b"PK\x05\x06") + 22
        require(image.startswith(b"MZ") and 4 <= start < end <= len(image) and not archive.comment and
                unpack_from("<I", image, start-4)[0] == end-start and
                digest(image[start:end]).encode() in image[end:], "Windows resource checksum mismatch")
        for name, data in files.items():
            require(archive.read("runtime/" + name) == data, "Bundled runtime differs from pinned archives")
        pins = {}
        for name in bridges:
            path = f"bridges/{name}.exe"
            data = archive.read("runtime/" + path)
            require(data.startswith(b"MZ") and len(data) <= 2**20, "Invalid Windows helper")
            files[path] = data
            pins[name] = digest(data)
        sources = dict(release["files"])
        require(sources["windows.py"].count("_BUNDLED = {}") == 1, "Unexpected helper table")
        sources["windows.py"] = sources["windows.py"].replace("_BUNDLED = {}", f"_BUNDLED = {pins!r}")
        launcher = archive.read("Open Computer Use.exe")
        hashes = {path: digest(blob) for path, blob in files.items()}
        expected = dict(release, files=sources, runtime=hashes, windows_launcher=digest(launcher))
        require(archive.read("Setup.pyw") == entrypoint(expected), "Installed setup differs from build inputs")
        start_script, = [ast.literal_eval(node.value) for node in ast.parse(sources["maintenance.py"]).body
                         if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                         and node.targets[0].id == "START"]
        manifest = {f"runtime/{k}": v for k, v in hashes.items()}
        manifest.update({"skyfall/" + k: digest(v.encode()) for k, v in sources.items()})
        manifest["Open Computer Use.pyw"] = digest(start_script.encode())
        data = "".join(f"{v} {k}\n" for k, v in sorted(manifest.items())).encode()
        require(launcher.startswith(b"MZ") and data in launcher, "Installed launcher manifest mismatch")
        print(f"Checked {len(names)} payload entries, {len(pins)} helper pins and {len(sources)} source files.")


def main():
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args]).decode().strip()

    require(not git("status", "--porcelain"), "Verify a clean checkout")
    release = load_release()
    v = release["version"]
    base = f"Open-Computer-Use-{v}"
    names = [f"open_computer_use-{v}-py3-none-any.whl", base + "-Setup.pyw", base + "-Setup.zip",
             base + "-Windows-x64-Setup.exe", base + "-Windows-x64.zip"]
    root = Path("artifacts/distributions")
    products = [(root / name).read_bytes() for name in names]
    hashes = [digest(data) + "  " + name for data, name in zip(products, names)]
    require(git("show", f"HEAD:docs/SHA256SUMS-{v}.txt").splitlines() == hashes, "Release checksum mismatch")
    require(products[1] == entrypoint(release), "Setup differs from checkout")
    with ZipFile(BytesIO(products[4])) as bundle:
        require(bundle.read(names[3]) == products[3], "Bundled installer differs from standalone installer")
    sys.path.insert(0, str(Path.cwd()))
    from skyfall.windows import BUNDLE_NAMES
    verify_payload(products[3], release, BUNDLE_NAMES)
    print(git("rev-parse", "HEAD"), hashes[3])


if __name__ == "__main__":
    main()
