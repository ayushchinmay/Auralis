# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | - | - | - | - | - | missing | - |
| reflex_router | 2 | - | - | - | - | - | missing | - |
| reflex_router | 3 | 80486.131 | 45621.906 | 140.623 | False | True | ok | 3 |
| roi_grounder | 1 | - | - | - | - | - | missing | - |
| roi_grounder | 2 | - | - | - | - | - | missing | - |
| roi_grounder | 3 | - | - | - | - | - | missing | - |
| roi_grounder | 4 | 97890.796 | 44789.459 | 145.165 | False | True | ok | 4 |
| planner_critic | 1 | - | - | - | - | - | missing | - |
| planner_critic | 2 | - | - | - | - | - | missing | - |

## Grounding

No native UIA or AT-SPI reads. No desktop pixels captured.
- Accessibility tree fixture hits — 0
- Shortcut fixture hits — 0
- ROI fixture hits — 0
- Vision probes using a synthetic crop — 1

## Redacted run.jsonl slice

```jsonl
{"event":"probe","role":"reflex_router","status":"missing","rank":1,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"reflex_router","status":"missing","rank":2,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"reflex_router","status":"ok","rank":3,"num_ctx":2048,"cold_ms":80486.131,"probe_ms":140.623,"load_ms":45621.906,"schema_ok":true,"vram_spill":false,"selected_model":3}
{"event":"probe","role":"roi_grounder","status":"missing","rank":1,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"roi_grounder","status":"missing","rank":2,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"roi_grounder","status":"missing","rank":3,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"roi_grounder","status":"ok","rank":4,"num_ctx":2048,"cold_ms":97890.796,"probe_ms":145.165,"load_ms":44789.459,"schema_ok":true,"vram_spill":false,"selected_model":4}
{"event":"probe","role":"planner_critic","status":"missing","rank":1,"num_ctx":4096,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"planner_critic","status":"missing","rank":2,"num_ctx":4096,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"summary","status":"degraded"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +6 -0
file 02   +6 -0
file 03   +8 -0
file 04   +14 -0
file 05   +67 -0
file 06   +133 -0
file 07   +44 -0
file 08   +95 -0
file 09   +82 -0
file 10   +19 -0
file 11   +1 -0
file 12   +3 -0
file 13   +24 -0
file 14   +123 -0
file 15   +64 -0
file 16   +66 -0
file 17   +37 -0
file 18   +89 -0
file 19   +159 -0
file 20   +184 -0
file 21   +55 -0
file 22   +186 -0
file 23   +108 -0
```
