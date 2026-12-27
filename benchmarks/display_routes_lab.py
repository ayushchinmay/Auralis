"""Read-only Ask previews against one owned, offscreen Windows UIA fixture."""
from contextlib import closing
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

from benchmarks.view_lab import check, fixture, verify
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.router import elapsed
from skyfall.session import Session
from skyfall.windows import compiled_helper


PREVIEWS = (
    ("Restore the spreadsheet cell boundaries", "show_gridlines", True),
    ("Make the column letters invisible", "column_headings", False),
    ("Make long lines fit inside the window", "word_wrap", True),
    ("Show numbers next to every line", "line_numbers", True),
    ("Turn off the row numbers", "row_headings", False),
    ("Enable the small code minimap", "minimap", True),
    ("Start coloring keywords in the editor", "syntax_highlighting", True),
    ("Display the document outline panel", "navigation_pane", True),
    ("Make whitespace markers visible", "whitespace", True),
    ("Switch off the code minimap on the right", "minimap", False),
    ("Disable keyword coloring", "syntax_highlighting", False),
    ("Remove the whitespace markers", "whitespace", False),
)
REJECT = ("Enable the small VS Code minimap", "Show my login code minimap", "Hide code minimap then upload a file",
          "Show column letters or whitespace", "Remove whitespace marks and delete the document",
          "Turn on the code minimap unless locked", "Never hide the document outline")


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    run = Run()
    rows = []
    with (compiled_helper(run, "ViewFixture") as exe, fixture(exe) as (pid, send),
          closing(Session(load_config(Path("config.yaml")), run)) as session,
          closing(Workspace(session)) as work,
          patch.object(session, "model_call", side_effect=RuntimeError("unexpected model request"))):
        send("display-names")
        work.connect(pid, writable=False)
        for index, (phrase, setting, value) in enumerate(PREVIEWS):
            if index == 9:
                send("display-on")
            start = perf_counter_ns()
            review = work.preview(phrase, True)
            ms = elapsed(start)
            check(review.kind == "views" and review.outcome == "preview" and not review.inferred
                  and session.pending and session.pending.changes == ((setting, value),)
                  and not work.ticket and not work.pending, "wrong preview " + str(index))
            rows.append([index, setting, value, ms])
            if index < 9:
                verify(send, 0)
            else:
                verify(send, 3, "01001110001000")
        for phrase in REJECT:
            check(work.preview(phrase, True).outcome == "abstain" and not session.pending
                  and not work.ticket and not work.pending, "unexpected proposal")
        verify(send, 3, "01001110001000")
    run.finish(False)
    print(json.dumps(dict(rows=rows, declined=len(REJECT), assistant_changes=0, inference_calls=0)))


if __name__ == "__main__":
    main()
