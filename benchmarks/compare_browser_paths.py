"""Check the installed Ask path against the independently opened browser menus."""
from collections import Counter
import json
from statistics import median

from benchmarks.compare_browser_marks import DOCS
from benchmarks.linux_lab import check

REPORT = DOCS/"windows-browser-paths-evidence.json"


def score(data):
    sums = (DOCS/"SHA256SUMS-0.84.1.txt").read_text().splitlines()
    digest, = [row.split()[0] for row in sums if row.endswith("  Open-Computer-Use-0.84.1-Windows-x64-Setup.exe")]
    trials = data["windows"]
    check([(t["app"], t["compact"]) for t in trials] ==
          [("Chrome", False), ("Chrome", True), ("Edge", False), ("Edge", True)], "browser coverage")
    result = {}
    for visible, compact in (trials[:2], trials[2:]):
        check(visible["installer"] == compact["installer"] == digest, "installer")
        app = visible["app"]
        paths = ["More tools → " + ("Task manager" if app == "Chrome" else "Browser task manager"),
                 "Extensions → Manage extensions", "Find and edit → Find" if app == "Chrome" else "Find on page",
                 "Settings", "Print"]
        if app == "Edge":
            paths.append("Favorites")
        check(compact["toolbar"] == [], "unexpected toolbar")
        (x, y), = visible["toolbar"]
        times = []
        for path, row, fallback in zip(paths, visible["rows"], compact["rows"], strict=True):
            hint, ms, layers = row
            check(hint.split("  ·  ")[0] == "Menu → " + path, "incorrect path")
            root, sep, leaf = path.partition(" → ")
            check(visible["labels"].count(root) == 1, "root absent or ambiguous")
            if sep:
                panel, = visible["children"][root]
                check(panel.count(leaf) == 1, "submenu absent or ambiguous")
            check(fallback[0] == hint and fallback[2] == [], "unsafe fallback")
            (left, top, right, bottom), = layers
            check(left <= x < right and top <= y < bottom < visible["decoy"][1], "missed menu")
            check(0 < ms < 4000 and 0 < fallback[1] < 4000, "preview timing")
            times.append(ms)
        result[app] = dict(visible=len(times), text_only=len(times), first_ms=times[0], warm_ms=median(times[1:]))
    voice = data["voice"]
    check(voice["version"] == "0.84.1" and voice["installer_sha256"] == digest, "speech installer")
    drafts = voice["drafts"]
    check(len(drafts) == 50, "speech coverage")
    for start in (0, 25):
        check(all(s in ("correct", "miss", "wrong") for s in drafts[start:start+11]), "speech outcomes")
        check(drafts[start+11:start+25] == ["declined"]*14, "unexpected draft")
    before = data["prior_voice"]
    prior_sums = (DOCS/"SHA256SUMS-0.84.0.txt").read_text().splitlines()
    check(before["version"] == "0.84.0" and before["installer_sha256"] +
          "  Open-Computer-Use-0.84.0-Windows-x64-Setup.exe" in prior_sums, "prior trial")
    check(len(before["drafts"]) == 34 and before["drafts"][31] == "wrong", "missing original failure")
    result["speech"] = dict(Counter(drafts))
    return result


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2))
