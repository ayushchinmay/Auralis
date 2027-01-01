"""Keep the existing instant app launcher independent of model initialization and the UI thread."""
from queue import SimpleQueue
from threading import Event, Thread
from subprocess import SubprocessError

from .host import Desktop
from .web_navigation import canonical, navigate


def launch_name(text):
    verb, _, name = text.strip().rstrip(".!?").partition(" ")
    return name.strip() if verb.casefold() == "open" else ""


def matching_app(choice, name):
    resolved = choice.get("app", "").casefold()
    return bool(name) and choice["status"] == "ok" and (
        resolved == name.casefold() or resolved.endswith(" " + name.casefold()))


def launch_clauses(subject):
    """Yield candidate boundaries, preserving the original spelling of the payload."""
    words = subject.split()
    for i, word in enumerate(words[:-1]):
        if word.casefold() == "and" and i:
            yield " ".join(words[:i]).rstrip(","), " ".join(words[i+1:])
        elif word.endswith((".", ";", ",")):
            yield " ".join(words[:i+1])[:-1], " ".join(words[i+1:])


class Launcher:
    def __init__(self, events):
        self.events = events
        self.inbox = SimpleQueue()
        self.thread = self.current = self.host = None
        self.last_launch = None

    def prepare(self):
        if self.thread is None:
            self.thread = Thread(target=self.work, name="desktop-launch", daemon=True)
            self.thread.start()

    def start(self, name):
        if self.current:
            return
        self.prepare()
        self.current = Event()
        self.inbox.put((self.current, name))

    def cancel(self):
        if self.current:
            ticket = self.current
            ticket.set()
            self.current = None
            host = self.host
            if host:
                host.interrupt(ticket)

    def close(self):
        self.cancel()
        self.inbox.put(None)

    def open(self, host, ticket, name):
        if name.lower().startswith("https://"):
            url = canonical(name)
            if not url:
                return False, "Use one HTTPS address with no query or login information."
            result = navigate(host, url, ticket)
            if result["status"] != "ok":
                return False, result["reason"]
            return True, "Address verified · " + url.split("/")[2]
        choice = host.request("resolve", value=name)
        if not matching_app(choice, name):
            return False, choice.get("reason", "Use the full app name from Start.")
        if ticket.is_set():
            return False, "Stopped"
        result = host.request("open", value=choice["app"])
        if result["status"] != "ok":
            return False, result["reason"]
        if host.request("front")["hwnd"] != result["hwnd"]:
            return False, "Another window came to the front."
        self.last_launch = (ticket, result["hwnd"])
        return True, result["app"] + " is in front"

    def work(self):
        # Resolve the catalog once, outside Tk, then reuse it for subsequent requests.
        item = None
        while True:
            try:
                with Desktop() as host:
                    self.host = host
                    host.request("prepare")
                    while True:
                        item = self.inbox.get()
                        if item is None:
                            return
                        ticket, name = item
                        if not ticket.is_set():
                            host.ticket = ticket
                            try:
                                result = self.open(host, ticket, name)
                            finally:
                                host.ticket = None
                            self.events.put((ticket, "launch", result))
                        item = None
                        if host.proc.poll() is not None:
                            break
            except (OSError, RuntimeError, ValueError, KeyError, SubprocessError):
                if item is None:
                    item = self.inbox.get()
                    if item is None:
                        return
                self.events.put((item[0], "launch", (False, "Windows didn’t respond. Try again.")))
                item = None
            finally:
                self.host = None
