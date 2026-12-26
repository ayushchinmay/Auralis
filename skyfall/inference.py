"""Keep model waits interruptible without moving any desktop work off its owning thread."""

from threading import Event, Thread, current_thread

from .ollama import ModelStop, ProbeError


class ModelWait:
    """One desktop dispatcher per session. Never queue work behind a cancelled request."""

    def __init__(self):
        self.thread = None
        self.failed = Event()

    @property
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def available(self):
        if self.failed.is_set():
            raise ProbeError("eviction_failed")
        if self.busy and self.thread is not current_thread():
            raise ProbeError("model_draining")

    def join(self):
        if self.thread is not None:
            self.thread.join()
            self.thread = None

    def call(self, compute, check, release):
        """Wait for a pure model decision. On takeover the worker owns cleanup until exit."""
        if check is not None:
            check()
        self.available()
        if self.busy:
            raise ProbeError("model_draining")
        if check is None:
            return compute()

        signal = ModelStop()
        ready, accepted = Event(), Event()
        result = error = None

        def run():
            nonlocal result, error
            try:
                with signal:
                    signal.check()
                    result = compute()
            except BaseException as exc:
                error = exc
                if isinstance(exc, ProbeError) and str(exc) == "eviction_failed":
                    self.failed.set()
            finally:
                # Hand off only if the desktop guard still accepts this exact turn.
                ready.set()
                accepted.wait()
                if signal.cancelled.is_set():
                    result = error = None
                    try:
                        release()
                    except BaseException:
                        self.failed.set()

        self.thread = Thread(target=run, daemon=False, name="skyfall-model")
        try:
            self.thread.start()
            while not ready.wait(.005):
                check()
            check()
        except BaseException:
            signal.stop()
            if self.thread.ident is None:
                self.thread = None
            raise
        finally:
            accepted.set()
        self.join()
        if error is not None:
            raise error
        return result
