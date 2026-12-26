"""Check reviewed HTML files in a real Firefox window on a disposable Linux desktop."""

from contextlib import closing
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import sys
from threading import Event
import time
from unittest.mock import patch

from benchmarks.linux_lab import check, private_x11
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.documents import draft_page
from skyfall.ollama import ProbeError
from skyfall.router import elapsed
from skyfall.session import Session

TASK = ("In TextEdit, write a small HTML page with a heading 'Fish facts' and three bullet points, "
        "save it as fish.html in the osd-compare folder on the Desktop, then open it in Safari.")
CASES = ((TASK, "fish.html", "Fish facts", 3),) * 4 + (
    ('Make a page titled "Night sky" with two facts about stars. Save as stars.html.',
     "stars.html", "Night sky", 2),
    ("Create a page headed 'Soil & water' with 4 tips about watering a garden. Save as garden.html.",
     "garden.html", "Soil & water", 4),
    ("Write a page with heading 'Day hike' and three bullet points about packing. Save as pack.html.",
     "pack.html", "Day hike", 3),
)


class Readback(HTMLParser):
    """Independent structural checks. Do not trust the save receipt or renderer."""
    def __init__(self):
        super().__init__()
        self.stack, self.lines = [], []
        self.lists = self.headings = 0

    def handle_starttag(self, tag, attrs):
        check(tag in "html head meta title style body main h1 ul li".split(), "unexpected tag")
        check(all(k in ("charset", "content", "name", "http-equiv", "lang") for k, _ in attrs), "active attribute")
        if tag == "meta":
            return
        if tag in ("h1", "ul"):
            check(self.stack == ["html", "body", "main"], "wrong container")
            self.headings += int(tag == "h1")
            self.lists += int(tag == "ul")
        if tag == "li":
            check(self.stack == ["html", "body", "main", "ul"], "wrong list")
        if tag in ("h1", "li"):
            self.lines.append("")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        check(self.stack and self.stack.pop() == tag, "unbalanced markup")

    def handle_data(self, data):
        if self.stack and self.stack[-1] in ("h1", "li"):
            self.lines[-1] += data

    @classmethod
    def verify(cls, source, lines):
        parser = cls()
        parser.feed(source)
        parser.close()
        check(not parser.stack and parser.headings == parser.lists == 1 and parser.lines == lines, "HTML readback")


def firefox(api, desktop, uri, lines):
    """Only examine visible content on our disposable display. Match by URI before reading text."""
    role = api.Role
    containers = (role.FRAME, role.PANEL, role.SCROLL_PANE, role.INTERNAL_FRAME)
    def read(node, depth=0):
        if node is None or depth > 10 or not node.get_state_set().contains(api.StateType.SHOWING):
            return False
        kind = node.get_role()
        if kind in containers:
            return any(read(node.get_child_at_index(i), depth+1) for i in range(min(48, node.get_child_count())))
        if kind != role.DOCUMENT_WEB or api.Document.get_document_attribute_value(node, "DocURL") != uri:
            return False
        headings, items = [], []
        def visit(child, level):
            if child is None or level > 6:
                return
            current = child.get_role()
            if current in (role.HEADING, role.LIST_ITEM):
                if child.get_state_set().contains(api.StateType.SHOWING):
                    name = child.get_name()
                    if current == role.HEADING:
                        headings.append(name)
                    else:
                        items.append(name.removeprefix("• "))
            elif current in (role.LIST, role.SECTION, role.LANDMARK, role.PANEL, role.DOCUMENT_WEB):
                for i in range(min(12, child.get_child_count())):
                    visit(child.get_child_at_index(i), level+1)
        visit(node, 0)
        return headings == lines[:1] and items == lines[1:]
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app and app.get_name() == "Firefox":
            for j in range(min(20, app.get_child_count())):
                if read(app.get_child_at_index(j)):
                    return True
    return False


def serve(child):
    """Relay only a fixed sequence of public or synthetic instructions, never arbitrary guest prompts."""
    check(branch().startswith("lab/"), "lab only")
    run = Run()
    print(run.directory.name, flush=True)
    brief_ms = []
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        for index, (task, _, _, _) in enumerate(CASES):
            check(child.stdout.readline(80).strip() == f"page {index}".encode(), "unexpected request")
            start = time.perf_counter_ns()
            try:
                text = draft_page(session, task, Event())
            except ProbeError as exc:
                if str(exc) not in ("invalid_decision", "page_outline", "document_text"):
                    raise
                text = None
            brief_ms.append(elapsed(start))
            child.stdin.write(json.dumps(text).encode("ascii")+b"\n")
            child.stdin.flush()
        line = child.stdout.readline(24576)
        check(line.startswith(b"pages ") and child.wait(timeout=15) == 0, "guest failed")
        rows = json.loads(line[6:])
    probes = [event for event in run.events if event["event"] == "probe"]
    run.finish(False)
    print(json.dumps(dict(brief_ms=brief_ms, probes=probes, rows=rows), allow_nan=False))


def trial(index, panel, desktop, api, children):
    from gi.repository import GLib
    task, filename, heading, count = CASES[index]
    folder = Path.home() / str(index) / "Desktop" / "osd-compare"
    folder.mkdir(mode=0o700, parents=True)
    target = folder / filename
    panel.document_button.invoke()
    dlg = panel.documents
    dlg.page_box.invoke()
    dlg.folder = folder
    dlg.reader.invoke()
    dlg.win.focus_force()
    panel.root.update()
    check(not target.exists() and dlg.name.get() == "Draft" and dlg.browser.get(), "incorrect initial state")

    def relay(_, request, stop):
        check(request == task and not stop.is_set(), "different prompt")
        print("page", index, flush=True)
        text = json.loads(sys.stdin.readline(48004))
        if text is None:
            raise ProbeError("invalid_decision")
        check(type(text) is str and len(text) <= 4000, "invalid relay")
        return text

    polls, unavailable, found = [], [], []

    def tick():
        panel.root.update()
        now = elapsed(start)
        check(now < 45000, "no passing browser readback")
        if not found and (not polls or now-polls[-1] >= 250):
            polls.append(now)
            if target.is_file():
                lines = dlg.text().split("\n")
                try:
                    if firefox(api, desktop, target.as_uri(), lines):
                        Readback.verify(target.read_text(encoding="utf-8"), lines)
                        found.append(elapsed(start))
                except GLib.Error:
                    unavailable.append(now)
        time.sleep(.005)

    def pump():
        while dlg.busy:
            tick()
        panel.root.update()

    with patch("skyfall.document_dialog.draft_page", relay):
        start = time.perf_counter_ns()
        dlg.task.set(task)
        dlg.generate.invoke()
        pump()
        generated = elapsed(start)
        if not dlg.text():
            check(not list(folder.iterdir()) and not dlg.review, "decline saved data")
            dlg.close()
            return dict(declined=True, draft_ms=generated)
        check(dlg.target() == filename and not target.exists(), "filename")
        dlg.inspect.invoke()
        pump()
        check(dlg.review and dlg.review.browser and not list(folder.iterdir())
              and dlg.save["state"] == "disabled" and not dlg.accept.get(), "missing review")
        dlg.accept_box.invoke()
        dlg.win.focus_force()
        panel.root.update()
        dlg.save.invoke()
        pump()
        panel_ms = elapsed(start)
        check(dlg.store.verified and dlg.store.process and dlg.saved == dlg.text(), "save or launch failed")
        children.append(dlg.store.process)
        while not found:
            tick()
        lines = dlg.text().split("\n")
        print("page", index, "poll", polls[-1], "readback", found[0], "lines", len(lines), file=sys.stderr, flush=True)
        check(list(folder.iterdir()) == [target], "extra files")
        dlg.close()
        return dict(draft_ms=generated, panel_ms=panel_ms, observed_ms=polls[-1], read_ms=found[0],
                    polls=polls, unavailable=unavailable, heading=lines[0] == heading,
                    items=len(lines)-1, exact=True, uri=True, visible=True)


def main():
    if (sys.platform != "linux" or os.getuid() == 0 or not branch().startswith("lab/")
            or sys.argv[1:] != ["--pipe"]
            or any(line.split(":")[0].strip() != "lo" for line in Path("/proc/net/dev").read_text().splitlines()[2:])):
        raise SystemExit("Requires an unprivileged lab guest with a private network and fixed pipe.")
    with private_x11():
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        import tkinter as tk
        from skyfall.panel import Panel
        os.environ.update(MOZ_ACCESSIBILITY_ATSPI="1", GNOME_ACCESSIBILITY="1")
        desktop = Atspi.get_desktop(0)
        children, run = [], Run()
        with closing(Session(load_config(Path("config.yaml")), run)) as session:
            panel = Panel(tk.Tk(), session)
            panel.root.update()
            try:
                rows = [trial(i, panel, desktop, Atspi, children) for i in range(len(CASES))]
                panel.close()
            finally:
                for proc in reversed(children):
                    if proc.poll() is None:
                        proc.terminate()
                    proc.wait(timeout=6)
        run.finish(False)
        check(sum(e == {"event": "document", "status": "verified"} for e in run.events)
              == sum("declined" not in r for r in rows), "missing successful save")
    print("pages", json.dumps(rows, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
