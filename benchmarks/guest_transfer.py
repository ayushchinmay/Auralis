"""Guest-only cross-application smoke."""
import contextlib
import ctypes
import os
from pathlib import Path
import sys
import time
import traceback
from queue import SimpleQueue
from threading import Event
import unittest

disc = Path(sys.executable).parent
if os.environ.get("AURALIS_GUEST_PROBE") != "1" or disc != Path(__file__).parent:
    raise SystemExit("Launch via VirtualBox")
sys.stdout.reconfigure(line_buffering=True)
print("Cross-app transfer")
from skyfall import host, preview
import test_compound
host.compiled_helper = lambda *_: contextlib.nullcontext(str(disc / "DesktopHost.exe"))


def describe(screen):
    return [(e["role"], e["label"][:25], e["state"], e["focused"], len(e["value"]), e["runtime"])
            for e in screen["elements"] if e["role"] in ("edit","document","tabitem")]


def browser_smoke(desktop, session):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from urllib.parse import parse_qs, urlsplit
    from skyfall.page_context import address, selected
    received = []
    visits = []
    backgrounds = set()
    multi = (disc/"browser.only").exists()
    reveal, visible, move, moved = Event(), Event(), Event(), Event()
    def tabs(view):
        return {e["runtime"] for e in view.get("elements", ())
                if e["role"] == "tabitem" and not e.get("content")}
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            uri = urlsplit(self.path)
            if uri.path == "/results":
                received.append(parse_qs(uri.query))
            body = b'<title>Local library</title><form action="/results"><input name="q" aria-label="Search"><button>Find</button></form>'
            if multi and uri.path == "/active":
                body = body.replace(b"<form ", b"<form hidden ") + b"""<p>Library</p><script>
                    fetch('/reveal').then(() => {
                        document.forms[0].hidden=false;
                        requestAnimationFrame(() => fetch('/visible'));
                    });</script>"""
            if uri.path in ("/reveal","/move"):
                (reveal if uri.path == "/reveal" else move).wait(90)
            if uri.path == "/visible":
                visible.set()
            if uri.path == "/moved":
                moved.set()
            if uri.path.startswith("/background/"):
                backgrounds.add(uri.path)
                body = body.replace(b"/results", b"/wrong")
            if uri.path == "/wrong":
                visits.append(uri.path)
            if uri.path == "/results":
                body += b'''<style>a{display:inline-block;font-size:26px;margin:12px}</style>
                    <div dir="rtl" style="width:320px"><a href="/chosen">Listen</a><a href="/other">Listen</a></div>'''
                if multi:
                    body = body.replace(b'dir="rtl"', b'dir="ltr"') + b"""<script>
                        fetch('/move').then(() => {
                            document.querySelector('div').dir='rtl';
                            requestAnimationFrame(() => fetch('/moved'));
                        });</script>"""
            if uri.path in ("/chosen","/other"):
                visits.append(uri.path)
                body += b"<h1>" + uri.path.encode() + b"</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)
    with ThreadingHTTPServer(("127.0.0.1",0), Page) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            site = "127.0.0.1:" + str(server.server_port)
            # Keep the guest pointer away from browser tab preview popups.
            ctypes.windll.user32.SetCursorPos(380, 350)
            import subprocess
            edge = next(Path(os.environ[root]) / "Microsoft/Edge/Application/msedge.exe"
                        for root in ("ProgramFiles(x86)", "ProgramFiles")
                        if (Path(os.environ[root]) / "Microsoft/Edge/Application/msedge.exe").is_file())
            base = "http://" + site
            if multi:
                subprocess.Popen([str(edge), "--new-window", base + "/background/0"])
                for _ in range(20):
                    time.sleep(.5)
                    if not backgrounds:
                        continue
                    initial = desktop.snapshot()
                    if address(initial).endswith(site + "/background/0") and len(tabs(initial)) == 1:
                        break
                else:
                    raise AssertionError("Initial browser window unavailable")
                subprocess.Popen([str(edge), *(base + "/background/" + str(i) for i in range(1,8))])
                for _ in range(20):
                    time.sleep(.5)
                    if len(backgrounds) < 8 and _ < 19:
                        continue
                    seed = desktop.snapshot()
                    if (seed.get("hwnd") == initial["hwnd"] and site in address(seed)
                            and selected(seed) and len(tabs(seed)) == 8 and len(backgrounds) == 8):
                        break
                else:
                    raise AssertionError(("Seed window", address(seed), len(tabs(seed)), len(backgrounds)))
                subprocess.Popen([str(edge), base + "/active"])
            else:
                subprocess.Popen([str(edge), "--new-window", base + "/active"])
            for _ in range(18):
                time.sleep(.5)
                before = desktop.snapshot()
                if address(before).endswith(site + "/active") and selected(before) and (multi or any(
                    e["label"] == "Search" and e.get("content") for e in before["elements"])):
                    break
            else:
                raise AssertionError(("Local page unavailable",address(before),len(before.get("elements", [])),
                                      describe(before)[-3:] if before.get("elements") else before.get("reason")))
            if multi and (seed["hwnd"] != before["hwnd"] or tabs(before) != tabs(seed) | {selected(before)}
                          or selected(before) in tabs(seed)):
                raise AssertionError(("Wrong window or tab", len(tabs(before))))
            snapshot = desktop.snapshot
            def delayed():
                view = snapshot()
                if not reveal.is_set():
                    if any(e["content"] and e["label"]=="Search" for e in view["elements"]):
                        raise AssertionError("Field visible before reveal")
                    reveal.set()
                    if not visible.wait(8):
                        raise AssertionError("Field did not appear")
                return view
            if multi:
                desktop.snapshot = delayed
            try:
                ok, reply = session.open(desktop, Event(), "Good, now search for chill lo fi beats.")
            finally:
                desktop.snapshot = snapshot
            after = desktop.snapshot()
            if (not ok or selected(after) != selected(before) or after["hwnd"] != before["hwnd"]
                    or received != [{"q":["chill lo fi beats"]}]):
                raise AssertionError((reply, address(after), received, selected(before),selected(after),
                                      [(e["role"],e["label"],e["x"],e["y"],e["value"][:30])
                                       for e in after.get("elements",[]) if e["content"]][:5]))
            print("Same-tab search verified", received)
            for _ in range(8):
                page = desktop.snapshot()
                links = [e for e in page.get("elements",[]) if e["role"]=="hyperlink"]
                if len(links)==2:
                    break
                time.sleep(.25)
            print("Links", [(e["label"],e["x"],e["link"]) for e in links])
            attempts = []
            raw = desktop.request
            def monitor(op, **params):
                if op != "snapshot":
                    attempts.append(op)
                return raw(op, **params)
            desktop.request = monitor
            try:
                if session.open(desktop, Event(), "Click the link named Listen.")[0] or attempts:
                    raise AssertionError(("Ambiguous link", attempts))
                if multi:
                    point = session.agent.point
                    def reorder(item, stop):
                        if not item["link"].endswith("/other"):
                            raise AssertionError("Expected original rightmost link")
                        move.set()
                        if not moved.wait(8):
                            raise AssertionError("Links did not move")
                    session.agent.point = reorder
                    try:
                        ok, reply = session.open(desktop, Event(), "Click the rightmost link named Listen.")
                    finally:
                        session.agent.point = point
                    if ok or not moved.is_set() or attempts or visits or "requested link changed" not in reply:
                        raise AssertionError(("Moved link", reply, attempts, visits))
                ok, reply = session.open(desktop, Event(), "Click the rightmost link named Listen.")
            finally:
                desktop.request = raw
            end = desktop.snapshot()
            if (not ok or visits != ["/chosen"] or attempts != ["pageLink"]
                    or selected(end)!=selected(before) or end.get("hwnd")!=before["hwnd"]
                    or tabs(end) != tabs(before)):
                raise AssertionError((reply, visits, attempts, [(e["label"],e["x"],e["link"]) for e in links]))
            print("Visual order verified", visits)
            if multi:
                # A second helper changes the real selected tab without invalidating
                # the first helper's snapshot token. The native guard must stop it.
                other = selected(seed)
                def switch_to(driver, source, dest):
                    view = driver.snapshot()
                    if not other or view.get("hwnd") != end["hwnd"] or selected(view) != source:
                        raise AssertionError("Unexpected tab before switch")
                    item = next(e for e in view["elements"] if e["role"] == "tabitem"
                                and not e["content"] and e["runtime"] == dest)
                    change = driver.request("tabAction", revision=view["revision"],
                                            id=str(item["id"]), value="select", app="")
                    if not change.get("verified"):
                        raise AssertionError(change)

                def check_field(view, expected, text=""):
                    values = [e["value"] for e in view["elements"] if e["content"] and
                              e["role"] == "edit" and e["label"] == "Search"]
                    if selected(view) != expected or tabs(view) != tabs(end) or values != [text]:
                        raise AssertionError(("Unexpected search state", selected(view), values))

                with host.Desktop() as driver:
                    outcomes = []
                    def interrupt(op, **params):
                        if op == "snapshot":
                            return raw(op, **params)
                        if op != "pageSearch" or outcomes:
                            raise AssertionError(("Unexpected action", op))
                        switch_to(driver, selected(end), other)
                        result = raw(op, **params)
                        outcomes.append(result.get("status"))
                        return result
                    desktop.request = interrupt
                    try:
                        ok, reply = session.open(desktop, Event(), "Search for afternoon jazz.")
                    finally:
                        desktop.request = raw
                    if ok or outcomes != ["blocked"]:
                        raise AssertionError((reply, outcomes))
                    check_field(driver.snapshot(), other)
                    switch_to(driver, other, selected(end))
                    check_field(desktop.snapshot(), selected(end))
                    outcomes.clear()
                    def after_fill(op, **params):
                        if op == "snapshot":
                            return raw(op, **params)
                        if op == "pageSubmit":
                            switch_to(driver, selected(end), other)
                        result = raw(op, **params)
                        outcomes.append((op,result.get("status")))
                        if op == "pageSubmit":
                            replay = raw(op, **params)
                            if replay.get("status") != "blocked" or replay.get("reason") != "No pending search.":
                                raise AssertionError(("Submit grant not consumed", replay))
                        return result
                    desktop.request = after_fill
                    try:
                        ok, reply = session.open(desktop, Event(), "Search for afternoon jazz.")
                    finally:
                        desktop.request = raw
                    if ok or outcomes != [("pageSearch","ready"),("pageSubmit","blocked")]:
                        raise AssertionError((reply, outcomes))
                    check_field(driver.snapshot(), other)
                    switch_to(driver, other, selected(end))
                    check_field(desktop.snapshot(), selected(end), "afternoon jazz")
                    if received != [{"q":["chill lo fi beats"]}] or visits != ["/chosen"]:
                        raise AssertionError(("Unexpected submission", received, visits))
                for direction, expected in (("back", address(after)), ("forward", address(end))):
                    attempts.clear()
                    desktop.request = monitor
                    try:
                        ok, reply = session.open(desktop, Event(), f"Go {direction}.")
                    finally:
                        desktop.request = raw
                    current = desktop.snapshot()
                    if (not ok or attempts != ["pageHistory"] or address(current) != expected
                            or selected(current) != selected(end) or tabs(current) != tabs(end)
                            or current["hwnd"] != end["hwnd"]):
                        raise AssertionError((direction, reply, attempts, address(current), expected,
                                              [e["label"] for e in current["elements"]
                                               if not e["content"] and e["role"]=="button"][:10]))
                    print("History verified", direction, expected)
        finally:
            reveal.set()
            move.set()
            server.shutdown()


def live_browser(desktop, session):
    import subprocess
    from ctypes import wintypes as w
    from urllib.parse import parse_qs
    from skyfall.page_context import address, url, same_tab, selected
    edge = next(Path(os.environ[root]) / "Microsoft/Edge/Application/msedge.exe"
                for root in ("ProgramFiles(x86)", "ProgramFiles")
                if (Path(os.environ[root]) / "Microsoft/Edge/Application/msedge.exe").is_file())
    user = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def edge_windows():
        windows=set()
        @callback
        def collect(hwnd, unused):
            cls=ctypes.create_unicode_buffer(256)
            user.GetClassNameW(w.HWND(hwnd),cls,len(cls))
            if user.IsWindowVisible(w.HWND(hwnd)) and cls.value=="Chrome_WidgetWin_1":
                windows.add(hwnd)
            return True
        user.EnumWindows(collect,0)
        return windows
    def page(predicate, *, links=False):
        for _ in range(16):
            time.sleep(1)
            view = desktop.snapshot(links=links)
            if view.get("hwnd")!=target:
                raise AssertionError(("Lost test window", view.get("window")))
            loc = url(address(view))
            print("Read", view.get("status"), address(view)[:100], selected(view),
                  len(view.get("elements", [])), flush=True)
            if loc and loc.scheme == "https" and selected(view) and predicate(view, loc):
                return view
        raise AssertionError(("Page not verified", address(view)[:100], view.get("window"),
                              selected(view), len(view.get("evidence") or []),
                              [(e["role"], e["label"][:35]) for e in view.get("elements", [])
                               if e.get("content") and e["role"] in ("edit","combobox","document")][:6]))
    def command(text):
        print("Request", text)
        ok, reply = session.open(desktop, Event(), text)
        print(ok, reply)
        if not ok:
            raise AssertionError(reply)
    existing=edge_windows()
    console=user.GetForegroundWindow()
    title=ctypes.create_unicode_buffer(512)
    user.GetWindowTextW(w.HWND(console),title,len(title))
    subprocess.Popen([str(edge), "--new-window", "--inprivate", "https://www.youtube.com/"])
    for _ in range(40):
        time.sleep(1)
        created=edge_windows()-existing
        if len(created)==1 and user.GetForegroundWindow()==console and title.value.lower()==r"d:\probe.exe":
            user.ShowWindowAsync(w.HWND(console),6)
            user.SetForegroundWindow(w.HWND(next(iter(created))))
        if len(created)==1 and user.GetForegroundWindow() in created:
            break
    else:
        raise AssertionError(("No unique new foreground browser", len(existing), len(created)))
    target=created.pop()
    print("New Edge window", target)
    # Let the initial renderer start before timing the already-open-page task.
    time.sleep(35)
    if user.GetForegroundWindow()!=target:
        raise AssertionError("New Edge window not in front")
    start = page(lambda v, u: v.get("browser") and u.hostname in ("youtube.com", "www.youtube.com") and u.path in ("", "/")
                 and any(e.get("content") and e["role"] in ("edit", "combobox")
                         and e["label"].lower().startswith("search") for e in v["elements"]))
    print("YouTube search field visible", address(start))
    command("Good, now search for chill lo fi beats in YouTube.")
    def results(view, loc):
        return (loc.hostname in ("youtube.com", "www.youtube.com") and loc.path == "/results"
                and parse_qs(loc.query).get("search_query") == ["chill lo fi beats"]
                and any(e.get("label") and (dest := url(e.get("link","")))
                        and dest.hostname in ("www.youtube.com","youtube.com") and dest.path == "/watch"
                        and parse_qs(dest.query).get("v")
                        for e in [*(view.get("evidence") or []),
                                  *(e for e in view["elements"] if e.get("content") and e["role"]=="hyperlink")]))
    found = page(results, links=True)
    if not same_tab(start, found):
        raise AssertionError("Search changed tab")
    command("Go back.")
    back = page(lambda v, u: u == url(address(start)))
    if not same_tab(start, back):
        raise AssertionError("Back changed tab")
    command("Go forward.")
    if not same_tab(start, page(results, links=True)):
        raise AssertionError("Forward changed tab")
    return "Live YouTube in Edge: search, video links, Back and Forward verified in one tab."


def smoke(desktop):
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_compound)
    tests = unittest.TextTestRunner().run(suite)
    if not tests.wasSuccessful():
        raise AssertionError("Regression checks failed")
    if (disc/"browser.only").exists() or (disc/"live.only").exists():
        session = preview.Preview(SimpleQueue(), general=True)
        def no_model(*args, **kwargs):
            raise AssertionError("Unexpected planner fallback")
        session.agent.chat = no_model
        if (disc/"live.only").exists():
            return live_browser(desktop, session)
        browser_smoke(desktop, session)
        return (f"PASS {tests.testsRun} checks\n9 tabs preserved. Same-tab search received once.\n"
                "Late field found. Moved link blocked. Stable link verified.\n"
                "Tab switches blocked submission. Replay rejected.\n"
                "Back and Forward verified once each in the original tab.")
    opened = desktop.request("open", value="Notepad")
    print(opened)
    screen = desktop.snapshot()
    if screen.get("hwnd") != opened["hwnd"] or screen["protectedContent"]:
        raise AssertionError("Notepad unavailable")
    before = describe(screen)
    print("Before", before)
    check = desktop.request("inspect", value="Notepad")
    from skyfall import transfer
    if not transfer.document(check):
        raise AssertionError((check.get("reason"), check.get("pid"), describe(check) if "elements" in check else None))
    session = preview.Preview(SimpleQueue(), general=True)
    def unexpected(*args, **kwargs):
        raise AssertionError("Unexpected planner fallback")
    session.agent.chat = unexpected
    incident = "No, this is not it. Close this close the entire drone window."
    if session.open(desktop, Event(), incident)[0] or desktop.snapshot()["hwnd"] != opened["hwnd"]:
        raise AssertionError("Ambiguous close was not rejected")
    if session.open(desktop, Event(), "Close Calculator")[0]:
        raise AssertionError("Wrong foreground close was accepted")
    ok, reply = session.open(desktop, Event(), "Open Calculator and multiply 9 by 7.")
    if not ok or transfer.read_number(desktop.snapshot(), "9*7") != "63":
        raise AssertionError(reply)
    print("Calculator 63")
    ok, reply = session.open(desktop, Event(), "Multiply that by 8.")
    if not ok or transfer.read_number(desktop.snapshot(), "63*8") != "504":
        raise AssertionError(reply)
    print("Calculator 504", reply)
    time.sleep(4)
    source = desktop.snapshot()
    ok, reply = session.open(desktop, Event(), "Copy this result and paste it in a new notepad.")
    pasted = desktop.snapshot()
    doc = transfer.document(pasted, "504")
    if not ok or not doc or doc.tab == transfer.document(check).tab:
        raise AssertionError((reply,describe(pasted)))
    field = next(e for e in pasted["elements"] if e["role"]=="document")
    if not desktop.act(pasted, "undoTyping", field["id"]).get("verified"):
        raise AssertionError("Cleanup failed")
    check = desktop.snapshot()
    if transfer.document(check) != doc:
        raise AssertionError("Tab not blank after undo")
    print("New tab 504 verified and undone")
    if desktop.request("switch", value="Calculator", hwnd=str(source["hwnd"])).get("hwnd") != source["hwnd"]:
        raise AssertionError("Calculator unavailable")
    ok, reply = session.open(desktop, Event(), "Close Calculator")
    if not ok:
        raise AssertionError(reply)
    time.sleep(1)
    if transfer.document(desktop.request("inspect", value="Notepad")) != transfer.document(check):
        raise AssertionError("Notepad changed after Calculator closed")
    print("Single close verified")
    command = "Open Calculator and multiply 12 by 7 then write the result in Notepad"
    raw = desktop.request
    evidence = []
    def record(op, **params):
        if op == "switch":
            view = raw("snapshot")
            evidence.append([e["label"] for e in view["elements"] if e["role"] == "text"])
            print("Source", evidence[-1])
            time.sleep(5)
        return raw(op, **params)
    desktop.request = record
    ok, reply = session.open(desktop, Event(), command)
    desktop.request = raw
    after = desktop.snapshot()
    fields = [e for e in after["elements"] if e["role"] == "document"]
    print(reply, describe(after))
    if (not ok or len(evidence)!=1 or "Display is 84" not in evidence[0]
            or after["hwnd"]!=opened["hwnd"] or len(fields)!=1 or fields[0]["value"]!="84"):
        raise AssertionError((reply, describe(after)))
    time.sleep(6)
    undone = desktop.act(after, "undoTyping", fields[0]["id"])
    if not undone.get("verified"):
        raise AssertionError("Could not verify cleanup")
    blank = desktop.snapshot()
    if transfer.document(blank) != transfer.document(check):
        raise AssertionError("Original blank document not restored")
    diverted = []
    def divert(op, **params):
        if op in ("type", "typeAny", "typeFocused"):
            raise AssertionError("Write attempted after focus change")
        if op != "switch":
            return raw(op, **params)
        calculator = raw("snapshot")
        answer = raw(op, **params)
        if answer.get("hwnd") != opened["hwnd"]:
            raise AssertionError("Did not reach Notepad")
        changed = raw("switch", value="Calculator", hwnd=str(calculator["hwnd"]))
        if changed.get("hwnd") != calculator["hwnd"]:
            raise AssertionError("Could not divert focus")
        diverted.append(changed["hwnd"])
        return answer

    desktop.request = divert
    try:
        ok, reply = session.open(desktop, Event(),
            "Open Calculator and add 19 to 6 then type the answer into Notepad")
    finally:
        desktop.request = raw
    calc = desktop.snapshot()
    if (ok or diverted != [calc.get("hwnd")] or "destination changed" not in reply
            or "Display is 25" not in [e["label"] for e in calc["elements"]]):
        raise AssertionError((reply, diverted))
    restored = desktop.request("switch", value="Notepad", hwnd=str(opened["hwnd"]))
    if restored.get("hwnd") != opened["hwnd"] or transfer.document(desktop.snapshot()) != transfer.document(check):
        raise AssertionError("Document changed after interruption")
    browser_smoke(desktop, session)
    return (f"PASS {tests.testsRun} checks\nEdge same-tab query received once.\n63 then 504. New tab 504 undone. Single close verified.\nCalculator 84, Notepad 84, insertion undone.\n"
            "Calculator 25, focus changed, no write attempted. Notepad blank.")


try:
    with host.Desktop() as desktop:
        result = smoke(desktop)
except Exception:
    result = traceback.format_exc()[-650:]
    print(result)
    ctypes.windll.user32.MessageBoxW(0, result, "Guest test failure", 0x51000)
    raise
print(result)
ctypes.windll.user32.MessageBoxW(0, result, "Guest test verified", 0x51000)
