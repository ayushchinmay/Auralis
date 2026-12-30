"""Offline CPython 3.14 x64 Parakeet worker. Only send endpointed PCM over pipes."""
from hashlib import file_digest, sha256
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

PACK = {
    "sherpa_onnx-2.0.4-cp314-cp314-win_amd64.whl": "750c9ebaddfb3de27e27dd78385d8a0dea9f8c333f4678e8aa05f959150983f5",
    "sherpa_onnx_core-2.0.4-py3-none-win_amd64.whl": "c4ae7a06bedc35b52f1278c2dbddd5d33758ae0573a11357bcf87577c8502574",
    "tokens.txt": "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d",
    "decoder.int8.onnx": "0ba8ace2de04bb2d9a6b20ed2d67138c23df4a385f268438df0ff200502de77a",
    "joiner.int8.onnx": "20ae4350c2484ba607d94f08ef25ae3ead762d8aaf70753758ffcc504e255ebb",
    "encoder.int8.onnx": "181382735a719c75076d13658dc4418de4b566aef39935ca0f8f55da16928f4e",
}


def command(text, phrase="Hey cursor", *, direct=False):
    words = " ".join(re.sub(r"[.,!?…:]+", " ", text).split())
    prefix = phrase.casefold() + " "
    if words.casefold().startswith(prefix):
        return words[len(prefix):]
    if words.casefold() == phrase.casefold():
        return ""
    return words if direct and words else None


def hear(device, focus, stop, status):
    """Keep draining the device while the worker decodes the previous phrase."""
    import os
    from .voice import child
    with child(device, (str(os.getpid()), str(focus), "bar"), stop, 3602) as proc:
        proc.stdin.write(b"once\n")
        proc.stdin.flush()
        if proc.stdout.read(1) != b"\x01":
            raise RuntimeError("Microphone unavailable")
        status("ready")
        for pcm in utterances(iter(lambda: proc.stdout.read(640), b""), stop, status):
            yield pcm
        if not stop.is_set() and proc.wait(timeout=1) == 4:
            raise RuntimeError("Microphone disconnected")


def utterances(frames, stop, status):
    from collections import deque
    from .endpoint import Endpoint
    detector = Endpoint()
    lead = deque(maxlen=12)
    pcm = bytearray()
    for frame in frames:
        if stop.is_set() or len(frame) != 640:
            return
        if not detector.active:
            detector.elapsed = 0
            lead.append(frame)
        state = detector.feed(frame)
        if detector.active:
            if not pcm:
                status("speech")
                pcm.extend(b"".join(lead))
            else:
                pcm.extend(frame)
        if state:
            if state == "end":
                yield pcm[:224000]
            else:
                status("ready")
            detector = Endpoint()
            lead.clear()
            pcm = bytearray()


def prepare(pack, folder):
    for name, expected in PACK.items():
        if not name.endswith(".whl"):
            with (pack / name).open("rb") as source:
                if file_digest(source, "sha256").hexdigest() != expected:
                    raise ValueError("Speech model checksum mismatch")
            continue
        data = (pack / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError("Speech pack checksum mismatch")
        with ZipFile(BytesIO(data)) as archive:
            for item in archive.infolist():
                if item.is_dir():
                    continue
                path = folder / item.filename.split(".data/platlib/")[-1]
                if not path.resolve().is_relative_to(folder.resolve()):
                    raise ValueError("Invalid speech pack")
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as output:
                    output.write(archive.read(item))


@contextmanager
def recognizer(pack, stop):
    from .voice import child
    with TemporaryDirectory(prefix="ocu-speech-") as temp:
        prepare(pack, Path(temp))
        args = ("-I", "-B", "-S", str(Path(__file__).resolve()), temp, str(pack.resolve()))
        with child(sys.executable, args, stop, 86400, isolated=True) as proc:
            if proc.stdout.readline(16).strip() != b"ready":
                raise RuntimeError("Parakeet failed to start")

            def decode(pcm):
                proc.stdin.write(len(pcm).to_bytes(4, "little") + pcm)
                proc.stdin.flush()
                line = proc.stdout.readline(1024)
                if not line.endswith(b"\n"):
                    raise RuntimeError("Incomplete transcription")
                return line.decode("utf8").strip()
            yield decode


def worker(folder, model):
    from array import array
    sys.path.insert(0, str(folder))
    import sherpa_onnx
    decoder = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(model / "encoder.int8.onnx"), decoder=str(model / "decoder.int8.onnx"),
        joiner=str(model / "joiner.int8.onnx"), tokens=str(model / "tokens.txt"),
        num_threads=4, provider="cpu", model_type="nemo_transducer")
    print("ready", flush=True)
    while header := sys.stdin.buffer.read(4):
        size = int.from_bytes(header, "little")
        if not 640 <= size <= 224000 or size % 640:
            return
        pcm = sys.stdin.buffer.read(size)
        if len(pcm) != size:
            return
        stream = decoder.create_stream()
        stream.accept_waveform(16000, [v / 32768 for v in array("h", pcm)])
        decoder.decode_stream(stream)
        text = stream.result.text
        sys.stdout.buffer.write(" ".join(text.split()).encode("utf8") + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    worker(Path(sys.argv[1]), Path(sys.argv[2]))
