# Open Computer Use critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Cursor captions, app guides and wake phrases in 0.35.0

In a synthetic Windows menu, 20 warm lookups including UI Automation
had a median of 165.91 ms and p95 of 188.785 ms. Reading the path alone
took 0.2305 ms at the median. No clicks or menu openings were requested.
Nine edge and interior placements kept the caption inside the test area
and clear of the target. A private desktop tested dismissal and obstruction.
Fast Windows strokes ended in 345–354 ms across three trials. Instant
rendered a complete first frame in each trial. These times exclude model
loading. The demo uses scripted captions and synthetic notes.

The Linux X11 fixture verified click-through, renamed targets and all
four speeds. Nine interruptions by motion, Escape or a button dismissed
a three-step tour in 2.79–10.431 ms. No application action was taken.

The offline Windows recognizer passed 16 synthetic wake cases and 28
command cases. These separate tests used two synthetic speakers and no
live microphone. They do not establish real-room false activation rates
or end-to-end speech latency. Guide tests covered local lookup across 100
profiles and simulated browser approval. Vendor apps, versions, custom
bindings and real search results were outside this test.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +2 -0
file 02   +33 -7
file 03   +2 -2
file 04   +31 -6
file 05   +3 -3
file 06   +1 -0
file 07   +22 -0
file 08   +21 -2
file 09   +22 -6
file 10   +1 -1
file 11   +1 -1
file 12   +1 -1
file 13   +9 -1
file 14   +25 -4
file 15   +58 -20
file 16   +5 -4
file 17   +14 -0
file 18   +15 -6
file 19   +41 -6
file 20   +22 -3
file 21   +13 -0
file 22   +28 -2
file 23   +6 -3
```
