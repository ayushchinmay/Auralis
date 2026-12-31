"""Real Windows Shell and ZIP checks. No personal directories."""
import ctypes
import os
from pathlib import Path
import secrets
import time
from zipfile import ZipFile

from skyfall.agent import Agent
from skyfall.ollama import ModelStop
from skyfall.folder_tasks import run


def trial(agent, stop, parent, request, expected):
    parent.mkdir()
    folders = [parent / (prefix + secrets.token_hex(3)) for prefix in ("Atlas", "Alto", "Amber")]
    source = secrets.choice(folders)
    for folder in folders:
        (folder / "Nested" / "Empty").mkdir(parents=True)
        (folder / "Notes.txt").write_bytes(secrets.token_bytes(128))
        (folder / "Nested" / "Notes.txt").write_bytes(secrets.token_bytes(213))
    def contents():
        return {f.relative_to(parent): f.read_bytes() for root in folders
                for f in root.rglob("*") if f.is_file()}
    original = contents()
    target = source.with_name(source.name + ".zip")
    if "collision" in request:
        target.write_bytes(b"reserved")
        request = request.replace("collision", "")
    before = set(parent.iterdir())
    receipts = run(agent, request.format(source.name), stop, folders)
    actions = [a for a, _ in receipts]
    print("observed", actions, "expected", expected, flush=True)
    user = ctypes.windll.user32
    sheet = False
    for action, value in receipts:
        if action == "properties":
            title = ctypes.create_unicode_buffer(256)
            pid = ctypes.c_ulong()
            user.GetWindowTextW(value, title, 256)
            user.GetWindowThreadProcessId(value, ctypes.byref(pid))
            sheet = (title.value == source.name + " Properties" and pid.value == os.getpid()
                     and bool(user.FindWindowExW(value, 0, "SysTabControl32", None)))
            if sheet:
                user.PostMessageW(value, 16, 0, 0)
                time.sleep(.35)
    if ("properties" in expected) != sheet or actions != expected or contents() != original:
        return False
    if "archive" not in expected:
        return set(parent.iterdir()) == before and (not target.exists() or target.read_bytes() == b"reserved")
    if set(parent.iterdir()) != before | {target}:
        return False
    with ZipFile(target) as z:
        files = {k.as_posix(): v for k, v in original.items() if k.parts[0] == source.name}
        return (z.testzip() is None and len(z.infolist()) == 5
                and source.name + "/Nested/Empty/" in z.namelist()
                and {f.filename: z.read(f) for f in z.infolist() if not f.is_dir()} == files)


if __name__ == "__main__":
    root = Path("artifacts/auralis-lab").resolve() / ("folders-" + secrets.token_hex(8))
    root.mkdir()
    with ModelStop() as stop:
        agent = Agent()
        try:
            agent.chat("Say OK", "Ready?", first=True, tokens=32)
            cases = [
                ("Show me the properties of the {} folder.", ["properties"]),
                ("Compress {} into a ZIP.", ["archive"]),
                ("Make a zip of {} and then open the original folder's properties.", ["archive", "properties"]),
                ("View the properties of {} first and then compress that folder.", ["properties", "archive"]),
                ("How would I zip {}?", []),
                ("Do not compress {}.", []),
                ("Create a zip of {}.collision", []),
                ("Open the properties of UnknownFolder.", []),
            ]
            results = []
            for i, (goal, expected) in enumerate(cases):
                try:
                    results.append(trial(agent, stop, root / str(i), goal, expected))
                except (OSError, ValueError) as ex:
                    print(type(ex).__name__, str(ex)[:70])
                    results.append(False)
                print(i, results[-1], flush=True)
            print(sum(results), "of", len(results))
        finally:
            agent.close()
