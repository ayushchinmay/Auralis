"""Local ARIA link fixtures for the private Chrome desktop."""
from math import isfinite
from statistics import median
import time

from benchmarks.linux_lab import check

PAGE = """<!doctype html><html lang=en><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>OCU test ready</title>
<style>body{font:18px sans-serif;margin:24px}a,button,input{font:inherit;padding:8px;margin:6px}
a{display:inline-block}section{margin:8px;padding:9px;border:1px solid #888}</style>
<div role=tablist><button id=build role=tab aria-controls=panel aria-selected=true>Build</button>
<button id=plan role=tab aria-controls=hidden aria-selected=false>Plan</button></div>
<div id=panel role=tabpanel aria-labelledby=build>
<section role=group aria-label="Resources"><a href="#docs">Docs</a><button>Docs</button></section>
</div>
<div role=tabpanel aria-labelledby=plan id=hidden hidden><a href="#plan">Docs</a></div>
<div role=tablist><button id=review role=tab aria-selected=true aria-controls=notes>Review</button></div>
<div id=notes role=tabpanel aria-labelledby=review>
<section role=group aria-label="Resources"><a href="#notes">Docs</a><input type=password aria-label="Guide"></section>
</div>
<div role=tablist><button id=latest role=tab aria-selected=true>Latest</button></div>
<div role=tabpanel aria-labelledby=latest>
<section role=group aria-label="Resources"><a href="#latest">Docs</a></section>
</div>
<div role=tablist><button id=more role=tab aria-selected=true aria-controls="notes panel">More</button></div>
<section role=group aria-label="Tools"><a href="#guide">Guide</a></section>
<script>
let touched=false, phase=0;
for (const e of ['click','input','keydown','hashchange']) addEventListener(e,()=>{
    touched=true; document.title='Unexpected action';
},true);
setInterval(()=>{
    if(touched) return;
    const tab=document.getElementById('build');
    if (++phase % 4 === 1) tab.removeAttribute('aria-controls');
    else if (phase % 4 === 3) tab.setAttribute('aria-controls','notes');
    else tab.setAttribute('aria-controls','panel');
    document.title='OCU test ready '+phase+' '+Date.now();
},2500);
</script></html>"""


def exercise(session, phase, layers):
    rows = []

    def find(query, expected):
        phase()
        session.discard()
        deadline = time.monotonic()+.8
        while layers():
            check(time.monotonic() < deadline, "previous hint")
            time.sleep(.005)
        start = time.monotonic()
        result = session.preview(query, True)
        ms = round(1000*(time.monotonic()-start), 3)
        check(result.get("scoped") and result["result"] == expected,
              f"case {len(rows)} expected {expected}, got {result['result']}")
        if expected == "scheduled":
            while not session.backend.showing():
                check(time.monotonic()-start < 2, f"hint {len(rows)} never drew")
                time.sleep(.005)
        positions = layers()
        check(len(positions) == int(expected == "scheduled"), "wrong overlay count")
        check(not session.pending and not session.router and not session.fallback_request, "unexpected plan")
        rows.append([expected, ms, round(1000*(time.monotonic()-start), 3)])
        return positions[0] if positions else None

    def active():
        deadline = time.monotonic()+6
        while time.monotonic() < deadline:
            number, stamp = phase()
            if number and not number % 2 and time.time_ns()/1e6 - stamp < 300:
                return number
            time.sleep(.01)
        raise RuntimeError("no active interval")

    build = "Docs link in Resources group on Build tab"
    review = "Docs link in Resources group on Review tab"
    find("Guide link in Tools group", "scheduled")
    find("Docs link in Resources group", "ambiguous")
    for query in ("Docs link in Resources group on Plan tab",
                  "Docs link in Resources group on Latest tab",
                  "Docs link in Resources group on More tab",
                  "Docs link in Tools group on Review tab",
                  "Guide link in Resources group on Review tab",
                  "Docs button in Resources group on Review tab"):
        find(query, "missing")
    active()
    for _ in range(3):
        upper = find(build, "scheduled")
        lower = find(review, "scheduled")
        check(lower-upper > 55, "wrong link row")
    find("Docs button in Resources group on Build tab", "scheduled")
    delays = {}
    for _ in range(2):
        number = active()
        check(find(build, "scheduled") == upper, "unexpected starting row")
        deadline = time.monotonic()+3.4
        gone = None
        while time.monotonic() < deadline:
            changed, stamp = phase()
            if not layers():
                if gone is None:
                    gone = time.time_ns()/1e6
            else:
                check(gone is None, "hint reappeared")
            if gone is not None and changed != number:
                break
            time.sleep(.002)
        check(gone is not None and changed == number+1, "mutation")
        delay = round(gone-stamp, 3)
        check(-2 <= delay < 650, f"unexpected dismissal delay {delay}")
        if changed % 4 == 1:
            delays["removed"] = delay
            find(build, "missing")
        else:
            delays["reassigned"] = delay
            check(find(build, "scheduled") == lower, "wrong reassigned link")
        check(find(review, "scheduled") == lower, "wrong unchanged link")
    session.discard()
    check(len(delays) == 2, "missing relation test")
    check(not any("href" in str(row) or "Resources" in str(row) or "#notes" in str(row)
                  for row in session.run.events), "page data in audit")
    return dict(rows=rows, removal_ms=delays)


def score(runs):
    check(len(runs) == 3, "expected three profiles")
    times, delays = [], []
    for run in runs:
        rows = run["rows"]
        changes = run["removal_ms"]
        check(set(changes) == {"removed", "reassigned"} and all(-2 <= t < 650 for t in changes.values()),
              "dismissal")
        delays.extend(changes.values())
        check(len(rows) == 21 and all(isfinite(a) and isfinite(b) and 0 < a <= b for _, a, b in rows), "timing")
        states = [row[0] for row in rows]
        check(states[:15] == ["scheduled", "ambiguous"] + ["missing"]*6 + ["scheduled"]*7, "initial checks")
        # Either mutation can occur first depending on startup time.
        check(states[15:] in (["scheduled", "missing"] + ["scheduled"]*4,
                              ["scheduled"]*4 + ["missing", "scheduled"]), "mutation checks")
        times.extend(r[2] for r in rows[8:14])
    return dict(warm_ms=round(median(times), 4), slowest_ms=max(times), max_dismiss_ms=max(delays))
