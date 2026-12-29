"""Exercise the product on a private desktop with a temporary offline browser profile."""
from contextlib import closing, contextmanager, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.named_window_lab import foreground
from benchmarks.voice_lab import chunks, synthesize
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, guide_vocabulary, transcribe
from skyfall.windows import compiled_helper


def text_trial(desk, name, pid, hwnd, window, app):
    from skyfall.ask import Workspace
    from skyfall.interruption import ApprovalStop
    run = Run()
    boundary = (100, hwnd)
    states = []
    with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
        work.connect(pid, hwnd, writable=True)
        with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
            from skyfall import page_text
            from skyfall.ollama import ProbeError
            launch = page_text.helper_process
            stop = ApprovalStop()

            @contextmanager
            def interrupt(*args, **kwargs):
                with launch(*args, **kwargs) as (child, receive):
                    def intercept(**options):
                        reply = receive(**options)
                        if reply == "ready":
                            stop.set()
                        return reply
                    yield child, intercept

            lab.isolated(desk, name)
            if os.environ.get("OCU_TOPIC_TRIAL") == "1":
                command = "Find the section about getting my money back on this page in " + app

                def search(query, expected, ai=True):
                    lab.isolated(desk, name)
                    result = work.locate_text(query, boundary=boundary, stop=ApprovalStop(), ai=ai)
                    check(result.outcome == expected, f"{app} topic expected {expected} got {result.outcome}")
                    check(window() == [(hwnd, pid)] and work.passage is None, "unexpected interaction")
                    states.append(result.outcome)

                search(command, "no_ai", False)
                with patch.object(page_text, "suggest", return_value=("shipping fees", "delivery times")):
                    search(command.replace("getting my money back", "shipping"), "ambiguous")
                check(not session.router, "early inference")
                search(command, "opened")
                with patch.object(session, "model_call", side_effect=AssertionError("unnecessary inference")):
                    search(command, "present")
                    search("Go to the destination visible heading on this page", "present", False)
                search(command.replace("getting my money back", "how long delivery takes"), "opened")
                search("Go to the delivery times heading on this page", "present", False)
                check(not any(word in str(run.events).lower() for word in
                              ("money back", "refund", "help library", "shipping", "destination visible", "delivery")), "text in audit")
                model = session.router.row["selected_model"]
                run.finish(False)
                return [app, model, states]
            if os.environ.get("OCU_SECTION_TRIAL") == "1":
                request = "Go to the Installation section on this page"
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    audio = synthesize(sample, request.lower() + " in " + app.lower(), "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="named")
                    check(draft.text.lower() == request.lower() + " in " + app.lower(), "section speech mismatch")
                with patch.object(page_text, "helper_process", interrupt):
                    try:
                        attempt = work.locate_text(request, boundary=boundary, stop=stop)
                    except ProbeError as error:
                        check(stop.is_set() and str(error) == "tabs_cancelled", f"unexpected stop {error}")
                        states.append("cancelled")
                    else:
                        raise AssertionError(f"{app} scroll handoff missed ({attempt.outcome})")
                for phrase, expected in (("Handbook", "present"), ("Draft only", "missing"),
                                         ("Plain example", "missing"), ("Installation note", "missing"),
                                         ("Frequently asked questions", "ambiguous"), ("Installation", "opened"),
                                         ("installation", "present"), ("Reached destination", "present"),
                                         ("Troubleshooting", "changed")):
                    lab.isolated(desk, name)
                    command = draft.text if phrase == "Installation" else request.replace("Installation", phrase) + " in " + app
                    result = work.locate_text(command, boundary=boundary, stop=ApprovalStop())
                    check(result.outcome == expected, f"{app} {phrase} expected {expected} got {result.outcome}")
                    check(window() == [(hwnd, pid)] and work.passage is None, "unexpected interaction")
                    states.append(result.outcome)
                check(not session.router and not any(word in str(run.events).lower()
                      for word in ("handbook", "installation", "troubleshooting")), "inference or text retained")
                run.finish(False)
                return states
            with patch.object(page_text, "helper_process", interrupt):
                try:
                    attempt = work.locate_text('Find "Marzipan example" on this page', boundary=boundary, stop=stop)
                except ProbeError as error:
                    check(stop.is_set(), f"{app} stopped before scroll handoff ({error})")
                    states.append("cancelled")
                else:
                    check(stop.is_set(), f"{app} never reached scroll handoff ({attempt.outcome})")
                    raise AssertionError("accepted cancelled scroll")
            for words, status in (("Hidden biscuit", "missing"), ("Draft biscuit", "missing"),
                                  ("Marzipan example", "opened"), ("marzipan example", "present")):
                lab.isolated(desk, name)
                result = work.locate_text(f'Find "{words}" on this page in {app}', boundary=boundary, stop=ApprovalStop())
                check(result.outcome == status, f"{app} {status} got {result.outcome}")
                check(window() == [(hwnd, pid)], "unexpected page interaction")
                states.append(result.outcome)
            if os.environ.get("OCU_OCCURRENCES") == "1":
                from benchmarks.browser_guide_lab import bounds
                from concurrent.futures import ThreadPoolExecutor

                @contextmanager
                def observe_layer(*args, **kwargs):
                    with launch(*args, **kwargs) as channel, ThreadPoolExecutor(max_workers=1) as pool:
                        done = Event()

                        def watch():
                            while not done.wait(.025):
                                for left, _, right, _ in bounds(desk, channel[0].pid):
                                    centers.append((left + right) // 2)

                        observer = pool.submit(watch)
                        try:
                            yield channel
                        finally:
                            done.set()
                            observer.result()

                first = None
                for ordinal, expected in (("first", "present"), ("second", "present"), ("fourth", "missing"),
                                          ("last", "opened"), ("third", "present"), ("second", "opened")):
                    lab.isolated(desk, name)
                    command = f'Find the {ordinal} occurrence of "marzipan example" on this page in {app}'
                    centers = []
                    with patch.object(page_text, "helper_process", observe_layer):
                        result = work.locate_text(command, boundary=boundary, stop=ApprovalStop())
                    check(result.outcome == expected, f"{app} {ordinal} expected {expected}, got {result.outcome}")
                    check(window() == [(hwnd, pid)], "unexpected page interaction")
                    check(bool(centers) == (expected != "missing"), "unexpected overlay visibility")
                    if ordinal == "first":
                        first = centers[-1]
                    elif ordinal == "second":
                        check(centers[-1] > first + 40, "underline did not advance within paragraph")
                    states.append(result.outcome)
            if os.environ.get("OCU_OCCURRENCES") == "1" and os.environ.get("OCU_CONTEXT_SEARCH") == "1":
                for prefix, anchor, expected in (("", "Hidden biscuit", "missing"),
                                                  ("", "Draft biscuit", "missing"),
                                                  ("", "another", "present"),
                                                  ("the second ", "One marzipan", "opened"),
                                                  ("", "Third", "present"),
                                                  ("", "another", "opened")):
                    lab.isolated(desk, name)
                    command = f'Find {prefix}"marzipan example" after "{anchor}" on this page in {app}'
                    centers = []
                    with patch.object(page_text, "helper_process", observe_layer):
                        result = work.locate_text(command, boundary=boundary, stop=ApprovalStop())
                    check(result.outcome == expected, f"{app} after {anchor} expected {expected}, got {result.outcome}")
                    check(window() == [(hwnd, pid)], "unexpected page interaction")
                    check(bool(centers) == (expected != "missing"), "unexpected contextual overlay")
                    if anchor == "another":
                        check(centers[-1] > first + 40, "matched text before the anchor")
                    states.append(result.outcome)
                lab.isolated(desk, name)
                centers = []
                with patch.object(page_text, "helper_process", observe_layer):
                    result = work.locate_text('Find "Final biscuit" after "Vanishing reference" on this page',
                                              boundary=boundary, stop=ApprovalStop())
                check(result.outcome == "changed" and not centers and window() == [(hwnd, pid)],
                      f"{app} stale reference accepted: {result.outcome}")
                states.append(result.outcome)
                for query, expected in (
                        ('the last "too many"', "limit"),
                        ('the last "action items" after "Hidden biscuit"', "missing"),
                        ('the first "action items"', "present"),
                        ('the last "action items" after "Final biscuit"', "present")):
                    lab.isolated(desk, name)
                    centers = []
                    with patch.object(page_text, "helper_process", observe_layer):
                        result = work.locate_text(f'Find {query} on this page', boundary=boundary, stop=ApprovalStop())
                    check(result.outcome == expected and window() == [(hwnd, pid)], f"{app} last match: {result.outcome}")
                    if expected != "present":
                        check(not centers, "overlay despite missing or incomplete scan")
                    elif "first" in query:
                        start_center = centers[-1]
                    else:
                        check(centers[-1] > start_center + 40, "last match did not advance within a paragraph")
                    states.append(result.outcome)
            check(not session.router and not any(word in str(run.events).lower()
                  for word in ("biscuit", "marzipan", "vanishing")), "unexpected inference or text retained")
    run.finish(False)
    return states


def find_trial(desk, name, pid, hwnd, window, app, *, resume=False):
    from skyfall.ask import Workspace
    from skyfall.interruption import ApprovalStop
    run = Run()
    boundary = (100, hwnd)

    def verify():
        lab.isolated(desk, name)
        check(window() == [(hwnd, pid)], "lost fixture page")

    if os.environ.get("OCU_FIND_TRIAL") == "stop":
        from skyfall import navigation
        from skyfall.ollama import ProbeError
        stop = ApprovalStop()
        original = set(dict(lab.windows(desk, pid)))
        popup = set()

        def sample():
            popup.update(set(dict(lab.windows(desk, pid))) - original)
            return (101, hwnd) if popup else boundary

        with patch("skyfall.interruption.input_reader", return_value=sample):
            try:
                route = ("chrome" if app == "Chrome" else "msedge", "findpage")
                navigation.navigate(run, pid, hwnd, route, boundary, stop, lambda _: verify())
            except ProbeError as exc:
                check(str(exc) == "tabs_cancelled" and stop.is_set() and len(popup) == 1,
                      "missed menu interruption")
                verify()
                check(set(dict(lab.windows(desk, pid))) == original | popup, "menu closed after stop")
                check(not any(row.get("status") in ("opened", "present") for row in run.events),
                      "reported success after stop")
                if resume:
                    from benchmarks.browser_paths_lab import inspect
                    menu, = popup
                    labels = inspect(desk, name, pid, menu, states=True)
                    check(("Find and edit Collapsed" if app == "Chrome" else "Find on page") in labels,
                          "missing native Find command after interruption")
                    # The first grant stays cancelled. A new user request has a new timestamp and stop.
                    ms = resume_request(run, pid, hwnd, route, 101, lambda _: verify(), "opened")
                    verify()
                    windows = set(dict(lab.windows(desk, pid)))
                    check(stop.is_set() and len(windows) == (1 if app == "Chrome" else 2), "unexpected Find windows")
                    host, = windows if app == "Chrome" else windows - {hwnd}
                    check("find bar" in inspect(desk, name, pid, host, states=True), "native Find bar missing")
                    run.finish(False)
                    return dict(app=app, interrupted=True, renewed=True, from_menu="findpage", elapsed_ms=ms)
                run.finish(False)
                return dict(interrupted=True, menu_still_open=True)
            raise RuntimeError("Find continued after input")

    with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
        states = []
        with closing(Session(load_config(Path("config.yaml")), run)) as session, closing(Workspace(session)) as work:
            work.connect(pid, hwnd, writable=True)
            query = "Where is Find on page in " + app + "?"
            check(work.preview(query).kind == "navigation", "missing preview")
            verify()
            for text, expected in ((query, "opened"), ("Open the find bar", "present")):
                result = work.navigate(text, boundary=boundary, stop=ApprovalStop())
                check(result.outcome == expected, f"{app} find {result.outcome}")
                verify()
                states.append(result.outcome)
            check(not session.router and not session.pending, "unexpected work")
            check([row["action"] for row in run.events if row["event"] == "browser_navigation"]
                  == ["findpage", "findpage"], "unexpected commands")
        run.finish(False)
        return states


def history_trial(desk, name, pid, hwnd, window):
    from skyfall import navigation
    from skyfall.interruption import ApprovalStop
    run = Run()
    boundary = (100, hwnd)
    check(window() == [(hwnd, pid)], "unexpected browser")

    def verify(_):
        lab.isolated(desk, name)
        check(hwnd in dict(lab.windows(desk, pid)), "lost browser")

    if os.environ.get("OCU_HISTORY_TRIAL") == "stop":
        from skyfall.ollama import ProbeError
        stop = ApprovalStop()
        popup = Event()

        def sample():
            if len(lab.windows(desk, pid)) > 1:
                popup.set()
                return 101, hwnd
            return boundary

        with patch("skyfall.interruption.input_reader", return_value=sample):
            try:
                navigation.navigate(run, pid, hwnd, ("chrome", "history"), boundary, stop, verify)
            except ProbeError as error:
                check(str(error) == "tabs_cancelled" and popup.is_set() and stop.is_set()
                      and window() == [(hwnd, pid)], "failed history interruption")
                return dict(interrupted=True, original_page=True)
            raise RuntimeError("missed history interruption")

    with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
        states = []
        for _ in range(2):
            states.append(navigation.navigate(run, pid, hwnd, ("chrome", "history"), boundary, ApprovalStop(), verify))
        check(states == ["opened", "present"], str(states))
        check(not window() and dict(lab.windows(desk, pid))[hwnd].startswith("History"), "wrong page")
        return states


def edge_hubs(desk, name, pid, hwnd, window, mode):
    from skyfall import navigation
    from skyfall.interruption import ApprovalStop
    from skyfall.ollama import ProbeError
    from skyfall.workspace_plan import parse
    run = Run()
    boundary = (100, hwnd)
    stop = ApprovalStop()
    interrupt = mode.endswith("stop")
    favorites = mode.startswith("favorites")
    history = mode.startswith("history")
    if history:
        phrase = "Where is my browsing history in Edge?" if interrupt else "Open downloads in Edge then browsing history"
        routes = navigation.plan(phrase, "msedge.exe")
        expected = (("msedge", "history"),) if interrupt else (("msedge", "downloads"), ("msedge", "history"))
        check(routes == expected, "history route")
    elif favorites:
        routes = navigation.plan("Open favorites in Edge then downloads", "msedge.exe")
        check(routes == (("msedge", "favorites"), ("msedge", "downloads")), "favorites route")
    else:
        step, = parse("Help me investigate download issues in Edge")
        routes = step.routes()
        check(routes == (("msedge", "downloads"), ("msedge", "downloadprefs")), "route")

    def verify(_):
        lab.isolated(desk, name)
        check(hwnd in dict(lab.windows(desk, pid)), "lost browser")

    # The private desktop cannot be foreground. During the Edge flyout,
    # use the browser UI thread's real active HWND with a simulated input tick.
    active_windows = set()
    transitions = []

    class ObserveHub(navigation._HubGuard):
        def __enter__(self):
            import ctypes as c
            info = (c.c_uint32 * 18)()
            info[0] = c.sizeof(info)
            tid = lab.user.GetWindowThreadProcessId(hwnd, None)
            check(tid and c.sizeof(c.c_void_p) == 8, "browser thread")

            def sample():
                if self.hub_notice and self.hub_notice.is_set():
                    check(lab.user.GetGUIThreadInfo(tid, c.byref(info)), "browser focus")
                    target = info[2] + (info[3] << 32)
                    active_windows.add(target)
                    if not transitions or transitions[-1] != target:
                        transitions.append(target)
                    return (101 if interrupt and target != hwnd else 100), target
                return boundary

            with patch("skyfall.interruption.input_reader", return_value=sample):
                return super().__enter__()

    with (patch("skyfall.interruption.input_reader", return_value=lambda: boundary),
          patch.object(navigation, "_HubGuard", ObserveHub)):
        budget = 3 * len(routes) if history or favorites else 7
        check(navigation.cost(routes) == budget and window() == [(hwnd, pid)], "preflight")
        try:
            states = navigation.navigate_many(run, pid, hwnd, routes, boundary, stop, verify)
        except ProbeError as error:
            if not interrupt:
                raise RuntimeError(str(error) + " " + str(["root" if h == hwnd else "none" if not h else
                                                           transitions.index(h) for h in transitions])) from None
            check(str(error) == "tabs_cancelled" and stop.is_set() and
                  active_windows - {hwnd} and window() == [(hwnd, pid)], "unexpected stop")
            return dict(interrupted=True, original_page=True)
        check(not interrupt and states == ["opened"] * len(routes) and hwnd in active_windows
              and len(active_windows) >= 2, "Edge route " + str(states))
        title = "History" if history else "Downloads" if favorites else "Settings"
        check(dict(lab.windows(desk, pid))[hwnd].startswith(title), "unexpected destination")
        if favorites or history:
            check(navigation.navigate(run, pid, hwnd, routes[-1], boundary, stop, verify) == "present",
                  "repeat opened another page")
        return dict(verified=states, focus_windows=len(active_windows), model_calls=0)


def resume_request(run, pid, hwnd, route, tick, verify, expected):
    from skyfall import navigation
    from skyfall.interruption import ApprovalStop
    boundary = (tick, hwnd)
    start = time.monotonic()
    with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
        outcome = navigation.navigate(run, pid, hwnd, route, boundary, ApprovalStop(), verify)
    elapsed = round((time.monotonic() - start) * 1000)
    check(outcome == expected, f"{route} expected {expected}, observed {outcome}")
    return elapsed


def submenu_trial(desk, name, pid, hwnd, app, window, mode):
    """An unrelated request cannot dismiss a live menu or act inside the wrong branch."""
    from benchmarks.browser_paths_lab import inspect
    run = Run()
    owner = "chrome" if app == "Chrome" else "msedge"
    bookmarks = mode == "bookmarks"
    branch = "Bookmarks and lists" if bookmarks else "More tools"
    wrong, requested = ("tasks", "bookmarks") if bookmarks else ("extensions", "tasks")
    command = "Task manager" if app == "Chrome" else "Browser task manager"
    title = "Task Manager - Google Chrome" if app == "Chrome" else "Browser Task Manager"

    def verify(stop):
        lab.isolated(desk, name)
        check(hwnd in dict(lab.windows(desk, pid)), "lost browser")
        if not bookmarks or stop is not None:
            check(window() == [(hwnd, pid)], "unexpected browser or decoy input")

    check(window() == [(hwnd, pid)], "unexpected browser")
    check(inspect(desk, name, pid, hwnd, True) == ["opened"], "menu unavailable")
    menu, = [h for h, _ in lab.windows(desk, pid) if h != hwnd]
    check("expanded" in inspect(desk, name, pid, menu, expand=branch), "missing submenu")
    child, = [h for h, _ in lab.windows(desk, pid) if h not in (hwnd, menu)]

    def current():
        check(window() == [(hwnd, pid)], "decoy activated")
        check(set(dict(lab.windows(desk, pid))) == {hwnd, menu, child}, "menu handles changed")
        rows = inspect(desk, name, pid, menu, states=True)
        leaves = inspect(desk, name, pid, child)
        check(branch + " Expanded" in rows and "Extensions Collapsed" in rows and
              leaves.count(command) == 1, "wrong submenu or missing task row")
        if bookmarks:
            check("More tools Collapsed" in rows and leaves.count("Open bookmarks manager") == 2,
                  "missing native command or synthetic bookmark lookalike")
        return rows, leaves

    before = current()
    refused = resume_request(run, pid, hwnd, (owner, wrong), 100, verify, "menu")
    check(current() == before, "wrong command changed the open submenu")
    ms = resume_request(run, pid, hwnd, (owner, requested), 101, verify, "opened")
    verify(None)
    windows = dict(lab.windows(desk, pid))
    if bookmarks:
        check(set(windows) == {hwnd} and windows[hwnd].startswith("Bookmarks") and
              "bookmarks page" in inspect(desk, name, pid, hwnd, states=True),
              "missing native Bookmarks page")
    else:
        check(len(windows) == 2 and title in windows.values() and not {menu, child}.intersection(windows),
              "Task Manager did not replace the popups")
    run.finish(False)
    return dict(app=app, unrelated_unchanged=True, refusal_ms=refused, from_submenu=requested, elapsed_ms=ms)


def exercise(desk, name, pid, hwnd, app, compact, toolbar, decoy, window, *, speech_home=None):
    if (mode := os.environ.get("OCU_RESUME_TRIAL")) in ("tools", "bookmarks"):
        return submenu_trial(desk, name, pid, hwnd, app, window, mode)
    if os.environ.get("OCU_TEXT_TRIAL") == "1":
        return text_trial(desk, name, pid, hwnd, window, app)
    if os.environ.get("OCU_FIND_TRIAL") in ("open", "stop"):
        return find_trial(desk, name, pid, hwnd, window, app, resume=os.environ.get("OCU_RESUME_TRIAL") == "find")
    if app == "Chrome" and os.environ.get("OCU_HISTORY_TRIAL") in ("open", "stop"):
        return history_trial(desk, name, pid, hwnd, window)
    if app == "Edge" and (mode := os.environ.get("OCU_EDGE_DOWNLOADS")) in ("open", "stop", "favorites", "favorites-stop", "history", "history-stop"):
        return edge_hubs(desk, name, pid, hwnd, window, mode)
    run = Run()
    rows = []
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=True)

        helper = None
        positions = set()

        # Sample independently of Tk. A busy panel can spend several pointer
        # frames in one update, especially during a cold installed launch.
        finished = Event()
        def sample_pointer(process):
            while not finished.is_set() and process.poll() is None:
                positions.update(lab.layers(desk, process.pid))
                finished.wait(.002)

        class ObservePointer(subprocess.Popen):
            def __init__(self, args, *extra, **kwargs):
                nonlocal helper
                super().__init__(args, *extra, **kwargs)
                if isinstance(args, list) and args[4:5] == ["tasks"]:
                    helper = self
                    self.sampler = Thread(target=sample_pointer, args=(self,), daemon=True)
                    self.sampler.start()

        def wait():
            deadline = time.monotonic()+15
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.006 if helper is not None else .015)
            root.update()

        try:
            check(panel.ask_mode.get() and not panel.work.pid, "start in Ask")
            wait()
            phrase = "where is the task manager in " + app.lower()
            prompt = guide_vocabulary()[phrase]
            with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                audio = synthesize(sample, phrase, "Zira")
                if speech_home is not None:
                    from benchmarks.vosk_lab import settings_turn
                    draft = settings_turn(root, session, speech_home, audio)
                else:
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                       ask=True, browser="named")
                check(draft.text == prompt and not draft.review_only, "task manager recognition")
                audio = synthesize(sample, "open privacy settings", "Zira")
                privacy = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                     ask=True, browser="chrome.exe" if app == "Chrome" else "msedge.exe")
                check(privacy.text == "Open privacy settings", "settings recognition")
            panel.voice_draft(draft)
            check(not panel.busy and not panel.auto_open.get() and panel.open_button.winfo_manager(), "dry run")
            panel.preview()
            check(not panel.busy and not panel.work.pid and panel.auto_toggle.winfo_manager(), "auto discovery during preview")
            check(window() == [(hwnd, pid)] and len(lab.windows(desk, pid)) == 1, "unexpected action")
            panel.auto_toggle.invoke()
            boundary = (100, hwnd)
            with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
                tasks = [(prompt, "tasks", "Task Manager"), (prompt, "tasks", "Task Manager"),
                         ("Open extensions", "extensions", "Extensions"),
                         ("Open browser settings", "settings", "Settings"),
                         (privacy.text, "privacy", "Settings")]
                if app == "Chrome":
                    tasks.extend((("Open downloads", "downloads", "Download history"),
                                  ("Where are my bookmarks?", "bookmarks", "Bookmarks"),
                                  ("Open bookmark manager", "bookmarks", "Bookmarks"),
                                  ("Where is my browsing history in Chrome?", "history", "History"),
                                  ("Open history", "history", "History")))
                for task, action, title in tasks:
                    lab.isolated(desk, name)
                    before = len(run.events)
                    if not rows:
                        with foreground(desk, name, hwnd, root.winfo_id()), patch.object(subprocess, "Popen", ObservePointer):
                            try:
                                panel.voice_draft(draft)
                                wait()
                            finally:
                                finished.set()
                                if helper is not None:
                                    helper.sampler.join(2)
                            check(helper is not None and not helper.sampler.is_alive(), "helper missing or sampler stalled")
                            check(len(positions) >= 3, app + " pointer positions " + str(sorted(positions)) +
                                  " " + panel.detail.cget("text"))
                            check(not lab.layers(desk, helper.pid), "pointer left behind")
                            helper = None
                            check("Verified open" in panel.detail.cget("text"), "named " + panel.detail.cget("text"))
                        check(not panel.work.pid and not panel.work.writable and not panel.target_image, "leaked target")
                    elif len(rows) == 1:
                        (manager,) = [h for h, caption in lab.windows(desk, pid) if "Task Manager" in caption]
                        with foreground(desk, name, manager, root.winfo_id()):
                            panel.voice_draft(draft)
                            wait()
                            check("Already open" in panel.detail.cget("text"), "repeat " + panel.detail.cget("text"))
                    elif len(rows) == 2:
                        with foreground(desk, name, hwnd, root.winfo_id()):
                            panel.text.set("Open extensions in " + app)
                            panel.enter(None)
                            wait()
                            statuses = [event["status"] for event in run.events[before:]
                                        if event["event"] == "browser_navigation"]
                            check("Verified open" in panel.detail.cget("text"),
                                  "extensions " + str(statuses) + " " + panel.detail.cget("text"))
                        check(not panel.work.pid and not panel.work.writable, "leaked target")
                        panel.attach(pid, hwnd)
                        wait()
                        check(not panel.auto_open.get() and panel.text.get() == "Open extensions in " + app, "draft or approval")
                        panel.auto_toggle.invoke()
                    elif task == privacy.text:
                        panel.voice_draft(privacy)
                    else:
                        panel.text.set(task)
                        panel.open_button.invoke()
                    wait()
                    titles = dict(lab.windows(desk, pid))
                    check("Unexpected action" not in str(titles) and not session.router and not panel.work.ticket, "unexpected action")
                    actions = [event for event in run.events[before:] if event["event"] == "browser_navigation"]
                    check(len(actions) == 1 and actions[0]["action"] == action, "unexpected dispatch")
                    state = actions[0]["status"]
                    repeat = bool(rows and rows[-1][0] == action)
                    check(state == ("present" if repeat else "opened"), action + " " + state)
                    if task == prompt:
                        check(window() == [(hwnd, pid)] and sum(title in t for t in titles.values()) == 1,
                              "unverified task window")
                    else:
                        check(titles[hwnd].startswith(title), "unverified page")
                    rows.append([action, state])
            panel.attach(None)
            wait()
            check(not panel.auto_open.get() and not panel.open_button.winfo_manager(), "stale grant")
        finally:
            panel.close()
    run.finish(False)
    return [app, rows, {"pointer_positions": len(positions)}]


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.224.0") if "--installed" in sys.argv else None
        if any(flag in sys.argv for flag in ("--text", "--occurrences", "--context", "--sections", "--topics")):
            if "--topics" in sys.argv:
                os.environ["OCU_TOPIC_TRIAL"] = "1"
            if "--sections" in sys.argv:
                os.environ["OCU_SECTION_TRIAL"] = "1"
            if "--context" in sys.argv:
                os.environ["OCU_CONTEXT_SEARCH"] = "1"
            if "--occurrences" in sys.argv or "--context" in sys.argv:
                os.environ["OCU_OCCURRENCES"] = "1"
            os.environ["OCU_TEXT_TRIAL"] = "1"
            for app in ("Chrome", "Edge"):
                print(json.dumps(trial(app, package, paths=2)), flush=True)
        elif "--resume-menu" in sys.argv:
            for mode in ("find", "tools", "bookmarks"):
                os.environ["OCU_RESUME_TRIAL"] = mode
                os.environ["OCU_FIND_TRIAL"] = "stop" if mode == "find" else ""
                for app in (("Chrome",) if mode == "bookmarks" else ("Chrome", "Edge")):
                    print(json.dumps(trial(app, package, paths=2)), flush=True)
        elif "--find" in sys.argv:
            for mode in ("open", "stop"):
                os.environ["OCU_FIND_TRIAL"] = mode
                for app in ("Chrome", "Edge"):
                    print(json.dumps(trial(app, package, paths=2)), flush=True)
        elif "--chrome-history" in sys.argv:
            for mode in ("open", "stop"):
                os.environ["OCU_HISTORY_TRIAL"] = mode
                print(json.dumps(trial("Chrome", package, paths=2)), flush=True)
        elif "--edge-history" in sys.argv:
            for mode in ("history", "history-stop"):
                os.environ["OCU_EDGE_DOWNLOADS"] = mode
                print(json.dumps(trial("Edge", package, paths=2)), flush=True)
        elif "--edge-downloads" in sys.argv or "--edge-favorites" in sys.argv:
            for mode in (("favorites", "favorites-stop") if "--edge-favorites" in sys.argv else ("open", "stop")):
                os.environ["OCU_EDGE_DOWNLOADS"] = mode
                print(json.dumps(trial("Edge", package, paths=2)), flush=True)
        else:
            for app in ("Chrome", "Edge"):
                print(json.dumps(trial(app, package, paths=2)), flush=True)
