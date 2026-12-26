# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 4323.304 | 4033.573 | 165.706 | False | True | ok | 1 |

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| ground_ms | 16 | 16 | 488.628 | 368.193 | 1457.806 |

## Windows helper audit

This slice is the first prepared pass. Across four passes all 64
preview checks passed. Mean opening time for the ink helper fell
from 484 to 287 ms. The first AI control hint still averaged 1,429 ms
with preparation. Review temporary file trust, cancellation and
compiler contention before enabling wider reuse. No competitor ran.

## Grounding

No window crop events recorded.
- Ask previews omit the request, selected app, filter term, labels and destinations.
- Offscreen accessibility previews. Includes routing and opening each required helper. Independent checks and human review excluded. No approval issued.
- Read-only control lookup. Requests, labels, shortcuts, geometry and process IDs omitted.
- Reviewed display preferences. Window, checkbox names and values omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"ask_ground","status":"verified","ground_ms":102.763,"case":11,"abstained":false}
{"event":"views","status":"preview"}
{"event":"ask","status":"preview","ask_ms":510.517}
{"event":"ask_ground","status":"verified","ground_ms":510.73,"case":12,"abstained":false}
{"event":"ask","status":"abstain"}
{"event":"ask_ground","status":"verified","ground_ms":0.375,"case":13,"abstained":true}
{"event":"ask","status":"preview","ask_ms":367.714}
{"event":"ask_ground","status":"verified","ground_ms":368.193,"case":14,"abstained":false}
{"event":"ask","status":"preview","ask_ms":67.23}
{"event":"ask_ground","status":"verified","ground_ms":67.645,"case":15,"abstained":false}
{"event":"ask","status":"preview","ask_ms":513.397}
{"event":"ask_ground","status":"verified","ground_ms":513.816,"case":16,"abstained":false}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +7 -1
file 02   +9 -3
file 03   +71 -0
file 04   +28 -0
file 05   +16 -0
file 06   +140 -0
file 07   +8 -0
file 08   +1 -1
file 09   +1 -1
file 10   +18 -2
file 11   +80 -4
file 12   +116 -0
```
