"""Windows web handoff tests. Only serve fixed synthetic pages on a random loopback port."""
from contextlib import closing, ExitStack, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
from threading import Event, Thread
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.launch_lab import profile_flags
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import launch, named_window, websites
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


def exercise_sites(name, home, job, app):
    check(branch().startswith("lab/") and app in ("chrome", "msedge"), "private browser required")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank profile required")
    flags = profile_flags(app, home, name)
    check(flags[-1] == "about:blank" and "--host-resolver-rules=MAP * ~NOTFOUND" in flags and
          "--proxy-server=127.0.0.1:1" in flags, "offline profile required")
    flags[flags.index("--host-resolver-rules=MAP * ~NOTFOUND")] += ", EXCLUDE 127.0.0.1"
    flags.insert(-1, "--proxy-bypass-list=127.0.0.1")
    catalog = {"github.com/": "Project page", "www.youtube.com/results?search_query=KiCad+tutorials": "Search page",
               "www.wikipedia.org/": "Redirect", "www.reddit.com/": "Forum",
               "www.bing.com/search?q=instrument": "Changed query"}
    prefix = "/" + name + "/"
    pages = {prefix + path: title for path, title in catalog.items()}
    pages[prefix + "www.bing.com/search?q=puzzle"] = "Other results"
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != authority or self.path not in pages:
                self.send_error(404)
                return
            title = pages[self.path]
            seen.append(title)
            if title in ("Redirect", "Changed query"):
                self.send_response(302)
                self.send_header("Location", prefix + ("github.com/" if title == "Redirect" else "www.bing.com/search?q=puzzle"))
                self.end_headers()
                return
            data = ("<!doctype html><meta charset=utf-8><title>" + title +
                    "</title><h1>Offline page</h1><input type=password>").encode("ascii")
            self.send_response(200)
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    desktop = named_window.Desktop()
    browser = launch.CATALOG[app].title
    real = websites.Visit.url.fget
    submitted = []
    images = []
    requested = []
    preempt = False
    with ExitStack() as stack, closing(Session(config, run)) as session:
        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        authority = "127.0.0.1:" + str(server.server_port)
        base = "http://" + authority + prefix
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        stack.callback(worker.join, 2)
        stack.callback(server.shutdown)
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)
        root.update()
        origin = root.winfo_id()

        def offline(visit):
            approved = real(visit)
            check(approved.startswith("https://") and approved[8:] in catalog, "unexpected website")
            return base + approved[8:]

        def invoke(args, **options):
            lab.isolated(desk, name)
            exe = Path(options["executable"])
            check(exe.is_file() and exe.stem.lower() == app and args[0] == str(exe) and not options["shell"],
                  "wrong executable")
            if len(args) == 1:
                check(not images, "repeated startup")
                images.append(exe)
                command = [exe, *flags]
            else:
                check(len(args) == 2 and images == [exe] and args[1] in {base + key for key in catalog},
                      "nonlocal handoff")
                submitted.append(catalog[args[1][len(base):]])
                command = [exe, *(f for f in flags[:-1] if f != "--new-window"), args[1]]
            env = {key: value for key, value in options["env"].items() if key.upper() in
                   ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
            env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(home/"tmp"), TMP=str(home/"tmp"),
                       HOME=str(home), USERPROFILE=str(home), APPDATA=str(home/"roaming"), LOCALAPPDATA=str(home/"local"),
                       HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
            with patch.dict(os.environ, env, clear=True):
                return stack.enter_context(lab.launch(desk, name, command, home))

        def activate(handle):
            lab.isolated(desk, name)
            check(images and any(h == handle for h, _, _ in owned(desk, job, images[0])), "wrong foreground")
            requested.append(handle)
            if preempt:
                panel.stop.set()
            return True

        def wait(expected=None):
            deadline = time.monotonic()+36
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "timed out")
                root.update()
                time.sleep(.016)
            root.update()
            if expected:
                check(panel.summary.cget("text") == expected, expected + " got " + panel.summary.cget("text")
                      + f" after {len(submitted)} submissions and {len(seen)} requests")

        def active(title):
            windows = owned(desk, job, images[0])
            check(len(windows) == 1 and windows[0][2].startswith(title), "independent observation " + title)
            return windows[0][:2]

        desktop.activate = activate
        commands = SimpleNamespace(Popen=invoke, DEVNULL=subprocess.DEVNULL, CREATE_NO_WINDOW=subprocess.CREATE_NO_WINDOW)
        stack.enter_context(patch.object(named_window, "Desktop", return_value=desktop))
        stack.enter_context(patch("skyfall.interruption.input_reader", return_value=lambda:
                                  (70, requested[-1] if requested else origin)))
        stack.enter_context(patch.object(launch, "subprocess", commands))
        stack.enter_context(patch.object(websites, "subprocess", commands))
        stack.enter_context(patch.object(websites.Visit, "url", property(offline)))
        try:
            wait()
            check(panel.site_toggle.winfo_ismapped() and not panel.auto_sites.get(), "website default")
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                audio = synthesize(sample, "open git hub in "+browser.lower(), "Zira")
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="named")
            check(draft.text == "Open GitHub in " + browser, "voice mismatch")
            panel.auto_toggle.invoke()
            panel.voice_draft(draft)
            panel.preview()
            check(not images and not panel.busy and not panel.automatic_action(), "automatic web access")
            panel.site_toggle.invoke()
            panel.voice_draft(draft)
            wait("Browser closed")
            check(not images, "implicit browser startup")
            panel.launch_toggle.invoke()
            panel.voice_draft(draft)
            wait("Website opened")
            handle, pid = active("Project page")
            check(submitted == ["Project page"] and seen == submitted, "wrong address")
            requested.clear()
            panel.text.set("Search YouTube for KiCad tutorials in " + browser)
            panel.preview()
            check(not panel.automatic_action() and "KiCad tutorials" in panel.detail.cget("text")
                  and len(submitted) == 1, "query review")
            panel.open_button.invoke()
            wait("Website opened")
            active("Search page")
            check(len(submitted) == 2 and seen == submitted, "search replay")
            requested.clear()
            preempt = True
            panel.text.set("Open Reddit in " + browser)
            panel.open_button.invoke()
            wait()
            check(panel.stop.is_set() and len(submitted) == 2, "post-stop request")
            preempt = False
            requested.clear()
            panel.attach(pid, handle)
            wait()
            check(not panel.auto_sites.get() and not panel.auto_open.get(), "stale consent")
            panel.text.set("Switch to my Reddit tab")
            panel.open_button.invoke()
            wait("No matching tab")
            check(panel.site_fallback.winfo_ismapped() and len(submitted) == 2, "unsolicited fallback")
            panel.site_fallback.invoke()
            wait("Website opened")
            active("Forum")
            requested.clear()
            panel.text.set("Open Wikipedia")
            panel.open_button.invoke()
            wait("Check the browser")
            active("Project page")
            check(submitted == ["Project page", "Search page", "Forum", "Redirect"] and
                  seen == submitted + ["Project page"], "unexpected request count")
            requested.clear()
            panel.text.set("Search Bing for instrument")
            panel.open_button.invoke()
            wait("Check the browser")
            active("Other results")
            panel.open_button.invoke()
            check(not panel.busy and panel.reviewed_search and len(submitted) == 5 and
                  seen[5:] == ["Changed query", "Other results"], "query replay or missed redirect")
            check(not session.router and not any(word in str(run.events).lower() for word in
                  ("github", "kicad", "reddit", "youtube", "wikipedia", "instrument", authority)), "web log")
            return dict(browser=browser, voice=True, confirmed=3, redirects_rejected=2, stopped=True)
        finally:
            panel.close()
            run.finish(False)
            lab.isolated(desk, name)
            if images:
                for hwnd, _, _ in owned(desk, job, images[0]):
                    lab.user.PostMessageW(hwnd, 0x10, 0, 0)
                deadline = time.monotonic()+5
                while owned(desk, job, images[0]) and time.monotonic() < deadline:
                    time.sleep(.04)
