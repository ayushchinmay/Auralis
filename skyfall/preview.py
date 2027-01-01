"""Shared hands-free session for voice and text. No modal approval channel."""
from threading import Event, Thread
from time import monotonic
from subprocess import SubprocessError

from .agent import Agent, Step, named
from . import operations
from .ollama import ModelStop, ProbeError
from .runner import Launcher, launch_name, matching_app, launch_clauses


def direct_operation(text):
    """Parse only complete, literal operands. Other language stays with the planner."""
    words = text.strip().rstrip(".!").split()
    if len(words) < 3:
        return None
    verb, arg = words[0].casefold(), words[1].casefold()
    if (verb, arg) == ("search", "for"):
        return Step("search", " ".join(words[2:]))
    # Binary arithmetic grammar. Operand order is determined by the operator.
    operators = {("add", "to"): "+", ("subtract", "from"): "-",
                 ("multiply", "by"): "*", ("divide", "by"): "/"}
    if len(words) == 4:
        op = operators.get((verb, words[2].casefold()))
        if op:
            a, b = words[1], words[3]
            if op == "-":
                a, b = b, a
            if all(n.isascii() and n.replace(".", "", 1).isdigit() for n in (a, b)):
                return Step("sequence", a + op + b)
    return None


class Preview(Launcher):
    def __init__(self, events, *, general=False):
        super().__init__(events)
        self.agent = Agent()
        self.warm = ModelStop()
        self.ready = False
        self.visual_check = False
        self.general = general
        self.inspect_only = False
        self.history = []
        self.history_until = 0.0

    def prepare(self):
        if self.thread is None:
            self.thread = Thread(target=self.work, name="preview", daemon=True)
            self.thread.start()

    def work(self):
        # Preload Ollama while the separate desktop worker enumerates installed applications.
        model = Thread(target=self.warmup, name="model-warmup", daemon=True)
        model.start()
        try:
            super().work()
        finally:
            self.warm.stop()
            model.join()
            self.agent.close()

    def warmup(self):
        try:
            with self.warm:
                self.agent.chat("Reply with OK.", "Ready?", first=True, tokens=8)
            self.events.put((None, "model", self.agent.tag))
        except (ProbeError, OSError, ValueError, RuntimeError, KeyError, SubprocessError):
            self.agent.close()
            self.agent = Agent()
            self.events.put((None, "model", ""))
        finally:
            self.ready = True

    def close(self):
        self.warm.stop()
        super().close()

    def open(self, host, ticket, request):
        inspect_only = self.general and self.inspect_only
        subject = "" if inspect_only else launch_name(request)
        operation = None
        app = None
        if subject.lower().startswith("https://"):
            self.agent.memory.clear()
            return super().open(host, ticket, subject)
        if subject:
            choice = host.request("resolve", value=subject)
            if matching_app(choice, subject):
                self.agent.memory.clear()
                self.history = []
                ok, message = super().open(host, ticket, subject)
                if ok and self.thread is not None:
                    point = host.request("anchor")
                    if point["status"] == "ok":
                        self.events.put((ticket, "point", (point["x"],point["y"])))
                return ok, message
        if self.general and not inspect_only:
            if subject:
                for prefix, tail in launch_clauses(subject):
                    candidate = direct_operation(tail)
                    if not prefix or not candidate:
                        continue
                    choice = host.request("resolve", value=prefix)
                    if matching_app(choice, prefix):
                        app, operation = choice["app"], candidate
                        break
            else:
                operation = direct_operation(request)

        def progress(message):
            if not ticket.is_set():
                self.events.put((ticket, "progress", message))

        if not operation and not self.ready and self.thread is not None:
            progress("Loading local AI…")
            while not self.ready:
                if ticket.wait(.04):
                    return False, "Stopped"
        # Never inherit writing authority from an earlier request or a previously focused window.
        self.agent.desktop = host
        self.agent.visual_check = self.visual_check
        self.agent.hands_free = True
        self.agent.previous = None
        def approach(x, y):
            arrived = Event()
            self.events.put((ticket, "point", (x, y, arrived)))
            deadline = monotonic() + 1.8
            while not arrived.wait(.02):
                if ticket.is_set() or monotonic() >= deadline:
                    raise InterruptedError("Pointer movement interrupted.")
        self.agent.pointer = approach if self.thread else None
        try:
            with ModelStop() as job:
                job.cancelled = ticket
                if operation:
                    self.history = []
                    job.check()
                    if app:
                        progress(f"Opening {app}…")
                        opened = host.request("open", value=app)
                        if opened.get("status") != "ok":
                            return False, opened.get("reason", "Unable to open the requested app.")
                    deadline = monotonic() + (4 if app else 0)
                    while True:
                        job.check()
                        screen = host.snapshot()
                        if app and screen.get("hwnd") != opened["hwnd"]:
                            return False, "The active window changed before the next step."
                        if screen.get("status") != "ok" or screen.get("protectedContent"):
                            return False, "I couldn’t verify the active window."
                        ready = (screen.get("browser") if operation.kind == "search"
                                 else operations.standard_keys(screen))
                        if ready or monotonic() >= deadline:
                            break
                        ticket.wait(.15)
                    if ready:
                        return operations.perform(self.agent, operation, request, screen, job,
                                                  progress, None, named)
                    if app:
                        return False, f"Opened {app}, but could not verify the required controls."
                    if not self.ready and self.thread is not None:
                        return False, "The local model is still starting."
                if self.general:
                    from .core_loop import run_general
                    if monotonic() >= self.history_until:
                        self.history = []
                    ok, answer, _trace = run_general(
                        self.agent, request, job, max_turns=14,
                        history=self.history, progress=progress, inspect_only=inspect_only,
                    )
                    job.check()
                    if ok:
                        self.history = [*self.history[-2:], (request[:160], str(answer)[:160])]
                        self.history_until = monotonic() + 90.0
                    else:
                        self.history = []
                    return ok, answer
                answer = self.agent.run(request, job, progress, preview=True)
                job.check()
                return self.agent.verified, self.agent.window_titles or answer
        except InterruptedError as error:
            self.history = []
            return False, str(error)
        except ProbeError as error:
            if ticket.is_set():
                return False, "Stopped"
            if str(error) == "other_model_loaded":
                return False, "Another model is loaded. You can still open an app by name."
            if str(error) == "missing_model":
                return False, "No configured local model is installed."
            if str(error) == "no_vision":
                return False, "No separate local vision model is installed."
            if str(error) == "incomplete_turn":
                return False, "The model ran out of space before finishing this step."
            return False, "Local AI didn’t respond. Try again or open an app by name."
