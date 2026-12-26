"""Offline label review tests. The only target is our synthetic control fixture."""

import argparse
from pathlib import Path
from unittest.mock import patch

from skyfall.audit import Run, branch, timings
from skyfall.config import load_config
from skyfall.finder import WindowsFinder, open_finder
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.windows import compiled_helper, helper_process


CASES = (
    ("circle the paper output", "Print"),
    ("where can I store my changes", "Save..."),
    ("point to app preferences", "Settings"),
    ("underline the command to reverse my last edit", "Undo"),
    ("what enlarges the view", "Zoom in"),
    ("where do I look something up", "Search"),
    ("show me the document in vertical orientation", "Portrait"),
    ("draw an arrow to the alignment guides", "Grid"),
    ("what is the forecast", None),
    ("show me the audio mixer", None),
)


def check(value, reason):
    if not value:
        raise RuntimeError(reason)


def exercise(session, fixture, receive, ai):
    def send(command):
        fixture.stdin.write((command + "\n").encode())
        fixture.stdin.flush()
        return receive()

    def review(text):
        check(session.preview(text, False)["result"] == "missing", "expected direct miss")
        return session.review_labels(session.fallback_request)

    with patch.object(session, "_infer") as model:
        menu = review("paper output")
        names = [item.text for item in menu.labels]
        check("Print" in names and "Portrait" in names, "usable controls")
        check(not {"Name", "Password", "Export", "Disabled", "Hidden", "Recipient"} & set(names),
              "ineligible control in review")
        session.discard()
        try:
            session.analyze_labels(menu, approved=True)
        except ProbeError as exc:
            check(str(exc) == "control_stale", "wrong response to discard")
        else:
            raise RuntimeError("discarded labels reused")
        model.assert_not_called()
        for change in ("move", "duplicate"):
            menu = review("paper output")
            model.return_value = next(item for item in menu.labels if item.text == "Print")
            check(send(change) == "ok", "fixture mutation")
            result = session.analyze_labels(menu, approved=True)
            check(result["result"] == "stale" and not result["label"], "target not invalidated")
            check(send("restore") == "ok", "fixture restore")
    if ai:
        wrong = []
        for index, (task, expected) in enumerate(CASES, 1):
            menu = review(task)
            result = session.analyze_labels(menu, approved=True)
            ms = session.run.events[-1]["lookup_ms"]
            ok = (result["result"] == "abstain" if expected is None
                  else result["label"] == expected and result["result"] == "hidden")
            if not ok:
                wrong.append(index)
            session.run.emit(dict(event="label_lab", status="verified" if ok else "wrong", lookup_ms=ms))
        print("Mismatches", wrong)
    check(send("count") == "0" and not session.pending and not session.hints, "unexpected effect")
    return not ai or not wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab/* branch.")
    run = Run()
    session = Session(load_config(Path("config.yaml")), run)
    status = "failed"
    try:
        with compiled_helper(run, "ControlFixture") as path, helper_process(path) as (app, ready):
            check(ready() == "ready", "fixture")
            with open_finder(run, app.pid) as production:
                check(production.find("any", "paper output").state == "missing", "production miss")
                check(not production.choices(), "production must exclude offscreen controls")
            # This build confines partial matches and review list elements to offscreen controls.
            # Partial matches cannot be displayed. The separate drawing checks stay active.
            with (compiled_helper(run, "ControlBridge", offscreen_controls=True) as program,
                  helper_process(program, str(app.pid), "0") as (child, reply)):
                check(reply() == "ready", "review helper")
                session.finding, session.pid = True, app.pid
                session.backend = WindowsFinder(child, reply)
                status = "complete" if exercise(session, app, ready, args.ai) else "degraded"
    finally:
        session.close()
        run.emit(dict(event="summary", status=status))
        run.finish(False)
        print(run.directory, status, timings(run.events))
    return int(status != "complete")


if __name__ == "__main__":
    raise SystemExit(main())
