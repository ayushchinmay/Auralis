"""Paced local speech to browser hints. Windows lab only, no input device."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time

from benchmarks.browser_guide_lab import bounds, lab, trial
from benchmarks.installed_menu_lab import install
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.app_guide import lookup, question
from skyfall.audit import branch
from skyfall.endpoint import level
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


TASKS = (("back", "Back", "Alt+Left"), ("forward", "Forward", "Alt+Right"), ("refresh", "Reload", "Ctrl+R"))


def elapsed(start):
    return round((time.perf_counter_ns()-start)/1e6, 3)


def measure(desk, run, work, app, compact, locations, unchanged, *, address_voice=False):
    check(unchanged(), "browser changed")
    targets = []
    tasks = (("address bar", "Address bar", "Alt+D"),) if address_voice else TASKS
    for code in ((5,) if address_voice else (2, 3, 4)):
        points = [row[1:] for row in locations if row[0] == code]
        check(len(points) == int(not compact), "unexpected navigation buttons")
        if points:
            targets.extend(points)
    rows, interrupted = [], []
    profile = {"Chrome": "Google Chrome", "Edge": "Microsoft Edge"}[app]
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for speaker in (("David",) if compact else ("David", "Zira")):
            for index, (word, command, keys) in enumerate(tasks):
                label = word if address_voice else word + " button"
                audio = synthesize(sample, f"where is the {label} in {app.lower()}", speaker)
                for silence in ((520, 320) if (index + (speaker == "Zira")) % 2 == 0 else (320, 520)):
                    loud = []
                    def stream():
                        for frame in chunks(audio, True):
                            if level(frame) >= 110:
                                loud.append(time.perf_counter_ns())
                            yield frame

                    check(unchanged(), "browser changed")
                    start = time.perf_counter_ns()
                    draft = transcribe(engine, lambda: nullcontext(stream()), False,
                                       dict(DEFAULTS, silence_ms=silence), Event(), ask=True)
                    check(loud and draft.streaming, "no streaming audio")
                    ready = elapsed(loud[-1])
                    topic = question(draft.text) if draft.text else None
                    match = lookup(None, topic) if topic else None
                    row = dict(speaker=speaker, command=command, silence_ms=silence,
                               audio_ms=draft.audio_ms, draft_ms=ready, finish_ms=draft.finish_ms)
                    rows.append(row)
                    if not match or (match[0].title, match[1]) != (profile, command):
                        row["status"] = "wrong" if draft.text else "declined"
                        continue
                    # The lab reviews the exact recognized draft. No rewriting
                    # and no confirmation or execution of any proposed action.
                    review = work.preview(draft.text, False, stop=Event())
                    check(keys in review.detail and not work.ticket and not work.pending
                          and not work.session.router and unchanged(), "unexpected review")
                    backend = work.session.backend
                    if compact:
                        check(review.outcome == "preview" and review.kind == "reference"
                              and not bounds(desk, backend.process.pid), "unexpected overlay")
                        row["status"] = "text"
                    else:
                        check(review.outcome == "scheduled", "no hint")
                        until = time.monotonic()+2
                        while not backend.showing():
                            check(time.monotonic() < until, "drawing timeout")
                            time.sleep(.005)
                        layer, = bounds(desk, backend.process.pid)
                        row.update(status="hint", layer=layer)
                    row.update(response_ms=elapsed(loud[-1]), total_ms=elapsed(start))
                    clear = time.perf_counter_ns()
                    work.discard()
                    while bounds(desk, backend.process.pid):
                        check(elapsed(clear) < 500, "late dismissal")
                        time.sleep(.002)
                    row["clear_ms"] = elapsed(clear)
                    check(unchanged(), "unexpected input")
    if not compact:
        for delay in (30, 80, 140):
            review = work.preview("Where is the address bar?" if address_voice else "Where is refresh?", False)
            backend = work.session.backend
            check(review.outcome == "scheduled" and not work.ticket, "unexpected action")
            until = time.monotonic()+1
            while not bounds(desk, backend.process.pid):
                check(time.monotonic() < until, "no animation")
                time.sleep(.002)
            time.sleep(delay/1000)
            check(not backend.showing() and bounds(desk, backend.process.pid), "animation already ended")
            start = time.perf_counter_ns()
            work.discard()
            while bounds(desk, backend.process.pid):
                check(elapsed(start) < 500, "animation survived discard")
                time.sleep(.002)
            interrupted.append([delay, elapsed(start)])
            time.sleep(.32)
            check(not backend.showing() and not bounds(desk, backend.process.pid) and unchanged(),
                  "discarded hint reappeared")
    return dict(app=app, compact=compact, targets=targets, rows=rows, interrupted=interrupted)


def main():
    from benchmarks.compare_spoken_browser import score
    check(sys.platform == "win32" and branch().startswith("lab/") and sys.argv[1:] in ([], ["--previous"]),
          "Windows lab only")
    lab.api()
    version = "0.82.3" if "--previous" in sys.argv else "0.82.4"
    trials = []
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        installed = install(Path(tmp)/"private", version)
        for app, compact in (("Chrome", False), ("Edge", False), ("Chrome", True)):
            result = trial(app, installed, compact, spoken=True)
            trials.append(dict(installer_sha256=installed[1], **result))
            print(json.dumps(trials[-1]), flush=True)
    print(json.dumps(score(trials, version)), file=sys.stderr)


if __name__ == "__main__":
    main()
