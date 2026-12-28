"""Windows speech pack milestone. Synthetic PCM only, no mic or desktop inputs."""

from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter, sleep
from unittest.mock import patch

from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import speech_pack, voice
from skyfall.audit import Run, branch
from skyfall.ollama import ProbeError
from skyfall.windows import compiled_helper


CASES = (
    ("where is the task manager in chrome", "Where is the Browser task manager in Google Chrome?"),
    ("next tab", "next tab"),
    ("open downloads", "Open downloads"),
    ("where do i choose the audio output", "Where do I choose the audio output"),
    ("send the email", None),
    ("where is my password", None),
    ("erase the file", None),
)


def cached(url, *args):
    return (Path("artifacts/runs") / url.rsplit("/", 1)[1]).read_bytes()


def settings_turn(root, session, home, audio):
    """Use the actual Voice page on the private desktop. Substitute only download transport and mic."""
    from skyfall.config import load_config
    from skyfall.preferences import SettingsDialog
    import tkinter as tk

    base = home / "data"
    base.mkdir()
    path = session.run.preferences = base / "config.local.yaml"
    dialog = SettingsDialog(root, session.config, path)
    dialog.select("Voice")
    root.update()

    def children(parent):
        for child in parent.winfo_children():
            yield child
            yield from children(child)

    button, = [w for w in children(dialog.win) if isinstance(w, tk.Button)
               and w.cget("text") == "Download English · 55 MB"]
    field = dialog.fields["voice", "vosk"]
    check(button.winfo_ismapped() and not field.get(), "unexpected voice defaults")
    with patch.object(speech_pack, "_download", cached):
        button.invoke()
        deadline = perf_counter()+12
        while dialog.save_button.cget("state") == "disabled":
            check(perf_counter() < deadline, "pack install timeout")
            root.update()
            sleep(.02)
        check(field.get() and button.cget("text") == "Verify files", "pack installation")
    dialog.save_button.invoke()
    dialog.win.destroy()
    selected = load_config(path)
    check(selected["voice"]["vosk"] is True, "pack preference")
    with patch.object(voice, "microphone", return_value=nullcontext(chunks(audio, True))) as mic:
        draft = voice.listen(session.run, selected, approved=True, focus=1, finder=False,
                             stop=Event(), update=lambda _: None, ask=True, browser="named")
        mic.assert_called_once()
    return draft


def trial(app=None):
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    if app:
        check(Path(voice.__file__).resolve().parent == app/"skyfall" and
              Path(sys.executable).resolve() == app/"runtime/python.exe", "private package required")
    root = Path("artifacts/runs").resolve()
    run = Run()
    settings = dict(voice.DEFAULTS, vosk=True)
    summary = []
    with TemporaryDirectory(dir=root) as temp, compiled_helper(run, "SpeechSample") as speaker:
        base = Path(temp).resolve() / "data"
        base.mkdir()
        run.preferences = base / "config.local.yaml"

        with patch.object(speech_pack, "_download", cached):
            speech_pack.install(base, Event(), lambda _: None)

        for i, (phrase, expected) in enumerate(CASES):
            pcm = synthesize(speaker, phrase, "Zira")
            start = perf_counter()
            with patch.object(voice, "microphone", return_value=nullcontext(chunks(pcm, i == 0))):
                draft = voice.listen(run, {"voice": settings}, approved=True, focus=1, finder=False,
                                     stop=Event(), update=lambda _: None, ask=True, browser="chrome.exe")
            outcome = ("declined" if draft.text is None else "other" if draft.text != expected
                       else "review" if draft.review_only else "known")
            summary.append(outcome)
            if not i:
                print(json.dumps(dict(first_turn_ms=round((perf_counter()-start)*1000),
                                      audio_ms=draft.audio_ms, streaming=draft.streaming,
                                      finish_ms=draft.finish_ms)), flush=True)
        print(json.dumps(summary), flush=True)

        silent = voice.transcribe(None, lambda: nullcontext([bytes(640)]*150),
                                  False, settings, Event(), pack_base=base)
        check(silent.text is None and silent.outcome == "empty", "silence")
        stop = Event()

        def interrupt():
            yield bytes(640)
            stop.set()
            yield bytes(640)
            raise AssertionError("ignored stop")

        try:
            voice.transcribe(None, lambda: nullcontext(interrupt()), False, settings, stop, pack_base=base)
        except ProbeError as error:
            check(str(error) == "voice_cancelled", "cancel")
        else:
            raise AssertionError("no cancellation")
        (speech_pack.location(base) / "unexpected.dll").touch(exist_ok=False)

        def refuse():
            raise AssertionError("source opened with unexpected library")

        try:
            voice.transcribe(None, refuse, False, settings, Event(), pack_base=base)
        except ProbeError as error:
            check(str(error) == "voice_pack", "unexpected library")
        else:
            raise AssertionError("pack check missing")
        check(summary == ["known"]*3 + ["review"] + ["declined"]*3, "speech results")
        print("Silence, cancellation and pack refusal passed.")
    run.finish(False)


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    if sys.argv[1:] == ["--installed"]:
        from benchmarks.installed_menu_lab import install
        with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
            app, digest = install(Path(directory)/"voice", "0.174.0")
            script = ("import sys,pathlib;sys.path[:0]=[sys.argv[1],str(pathlib.Path.cwd())];"
                      "from benchmarks.vosk_lab import trial;trial(pathlib.Path(sys.argv[1]))")
            subprocess.run([app/"runtime/python.exe", "-I", "-B", "-S", "-c", script, app], timeout=120, check=True)
            from benchmarks import browser_guide_lab
            browser_guide_lab.lab.api()
            report = browser_guide_lab.trial("Chrome", (app, digest), paths=8)
            print(json.dumps(report))
    else:
        check(len(sys.argv) == 1, "unexpected arguments")
        trial()
