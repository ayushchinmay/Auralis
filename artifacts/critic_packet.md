# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 4207.42 | 3951.445 | 153.418 | False | True | ok | 1 |

## Document audit

One Windows panel run used the local router and a new temporary file.
The cold draft took 12500.762 ms. The test edited the text before saving.
A text change, a destination change and cancellation each revoked approval.
The saved paragraphs matched the edited text. The expected name collision
was refused. No host word processor was launched. The offscreen Windows
test simulated the foreground token.

A separate private Linux desktop verified editable paragraphs in Writer.
The same brief passed once cold and three times warm. The first passing
accessibility poll began after 13376.773 ms cold and 760.924 ms warm
median. Full readback took 14587.061 ms and 1792.586 ms respectively.
Only the warm result was faster than both published macOS observations.
The application and hardware differed. The lab approved synthetic examples
immediately, excluding human review time.

The first package refused three of nine additional documents. The final
package passed all nine and six new ones. Three synthetic requests were
blocked before accessing the model. Two partial runs had observer errors.
Keep those visible. Check for changed meaning, fabricated names or numbers
assigned to the wrong event. The checks cannot establish factual accuracy.
See [method and failures](../docs/benchmarks.md#creating-an-editable-document).

## Grounding

No window crop events recorded.
- New document. Requests, drafts, filenames and destinations omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"probe","role":"reflex_router","status":"ok","rank":1,"num_ctx":2048,"cold_ms":4207.42,"probe_ms":153.418,"load_ms":3951.445,"schema_ok":true,"vram_spill":false,"selected_model":1}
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
file 01   +1 -0
file 02   +39 -3
file 03   +107 -0
file 04   +126 -0
file 05   +271 -0
file 06   +99 -0
file 07   +41 -0
file 08   +843 -0
file 09   +53 -0
file 10   +1 -1
file 11   +5 -1
file 12   +262 -0
file 13   +224 -0
file 14   +20 -2
file 15   +244 -0
```
