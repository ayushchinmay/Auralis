"""Windows offline speech through the real streaming recognizer, without microphone access."""

import argparse
from contextlib import nullcontext
from pathlib import Path
import subprocess
from threading import Event
from unittest.mock import patch
import time

from skyfall.annotations import TaskBadge
from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.endpoint import level
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.voice import DEFAULTS, listen, microphone, transcribe
from skyfall.windows import compiled_helper


CASES = (
    ("next tab", False, "next tab"),
    ("circle tab three", False, "circle tab 3"),
    ("previous tab", False, "previous tab"),
    ("underline the last tab", False, "underline last tab"),
    ("tab four", False, "tab 4"),
    ("draw an arrow to tab two", False, "draw an arrow to tab 2"),
    ("point to print", True, "point to print"),
    ("circle settings", True, "circle settings"),
    ("show me the save button", True, "point to the save button"),
    ("underline copy", True, "underline copy"),
    ("apply", False, None),
    ("send the email", True, None),
    ("erase the file", False, None),
    ("please turn up the music", True, None),
)


def synthesize(exe, phrase, speaker):
    result = subprocess.run([exe, phrase, speaker], stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
    # Leave 1 s of the 7 s endpoint budget for lead-in and trailing silence.
    if result.returncode or not 3200 < len(result.stdout) <= 6*32000:
        raise RuntimeError("offline voice unavailable")
    return bytes(6400) + result.stdout + bytes(48000)


def chunks(audio, paced):
    start = time.perf_counter()
    for offset in range(0, len(audio) - 639, 640):
        if paced:
            time.sleep(max(0, start + (offset + 640)/32000 - time.perf_counter()))
        yield audio[offset:offset+640]


def test_cancel(engine, settings):
    stop = Event()

    def interrupt():
        for _ in range(5):
            yield bytes(640)
        stop.set()
        yield bytes(640)
        raise RuntimeError("read beyond interruption")

    try:
        transcribe(engine, lambda: nullcontext(interrupt()), False, settings, stop)
    except ProbeError as error:
        if str(error) == "voice_cancelled":
            return
        raise
    raise RuntimeError("interruption ignored")


def test_badge_modes(run):
    # Exercise the shipping argument parser with an explicit denial and no valid focus.
    with compiled_helper(run, "VoiceInput") as device:
        for mode, expected in (("meter", 3), ("still", 3), ("folder-meter", 3),
                               ("folder-still", 3), ("folder", 2), ("in Documents", 2)):
            result = subprocess.run([device, "1", "1", mode], input=b"deny\n", capture_output=True,
                                    timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode != expected or result.stdout:
                raise RuntimeError("unexpected voice prompt or grant")
    print("Verified fixed cursor modes and refusal without consent.", flush=True)


def test_buffers(run, engine, settings):
    # The test binary does not import WinMM. Check before granting even a mock turn.
    with compiled_helper(run, "VoiceFixture") as fixture:
        binary = Path(fixture).read_bytes().lower()
        if b"winmm" in binary or b"user32" in binary:
            raise RuntimeError("real device import in lab build")
        refused = subprocess.run([fixture, "1", "1"], input=b"deny\n", capture_output=True, timeout=5,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        if refused.returncode != 3 or refused.stdout:
            raise RuntimeError("capture without consent")
        stop, events = Event(), []
        with microphone(fixture, 2, stop, events.append) as frames:
            count = sum(1 for frame in frames if len(frame) == 640)
        if not 1 <= count <= 6:
            raise RuntimeError("simulated focus loss ignored")
        # Exercise the production handoff with a synthetic device and real
        # streaming recognizer. Never open an overlay on the user's desktop.
        badge = TaskBadge(run)
        programs = {"VoiceInput": fixture, "SpeechBridge": engine}
        with (patch("skyfall.voice.compiled_helper", side_effect=lambda _, name: nullcontext(programs[name])),
              patch.object(badge, "_start"), patch.object(badge, "_queue", wraps=badge._queue) as queued):
            draft = listen(run, {"voice": settings}, approved=True, focus=1, finder=False, stop=stop,
                           update=events.append, progress=badge, origin=(17, 1))
            queued.assert_called_once_with("task 17 1 1 recognizing 1", delay=.08)
            if badge.pending is not None:
                raise RuntimeError("stale recognition badge")
        if (draft.text != "circle tab 3" or not draft.streaming or
                events != ["listening", "processing"]*2):
            raise RuntimeError("capture to draft failed")
        print("Simulated device, focus stop and streaming draft verified.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paced", action="store_true", help="stream in real time and check live speech detection")
    parser.add_argument("--speaker", choices=("David", "Zira", "both"), default="both")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab/* branch.")
    config = load_config(Path("config.yaml"))
    settings = config.get("voice", DEFAULTS)
    speakers = ("David", "Zira") if args.speaker == "both" else (args.speaker,)
    run, status = Run(), "failed"
    session = Session(config, run)
    try:
        test_badge_modes(run)
        with compiled_helper(run, "SpeechSample") as synth, compiled_helper(run, "SpeechBridge") as engine:
            test_cancel(engine, settings)
            if "Zira" in speakers:
                test_buffers(run, engine, settings)
            correct = detections = 0
            for speaker in speakers:
                for index, (spoken, finding, expected) in enumerate(CASES, 1):
                    data = synthesize(synth, spoken, speaker)
                    voice_end = max(i * 20 for i, frame in enumerate(chunks(data, False), 1)
                                    if level(frame) > 327.68)
                    source = lambda: nullcontext(chunks(data, args.paced))
                    start = time.perf_counter()
                    draft = transcribe(engine, source, finding, settings, Event())
                    total = round((time.perf_counter()-start)*1000, 3)
                    if session.pending is not None or session.backend.read().active != 1:
                        raise RuntimeError("voice must never arm or dispatch")
                    good = (draft.text == expected and draft.outcome == ("draft" if expected else "abstain")
                            and draft.audio_ms >= voice_end)
                    correct += good
                    detections += draft.streaming and expected is not None
                    print(speaker, index, draft.outcome, "ok" if good else "wrong",
                          draft.audio_ms - voice_end, draft.finish_ms, draft.streaming, flush=True)
                    run.emit(dict(event="voice_lab", status="verified" if good else "wrong",
                                  case=index, speaker=speaker, positive=expected is not None,
                                  abstained=draft.text is None, paced=args.paced, streaming=draft.streaming,
                                  after_speech_ms=draft.audio_ms - voice_end, finish_ms=draft.finish_ms,
                                  turn_ms=total))
        count = len(speakers)*len(CASES)
        print(f"{correct}/{count} correct, {detections} positive detections before stream closure")
        status = "complete" if correct == count and (not args.paced or detections > 0) else "degraded"
    finally:
        session.close()
        run.emit(dict(event="summary", status=status))
        run.finish(False)
        print(run.directory, status, timings(run.events))
    return int(status != "complete")


if __name__ == "__main__":
    raise SystemExit(main())
