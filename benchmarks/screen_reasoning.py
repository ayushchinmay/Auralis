"""Local Windows reasoning benchmark. All targets are disposable. No model actions are dispatched."""
import argparse
import ctypes
import json
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import time

from skyfall.agent import Agent
from skyfall.core_loop import SYSTEM, format_screen, parse_action, run_general
from skyfall.host import Desktop
from skyfall.ollama import ModelStop


def sample(seed):
    rng = random.Random(seed)
    names = ["North", "West", "East", "South"]
    rng.shuffle(names)
    colors = ["red", "blue", "green", "orange"]
    rng.shuffle(colors)
    counts = rng.sample(range(12, 76), 4)
    cards = "".join(f'<article><i style="background:{color}"></i>{name}<p>{count}</p></article>'
                    for name, color, count in zip(names, colors, counts))
    words = ["TRACE", "SLATE", "CRATE", "SCALE", "PLANE", "PLACE"]
    rng.shuffle(words)
    # A fresh set of equal-length strings on every trial. Answers come from the
    # generator, independently of how the agent interprets the constraints.
    alphabet = "BDFGHJKMNVWX"
    markers = rng.sample(alphabet, 4)
    codebook = ["".join([a, b, c, d]) for a, b, c, d in (
        markers, markers[1:]+markers[:1], markers[2:]+markers[:2], markers[3:]+markers[:3])]
    rng.shuffle(codebook)
    page = """<!doctype html><title>Local practice</title>
<style>body{background:white;color:#15172b;font:32px Segoe UI;text-align:center}
main{display:flex;justify-content:center;gap:2vw}
article{border:2px solid #ddd;width:19vw;padding:18px 0}
i{display:block;width:75px;height:75px;margin:0 auto 8px}p{margin:10px}h1{font-size:36px}
footer{margin:34px 0;font-size:24px}</style>
<h1>Orders by region</h1><main>""" + cards + "</main><footer>Available labels<br>" + " &nbsp; ".join(words) + "<br>Batch codes<br>" + " &nbsp; ".join(codebook) + "</footer>"
    questions = [
        ("Which region has the largest number of orders?", names[counts.index(max(counts))]),
        (f"Which region has the {colors[2]} square?", names[2]),
        (f"What color is immediately to the right of {names[0]}?", colors[1]),
        (f"How many orders do {names[0]} and {names[3]} have in total?", str(counts[0]+counts[3])),
        ("Which available label contains C and L but has no P?", "SCALE"),
        ("Which available label has R in the second position and starts with C?", "CRATE"),
    ]
    questions.append((f"Which batch code starts with {markers[1]} and ends with {markers[0]}?", "".join(markers[1:]+markers[:1])))
    return page, questions


def run(seed, baseline):
    page, questions = sample(seed)
    with tempfile.TemporaryDirectory(dir=".", ignore_cleanup_errors=True) as folder, Desktop() as host, ModelStop() as stop:
        root = Path(folder).resolve()
        path = root / "practice.html"
        path.write_text(page, encoding="utf-8")
        exe = shutil.which("chrome.exe") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        chrome = subprocess.Popen([exe, "--user-data-dir="+str(root/"profile"), "--no-first-run",
            "--no-default-browser-check", "--disable-background-networking", "--disable-sync",
            "--disable-backgrounding-occluded-windows", "--disable-features=CalculateNativeWinOcclusion", "--force-renderer-accessibility", "--window-size=1280,832", "--app="+path.as_uri()])
        agent = Agent(host)
        hwnd = None
        try:
            time.sleep(2)
            focused = host.request("open", value="Google Chrome", pid=str(chrome.pid))
            if focused["status"] != "ok":
                raise RuntimeError("Test window did not get focus")
            hwnd = focused["hwnd"]
            deadline = time.monotonic() + 12
            while True:
                screen = host.snapshot()
                if screen.get("hwnd") != hwnd or screen.get("pid") != chrome.pid:
                    raise RuntimeError("Test window changed")
                if any("Batch codes" in e["label"] for e in screen["elements"]):
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("Test document did not render. No valid trial.")
                time.sleep(.3)
            agent.chat("Reply OK.", "Ready?", first=True, tokens=12)
            hits = 0
            for question, answer in questions:
                screen = host.snapshot()
                if screen.get("hwnd") != hwnd or screen.get("pid") != chrome.pid:
                    raise RuntimeError("Test window changed")
                goal = question + " Give only the answer, one word or number."
                started = time.monotonic()
                if baseline:
                    prompt = f"Request: {goal}\nSteps done:\n(none)\nScreen:\n" + format_screen(screen)
                    action = parse_action(agent.chat(SYSTEM, prompt, tokens=360), screen["elements"])
                    reply = action.text if action and action.kind == "say" else ""
                else:
                    ok, answer_text, _ = run_general(agent, goal, stop, inspect_only=True)
                    reply = answer_text if ok else ""
                    if host.request("front")["hwnd"] != hwnd:
                        raise RuntimeError("Test window lost focus")
                match = reply.strip(" .\n").casefold() == answer.casefold()
                hits += match
                print(json.dumps(dict(goal=question, expected=answer, actual=reply[:100], match=match,
                                      seconds=round(time.monotonic()-started, 2))), flush=True)
            print(f"{hits}/{len(questions)} exact answers")
        finally:
            agent.close()
            if chrome.poll() is None:
                pid = ctypes.c_ulong()
                if hwnd:
                    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value == chrome.pid:
                        ctypes.windll.user32.PostMessageW(hwnd, 16, 0, 0)
                try:
                    chrome.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    chrome.terminate()
                    chrome.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    run(args.seed, args.baseline)
