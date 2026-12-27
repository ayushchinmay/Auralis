"""Exercise the actual Debian payload without installing anything system-wide."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from benchmarks.setup_lab import DRIVER, private_x11, branch, check


def main():
    if os.geteuid() == 0 or not branch().startswith("lab/"):
        raise SystemExit("Use an unprivileged Linux lab account.")
    package = Path("artifacts/distributions/open-computer-use_0.66.0_all.deb").resolve(strict=True)
    with TemporaryDirectory() as directory, private_x11():
        home = Path(directory)
        tree = home / "tree"
        subprocess.run(["dpkg-deb", "--info", package], check=True)
        subprocess.run(["dpkg-deb", "--extract", package, tree], check=True)
        entry = (tree / "usr/share/applications/open-computer-use.desktop").read_text()
        script = tree / "usr/lib/open-computer-use/start.py"
        check("Exec=/usr/bin/python3 -I -B /usr/lib/open-computer-use/start.py\n" in entry
              and "Terminal=false" in entry, "launcher")
        profile = home / ".open-computer-use"
        subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", DRIVER, script, "seed-reminder", profile],
                       cwd=home, env=dict(os.environ, HOME=str(home)), check=True, timeout=35)
        check((profile / "data/config.yaml").read_bytes() == script.with_name("config.yaml").read_bytes(),
              "profile defaults")
        print("Verified desktop launcher, packaged panel and user profile.")


if __name__ == "__main__":
    main()
