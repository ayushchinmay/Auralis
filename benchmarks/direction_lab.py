"""Offline browser comparison using a pinned external benchmark on our own Xvfb."""

import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import select
import socket
import sys
from threading import Event, Thread
import time

from benchmarks.linux_lab import check, owned_server, private_x11, process
from skyfall.audit import Run, branch, public_row
from skyfall.config import load_config
from skyfall.directions import DirectionSession, Surface, check_meaning, interpret
from skyfall.linux_input import X11Boundary, X11Guard, local_display
from skyfall.ollama import ProbeError


REVISION = "352feb01e997fd24257c2d063b8236ec1bac2302"
FIXTURE = Path("osd-compare/2048.html")
DIGEST = "71a4bcc8b9a0391c87344eecca7e26b0c4b121830d9d93edc1df45338fb555d9"
TASK = "Play 2048: press up, left, down, right five times."
EXPECTED = ("up", "left", "down", "right") * 5
TITLE = re.compile(r"^2048 · keys ([0-9]{1,3}) · score ([0-9]{1,8})(?: - Chromium)?$")
ARROWS = {"left": "\ue012", "up": "\ue013", "right": "\ue014", "down": "\ue015"}


def preconditions():
    check(sys.platform == "linux" and os.getuid() != 0 and branch().startswith("lab/"), "private Linux lab only")
    check({line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:]} == {"lo"},
          "use a private loopback-only network namespace")
    check(not any(Path("/mnt", name).exists() for name in ("c", "d", "wslg"))
          and "drvfs" not in Path("/proc/mounts").read_text(), "host integrations not allowed")
    check(FIXTURE.resolve() == Path.cwd() / FIXTURE and FIXTURE.is_file() and FIXTURE.stat().st_size == 3501
          and sha256(FIXTURE.read_bytes()).hexdigest() == DIGEST, "missing or modified benchmark page")


class Driver:
    """Loopback WebDriver in a private namespace. The lab has no external target parameter."""

    def __init__(self, child, port):
        self.child, self.port, self.prefix = child, port, ""

    def call(self, path, data=None, *, delete=False):
        check(self.child.poll() is None, "driver exited")
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=12)) as connection:
            method = "DELETE" if delete else "GET" if data is None else "POST"
            connection.request(method, self.prefix + path, json.dumps(data) if data is not None else None,
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            value = json.loads(response.read(65536))["value"]
            if response.status != 200:
                raise RuntimeError("driver failure: " + str(value.get("error", "unknown")))
            return value

    def script(self, script):
        return self.call("/execute/sync", {"script": script, "args": []})


@contextmanager
def chromium(stack):
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi
    # Start the private registry before Chromium's accessibility bridge registers.
    Atspi.init()
    check(Atspi.get_desktop(0).get_child_count() == 0, "unexpected accessibility clients")
    os.environ["ACCESSIBILITY_ENABLED"] = "1"
    with closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    child = stack.enter_context(process("chromedriver", f"--port={port}", "--log-level=WARNING"))
    driver = Driver(child, port)
    for _ in range(80):
        try:
            if driver.call("/status")["ready"]:
                break
        except ConnectionRefusedError:
            time.sleep(.04)
    else:
        raise RuntimeError("driver startup")
    options = {"binary": "/usr/bin/chromium", "args": [
        "--user-data-dir=" + str(Path.home() / "test-profile"), "--disable-background-networking",
        "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--ozone-platform=x11",
        "--window-size=1000,700", "--window-position=0,0", "--remote-debugging-pipe",
        "--force-renderer-accessibility", "--disable-extensions"]}
    session = driver.call("/session", {"capabilities": {"alwaysMatch": {
        "browserName": "chrome", "goog:chromeOptions": options}}})
    driver.prefix = "/session/" + session["sessionId"]
    try:
        caps = session["capabilities"]
        driver.pid = int(caps["goog:processID"])
        driver.version = caps["browserVersion"]
        status = Path(f"/proc/{driver.pid}/status").read_text()
        check(re.search(rf"^PPid:\s+{child.pid}$", status, re.M), "browser is not our child")
        check("--no-sandbox" not in Path(f"/proc/{driver.pid}/cmdline").read_bytes().decode(), "sandbox required")
        yield driver
    finally:
        driver.call("", delete=True)


def read_title(display, window):
    prop = window.get_full_property(display.intern_atom("_NET_WM_NAME"), display.intern_atom("UTF8_STRING"))
    match = TITLE.fullmatch(prop.value.decode("utf-8")) if prop else None
    return (int(match[1]), int(match[2])) if match else None


def window_for(display, driver):
    from Xlib import X, Xatom
    atom = display.intern_atom("_NET_WM_PID")
    for _ in range(80):
        matches = []
        for window in display.screen().root.query_tree().children:
            prop = window.get_full_property(atom, Xatom.CARDINAL)
            if (prop and list(prop.value) == [driver.pid] and window.get_attributes().map_state == X.IsViewable
                    and read_title(display, window) == (0, 0)):
                matches.append(window)
        if len(matches) == 1:
            return matches[0]
        time.sleep(.03)
    raise RuntimeError("no unique fixture window")


def document(pid):
    """Locate an accessible web document in the pinned browser. Skip editable subtrees."""
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi
    root = Atspi.get_desktop(0)
    nodes = [root.get_child_at_index(i) for i in range(root.get_child_count())]
    nodes = [n for n in nodes if n.get_process_id() == pid]
    docs = []
    for _ in range(800):
        if not nodes:
            break
        node = nodes.pop()
        if node.get_process_id() != pid or node.get_role() in (Atspi.Role.ENTRY, Atspi.Role.PASSWORD_TEXT):
            continue
        if node.get_role() == Atspi.Role.DOCUMENT_WEB:
            if not node.get_state_set().contains(Atspi.StateType.EDITABLE):
                docs.append(node)
            continue
        n = node.get_child_count()
        check(0 <= n <= 800 - len(nodes), "accessibility budget")
        nodes.extend(node.get_child_at_index(i) for i in range(n))
    check(not nodes and len(docs) == 1 and TITLE.fullmatch(docs[0].get_name()), "document unavailable")
    return docs[0]


class Browser:
    before_dispatch = None

    def __init__(self, server, display, driver):
        from Xlib import X
        self.server, self.display, self.driver = server, display, driver
        owned_server(display, server)
        self.url = FIXTURE.resolve().as_uri()
        driver.call("/url", {"url": self.url})
        self.window = window_for(display, driver)
        self.window.set_input_focus(X.RevertToParent, X.CurrentTime)
        display.sync()
        # Without a window manager the address bar may still own keyboard focus.
        # Give the page focus through the static heading before starting the clock.
        check(driver.call("/url") == self.url, "unexpected document")
        element = driver.call("/element", {"using": "css selector", "value": "body > h1"})
        heading = element["element-6066-11e4-a52e-4f735466cecf"]
        driver.call(f"/element/{heading}/click", {})
        # A passive judge records arrow order, but never generates an event or changes the score.
        driver.script("""
            const observed = [];
            window.addEventListener('keydown', e => {
                observed.push(e.isTrusted && /^Arrow(Up|Down|Left|Right)$/.test(e.key)
                    ? e.key.slice(5).toLowerCase() : 'unexpected');
            }, {capture: true, passive: true});
            window.observedArrows = () => observed.slice();
        """)
        for _ in range(30):
            try:
                self.doc = document(driver.pid)
                break
            except RuntimeError:
                time.sleep(.05)
        else:
            raise RuntimeError("AT-SPI document unavailable")
        check(self.read().count == 0, "nonempty fixture")

    def read(self):
        from gi.repository import Atspi
        owned_server(self.display, self.server)
        if (self.display.get_input_focus().focus != self.window or self.doc.get_process_id() != self.driver.pid
                or self.doc.get_state_set().contains(Atspi.StateType.DEFUNCT)):
            raise ProbeError("direction_stale")
        url, title, safe = self.driver.script("""
            return [location.href, document.title, document.hasFocus() &&
              document.activeElement === document.body && !document.body.isContentEditable &&
              document.querySelector('input,textarea,iframe,[contenteditable]') === null];
        """)
        match = TITLE.fullmatch(title)
        if not match or url != self.url or safe is not True:
            raise ProbeError("direction_protected")
        identity = (self.driver.pid, self.window.id, self.doc.path, self.url)
        return Surface(identity, title.split(" · ")[0], int(match[1]), False)

    def press(self, key, guard):
        owned_server(self.display, self.server)
        code = ARROWS[key]
        if self.before_dispatch is not None:
            self.before_dispatch()
        guard.check()
        self.driver.call("/actions", {"actions": [{"type": "key", "id": "navigation", "actions": [
            {"type": "keyDown", "value": code}, {"type": "keyUp", "value": code}]}]})

    def order(self):
        return tuple(self.driver.script("return window.observedArrows()"))


def preflight(browser, agent):
    from Xlib import X
    from Xlib.ext import xtest  # register the extension on this connection
    check(agent.preview("Press down, Enter") is None, "unsupported key")
    check(agent.preview("Play Other: press right") is None, "unbound title")
    ticket = agent.preview("Press down, left twice")
    with X11Guard(X11Boundary()) as guard:
        agent.confirm(ticket, guard)
    check(browser.order() == ("down", "left") * 2, "wrong input order")

    def interrupt(index, _):
        check(index == 1, "unexpected second key")
        owned_server(browser.display, browser.server)
        check(browser.display.get_input_focus().focus == browser.window, "lost test window")
        browser.display.xtest_fake_input(X.MotionNotify, x=23, y=24)
        browser.display.sync()

    ticket = agent.preview("Tap right three times")
    with X11Guard(X11Boundary()) as guard:
        try:
            agent.confirm(ticket, guard, progress=interrupt)
        except ProbeError as error:
            check(str(error) == "tabs_cancelled", "unexpected failure")
        else:
            raise RuntimeError("motion did not stop the sequence")
    check(agent.completed == 1 and agent.pending is None and browser.order() == ("down", "left") * 2 + ("right",),
          "partial sequence")
    print("Verified focus, target binding, four trusted keys and interruption after one key.", flush=True)


class Judge:
    """Read the window manager title on a second X connection. Do not use agent acknowledgements."""

    def __init__(self, browser):
        self.start = Event()
        self.t0 = self.passed = self.ended = None
        self.samples = []
        self.failed = False
        self.display = local_display()
        owned_server(self.display, browser.server)
        self.window = self.display.create_resource_object("window", browser.window.id)
        check(read_title(self.display, self.window) == (0, 0), "judge did not see a fresh board")

    def run(self):
        self.start.wait()
        try:
            while True:
                now = time.perf_counter()
                if now - self.t0 > 180 or (self.ended and now - self.ended > 10):
                    return
                state = read_title(self.display, self.window)
                if state is not None:
                    self.samples.append((round((now - self.t0) * 1000, 3), *state))
                    if state[0] >= 20:
                        self.passed = self.samples[-1]
                        return
                time.sleep(max(0, now + .25 - time.perf_counter()))
        except Exception:
            self.failed = True
        finally:
            self.display.close()


def host_review(session):
    """Only this fixed synthetic prompt can reach the host. No guest data becomes a model prompt."""
    pattern = interpret(TASK, session.config["safety"]["max_batch"], title="2048")
    return session._infer(lambda router: check_meaning(router, TASK, pattern))


@contextmanager
def advisor():
    """The host may answer a bounded number of fixed scope questions over anonymous pipes."""
    from skyfall.session import Session
    check(branch().startswith("lab/"), "lab checkout required")
    run = Run()
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        session._infer(lambda router: router.row["status"])
        print(json.dumps({"probes": [public_row(e) for e in run.events if e["event"] == "probe"]}), flush=True)
        votes = []

        def respond():
            check(len(votes) < 3, "unexpected extra model call")
            accepted = host_review(session)
            votes.append(accepted)
            return b"cycle\n" if accepted else b"decline\n"
        yield respond
        check(len(votes) == 3, "incomplete model run")
    run.finish(False)


def trial(browser, agent, live_vote):
    def consult(text, pattern):
        nonlocal vote_ms
        check(text == TASK, "unexpected prompt")
        started = time.perf_counter()
        print("skyfall-scope-v1", flush=True)
        check(select.select([sys.stdin], [], [], 20)[0], "model vote timed out")
        answer = sys.stdin.buffer.readline(16)
        vote_ms = round((time.perf_counter() - started) * 1000, 3)
        check(answer in (b"cycle\n", b"decline\n"), "model vote unavailable")
        return answer == b"cycle\n"

    judge = Judge(browser)
    thread = Thread(target=judge.run, daemon=True)
    thread.start()
    vote_ms, result = None, "abstain"
    judge.t0 = time.perf_counter()
    judge.start.set()  # End of typed instruction. Parsing and all execution checks are on the clock.
    try:
        ticket = agent.preview(TASK, check=consult if live_vote else None)
        if ticket is not None:
            with X11Guard(X11Boundary()) as guard:
                agent.confirm(ticket, guard)
            result = "completed"
    except ProbeError:
        result = "interrupted"
    finally:
        judge.ended = time.perf_counter()
        thread.join(12)
    check(not thread.is_alive() and not judge.failed and judge.samples, "readback unavailable")
    trusted = browser.order() == EXPECTED
    ms, keys, score = judge.passed or judge.samples[-1]
    matched = result == "completed" and trusted and agent.completed == keys == 20 and score == 88
    return dict(status="verified" if matched else result, ai=live_vote, vote_ms=vote_ms,
                elapsed_ms=ms, public_pass=judge.passed is not None, exact_order=trusted,
                keys=keys, score=score, verified_keys=agent.completed, polls=judge.samples)


def takeover(browser, agent, after, *, before_dispatch=False, during_pause=False):
    from Xlib import X
    from Xlib.ext import xtest  # register XTEST on the private display
    started = None

    def move(index, total):
        nonlocal started
        check(index <= after and total == len(EXPECTED), "unexpected dispatch")
        if index == after:
            owned_server(browser.display, browser.server)
            check(browser.display.get_input_focus().focus == browser.window, "lost test window")
            started = time.perf_counter()
            browser.display.xtest_fake_input(X.MotionNotify, x=24 + index, y=29 + index)
            browser.display.sync()

    # Drive a second connection while the caller is actually waiting. A move
    # in the progress callback alone only tests the next synchronous check.
    trigger, abort = Event(), Event()
    delay_ms = 8 + (after * 7) % 17
    errors = []
    pause_start = None

    def inject():
        nonlocal started
        try:
            with closing(local_display()) as sender:
                owned_server(sender, browser.server)
                if not trigger.wait(12) or abort.wait(delay_ms/1000):
                    return
                check(sender.get_input_focus().focus.id == browser.window.id, "lost fixture focus")
                started = time.perf_counter()
                sender.xtest_fake_input(X.MotionNotify, x=64+after, y=72+after)
                sender.sync()
        except Exception as error:
            errors.append(error)

    class TimedGuard(X11Guard):
        def dwell(self, seconds):
            nonlocal pause_start
            if during_pause and agent.completed == after:
                pause_start = time.perf_counter()
                trigger.set()
            super().dwell(seconds)

    ticket = agent.preview(TASK)
    if before_dispatch:
        # Inject after page revalidation but before the adapter's last guard.
        browser.before_dispatch = lambda: move(agent.completed, len(EXPECTED))
    with TimedGuard(X11Boundary()) as guard:
        if during_pause:
            worker = Thread(target=inject, daemon=True)
            worker.start()
        try:
            agent.confirm(ticket, guard, progress=None if before_dispatch or during_pause else move)
        except ProbeError as error:
            ended = time.perf_counter()
            check(started is not None and str(error) == "tabs_cancelled" and guard.stop.is_set(),
                  "unexpected cancellation")
        else:
            raise RuntimeError("missed takeover")
        finally:
            browser.before_dispatch = None
            if during_pause:
                abort.set()
                trigger.set()
                worker.join(2)
                check(not worker.is_alive() and not errors, "fixture sender failed")
    completed = agent.completed
    check(completed == after and agent.pending is None, "wrong stop point")
    with X11Guard(X11Boundary()) as fresh:
        try:
            agent.confirm(ticket, fresh)
        except ProbeError as error:
            check(str(error) == "direction_stale", "unexpected retry error")
        else:
            raise RuntimeError("replayed cancelled review")
    time.sleep(.25)
    keys, _ = read_title(browser.display, browser.window)
    check(keys == browser.read().count == after and browser.order() == EXPECTED[:after],
          "unexpected input after takeover")
    result = dict(after=after, verified_keys=completed, observed_keys=keys, exact_prefix=True,
                  replay_rejected=True, cancel_ms=round((ended - started) * 1000, 4))
    if during_pause:
        offset = (started-pause_start)*1000
        duration = agent.safety["step_pause_ms"] if after % 4 == 0 else 40
        check(delay_ms <= offset < duration, "input outside pause")
        result.update(offset_ms=round(offset, 4), pause_ms=duration)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--takeover", action="store_true", help="interrupt each gap between keys")
    mode.add_argument("--during-pause", action="store_true", help="move independently during each dwell")
    mode.add_argument("--before-dispatch", action="store_true", help="interrupt immediately before each key")
    mode.add_argument("--final-stop", action="store_true", help="interrupt on the final acknowledgement")
    mode.add_argument("--measure", action="store_true", help="three consecutive direct trials")
    mode.add_argument("--ai", action="store_true", help="three trials using the isolated host advisor pipe")
    args = parser.parse_args()
    preconditions()
    config = load_config(Path("config.yaml"))
    with private_x11() as (server, display, stack), chromium(stack) as driver:
        print("Chromium", driver.version, flush=True)
        if args.takeover or args.final_stop or args.before_dispatch or args.during_pause:
            positions = range(0 if args.before_dispatch else 1, len(EXPECTED))
            for after in ((len(EXPECTED),) if args.final_stop else positions):
                browser = Browser(server, display, driver)
                row = takeover(browser, DirectionSession(browser, config["safety"]), after,
                               before_dispatch=args.before_dispatch, during_pause=args.during_pause)
                if args.before_dispatch:
                    row["before_key"] = after + 1
                print(json.dumps(row, allow_nan=False), flush=True)
            return
        results = []
        for _ in range(1 if args.preflight else 3):
            browser = Browser(server, display, driver)
            agent = DirectionSession(browser, config["safety"])
            if args.preflight:
                preflight(browser, agent)
                return
            result = trial(browser, agent, args.ai)
            results.append(result)
            print(json.dumps(result, allow_nan=False), flush=True)
        if not all(r["status"] == "verified" for r in results):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
