# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

No model was requested for these deterministic lookups or viewer actions.

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| tree_ms | 48 | 48 | 185.386 | 0.157 | 0.226 |
| action_ms | 48 | 48 | 221.347 | 10.547 | 13.401 |

## Short name audit

The stage timings and run slice are from a separate Windows viewer
fixture. An inactive WPF desktop verified the native possible match,
duplicate refusal and dismissal after another control began matching.
The abbreviated names are eligible only for visual hints.

On a GTK color chooser and synthetic editing toolbar in the Linux guest,
SkyFall matched 29/33 targets, missed 4 informal requests and declined
20/20 negative cases. The pinned Freefall accessibility matcher matched
21/33, missed 10, proposed 2 other targets and declined 4/20 negatives.
Review the role and refusal rules. These authored tests favor explicit
roles. The first SkyFall pass scored 47/53 before adding missing-letter
support. Freefall won three of four informal requests.

Two walkthroughs and six individual visual hints preserved focus and
made no selections. One scan was faster in 54/54 timing pairs.
Medians were 30.01 ms for one scan and 58.191 ms for two scans
of the same controls with SkyFall. The competing matcher operated in
memory. No comparable latency or end-to-end product claim follows.

The prior grids scored 72/72. The upstream search field remained excluded.
See the [methods and remaining misses](../docs/benchmarks.md#short-names-and-spelling-slips).

## Grounding

No window crop events recorded.
- Verified Windows UIA fixture actions — 48
- Native fixture passed password, overlay, double-Esc and mouse cancellation checks.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"uia","status":"ok","step":38,"tree_ms":0.094,"action_ms":8.97}
{"event":"uia","status":"ok","step":39,"tree_ms":0.205,"action_ms":10.9}
{"event":"uia","status":"ok","step":40,"tree_ms":0.138,"action_ms":11.048}
{"event":"uia","status":"ok","step":41,"tree_ms":0.179,"action_ms":9.268}
{"event":"uia","status":"ok","step":42,"tree_ms":0.151,"action_ms":10.298}
{"event":"uia","status":"ok","step":43,"tree_ms":0.153,"action_ms":9.45}
{"event":"uia","status":"ok","step":44,"tree_ms":0.116,"action_ms":9.877}
{"event":"uia","status":"ok","step":45,"tree_ms":0.122,"action_ms":11.417}
{"event":"uia","status":"ok","step":46,"tree_ms":0.124,"action_ms":9.802}
{"event":"uia","status":"ok","step":47,"tree_ms":0.163,"action_ms":9.408}
{"event":"uia","status":"ok","step":48,"tree_ms":0.141,"action_ms":10.32}
{"event":"native_guards","status":"ok"}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +26 -6
file 02   +86 -0
file 03   +2 -2
file 04   +291 -0
file 05   +91 -0
file 06   +43 -3
file 07   +300 -0
file 08   +28 -0
file 09   +1 -1
file 10   +95 -8
file 11   +34 -0
file 12   +2 -0
file 13   +29 -11
file 14   +25 -5
file 15   +55 -1
file 16   +7 -5
file 17   +3 -1
file 18   +2 -0
file 19   +2 -1
file 20   +11 -6
file 21   +1 -0
file 22   +183 -0
file 23   +2 -1
```
