"""Build a single Debian installer without maintainer scripts or root access."""
import gzip
from hashlib import sha256
import io
from pathlib import Path
import tarfile

from build_setup import load_release


def archive(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for path, data in sorted(files.items()):
            info = tarfile.TarInfo("./" + path)
            info.size = len(data)
            info.mode = 0o644
            info.uname = info.gname = "root"
            tar.addfile(info, io.BytesIO(data))
    return gzip.compress(stream.getvalue(), mtime=0)


def member(name, data):
    header = f"{name:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n".encode()
    assert len(header) == 60
    return header + data + b"\n" * (len(data) % 2)


def build():
    release = load_release()
    version = release["version"]
    control = f"""Package: open-computer-use
Version: {version}
Section: utils
Priority: optional
Architecture: all
Maintainer: Open Computer Use contributors <noreply@users.noreply.github.com>
Depends: python3 (>= 3.11), python3-tk, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, gir1.2-atspi-2.0, python3-xlib, libxi6, libx11-6, poppler-utils, ffmpeg
Description: Local desktop assistant with accessibility guidance
"""
    base = "usr/lib/open-computer-use/"
    files = {base + "skyfall/" + name: data.encode() for name, data in release["files"].items()
             if name.endswith((".py", ".json"))}
    files[base + "config.yaml"] = release["config"].encode()
    files[base + "start.py"] = Path("install/linux_desktop.py").read_bytes()
    files["usr/share/applications/open-computer-use.desktop"] = b"""[Desktop Entry]
Type=Application
Name=Open Computer Use
Comment=Find controls and practice desktop navigation
Exec=/usr/bin/python3 -I -B /usr/lib/open-computer-use/start.py
Icon=input-mouse
Terminal=false
Categories=Utility;Accessibility;
"""
    blob = (b"!<arch>\n" + member("debian-binary", b"2.0\n")
            + member("control.tar.gz", archive({"control": control.encode()}))
            + member("data.tar.gz", archive(files)))
    dest = Path(f"artifacts/distributions/open-computer-use_{version}_all.deb")
    if not dest.exists():
        with dest.open("xb") as handle:
            handle.write(blob)
    if dest.read_bytes() != blob:
        raise FileExistsError("Choose a new package version.")
    print(dest, sha256(blob).hexdigest())


if __name__ == "__main__":
    build()
