"""Private Windows speech-to-overlay lab. No microphone, document or keyboard input."""
from contextlib import nullcontext
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter, sleep

from benchmarks.installed_menu_lab import install
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.app_guide import lookup, question
from skyfall.audit import branch
from skyfall.endpoint import level
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper

# Independent of the application's vocabulary and guide tables.
CASES = {
    "pcb": (
        ("where is the board viewer in key cad", "3D Viewer", "View → 3D Viewer", "Alt+3"),
        ("where is the search panel in key cad", "Search panel", "View → Panels → Search", "Ctrl+G"),
        ("where is the ruler in key cad", "Measure Tool", "Inspect → Measure Tool", "Ctrl+Shift+M"),
    ),
    "schematic": (
        ("where is the sheet tree in key cad schematic", "Hierarchy Navigator",
         "View → Panels → Hierarchy Navigator", "Ctrl+H"),
        ("where is the wire tool in key cad schematic", "Wire tool", "Place → Draw Wires", "W"),
        ("where is the simulator in key cad schematic", "Simulator", "Inspect → Simulator", ""),
    ),
}
ORDER = (("pcb", "standard"), ("schematic", "instant"), ("schematic", "standard"), ("pcb", "instant"))


def measure(run, session, work, schematic, verify, layers):
    app = "KiCad Schematic Editor" if schematic else "KiCad PCB Editor"
    cases = CASES["schematic" if schematic else "pcb"]
    rows = []
    check(not work.writable and DEFAULTS["silence_ms"] == 520, "unexpected session")
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for speaker in ("David", "Zira"):
            for index, (utterance, command, path, binding) in enumerate(cases):
                verify(path, binding)
                audio = synthesize(sample, utterance, speaker)
                last = max(i for i, frame in enumerate(chunks(audio, False), 1) if level(frame) > 327.68)
                times = []

                def paced():
                    for frame in chunks(audio, True):
                        times.append(perf_counter())
                        yield frame

                start = perf_counter()
                draft = transcribe(engine, lambda: nullcontext(paced()), False, DEFAULTS, Event(), ask=True)
                returned = perf_counter()
                check(draft.streaming and draft.text and len(times) >= last and draft.audio_ms == 20*len(times),
                      "incomplete speech " + speaker + str(index))
                topic = question(draft.text)
                match = lookup(None, topic) if topic else None
                check(match and (match[0].title, match[1]) == (app, command), "unexpected speech draft")
                check(not work.pending and not work.ticket and not session.pending and not session.guiding,
                      "action before review")
                # The lab reviews only this exact read-only question. No action approval.
                review = perf_counter()
                answer = work.preview(draft.text, False)
                scheduled = perf_counter()
                expected = path + ("  ·  "+binding if binding else "")
                check(answer.title == "Menu path" and answer.detail.splitlines()[0] == expected
                      and answer.outcome == "scheduled" and not answer.inferred, "wrong route")
                while not session.backend.showing():
                    check(perf_counter()-review < 4, "drawing timeout")
                    sleep(.003)
                check(len(layers()) == 1, "expected one native layer")
                drawn = perf_counter()
                verify(path, binding)
                check(not session.pending and not session.router and not work.pending and not work.ticket
                      and not session.fallback_request, "unexpected dispatch")
                work.discard()
                while layers():
                    check(perf_counter()-drawn < 1, "hint persisted")
                    sleep(.002)
                marks = (times[0], times[last-1], times[-1], returned, review, scheduled, drawn, perf_counter())
                rows.append(dict(speaker=speaker, case=index, frames=len(times), last=last,
                                 ms=[round(1000*(t-start), 3) for t in marks]))
    return rows


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    check(sys.argv[1:] in ([], ["--prepared"]), "unexpected arguments")
    prepared = sys.argv[1:] == ["--prepared"]
    from benchmarks import kicad_lab
    kicad_lab.lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
        package = install(Path(directory)/"voice", "0.75.0" if prepared else "0.74.1")
        for editor, motion in ORDER:
            report = kicad_lab.trial(False, package, spoken=motion, schematic=editor=="schematic")
            check(report["prepared"] is prepared, "incorrect helper startup")
            print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
