"""Compare exact menu labels on blank, lab-owned GTK editors. No inputs or actions."""
from collections import defaultdict
from hashlib import sha256
import json
import re
from statistics import median
import subprocess
import time

from benchmarks.grounding_lab import COMMIT, RESOLVER, public, read_reference
from benchmarks.linux_lab import check
from skyfall.linux_menus import discover


def snapshot(backend):
    """Walk only the known blank GTK editor menu bar. Retain the hierarchy as the answer key."""
    role, state = backend.api.Role, backend.api.StateType
    paths = []

    def visit(node, path=None):
        check(node.get_process_id() == backend.pid, "foreign node")
        kind = node.get_role()
        if path is None:
            if kind == role.MENU_BAR:
                path = ()
            elif kind not in (role.APPLICATION, role.FRAME, role.FILLER, role.PANEL):
                return
        else:
            if kind not in (role.MENU, role.MENU_ITEM, role.CHECK_MENU_ITEM, role.RADIO_MENU_ITEM):
                return
            flags = node.get_state_set()
            if not (flags.contains(state.ENABLED) and flags.contains(state.VISIBLE)):
                return
            label = node.get_name().removesuffix("...").removesuffix("\u2026").strip()
            if re.search(r"\b(?:recent|history|account|configuration files|bookmarks|sessions)\b", label, re.I):
                return
            path = (*path, label)
            paths.append(path)
            if kind != role.MENU:
                return
        for i in range(node.get_child_count()):
            visit(node.get_child_at_index(i), path)
    visit(backend.app)
    check(len(paths) > 20 and ("File",) in paths and ("Edit",) in paths, "editor layout")
    return paths


def compare(backend, editor):
    check(editor in ("geany", "mousepad"), "unexpected editor")
    matcher, fixture, queries = read_reference()
    check(all(row[-1] for row in public(matcher, fixture, queries)), "reference")
    paths = snapshot(backend)
    entries = [dict(title=p[-1], role="AXMenuBarItem" if len(p) == 1 else "AXMenuItem") for p in paths]
    by_label = defaultdict(list)
    for i, path in enumerate(paths):
        by_label[path[-1].casefold()].append(i)
    results = []
    for label, indices in sorted(by_label.items()):
        # Every simple English label, including collisions. No filtering by either result.
        if not re.fullmatch("[a-z][a-z0-9 ]{0,39}", label):
            continue
        name = entries[indices[0]]["title"]
        before = time.monotonic()
        status, path, _ = discover(backend, name)
        ms = round((time.monotonic() - before)*1000, 3)
        expected = indices[0] if len(indices) == 1 else None
        actual = paths.index(path) if status == "found" else None
        check(status in ("missing", "ambiguous", "found"), "provider unavailable")
        picks = []
        for text in (name, name+" menu"):
            match = matcher(text, entries)
            picks.append(next(i for i, entry in enumerate(entries) if entry is match[0]) if match else None)
        results.append([indices, expected, actual, *picks, ms])
    check(snapshot(backend) == paths, "menu changed")
    data = dict(commit=COMMIT, resolver=RESOLVER, editor=subprocess.check_output(
        ["/usr/bin/" + editor, "--version"], text=True).splitlines()[0], count=len(paths),
        layout=sha256(json.dumps(paths).encode()).hexdigest(), rows=results)
    print(score(data))
    print(json.dumps(data, separators=(",", ":")))


def score(data):
    check(data["commit"] == COMMIT and data["resolver"] == RESOLVER, "reference")
    rows = data["rows"]
    check(rows and type(data["count"]) is int and data["count"] >= len(rows), "empty layout")
    seen = set()
    for ids, expected, actual, plain, role, ms in rows:
        check(ids and ids == sorted(set(ids)) and not seen.intersection(ids), "duplicate")
        seen.update(ids)
        check(expected == (ids[0] if len(ids) == 1 else None), "answer key")
        check(all(type(i) is int and 0 <= i < data["count"]
                  for i in ids + [v for v in (actual, plain, role) if v is not None]), "index")
        check(type(ms) in (int, float) and 0 < ms < 2000, "timing")
    return dict(n=len(rows), collisions=sum(len(r[0]) > 1 for r in rows),
                correct=[sum(r[i] == r[1] for r in rows) for i in (2, 3, 4)],
                median_ms=median(r[5] for r in rows))


def paired(report):
    before, after = report["first"], report["revised"]
    for key in ("editor", "count", "layout", "commit", "resolver"):
        check(before[key] == after[key], "different menu or matcher")
    check(len(before["rows"]) == len(after["rows"]) == 238, "incomplete")
    for a, b in zip(before["rows"], after["rows"]):
        check(a[:2] == b[:2] and a[3:5] == b[3:5], "different case")
    return score(before), score(after)
