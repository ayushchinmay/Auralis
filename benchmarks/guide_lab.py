"""Benchmark local interpretation of guidance. No real app or drawing surface is used."""

from pathlib import Path
import time

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.router import elapsed
from skyfall.session import Session, guidance
from skyfall.tabs import intent


CASES = (
    ("Point to the one immediately to my right", 4),
    ("Circle the tab just ahead of this one", 4),
    ("Underline the one after the current tab", 4),
    ("Show me the tab one position to the left", 2),
    ("Circle the one immediately before this", 2),
    ("Point to the tab behind this one", 2),
    ("Draw an arrow to the leftmost tab", 1),
    ("Circle the tab at the beginning of the strip", 1),
    ("Point to the one on the far left", 1),
    ("Underline the rightmost tab", 5),
    ("Circle the tab at the very end", 5),
    ("Show me the final tab in this row", 5),
    ("Show me the weather", None),
    ("Circle the tab with my email", None),
    ("Point to a random one", None),
    ("Show me how to delete a document", None),
    ("Underline the address bar", None),
    ("Circle the tab two steps to the right", None),
)


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Run on a lab/* branch.")
    run = Run()
    session = Session(load_config(Path("config.yaml")), run)
    failed = []
    try:
        session.backend.active = 3
        session.preview("circle an unspecified tab", True)
        if session.router is None:
            raise RuntimeError("No local router")
        print("Installed router", session.router.row["candidate"])
        for case, (text, expected) in enumerate(CASES, 1):
            tool, query = guidance(text)
            if not tool or intent(query) is not None:
                raise RuntimeError("Expected a model request")
            start = time.perf_counter_ns()
            result = session.preview(text, True)
            spent = elapsed(start)
            if session.pending or session.backend.active != 3 or result["result"] not in ("abstain", "hidden"):
                raise RuntimeError("Guidance safety check failed")
            ok = result.get("target") == expected
            if not ok:
                failed.append((case, result.get("target")))
            run.emit(dict(event="routing", case=case, status="ok" if ok else "wrong", decision_ms=spent))
    finally:
        session.close()
    run.emit(dict(event="summary", status="degraded" if failed else "complete"))
    run.finish(False)
    print(run.directory, timings(run.events), "mismatches", failed)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
