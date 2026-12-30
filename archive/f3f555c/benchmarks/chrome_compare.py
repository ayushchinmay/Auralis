"""Measure the closed-loop panel monitor with two verified wheels on private desktops."""
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.chrome_watch import score
from benchmarks.linux_lab import check
from skyfall.audit import branch


def trial(version):
    name = f"open_computer_use-{version}-py3-none-any.whl"
    hashes = Path(f"docs/SHA256SUMS-{version}.txt").read_text(encoding="ascii").splitlines()
    digest, = [line.split()[0] for line in hashes if line.split()[1] == name]
    data = (Path("artifacts/distributions")/name).read_bytes()
    check(sha256(data).hexdigest() == digest, "wrong wheel")
    with TemporaryDirectory(dir="artifacts/runs") as tmp, ZipFile(io.BytesIO(data)) as z:
        root = Path(tmp).resolve()
        for member in z.namelist():
            if member.startswith("skyfall/"):
                path = Path(member)
                check(path.parent == Path("skyfall") and path.suffix in (".py", ".cs", ".json"), "wheel layout")
                z.extract(member, root)
        (root/"benchmarks").mkdir()
        for module in ("__init__", "chrome_lab", "chrome_links", "chrome_watch", "linux_lab"):
            file = Path("benchmarks")/(module+".py")
            (root/file).write_bytes(file.read_bytes())
        (root/"config.yaml").write_bytes(Path("config.yaml").read_bytes())
        result = subprocess.run([sys.executable, "-B", "-m", "benchmarks.chrome_lab", "--watch"],
                                cwd=root, timeout=90, stdout=subprocess.PIPE, check=True)
        run = json.loads(result.stdout)
        return dict(version=version, wheel_sha256=digest, summary=score(run), **run)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    Path("artifacts/runs").mkdir(exist_ok=True, parents=True)
    for version in ("0.54.0", "0.55.0"):
        print(json.dumps(trial(version), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
