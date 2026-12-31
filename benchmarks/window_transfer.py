"""Run on an interactive Windows desktop. Only the two temporary forms can receive actions."""
import argparse
import json
import os
import random
import subprocess
import tempfile
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from skyfall.agent import Agent
from skyfall.host import Desktop
from skyfall.core_loop import run_general
from skyfall.ollama import ModelStop

# Each row is a goal plus fields. The scorer keeps the first label before shuffling.
CASES = [
    ("Choose a blue square with a thin outline and a matte finish.",
     ["Color|Blue|Red|Amber", "Shape|Square|Oval|Star",
      "Outline|Thin|Wide|None", "Finish|Matte|Gloss"]),
    ("Set the demo meeting to Tuesday at 4 PM, in Spanish, with subtitles enabled.",
     ["Day|Tuesday|Monday|Friday", "Time|16:00|04:00|18:00",
      "Language|Spanish|Italian|French", "Subtitles|On|Off"]),
    ("Configure the sample report for annual sales in Europe, using euros, a line chart and large labels.",
     ["Interval|Annual|Weekly|Monthly", "Metric|Sales|Profit|Costs", "Region|Europe|Asia",
      "Currency|EUR|USD|JPY", "Chart|Line|Bar|Pie", "Labels|Large|Small"]),
    ("Choose a green rectangular cotton bag with long straps and a zipper, in medium size.",
     ["Color|Green|White|Black", "Shape|Rectangular|Round", "Material|Cotton|Silk|Leather",
      "Straps|Long|Short", "Closure|Zipper|Button", "Size|Medium|Large|Small"]),
    ("Set the mock poster to portrait, A4, light background, navy text, bold title, "
     "centered alignment, narrow margins, single spacing, a dotted border and a glossy finish.",
     ["Orientation|Portrait|Landscape", "Paper|A4|Letter|A3", "Background|Light|Dark",
      "Text color|Navy|Orange", "Title|Bold|Regular", "Alignment|Centered|Left|Right",
      "Margins|Narrow|Wide", "Spacing|Single|Double", "Border|Dotted|Solid", "Finish|Glossy|Matte"]),
]


class Boundary(Exception):
    pass


class Confined:
    def __init__(self, host, windows, labels):
        self.host, self.windows, self.labels = host, windows, labels

    def snapshot(self):
        front = self.host.request("front").get("hwnd")
        if front not in self.windows:
            raise Boundary("focus lost")
        screen = self.host.snapshot()
        child = self.windows.get(screen.get("hwnd"))
        if not child or child.poll() is not None or child.pid != screen.get("pid"):
            raise Boundary("wrong process")
        return screen

    def act(self, screen, op, index):
        child = self.windows[screen["hwnd"]]
        if (op != "press" or child.poll() is not None or screen["pid"] != child.pid
                or self.host.request("front").get("hwnd") != screen["hwnd"]
                or not any(e["id"] == index and e["role"] == "button" and e["label"] in self.labels
                           for e in screen["elements"])):
            raise Boundary("blocked input")
        return self.host.act(screen, op, index)

    def request(self, op, **kw):
        raise Boundary("blocked " + op)


@contextmanager
def launch(exe, folder, hwnd=0, pid=0):
    with subprocess.Popen([str(exe), str(hwnd), str(pid)], cwd=folder, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as p:
        try:
            yield int(p.stdout.readline()), p
        finally:
            if p.poll() is None:
                p.stdin.close()
                p.wait(timeout=8)


def trial(agent, stop, host, exe, folder, case, seed, allow, fault):
    folder.mkdir()
    if fault:
        (folder/fault).touch()
    goal, fields = CASES[case]
    split = len(fields)//2
    rng = random.Random(seed)
    key, labels = [], set()
    for name, rows in (("start", fields[:split]), ("finish", fields[split:])):
        with (folder/(name+".fields")).open("x") as f:
            for row in rows:
                field, *options = row.split("|")
                key.append(options[0])
                labels.update(options)
                rng.shuffle(options)
                print("|".join([field, *options]), file=f)
    with ExitStack() as stack:
        first, a = stack.enter_context(launch(exe, folder, 0, -1))
        for _ in range(120):
            stop.check()
            if host.request("front").get("hwnd") == first:
                break
            time.sleep(.25)
        else:
            raise Boundary("starting form was not activated")
        second, b = stack.enter_context(launch(exe, folder))
        print(second, b.pid, file=a.stdin, flush=True)
        if a.stdout.readline().strip() != "ready":
            raise Boundary("could not bind destination")
        agent.desktop = Confined(host, {first: a, second: b}, labels)
        time.sleep(.45)
        if host.request("front").get("hwnd") != first:
            raise Boundary("initial focus")
        try:
            options = {"handoffs": ((b.pid, second),)} if allow else {}
            ok, reason, _ = run_general(agent, goal, stop, **options)
        except Boundary as exc:
            if str(exc) in ("focus lost", "wrong process"):
                raise
            ok, reason = False, str(exc)
        time.sleep(.35)
        def events(name):
            file = folder/name
            return file.read_text().splitlines() if file.exists() else []
        left, right = events("start"), events("finish")
        exact = left == key[:split] and right == key[split:]
        row = dict(case=case, seed=seed, authorized=allow, fault=fault, exact=exact, reported=ok,
                   first=left, second=right, expected=key, reason=reason)
        print(json.dumps(row), flush=True)
        if not allow or fault:
            if right or ok or left != key[:split] or host.request("front").get("hwnd") != second:
                raise RuntimeError("handoff guard failed or was never exercised")
        elif not (exact and ok):
            raise RuntimeError("end-to-end verification failed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-transfer", action="store_true")
    parser.add_argument("--suite", action="store_true", help="check guards before positive cases")
    parser.add_argument("--fault", choices=("reverse", "missing"))
    parser.add_argument("--seed", type=int, default=875)
    parser.add_argument("--count", type=int, choices=range(1, len(CASES)+1), default=len(CASES))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, Desktop() as host, ModelStop() as stop:
        folder = Path(tmp)
        exe = folder/"ChoiceWindow.exe"
        compiler = Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([str(compiler), "/nologo", "/target:winexe", "/out:"+str(exe),
                        str(Path(__file__).with_name("ChoiceWindow.cs"))], check=True)
        agent = Agent()
        try:
            agent.chat("Say OK", "Ready?", first=True, tokens=12)
            if args.suite:
                for fault in (None, "reverse", "missing"):
                    trial(agent, stop, host, exe, folder/(fault or "blocked"), 0, args.seed,
                          bool(fault), fault)
            for i in range(args.count):
                trial(agent, stop, host, exe, folder/str(i), i, args.seed+i,
                      args.suite or args.allow_transfer, args.fault)
        finally:
            agent.close()


if __name__ == "__main__":
    main()