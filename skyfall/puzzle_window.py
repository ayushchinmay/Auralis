"""One named Sudoku turn or a continuation of the exact verified board."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import partial
import ntpath
import os
import re
import subprocess
import time
from types import SimpleNamespace

from . import interruption, launch, named_window, sudoku, target
from .interruption import DispatchGuard
from .ollama import ProbeError
from .tab_titles import BROWSERS, SCOPE


@dataclass(frozen=True, repr=False)
class Board:
    app: str
    pid: int
    handle: int
    identity: str


@dataclass(frozen=True, repr=False)
class Puzzle:
    app: str
    task: str
    grid: str = ""
    resume: Board | None = None
    fresh: str = ""

    @property
    def action(self):
        if self.grid or self.fresh:
            return "Open board" if self.task == "open" else "Open and solve"
        return {"solve": "Solve", "resume": "Resume Sudoku", "step": "Fill one", "check": "Check board",
                "hint": "Show hint", "undo": "Undo cells", "repair": "Fix and solve", "correct": "Fix mistakes"}[self.task]


NEW = re.compile(r"(open|open and solve|solve) (?:a |the )?(?:practice )?sudoku"
                 r"(?: ([0-9.]{81}|[0-9.]{9}(?:[ /][0-9.]{9}){8}))?( then solve it| and solve it)?")


def request(text, board=None):
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 160:
        return None
    words = " ".join(text.lower().split()).removeprefix("please ")
    # A trailing dot may represent the last empty square of a supplied puzzle.
    if not re.search(r"[0-9.]\.$", words):
        words = words.removesuffix(".")
    scope = SCOPE.search(words)
    app = BROWSERS[scope[1]] if scope else None
    task = words[:scope.start()] if scope else words
    if SCOPE.search(task):
        return None
    if fresh := re.fullmatch(r"(open|open and solve|solve) (?:a )?(new|random|fresh|hard) sudoku", task):
        return Puzzle(app or "msedge", "open" if fresh[1] == "open" else "solve",
                      fresh="hard" if fresh[2] == "hard" else "new")
    if match := NEW.fullmatch(task):
        verb, digits, tail = match.groups()
        if tail and verb != "open":
            return None
        if verb != "solve" or digits:
            grid = (digits or sudoku.PRACTICE).replace(" ", "").replace("/", "").replace(".", "0")
            kind = "open" if verb == "open" and not tail else "solve"
            return Puzzle(app or "msedge", kind, grid)
    if not app and not isinstance(board, Board):
        return None
    name = app or board.app
    if action := sudoku.request(task, name + ".exe"):
        # Bind replacements and undo to the previously verified board in
        # that browser, even when the user repeats the browser name.
        resume = board if not app or (action in ("undo", "resume", "repair", "correct") and board and board.app == app) else None
        return Puzzle(name, action, resume=resume)


def _launch(path, command, boundary, stop):
    private = "--incognito" if command.app == "chrome" else "--inprivate"
    args = [str(path), private, "--new-window", sudoku.sheet(command.grid)]
    env = launch.application_environment()
    if stop.is_set() or interruption.input_boundary() != boundary:
        raise ProbeError("tabs_cancelled")
    try:
        return subprocess.Popen(args, executable=str(path), cwd=str(path.parent), env=env,
                                close_fds=True, shell=False, creationflags=subprocess.CREATE_NO_WINDOW,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise ProbeError("launch_failed") from None


def _new_window(desktop, original, boundary, stop):
    """An existing browser process may receive the request. Never adopt an old window."""
    sample = interruption.input_reader()
    deadline = time.monotonic() + 15
    last = None
    while time.monotonic() < deadline:
        tick, foreground = sample()
        if stop.is_set() or tick != boundary[0]:
            raise ProbeError("tabs_cancelled")
        fresh = [row for row in desktop.roots(named_window.CHROMIUM) if row[1] not in original]
        if len(fresh) > 1:
            raise ProbeError("named_ambiguous")
        current = fresh[0] if fresh else None
        if foreground != boundary[1] and (not current or foreground != current[1]):
            raise ProbeError("tabs_cancelled")
        if current and desktop.ready(current[1]):
            if current == last:
                return current[:2]
            last = current
        else:
            last = None
        stop.wait(.08)
    raise ProbeError("launch_timeout")


@contextmanager
def _specific(desktop, path, pid, handle, stop):
    with target.bind(pid, handle) as owner:
        def verify(signal):
            owner()
            if signal is not None and signal.is_set():
                raise ProbeError("tabs_cancelled")
            if (ntpath.normcase(owner.image_path() or "") != ntpath.normcase(path)
                    or not desktop.ready(handle) or not any((p, h) == (pid, handle)
                        for p, h, _ in desktop.roots(named_window.CHROMIUM))):
                raise ProbeError("named_changed")
        verify(stop)
        yield pid, handle, verify, partial(named_window.focus_window, desktop, handle, stop)


def available_here(task, window, board, receipt):
    """Use the same window and undo policy at row selection and worker start."""
    if board and (board.app, board.pid, board.handle) != (window.app, window.pid, window.handle):
        return False
    if receipt is None:
        return task not in ("undo", "resume")
    # Repairs use a different native restore mode and always stay in Ask.
    if not board or receipt.identity != board.identity or receipt.repaired:
        return False
    if receipt.unfinished:
        # Only an explicit Resume may extend a verified prefix.
        return receipt.continuation == "solve" and task in ("resume", "undo", "check", "hint")
    return task != "resume"


def run_here(work, task, window, boundary, stop, *, progress=None):
    """Keep the caller's captured browser lease and never select or start a browser."""
    if type(task) is not str or task not in ("solve", "step", "hint", "check", "undo", "resume"):
        raise ProbeError("tabs_invalid_request")
    if (os.name != "nt" or work.pid is not None or work.check is not None or not boundary
            or not window or window.app not in ("chrome", "msedge") or not window.pid or not window.handle):
        raise ProbeError("tabs_window")
    if stop is None or stop.is_set():
        raise ProbeError("tabs_cancelled")

    source = window.app, window.pid, window.handle
    previous, receipt = work.sudoku_target, work.sudoku_receipt
    if not available_here(task, window, previous, receipt):
        return "stale", 0

    observed = None

    def current():
        return (work.pid is None and work.check is None and work.sudoku_target is previous
                and work.sudoku_receipt is receipt)

    def accept(identity, grid):
        nonlocal observed
        board = Board(*source, identity)
        if not current() or (previous and board != previous) or (receipt and grid != receipt.after):
            return False
        observed = board
        return True

    # The helper updates its receipt even on a stale reply. Isolate that write
    # so a cleared or replaced workspace cannot inherit this turn's undo.
    scoped = SimpleNamespace(session=work.session, sudoku_receipt=receipt)
    with window.trusted_image(stop):
        if not current():
            return "stale", 0
        state, count = sudoku.run_verified(
            scoped, task, boundary, stop, False, progress, window.app,
            (window.pid, window.handle, window.verify, window.focus), accept=accept)
        if not current():
            return ("changed", count) if isinstance(count, int) and count else ("stale", 0)
        if observed and (count or state == "complete"):
            work.sudoku_target, work.sudoku_receipt = observed, scoped.sudoku_receipt
        return state, count


def run(work, command, boundary, stop, *, preview=False, progress=None):
    if (os.name != "nt" or work.pid is not None or work.check is not None or not boundary or stop is None
            or stop.is_set() or command.app not in ("chrome", "msedge")):
        raise ProbeError("tabs_window")
    if command.task in ("undo", "resume") and (
            command.grid or command.fresh or not command.resume or not work.sudoku_receipt or
            command.resume.identity != work.sudoku_receipt.identity or
            (command.task == "resume" and not work.sudoku_receipt.continuation)):
        return "stale", 0
    if command.fresh:
        if (command.grid or command.resume is not None or command.task not in ("open", "solve")
                or command.fresh not in ("new", "hard")):
            raise ProbeError("tabs_window")
        if preview:
            return ("hard" if command.fresh == "hard" else "fresh"), 0
        grid = sudoku.generate(lambda: _still_running(stop), hard=command.fresh == "hard")
        if grid is None:
            return "limit", 0
        command = Puzzle(command.app, command.task, grid)
    if command.grid:
        if command.task == "solve":
            status, answer = sudoku.solve(command.grid, lambda: _still_running(stop))
            if status != "unique" or preview:
                return status, command.grid.count("0") if answer else 0
        if preview:
            return "practice", 0
    desktop = named_window.Desktop()
    previous = command.resume
    with ExitStack() as stack:
        caller = stack.enter_context(target.caller(boundary[1]))
        path = stack.enter_context(launch.executable(command.app, desktop))
        if command.grid:
            with DispatchGuard(boundary, stop) as guard:
                original = {hwnd for _, hwnd, _ in desktop.roots(named_window.CHROMIUM)}
                caller()
                guard.check()
            # The new browser may receive foreground immediately. Permit
            # that handoff only while looking for the new window below.
            child = _launch(path, command, boundary, stop)
            pid, handle = _new_window(desktop, original, boundary, stop)
            window = stack.enter_context(_specific(desktop, path, pid, handle, stop))
        elif previous:
            if previous.app != command.app or previous != work.sudoku_target:
                return "stale", 0
            window = stack.enter_context(_specific(desktop, path, previous.pid, previous.handle, stop))
        else:
            window = stack.enter_context(named_window.select(command.app, stop, expected_path=path))
        caller()
        observed = None

        def remember(identity, grid):
            nonlocal observed
            observed = Board(command.app, *window[:2], identity)
            return previous is None or observed == previous

        state, count = sudoku.run_verified(work, command.task, boundary, stop, preview, progress, command.app,
                                           window, expected_grid=command.grid or None, accept=remember)
        if not preview and observed and (state == "opened" or (isinstance(count, int) and count)):
            work.sudoku_target = observed
        return state, count


def _still_running(stop):
    if stop.is_set():
        raise ProbeError("tabs_cancelled")
