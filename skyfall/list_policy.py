"""Learn a small navigation model from observed single-selection transitions.

Pure planning only. The caller owns control identity, permission, and readback.
Do not reuse across different control types, viewports, or selection modes.
"""
from collections import defaultdict, deque


class Navigation:
    def __init__(self):
        self.samples = defaultdict(list)

    def observe(self, key, size, start, end):
        if not (0 <= start < size and 0 <= end < size):
            raise ValueError("Invalid selection")
        self.samples[key].append((size, start, end))

    def fit(self):
        # Keep a rule only if it explains all observed transitions. Endpoints
        # alone cannot distinguish jumps from clipped relative movement.
        rules = {}
        for key, rows in self.samples.items():
            if len({n for n, _, _ in rows}) < 2:
                continue
            if all(j == 0 for _, _, j in rows):
                rules[key] = "first"
            elif all(j == n - 1 for n, _, j in rows):
                rules[key] = "last"
            else:
                offsets = {j - i for n, i, j in rows if 0 < j < n - 1}
                if len(offsets) != 1:
                    continue
                delta, = offsets
                if delta and all(j == min(n - 1, max(0, i + delta)) for n, i, j in rows):
                    rules[key] = delta
        return rules


def transitions(rules, size, i):
    for key, effect in rules.items():
        j = (0 if effect == "first" else size - 1 if effect == "last"
             else min(size - 1, max(0, i + effect)))
        yield key, j


def route(rules, size, start, target):
    """Return a shortest sequence of (action, predicted selection) pairs."""
    if not (0 <= start < size <= 4096 and 0 <= target < size):
        raise ValueError("Unbounded or invalid list")
    queue = deque([start])
    parent = {start: None}
    while queue:
        i = queue.popleft()
        if i == target:
            path = []
            while i != start:
                prev, action = parent[i]
                path.append((action, i))
                i = prev
            return path[::-1]
        for key, j in transitions(rules, size, i):
            if j not in parent:
                parent[j] = i, key
                queue.append(j)
    raise ValueError("No observed route")
