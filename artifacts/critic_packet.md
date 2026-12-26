# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 4125.373 | 3872.435 | - | False | - | control_cancelled | - |
| reflex_router | 1 | 4541.32 | 4286.13 | 132.431 | False | True | ok | 1 |
| reflex_router | 1 | 4818.267 | 4534.343 | 150.039 | False | True | ok | 1 |
| reflex_router | 1 | 4498.239 | 4223.985 | 151.356 | False | True | ok | 1 |
| reflex_router | 1 | 4694.853 | 4418.517 | 130.16 | False | True | ok | 1 |
| reflex_router | 1 | 4777.98 | 4507.693 | 136.013 | False | True | ok | 1 |
| reflex_router | 1 | 4316.394 | 4051.263 | 150.975 | False | True | ok | 1 |

## Interruption audit

Both builds used one local router. All six cancellation checks per
build left the synthetic Windows app unmodified. No guide was drawn
and no pending action remained. The final fresh request found the
expected control. Seven hidden results are expected for this offscreen
fixture. The first probe in this packet ended early by design.

For five warm requests, median stop to desktop return fell from
374.957 ms to 1.137 ms. The slowest new return took 11.281 ms.
The server reported no resident models after a median of
129.807 ms. The clock starts at an event during a real response
wait. It excludes physical input detection and repaint.

One cold cancellation returned in 7.71 ms, down from 4710.551 ms.
The first load still finished. Release took 4180.71 ms from the stop.
Review the gap between return and unload. Preserve the lock during
that interval and reject further AI work. A separate panel test
confirmed a new direct preview survived a late model reply.

The Linux lab verified seven click-through hints and zero activations.
Motion during a model wait returned in 10.419 ms compared with 603.548 ms
in the previous build. A visible hint cleared in 1.557 ms. These are
single observations. The isolated test pipe waits for the host after
the timer ends. Competitor interruption timings are unavailable.
See the [measurement limits](../docs/benchmarks.md#interrupting-local-inference).

## Grounding

No window crop events recorded.
- Read-only control lookup. Requests, labels, shortcuts, geometry and process IDs omitted.
- Read-only numbered hints. Control labels, window identity and positions omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"control","status":"hidden"}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":4498.239,"probe_ms":151.356,"load_ms":4223.985,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"tour","status":"interrupted"}
{"event":"control","status":"hidden"}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":4694.853,"probe_ms":130.16,"load_ms":4418.517,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"tour","status":"interrupted"}
{"event":"control","status":"hidden"}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":4777.98,"probe_ms":136.013,"load_ms":4507.693,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"tour","status":"interrupted"}
{"event":"control","status":"hidden"}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":4316.394,"probe_ms":150.975,"load_ms":4051.263,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"control","status":"hidden"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +9 -3
file 02   +61 -0
file 03   +129 -0
file 04   +4 -0
file 05   +36 -0
file 06   +53 -0
file 07   +48 -6
file 08   +416 -0
file 09   +30 -0
file 10   +1 -1
file 11   +5 -1
file 12   +7 -4
file 13   +81 -0
file 14   +4 -1
file 15   +95 -4
file 16   +11 -3
file 17   +3 -2
file 18   +6 -2
file 19   +3 -2
file 20   +42 -14
file 21   +3 -2
file 22   +3 -2
file 23   +290 -0
file 24   +1 -0
```
