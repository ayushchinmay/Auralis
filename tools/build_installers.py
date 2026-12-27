"""Package the verified setup programs and matching bootstrap scripts."""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_setup import load_release


def build(*, windows_only=False):
    version = load_release()["version"]
    base = f"Open-Computer-Use-{version}"
    dist = Path("artifacts/distributions")
    for platform, script in (("Windows-x64", "Install.ps1"), ("Linux", "install.sh")):
        if windows_only and platform != "Windows-x64":
            continue
        files = [(dist / (base + "-Setup.pyw"))]
        if platform == "Windows-x64":
            files.append(dist / (base + "-Windows-x64-Setup.exe"))
        payload = {p.name: p.read_bytes() for p in files}
        payload[script] = (Path("install") / script).read_bytes().replace(b"\r\n", b"\n")
        if f"version={version}" not in payload[script].decode().replace(" ", "").replace("'", ""):
            raise ValueError("Installer version mismatch")
        payload["Start here.md"] = Path("docs/setup.md").read_bytes()
        payload["SHA256SUMS.txt"] = "".join(
            f"{sha256(data).hexdigest()}  {name}\n" for name, data in payload.items()
        ).encode()
        output = dist / f"{base}-{platform}.zip"
        if not output.exists():
            with ZipFile(output, "x") as archive:
                for name, data in payload.items():
                    archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        with ZipFile(output) as archive:
            if archive.namelist() != list(payload) or any(
                    archive.read(name) != data for name, data in payload.items()):
                raise ValueError("Existing bundle differs from build inputs")
        print(output, sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows-only", action="store_true")
    build(windows_only=parser.parse_args().windows_only)
