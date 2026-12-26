# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3317.315 | 3061.633 | 132.547 | False | True | ok | 1 |
| reflex_router | 2 | 5271.521 | 5098.794 | 88.684 | False | True | ok | - |
| reflex_router | 3 | - | - | - | - | - | vram_budget | - |
| roi_grounder | 1 | - | - | - | - | - | missing | - |
| roi_grounder | 2 | 3856.47 | 3339.094 | 158.074 | False | True | ok | 2 |
| roi_grounder | 3 | 3440.177 | 3097.78 | 120.315 | False | True | ok | - |
| roi_grounder | 4 | - | - | - | - | - | vram_budget | - |
| planner_critic | 1 | - | - | - | - | - | missing | - |
| planner_critic | 2 | - | - | - | - | - | missing | - |

## Interpretation audit

Both routers passed all 60 development cases twice after the shortcut
change. The earlier four runs missed one or five cases each. Check for
unseen ambiguous tab movement and view toggles before changing model
priority. The separate Windows fixture passed 16 previews with p95
of 1,695 ms. The missing planner keeps the sweep degraded. No desktop
content was used in the model probes.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 2

## Redacted run.jsonl slice

```jsonl
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3317.315,"probe_ms":132.547,"load_ms":3061.633,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"probe","role":"reflex_router","status":"ok","rank":2,"num_ctx":2048,"cold_ms":5271.521,"probe_ms":88.684,"load_ms":5098.794,"schema_ok":true,"vram_spill":false,"selected_model":null}
{"event":"probe","role":"reflex_router","status":"vram_budget","rank":3,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"roi_grounder","status":"missing","rank":1,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"roi_grounder","status":"ok","rank":2,"num_ctx":2048,"cold_ms":3856.47,"probe_ms":158.074,"load_ms":3339.094,"schema_ok":true,"vram_spill":false,"selected_model":2}
{"event":"probe","role":"roi_grounder","status":"ok","rank":3,"num_ctx":2048,"cold_ms":3440.177,"probe_ms":120.315,"load_ms":3097.78,"schema_ok":true,"vram_spill":false,"selected_model":null}
{"event":"probe","role":"roi_grounder","status":"vram_budget","rank":4,"num_ctx":2048,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"planner_critic","status":"missing","rank":1,"num_ctx":4096,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"probe","role":"planner_critic","status":"missing","rank":2,"num_ctx":4096,"cold_ms":null,"probe_ms":null,"load_ms":null,"schema_ok":null,"vram_spill":null,"selected_model":null}
{"event":"summary","status":"degraded"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +15 -1
file 02   +8 -7
file 03   +25 -0
file 04   +57 -0
file 05   +2 -0
file 06   +28 -0
file 07   +30 -0
file 08   +232 -0
file 09   +9 -0
file 10   +1 -1
file 11   +3 -1
file 12   +15 -11
file 13   +2 -0
file 14   +8 -3
file 15   +43 -4
file 16   +15 -8
file 17   +28 -0
file 18   +23 -3
file 19   +1 -0
file 20   +124 -0
file 21   +1 -1
```
