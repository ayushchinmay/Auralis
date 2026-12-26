# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| reflex_router | 1 | 3597.404 | 3334.905 | 157.644 | False | True | ok | 1 |

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| lookup_ms | 60 | 59 | 728.543 | 646.712 | 716.232 |
| first_lookup_ms | 20 | 20 | 660.875 | 661.137 | 710.667 |
| replay_ms | 20 | 20 | 280.655 | 271.176 | 288.253 |

First lookup and replay use the same independently verified positive cases.
Replay starts after model release and repeats accessibility checks.

## Informal label audit

The Windows fixture verified 38/39 positive requests and all 21 refusals.
The single error was a missed target with an intensity qualifier.
No wrong control was indicated. The initial development prompt scored
15/21 studio matches and the release reached 20/21.
The timing table uses nearest-rank percentiles and includes refusals
in the 60 lookups. The separate report averages the two middle values
for even samples. Cold startup with the first request took 11529.126 ms.

One generation for three names took 436.442 ms median versus
948.512 ms separately, with 19/21 and 20/21 accepted labels.
Review whether that extra miss warrants offering a user-initiated retry.
All 20 approved studio replays were faster after model release.

On Linux the original comparison scored 53/53 for SkyFall and
25/53 for the pinned Freefall accessibility matcher. On 24 new
requests the scores were 16 and 12. The matcher found 11/16 targets
versus 8/16 for SkyFall. SkyFall declined all eight negatives.
Review whether conservative abstention fits the user's needs. The
comparison uses synthetic controls, explicit role rules and one
component of the competing system. No matched Skydive run here.

The private Linux display showed seven numbered hints. Motion
during inference prevented all hints but took 587.454 ms to return.
Motion during a visible guide stopped it in 1.59 ms. A new duplicate
invalidated the live hint. The tests activated no controls.
See the [methods and misses](../docs/benchmarks.md#informal-control-names-and-local-ai).

## Grounding

No window crop events recorded.
- Read-only control lookup. Requests, labels, shortcuts, geometry and process IDs omitted.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":671.546,"replay_ms":263.104}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":653.19,"replay_ms":271.46}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":650.395,"replay_ms":271.176}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":659.223,"replay_ms":288.253}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":672.934,"replay_ms":303.131}
{"event":"control","status":"hidden"}
{"event":"control_replay","status":"ok","first_lookup_ms":661.137,"replay_ms":280.877}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +31 -7
file 02   +114 -0
file 03   +73 -0
file 04   +128 -0
file 05   +155 -0
file 06   +198 -0
file 07   +96 -0
file 08   +45 -4
file 09   +494 -0
file 10   +67 -0
file 11   +1 -1
file 12   +23 -7
file 13   +24 -4
file 14   +1 -1
file 15   +3 -2
file 16   +7 -6
file 17   +16 -27
file 18   +2 -2
file 19   +3 -1
file 20   +150 -0
file 21   +20 -0
file 22   +6 -3
file 23   +42 -2
file 24   +5 -4
file 25   +177 -0
```
