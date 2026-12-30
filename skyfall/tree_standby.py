"""Prepare a single target-free TreeNav process for a short-lived follow-up."""
from contextlib import ExitStack
from subprocess import TimeoutExpired
from threading import Event, Lock, Thread

from .ollama import ProbeError
from .windows import compiled_helper, helper_process, tree_image_digest


def prepare(workspace, *, immediate=False):
    """Start at most one target-free helper. Return only a newly started one."""
    idle = workspace.tree_standby
    if idle is not None and idle.worker.is_alive():
        return
    try:
        idle = TreeStandby(workspace.session.run)
        if immediate:
            idle.delay_seconds = 0
        workspace.tree_standby = idle.start()
        return idle
    except RuntimeError:
        workspace.tree_standby = None


def take(workspace, helpers, program, run, stop):
    """One foreground owner. Never retry a request on a second process."""
    standby, workspace.tree_standby = workspace.tree_standby, None
    return standby.take(helpers, program, run, stop) if standby is not None else None


class TreeStandby:
    # Idle preparation receives no PID, window handle, input signal or request.
    # Only the normal foreground dispatcher can take ownership of its pipes.
    delay_seconds = .25
    idle_seconds = 20

    def __init__(self, run):
        self.ready = Event()
        self.retire = Event()
        self.lock = Lock()
        self.slot = None
        self.preparing = False
        self.worker = Thread(target=self._prepare, args=(run,), name="settings-standby")

    def start(self):
        self.worker.start()
        return self

    def cancel_if_deferred(self):
        """Avoid starting a second build while immediate dispatch compiles its own."""
        with self.lock:
            if not self.preparing:
                self.retire.set()

    def _prepare(self, run):
        try:
            # Rapid back-to-back requests use the normal launch path.
            if self.retire.wait(self.delay_seconds):
                return
            with self.lock:
                if self.retire.is_set():
                    return
                self.preparing = True
            with ExitStack() as resources:
                program = resources.enter_context(compiled_helper(run, "TreeNav"))
                if self.retire.is_set():
                    return
                fingerprint = tree_image_digest(run, program)
                motion = getattr(run, "motion", "standard")
                channel = resources.enter_context(helper_process(program, "standby", run=run))
                if channel[1](cancelled=self.retire) != "ready":
                    raise ProbeError("native_failed")
                with self.lock:
                    if self.retire.is_set():
                        return
                    self.slot = resources, channel, fingerprint, motion
                    self.ready.set()
                self.retire.wait(self.idle_seconds)
                with self.lock:
                    self.slot = None
        except (OSError, ProbeError, TimeoutExpired, RuntimeError):
            # No request has been sent. The ordinary launch path is still safe.
            pass
        finally:
            self.retire.set()
            self.ready.set()

    def take(self, owner, program, run, stop):
        """Transfer the helper and its image locks at most once, before dispatch."""
        try:
            with self.lock:
                if not self.slot or self.retire.is_set() or stop.is_set():
                    return None
                resources, channel, fingerprint, motion = self.slot
                if (channel[0].poll() is not None or motion != getattr(run, "motion", "standard")
                        or fingerprint != tree_image_digest(run, program)):
                    return None
                self.slot = None
                owner.enter_context(resources.pop_all())
                return channel
        finally:
            self.retire.set()

    def close(self):
        self.retire.set()
        self.worker.join()
