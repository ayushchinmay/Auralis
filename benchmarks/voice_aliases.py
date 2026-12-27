"""Compare the same Windows synthetic utterances across private installer profiles."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks.installed_menu_lab import install
from benchmarks.installed_voice_lab import measure, questions, speech_only
from benchmarks.linux_lab import check
from skyfall.audit import Run, branch
from skyfall.voice import vocabulary
from skyfall.windows import compiled_helper


CASES = (
    ("where is the audio mixer in f l studio", "FL Studio", "Mixer"),
    ("where is the sample browser in f l studio", "FL Studio", "Browser"),
    ("where is audio setup in f l studio", "FL Studio", "Audio settings"),
    ("where is the location bar in file explorer", "File Explorer", "Address bar"),
    ("where is the search box in file explorer", "File Explorer", "Search"),
    ("where are the bookmarks in chrome", "Google Chrome", "Bookmark manager"),
    ("where is the color in photoshop", "Adobe Photoshop", "Color panel"),
    ("where is the board viewer in key cad", "KiCad PCB Editor", "3D Viewer"),
    ("where is the sheet tree in key cad schematic", "KiCad Schematic Editor", "Hierarchy Navigator"),
    ("where is the error log in l t spice", "LTspice", "SPICE log"),
    ("where are the commands in visual studio code", "Visual Studio Code", "Command palette"),
    ("where are the boards in pinterest", "Pinterest", "Find boards"),
)


def malformed(run):
    def frame(payload):
        return len(payload).to_bytes(4, "little")+payload
    invalid = [b"", b"\x08\x00", frame(b"one|two")[:-1], (65537).to_bytes(4, "little"),
               frame(b"one|one"), frame(b"one|  "), frame(b"one|bad\n"), frame(b"one|\xffa"),
               frame(b"one|"+b"a"*81), frame(b"|".join([b"aa"]*2049))]
    with compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for data in invalid:
            proc = subprocess.run([engine], input=data, capture_output=True, timeout=5,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            check(proc.returncode == 2 and not proc.stdout, "unexpected readiness")
    return len(invalid)


def child(app, current):
    import skyfall
    check(branch().startswith("lab/") and Path(skyfall.__file__).resolve().parent == app/"skyfall"
          and Path(sys.executable).resolve() == app/"runtime/python.exe", "unexpected runtime")
    run = Run()
    words = vocabulary(False, ask=True)
    result = dict(entries=len(words), payload_bytes=len("|".join(words)), ready_ms=measure(run, True),
                  drafts=questions(run, CASES))
    if current:
        result["invalid_refused"] = malformed(run)
    run.finish(False)
    print(json.dumps(result))


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as directory:
        versions = ("0.73.0", "0.74.0", "0.74.1")
        if sys.argv[1:] == ["--menu"]:
            versions = ("0.77.1",)
        check(sys.argv[1:] in ([], ["--latest"], ["--menu"]), "unknown argument")
        for version in (versions[-1:] if sys.argv[1:] else versions):
            app, digest = install(Path(directory)/version, version)
            script = ("import sys,pathlib;sys.path[:0]=[sys.argv[1],str(pathlib.Path.cwd())];"
                      "from benchmarks.voice_aliases import child;"
                      "child(pathlib.Path(sys.argv[1]),sys.argv[2]!='0.73.0')")
            raw = subprocess.check_output([app/"runtime/python.exe", "-I", "-B", "-S", "-c",
                                           script, app, version], timeout=210)
            print(json.dumps(dict(version=version, installer_sha256=digest, **json.loads(raw))), flush=True)


if __name__ == "__main__":
    main()
