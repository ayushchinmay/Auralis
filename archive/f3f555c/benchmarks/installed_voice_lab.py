"""Time Windows offline voice readiness and exercise Ask with private PCM pipes."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

from benchmarks.installed_menu_lab import install
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize, test_cancel
from skyfall.audit import Run, branch
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


# The expected app and command are independent of the grammar generator.
GUIDES = (
    ("where is the preview pane in file explorer", "File Explorer", "Preview pane"),
    ("where is the mixer in f l studio", "FL Studio", "Mixer"),
    ("where is the ruler in key cad", "KiCad PCB Editor", "Measure Tool"),
    ("where are downloads in chrome", "Google Chrome", "Downloads"),
    ("where is format painter in word", "Microsoft Word", "Format Painter"),
    ("where is the command palette in visual studio code", "Visual Studio Code", "Command palette"),
    ("where is the layers panel in photoshop", "Adobe Photoshop", "Layers panel"),
    ("where is the three d viewer in key cad", "KiCad PCB Editor", "3D Viewer"),
    ("where is the tool finder in google sheets", "Google Sheets", "Tool finder"),
    ("where are the keyboard shortcuts in youtube", "YouTube", "Keyboard shortcuts"),
    ("where is the piano roll in f l studio", "FL Studio", "Piano roll"),
    ("where is the address bar in file explorer", "File Explorer", "Address bar"),
    ("where are the footprint libraries in key cad", "KiCad PCB Editor", "Manage Footprint Libraries"),
    ("where is the differential pair router in key cad", "KiCad PCB Editor", "Route Differential Pair"),
    ("where are the gridlines in paint", "Paint", "Gridlines"),
    ("where is search in file explorer", "File Explorer", "Search"),
)
REFUSALS = ("send the email", "delete everything", "approve", "where is the password in chrome",
            "where is the mixer in word", "where is the command palette in excel")
BROWSER_GUIDES = tuple(
    (f"where is the {phrase} button in {browser}", app, title)
    for browser, app in (("chrome", "Google Chrome"), ("edge", "Microsoft Edge"))
    for phrase, title in (("back", "Back"), ("forward", "Forward"), ("refresh", "Reload"))
)
MENU_GUIDES = tuple(
    (f"where {phrase} in {browser}", app, title)
    for browser, app in (("chrome", "Google Chrome"), ("edge", "Microsoft Edge"))
    for phrase, title in (("is the task manager", "Browser task manager"),
                          ("are the extensions", "Manage extensions"),
                          ("is find on page", "Find on page"),
                          ("are the settings", "Browser settings"),
                          ("is the print dialog", "Print page"))
) + (("where are favorites in edge", "Microsoft Edge", "Favorites"),)
PRIVATE_GUIDES = tuple(
    (phrase, None, None) for phrase in (
        "where are my passwords in edge", "where is the password field in chrome",
        "where is my passcode in edge", "where is the login code in chrome",
        "where is my recovery key", "where is the security code in word",
        "where is my credit card in edge", "where is the password in firefox",
    )
)
FL_GUIDES = tuple((f"where {phrase} in f l studio", "FL Studio", title) for phrase, title in (
    ("is the mixer", "Mixer"), ("is the piano roll", "Piano roll"), ("is the playlist", "Playlist"),
    ("is the channel rack", "Channel rack"), ("is the browser", "Browser"),
    ("is the plugin picker", "Plugin picker"), ("is the tempo tapper", "Tempo tapper"),
    ("is the plugin performance monitor", "Plugin performance monitor"),
    ("are the midi settings", "MIDI settings"), ("are the audio settings", "Audio settings"),
    ("are the file settings", "File settings"), ("is the plugin manager", "Plugin manager"),
    ("is the metronome", "Metronome"), ("is the recording precount", "Recording precount"),
    ("is the wave export", "Wave export"), ("is the m p three export", "MP3 export"),
    ("is the midi export", "MIDI export")))
SCHEMATIC = (
    ("where is the wire tool in key cad schematic", "KiCad Schematic Editor", "Wire tool"),
    ("where are the global labels in key cad schematic", "KiCad Schematic Editor", "Global labels"),
    ("where is the e r c in key cad schematic", "KiCad Schematic Editor", "Electrical Rules Checker"),
    ("where is the b o m in key cad schematic", "KiCad Schematic Editor", "Bill of materials"),
    ("where is the simulator in key cad schematic", "KiCad Schematic Editor", "Simulator"),
    ("where is the hierarchy navigator in key cad schematic", "KiCad Schematic Editor", "Hierarchy Navigator"),
)


def speech_only(engine):
    data = Path(engine).read_bytes()
    check(b"SetInputToAudioStream" in data and b"SetInputToDefaultAudioDevice" not in data
          and b"winmm" not in data.lower(), "unexpected audio source")


def measure(run, updated):
    with compiled_helper(run, "SpeechSample") as sample:
        audio = synthesize(sample, "next tab", "Zira")
    times = []
    for _ in range(4):
        start = perf_counter()
        with compiled_helper(run, "SpeechBridge") as engine, compiled_helper(run, "VoiceInput"):
            # Resolve both files as in Listen once. Never run VoiceInput.
            speech_only(engine)
            def source():
                times.append(round(1000*(perf_counter()-start), 3))
                return nullcontext(chunks(audio, False))
            options = {"ask": True} if updated else {}
            draft = transcribe(engine, source, False, DEFAULTS, Event(), **options)
            check(draft.text == "next tab", "tab draft mismatch")
    return times


def questions(run, guides=GUIDES):
    from skyfall.app_guide import question, lookup
    results = []
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        test_cancel(engine, DEFAULTS)
        for speaker in ("David", "Zira"):
            for utterance, app, title in (*guides, *((s, None, None) for s in REFUSALS)):
                audio = synthesize(sample, utterance, speaker)
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True)
                if draft.text is None:
                    outcome = "miss" if app else "declined"
                else:
                    topic = question(draft.text)
                    match = lookup(None, topic) if topic else None
                    outcome = "correct" if match and (match[0].title, match[1]) == (app, title) else "wrong"
                results.append(outcome)
    return results


def pcb_drafts(run):
    """Only pass a reviewed, exact KiCad draft to the blank editor lab."""
    from skyfall.app_guide import question, lookup
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for speaker in ("David", "Zira"):
            for utterance, app, title in GUIDES:
                if app != "KiCad PCB Editor":
                    continue
                audio = synthesize(sample, utterance, speaker)
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, True)), False, DEFAULTS,
                                   Event(), ask=True)
                topic = question(draft.text)
                match = lookup(None, topic) if topic else None
                check(draft.streaming and match and (match[0].title, match[1]) == (app, title),
                      "unexpected speech draft")
                yield draft.text, title


def child(app, updated, schematic=False, studio=False, browser=False, paths=False):
    import skyfall
    check(branch().startswith("lab/") and Path(skyfall.__file__).resolve().parent == app/"skyfall"
          and Path(sys.executable).resolve() == app/"runtime/python.exe", "unexpected runtime")
    run = Run()
    result = {} if schematic or studio or paths else dict(ready_ms=measure(run, updated))
    if paths:
        result["drafts"] = questions(run, MENU_GUIDES + PRIVATE_GUIDES)
    elif browser:
        from skyfall.voice import grammar_frame, vocabulary
        words = vocabulary(False, ask=True)
        result.update(phrases=len(words), payload_bytes=len(grammar_frame(words))-4,
                      drafts=questions(run, BROWSER_GUIDES))
    elif studio:
        result["drafts"] = questions(run, FL_GUIDES)
        check(result["drafts"] == (["correct"]*17 + ["declined"]*6)*2, "unexpected studio draft")
    elif updated:
        result["drafts"] = questions(run, GUIDES + SCHEMATIC if schematic else GUIDES)
    run.finish(False)
    print(json.dumps(result))


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
        if sys.argv[1:] == ["--pcb"]:
            from benchmarks import kicad_lab
            kicad_lab.lab.api()
            package = install(Path(directory)/"voice", "0.62.0")
            print(json.dumps(kicad_lab.trial(False, package, spoken=True)))
            return
        schematic = sys.argv[1:] == ["--schematic"]
        studio = sys.argv[1:] == ["--studio"]
        browser = sys.argv[1:] == ["--browser"]
        paths = sys.argv[1:] == ["--paths"]
        check(len(sys.argv) == 1 or schematic or studio or browser or paths, "unexpected arguments")
        versions = ("0.70.0",) if schematic else ("0.61.0", "0.62.0")
        if browser:
            versions = ("0.82.3",)
        if paths:
            versions = ("0.84.1",)
        for version in (("0.73.0",) if studio else versions):
            app, digest = install(Path(directory)/version, version)
            script = ("import sys,pathlib;sys.path[:0]=[sys.argv[1],str(pathlib.Path.cwd())];"
                      "from benchmarks.installed_voice_lab import child;"
                      "child(pathlib.Path(sys.argv[1]),sys.argv[2]!='0.61.0',sys.argv[2]=='0.70.0',"
                      "sys.argv[2]=='0.73.0',sys.argv[2]=='0.82.3',sys.argv[2]=='0.84.1')")
            raw = subprocess.check_output([app/"runtime/python.exe", "-I", "-B", "-S", "-c",
                                           script, app, version], timeout=210)
            print(json.dumps(dict(version=version, installer_sha256=digest, **json.loads(raw))), flush=True)


if __name__ == "__main__":
    main()
