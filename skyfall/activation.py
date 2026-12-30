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
        if busy and text.casefold().rstrip(".!?") == "stop":
            return text
        count = len(self.phrase.split())
        words = text.split(maxsplit=count)
        if len(words) >= count:
            prefix = " ".join(w.strip(",.!?:;…").casefold() for w in words[:count])
            if SequenceMatcher(None, prefix, self.phrase.casefold()).ratio() >= .85:
                self.activate()
                return words[count].lstrip(",.!?:;… ") if len(words)>count else ""
        if not self.active and not (busy and self.deadline):
            return None
        self.activate()
        return text
