"""Rescore the ten 0.68.0 fixture sets offline. Failed references have no latency."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from benchmarks import (chart_lab, compare_directions as arrows, compare_letters, compare_pages,
                        compare_photos, reminder_lab, shortcut_lab)
from benchmarks.compare_meaning import probe
from benchmarks.compare_short import elapsed
from benchmarks.linux_lab import check

REPORT = Path(__file__).resolve().parents[1] / "docs" / "everyday-evidence.json"
REFERENCE_SHA256 = "ad2a580e7cbfddba525497b950e48523d7cae987a5f560973e9de84e140e458a"


def reference(raw):
    from skyfall import appearance, charts, tables, video

    for module in (arrows, compare_letters, compare_pages, compare_photos, shortcut_lab, reminder_lab):
        module.reference(raw)
    for key, module in (("dark-mode", appearance), ("keynote-chart", charts),
                        ("pdf-to-sheet", tables), ("quicktime-scrub", video)):
        chart_lab.reference(raw, key, module.TASK)
    result = {}
    for r in json.loads(raw)["results"]:
        if r["tool"] in ("skydive", "freefall"):
            result.setdefault(r["scenario_id"], {})[r["tool"]] = [r["pass"], r["ms"], r["input_mode"]]
    return result


def triple(values):
    check(len(values) == 3 and all(v is not None and elapsed(v) < 180000 for v in values), "three passes required")
    return median(values)


def office(run, end):
    check(len(run["runs"]) == 5, "incomplete office trials")
    for row in run["runs"]:
        check(elapsed(row["preview_ms"]) <= elapsed(row["save_ms"]) <= elapsed(row["readback_ms"])
              <= elapsed(row[end]) < 180000, "office timing")
    return median(row[end] for row in run["runs"])


def score(data):
    refs = data["reference"]
    check(sha256(json.dumps(refs, sort_keys=True).encode()).hexdigest() == REFERENCE_SHA256
          and data["results_blob"] == arrows.RESULTS_BLOB, "reference changed")
    manifest = REPORT.with_name("SHA256SUMS-0.68.0.txt").read_text().splitlines()
    check(data["wheel_sha256"] + "  open_computer_use-0.68.0-py3-none-any.whl" in manifest, "different build")
    for key, scenario in (("chart", "keynote-chart"), ("table", "pdf-to-sheet"), ("movie", "quicktime-scrub"),
                          ("appearance", "dark-mode"), ("shortcut", "shortcuts-build"), ("reminder", "reminder")):
        check(data[key]["reference"] == refs[scenario], "wrong scenario")

    game, photos = data["arrows"], data["photos"]
    check(game["fixture_commit"] == arrows.REVISION and game["fixture_sha256"] == arrows.DIGEST, "wrong game")
    check(photos["platform"] == "linux" and photos["fixture_commit"] == compare_photos.REVISION
          and photos["instruction"] == compare_photos.TASK and photos["pause_ms"] == 800 and not photos["probes"]
          and all(row["restored"] is True for row in photos["direct"]), "photo setup or restoration")

    sessions = data["pages"]
    check(len(sessions) == 3, "page sessions")
    pages = compare_pages.browser_sessions(sessions, probe(sessions[0]))
    letters = data["letters"]
    for rows in letters:
        run = compare_letters.writer(dict(rows=rows, brief_ms=[row["template_ms"] for row in rows]))
        check(run["cold"] and run["warm_passes"] == run["additional_passes"] == 3, "letter readback")

    desktop, movie = data["appearance"], data["movie"]
    check(desktop["input_stopped"] is desktop["stale_stopped"] is desktop["explicit_restored"] is True
          and desktop["restored"] == len(desktop["runs"]) == 10, "appearance safety")
    for preview, apply, poll, end in desktop["runs"]:
        check(elapsed(preview) <= elapsed(apply) <= elapsed(poll) <= elapsed(end) < 180000
              and poll >= 250, "appearance timing")
    check(movie["frame_index"] == 360 and movie["ms"] == 12000 and movie["stepped"] is movie["cancelled"] is True
          and movie["fixture_sha256"] == "82d8c2779aa71720055d22cbd037daa254108a61929122a34f0a71d61e2f1210"
          and movie["extra_cases"] == ["blue_single", "green", "decoy"], "frame verification")
    check(data["chart"]["round_trip"] is True and data["table"]["cells_per_run"] == 12, "office verification")

    return dict(
        same_fixture_ms={"game-2048": triple([arrows.validate(r, False) for r in game["runs"]])},
        similar_outcome_ms={
            "rename-files": triple([compare_photos.score(r, False) for r in photos["direct"]]),
            "pages-letter": triple([rows[0]["observed_ms"] for rows in letters]),
            "html-page": pages["cold"]["observed_ms"]["median_ms"]},
        cold_read_ms={"pages-letter": triple([rows[0]["read_ms"] for rows in letters]),
                      "html-page": pages["cold"]["read_ms"]["median_ms"]},
        warm_ms={"pages-letter": median(r["observed_ms"] for rows in letters for r in rows[1:4]),
                 "html-page": pages["warm"]["observed_ms"]["median_ms"]},
        substitute_ms={"dark-mode": median(row[-1] for row in desktop["runs"]),
                       "keynote-chart": office(data["chart"], "export_ms"),
                       "pdf-to-sheet": office(data["table"], "calc_ms"),
                       "quicktime-scrub": triple(movie["preview_ms"]),
                       "shortcuts-build": shortcut_lab.score(data["shortcut"])["verified_ms"],
                       "reminder": reminder_lab.score(data["reminder"])["verified_ms"]},
        published_ms={task: {tool: ms if ok else None for tool, (ok, ms, _) in results.items()}
                      for task, results in refs.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    data = json.loads(REPORT.read_bytes())
    if args.reference:
        check(reference(args.reference.read_bytes()) == data["reference"], "different results")
    print(json.dumps(score(data), allow_nan=False, indent=2))
