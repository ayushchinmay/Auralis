"""Compare local vision with letter constraints on fresh real Chromium renders.

No guest is needed for this diagnostic. The independent answer key comes from
the HTML generator, never from the observation supplied to the model.
"""
import argparse
import base64
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from PIL import Image
from benchmarks.guest_practice import check_page, exercise, export
from skyfall.agent import Agent
from skyfall.ollama import ModelStop
from skyfall.reasoning import SYSTEM, filter_image
from skyfall.scope import scope


def render(folder, seed, width):
    exe = shutil.which("chrome.exe") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    path = folder / "pages" / f"trial-{seed}.html"
    target = folder / f"frame-{seed}.png"
    subprocess.run([exe, "--headless", "--disable-gpu", "--disable-background-networking",
                    "--no-first-run", "--disable-sync", "--force-device-scale-factor=1",
                    f"--window-size={width},800", "--user-data-dir=" + str(folder / "profile"),
                    "--screenshot=" + str(target), path.as_uri()],
                   capture_output=True, timeout=45, check=True)
    with Image.open(target) as source:
        image = source.convert("RGB")
    check_page(image, seed, fresh=True)
    with io.BytesIO() as buf:
        image.save(buf, "JPEG", quality=90)
        return base64.b64encode(buf.getvalue()).decode()


def run(seed, pairs):
    agent = Agent()
    try:
        with ModelStop() as stop:
            for start in range(seed, seed + 2 * pairs, 2):
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                    folder = Path(tmp).resolve()
                    export(folder / "pages", start, fresh=True)
                    for n, width in ((start, 1280), (start + 1, 1080)):
                        stop.check()
                        frame = render(folder, n, width)
                        for question, expected in exercise(n, fresh=True)[1][4:]:
                            stop.check()
                            goal = question + " Give only the answer, one word or number."
                            t0 = time.monotonic()
                            baseline = agent.chat(SYSTEM, goal, image=frame, tokens=100)
                            t1 = time.monotonic()
                            choice = None
                            if scope(agent, question) == "filter":
                                choice = filter_image(agent, frame, question, stop)
                            t2 = time.monotonic()
                            print(json.dumps(dict(
                                seed=n, width=width, expected=expected, question=question,
                                direct=baseline.strip().rstrip(".").casefold() == expected.casefold(),
                                checked=(choice or baseline).strip().rstrip(".").casefold() == expected.casefold(),
                                matched=bool(choice), direct_s=round(t1-t0, 2),
                                checked_s=round(t2-t1 + (0 if choice else t1-t0), 2)
                            )), flush=True)
    finally:
        agent.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--pairs", type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    if not 0 <= args.seed <= 2**32 - 2 * args.pairs:
        parser.error("seed outside supported range")
    run(args.seed, args.pairs)
