"""Synthetic offline speech and reviewed menu hints on the lab's inactive Windows desktop."""
from contextlib import nullcontext
from threading import Event

from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.finder import menu_request
from skyfall.voice import DEFAULTS, transcribe, vocabulary
from skyfall.windows import compiled_helper


CASES = (
    ("where is the mixer in the view menu", "View → Mixer", "F9"),
    ("where is reset in the view menu", "View → Reset", ""),
    ("where is reset in the tools menu", "Tools → Reset", ""),
    ("where is the channel rack in the view menu", "View → Channel rack", "F6"),
    ("where are the audio settings in the options menu", "Options → Audio settings", ""),
    ("where is the zoom in in the zoom submenu of view", "View → Zoom → Zoom In", "Ctrl+I"),
    ("where is the wave file in the export submenu of file", "File → Export → Wave file", "Ctrl+F4"),
)
REFUSE = ("where is password in the tools menu", "click reset in the view menu", "send the email",
          "where is the wave file in the export submenu of tools",
          "where is the mixer in the file menu", "where is the channel rack in the edit menu",
          "where is the zoom out in the zoom submenu of project",
          "where is the wave file in the panels submenu of file")


def measure(run, work, find, cleared):
    check(not work.writable, "unexpected write access")
    rows = []
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for speaker in ("David", "Zira"):
            for index, (words, path, key) in enumerate((*CASES, *((s, None, None) for s in REFUSE))):
                pcm = synthesize(sample, words, speaker)
                draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False,
                                   DEFAULTS, Event(), ask=True)
                check(not work.pending and not work.session.pending and not work.session.guiding,
                      "action before review")
                ms = None
                if draft.text is None:
                    status = "declined" if path is None else "miss"
                elif path is None or not menu_request(draft.text):
                    status = "wrong"
                else:
                    leaf, parents = menu_request(draft.text)
                    if " → ".join((*parents, leaf)) != path:
                        status = "wrong"
                    else:
                        # Only independently checked read-only draft text may reach the fixture.
                        ms = find(draft.text, key, path)
                        work.discard()
                        cleared()
                        status = "verified"
                rows.append([speaker, index, status, ms])
    return dict(entries=len(vocabulary(False, ask=True)), speech=rows)
