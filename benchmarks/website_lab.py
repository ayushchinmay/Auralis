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
from skyfall import launch, named_window, web_guides, websites
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


LINKS = {
    "Python guide": """
    <a href="https://docs.python.org.example.invalid/3/tutorial/">Tutorial</a>
    <a href="../tutorial/">Tutorial</a>
    <a href="login/">Tutorial</a>
    <a hidden href="secret/">Tutorial</a>
    <a href="guide.exe">Tutorial</a>
    <a href="guide/?next=bad">Tutorial</a>
    <h3><a href="tutorial/">Tutorial</a></h3>
    <a href="tutorial/">Tutorial</a>""",
    "Python tutorial": """
    <h3><a href="control.html">4. More Control Flow Tools</a></h3>
    <a href="functions.html">5. More Functions</a>""",
    "Control flow": """
    <a href="control.html">This page</a>
    <a href="changed.html">Next chapter</a>
    <a href="functions.html">More Functions</a>""",
    "Videos": """
    <a id=video-title href="https://www.youtube.com.example.invalid/watch?v=decoy000001">Lookalike</a>
    <a id=video-title href="https://www.youtube.com/watch?v=decoy000002&v=decoy000003">Repeated key</a>
    <a id=video-title hidden href="https://www.youtube.com/watch?v=decoy000004">Invisible</a>
    <a href="https://www.youtube.com/watch?v=decoy000005">Unrelated link</a>
    <h3><a id=video-title href="https://www.youtube.com/watch?v=labVideo001">One</a></h3>
    <h3><a id=video-title href="https://www.youtube.com/watch?v=labVideo001">One again</a></h3>
    <h3><a id=video-title href="https://www.youtube.com/watch?v=labVideo002&pp=search">Two</a></h3>""",
    "Questions": """
    <a href="https://stackoverflow.com.example.invalid/questions/999/topic">Lookalike</a>
    <a href="https://stackoverflow.com/questions/4321/other?next=redirect">Other</a>
    <a role=button href="https://stackoverflow.com/questions/4321/button">Button</a>
    <h3><a href="https://stackoverflow.com/questions/12345678/example">Python lists and loops</a></h3>
    <h3><a href="https://stackoverflow.com/questions/87654321/another">Slice notation in Python lists</a></h3>""",
}


def exercise_sites(name, home, job, app):
    guides = app.startswith("guide-")
    app = app.removeprefix("guide-")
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
    catalog = {"docs.python.org/3/": "Python guide", "docs.python.org/3/tutorial/": "Python tutorial",
               "docs.python.org/3/tutorial/control.html": "Control flow",
               "docs.python.org/3/tutorial/functions.html": "Functions",
               "docs.python.org/3/tutorial/changed.html": "Changed chapter",
               "github.com/": "Project page", "www.youtube.com/results?search_query=KiCad+tutorials": "Search page",
               "www.wikipedia.org/": "Redirect", "www.reddit.com/": "Forum",
               "www.bing.com/search?q=instrument": "Changed query",
               "www.youtube.com/results?search_query=board+design": "Videos",
               "www.youtube.com/watch?v=labVideo002": "Second video",
               "stackoverflow.com/search?q=python+lists": "Questions",
               "stackoverflow.com/questions/12345678/": "First question",
               "stackoverflow.com/questions/87654321/": "Question by title"}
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
            if title in ("Redirect", "Changed query", "Changed chapter"):
                self.send_response(302)
                other = {"Redirect": "github.com/", "Changed query": "www.bing.com/search?q=puzzle",
                         "Changed chapter": "docs.python.org/3/tutorial/functions.html"}
                self.send_header("Location", prefix + other[title])
                self.end_headers()
                return
            data = ("<!doctype html><meta charset=utf-8><title>" + title +
                    "</title><h1>Offline page</h1><input type=password>" + LINKS.get(title, "")).encode("ascii")
            self.send_response(200)
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("X-DNS-Prefetch-Control", "off")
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
    result_url = websites.Result.url.fget
    stop_after_match = False
    matches = []
    submitted = []
    images = []
    children = []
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
            if isinstance(visit, websites.Result):
                approved = result_url(visit)
                if not matches or matches[-1] != approved or stop_after_match:
                    matches.append(approved)
                if stop_after_match:
                    panel.stop.set()
            else:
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
                child = stack.enter_context(lab.launch(desk, name, command, home))
                children.append(child)
                return child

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
        stack.enter_context(patch.object(websites.Result, "url", property(offline)))
        stack.enter_context(patch.object(web_guides.Guide, "prefix",
                                         property(lambda task: base + web_guides.GUIDES[task.site][0])))
        try:
            wait()
            check(panel.site_toggle.winfo_ismapped() and not panel.auto_sites.get(), "website default")
            if guides:
                suffix = " in " + browser
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    audio = synthesize(sample, "open python docs then follow tutorial" + suffix.lower(), "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named")
                check(draft.text == "Open Python docs then follow Tutorial" + suffix, "guide voice mismatch")
                panel.auto_toggle.invoke()
                panel.voice_draft(draft)
                panel.preview()
                check(not images and not panel.busy and not panel.automatic_action() and
                      "Tutorial" in panel.detail.cget("text") and "2 new tabs" in panel.detail.cget("text") and
                      panel.open_button.cget("text") == "Open guide", "guide preview")
                panel.site_toggle.invoke()
                panel.launch_toggle.invoke()
                panel.voice_draft(draft)
                wait("Guide opened")
                active("Python tutorial")
                check(submitted == seen == ["Python guide", "Python tutorial"], "guide startup")

                def follow(text, expected):
                    requested.clear()
                    panel.text.set(text + suffix)
                    panel.open_button.invoke()
                    wait(expected)

                follow("In the Git docs, follow Tutorial", "Check the current tab")
                follow("In the Python docs, follow More", "Several links match")
                check(len(submitted) == 2 and seen == submitted, "wrong guide or ambiguous")
                active("Python tutorial")
                follow("In the Python docs, follow Control Flow Tools", "Guide opened")
                active("Control flow")
                follow("In the Python docs, follow This page", "Stopped at the guide")
                check(len(submitted) == 3 and seen == submitted, "self link")
                follow("Open Python docs then follow Tutorial then follow Control Flow Tools", "Guide opened")
                active("Control flow")
                check(submitted == seen == ["Python guide", "Python tutorial", "Control flow"] * 2, "multi-step")

                page_url = web_guides.Page.url.fget
                def cancel_link(page):
                    panel.stop.set()
                    return page_url(page)

                with patch.object(web_guides.Page, "url", property(cancel_link)):
                    follow("In the Python docs, follow More Functions", None)
                check(panel.stop.is_set() and len(submitted) == 6 and seen == submitted, "guide after stop")
                follow("In the Python docs, follow Next Chapter then follow More Functions", "Check the guide")
                active("Functions")
                check(len(submitted) == 7 and submitted[-1] == "Changed chapter" and seen == submitted + ["Functions"],
                      "guide redirect or replay")
                check(not session.router and not any(word in str(run.events).lower() for word in
                      ("tutorial", "python guide", "control flow", "functions", authority, "docs.python.org")), "guide log")
                return dict(browser=browser, voice=True, current=True, chain=3, ambiguous=True,
                            wrong_guide=True, self_link=True, stopped=True, redirect_rejected=True)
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
            requested.clear()
            panel.text.set("Search YouTube for board design and open the second video")
            check(panel.open_button.cget("text") == "Search and open" and
                  "second visible video" in panel.detail.cget("text") and not panel.automatic_action(), "result preview")
            times = []
            start = time.monotonic()
            panel.open_button.invoke()
            wait("Result opened")
            times.append(round(1000 * (time.monotonic()-start)))
            active("Second video")
            check(submitted[5:] == ["Videos", "Second video"] and seen[7:] == submitted[5:], "video order")
            requested.clear()
            panel.text.set("Open the first Stack Overflow question for python lists")
            start = time.monotonic()
            panel.open_button.invoke()
            wait("Result opened")
            times.append(round(1000 * (time.monotonic()-start)))
            active("First question")
            check(submitted[7:] == ["Questions", "First question"] and seen[9:] == submitted[7:], "question order")
            requested.clear()
            panel.text.set("Search Stack Overflow for python lists and open the question about slice notation")
            check("slice notation" in panel.detail.cget("text") and not panel.automatic_action(), "title preview")
            start = time.monotonic()
            panel.open_button.invoke()
            wait("Result opened")
            times.append(round(1000 * (time.monotonic()-start)))
            active("Question by title")
            check(submitted[9:] == ["Questions", "Question by title"] and seen[11:] == submitted[9:], "wrong title")
            requested.clear()
            panel.text.set("Search Stack Overflow for python lists and open the result containing python lists")
            panel.open_button.invoke()
            wait("Several results match")
            active("Questions")
            check(submitted[11:] == ["Questions"] and seen[13:] == ["Questions"], "ambiguous link opened")
            requested.clear()
            stop_after_match = True
            panel.text.set("Search YouTube for board design then open the second result")
            panel.open_button.invoke()
            wait()
            active("Videos")
            check(panel.stop.is_set() and len(matches) == 4 and submitted[12:] == ["Videos"] and
                  seen[14:] == ["Videos"], "handoff after stop")
            check(not session.router and not any(word in str(run.events).lower() for word in
                  ("github", "kicad", "reddit", "youtube", "wikipedia", "instrument", authority,
                   "labvideo", "12345678", "87654321", "design", "python lists", "slice notation")), "web log")
            return dict(browser=browser, voice=True, confirmed=3, redirects_rejected=2, stopped=True,
                        search_then_open=3, two_step_ms=times, ambiguous=True, stopped_after_match=True)
        finally:
            panel.close()
            run.finish(False)
            lab.isolated(desk, name)
            if images:
                for hwnd, _, _ in owned(desk, job, images[0]):
                    lab.user.PostMessageW(hwnd, 0x10, 0, 0)
                # A closed window can outlive its final profile writes. Wait
                # on only the process handles created for this private job.
                deadline = time.monotonic()+15
                for child in children:
                    remaining = max(0, int(1000 * (deadline-time.monotonic())))
                    check(lab.kernel.WaitForSingleObject(child.process, remaining) == 0, "browser shutdown")
