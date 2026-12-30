"""Read-only checks on a synthetic offscreen Windows mixer. No audio or user applications."""
import json
import os
import time

from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.finder import WindowsFinder, locate
from skyfall.router import elapsed
from skyfall.session import guidance
from skyfall.windows import compiled_helper, helper_process

# Expected zero-based slots in the offscreen ControlFixture audio grid.
POSITIVE = (
    ("fav plu button", 0), ("AS button", 1), ("where do I change audio preferences", 1),
    ("play the audio backwards", 2), ("listen to the mix before I export", 3),
    ("audition my mix before rendering", 4), ("freeze this track", 5),
    ("where can I configure my video preferences", 6), ("adjust playback preferences", 7),
    ("nor aud button", 8), ("tra vol button", 9), ("TV button", 9),
    ("snap to the beat", 18), ("snap to the grid", 19),
)
NEGATIVE = (
    ("MV button", "ambiguous"), ("mas vo button", "missing"), ("mas vol checkbox", "missing"),
    ("audio preferences checkbox", "missing"), ("AS menu", "missing"), ('"AS" button', "missing"),
    ("AS", "missing"), ("as button", "missing"), ("pas set button", "missing"),
    ("midi preferences", "missing"), ("play the video backwards", "missing"),
    ("freeze this track then export", "missing"), ("listen to the mix before I save", "missing"),
    ("snap to the beat button", "missing"), ("fav plu checkbox", "missing"),
    ("preview my mix before exporting online", "missing"),
)


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    run = Run()
    times = []
    with (compiled_helper(run, "ControlFixture") as program,
          compiled_helper(run, "ControlBridge", offscreen_controls=True) as helper,
          helper_process(program, "audio") as (fixture, reply)):
        check(reply() == "ready", "fixture startup")

        def send(command):
            fixture.stdin.write((command+"\n").encode("ascii"))
            fixture.stdin.flush()
            return reply()

        with helper_process(helper, str(fixture.pid), "0") as (child, read):
            check(read() == "ready", "bridge startup")
            bridge = WindowsFinder(child, read)
            for text, slot in POSITIVE:
                start = time.perf_counter_ns()
                tool, phrase = guidance("Circle " + text)
                hit = locate(bridge, phrase, tool)
                times.append(elapsed(start))
                check(hit.get("partial") and hit["result"] == "hidden", "missing "+text)
                check(send(f"mute {slot}") == "ok", "disable")
                try:
                    check(locate(bridge, phrase, tool)["result"] == "missing", "wrong identity "+text)
                finally:
                    check(send("unmute") == "ok", "restore")
                check(locate(bridge, phrase, tool) == hit, "identity changed")
            for text, expected in NEGATIVE:
                check(locate(bridge, text, "ring")["result"] == expected, "unexpected match "+text)
        check(send("count") == "0", "fixture activation")
    run.finish(False)
    print(json.dumps(dict(verified_ms=times, declined=len(NEGATIVE), activations=0)))


if __name__ == "__main__":
    main()
