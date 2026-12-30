"""Qwen-designed line art. Coordinates are relative to Paint's live UIA canvas."""
import math
import re
import subprocess
from time import monotonic

from . import launch, target
from .desktop_agent import focus, windows
from .ollama import ProbeError
from .windows import compiled_helper


def design(router, text):
    from .ollama import generate
    prompt = """You are a geometry expert drawing a simple recognizable icon. Design the main parts of the object, then the details. For each part, give its English name followed by one drawing command. Write 5 to 12 lines. No prose, no code blocks.
Coordinates from 0 to 100 with (0,0) top left; x right and y DOWN. Center around (50,50). Use integer numbers. Draw prominent large outlines. Check left/right symmetry and ensure the parts touch correctly. Commands:
partName: rect(left,top,right,bottom)
partName: circle(centerX,centerY,radius)
partName: triangleUp(left,top,right,bottom) has apex centered at top and base at bottom
partName: triangleDown(left,top,right,bottom) has apex centered at bottom and base at top
partName: triangle(x1,y1,x2,y2,x3,y3)
partName: line(x1,y1,x2,y2)
partName: polyline(x1,y1,x2,y2,x3,y3,...)
For example, to put a triangle above a box use cap: triangleUp(10,10,90,40) followed by base: rect(20,40,80,90). Use shared edges. Only use these commands; finish with END. Request: """ + text
    request = dict(router.request, prompt=prompt,
                   options=dict(router.request["options"], num_predict=365, stop=["END"]))
    del request["format"]
    router._verify()
    result = generate(router.client, request)
    router._verify()
    if result.get("done") is not True:
        raise ProbeError("invalid_decision")
    return geometry(result.get("response", ""))


def geometry(description):
    # Parse only numeric primitives. Never execute generated code.
    lines = []
    for row in description.splitlines():
        match = re.fullmatch(r"[^:()]{1,48}:\s*([a-z]+)\(\s*([\d, ]{3,140})\s*\)[.;]?", row.strip(), re.I)
        if not match:
            continue
        kind = match[1].lower()
        try:
            points = list(map(int, match[2].split(",")))
        except ValueError:
            continue
        if kind == "circle" and len(points) == 3:
            x, y, radius = points
            points = [round(v) for i in range(15) for v in (
                x + radius * math.cos(i*math.pi/7), y + radius * math.sin(i*math.pi/7))]
        elif kind in ("rect", "triangleup", "triangledown") and len(points) == 4:
            a, b, x, y = points
            if kind == "rect":
                points = [a,b, x,b, x,y, a,y, a,b]
            else:
                if kind == "triangledown":
                    b,y = y,b
                points = [a,y, (a+x)//2,b, x,y, a,y]
        elif kind == "triangle" and len(points) == 6:
            points += points[:2]
        elif kind not in ("line", "polyline"):
            continue
        lines.append(points)
    return validate({"lines": lines})


def validate(value):
    lines = value.get("lines") if isinstance(value, dict) else None
    if not isinstance(lines, list) or not 1 <= len(lines) <= 14:
        raise ProbeError("invalid_decision")
    for line in lines:
        if (not isinstance(line, list) or not 4 <= len(line) <= 30 or len(line) % 2 or
                any(type(n) != int or not 0 <= n <= 100 for n in line)):
            raise ProbeError("invalid_decision")
    if sum(map(len, lines)) > 240:
        raise ProbeError("invalid_decision")
    return lines


def blank(desktop, live, stop):
    # Never replace an existing document or dismiss a saved-work prompt.
    if live and desktop.window_title(live[0].hwnd) == "Untitled - Paint":
        return live[0]
    with launch.executable("mspaint", desktop) as exe:
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        proc = launch._spawn(exe)
    until = monotonic() + 9
    while monotonic() < until and not stop.wait(.08):
        for win in windows(desktop):
            if (win.app == "mspaint" and win.pid == proc.pid and win not in live and
                    desktop.ready(win.hwnd) and desktop.window_title(win.hwnd)):
                return win
    raise ProbeError("launch_timeout")


def draw(strokes, run, stop, desktop, live):
    data = ";".join(",".join(map(str, line)) for line in validate({"lines": strokes}))
    with compiled_helper(run, "PaintCanvas") as helper:
        win = blank(desktop, live, stop)
        result = send(helper, data, win, desktop, stop)
        if result == 7 and win in live:
            # Paint may retain an Untitled title even after many edits.
            win = blank(desktop, [], stop)
            result = send(helper, data, win, desktop, stop)
        if result:
            raise ProbeError({3: "canvas_missing", 4: "tabs_cancelled", 7: "canvas_occupied",
                              5: "canvas_occupied"}.get(result, "canvas_unverified"))
    return "Drew in Paint"


def send(helper, data, win, desktop, stop):
    with target.bind(win.pid, win.hwnd) as check:
        if check.image_path() != win.image:
            raise ProbeError("named_changed")
        focus(desktop, win.hwnd, stop)
        with subprocess.Popen([helper, str(win.pid), str(win.hwnd)], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            proc.stdin.write((data + "\n").encode("ascii"))
            proc.stdin.flush()
            until = monotonic() + 22
            while proc.poll() is None:
                if stop.wait(.025) or monotonic() >= until:
                    proc.stdin.close()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    raise ProbeError("tabs_cancelled")
            return proc.returncode
