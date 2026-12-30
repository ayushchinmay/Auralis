"""Read-only color search in a private snapshot. No playback, audio, capture or file output."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from .charts import LIMIT, source
from .documents import NAME
from .ollama import ProbeError
from .photo_store import Folder


TASK = re.compile(r"(?:in (?:quicktime|the video|this video),? )?(?:go to|find|show) (?:the )?(?:first )?"
                  r"frame where (?:the )?(?:screen|video) turns (red|green|blue)[.!]?", re.I | re.ASCII)


@dataclass(frozen=True, repr=False)
class Frame:
    number: int
    ms: int
    ppm: bytes

    @property
    def timecode(self):
        return f"{self.ms//60000:02}:{self.ms//1000%60:02}.{self.ms%1000:03}"


def snapshot(path):
    path = Path(path)
    if (path.suffix.lower() != ".mp4" or not NAME.fullmatch(path.stem) or path.stem.endswith(" ")
            or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", path.stem, re.I)):
        raise ProbeError("video_source")
    with Folder(path.parent) as store:
        _, raw = source(store, path.name)
    # Accept only the ordinary self-contained URL data reference for every track.
    local = bytes.fromhex("0000001c6472656600000000000000010000000c75726c2000000001")
    if (raw[4:8] != b"ftyp" or b"avc1" not in raw or local not in raw
            or raw.count(b"dref") != raw.count(local)):
        raise ProbeError("video_format")
    return raw


def unpack(reply):
    line, _, pixels = reply.partition(b"\n")
    if not re.fullmatch(rb"[0-9]{1,4} [0-9]{1,5} [0-9]{1,3} [0-9]{1,3}", line):
        raise ProbeError("video_format")
    number, ms, w, h = map(int, line.split())
    if number >= 1800 or ms > 60000 or not 0 < w <= 480 or not 0 < h <= 270 or len(pixels) != 3*w*h:
        raise ProbeError("video_format")
    return Frame(number, ms, f"P6\n{w} {h}\n255\n".encode()+pixels)


def decode(raw, query, stop):
    if stop.is_set():
        raise ProbeError("video_cancelled")
    if not (type(query) is int and 0 <= query < 1800 or query in ("red", "green", "blue")):
        raise ProbeError("video_range")
    if not 32 <= len(raw) <= LIMIT or raw[4:8] != b"ftyp":
        raise ProbeError("video_format")
    worker = Path(__file__).resolve().with_name("video_reader.py")
    deadline = time.monotonic()+12
    with subprocess.Popen([sys.executable, "-I", "-B", "-S", str(worker), str(query)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=os.name != "nt",
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0) as child:
        try:
            data = raw
            while True:
                if stop.is_set():
                    raise ProbeError("video_cancelled")
                if time.monotonic() >= deadline:
                    raise ProbeError("video_timeout")
                try:
                    reply, _ = child.communicate(data, timeout=.05)
                    break
                except subprocess.TimeoutExpired:
                    data = None
            if stop.is_set():
                raise ProbeError("video_cancelled")
            if child.returncode:
                raise ProbeError("video_format")
            if not reply:
                raise ProbeError("video_missing")
            frame = unpack(reply)
            if type(query) is int and query != frame.number:
                raise ProbeError("video_format")
            return frame
        finally:
            if child.poll() is None:
                if os.name == "nt":
                    child.kill()
                else:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                child.communicate()
