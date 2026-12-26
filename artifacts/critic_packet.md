# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3641.968 | 3375.034 | 151.78 | False | True | ok | 1 |

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| lookup_ms | 60 | 60 | 704.547 | 645.948 | 704.547 |
| first_lookup_ms | 14 | 14 | 877.675 | 660.972 | 877.675 |
| replay_ms | 14 | 14 | 282.295 | 269.853 | 297.897 |

First lookup and replay use the same independently verified positive cases.
Replay starts after model release and repeats accessibility checks.

## Phrase lookup audit

The Windows fixture verified 39/39 targets and declined all 21 negatives.
Seven direct matches took 92.655 ms median in a lab build that restricted
possible matches to offscreen controls and disabled their rendering.
The remaining successful lookups used the local model. The first
request including private server startup took 10469.002 ms. A separate
inactive desktop verified the real click-through window and dismissal.
The latency table uses nearest-rank percentiles. The paired benchmark
averages both central observations for even sample counts.

The repeated Linux sets scored 53/53 and 23/24, with seven
previous misses recovered. On the newly authored mixer, the two
SkyFall versions scored 20/36 and 31/36. The pinned Freefall matcher
scored 20/36 on equivalent controls. SkyFall 0.20 missed 5 intended
targets and correctly declined all 12 negatives. Review short initials
and indirect requests. Preserve the refusal rules for collisions.

Mixer calls fell from 29 to 12. Median lookup fell from 347.68 to
53.13 ms. Both timings include refusals and exclude cold startup.
One pass per build, synthetic controls, fixed order. Freefall timing
and a matched Skydive trial are unavailable on this task.

Seven numbered overlays preserved focus. Motion interrupted a
visible guide in 1.823 ms. Motion during generation suppressed the
overlays but still took 603.548 ms to return. A duplicate invalidated
a live hint. No controls were activated in these trials. See the
[procedure and limits](../docs/benchmarks.md#phrase-lookup-before-inference).

## Grounding

No window crop events recorded.
- Read-only control lookup. Requests, labels, shortcuts, geometry and process IDs omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":657.331,"replay_ms":271.01}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":645.808,"replay_ms":268.864}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":691.327,"replay_ms":263.696}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":698.05,"replay_ms":273.447}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":681.546,"replay_ms":269.853}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":659.969,"replay_ms":297.897}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +25 -6
file 02   +20 -13
file 03   +59 -0
file 04   +2 -2
file 05   +33 -10
file 06   +23 -13
file 07   +1 -1
file 08   +50 -0
file 09   +6 -6
file 10   +86 -0
file 11   +27 -0
file 12   +467 -0
file 13   +35 -0
file 14   +1 -1
file 15   +42 -11
file 16   +25 -1
file 17   +4 -4
file 18   +15 -3
file 19   +39 -14
file 20   +64 -0
file 21   +2 -2
file 22   +149 -0
```
