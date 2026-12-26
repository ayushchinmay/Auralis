# Open Computer Use critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Control state captions in 0.36.0

The Windows private desktop fixture checked seven UI Automation states.
Off, on and mixed checkboxes and selected and unselected tabs and radio
buttons showed the expected captions. Each change cleared the overlay
within a 500 ms test limit, measured from the request to change the
fixture. Separate checks covered unknown labels, uncertain matches and a
numbered AI suggestion. Normalized exact names use a fixed display list.
20 warm menu lookups took 199.244 ms median and 223.769 ms p95.

In an isolated X11 guest, both GTK checkbox states matched the accessibility
tree. The visible guide disappeared 44.56 and 44.60 ms after asking the
fixture to toggle. GTK warned about a missing theme icon. The test checks
accessibility state and dismissal, not the appearance of the GTK checkmark.
Three-step walkthroughs preserved focus. Nine motion, button and Escape
interruptions each stopped the sequence. Small samples do not set latency
guarantees. A slow or inaccurate provider can still cause stale hints.

The packaged Linux build repeated the paired matcher test across three
synthetic development grids. Open Computer Use matched 57 targets and
correctly refused 15 ambiguous or missing requests (72/72). The pinned
Freefall matcher matched 44 targets, picked 13 wrong targets, refused
six correctly and made nine false matches (50/72). On the six upstream
cases Freefall scored 6/6 and Open Computer Use scored 5/6 because the
editable search field is excluded. Live AT-SPI lookup took 6.439 ms
median and 7.909 ms p95. Only Open Computer Use lookup was timed.
The reference received a projection of the same tree. All twelve
overlay checks passed with zero fixture actions. See the [paired
rows](../docs/caption-evidence.json) and [offline scorer](../benchmarks/compare_grounding.py).
This compares a single Freefall matcher. It excludes model routing,
end-to-end product use, and Skydive.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +6 -2
file 02   +2 -2
file 03   +19 -0
file 04   +3 -3
file 05   +5 -4
file 06   +2 -1
file 07   +3 -3
file 08   +32 -0
file 09   +4 -1
file 10   +6 -6
file 11   binary
file 12   +1 -1
file 13   +1 -1
file 14   +1 -1
file 15   +54 -8
file 16   +59 -2
file 17   +22 -1
file 18   +43 -12
file 19   +1 -1
file 20   +27 -2
```
