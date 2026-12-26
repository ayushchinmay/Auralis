# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | - | - | - | - | - | missing | - |
| reflex_router | 2 | - | - | - | - | - | missing | - |
| reflex_router | 3 | 69296.848 | 39039.461 | 149.562 | False | True | ok | 3 |

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| generate_ms | 20 | 20 | 179.696 | 189.749 | 234.436 |
| decision_ms | 20 | 20 | 202.471 | 219.932 | 262.928 |
| tree_ms | 15 | 15 | 137.835 | 0.096 | 137.835 |
| action_ms | 15 | 15 | 169.015 | 9.884 | 169.015 |
| end_to_end_ms | 15 | 15 | 377.822 | 217.773 | 377.822 |

End-to-end samples include only expected, verified button actions.
Abstentions and mismatches count in routing accuracy. Model load precedes the sample.

## Grounding

No desktop pixels captured. No AT-SPI reads.
- Verified Windows UIA fixture actions — 15
- Native fixture passed password, overlay, double-Esc and mouse cancellation checks.
- Accessibility tree fixture hits — 0
- Shortcut fixture hits — 0
- ROI fixture hits — 0
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"uia","status":"ok","step":12,"tree_ms":0.09,"action_ms":9.689,"end_to_end_ms":242.335}
{"event":"routing","status":"ok","case":15,"generate_ms":194.162,"decision_ms":232.478}
{"event":"routing","status":"ok","case":16,"generate_ms":218.404,"decision_ms":233.093}
{"event":"uia","status":"ok","step":13,"tree_ms":0.105,"action_ms":11.396,"end_to_end_ms":217.773}
{"event":"routing","status":"ok","case":17,"generate_ms":177.308,"decision_ms":206.206}
{"event":"uia","status":"ok","step":14,"tree_ms":0.088,"action_ms":12.131,"end_to_end_ms":248.232}
{"event":"routing","status":"ok","case":18,"generate_ms":189.543,"decision_ms":235.943}
{"event":"uia","status":"ok","step":15,"tree_ms":0.1,"action_ms":9.884,"end_to_end_ms":187.577}
{"event":"routing","status":"ok","case":19,"generate_ms":175.57,"decision_ms":177.499}
{"event":"routing","status":"ok","case":20,"generate_ms":234.436,"decision_ms":262.928}
{"event":"native_guards","status":"ok"}
{"event":"summary","status":"complete"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +1 -0
file 02   +54 -11
file 03   +48 -0
file 04   +44 -8
file 05   +14 -0
file 06   +2 -2
file 07   +308 -0
file 08   +1 -1
file 09   +42 -2
file 10   +20 -3
file 11   +33 -16
file 12   +174 -0
file 13   +133 -0
file 14   +1 -0
file 15   +154 -0
file 16   +52 -0
```
