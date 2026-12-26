# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3596.639 | 3340.248 | 152.831 | False | True | ok | 1 |
| reflex_router | 1 | 3612.436 | 3358.683 | 156.873 | False | True | ok | 1 |
| reflex_router | 1 | 3650.611 | 3388.679 | 154.141 | False | True | ok | 1 |
| reflex_router | 1 | 3465.322 | 3193.865 | 149.459 | False | True | ok | 1 |

## Page audit

Three sessions each created four pages for the same public brief
and three pages for other requests. The browser observer checked
the visible document URI, heading and every list item against the
approved text and parsed file. Public task medians were 8.351 seconds
cold and 1.018 seconds warm. Approval was automated in the lab.
A separate Windows check simulated focus and blocked browser launch.
Review the remaining race between the last file check and the browser
opening the path. The previous prompt produced a factual error despite
passing the structural check. Inspect claims before approval.
[Method and limitations](../docs/benchmarks.md#static-html-page)

## Grounding

No window crop events recorded.
- New document. Requests, drafts, filenames and destinations omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3596.639,"probe_ms":152.831,"load_ms":3340.248,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3612.436,"probe_ms":156.873,"load_ms":3358.683,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3650.611,"probe_ms":154.141,"load_ms":3388.679,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3465.322,"probe_ms":149.459,"load_ms":3193.865,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"document","status":"preview"}
{"event":"document","status":"preview"}
{"event":"document","status":"preview"}
{"event":"document","status":"preview"}
{"event":"document","status":"preview"}
{"event":"document","status":"verified"}
{"event":"document","status":"document_exists"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +10 -0
file 02   +14 -0
file 03   +64 -0
file 04   +34 -0
file 05   +248 -0
file 06   +140 -0
file 07   +43 -0
file 08   +56 -0
file 09   +380 -0
file 10   +26 -0
file 11   +1 -1
file 12   +1 -0
file 13   +60 -17
file 14   +37 -8
file 15   +130 -0
file 16   +199 -0
file 17   +63 -0
file 18   +22 -0
```
