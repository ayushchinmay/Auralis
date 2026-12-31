"""Wake gating happens locally, before any transcription can reach the planner."""
from difflib import SequenceMatcher
from time import monotonic


class Conversation:
    def __init__(self, phrase, clock=monotonic):
        self.phrase = phrase
        self.clock = clock
        self.deadline = 0

    @property
    def active(self):
        return self.deadline > self.clock()

    @property
    def status(self):
        return "Listening…" if self.active else f"Say “{self.phrase}”"

    def activate(self):
        self.deadline = self.clock() + 30

    def idle(self):
        self.deadline = 0

    def accept(self, transcript, busy=False):
        """Return None for unrelated ambient speech, '' for a wake-only utterance."""
        text = transcript.strip()
        if not text:
            return None
        cleaned_stop = text.casefold().rstrip(".!?,… ").removesuffix(" please").strip()
        if busy and cleaned_stop == "stop":
            return text
        phrase_words = self.phrase.split()
        count = len(phrase_words)
        words = text.split()
        if len(words) >= count:
            target = self.phrase.casefold()
            # Scan a small window in the first 4 words so "Okay, hey cursor open Paint"
            # and minor ASR drift ("Hey Kirsten") activate reliably without broad matches.
            max_start = min(max(0, 4 - count), len(words) - count)
            for start in range(max_start + 1):
                candidate = " ".join(w.strip(",.!?:;…").casefold() for w in words[start:start + count])
                if SequenceMatcher(None, candidate, target).ratio() >= .75:
                    self.activate()
                    remainder = " ".join(words[start + count:]).lstrip(",.!?:;… ")
                    return remainder
        if not self.active and not (busy and self.deadline):
            return None
        self.activate()
        return text
