"""Keep model waits interruptible without moving any desktop work off its owning thread."""

from threading import Event, Lock, Thread, current_thread

from .ollama import ModelStop, ProbeError


class Preparation:
    """A single opt-in load. Stop and successful handoff are mutually exclusive."""

    def __init__(self, *, allow_wait=False):
        self.allow_wait = allow_wait
        self.signal = ModelStop()
        self.lock = Lock()
        self.done = Event()
        self.error = None

    def cancel(self):
        with self.lock:
            if self.done.is_set():
                return False
            self.signal.stop()
            return True

    def run(self, compute, release, failed):
        try:
            with self.signal:
                self.signal.check()
                compute()
            with self.lock:
                self.signal.check()
                self.done.set()
        except BaseException as exc:
            self.error = str(exc) if isinstance(exc, ProbeError) else "unavailable"
            if self.error == "eviction_failed":
                failed.set()
            try:
                release()
            except BaseException:
                failed.set()
                self.error = "eviction_failed"
            self.done.set()


class ModelWait:
    """One desktop dispatcher per session. Never queue work behind a cancelled request."""

    def __init__(self):
        self.thread = None
        self.preparation = None
        self.failed = Event()

    @property
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def available(self):
        if self.failed.is_set():
            raise ProbeError("eviction_failed")
        if self.busy and self.thread is not current_thread():
            if self.preparation and not self.preparation.signal.cancelled.is_set():
                raise ProbeError("model_preparing")
            raise ProbeError("model_draining")

    def prepare(self, compute, release, *, allow_wait=False):
        self.available()
        if self.busy:
            raise ProbeError("model_preparing")
        self.preparation = handle = Preparation(allow_wait=allow_wait)
        self.thread = Thread(target=handle.run, args=(compute, release, self.failed),
                             daemon=False, name="skyfall-prepare")
        try:
            self.thread.start()
        except BaseException:
            handle.cancel()
            if self.thread.ident is None:
                self.thread = self.preparation = None
            raise
        return handle

    def join(self):
        if self.thread is not None:
            self.thread.join()
            self.thread = self.preparation = None

    def call(self, compute, check, release):
        """Wait for a pure model decision. On takeover the worker owns cleanup until exit."""
        prep = self.preparation
        if check is not None and prep is not None and prep.allow_wait and self.busy:
            # The dispatcher keeps ownership of this request. Never post its
            # contents to the loading worker or retry a failed preparation.
            try:
                while not prep.done.is_set():
                    check()
                    prep.signal.check()
                    prep.done.wait(.005)
            except BaseException:
                prep.cancel()
                raise
            self.join()
            if prep.error:
                raise ProbeError(prep.error)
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

        self.preparation = None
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
