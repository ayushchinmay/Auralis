"""Synthetic audio only. Run the Windows preview's actual endpoint and CPU decoder."""
from pathlib import Path
from threading import Event
from benchmarks.voice_lab import synthesize, chunks
from skyfall.audit import Run, branch
from skyfall.windows import compiled_helper
from skyfall.endpoint import Endpoint
from skyfall.parakeet_cpu import command, recognizer


def main():
    assert branch().startswith("lab/")
    with compiled_helper(Run(), "SpeechSample") as sample, recognizer(Path("artifacts/runs/parakeet-cpu"), Event()) as decode:
        for speaker in ("Zira", "David"):
            for phrase in ("hey cursor open paint", "hey cursor open chrome", "hey cursor open notepad",
                           "hey cursor open settings", "open paint"):
                endpoint = Endpoint(silence_ms=760)
                pcm = bytearray()
                for frame in chunks(synthesize(sample, phrase, speaker), False):
                    pcm.extend(frame)
                    if endpoint.feed(frame):
                        break
                assert endpoint.state == "end"
                result = decode(pcm)
                expected = phrase.removeprefix("hey cursor ") if phrase.startswith("hey cursor ") else None
                actual = command(result)
                assert (actual.lower() if actual else actual) == expected, (speaker, phrase, result)
                print(speaker, phrase, result, actual, flush=True)


if __name__ == "__main__":
    main()
