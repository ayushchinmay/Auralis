# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3466.08 | 3202.578 | 148.201 | False | True | ok | 1 |
| reflex_router | 1 | 3610.558 | 3345.254 | 144.726 | False | True | ok | 1 |
| reflex_router | 1 | 3503.658 | 3251.851 | 145.713 | False | True | ok | 1 |

## Local AI startup audit

The table and event slice cover three cold starts of the new Windows
package. Each generated a letter twice and verified release. Across
three trials per build the median cold draft time fell from
11276.477 to 6763.564 ms. Warm time changed from
640.305 to 645.651 ms. The older build ran first.
Check for effects of OS caching, driver version, remaining GPU memory
and competing clients. Reported residency does not measure peak usage.

A separate panel test previewed a direct command in 350.853 ms while
loading. No selection changed. Preparation took 7026.334 ms.
The requested draft took 725.108 ms after readiness. No file was
saved. A short test timeout triggered release. The model list was empty.
Artificial delays covered cancellation and late replies. Review what
happens if a server stalls during release or a concurrent client arrives.

The independent Writer trial observed editable text after 8090.363 ms
cold and 759.146 ms warm median. Full readback took 9181.641 and
1815.215 ms respectively. The cold result fell inside the tie window
of both published observations. The warm result was faster. The platforms
and applications differed and the lab approved synthetic text immediately.
See [method and limitations](../docs/benchmarks.md#local-ai-startup).

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3466.08,"probe_ms":148.201,"load_ms":3202.578,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3610.558,"probe_ms":144.726,"load_ms":3345.254,"schema_ok":true,"vram_spill":false,"selected_model":1}
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":3503.658,"probe_ms":145.713,"load_ms":3251.851,"schema_ok":true,"vram_spill":false,"selected_model":1}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +30 -3
file 02   +71 -0
file 03   +157 -0
file 04   +100 -0
file 05   +1 -0
file 06   +72 -0
file 07   +46 -0
file 08   +417 -0
file 09   +35 -0
file 10   +1 -1
file 11   +1 -1
file 12   +1 -0
file 13   +11 -3
file 14   +58 -2
file 15   +9 -1
file 16   +66 -4
file 17   +13 -1
file 18   +9 -0
file 19   +81 -0
file 20   +279 -0
```
