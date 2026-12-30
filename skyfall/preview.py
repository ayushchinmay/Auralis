"""A local, supervised test of the desktop engine. No general mouse or keyboard tools."""
from threading import Thread
from subprocess import SubprocessError

from .agent import Agent
from .ollama import ModelStop, ProbeError
from .runner import Launcher, launch_name, matching_app


class Preview(Launcher):
    def __init__(self, events):
        super().__init__(events)
        self.agent = Agent()
        self.warm = ModelStop()
        self.ready = False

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
        subject = launch_name(request)
        if subject.lower().startswith("https://"):
            return super().open(host, ticket, subject)
        if subject:
            choice = host.request("resolve", value=subject)
            if matching_app(choice, subject):
                return super().open(host, ticket, subject)

        def progress(message):
            if not ticket.is_set():
                self.events.put((ticket, "progress", message))

        if not self.ready and self.thread is not None:
            progress("Loading local AI…")
            while not self.ready:
                if ticket.wait(.04):
                    return False, "Stopped"
        # Never inherit writing authority from an earlier request or a previously focused window.
        self.agent.desktop = host
        self.agent.previous = None
        try:
            with ModelStop() as job:
                job.cancelled = ticket
                answer = self.agent.run(request, job, progress, preview=True)
                job.check()
                return self.agent.verified, self.agent.window_titles or answer
        except ProbeError as error:
            if ticket.is_set():
                return False, "Stopped"
            if str(error) == "other_model_loaded":
                return False, "Another model is loaded. You can still open an app by name."
            if str(error) == "missing_model":
                return False, "No configured local model is installed."
            return False, "Local AI didn’t respond. Try again or open an app by name."
