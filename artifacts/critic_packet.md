# Open Computer Use critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Cursor motion in 0.32

All four modes drew the same ring. Each column gives the median of three
trials in milliseconds. The Windows fixture times a passive layer from
creation through the final UpdateLayeredWindow call and window display.
The Linux fixture times a warm request through AT-SPI lookup, GTK drawing
and polling for completion in a private Xvfb display. These are different
measurement boundaries. Neither measures physical monitor refresh.

| Fixture | Slow | Standard | Fast | Instant |
| --- | ---: | ---: | ---: | ---: |
| Windows offscreen | 992 | 662 | 352 | 6 |
| Linux X11 | 1003.9 | 685.5 | 366.3 | 33.4 |

The Windows fixture checked click-through and forced target invalidation.
Dismissal took 7–45 ms. Instant completed in its first rendered frame in
all three runs. A separate inactive desktop checked actual UIA hints and
obstruction. The test waits for completed strokes, replacing the original
fixed 340 ms wait that sampled a ring mid-draw. In Linux the panel covered
the edge of a target during the first test. The exposure check refused it.
The fixture now keeps the panel beside the target. Movement, Escape and a
button press each stopped an active walkthrough three times out of three.
No later hint or action occurred. The completion check treats a drawing
still in progress as cancellable.

Reproduce on lab branches with `python -m benchmarks.ink_lab` on Windows
and `python3 -m benchmarks.linux_lab --trials 4` followed by
`python3 -m benchmarks.tour_lab --trials 3` in the isolated Linux guest.
These synthetic timings cannot be compared directly with a competitor's
model reaction time.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +1 -0
file 02   +11 -1
file 03   +12 -0
file 04   +2 -2
file 05   +32 -2
file 06   +13 -5
file 07   +3 -3
file 08   +1 -0
file 09   +31 -0
file 10   binary
file 11   +9 -7
file 12   +1 -1
file 13   +1 -1
file 14   +1 -1
file 15   +36 -0
file 16   +5 -1
file 17   +24 -7
file 18   +16 -6
file 19   +1 -1
file 20   +4 -4
file 21   +1 -0
file 22   +5 -0
file 23   +2 -2
file 24   +23 -10
file 25   +2 -2
file 26   +63 -2
file 27   +2 -2
file 28   +3 -3
file 29   +1 -1
file 30   +3 -2
file 31   +34 -0
file 32   +2 -1
```
