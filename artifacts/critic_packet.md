# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3549.449 | 3289.955 | 147.528 | False | True | ok | 1 |

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| ground_ms | 16 | 16 | 466.333 | 166.497 | 1383.868 |

## Setup and control hint audit

The same offline setup passed Windows and isolated Linux checks for
install, restart, settings, simulated upgrade and reversible removal.
Check profile ownership and lock handling before distribution. The
installer is unsigned. The previous-version test used synthetic metadata.

This slice contains the slower of two full preview passes by p95.
Control descriptions resolved without model calls. The longest request
was a display setting. The Linux component comparison covers 34 cases,
including 9 descriptions chosen to exercise the new grammar. Inspect
unseen phrasing and ambiguity before drawing product-level conclusions.

## Grounding

No window crop events recorded.
- Ask previews omit the request, selected app, filter term, labels and destinations.
- Offscreen accessibility previews. Includes routing and opening each required helper. Independent checks and human review excluded. No approval issued.
- Read-only control lookup. Requests, labels, shortcuts, geometry and process IDs omitted.
- Reviewed display preferences. Window, checkbox names and values omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"ask_ground","status":"verified","ground_ms":225.379,"case":11,"abstained":false}
{"event":"views","status":"preview"}
{"event":"ask","status":"preview","ask_ms":510.584}
{"event":"ask_ground","status":"verified","ground_ms":510.857,"case":12,"abstained":false}
{"event":"ask","status":"abstain"}
{"event":"ask_ground","status":"verified","ground_ms":0.345,"case":13,"abstained":true}
{"event":"ask","status":"preview","ask_ms":362.483}
{"event":"ask_ground","status":"verified","ground_ms":362.909,"case":14,"abstained":false}
{"event":"ask","status":"preview","ask_ms":53.131}
{"event":"ask_ground","status":"verified","ground_ms":53.511,"case":15,"abstained":false}
{"event":"ask","status":"preview","ask_ms":449.269}
{"event":"ask_ground","status":"verified","ground_ms":449.681,"case":16,"abstained":false}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +19 -0
file 02   +9 -2
file 03   +113 -0
file 04   +9 -1
file 05   +117 -0
file 06   +37 -0
file 07   +32 -0
file 08   +296 -0
file 09   +95 -0
file 10   +14 -0
file 11   +1 -1
file 12   +20 -10
file 13   +3 -1
file 14   +9 -1
file 15   +6 -2
file 16   +8 -1
file 17   +1 -1
file 18   +241 -0
file 19   +9 -1
file 20   +26 -0
file 21   +139 -0
file 22   +65 -0
file 23   +121 -0
file 24   +57 -0
```
