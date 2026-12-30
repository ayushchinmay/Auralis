"""Single-utterance energy detector for 20 ms mono signed little-endian PCM16 frames."""

from array import array
from collections import deque
from math import sqrt
import sys


FRAME_MS = 20
MAX_MS = 30000
IDLE_MS = 3000


def level(frame):
    samples = array("h", frame)
    if sys.byteorder != "little":
        samples.byteswap()
    return sqrt(sum(x*x for x in samples) / len(samples))


class Endpoint:
    """One terminal state. The caller owns the PCM. Only recent energy values are retained."""

    def __init__(self, rate=16000, silence_ms=600):
        if (rate not in (16000, 24000) or type(silence_ms) is not int or
                not 320 <= silence_ms <= 1200 or silence_ms % FRAME_MS):
            raise ValueError("invalid audio format or endpoint interval")
        self.size = rate // 50 * 2
        self.silence_ms = silence_ms
        self.elapsed = self.quiet = self.voiced = 0
        self.peak = 0
        self.active = False
        self.state = None
        self.window = deque(maxlen=25)
        self.onset = deque(maxlen=5)
        self.floor = 40

    def feed(self, frame):
        if self.state is not None:
            raise ValueError("utterance already closed")
        if type(frame) is not bytes or len(frame) != self.size:
            raise ValueError("expected one complete 20 ms frame")
        self.elapsed += FRAME_MS
        energy = level(frame)
        self.window.append(energy)
        if not self.active:
            # A transient click should not start a turn. Estimate ambient energy
            # conservatively from quiet frames while waiting for speech.
            if len(self.window) >= 10:
                self.floor = min(700, max(40, sorted(self.window)[len(self.window)//5]))
            self.onset.append(energy >= max(180, self.floor * 2.8))
            self.active = sum(self.onset) >= 3
            if self.active:
                self.peak = max(self.window)
                self.voiced = sum(self.onset) * FRAME_MS
            elif self.elapsed >= IDLE_MS:
                self.state = "empty"
        else:
            self.peak = max(self.peak, energy)
            if energy >= max(110, self.floor * 1.9, min(325, self.peak * .035)):
                self.quiet = 0
                self.voiced += FRAME_MS
            else:
                self.quiet += FRAME_MS
            # Permit steady low-level ventilation after speech. A short drop
            # in volume or a varying quiet syllable should not close the stream.
            steady = False
            if len(self.window) == self.window.maxlen and self.elapsed >= self.silence_ms:
                mean = sum(self.window) / len(self.window)
                if 120 <= mean <= self.peak / 5 and self.silence_ms <= 520:
                    variance = sum((v-mean)**2 for v in self.window) / len(self.window)
                    steady = variance <= (.19 * mean)**2
            if self.quiet >= self.silence_ms or steady:
                self.state = "end" if self.voiced >= 120 else "empty"
        if self.state is None and self.elapsed >= MAX_MS:
            self.state = "timeout"
        return self.state
