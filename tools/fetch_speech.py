"""Download fixed, checksum-pinned Windows CPU speech assets for packaging."""
from hashlib import file_digest
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen

REVISION = "3282a6e32885b431c1543d58c7710e6e3412eac0"


def source(name, digest):
    if name.endswith(".whl"):
        package, version, _ = name.split("-", 2)
        with urlopen(f"https://pypi.org/pypi/{package}/{version}/json", timeout=30) as reply:
            link, = (item["url"] for item in json.load(reply)["urls"]
                     if item["filename"] == name and item["digests"]["sha256"] == digest)
        if urlsplit(link).hostname != "files.pythonhosted.org" or urlsplit(link).scheme != "https":
            raise ValueError("Unexpected wheel host")
        return link
    return f"https://huggingface.co/mldecode/parakeet-ultra-onnx-int8/resolve/{REVISION}/{name}"


def main():
    folder = Path("artifacts/runs/parakeet-cpu")
    folder.mkdir(parents=True, exist_ok=True)
    for name, digest in run_path("skyfall/parakeet_cpu.py")["PACK"].items():
        dest = folder / name
        with TemporaryDirectory(dir=folder) as temp:
            path = dest if dest.exists() else Path(temp) / name
            if path != dest:
                with urlopen(source(name, digest), timeout=90) as reply, path.open("xb") as out:
                    while chunk := reply.read(1024 * 1024):
                        if out.tell() + len(chunk) > 620_000_000:
                            raise ValueError("Speech asset too large")
                        out.write(chunk)
            with path.open("rb") as data:
                if file_digest(data, "sha256").hexdigest() != digest:
                    raise ValueError(f"Invalid speech asset {name}")
            if path != dest:
                path.rename(dest)
        print("Verified", name)


if __name__ == "__main__":
    main()
