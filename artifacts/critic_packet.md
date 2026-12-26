# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3628.284 | 3376.885 | 158.146 | False | True | ok | 1 |

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| tree_ms | 48 | 48 | 163.6 | 0.149 | 0.225 |
| action_ms | 48 | 48 | 200.725 | 9.681 | 12.103 |

## Fixture scope

Two local Windows runs of the 0.15.0 package are combined here. The
first used an isolated UI Automation viewer. The second used generated
photos in temporary folders. All six photo batches passed the independent
readback and restored the originals. Human review and model setup are
outside the photo timings. See the [published-task comparison](../docs/benchmarks.md#photo-renaming-comparison)
for the polling data, speech difference and limitations.

## Grounding

No window crop events recorded.
- Photo numbering or recovery. Paths, names, instructions and fingerprints omitted.
- Verified Windows UIA fixture actions — 48
- Native fixture passed password, overlay, double-Esc and mouse cancellation checks.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"uia","status":"ok","step":45,"tree_ms":0.122,"action_ms":10.303}
{"event":"uia","status":"ok","step":46,"tree_ms":0.148,"action_ms":7.614}
{"event":"uia","status":"ok","step":47,"tree_ms":0.102,"action_ms":9.313}
{"event":"uia","status":"ok","step":48,"tree_ms":0.136,"action_ms":7.136}
{"event":"native_guards","status":"ok"}
{"event":"photos","status":"verified"}
{"event":"photos","status":"verified"}
{"event":"photos","status":"verified"}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3628.284,"probe_ms":158.146,"load_ms":3376.885,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"photos","status":"verified"}
{"event":"photos","status":"verified"}
{"event":"photos","status":"verified"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +1 -0
file 02   +43 -1
file 03   +96 -0
file 04   +185 -0
file 05   +133 -0
file 06   +65 -0
file 07   +41 -1
file 08   +642 -0
file 09   +30 -0
file 10   +1 -1
file 11   +4 -1
file 12   +18 -0
file 13   +267 -0
file 14   +223 -0
file 15   +213 -0
file 16   +281 -0
```
