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
from benchmarks.editor_navigation_lab import check_code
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
    "Functions": """
    <a href="../">Reference</a>
    <a href="control.html">Reference</a>
    <a href="private/secret.html">Reference</a>
    <a href="functions.html">Reference index</a>
    <a href="reference.html">Reference examples</a>
    <a href="https://docs.python.org.example.invalid/3/tutorial/ref.html">Reference</a>""",
    "Customization": """
    <a href="control.html">Customization</a>
    <a href="keyboard.html">Keyboard</a>""",
    "Keyboard": """
    <a href="other.html">Keyboard shortcuts overview</a>
    <a href="keys.html">Keyboard shortcuts</a>""",
    "Keyboard shortcuts": """
    <a href="control.html">Audio</a>
    <a href="functions.html">Sound</a>
    <a href="functions.html">Mouse shortcuts</a>""",
    "Control flow": """
    <a href="custom.html">Customization</a>
    <a href="private/keys.html">Keyboard shortcuts</a>
    <a href="https://outside.invalid/keys.html">Keyboard shortcuts</a>
    <a href="control.html">This page</a>
    <a href="changed.html">Next chapter</a>
    <a href="functions.html">More Functions</a>""",
    "Repositories": """
    <a href="https://github.com.example.invalid/lab/decoy">lab/decoy</a>
    <a href="https://github.com/lab/wrong">lab/other</a>
    <a href="https://github.com/lab/project/issues">lab/project</a>
    <a href="https://github.com/settings/profile">Profile</a>
    <h3><a href="https://github.com/lab/board-tools">lab/board-tools</a></h3>""",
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


TOPICS = {
    "topic-chrome": {"code.visualstudio.com/docs/python/debugging": "Python debugging in VS Code"},
    "topic-pair-ai-chrome": {"code.visualstudio.com/docs/python/debugging": "Python debugging in VS Code"},
    "topic-msedge": {
        "code.visualstudio.com/docs/python/debugging": "Python debugging in VS Code",
        "code.visualstudio.com/docs/configure/keybindings": "Unrelated chapter",
        "learn.microsoft.com/en-us/windows/powertoys/fancyzones": "Moved chapter",
    },
    "topic-ai-chrome": {"docs.python.org/3/tutorial/errors.html": "8. Errors and Exceptions - Python"},
}


def topic_trial(topic, panel, run, wait, active, children, requested, submitted, seen):
    """Exercise the real panel, accessibility helpers and local model using public, synthetic requests."""
    debug = "Python debugging in VS Code"
    if topic == "topic-pair-ai-chrome":
        from skyfall.router import ViewerRouter
        choices = []
        choose = ViewerRouter.choose

        def observe_choice(router, prompt, menu):
            choices.append(tuple(menu))
            return choose(router, prompt, menu)

        panel.checkbox.invoke()
        wait()
        panel.text.set("How do I use breakpoints for Python in VS Code with docs in Chrome?")
        panel.preview()
        check(panel.open_button.cget("text") == "Open both" and not requested, "AI pair preview")
        with patch.object(ViewerRouter, "choose", observe_choice):
            panel.open_button.invoke()
            wait("Guide and tool opened")
        check(choices == [("debug", "pydebug", "abstain")] and seen == submitted == [debug] and
              len(children) == 3 and len(requested) == 2, "AI pair choice or handoff")
        row = panel.session.router.row
        check(row["vram_spill"] is False and row["num_ctx"] == 2048, "AI pair residency")
        browser, code = requested
        check(active(debug)[0] == browser, "wrong paired browser")
        check_code(code, children[-1].pid, "debug", hidden=True)
        requested.clear()
        panel.replay.invoke()
        check(panel.text.get() == "Show me Python debugging in VS Code with docs in Chrome" and not requested
              and not panel.busy, "AI pair replay preview")
        with patch.object(panel.session, "model_call", side_effect=RuntimeError("unexpected replay inference")):
            panel.open_button.invoke()
            wait("Guide and tool opened")
        check(requested == [browser, code] and seen == submitted == [debug] and len(children) == 3, "pair replay")
        check_code(code, children[-1].pid, "debug", hidden=True)
        actions = [(e["status"], e.get("via")) for e in run.events if e["event"] == "editor_navigation"]
        check(actions == [("opened", "view"), ("present", None)], "unexpected editor selection")
        return dict(browser="Chrome", model=row["selected_model"], num_ctx=row["num_ctx"],
                    vram_spill=row["vram_spill"], calls=len(choices), hidden=True, replay=True)

    if topic == "topic-chrome":
        phrase = "Show me how to debug Python in VS Code with docs in Chrome"
        with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
            audio = synthesize(sample, phrase.lower(), "Zira")
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        check(draft.text == phrase, "paired speech mismatch")
        panel.voice_draft(draft)
        panel.preview()
        check("Python debugging" in panel.detail.cget("text") and panel.open_button.cget("text") == "Open both"
              and not panel.busy and not children and not requested, "paired preview")
        panel.launch_toggle.invoke()
        for toggle in (panel.auto_toggle, panel.site_toggle):
            toggle.invoke()
            panel.voice_draft(draft)
            check(not panel.automatic_action() and not panel.busy and not children and not requested,
                  "one permission started a pair")
            toggle.invoke()
        panel.auto_toggle.invoke()
        panel.site_toggle.invoke()
        # A browser choice in the dark guide must only populate a preview,
        # even when all three automatic permissions have been enabled.
        panel.open_guide("VS Code Python debugging")
        root = panel.root
        root.update()
        modal, = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and "App guide" in w.title()]

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def select(text):
            button, = [w for w in widgets(modal) if isinstance(w, (tk.Radiobutton, tk.Button))
                       and w.cget("text") == text and w.winfo_ismapped()]
            check(button.winfo_width() >= button.winfo_reqwidth(), "clipped " + text)
            button.invoke()
            root.update()

        select("Docs")
        select("Edge")
        check(all(w.cget("bg") not in ("#ffffff", "#f4f7fa", "white") for w in widgets(modal)
                  if isinstance(w, (tk.Label, tk.Frame, tk.Entry, tk.Button, tk.Listbox))), "light guide")
        select("With Run and Debug")
        check(not panel.busy and not children and not requested and panel.automatic_action() and
              panel.text.get() == "Show me Python debugging in VS Code with docs in Edge", "docs action without consent")
        # Two cold starts, one browser handoff and one editor action. Do not
        # spend even the first action if the final destination cannot fit.
        with patch.dict(panel.session.config["safety"], max_batch=3):
            panel.voice_draft(draft)
            wait("Batch limit")
            check(not children and not requested and not submitted, "partial start before reserving both apps")
        panel.voice_draft(draft)
        wait("Guide and tool opened")
        browser, _ = active(debug)
        check(submitted == seen == [debug] and len(children) == 3 and len(requested) == 2
              and requested[0] == browser and requested[1] != browser, "paired startup order")
        check_code(requested[1], children[-1].pid, "debug")
        requested.clear()
        before = len(run.events)
        original = run.emit

        def stop_before_editor(row):
            original(row)
            if row["event"] == "browser_navigation" and row["status"] in ("opened", "present"):
                panel.stop.set()

        with patch.object(run, "emit", side_effect=stop_before_editor):
            panel.voice_draft(draft)
            wait()
        active(debug)
        events = [row for row in run.events[before:] if row["event"] in ("browser_navigation", "editor_navigation")]
        check(panel.stop.is_set() and requested == [browser] and seen == submitted == [debug] and len(children) == 3
              and len(events) == 1 and events[0]["event"] == "browser_navigation" and events[0]["status"] == "present",
              "editor dispatch or duplicate handoff after stop")
        return dict(browser="Chrome", voice=True, paired=True, tool="debug", stopped_before_editor=True, docs_preview=True)

    def find(text, expected):
        requested.clear()
        panel.text.set(text)
        panel.preview()
        check(not panel.busy and not requested and panel.open_button.cget("text") == "Find topic", "topic preview")
        panel.open_button.invoke()
        wait(expected)

    if topic == "topic-msedge":
        text = "Find Python debugging in the VS Code docs in Edge"
        find(text, "Topic opened")
        active(debug)
        find(text, "Topic already open")
        active(debug)
        check(seen == submitted == [debug], "duplicate topic tab")
        # Each individual signal must be insufficient. First send the exact address
        # with a wrong title, then the expected title at a different address.
        find("Find keyboard shortcuts in the VS Code docs in Edge", "Check the topic")
        active("Unrelated chapter")
        find("Find keyboard shortcuts in the VS Code docs in Edge", "Check the topic")
        check(seen == submitted == [debug, "Unrelated chapter"], "reopened mismatched article")
        find("Find window layouts in the PowerToys docs in Edge", "Check the topic")
        active("FancyZones Window Manager for Windows")
        check(submitted == [debug, "Unrelated chapter", "Moved chapter"] and
              seen == submitted + ["FancyZones Window Manager for Windows"], "topic redirect or replay")
        return dict(browser="Edge", reused=True, wrong_title=True, redirect_rejected=True)

    check(topic == "topic-ai-chrome", "unknown topic test")
    text = "Find how to handle errors in the Python docs in Chrome"
    session = panel.session
    with patch.object(session, "model_call", wraps=session.model_call) as calls:
        find(text, "Local AI is off")
        check(not session.router and not calls.called and not children and not requested, "AI before opt-in")
        panel.checkbox.invoke()
        wait()
        find(text, "Topic opened")
        active("8. Errors and Exceptions - Python")
        check(calls.call_count == 1 and submitted == seen == ["8. Errors and Exceptions - Python"],
              "extra model call or wrong chapter")
        row = session.router.row
        check(row["selected_model"] and row["vram_spill"] is False and row["num_ctx"] == 2048, "topic residency")
        return dict(browser="Chrome", model=row["selected_model"], calls=calls.call_count,
                    vram_spill=row["vram_spill"], num_ctx=row["num_ctx"], verified=True)


def exercise_sites(name, home, job, app):
    topic = app if app in TOPICS else None
    guides = app.startswith("guide-")
    reveal = app.startswith("reveal-")
    sections = app.startswith("sections-")
    context = app.startswith("context-")
    recovery = app.startswith("recover-")
    app = app.removeprefix("sections-").removeprefix("reveal-").removeprefix("context-").removeprefix("recover-")
    discover = recovery or context or sections or reveal or app.startswith("discover-")
    inferred = app.startswith("discover-ai-")
    app = app.removeprefix("discover-ai-" if inferred else "discover-")
    reuse = app.startswith("reuse-")
    app = topic.rsplit("-", 1)[1] if topic else app.removeprefix("guide-").removeprefix("reuse-")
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
    paired = topic in ("topic-chrome", "topic-pair-ai-chrome")
    if paired:
        editor_home = home / "editor"
        editor_flags = profile_flags("code", editor_home, name, hidden_bar=topic == "topic-pair-ai-chrome")
        check("--disable-extensions" in editor_flags and "--host-resolver-rules=MAP * ~NOTFOUND" in editor_flags
              and "--proxy-server=127.0.0.1:1" in editor_flags, "offline editor required")
    catalog = {"docs.python.org/3/": "Python guide", "docs.python.org/3/tutorial/": "Python tutorial",
               "docs.python.org/3/tutorial/control.html": "Control flow",
               "docs.python.org/3/tutorial/functions.html": "Functions",
               "docs.python.org/3/tutorial/reference.html": "Reference examples",
               "docs.python.org/3/tutorial/custom.html": "Customization",
               "docs.python.org/3/tutorial/keyboard.html": "Keyboard",
               "docs.python.org/3/tutorial/keys.html": "Keyboard shortcuts",
               "docs.python.org/3/tutorial/other.html": "Other",
               "docs.python.org/3/tutorial/changed.html": "Changed chapter",
               "github.com/": "Project page", "www.youtube.com/results?search_query=KiCad+tutorials": "Search page",
               "www.wikipedia.org/": "Redirect", "www.reddit.com/": "Forum",
               "www.bing.com/search?q=instrument": "Changed query",
               "www.google.com/search?q=Audacity+ripple+editing+Windows+help": "Manual search",
               "www.youtube.com/results?search_query=board+design": "Videos",
               "www.youtube.com/watch?v=labVideo002": "Second video",
               "github.com/search?q=board+tools": "Repositories",
               "github.com/lab/board-tools": "Board tools repository",
               "stackoverflow.com/search?q=python+lists": "Questions",
               "stackoverflow.com/questions/12345678/": "First question",
               "stackoverflow.com/questions/87654321/": "Question by title"}
    if reuse:
        catalog = {"github.com/": "GitHub project", "www.reddit.com/": "YouTube decoy",
                   "www.youtube.com/": "Unexpected visit"}
    if topic:
        catalog = TOPICS[topic]
    if context:
        catalog["docs.python.org/3/tutorial/keys.html"] = "Shortcuts for the keyboard"
        catalog["docs.python.org/3/tutorial/audio.html"] = "Latency in audio playback"
        catalog["docs.python.org/3/tutorial/reference.html"] = "Reference for functions"
    prefix = "/" + name + "/"
    pages = {prefix + path: title for path, title in catalog.items()}
    moved = "learn.microsoft.com/en-us/windows/powertoys/unexpected"
    if topic == "topic-msedge":
        pages[prefix + moved] = "FancyZones Window Manager for Windows"
    elif not topic:
        pages[prefix + "www.bing.com/search?q=puzzle"] = "Other results"
    seen = []
    links = LINKS.copy()
    if recovery:
        links["Python guide"] = ('<a href="tutorial/other.html">Keyboard shortcuts</a>'
                                 '<a href="tutorial/keys.html">Keyboard shortcuts overview</a>')
        links["Other"] = '<a href="functions.html">Keyboard shortcuts</a>'
        links["Keyboard shortcuts"] = ('<a href="changed.html">Mouse shortcuts</a>'
                                       '<a href="reference.html">Mouse shortcuts overview</a>')
    if context:
        # A redesigned manual repeats only the final noun inside each category.
        if not inferred:
            links["Python guide"] = '<a href="tutorial/custom.html">Customization</a>'
        links["Customization"] = '<a href="other.html">Shortcuts</a>' + links["Customization"]
        links["Keyboard"] = ('<a href="other.html">Shortcuts for the mouse</a>'
                             '<a href="keys.html">Shortcuts</a>')
        links["Shortcuts for the keyboard"] = ('<a href="other.html">Latency</a>'
                                               '<a href="audio.html">Latency for audio playback</a>')
        links["Latency in audio playback"] = ('<a href="other.html">Settings for the mixer</a>'
                                              '<a href="keys.html">Settings in mixer</a>'
                                              '<a href="functions.html">Commands for the keyboard</a>')
        links["Functions"] = ('<a href="other.html">Reference for classes</a>'
                              '<a href="reference.html">Reference</a>')
    if reveal:
        below = "<br>" * 250
        index = "".join(f'<a href="ref-{n}.html">Appendix {n}</a> ' for n in range(180))
        links["Python guide"] = index + below + links["Python guide"]
        links["Python tutorial"] = ('<div contenteditable="true"><a href="other.html">Control flow</a></div>'
                                     + below + links["Python tutorial"])
        links["Keyboard"] = ('<a href="other.html">Keyboard shortcuts overview</a>' + below +
                             '<a href="keys.html">Keyboard shortcuts</a>')
        links["Keyboard shortcuts"] = ('<a id="replace" href="functions.html">More functions</a>'
                                       '<a href="control.html">Audio</a>' + below +
                                       '<a href="functions.html">Sound</a>' + below +
                                       '<a id="swap" href="functions.html">Functions</a>')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != authority or self.path not in pages:
                self.send_error(404)
                return
            title = pages[self.path]
            seen.append(title)
            if title in ("Redirect", "Changed query", "Changed chapter", "Moved chapter"):
                self.send_response(302)
                other = {"Redirect": "github.com/", "Changed query": "www.bing.com/search?q=puzzle",
                         "Changed chapter": "docs.python.org/3/tutorial/functions.html", "Moved chapter": moved}
                self.send_header("Location", prefix + other[title])
                self.end_headers()
                return
            html = links.get(title, "")
            policy = "default-src 'none'"
            if reveal and title == "Keyboard shortcuts":
                from hashlib import sha256
                from base64 import b64encode
                script = ("addEventListener('scroll',()=>{if(scrollY>3000){let link=document.getElementById('swap');"
                          "link.href='other.html';document.title='Keyboard shortcuts '+link.getAttribute('href')}"
                          "else if(scrollY<200){let old=document.getElementById('replace');let next=old.cloneNode(true);"
                          "next.href='other.html';old.replaceWith(next)}})")
                html += "<script>" + script + "</script>"
                policy += "; script-src 'sha256-" + b64encode(sha256(script.encode()).digest()).decode() + "'"
            data = ("<!doctype html><meta charset=utf-8><title>" + title +
                    "</title><h1>Offline page</h1><input type=password>" + html).encode("ascii")
            self.send_response(200)
            self.send_header("Content-Security-Policy", policy)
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
            editor = paired and exe.stem.lower() == "code"
            check(exe.is_file() and (editor or exe.stem.lower() == app) and args[0] == str(exe) and not options["shell"],
                  "wrong executable")
            if editor:
                check(len(args) == 1 and len(images) == 1 and not (exe.parent/"data").exists() and
                      submitted == seen == ["Python debugging in VS Code"] and
                      any(row["event"] == "browser_navigation" and row["status"] == "opened" for row in run.events),
                      "unexpected editor launch")
                images.append(exe)
                command = [exe, *editor_flags]
            elif len(args) == 1:
                check(not images, "repeated startup")
                images.append(exe)
                command = [exe, *flags]
            else:
                check(len(args) == 2 and images == [exe] and args[1] in {base + key for key in catalog},
                      "nonlocal handoff")
                submitted.append(catalog[args[1][len(base):]])
                command = [exe, *(f for f in flags[:-1] if f != "--new-window"), args[1]]
            profile = editor_home if editor else home
            env = {key: value for key, value in options["env"].items() if key.upper() in
                   ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
            env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(profile/"tmp"), TMP=str(profile/"tmp"),
                       HOME=str(profile), USERPROFILE=str(profile), APPDATA=str(profile/"roaming"),
                       LOCALAPPDATA=str(profile/"local"),
                       HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
            with patch.dict(os.environ, env, clear=True):
                child = stack.enter_context(lab.launch(desk, name, command, profile))
                children.append(child)
                return child

        def activate(handle):
            lab.isolated(desk, name)
            check(any(h == handle for image in images for h, _, _ in owned(desk, job, image)), "wrong foreground")
            requested.append(handle)
            if preempt:
                panel.stop.set()
            return True

        def wait(expected=None):
            deadline = time.monotonic() + (85 if topic or inferred else 36)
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
                                         property(lambda task: base + (task.site if task.scoped else web_guides.GUIDES[task.site][0]))))
        try:
            wait()
            check(panel.site_toggle.winfo_ismapped() and not panel.auto_sites.get(), "website default")
            if reuse:
                suffix = " in " + browser
                phrase = "Switch to GitHub tab or open it" + suffix
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    audio = synthesize(sample, "switch to git hub tab or open it" + suffix.lower(), "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named")
                check(draft.text == phrase, "reuse voice mismatch")
                panel.site_toggle.invoke()
                panel.launch_toggle.invoke()
                panel.voice_draft(draft)
                wait()
                check(not images and not panel.automatic_action(), "unexpected switch permission")
                panel.auto_toggle.invoke()
                panel.voice_draft(draft)
                wait("Website opened")
                active("GitHub project")
                requested.clear()
                for command, expected, title in (
                        (phrase, "Existing tab verified", "GitHub project"),
                        ("Open Reddit" + suffix, "Website opened", "YouTube decoy"),
                        (phrase, "Existing tab verified", "GitHub project"),
                        ("Undo tab switch" + suffix, "Tab restored", "YouTube decoy"),
                        ("Switch to YouTube tab or open it" + suffix, "Check the address", "YouTube decoy"),
                        ("Open GitHub" + suffix, "Website opened", "GitHub project"),
                        (phrase, "Several tabs match", "GitHub project")):
                    if command.startswith("Undo"):
                        panel.undo.invoke()
                        check(panel.text.get() == command, "missing tab undo")
                    else:
                        panel.text.set(command)
                    panel.open_button.invoke()
                    wait(expected)
                    active(title)
                    requested.clear()
                check(submitted == seen == ["GitHub project", "YouTube decoy", "GitHub project"], "extra handoff")
                check(not session.router and not any(word in str(run.events).lower() for word in
                      ("github", "youtube", "reddit", authority)), "reuse log")
                return dict(browser=browser, voice=True, reuse=True, undo=True, decoy=True, duplicate=True)
            if topic:
                result = topic_trial(topic, panel, run, wait, active, children, requested, submitted, seen)
                check(topic in ("topic-ai-chrome", "topic-pair-ai-chrome") or not session.router,
                      "unexpected AI for exact topic")
                check(not any(term in str(run.events).lower() for term in (
                    authority, "docs.python.org", "code.visualstudio.com", "learn.microsoft.com",
                    "python debugging", "debug python", "errors and exceptions", "handle errors", "breakpoints",
                    "keyboard shortcuts", "unrelated chapter", "window layouts", "fancyzones")), "topic log")
                return result
            if discover:
                panel.site_toggle.invoke()
                panel.launch_toggle.invoke()
                panel.auto_toggle.invoke()

                def find(command, expected, maximum, draft=None):
                    requested.clear()
                    before = list(submitted)
                    if draft:
                        check(draft.text == command + " in " + browser, "wrong voice command")
                        panel.voice_draft(draft)
                    else:
                        panel.text.set(command + " in " + browser)
                        panel.open_destination(automatic=True)
                    check(not panel.busy and not panel.automatic_action() and before == submitted and
                          panel.open_button.cget("text") == "Find page" and
                          f"up to {maximum}" in panel.detail.cget("text").lower(), "review missing for " + command)
                    panel.open_button.invoke()
                    wait(expected)

                if recovery:
                    find("Open Python docs and find Keyboard shortcuts", "Topic found", 4)
                    active("Keyboard shortcuts")
                    check(seen == submitted == ["Python guide", "Other", "Keyboard shortcuts"],
                          f"unexpected recovery {submitted}")
                    find("In the Python docs, find Mouse shortcuts", "Check the guide", 3)
                    active("Functions")
                    check(submitted[3:] == ["Changed chapter"] and seen[3:] == ["Changed chapter", "Functions"],
                          "retried a redirect")
                    return dict(browser=browser, recovered=True, redirect_stopped=True, model_calls=0)

                if context and not inferred:
                    find("Open Python docs and find Keyboard shortcuts", "Topic found", 4)
                    active("Shortcuts for the keyboard")
                    check(seen == submitted == ["Python guide", "Customization", "Keyboard",
                                               "Shortcuts for the keyboard"], "wrong contextual route")
                    find("In the Python docs, find Keyboard shortcuts", "Topic found", 3)
                    check(len(submitted) == 4, "reopened current topic")
                    find("In the Python docs, find Audio playback latency", "Topic found", 3)
                    active("Latency in audio playback")
                    find("In the Python docs, find Mixer settings", "Several links match", 3)
                    check(len(submitted) == 5, "ambiguous topic opened")
                    find("In the Python docs, find Keyboard commands", "Check the guide", 3)
                    active("Functions")
                    check(len(submitted) == 6 and seen == submitted and not session.router, "unexpected navigation")
                    find("In the Python docs, find Functions reference", "Topic found", 3)
                    active("Reference for functions")
                    check(len(submitted) == 7 and seen == submitted, "wrong current section")
                    check(not any(term in str(run.events).lower() for term in
                                  ("shortcuts", "latency in audio", "reference for functions", authority)),
                          "guide labels in log")
                    return dict(browser=browser, contextual=True, reordered=True, reuse=True,
                                ambiguous=True, wrong_title_rejected=True, model_calls=0)

                if reveal:
                    scrolls = []
                    stop_at_reveal = False
                    original = web_guides.observe

                    def record(guide, send, receive, *args, **kwargs):
                        def write(message):
                            if message == "scroll":
                                scrolls.append(len(submitted))
                            send(message)

                        def read():
                            reply = receive()
                            if stop_at_reveal and reply.startswith("reveal "):
                                panel.stop.set()
                            return reply

                        return original(guide, write, read, *args, **kwargs)

                    stack.enter_context(patch.object(web_guides, "observe", record))
                    find("Open Python docs then follow Tutorial then find Control flow", "Topic found", 4)
                    active("Control flow")
                    check(seen == submitted == ["Python guide", "Python tutorial", "Control flow"]
                          and scrolls == [1, 2], "missing reveal on guide path")
                    find("On docs.python.org/3/tutorial/, find Keyboard shortcuts", "Topic found", 3)
                    active("Keyboard shortcuts")
                    check(seen == submitted and seen[3:] == ["Customization", "Keyboard", "Keyboard shortcuts"]
                          and scrolls == [1, 2, 5], "visible partial beat exact link")
                    find("In the Python docs, find Playback latency", "Several links match", 3)
                    check(scrolls == [1, 2, 5], "scrolled to ambiguous section")
                    with patch.dict(session.config["safety"], max_batch=3):
                        find("In the Python docs, find Functions", "Batch limit", 3)
                    check(scrolls == [1, 2, 5] and len(submitted) == 6, "scroll exceeded budget")
                    stop_at_reveal = True
                    find("In the Python docs, find Functions", None, 3)
                    check(panel.stop.is_set() and scrolls == [1, 2, 5] and len(submitted) == 6, "scroll after stop")
                    stop_at_reveal = False
                    find("In the Python docs, find Functions", "Stopped at the guide", 3)
                    active("Keyboard shortcuts other.html")
                    check(len(seen) == len(submitted) == 6 and scrolls == [1, 2, 5, 6], "changed target opened")
                    find("In the Python docs, find More functions", "Stopped at the guide", 3)
                    active("Keyboard shortcuts other.html")
                    check(len(seen) == len(submitted) == 6 and scrolls == [1, 2, 5, 6, 6], "replacement opened")
                    check(not session.router and not any(word in str(run.events).lower() for word in
                          ("keyboard", "customization", "control flow", authority, "docs.python.org")), "private topic")
                    return dict(browser=browser, pages=6, reveals=len(scrolls), exact_preferred=True, limit=True, stop=True,
                                ambiguous_stopped=True, changed_stopped=True, replacement_stopped=True, model_calls=0)
                if inferred:
                    from skyfall.router import ViewerRouter
                    calls = []
                    choose = ViewerRouter.choose

                    def observe_choice(router, prompt, menu):
                        check(not any(term in prompt.lower() for term in
                              (authority, "docs.python.org", "://", "reference examples", "functions.html")),
                              "browser information in prompt")
                        if sections:
                            check("tutorial" not in prompt.lower(), "section leaked to model")
                        calls.append(tuple(menu))
                        return choose(router, prompt, menu)

                    panel.checkbox.invoke()
                    wait()
                    keys = "On docs.python.org/3/tutorial/, how do I remap keys for commands"
                    command = ("Open Python docs then follow Tutorial then find how to use loops" if sections else
                               "Open Python docs and find how to repeat a block of code")
                    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                        audio = synthesize(sample, command.lower() + " in " + browser.lower(), "Zira")
                        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="named")
                    with patch.object(ViewerRouter, "choose", observe_choice):
                        find(command, "Topic found", 4, draft)
                        active("Control flow")
                        find(keys, "Topic found", 3)
                        target = "Shortcuts for the keyboard" if context else "Keyboard shortcuts"
                        active(target)
                    check(seen == submitted == ["Python guide", "Python tutorial", "Control flow",
                          "Customization", "Keyboard", target], "wrong inferred route")
                    check(len(calls) == 2 and "control_flow" in calls[0] and
                          calls[1] == ("hotkeys", "mouse", "abstain"), "model scope")
                    with patch.object(session, "model_call", side_effect=RuntimeError("unexpected inference")):
                        find(keys, "Topic found", 3)
                    check(len(seen) == len(submitted) == 6 and len(panel.work.guide_meanings) == 2,
                          "wrong replay")
                    row = session.router.row
                    check(row["vram_spill"] is False and row["num_ctx"] == 2048, "model residency")
                    panel.checkbox.invoke()
                    wait()
                    check(not panel.work.guide_meanings, "stale AI meanings")
                    check(not any(term in str(run.events).lower() for term in
                          ("keyboard shortcuts", "remap keys", "repeat a", authority, "docs.python.org")), "log")
                    return dict(browser=browser, voice=True, model=row["selected_model"], calls=len(calls),
                                num_ctx=row["num_ctx"], vram_spill=row["vram_spill"], replay=True)

                if sections:
                    find("Open Python docs then follow Tutorial then find Control flow", "Topic found", 4)
                    active("Control flow")
                    check(seen == submitted == ["Python guide", "Python tutorial", "Control flow"], "section entry")
                    find("On docs.python.org/3/tutorial/, follow Customization then find Keyboard shortcuts",
                         "Topic found", 3)
                    active("Keyboard shortcuts")
                    check(seen == submitted and seen[3:] == ["Customization", "Keyboard", "Keyboard shortcuts"],
                          "missed intermediate section")
                    find("In the Python docs, follow Mouse shortcuts then find Reference", "Check the guide", 3)
                    active("Functions")
                    check(len(seen) == 7 and seen == submitted and seen[-1] == "Functions", "wrong section accepted")
                    check(not session.router and not any(word in str(run.events).lower() for word in
                          ("keyboard", "customization", "control flow", authority, "docs.python.org")), "section log")
                    return dict(browser=browser, verified_sections=True, wrong_section_stopped=True, model_calls=0)

                find("Open Python docs and find Control flow", "Topic found", 4)
                active("Control flow")
                check(seen == submitted == ["Python guide", "Python tutorial", "Control flow"], "tutorial route")
                find("On docs.python.org/3/tutorial/, find Keyboard shortcuts", "Topic found", 3)
                active("Keyboard shortcuts")
                check(len(seen) == 6 and seen == submitted and
                      seen[-3:] == ["Customization", "Keyboard", "Keyboard shortcuts"], "wrong section")
                find("In the Python docs, find Keyboard shortcuts", "Topic found", 3)
                find("In the Python docs, find Playback latency", "Several links match", 3)
                check(len(seen) == len(submitted) == 6, "duplicate tab or ambiguous destination")
                find("In the Python docs, find Mouse shortcuts", "Check the guide", 3)
                active("Functions")
                check(len(submitted) == 7 and seen == submitted and submitted[-1] == "Functions", "title mismatch")
                check(not session.router and not any(word in str(run.events).lower() for word in
                      ("keyboard", "customization", "control flow", authority, "docs.python.org")), "private topic")
                return dict(browser=browser, two_hops=True, three_hops=True, reuse=True, ambiguous=True,
                            wrong_title_rejected=True, model_calls=0)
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

                def scoped(route, expected):
                    requested.clear()
                    panel.text.set(route + suffix)
                    panel.open_destination(automatic=True)
                    check(not panel.busy and not panel.automatic_action() and
                          panel.open_button.cget("text") == "Follow links" and
                          "Reference" in panel.detail.cget("text"), "typed scope requires preview and click")
                    panel.open_button.invoke()
                    wait(expected)

                scoped("On docs.example.org/manual/, follow Reference", "Check the current tab")
                check(len(submitted) == 7, "unrelated origin visited")
                scoped("On docs.python.org/3/tutorial/, follow Reference then follow More Functions", "Stopped at the guide")
                active("Control flow")
                check(len(submitted) == 8 and submitted[-1] == seen[-1] == "Control flow", "scope or cycle")
                scoped("On docs.python.org/3/tutorial/, follow More Functions then follow Reference examples",
                       "Guide opened")
                active("Reference examples")
                check(len(submitted) == 10 and submitted[-2:] == seen[-2:] == ["Functions", "Reference examples"],
                      "incomplete scoped route")
                check(not session.router and not any(word in str(run.events).lower() for word in
                      ("tutorial", "python guide", "control flow", "functions", authority, "docs.python.org",
                       "reference", "docs.example.org")), "guide log")
                return dict(browser=browser, voice=True, current=True, chain=3, ambiguous=True,
                            wrong_guide=True, self_link=True, stopped=True, redirect_rejected=True, typed_scope=True)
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
            # No network or default-browser fallback, even with automatic sites enabled.
            root = panel.root
            with patch("webbrowser.open_new_tab") as external, patch("tkinter.messagebox.askyesno") as confirm:
                panel.open_guide("Audacity ripple editing")
                root.update()
                modal, = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and "App guide" in w.title()]

                def controls(parent):
                    for child in parent.winfo_children():
                        yield child
                        yield from controls(child)

                for caption in ("Docs", "Chrome" if app == "chrome" else "Edge", "Review web search"):
                    button, = [w for w in controls(modal) if isinstance(w, (tk.Radiobutton, tk.Button))
                               and w.cget("text") == caption and w.winfo_ismapped()]
                    check(button.winfo_width() >= button.winfo_reqwidth(), "clipped " + caption)
                    button.invoke()
                    root.update()
                check(not external.called and not confirm.called and not panel.busy and not panel.automatic_action()
                      and len(submitted) == 2 and not requested and panel.reviewed_web_request.app == app and
                      "Audacity ripple editing Windows help" in panel.detail.cget("text"), "unreviewed guide search")
            panel.open_button.invoke()
            wait("Website opened")
            active("Manual search")
            check(submitted == seen == ["Project page", "Search page", "Manual search"], "guide handoff")
            requested.clear()
            panel.attach(pid, handle)
            wait()
            check(not panel.auto_sites.get() and not panel.auto_open.get(), "stale consent")
            panel.text.set("Switch to my Reddit tab")
            panel.open_button.invoke()
            wait("No matching tab")
            check(panel.site_fallback.winfo_ismapped() and len(submitted) == 3, "unsolicited fallback")
            panel.site_fallback.invoke()
            wait("Website opened")
            active("Forum")
            requested.clear()
            panel.text.set("Open Wikipedia")
            panel.open_button.invoke()
            wait("Check the browser")
            active("Project page")
            check(submitted == ["Project page", "Search page", "Manual search", "Forum", "Redirect"] and
                  seen == submitted + ["Project page"], "unexpected request count")
            requested.clear()
            panel.text.set("Search Bing for instrument")
            panel.open_button.invoke()
            wait("Check the browser")
            active("Other results")
            panel.open_button.invoke()
            check(not panel.busy and panel.reviewed_web_request and len(submitted) == 6 and
                  seen[6:] == ["Changed query", "Other results"], "query replay or missed redirect")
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
            check(submitted[6:] == ["Videos", "Second video"] and seen[8:] == submitted[6:], "video order")
            requested.clear()
            panel.text.set("Open the first Stack Overflow question for python lists")
            start = time.monotonic()
            panel.open_button.invoke()
            wait("Result opened")
            times.append(round(1000 * (time.monotonic()-start)))
            active("First question")
            check(submitted[8:] == ["Questions", "First question"] and seen[10:] == submitted[8:], "question order")
            requested.clear()
            panel.text.set("Search Stack Overflow for python lists and open the question about slice notation")
            check("slice notation" in panel.detail.cget("text") and not panel.automatic_action(), "title preview")
            start = time.monotonic()
            panel.open_button.invoke()
            wait("Result opened")
            times.append(round(1000 * (time.monotonic()-start)))
            active("Question by title")
            check(submitted[10:] == ["Questions", "Question by title"] and seen[12:] == submitted[10:], "wrong title")
            requested.clear()
            panel.text.set("Search Stack Overflow for python lists and open the result containing python lists")
            panel.open_button.invoke()
            wait("Several results match")
            active("Questions")
            check(submitted[12:] == ["Questions"] and seen[14:] == ["Questions"], "ambiguous link opened")
            requested.clear()
            stop_after_match = True
            panel.text.set("Search YouTube for board design then open the second result")
            panel.open_button.invoke()
            wait()
            active("Videos")
            check(panel.stop.is_set() and len(matches) == 4 and submitted[13:] == ["Videos"] and
                  seen[15:] == ["Videos"], "handoff after stop")
            check(not session.router and not any(word in str(run.events).lower() for word in
                  ("github", "kicad", "reddit", "youtube", "wikipedia", "instrument", authority,
                   "ripple", "labvideo", "12345678", "87654321", "design", "python lists", "slice notation")), "web log")
            stop_after_match = False
            requested.clear()
            panel.text.set("Open the first GitHub repository for board tools" if app == "chrome" else
                           "Search GitHub for board tools then open the repository containing board")
            panel.open_button.invoke()
            wait("Result opened")
            active("Board tools repository")
            check(submitted[14:] == ["Repositories", "Board tools repository"] and seen[16:] == submitted[14:],
                  "wrong repository")
            check("board-tools" not in str(run.events).lower(), "repository log")
            return dict(browser=browser, voice=True, manual_search=True, confirmed=3, redirects_rejected=2, stopped=True,
                        search_then_open=4, two_step_ms=times, ambiguous=True, stopped_after_match=True)
        finally:
            panel.close()
            run.finish(False)
            lab.isolated(desk, name)
            if images:
                for image in images:
                    for hwnd, _, _ in owned(desk, job, image):
                        lab.user.PostMessageW(hwnd, 0x10, 0, 0)
                # A closed window can outlive its final profile writes. Wait
                # on only the process handles created for this private job.
                deadline = time.monotonic()+15
                for child in children:
                    remaining = max(0, int(1000 * (deadline-time.monotonic())))
                    check(lab.kernel.WaitForSingleObject(child.process, remaining) == 0, "browser shutdown")
