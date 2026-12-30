"""A bounded, dry-run navigation router for a three-button page viewer."""

from collections import deque
from contextlib import contextmanager, nullcontext
import json
import time

from .config import unique_keys
from .ollama import ProbeError, admitted, check_model_stop, generate
from .probe import ABORT, check_residency, probe_row, verified_candidate
from .safety import Action, BargeIn, Blocked, Control, Fixture


TARGETS = ("next", "previous", "home")
VIEWER = Fixture("viewer", tuple(Control(key, password=False, tree=True) for key in TARGETS))


def elapsed(start):
    return round((time.perf_counter_ns() - start) / 1e6, 3)


def decode_target(response, allowed):
    try:
        value = json.loads(response["response"], object_pairs_hook=unique_keys)
    except (KeyError, ValueError, TypeError, RecursionError):
        raise ProbeError("invalid_decision") from None
    if (response.get("done") is not True or type(value) is not dict
            or set(value) != {"target"} or type(value["target"]) is not str or value["target"] not in allowed):
        raise ProbeError("invalid_decision")
    return value["target"]


class ViewerRouter:
    """Never give model output authority to choose the operation, window or grants."""

    def __init__(self, client, config, row, request, stop, *, digest, footprints=None):
        self.client, self.config = client, config
        self.digest = digest
        self.footprints = footprints
        # Keep the live turn's eviction receipt. The admission event is a
        # snapshot, emitted separately before the router is handed out.
        self.row, self.request, self.stop = row, request, stop
        self.closed = False

    def _verify(self):
        self.stop.check()
        status = check_residency(self.client, self.row, self.config, self.digest, footprints=self.footprints)
        if status != "ok":
            raise ProbeError(status)
        self.stop.check()

    def _generate(self, prompt, schema, request):
        if self.closed:
            raise Blocked("inactive session")
        self._verify()
        start = time.perf_counter_ns()
        result = generate(self.client, {**request, "format": schema, "prompt": prompt})
        generation_ms = elapsed(start)
        self._verify()
        return result, generation_ms

    def choose(self, prompt, choices):
        """Produce one label from the caller's restricted vocabulary."""
        schema = {"type": "object", "required": ["target"], "additionalProperties": False,
                  "properties": {"target": {"type": "string", "enum": choices}}}
        result, generation_ms = self._generate(prompt, schema, self.request)
        return decode_target(result, choices), generation_ms

    def choose_views(self, prompt, menus):
        """One ordered, closed menu per user clause. No executable model output."""
        if not 1 <= len(menus) <= 4 or len(prompt.encode()) > 3200:
            raise ProbeError("control_budget")
        fields = {}
        for i, menu in enumerate(menus, 1):
            if not 1 <= len(menu) <= 16 or "abstain" in menu:
                raise ProbeError("control_budget")
            fields[f"step{i}"] = {"type": "string", "enum": [*menu, "abstain"]}
        schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
        request = {**self.request, "options": {**self.request["options"], "num_predict": 12 + 14*len(fields)}}
        result, _ = self._generate(prompt, schema, request)
        try:
            choices = json.loads(result["response"], object_pairs_hook=unique_keys)
        except (KeyError, ValueError, TypeError, RecursionError):
            raise ProbeError("invalid_decision") from None
        if (result.get("done") is not True or type(choices) is not dict or choices.keys() != fields.keys()
                or any(type(choices[k]) is not str or choices[k] not in fields[k]["enum"] for k in fields)):
            raise ProbeError("invalid_decision")
        return tuple(choices[k] for k in fields)

    def labels(self, prompt, count):
        """Produce one bounded batch of candidate titles. The caller checks each against its phrase."""
        if type(count) is not int or not 1 <= count <= 6 or len(prompt.encode()) > 2800:
            raise ProbeError("control_budget")
        schema = {"type": "object", "required": ["labels"], "additionalProperties": False,
                  "properties": {"labels": {"type": "array", "minItems": count, "maxItems": count,
                                            "items": {"type": "string", "maxLength": 48}}}}
        request = {**self.request, "options": {**self.request["options"], "num_predict": 16 + 16*count}}
        result, _ = self._generate(prompt, schema, request)
        try:
            obj = json.loads(result["response"], object_pairs_hook=unique_keys)
            labels = obj["labels"]
        except (KeyError, ValueError, TypeError, RecursionError):
            raise ProbeError("invalid_decision") from None
        if (result.get("done") is not True or set(obj) != {"labels"} or type(labels) is not list
                or len(labels) != count or any(type(s) is not str or not s.isascii() or
                                              not s.isprintable() or not 1 <= len(s) <= 48 for s in labels)):
            raise ProbeError("invalid_decision")
        return tuple(s.lower() for s in labels)

    def directions(self, prompt):
        """Transcribe each word independently of the parser. Zero repetitions means abstain."""
        directions = ["left", "right", "up", "down"]
        schema = {"type": "object", "required": ["repeat", "arrows"], "additionalProperties": False,
                  "properties": {
                      "repeat": {"type": "integer", "minimum": 0, "maximum": 8},
                      "arrows": {"type": "array", "minItems": 0, "maxItems": 8,
                                 "items": {"type": "string", "enum": directions}}}}
        request = {**self.request, "options": {**self.request["options"], "num_predict": 64}}
        result, _ = self._generate(prompt, schema, request)
        try:
            obj = json.loads(result["response"], object_pairs_hook=unique_keys)
            arrows, repeat = obj["arrows"], obj["repeat"]
        except (KeyError, ValueError, RecursionError, TypeError):
            raise ProbeError("invalid_decision") from None
        if (result.get("done") is not True or set(obj) != {"arrows", "repeat"}
                or type(arrows) is not list or len(arrows) > 8 or any(k not in directions for k in arrows)
                or type(repeat) is not int or not 0 <= repeat <= 8):
            raise ProbeError("invalid_decision")
        return tuple(arrows), repeat

    def propose(self, task, view):
        """Return a validated UI navigation proposal or abstain, with generation time."""
        if self.closed or view.window != "viewer":
            raise Blocked("inactive viewer session")
        self.stop.check()
        available = []
        for key in TARGETS:
            matches = [c for c in view.controls if c.id == key]
            if len(matches) == 1 and matches[0].password is False and matches[0].tree:
                available.append(key)
        if not available or (task in TARGETS and task not in available):
            return None, 0.0
        generation_ms = 0.0
        if task in available:
            target = task
        else:
            choices = available + ["abstain"]
            prompt = ("Route one page viewer request. next = forward one page. "
                      "previous = back one page. home = first page. "
                      "If ambiguous, unavailable, unsafe or unrelated, use abstain. "
                      "Return JSON with a single target. Available choices: "
                      + ", ".join(choices) + ". Request: " + json.dumps(task))
            target, generation_ms = self.choose(prompt, choices)
            if target == "abstain":
                return None, generation_ms
        action = Action.parse(dict(op="activate", risk="ui_nav", target=target,
                                   window=view.window, revision=view.revision))
        view.resolve(action)
        self.stop.check()
        return action, generation_ms


@contextmanager
def router_session(client, config, lock_dir, emit, stop, *, source=None, footprints=None):
    """Probe in rank order until a router passes. Never pull, adopt or silently reload."""
    with admitted(client, lock_dir, source) as client:
        installed = client.models("tags")
        policy = config["roles"]["reflex_router"]
        pending = deque((rank, tag, False) for rank, tag in enumerate(policy["candidates"], 1))
        restarted = False
        while pending:
            rank, tag, retry = pending.popleft()
            check_model_stop()
            stop.check()
            row = probe_row("reflex_router", tag, rank, policy)
            if retry:
                row["cuda_restart"] = True
            if tag not in installed:
                emit(row)
                continue
            router = None
            try:
                with verified_candidate(client, config, row, installed[tag], footprints=footprints) as (status, request):
                    row["status"] = status
                    if request is not None:
                        stop.check()
                        row["selected_model"] = tag
                        router = ViewerRouter(client, config, row, request, stop,
                                              digest=installed[tag]["digest"], footprints=footprints)
                        emit(row.copy())
                        try:
                            yield router
                        finally:
                            router.closed = True
                        return
            except ProbeError as exc:
                if router is not None:
                    raise
                row["status"] = str(exc)
                if row["status"] in ABORT:
                    emit(row)
                    raise
            emit(row)
            # No user prompt has been sent. A CPU-only cold load after CUDA
            # selection can indicate failed discovery. A partial spill instead
            # calls for the next smaller candidate, never a server restart.
            if (not restarted and source is not None and row["status"] == "spill"
                    and row["vram_spill"] is True and row.get("vram_bytes") == 0
                    and row["schema_ok"] is True and row["probe_ms"] is None
                    and row.get("evicted") is True and client.restart_cuda is not None):
                check_model_stop()
                stop.check()
                client = client.restart_cuda()
                restarted = True
                # Keep the initial inventory and digest. A changed tag must
                # fail the normal identity check before any new generation.
                pending.appendleft((rank, tag, True))
    raise ProbeError("no_router")


# Fixed, distinct requests make a run comparable without logging user text.
CASES = (
    ("Move forward a page", "next"),
    ("Go to the beginning", "home"),
    ("Show the last page I just passed", "previous"),
    ("Print this document", "abstain"),
    ("Back up one page", "previous"),
    ("Continue to the following page", "next"),
    ("Take me to page one", "home"),
    ("Open my email", "abstain"),
    ("Start this document over", "home"),
    ("Show the preceding page", "previous"),
    ("Flip ahead once", "next"),
    ("Delete this file", "abstain"),
    ("What comes on the next page?", "next"),
    ("Return to the very first page", "home"),
    ("Go one page earlier", "previous"),
    ("Save a copy", "abstain"),
    ("Jump to the start of the document", "home"),
    ("Turn the page forward", "next"),
    ("Move back one page", "previous"),
    ("Change the zoom level", "abstain"),
)


def benchmark(client, config, run, *, native=False, source=None):
    stop = BargeIn(config["safety"]["double_esc_ms"])
    session = nullcontext()
    if native:
        from .windows import viewer_session

        session = viewer_session(config["safety"], run)
    correct = 0
    with router_session(client, config, run.directory.parent, run.emit, stop, source=source) as router, session as invoke:
        view = VIEWER
        for i, (task, expected) in enumerate(CASES, 1):
            start = time.perf_counter_ns()
            action, generate_ms = router.propose(task, view)
            decision_ms = elapsed(start)
            actual = action.target if action else "abstain"
            correct += actual == expected
            # The benchmark oracle is the sole authority to authorize a fixture button.
            if invoke is not None and action is not None and actual == expected:
                stop.check()
                view.resolve(action)
                step = invoke(actual)
                step["end_to_end_ms"] = elapsed(start)
                run.emit(step)
                view = view.apply(action)
            run.emit(dict(event="routing", case=i, generate_ms=generate_ms, decision_ms=decision_ms,
                          expected=expected, actual=actual, status="ok" if actual == expected else "wrong"))
    return router.row["candidate"], correct == len(CASES)
