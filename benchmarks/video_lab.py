"""Generated silent H.264 fixtures for comparing paused frame selection."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks.linux_lab import check
from skyfall.audit import branch


def fixture(color="red", first=360, fps=30, count=30):
    source = f"color=c=black:s=320x180:r={fps}"
    window = f"between(n,{first},{first+count-1})"
    filters = (f"drawbox=x=4:y=4:w=70:h=40:color={color}:t=fill,"
               f"drawbox=color={color}:t=fill:enable='{window}',"
               "drawbox=x=236:y=8:w=76:h=28:color=white:t=fill")
    # The small colored patch is a decoy. The white marker also verifies orientation.
    with TemporaryDirectory() as tmp:
        target = Path(tmp)/"test.mp4"
        subprocess.run(["/usr/bin/ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source,
                           "-vf", filters, "-frames:v", str(first+count+fps), "-an", "-threads", "1",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                           str(target)], check=True, timeout=15)
        return target.read_bytes()


def windows_fixture(path):
    from hashlib import sha256
    raw = Path(path).read_bytes()
    check(sha256(raw).hexdigest() == "82d8c2779aa71720055d22cbd037daa254108a61929122a34f0a71d61e2f1210",
          "synthetic clip required")
    return raw


def main():
    from contextlib import nullcontext
    from hashlib import sha256
    import os
    import time
    import tkinter as tk
    from unittest.mock import patch
    from benchmarks.chart_lab import reference
    from benchmarks.linux_lab import private_x11
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.panel import Panel
    from skyfall.session import Session
    from skyfall.video import TASK

    check(branch().startswith("lab/"), "lab only")
    windows = os.name == "nt"
    if windows:
        raw = windows_fixture(sys.argv[1])
        task, refs = "In QuickTime, go to the frame where the screen turns red.", {}
    else:
        task, refs = reference(Path("everyday.json").read_bytes(), "quicktime-scrub", TASK)
        raw = fixture()
    with nullcontext() if windows else private_x11(), TemporaryDirectory() as tmp:
        folder = Path(tmp)/"private"
        folder.mkdir(mode=0o700)
        source = folder/"Generated.mp4"
        source.write_bytes(raw)
        session = Session(load_config(Path("config.yaml")), Run())
        session.config["ollama"]["panel_inventory"] = False
        panel = Panel(tk.Tk(), session)
        if windows:
            panel.root.withdraw()
        panel.root.update()

        def wait():
            deadline = time.monotonic()+15
            while dialog.busy:
                panel.root.update()
                time.sleep(.004)
                check(time.monotonic() < deadline, "timeout")
            panel.root.update()

        times = []
        with patch("tkinter.filedialog.askopenfilename", return_value=str(source)):
            for _ in range(3):
                panel.text.set(task)
                start = time.perf_counter()
                dialog = panel.preview_request()
                dialog.pick.invoke()
                wait()
                times.append(round(1000*(time.perf_counter()-start), 1))
                check(dialog.frame is not None, dialog.status["text"])
                check((dialog.frame.number, dialog.frame.ms) == (360, 12000)
                      and "00:12.000" in dialog.status["text"], "time")
                for y in (90, 160):
                    r, g, b = dialog.image.get(255, y)
                    check(r > 220 and max(g,b) < 25, "red")
                check(min(dialog.image.get(255, 18)) > 225, "orientation")
                time.sleep(.08)
                panel.root.update()
                check(dialog.frame.number == 360, "paused")
                dialog.prev.invoke()
                wait()
                check(dialog.frame.number == 359 and max(dialog.image.get(160, 90)) < 20, "previous")
                dialog.next.invoke()
                wait()
                check(dialog.frame == dialog.match, "next")
                dialog.close()
            if not windows:
                for color, first, fps, count in (("blue", 73, 24, 1), ("green", 17, 25, 3), ("red", 49, 30, 0)):
                    source.write_bytes(fixture(color, first, fps, count))
                    dialog = panel.open_video(color)
                    dialog.pick.invoke()
                    wait()
                    if count:
                        check(dialog.frame and dialog.frame.number == first and
                              dialog.frame.ms == round(first*1000/fps), dialog.status["text"])
                    else:
                        check(dialog.frame is None and "No dominant" in dialog.status["text"], "decoy")
                    dialog.close()
                source.write_bytes(raw)
            dialog = panel.open_video()
            dialog.pick.invoke()
            dialog.cancel()
            wait()
            check(dialog.image is dialog.raw is dialog.frame is None, "late result")
            dialog.close()
        check(list(folder.iterdir()) == [source] and source.read_bytes() == raw, "file changed")
        check("Generated.mp4" not in str(session.run.events), "filename logged")
        panel.close()
        session.close()
        print(json.dumps(dict(reference=refs, preview_ms=times, frame_index=360, ms=12000,
                              fixture_sha256=sha256(raw).hexdigest(), stepped=True, cancelled=True,
                              extra_cases=[] if windows else ["blue_single", "green", "decoy"])))


if __name__ == "__main__":
    main()
