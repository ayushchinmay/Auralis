"""Offline VirtualBox planner smoke. Only the guest bootstrap can launch it."""
import contextlib
import ctypes
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback

disc = Path(sys.executable).parent
if os.environ.get("AURALIS_GUEST_PROBE") != "1" or disc != Path(__file__).parent:
    raise SystemExit("Launch the guest DVD")
sys.stdout.reconfigure(line_buffering=True)


def request(path, data=None, timeout=100):
    connection = http.client.HTTPConnection("127.0.0.1", 18549, timeout=timeout if data else 2)
    try:
        connection.request("POST" if data else "GET", path, json.dumps(data) if data else None,
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        body = json.loads(response.read())
        if response.status != 200:
            raise RuntimeError(str(body)[:200])
        return body
    finally:
        connection.close()


def chat(system, content, *, tokens=80, schema=None, **unused):
    prompt = f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{content}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    data = dict(prompt=prompt, temperature=0, n_predict=tokens, stop=["<|im_end|>"])
    if schema:
        data["json_schema"] = schema
    raw = request("/completion", data)["content"].strip()
    print("Model", raw)
    return raw


@contextlib.contextmanager
def process(exe, *args, **options):
    proc = subprocess.Popen([str(disc / exe), *args], creationflags=subprocess.CREATE_NO_WINDOW, **options)
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)


def preflight():
    import unittest
    import test_compound
    tests = unittest.defaultTestLoader.loadTestsFromModule(test_compound)
    result = unittest.TextTestRunner().run(tests)
    if not result.wasSuccessful():
        raise AssertionError("Routing regression")
    return result.testsRun


def smoke(count):
    from skyfall import host, preview
    from queue import SimpleQueue
    from threading import Event
    host.compiled_helper = lambda *_: contextlib.nullcontext(str(disc / "DesktopHost.exe"))
    with process("Panel.exe", stdout=subprocess.PIPE, text=True) as panel, host.Desktop() as desktop:
        ready, initial, first, second = panel.stdout.readline().split()
        assert ready == "ready"
        time.sleep(.5)
        screen = desktop.snapshot()
        if screen.get("window") != "Layout options":
            raise RuntimeError("Panel not in front")
        boxes = [(e["label"], e["state"]) for e in screen["elements"] if e["role"]=="checkbox"]
        print("Controls", boxes, [(e["label"], e["state"]) for e in screen["elements"] if e["role"]=="radiobutton"])
        if len(boxes) != 4:
            raise AssertionError(boxes)
        request_host = desktop.request
        seen = {}
        def only_panel(op, **params):
            if op not in ("snapshot", "setCheck", "select"):
                raise AssertionError(f"Unexpected operation {op}")
            result = request_host(op, **params)
            if op == "snapshot" and (result.get("pid") != panel.pid or result.get("hwnd") != screen["hwnd"]
                                     or result.get("protectedContent") or not result.get("revision")):
                raise AssertionError(("Lost panel",screen["hwnd"],{k:result.get(k) for k in
                                      ("pid","hwnd","window","status","reason","protectedContent")}))
            if op != "snapshot":
                print(op, params.get("id"), result)
            else:
                now = {e["label"]:(e["runtime"],e["state"]) for e in result["elements"]
                       if e["role"] in ("checkbox","radiobutton")}
                if now != seen:
                    print("Diff", sorted(seen.items() ^ now.items()))
                    seen.clear()
                    seen.update(now)
            return result
        desktop.request = only_panel
        session = preview.Preview(SimpleQueue(), general=True)
        session.agent.chat = chat
        actions = []
        ok, reply = session.open(desktop, Event(), "Explain how to turn on Guides in this window.")
        if ok:
            raise AssertionError("Explanation treated as action")
        print("Explanation declined", reply)
        for goal in ("Turn off Margins and turn on Guides in this window.",
                     "Check Rulers and uncheck Grid lines in this window.",
                     "Make sure Grid lines is off and Rulers is on in this window.",
                     "Turn off Guides and Rulers."):
            ok, reply = session.open(desktop, Event(), goal)
            print(goal, ok, reply)
            if not ok:
                raise AssertionError(f"{goal} {reply}")
            actions.append(reply)
        print("Baseline passed. Mixed controls", initial, first, second)
        for goal in (f"Select {first} and turn on Rulers.",
                     f"Uncheck Rulers and choose {second}.",
                     f"Choose {second} and uncheck Rulers."):
            ok, reply = session.open(desktop, Event(), goal)
            print(goal, ok, reply)
            if not ok:
                raise AssertionError((goal, reply, [(e["label"],e["state"]) for e in screen["elements"] if e["role"]=="radiobutton"]))
            actions.append(reply)
        time.sleep(2)
        panel.terminate()
        history = panel.communicate(timeout=5)[0].splitlines()
        if (len(history)!=10 or history[0] not in ("0111","0001") or history[1]!="0011"
                or history[2] not in ("1011","0010") or history[3]!="1010"
                or history[4] not in ("0010","1000") or history[5]!="0000"
                or history[6:] != ["mode="+first,"1000","0000","mode="+second]):
            raise AssertionError(f"Unexpected panel transitions {history}")
        return "\n".join(actions + [str(history), f"PASS {count} checks, 7 goals, 10 changes"])


def compare_points(count):
    """Read-only comparison on a foreground, signed-out YouTube test page."""
    from skyfall import host, grounding, core_loop, page_context
    from skyfall.ollama import ModelStop
    host.compiled_helper = lambda *_: contextlib.nullcontext(str(disc / "DesktopHost.exe"))
    def predict(image):
        parts = [dict(type="image_url",image_url=dict(url="data:image/jpeg;base64,"+image)),
                 dict(type="text",text=grounding.prompt_for("the page search text field, excluding the browser toolbar"))]
        data = dict(messages=[dict(role="user",content=parts)],temperature=0,max_tokens=60,
                    chat_template_kwargs=dict(enable_thinking=False))
        reply = request("/v1/chat/completions",data,timeout=600)
        value = reply["choices"][0]["message"]["content"]
        print("Point reply", str(value)[:120])
        return core_loop._parse_xy(value)
    def field(view):
        loc = page_context.url(page_context.address(view))
        fields = [e for e in view.get("elements",[]) if e.get("content") and
                  e["role"] in ("edit","combobox") and e["label"].lower().startswith("search")]
        if (not loc or loc.scheme!="https" or loc.hostname not in ("youtube.com","www.youtube.com")
                or view.get("protectedContent") or len(fields)!=1):
            raise AssertionError("Need the visible public YouTube search field in front")
        return fields[0]
    with host.Desktop() as desktop, ModelStop() as stop:
        view = desktop.snapshot()
        target = field(view)
        shot = desktop.request("overview",revision=view["revision"])
        if shot["status"]!="ok":
            raise AssertionError(shot)
        start = time.monotonic()
        coarse = predict(shot["image"])
        mid = time.monotonic()
        fine = grounding.refine(desktop,view["revision"],coarse,predict,stop)
        end = time.monotonic()
        fresh = desktop.snapshot()
        if (not page_context.same_tab(view,fresh) or page_context.address(view)!=page_context.address(fresh)
                or any(field(fresh)[k]!=target[k] for k in ("x","y","width","height","runtime"))):
            raise AssertionError("Target changed during measurement")
        def score(point):
            if not point:
                return "no prediction"
            px = [v*n//1000+offset for v,n,offset in zip(point,shot["size"],shot["origin"])]
            hit = all(abs(x-target[k])*2 < target[s] for x,k,s in zip(px,("x","y"),("width","height")))
            return f"{point} inside={hit}"
        return (f"{count} preflight. No clicks. Field center {target['x']},{target['y']} "
                f"size {target['width']}x{target['height']}\nDirect {score(coarse)} {mid-start:.1f}s\n"
                f"Refined {score(fine)} +{end-mid:.1f}s")


unseen = (disc/"unseen.py").exists()
vision = (disc/"vision.gguf").exists()
title = "Visual comparison" if vision else "Unfamiliar tasks" if unseen else "Mixed controls"
print(title, "preflight")
with tempfile.TemporaryFile() as log:
    try:
        count = preflight()
        print("Starting local CPU inference")
        with process("llama-server.exe", "-m", str(disc/"model.gguf"), "--host", "127.0.0.1",
                     "--port", "18549", "-c", "2048", "-t", "3", "-ngl", "0", "-np", "1",
                     *(["--mmproj",str(disc/"vision.gguf")] if vision else []),
                     stdout=log, stderr=log) as server:
            deadline = time.monotonic()+360
            while True:
                if server.poll() is not None or time.monotonic()>deadline:
                    raise RuntimeError(f"Runner unavailable {server.returncode}")
                try:
                    if request("/health").get("status") == "ok":
                        break
                except (OSError, RuntimeError):
                    time.sleep(.5)
            print("Runner ready")
            if vision:
                summary = compare_points(count)
            elif unseen:
                from unseen import evaluate
                summary = evaluate(count, disc, chat, process)
            else:
                summary = smoke(count)
    except Exception:
        summary = traceback.format_exc()[-550:]
        print(summary)
        ctypes.windll.user32.MessageBoxW(0, summary, title + " failed", 0x51000)
        raise
print(summary)
ctypes.windll.user32.MessageBoxW(0, summary, title + (" results" if unseen or vision else " verified"), 0x51000)
