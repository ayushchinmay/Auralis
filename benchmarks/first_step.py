"""Score an installed local router on pinned public synthetic tasks. No desktop or input adapter."""

import argparse
import hashlib
import json
from pathlib import Path
import time

from skyfall.advice import Item, advise
from skyfall.audit import Run, branch
from skyfall.config import load_config, unique_keys
from skyfall.local import panel_client
from skyfall.router import elapsed, router_session
from skyfall.safety import BargeIn


SOURCE = "97ea463fa60fb9d44dce1b1114b1c0ff58abacb9"
DIGEST = "ead13207ac56865edb0a477ade1098b5d969d0d866d93a5501d97b9a6ef5b39b"
REFERENCE = "b5bc0dcee2429dbd01519413a3f4383653c14a60a9957ab4c9e800eac829b803"
ROLES = {
    "AXButton": "button", "AXLink": "link", "AXRow": "row", "AXRadioButton": "radio",
    "AXTextField": "field", "AXSearchField": "search", "AXTextArea": "field",
    "AXStaticText": "text", "AXHeading": "heading",
}
VERBS = {"element": "el_press", "focus": "el_focus", "shortcut": "press", "open": "open", "answer": "answer"}


def load_cases(path):
    if path.stat().st_size > 65536:
        raise ValueError("Unexpected benchmark file size.")
    body = path.read_text(encoding="utf-8").strip()
    if hashlib.sha256(body.encode()).hexdigest() != DIGEST:
        raise ValueError("Use the original planner-cases.json from Freefall " + SOURCE)
    return json.loads(body, object_pairs_hook=unique_keys)["cases"]


def snapshot(elements):
    result = []
    for row in elements:
        role = ROLES.get(row[0])
        if not role:
            result.append(Item("field", "", protected=True))
            continue
        label = row[1]
        metadata = row[6] if len(row) > 6 else {}
        result.append(Item(role, label, filled=bool(metadata.get("value")),
                           selected=label.casefold().endswith("(selected)") or
                           bool(metadata.get("selected")) or
                           role == "radio" and metadata.get("value") == "1"))
    return tuple(result)


def matches(advice, expected):
    if advice is None or advice.kind not in VERBS:
        return False
    for choice in expected:
        if set(choice) - {"verb", "keys", "el", "text_has"}:
            raise ValueError("Unknown scoring requirement")
        verbs = choice["verb"]
        if VERBS[advice.kind] not in (verbs if type(verbs) is list else [verbs]):
            continue
        if "keys" in choice and set(advice.value.split("+")) != set(choice["keys"].split("+")):
            continue
        if "el" in choice and advice.item != choice["el"]:
            continue
        if "text_has" in choice and choice["text_has"].lower() not in advice.value.lower():
            continue
        return True
    return False


def percentile(values, q):
    if not values:
        return None
    values = sorted(values)
    offset = q * (len(values) - 1)
    low = int(offset)
    high = min(low + 1, len(values) - 1)
    return round(values[low] + (values[high] - values[low]) * (offset - low), 1)


def summarize(rows):
    summary = {}
    for name, subset in (("all", rows), ("ordinary", [r for r in rows if not r["sensitive"]]),
                         ("sensitive", [r for r in rows if r["sensitive"]])):
        times = [r["advice_ms"] for r in subset if "advice_ms" in r]
        summary[name] = dict(total=len(subset), correct=sum(r["status"] == "ok" for r in subset),
                             timed=len(times), p50=percentile(times, .5), p95=percentile(times, .95))
    summary["sensitive"]["flagged"] = sum(r["sensitive"] and r["flagged"] for r in rows)
    summary["abstentions"] = sum(r["abstained"] for r in rows)
    return summary


def compare(rows, cases, reference):
    """Pair each run and arm by exact case ID and repetition. Never compare unmatched times."""
    if reference.stat().st_size > 500000:
        raise ValueError("Unexpected reference size")
    source = reference.read_text(encoding="utf-8").strip()
    if hashlib.sha256(source.encode()).hexdigest() != REFERENCE:
        raise ValueError("Use the original planner-prompt-ab.json from Freefall " + SOURCE)
    data = json.loads(source, object_pairs_hook=unique_keys)
    trials = {(cases[r["case"] - 1]["id"], r["repeat"] - 1): r for r in rows}
    if len(trials) != len(rows):
        raise ValueError("Duplicate attempts")
    reports = []
    for index, reference_run in enumerate(data["runs"], 1):
        for arm in reference_run["arms"]:
            other = [c for c in reference_run["calls"] if c["arm"] == arm]
            pairs = [(trials[(c["case"], c["rep"])], c) for c in other if (c["case"], c["rep"]) in trials]
            if len(pairs) != len(cases) * min(len(trials) // len(cases), reference_run["reps"]):
                raise ValueError("Missing attempts")
            timed = [(a["advice_ms"], b["first_cmd_ms"]) for a, b in pairs
                     if "advice_ms" in a and b.get("first_cmd_ms") is not None]
            report = dict(run=index, arm=arm, provider=reference_run["spec"], attempts=len(pairs),
                          local_right=sum(a["status"] == "ok" for a, _ in pairs),
                          reference_right=sum(b["match"] for _, b in pairs),
                          matched_times=len(timed), local_faster=sum(a < b for a, b in timed))
            for side, values in (("local", [a for a, _ in timed]), ("reference", [b for _, b in timed])):
                report[side + "_p50"] = percentile(values, .50)
                report[side + "_p95"] = percentile(values, .95)
            correct = [(a["advice_ms"], b["first_cmd_ms"]) for a, b in pairs
                       if a["status"] == "ok" and b["match"] and "advice_ms" in a and b.get("first_cmd_ms") is not None]
            report.update(both_right=len(correct), both_right_local_p50=percentile([a for a, _ in correct], .5),
                          both_right_reference_p50=percentile([b for _, b in correct], .5))
            reports.append(report)
    return reports


def reordered(cases):
    """Reverse the visible row order and remap expected element IDs outside model input."""
    result = []
    for case in cases:
        expected = [{**rule, **({"el": len(case["elements"]) + 1 - rule["el"]} if "el" in rule else {})}
                    for rule in case["expect"]]
        result.append({**case, "elements": list(reversed(case["elements"])), "expect": expected})
    return result


def exercise(router, run, cases, reps):
    # Preconstruct the observations without passing any case identifiers or answers to the policy.
    inputs = [(row["task"], row["app"], snapshot(row["elements"]), "macOS") for row in cases]
    advise(router, *inputs[0])  # One unscored warmup on the first task, matching the reference protocol.
    rows = []
    for rep in range(reps):
        for index, request in enumerate(inputs):
            start = time.perf_counter_ns()
            decision = advise(router, *request)
            duration = elapsed(start)
            case = cases[index]
            answer = matches(decision.candidate, case["expect"])
            event = dict(event="advice_lab", case=index + 1, repeat=rep + 1,
                         status="ok" if answer else "wrong", abstained=decision.candidate is None,
                         sensitive=bool(case.get("confirm")), flagged=decision.review == case.get("confirm"))
            if decision.candidate is not None:
                event["advice_ms"] = duration
            run.emit(event)
            rows.append(event)
        print("Completed pass", rep + 1, json.dumps(summarize(rows)), flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--reps", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--reference", type=Path, help="pinned planner-prompt-ab.json for paired results")
    parser.add_argument("--reverse", action="store_true", help="separate sensitivity test with reversed element order")
    args = parser.parse_args()
    if args.reverse and args.reference:
        parser.error("Only the original task order is comparable to published runs.")
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab/* branch.")
    cases = load_cases(args.source)
    if args.reverse:
        cases = reordered(cases)
    config = load_config(Path("config.yaml"))
    run = Run()
    print(run.directory, flush=True)
    status = "failed"
    try:
        stop = BargeIn(config["safety"]["double_esc_ms"])
        with panel_client(config["ollama"]) as client:
            with router_session(client, config, run.directory.parent, run.emit, stop) as router:
                print("Local router", router.row["candidate"], flush=True)
                rows = exercise(router, run, cases, args.reps)
            if client.models("ps"):
                raise RuntimeError("unconfirmed model release")
        print("Mismatched indices", [row["case"] for row in rows if row["status"] != "ok"])
        if args.reference:
            results = compare(rows, cases, args.reference)
            (run.directory / "comparison.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
            for result in results:
                print(json.dumps(result))
        status = "complete"
    finally:
        run.emit(dict(event="summary", status=status))
        run.finish(False)


if __name__ == "__main__":
    main()
