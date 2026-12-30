"""Check the real offline command index against synthetic speech. Never request microphone input."""
from contextlib import nullcontext
import os
import subprocess
from threading import Event

from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.audit import Run, branch
from skyfall.voice import DEFAULTS, grammar_frame, transcribe, vocabulary
from skyfall.windows import compiled_helper


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    long_names = tuple("a"*31+c for c in "abcdefghijkl")
    grammar_frame(vocabulary(False, ask=True, browser="named", routine_names=long_names))
    names = ("Morning setup", "Sound setup") + tuple("a"*13+c for c in "abcdefghij")
    words = vocabulary(False, ask=True, browser="named", routine_names=names)
    payload = grammar_frame(words)[4:]
    check(len(words) > 2500 and payload.count(b"|") < 2500 and b"," in payload, "catalog not exercising compression")
    run = Run()
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        for malformed in (b"$mixer|?mixer", b"%effects|@effects", b"$"+b"x"*70, b"\xffmixer|!open",
                          b"=a otherwise b,,c|!open", b"=a otherwise b,c,d,e|!open", b"=a,b|!open",
                          b"|".join(b"$"+str(i).translate(str.maketrans("0123456789","abcdefghij")).encode()
                                    for i in range(2049))):
            result = subprocess.run([engine], input=len(malformed).to_bytes(4, "little")+malformed,
                                    capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
            check(result.returncode == 2 and not result.stdout, "accepted invalid grammar")
        examples = ("where is the task manager in chrome", "where is task manager in chrome",
                    "where can i fix subtitle delay in v l c", "where can i freeze the top row in excel",
                    "where can i change page orientation in word", "open video effects in v l c",
                    "where can i change the editor font size in vs code",
                    "open fancy zones settings in power toys", "open keyboard manager settings in power toys",
                    "if free ram exceeds eight gigabytes run morning setup otherwise sound setup",
                    "where is my password in chrome")
        for speaker in ("Zira", "David"):
            for i, spoken in enumerate(examples):
                audio = synthesize(sample, spoken, speaker)
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="named", routine_names=names)
                expected = None if i == len(examples)-1 else words[spoken]
                check(draft.text == expected, f"{speaker} case {i} returned {draft.text!r}")
            print(speaker, len(examples), "verified", flush=True)
    run.finish(False)
    print(len(words), "phrases", payload.count(b"|")+1, "entries", len(payload), "bytes")


if __name__ == "__main__":
    main()
