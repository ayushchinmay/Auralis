"""Measure guest-learned navigation costs on a separate native Windows list.

Only synchronous messages to a private, non-activated LISTBOX in this thread.
No global input. Uses held-out list sizes and checks actual selected text.
"""
import argparse
import ctypes as c
from ctypes import wintypes as w
import json
import random

from skyfall.list_policy import Navigation, route, transitions
from benchmarks.guest_practice import guest_frame
from benchmarks.guest_progress import decode, policy


def greedy(rules, size, start, target):
    path = []
    i = start
    while i != target:
        key, next_row = min(transitions(rules, size, i), key=lambda pair: abs(pair[1] - target))
        if abs(next_row - target) >= abs(i - target):
            raise RuntimeError("Greedy policy cannot advance")
        path.append((key, next_row))
        i = next_row
    return path


def trial(directions, seed, height):
    user = c.WinDLL("user32", use_last_error=True)
    create = user.CreateWindowExW
    create.restype = w.HWND
    create.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *([c.c_int] * 4),
                       w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    destroy = user.DestroyWindow
    destroy.argtypes = [w.HWND]
    send = user.SendMessageW
    send.restype = c.c_ssize_t
    send.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    rng = random.Random(seed)
    totals = dict(forward=0, learned=0, nearer_end=0, direct_or_end=0, greedy=0, fitted=0)
    model = Navigation()
    probes = 0
    rules = None
    cases = wins = losses = 0
    training_sizes = (68, 97)
    for size in (*training_sizes, 11, 16, 23, 32, 47):
        handle = create(0, "LISTBOX", None, 0x80000000, 0, 0, 320, height, None, None, None, None)
        if not handle:
            raise c.WinError(c.get_last_error())
        try:
            def message(op, value=0, data=0):
                result = send(handle, op, value, data)
                if result < 0:
                    raise RuntimeError("Native list operation failed")
                return result

            def read():
                row = message(0x188)  # LB_GETCURSEL
                text = c.create_unicode_buffer(message(0x18a, row) + 1)
                message(0x189, row, c.addressof(text))  # LB_GETTEXT
                return text.value

            labels = [format(n, "08x") for n in rng.sample(range(2**30), size)]
            for label in labels:
                buf = c.create_unicode_buffer(label)
                message(0x180, 0, c.addressof(buf))  # LB_ADDSTRING

            def keypress(key):
                message(0x100, key)  # WM_KEYDOWN
                message(0x101, key)
                return read()

            if size in training_sizes:
                for start in (0, size // 2, size - 1):
                    for key in (33, 34, 35, 36, 38, 40):  # vertical navigation keys
                        message(0x186, start)
                        if read() != labels[start]:
                            raise RuntimeError("Training selection mismatch")
                        model.observe(key, size, start, labels.index(keypress(key)))
                        probes += 1
                continue
            if rules is None:
                rules = model.fit()
            goals = labels.copy()
            rng.shuffle(goals)
            for goal in goals:
                rank = labels.index(goal)
                start = rng.choice([i for i in range(size) if i != rank])
                policies = [("forward", False), ("learned", directions[rank * 3 // size] == "reverse"),
                            ("nearer_end", rank > (size - 1) / 2)]
                policies.extend([("direct_or_end", rank > (size - 1) / 2), ("fitted", None)])
                policies.append(("greedy", None))
                rng.shuffle(policies)
                costs = {}
                for name, reverse in policies:
                    message(0x186, start)  # LB_SETCURSEL resets the fixture only
                    if read() != labels[start]:
                        raise RuntimeError("Unmatched start")
                    if name in ("fitted", "greedy"):
                        plan = route if name == "fitted" else greedy
                        path = plan(rules, size, start, rank)
                        for key, predicted in path:
                            if keypress(key) != labels[predicted]:
                                raise RuntimeError("Selection diverged from learned transition")
                        if read() != goal:
                            raise RuntimeError("Wrong final label")
                        costs[name] = len(path)
                        totals[name] += len(path)
                        continue
                    walk = name == "direct_or_end" and abs(start-rank) <= min(rank+1, size-rank)
                    if walk:
                        reverse = start > rank
                    for step in range(size):
                        key = (35 if reverse else 36) if not step and not walk else (38 if reverse else 40)
                        if keypress(key) == goal:
                            costs[name] = step + 1
                            totals[name] += step + 1
                            break
                    else:
                        raise RuntimeError("Target never selected")
                cases += 1
                wins += costs["learned"] < costs["forward"]
                losses += costs["learned"] > costs["forward"]
        finally:
            destroy(handle)
    return dict(height=height, matched=cases, keys=totals, guest_wins=wins, guest_losses=losses,
                probes=probes, fitted_rules=rules)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("machine")
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    with guest_frame(args.machine) as image:
        report = decode(image)
    directions = policy(report["training"])
    if "unknown" in directions:
        raise ValueError("Missing training data")
    print(json.dumps(dict(guest=report, directions=directions, seed=args.seed,
                          transfer=[trial(directions, args.seed, h) for h in (220, 133, 359)])))


if __name__ == "__main__":
    main()
