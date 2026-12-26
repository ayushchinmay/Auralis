"""Build a per-user Windows installer from the local wheel and a pinned CPython archive."""
import ast
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from build_setup import entrypoint, load_release

SOURCE = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.zip"
DIGEST = "3cc72b5a42e613a1927f9fcf8c595760164fb488ec86db37bda4d6c6f0e75d6e"
MANIFEST = """<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
<requestedExecutionLevel level="asInvoker" uiAccess="false"/>
</requestedPrivileges></security></trustInfo></assembly>"""


def runtime():
    archive = Path("artifacts/runs", SOURCE.split("/")[-1]).read_bytes()
    if sha256(archive).hexdigest() != DIGEST:
        raise ValueError("CPython archive mismatch")
    files = {}
    with ZipFile(io.BytesIO(archive)) as z:
        for name in z.namelist():
            if name.startswith(("Doc/", "include/", "libs/", "Lib/site-packages/", "Lib/venv/",
                                "Lib/ensurepip/", "Lib/idlelib/", "Lib/turtledemo/")) or name == "__install__.json":
                continue
            if not re.fullmatch(r"[a-zA-Z0-9_+./-]+", name) or ".." in name or name.startswith("/"):
                raise ValueError("Unsafe archive name")
            files[name] = z.read(name)
    return files


def compile_host(folder, target, resources, installer=False):
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    program = folder / target
    args = [str(framework/"csc.exe"), "/nologo", "/noconfig", "/target:winexe", "/platform:x64",
            "/optimize+", "/win32manifest:app.manifest", "/out:" + target,
            "/r:System.dll", "/r:System.Core.dll", "/r:System.Windows.Forms.dll",
            "/r:System.IO.Compression.dll"]
    if installer:
        args.append("/define:SETUP")
    for name, data in resources.items():
        (folder/name).write_bytes(data)
        args.append(f"/resource:{name},{name},private")
    subprocess.run([*args, str(Path("tools/WindowsHost.cs").resolve())], cwd=folder, check=True)
    return program.read_bytes()


def build():
    release = load_release()
    version = release["version"]
    directory = Path("artifacts/distributions")
    output = directory / f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
    if output.exists():
        raise FileExistsError("Refusing to replace an existing installer.")
    files = runtime()
    with TemporaryDirectory(dir=directory) as tmp:
        folder = Path(tmp).resolve()
        (folder/"app.manifest").write_text(MANIFEST, encoding="ascii")
        start, = [ast.literal_eval(node.value) for node in ast.parse(release["files"]["maintenance.py"]).body
                  if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                  and node.targets[0].id == "START"]
        hashes = {name: sha256(blob).hexdigest() for name, blob in files.items()}
        manifest = {f"runtime/{k}": v for k, v in hashes.items()}
        manifest.update({"skyfall/" + k: sha256(v.encode()).hexdigest() for k, v in release["files"].items()})
        manifest["Open Computer Use.pyw"] = sha256(start.encode()).hexdigest()
        content = "".join(f"{v} {k}\n" for k, v in sorted(manifest.items())).encode()
        app = compile_host(folder, "Open Computer Use.exe", {"manifest": content})
        release.update(runtime=hashes, windows_launcher=sha256(app).hexdigest())
        buf = io.BytesIO()
        with ZipFile(buf, "w") as payload:
            for name, data in files.items():
                payload.writestr(ZipInfo("runtime/" + name), data, compress_type=ZIP_DEFLATED)
            payload.writestr(ZipInfo("Open Computer Use.exe"), app, compress_type=ZIP_DEFLATED)
            payload.writestr(ZipInfo("Setup.pyw"), entrypoint(release), compress_type=ZIP_DEFLATED)
        blob = buf.getvalue()
        exe = compile_host(folder, "Setup.exe", {"payload": blob, "checksum": sha256(blob).hexdigest().encode()},
                           installer=True)
        with output.open("xb") as stream:
            stream.write(exe)
        print(output, len(exe), sha256(exe).hexdigest())


if __name__ == "__main__":
    build()
