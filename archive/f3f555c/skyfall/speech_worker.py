"""Private one-command Windows worker. Only bounded PCM and an ASCII reply cross the pipes."""

import ctypes as c
import json
import os
from pathlib import Path
import re
import sys


def result(parts):
    if len(parts) != 1:
        return "abstain"
    text = parts[0]["text"]
    if len(text) > 140 or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?(?: [a-z]+(?:'[a-z]+)?){0,23}", text):
        return "abstain"
    words = parts[0]["result"]
    if text != " ".join(row["word"] for row in words):
        return "abstain"
    scores = [row["conf"] for row in words]
    if not all(type(score) in (float, int) and 0 <= score <= 1 for score in scores):
        return "abstain"
    return f"match {int(min(scores)*100)} {text}"


def recognize(library, stream):
    def bind(name, output, *inputs):
        fn = getattr(library, "vosk_" + name)
        fn.argtypes = inputs
        fn.restype = output
        return fn

    ptr, string, number = c.c_void_p, c.c_char_p, c.c_int
    bind("set_log_level", None, number)(-1)
    free_model = bind("model_free", None, ptr)
    free_recognizer = bind("recognizer_free", None, ptr)
    accept = bind("recognizer_accept_waveform", number, ptr, string, number)
    partial = bind("recognizer_partial_result", string, ptr)
    segment = bind("recognizer_result", string, ptr)
    finish = bind("recognizer_final_result", string, ptr)
    model = bind("model_new", ptr, string)(b"en")
    if not model:
        raise RuntimeError
    recognizer = None
    try:
        recognizer = bind("recognizer_new", ptr, ptr, c.c_float)(model, 16000)
        if not recognizer:
            raise RuntimeError
        bind("recognizer_set_words", None, ptr, number)(recognizer, 1)
        print("ready", flush=True)
        parts = []
        detected = False
        for index in range(351):
            frame = stream.read(640)
            if not frame:
                break
            if index == 350 or len(frame) != 640:
                raise ValueError
            status = accept(recognizer, frame, len(frame))
            if status == 1:
                part = json.loads(segment(recognizer))
                if part["text"]:
                    parts.append(part)
            elif status != 0:
                raise RuntimeError
            elif not detected and index % 8 == 7 and json.loads(partial(recognizer)).get("partial"):
                print("speech", flush=True)
                detected = True
        last = json.loads(finish(recognizer))
        if last["text"]:
            parts.append(last)
        return result(parts)
    finally:
        if recognizer:
            free_recognizer(recognizer)
        free_model(model)


def main():
    if os.name != "nt" or len(sys.argv) != 2 or not sys.flags.isolated:
        raise ValueError
    if not c.WinDLL("kernel32").SetDefaultDllDirectories(0x800):  # System32 only
        raise OSError
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from skyfall.speech_pack import location, verified

    with verified(location(Path(sys.argv[1]))) as folder:
        # Explicit dependencies by verified absolute path. Never add the pack
        # directory to the DLL search path. Resolve other imports in System32.
        names = ("libwinpthread-1.dll", "libgcc_s_seh-1.dll", "libstdc++-6.dll", "libvosk.dll")
        libraries = [c.CDLL(str(folder / name), winmode=0x800) for name in names]
        # Vosk takes narrow paths. Keep the model name independent of the profile name.
        os.chdir(folder)
        print(recognize(libraries[-1], sys.stdin.buffer), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)
