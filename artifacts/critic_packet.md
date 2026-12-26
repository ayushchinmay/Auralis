# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

No model was requested for these deterministic lookups or viewer actions.

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| tree_ms | 48 | 48 | 152.601 | 0.15 | 0.276 |
| action_ms | 48 | 48 | 183.109 | 9.815 | 13.033 |

## Positional grounding audit

The timing table and run slice cover a separate 48-step Windows viewer
on an inactive desktop. The WPF fixture checked refusal on duplicates,
binding the left and right controls, two native layers, dismissal on a
reference change and obstruction in the same window.

The Linux comparison repeats 24 prompts with three sets of labels.
SkyFall matched 48/57 targets, missed 9 shorter labels and declined 15/15
negative cases. Freefall's accessibility matcher matched 44/57,
returned 13 other targets and declined 6/15 negatives. On the six
upstream cases SkyFall scored 5/6 and Freefall scored 6/6. The
editable field remains excluded. Review whether the refusal rules
and the high share of repeated names represent actual user tasks.

SkyFall lookup took 5.7625 ms median and 7.028 ms p95. The baseline
used in-memory data. Only compare decisions. The guest checked 12
click-through layers, six stale group dismissals and three two-step
walkthroughs. There were no fixture clicks during these lookups.
See the [method and limitations](../docs/benchmarks.md#finding-controls-by-position).

## Grounding

No window crop events recorded.
- Verified Windows UIA fixture actions — 48
- Native fixture passed password, overlay, double-Esc and mouse cancellation checks.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"uia","status":"ok","step":38,"tree_ms":0.155,"action_ms":11.503}
{"event":"uia","status":"ok","step":39,"tree_ms":0.117,"action_ms":9.896}
{"event":"uia","status":"ok","step":40,"tree_ms":0.151,"action_ms":10.915}
{"event":"uia","status":"ok","step":41,"tree_ms":0.192,"action_ms":9.647}
{"event":"uia","status":"ok","step":42,"tree_ms":0.148,"action_ms":8.932}
{"event":"uia","status":"ok","step":43,"tree_ms":0.204,"action_ms":11.958}
{"event":"uia","status":"ok","step":44,"tree_ms":0.14,"action_ms":10.423}
{"event":"uia","status":"ok","step":45,"tree_ms":0.172,"action_ms":8.983}
{"event":"uia","status":"ok","step":46,"tree_ms":0.194,"action_ms":9.631}
{"event":"uia","status":"ok","step":47,"tree_ms":0.215,"action_ms":8.771}
{"event":"uia","status":"ok","step":48,"tree_ms":0.104,"action_ms":7.912}
{"event":"native_guards","status":"ok"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +25 -3
file 02   +54 -0
file 03   +284 -0
file 04   +62 -0
file 05   +44 -2
file 06   +115 -0
file 07   +33 -0
file 08   +1 -1
file 09   +113 -3
file 10   +67 -2
file 11   +3 -3
file 12   +43 -18
file 13   +45 -2
file 14   +172 -0
file 15   +21 -5
file 16   +2 -2
file 17   +3 -1
file 18   +1 -1
file 19   +6 -1
file 20   +141 -0
```
