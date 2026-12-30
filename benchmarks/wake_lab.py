"""Exercise the local wake grammar using only synthesized speech and a memory stream."""
from pathlib import Path
import subprocess

from benchmarks.voice_lab import synthesize
from skyfall.audit import Run, branch
from skyfall.windows import compiled_helper


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab branch.")
    run = Run()
    cases = [("hey cursor", "hey cursor"), ("hello studio", "hello studio"),
             ("hey cursor", "next tab"), ("hey cursor", "send the email"),
             ("hey cursor", "hey computer"), ("hello studio", "hey cursor"),
             ("hey cursor", "open the preferences"), ("hey cursor", "")]
    misses = []
    with (compiled_helper(run, "WakeBridge") as production,
          compiled_helper(run, "WakeSample") as probe,
          compiled_helper(run, "SpeechSample") as sample):
        if (b"SetInputToDefaultAudioDevice" in Path(probe).read_bytes()
                or b"SetInputToDefaultAudioDevice" not in Path(production).read_bytes()):
            raise RuntimeError("Unexpected audio source")
        for speaker in ("David", "Zira"):
            for i, (phrase, spoken) in enumerate(cases, 1):
                audio = synthesize(sample, spoken, speaker) if spoken else bytes(32000)
                out = subprocess.run([probe, phrase], input=audio, capture_output=True, timeout=10,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
                expected = [b"armed", b"awake" if spoken == phrase else b"expired"]
                if out.returncode or out.stdout.splitlines() != expected:
                    misses.append((speaker, i, out.returncode, out.stdout[:32]))
    print("Synthetic cases", 2*len(cases), "misses", misses, flush=True)
    if misses:
        raise RuntimeError("Wake grammar mismatch")
    run.finish(False)


if __name__ == "__main__":
    main()
