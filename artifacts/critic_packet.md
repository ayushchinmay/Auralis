# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3882.842 | 3628.053 | 134.939 | False | True | ok | 1 |

## Ownership audit

The Windows router remained resident during 100 rejected admissions
from another process. A Linux synthetic owner also blocked 100 attempts.
Both allowed 100 subsequent acquisitions after normal release.
Median refusal took under 0.03 ms on both systems. Check the remaining
risks of an orphaned daemon or a separate network namespace. A test
worker exited abruptly with no model loaded. The subsequent acquisition
proves only that the OS reservation was released.
[Evidence](../docs/slot-evidence.json)

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3882.842,"probe_ms":134.939,"load_ms":3628.053,"schema_ok":true,"vram_spill":false,"selected_model":1}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +10 -1
file 02   +86 -0
file 03   +33 -0
file 04   +18 -0
file 05   +50 -0
file 06   +1 -1
file 07   +2 -2
file 08   +61 -3
file 09   +1 -0
file 10   +3 -3
file 11   +4 -5
file 12   +3 -3
file 13   +124 -0
```
