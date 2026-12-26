# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

No model was requested for these deterministic overlays or viewer actions.

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| tree_ms | 48 | 48 | 165.148 | 0.151 | 0.2 |
| action_ms | 48 | 48 | 196.019 | 9.276 | 13.257 |

## Walkthrough audit

The timing table and run slice come from the packaged Windows UI Automation
viewer. A separate inactive WPF desktop verified two native tour layers,
cancellation, an obstructed target and zero control changes.

In the Linux guest, 36 of 36 simulated interruptions stopped the tour
before the second overlay. Median dismissal took 3.231 ms and p95 took
4.501 ms. This includes Xvfb event injection and independent window
removal checks. It excludes hardware input and physical display latency.

Across nine selected active sequences SkyFall stopped on the first input
in 9 cases. Freefall's drive policy did so in 5. Four cases were
variations of pointer motion. Consider accidental movement when reviewing
this policy. See the [cases and method](../docs/benchmarks.md#paired-stop-decisions)
for the isolated arbiter comparison. No paired Skydive stop trace was available.

## Grounding

No window crop events recorded.
- Verified Windows UIA fixture actions — 48
- Native fixture passed password, overlay, double-Esc and mouse cancellation checks.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"uia","status":"ok","step":38,"tree_ms":0.091,"action_ms":7.938}
{"event":"uia","status":"ok","step":39,"tree_ms":0.168,"action_ms":9.276}
{"event":"uia","status":"ok","step":40,"tree_ms":0.117,"action_ms":8.838}
{"event":"uia","status":"ok","step":41,"tree_ms":0.277,"action_ms":8.562}
{"event":"uia","status":"ok","step":42,"tree_ms":0.137,"action_ms":8.024}
{"event":"uia","status":"ok","step":43,"tree_ms":0.16,"action_ms":12.363}
{"event":"uia","status":"ok","step":44,"tree_ms":0.187,"action_ms":9.948}
{"event":"uia","status":"ok","step":45,"tree_ms":0.168,"action_ms":9.031}
{"event":"uia","status":"ok","step":46,"tree_ms":0.122,"action_ms":7.605}
{"event":"uia","status":"ok","step":47,"tree_ms":0.151,"action_ms":10.028}
{"event":"uia","status":"ok","step":48,"tree_ms":0.17,"action_ms":10.571}
{"event":"native_guards","status":"ok"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +1 -0
file 02   +37 -0
file 03   +35 -0
file 04   +12 -0
file 05   +168 -0
file 06   +114 -0
file 07   +122 -0
file 08   +84 -0
file 09   +34 -0
file 10   +121 -0
file 11   +47 -0
file 12   binary
file 13   +38 -0
file 14   +1 -1
file 15   +59 -6
file 16   +6 -3
file 17   +55 -2
file 18   +13 -2
file 19   +35 -0
file 20   +3 -1
file 21   +20 -0
file 22   +34 -4
file 23   +82 -44
file 24   +20 -4
file 25   +3 -0
file 26   +21 -1
file 27   +105 -0
file 28   +2 -1
file 29   +176 -0
```
