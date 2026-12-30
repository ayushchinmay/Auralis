"""Replay pinned speech fixtures through Open Computer Use at the Freefall benchmark's wire cadence."""

import argparse
from array import array
import base64
import hashlib
from io import BytesIO
import json
from math import ceil
from pathlib import Path
import random
import sys
import wave

from skyfall.audit import Run, branch
from skyfall.endpoint import Endpoint, level


REVISION = "97ea463fa60fb9d44dce1b1114b1c0ff58abacb9"
REFERENCE = "b8d7778f0f61f3b8f7c0036e90655d82d4ba924f47dd719f048d1f81d76b19f1"
FILES = {
    "answer": "84cdd883079035815d438a227aaa741da1c18d3276828fce7b86165e4ce7266d",
    "click": "b7468f31b6eab1ad9572aa4b582e58d10be71bd48307d42c938fc58984f3f881",
    "find": "584a9686513204fbaf147aa7d6237458b43ccd64451cfdda4909c1d0d927f9dc",
    "pause": "69d76ea128cb7db8cb0c8ba618a8fd09ddb43810d354b20701f2850252a02ba4",
    "scroll": "9a0e45ab7937a7326eb9671055ab45d6e1df0fa7f514b0b9183db80d056290aa",
    "search": "496d6472dfe9611865f3dbe3628e8f15d13c0e4da31b0f87ce9a246b8285528c",
    "trailing": "f4abdb9a31a36a90257289bebbc80eb10f01f7f9346d7085c8f63b82e6970262",
    "cough": "acbf801a7726636023971eb22bfc71d32ff085990ca1346685cb5f292757dab9",
}
RATE = 24000


def inputs(folder):
    data = json.loads((folder / "endpoint-step4-endpointing.json").read_text("utf8"))
    if hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() != REFERENCE:
        raise ValueError("reference mismatch")
    samples = {}
    for name, digest in FILES.items():
        source = folder / (name + ".wav")
        raw = source.read_bytes() if source.exists() else base64.b64decode(
            source.with_suffix(".wav.b64").read_bytes().strip(), validate=True)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("speech fixture mismatch")
        with wave.open(BytesIO(raw)) as clip:
            if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, 16000):
                raise ValueError("unexpected speech data")
            pcm = array("h", clip.readframes(clip.getnframes()))
        # Linear sample interpolation with truncation toward zero.
        output = array("h")
        for i in range(len(pcm) * 3 // 2):
            pos = i * 16000 / RATE
            left = int(pos)
            right = min(left + 1, len(pcm)-1)
            output.append(int(pcm[left] + (pcm[right]-pcm[left]) * (pos-left)))
        samples[name] = output
    cough = samples.pop("cough")
    return data["results"], {**samples, "scroll+cough": samples["scroll"] + array("h", [0])*7200 + cough,
                             "scroll+fan": samples["scroll"]}


def clean_end(pcm):
    """End of the last 20 ms frame above -40 dBFS, in samples."""
    end = 0
    for start in range(0, len(pcm), 480):
        part = pcm[start:start+480]
        if level(part.tobytes()) > 327.68:
            end = start + len(part)
    return end


def noisy(pcm, rnd, fan):
    signal = array("h", (max(-32768, min(32767, s + int(rnd.gauss(0, 30)))) for s in pcm))
    if fan:
        low = 0.0
        for _ in range(RATE*3):
            low = low * .9 + .1 * rnd.gauss(0, 1)
            signal.append(max(-32768, min(32767, int(low * 600 * 4.4))))
    else:
        signal.extend(int(rnd.gauss(0, 30)) for _ in range(RATE*3))
    return signal.tobytes()


def measure(signal, truth, silence_ms):
    detector = Endpoint(RATE, silence_ms)
    chunk = detector.size * 2
    for offset in range(0, len(signal), chunk):
        packet = signal[offset:offset+chunk]
        for pos in range(0, len(packet)-detector.size+1, detector.size):
            state = detector.feed(packet[pos:pos+detector.size])
            if state == "end":
                end = (offset + len(packet)) // 2
                return {"endpoint_ms": round((end-truth) / RATE * 1000), "cut_off": end < truth, "no_end": False}
            if state:
                break
        if detector.state:
            break
    return {"endpoint_ms": None, "cut_off": False, "no_end": True}


def summarize(rows):
    good = sorted(r["endpoint_ms"] for r in rows if not r["cut_off"] and not r["no_end"])
    return {"n": len(rows), "early": sum(r["cut_off"] for r in rows), "miss": sum(r["no_end"] for r in rows),
            "p50_ms": good[ceil(len(good)*.5)-1] if good else None,
            "p95_ms": good[ceil(len(good)*.95)-1] if good else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if not branch().startswith("lab/") or sys.byteorder != "little":
        raise SystemExit("Use a little-endian lab/* checkout.")
    expected, samples = inputs(args.folder)
    if list(expected) != list(samples) or any(len(rows) != 30 for rows in expected.values()):
        raise ValueError("reference cases mismatch")
    run = Run()
    rnd = random.Random(1)
    output = {}
    for name, signal in samples.items():
        truth = clean_end(samples[name.split("+")[0]])
        trials = {520: [], 440: []}
        for _ in range(30):
            replay = noisy(signal, rnd, name.endswith("+fan"))
            for wait, rows in trials.items():
                rows.append(measure(replay, truth, wait))
        row = {"reference": summarize(expected[name]), "standard": summarize(trials[520]),
               "short": summarize(trials[440])}
        print(name, row, flush=True)
        output[name] = row
        for wait, rows in trials.items():
            run.emit(dict(event="endpoint_lab", case=name, silence_ms=wait, rows=rows))
    passed = all(r["standard"]["early"] == r["standard"]["miss"] == 0 for r in output.values())
    (run.directory / "endpoint.json").write_text(
        json.dumps(dict(revision=REVISION, seed=1, runs=30, results=output), indent=2) + "\n", encoding="utf8")
    run.emit(dict(event="summary", status="complete" if passed else "degraded"))
    run.finish(False)
    print(run.directory)
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
