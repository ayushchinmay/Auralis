"""Exercise the English VS Code guide through synthetic speech, never a microphone."""
from contextlib import nullcontext
import json
import os
from threading import Event

from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.app_guide import CODE_MENUS, lookup, question
from skyfall.audit import Run, branch
from skyfall.voice import DEFAULTS, spoken_guide, transcribe
from skyfall.windows import compiled_helper


REFUSE = ("open the terminal", "approve changes", "where is the password in visual studio code",
          "where is the minimap in excel", "where is zen mode in paint")


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    run = Run()
    phrases = [spoken_guide("Visual Studio Code", title) for title, *_ in CODE_MENUS]
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for speaker in ("David", "Zira"):
            rows = []
            for index, words in enumerate([*phrases, *REFUSE]):
                pcm = synthesize(sample, words, speaker)
                draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False,
                                   DEFAULTS, Event(), ask=True)
                topic = question(draft.text)
                item = lookup(None, topic) if topic else None
                if index >= len(phrases):
                    status = "declined" if draft.text is None else "wrong"
                elif item and item[0].title == "Visual Studio Code" and item[1] == CODE_MENUS[index][0]:
                    status = "verified"
                else:
                    status = "miss" if draft.text is None else "wrong"
                rows.append(status)
            print(json.dumps(dict(speaker=speaker, results=rows)), flush=True)
    run.finish(False)


if __name__ == "__main__":
    main()
