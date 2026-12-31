"""Read-only experience trials. No host desktop, input injector or guest network."""
import argparse
import base64
import io
import json
import random
import subprocess
import tempfile
import time
import uuid
from itertools import groupby
from pathlib import Path

from PIL import Image
from benchmarks.screen_reasoning import sample
from skyfall.agent import Agent
from skyfall.ollama import ModelStop
from skyfall.reasoning import SYSTEM, filter_image, match_lines, transcribe_image
from skyfall.scope import scope

VBOX = Path(r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe")
NAME = "Auralis-Lab"


def marker(seed, fresh=False):
    if fresh:
        seed += 2**32
    return [(219, 31, 174), (12, 207, 212)] + [
        (42, 47, 88) if bit == "0" else (238, 188, 26) for bit in f"{seed:032b}"
    ] + [(12, 207, 212), (219, 31, 174)]


def exercise(seed, fresh=False):
    html, questions = sample(seed)
    if not fresh:
        return html, questions
    # Two near misses for the exclusion and positional questions. Generate
    # the answer key from the source data, never from the agent's rule parser.
    rng = random.Random(seed)
    letters = rng.sample("BCDFGHJKLMNPRSTVWXYZ", 11)
    a, b, c, d, e, f, g, h, j, k, m = letters
    labels = ["".join(seq) for seq in (
        (a, b, d, e, f), (a, g, b, h, c), (b, a, c, j, k),
        (g, b, m, e, j), (a, j, h, k, m), (f, g, d, e, k))]
    rng.shuffle(labels)
    start = html.index("Available labels<br>") + len("Available labels<br>")
    end = html.index("<br>Batch codes", start)
    html = html[:start] + " &nbsp; ".join(labels) + html[end:]
    first, = (w for w in labels if a in w and b in w and c not in w)
    second, = (w for w in labels if w[1] == j and w.startswith(a))
    questions[4:6] = [
        (f"Which available label contains {a} and {b} but has no {c}?", first),
        (f"Which available label has {j} in the second position and starts with {a}?", second),
    ]
    return html, questions


def export(root, seed, fresh=False):
    root.mkdir(parents=True, exist_ok=False)
    for n in (seed, seed + 1):
        html, _ = exercise(n, fresh)
        other = seed + 1 if n == seed else seed
        html = html.replace("<title>", f'<meta http-equiv="refresh" content="25;url=trial-{other}.html"><title>')
        strip = "".join(f'<b style="background:rgb{color}"></b>' for color in marker(n, fresh))
        html = html.replace("<h1>", '<div style="display:flex;justify-content:center">' +
                            strip + '</div><h1>').replace("</style>",
                            "b{display:block;width:12px;height:16px}</style>")
        with (root / f"trial-{n}.html").open("x", encoding="utf8") as f:
            f.write(html)


class MissingPage(RuntimeError):
    pass


def check_page(image, seed, fresh=False):
    # Match a unique strip in the guest framebuffer, independent of DPI and window position.
    expected = list(run_lengths(marker(seed, fresh)))
    colors = set(marker(seed, fresh))
    for y in range(0, image.height, 4):
        line = image.crop((0, y, image.width, y + 1))
        runs = []
        for count, color in run_lengths(line):
            if color in colors:
                runs.append((count, color))
            else:
                runs.clear()
            if color == expected[-1][1] and len(runs) > 2:
                scale = runs[0][0]
                if len(runs) == len(expected) and scale >= 6 and all(
                    abs(width - multiple * scale) <= 1 + multiple * .5 and actual == wanted
                    for (width, actual), (multiple, wanted) in zip(runs, expected)
                ):
                    # A shell overlay can leave the marker exposed. Require all four
                    # broad color patches and an unobstructed light page as well.
                    counts = image.getcolors(maxcolors=65536)
                    pixels = dict((rgb, count) for count, rgb in (counts or []))
                    swatches = [(255, 0, 0), (0, 0, 255), (0, 128, 0), (255, 165, 0)]
                    if (all(pixels.get(rgb, 0) >= 20 * scale**2 for rgb in swatches)
                            and pixels.get((255, 255, 255), 0) > image.width * image.height * .65):
                        return
                    raise MissingPage("Exercise obscured or still loading")
                runs = [(count, color)]
    raise MissingPage("Guest trial marker missing or mismatched")


def run_lengths(data):
    if isinstance(data, Image.Image):
        data = data.getdata()
    for value, items in groupby(data):
        yield sum(1 for _ in items), value


def guest_frame(machine):
    """Capture only the isolated guest. No access to the host desktop."""
    if str(uuid.UUID(machine)) != machine:
        raise ValueError("Expected a canonical machine UUID")
    def vbox(*args):
        return subprocess.check_output([str(VBOX), *args], timeout=15)
    info = dict(line.split("=", 1) for line in
                vbox("showvminfo", machine, "--machinereadable").decode().splitlines() if "=" in line)
    expected = {"name": NAME, "UUID": machine, "VMState": "running", "clipboard": "disabled",
                "draganddrop": "disabled", "clipboard_file_transfers": "off",
                "vrde": "off", "usb": "off", "ehci": "off", "xhci": "off",
                **{f"nic{i}": "none" for i in range(1, 9)}}
    if any(info.get(key, "").strip('"') != value for key, value in expected.items()):
        raise RuntimeError("Guest identity, state or isolation not confirmed")
    if any(k.lower().startswith("sharedfolder") or
           (k.startswith("nic") and k[3:].isdigit() and v.strip('"') != "none") for k, v in info.items()):
        raise RuntimeError("Unexpected VM integration")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "guest.png"
        vbox("controlvm", machine, "screenshotpng", str(target))
        raw = target.read_bytes()
    with Image.open(io.BytesIO(raw)) as frame:
        return frame.convert("RGB")


def capture(machine, seed, fresh=False):
    with guest_frame(machine) as rgb:
        check_page(rgb, seed, fresh)
        rgb.thumbnail((1500, 1100))
        out = io.BytesIO()
        rgb.save(out, "JPEG", quality=90)
        return base64.b64encode(out.getvalue()).decode()


def practice(machine, seed, *, wait_seconds=58, fresh=False, compare_reuse=False):
    machine = str(uuid.UUID(machine))
    agent = Agent()
    strategies = {}
    try:
        with ModelStop() as stop:
            for n in (seed, seed + 1):
                # Freeze one real guest frame for comparable trials across methods.
                deadline = time.monotonic() + (wait_seconds if n == seed else 58)
                while True:
                    stop.check()
                    try:
                        frame = capture(machine, n, fresh)
                        break
                    except MissingPage:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(2 if deadline - time.monotonic() < 60 else 10)
                # Never reuse text after the captured frame changes. No disk cache.
                lines = None
                for i, (question, expected) in enumerate(exercise(n, fresh)[1]):
                    methods = ["unaided"]
                    if fresh:
                        methods.append("checked")
                        if compare_reuse:
                            methods.append("reuse")
                    if n != seed and i in strategies:
                        methods.append("transfer")
                    for method in methods:
                        stop.check()
                        start = time.monotonic()
                        instruction = question + " Give only the answer, one word or number."
                        if method in ("assisted", "transfer"):
                            instruction += " Reasoning suggestion: " + strategies[i]
                        answer = None
                        read_frame = False
                        if method in ("checked", "reuse") and scope(agent, question) == "filter":
                            if method == "checked":
                                answer = filter_image(agent, frame, question, stop)
                                read_frame = True
                            else:
                                if lines is None:
                                    lines = transcribe_image(agent, frame, stop) or ()
                                    read_frame = True
                                answer = match_lines(agent, lines, question, stop)
                        matched = bool(answer)
                        if not matched:
                            answer = agent.chat(SYSTEM, instruction, image=frame, tokens=100)
                        stop.check()
                        correct = answer.strip().rstrip(".").casefold() == expected.casefold()
                        print(json.dumps(dict(seed=n, question=question, method=method,
                                              matched=matched, correct=correct, transcribed=read_frame,
                                              seconds=round(time.monotonic()-start, 2))), flush=True)
                        if not correct and n == seed and method == "unaided":
                            strategies[i] = agent.chat(
                                "Suggest one short general visual reasoning technique for this problem. "
                                "No answers, values, names, specific letters or coordinates. No actions.",
                                question, tokens=160)
                            methods.append("assisted")
    finally:
        agent.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--wait", type=int, default=58, help="Seconds to wait for the first guest exercise")
    parser.add_argument("--fresh", action="store_true", help="Generate and require randomized label sets")
    parser.add_argument("--compare-reuse", action="store_true",
                        help="Compare repeated transcription with a single read of each frozen frame")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--export", type=Path)
    mode.add_argument("--vm")
    args = parser.parse_args()
    if not 0 <= args.seed < 2**32 - 1:
        parser.error("seed outside supported range")
    if args.compare_reuse and (not args.fresh or not args.vm):
        parser.error("--compare-reuse requires --vm and --fresh")
    if args.export:
        export(args.export, args.seed, args.fresh)
    else:
        practice(args.vm, args.seed, wait_seconds=args.wait, fresh=args.fresh,
                 compare_reuse=args.compare_reuse)
