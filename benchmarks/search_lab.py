"""Run guarded list navigation and a three-action Freefall-style search on private WPF windows."""

import argparse
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import re
from threading import Event
import time

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.filtering import FilterSession, ordinal, relative, resolve
from skyfall.interruption import input_boundary
from skyfall.local import panel_client
from skyfall.ollama import ProbeError
from skyfall.router import elapsed, router_session
from skyfall.safety import BargeIn
from skyfall.windows import compiled_helper, helper_process


TASK = ("Search for Jev, then open the second result.", "Jev", 2)
VARIANTS = (
    ("Find Ruby and open result three.", "Ruby", 3),
    ("Look up Meadow. Show me the top match.", "Meadow", 1),
    ("For a search of Juniper, choose the entry after the first.", "Juniper", 2),
    ("Search for Cobalt. Open the last of three matches.", "Cobalt", 3),
    ("I want item number two for Willow.", "Willow", 2),
    ("Take the first hit for Finch.", "Finch", 1),
    ("Use the middle of the three results for Otter.", "Otter", 2),
    ("Open result 1 of the search for Petal.", "Petal", 1),
    ("Pick the one below the middle match for Marble.", "Marble", 3),
)
FRESH = (
    ("After searching for Dahlia, open hit number 2.", "Dahlia", 2),
    ("Of the three matches for Aria, show whichever comes first.", "Aria", 1),
    ("The end of the results for Pine is what I want.", "Pine", 3),
    ("Go to the second-to-last result for Orchid.", "Orchid", 2),
    ("Look for Tangerine. Let me see the hit just above the center one.", "Tangerine", 1),
    ("Find Birch, then show the third entry.", "Birch", 3),
    ("For the word River, take the one in between the others.", "River", 2),
    ("I'd like the bottom hit when you look up Fir.", "Fir", 3),
    ("Search for Jade and choose the very first match.", "Jade", 1),
)
CHALLENGE = (
    ("I need the final entry from a query for April.", "April", 3),
    ("Search Mint and follow the penultimate link.", "Mint", 2),
    ("Please pick the earliest match for 42B.", "42B", 1),
    ("Run a query on Mosaic and choose the result in slot two.", "Mosaic", 2),
    ("Bring up number 3 for Violet.", "Violet", 3),
    ("Look up Delta then show me the leading result.", "Delta", 1),
    ("Return the central hit among the matches for Lion.", "Lion", 2),
    ("The first result of my search for Omega, please.", "Omega", 1),
    ("Find Nova and open the one below the second match.", "Nova", 3),
    ("Open the result in position II for Quartz.", "Quartz", 2),
    ("Search for elm and click the entry immediately before the second.", "elm", 1),
    ("Find Cicada. I'd like to see the third one down.", "Cicada", 3),
)


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def plan(task, router=None):
    """A fixed search skill. Infer its two arguments, never a script or an external target."""
    if router is None:
        match = re.fullmatch(r"Search for ([a-zA-Z]+), then open the (\w+) result\.", task)
        if match and (position := ordinal(match[2])) in (1, 2, 3):
            return match[1], position
        return None
    tokens = list(dict.fromkeys(re.findall("[A-Za-z0-9]+", task)))
    options = [f"{token}|{i}" for token in tokens for i in (1, 2, 3)]
    prompt = ("Extract the literal single search term and the 1-based result position from this request. "
              "The list has 3 entries, in order from top to bottom: 1, 2, 3. "
              "Distinguish the size of the list from the requested position. The center is position 2. "
              "Format target as term|number. "
              "Preserve spelling. Abstain if unclear. User request " + json.dumps(task))
    answer, _ = router.choose(prompt, [*options, "abstain"])
    if answer == "abstain":
        return None
    term, position = answer.split("|")
    # Use the same positional arithmetic as the live filter when an explicit
    # relative anchor is present. The fixture always checks for exactly three hits.
    expression = relative(re.sub(rf"\b{re.escape(term)}\b", "", task), embedded=True)
    index = resolve(expression, 3) if expression else int(position)
    return (term, index) if index else None


@contextmanager
def fixture(exe, mode):
    with helper_process(exe, "fixture", mode) as (app, read):
        require(read() == "ready", "fixture failed to start")

        def control(message):
            app.stdin.write((message + "\n").encode("ascii"))
            app.stdin.flush()
            reply = read()
            if message == "state":
                return reply
            require(reply == "ok", "fixture command rejected")
        yield app.pid, control


@contextmanager
def session(exe, pid, search=False, *, writable=True):
    with helper_process(exe, str(pid), "apply" if writable else "preview",
                        *(["search"] if search else [])) as bridge:
        yield FilterSession(*bridge, writable=writable)


def refuse(action, *reasons):
    try:
        action()
    except ProbeError as exc:
        if str(exc) not in reasons:
            raise
    else:
        raise RuntimeError("expected refusal")


def filter_suite(exe, production, safety, run, trials):
    with fixture(exe, "filter") as (pid, send):
        def check(edits=0, changes=0, text="", selected="Notes"):
            expected = f"state {edits} 0 0 {changes} |{text}|{selected}|No search yet|Nothing opened"
            require(send("state") == expected, "filter changed the wrong control")

        with session(production, pid, writable=False) as app:
            review = app.preview("Lake", 2)
            require(review.label == "Lake shore", "wrong preview")
            refuse(lambda: app.apply(review, input_boundary(), safety), "filter_stale")
            check()
        for trial in range(trials):
            send("reset")
            with session(production, pid) as app:
                start = time.perf_counter_ns()
                review = (app.relative_preview("Lake", relative("second from the end")) if trial % 2
                          else app.preview("Lake", 2))
                app.apply(review, input_boundary(), safety)
                duration = elapsed(start)
                check(1, 1, "Lake", "Lake shore")
                undo = app.undo()
                require(undo.label == "Notes", "wrong restore preview")
                app.apply(undo, input_boundary(), safety)
                check(2, 2)
                run.emit(dict(event="filter_lab", status="verified", filter_ms=duration))
        send("reset")
        with session(production, pid) as app:
            review = app.preview("Lake", 2)
            send("replace")
            refuse(lambda: app.apply(review, input_boundary(), safety), "filter_stale")
            check()
        for change in ("interrupt", "replace"):
            send("reset")
            stop = Event()
            with session(production, pid) as app:
                review = app.preview("Lake", 2)

                def mutate(step):
                    require(step == 1, "unexpected second step")
                    if change == "interrupt":
                        stop.set()
                    else:
                        send("replace")

                refuse(lambda: app.apply(review, input_boundary(), safety, stop=stop, progress=mutate),
                       "tabs_cancelled" if change == "interrupt" else "filter_stale")
                check(1, 0, "Lake", "")
        send("reset")
        with session(production, pid) as app:
            review = app.preview("Lake", 2)
            app.apply(review, input_boundary(), safety)
            send("replace")
            refuse(app.undo, "filter_stale")
            require(send("state").startswith("state 1 0 0 1 |Lake|"), "unexpected undo")
        for change, reason in (("duplicate", "filter_ambiguous"), ("occupied", "filter_occupied"),
                               ("protected", "filter_protected")):
            send("reset")
            send(change)
            before = send("state")
            with session(production, pid) as app:
                refuse(lambda: app.preview("Lake", 2), reason)
            require(send("state") == before, "refused preview changed the fixture")


def check_search(exe, pid, send, safety):
    for change, after in (("interrupt", 1), ("interrupt", 2), ("stale", 2)):
        send("reset")
        with session(exe, pid, True) as app:
            review = app.preview("Jev", 2)
            stop = Event()

            def mutate(step):
                if step == after:
                    if change == "interrupt":
                        stop.set()
                    else:
                        send(change)

            refuse(lambda: app._run(review, input_boundary(), safety, 3, stop, mutate),
                   "tabs_cancelled" if change == "interrupt" else "filter_stale")
            require(send("state").startswith(f"state 1 {after - 1} 0 0 |Jev|"), "extra fixture action")


def search_trial(exe, pid, send, case, router, safety, run, variant):
    task, expected, number = case
    send("reset")
    require(send("state") == "state 0 0 0 0 |||No search yet|Nothing opened", "dirty initial state")
    with session(exe, pid, True) as app:
        boundary = input_boundary()
        start = time.perf_counter_ns()
        decision = plan(task, router)
        decision_ms = elapsed(start)
        if decision:
            review = app.preview(*decision)
            # The private target is fixed. Let even wrong model arguments run against it.
            app._run(review, boundary, safety, 3, None, None)
        duration = elapsed(start)
        correct = (send("state") == f"state 1 1 1 0 |{expected}||Results for {expected}|"
                                    f"Opened {expected} result {number}")
        run.emit(dict(event="search_variant" if variant else "search_lab",
                      status="verified" if correct else "wrong", search_ms=duration,
                      plan_ms=decision_ms, ai=router is not None, abstained=decision is None,
                      term_ok=decision is not None and decision[0] == expected,
                      position_ok=decision is not None and decision[1] == number))
        return correct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--ai", action="store_true")
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument("--variants", action="store_true")
    suite.add_argument("--fresh", action="store_true")
    suite.add_argument("--challenge", action="store_true")
    parser.add_argument("--paced", action="store_true", help="retain configured inter-step pauses")
    args = parser.parse_args()
    variety = CHALLENGE if args.challenge else FRESH if args.fresh else VARIANTS if args.variants else None
    varied = variety is not None
    if not branch().startswith("lab/") or not 1 <= args.trials <= 100 or (varied and not args.ai):
        raise SystemExit("Use a lab/* branch, 1 to 100 trials and --ai for varied requests.")
    config = load_config(Path("config.yaml"))
    safety = config["safety"].copy()
    if not args.paced:
        safety["step_pause_ms"] = 0
    run, status = Run(), "failed"
    try:
        with ExitStack() as stack:
            exe = stack.enter_context(compiled_helper(run, "SearchFixture"))
            production = stack.enter_context(compiled_helper(run, "FilterBridge"))
            filter_suite(exe, production, safety, run, args.trials)
            print("Production filter, restore and refusals verified.", flush=True)
            pid, send = stack.enter_context(fixture(exe, "search"))
            check_search(exe, pid, send, safety)
            print("Search interruptions and stale result verified.", flush=True)
            router = None
            if args.ai:
                client = stack.enter_context(panel_client(config["ollama"]))
                router = stack.enter_context(router_session(
                    client, config, run.directory.parent, run.emit, BargeIn(safety["double_esc_ms"])))
            cases = variety or [TASK] * args.trials
            score = sum(search_trial(exe, pid, send, case, router, safety, run, varied)
                        for case in cases)
        status = "complete" if score == len(cases) else "degraded"
        print(f"{score}/{len(cases)} searches verified.")
    finally:
        run.emit(dict(event="summary", status=status, pause_ms=safety["step_pause_ms"],
                      fresh=args.fresh, challenge=args.challenge))
        run.finish(False)
        print(run.directory, status, timings(run.events))
    return int(status != "complete")


if __name__ == "__main__":
    raise SystemExit(main())
