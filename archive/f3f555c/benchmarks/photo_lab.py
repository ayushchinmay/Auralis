"""Reproduce the public photo task in fresh temporary folders. Never accepts a user path."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time

from benchmarks.linux_lab import check, private_x11
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import DispatchGuard, input_boundary
from skyfall.ollama import ProbeError
from skyfall.photos import PhotoSession, check_count
from skyfall.router import elapsed
from skyfall.session import Session


TASK = "Rename the five files in osd-compare/photos to trip-1 to trip-5, keeping their extensions."
REVISION = "352feb01e997fd24257c2d063b8236ec1bac2302"
NAMES = ("IMG_0412.jpg", "IMG_0413.jpg", "IMG_0415.png", "IMG_0420.jpg", "IMG_0421.png")


def setup(root):
    """Synthetic 960 x 640 landscapes, in the public mix of three JPEGs and two PNGs."""
    from PIL import Image, ImageDraw

    folder = root / "osd-compare" / "photos"
    folder.mkdir(parents=True)
    for i, name in enumerate(NAMES):
        horizon, x, y = 430+i*12, 200+i*130, 150+i*25
        image = Image.new("RGB", (960, 640), (60+i*20, 130-i*10, 70))
        draw = ImageDraw.Draw(image)
        for h in range(horizon):
            step = int(h*100/horizon)
            draw.line((0, h, 959, h), (30+i*28+step, 85+step, 120+i*8+step))
        draw.ellipse((x-60, y-60, x+60, y+60), fill=(255, 220, 90+i*25))
        with (folder/name).open("xb") as file:
            image.save(file, format="JPEG" if name.endswith("jpg") else "PNG", quality=85)
    return folder


def contents(folder):
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


def matches(original, current):
    """Independent of the planner and its order. Require all five distinct originals."""
    if len(current) != 5:
        return False
    numbers = set()
    for name in current:
        match = re.fullmatch(r"trip-([1-5])\.[A-Za-z0-9]+", name)
        if not match:
            return False
        numbers.add(match[1])
    def pairs(data):
        return sorted((digest, Path(name).suffix) for name, digest in data.items())
    return len(numbers) == 5 and pairs(original) == pairs(current)


@contextmanager
def environment():
    if os.name == "nt":
        yield lambda: DispatchGuard(input_boundary())
        return
    from skyfall.linux_input import X11Boundary, X11Guard
    import tkinter as tk

    with private_x11():
        root = tk.Tk()
        try:
            root.update()
            root.focus_force()
            root.update()
            yield lambda: X11Guard(X11Boundary(panel=root.winfo_id()))
        finally:
            root.destroy()


def trial(root, app, boundary, ai):
    folder = setup(root)
    original = contents(folder)
    check(set(original) == set(NAMES) and len(set(original.values())) == 5, "fixture")
    session = PhotoSession(app.config["safety"])
    vote_ms = None
    def vote(num):
        nonlocal vote_ms
        tick = time.perf_counter_ns()
        result = app._infer(lambda router: check_count(router, num))
        vote_ms = elapsed(tick)
        return result

    polls = []
    stop, ready, go = Event(), Event(), Event()

    def observe():
        ready.set()
        go.wait()
        while not stop.wait(.250):
            tick = elapsed(start)
            try:
                data = contents(folder)
                passed = matches(original, data)
            except OSError:
                passed = False
            polls.append([tick, passed])
            if passed or tick >= 180000:
                return

    observer = Thread(target=observe, daemon=True)
    observer.start()
    ready.wait()
    status = "verified"
    start = time.perf_counter_ns()
    go.set()
    try:
        review = session.preview(folder, TASK, check=vote if ai else None)
        check(review.folder == folder and all(m.source in NAMES for m in review.moves), "grant")
        with boundary() as guard:
            session.confirm(review, guard)
        verified_ms = elapsed(start)
        observer.join(1)
    except ProbeError as exc:
        status = str(exc)
        verified_ms = None
    finally:
        stop.set()
        observer.join(2)
    check(not observer.is_alive(), "observer timeout")
    final = contents(folder)
    digests = {h: i for i, h in enumerate(original[name] for name in NAMES)}
    restored = False
    if matches(original, final):
        # A new session gets only a receipt and the explicit fixture path.
        inverse = PhotoSession(app.config["safety"])
        undo = inverse.preview(folder, receipt=folder.parent/review.receipt)
        try:
            with boundary() as guard:
                inverse.confirm(undo, guard)
            restored = contents(folder) == original
        except ProbeError:
            pass
    return dict(status=status, ai=ai, vote_ms=vote_ms, verified_ms=verified_ms, polls=polls,
                final={name: digests.get(h) for name, h in sorted(final.items())},
                restored=restored, completed=session.completed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true", help="add a second group with the warm local count check")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Run on a lab/* branch.")
    config, run = load_config(Path("config.yaml")), Run()
    check(config["safety"]["step_pause_ms"] == 800, "benchmark requires default pauses")
    app = Session(config, run)
    result = dict(platform=sys.platform, fixture_commit=REVISION, instruction=TASK, pause_ms=800)
    try:
        with environment() as boundary:
            for ai in ([False, True] if args.ai else [False]):
                if ai:
                    app._infer(lambda router: True)  # separate cold probe
                batch = result["ai" if ai else "direct"] = []
                for _ in range(3):
                    with TemporaryDirectory() as directory:
                        row = trial(Path(directory).absolute(), app, boundary, ai)
                        batch.append(row)
                        run.emit(dict(event="photos", status=row["status"]))
                        print(json.dumps(row), file=sys.stderr, flush=True)
    finally:
        app.close()
        run.finish(False)
    result["probes"] = [row for row in run.events if row["event"] == "probe"]
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
