# SkyFall critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Latency by stage

| Stage | Samples | Correct | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| tab_ms | 44 | 44 | 49.187 | 35.916 | 42.46 |
| batch_ms | 12 | 12 | 894.351 | 879.925 | 894.351 |

## Tab replay review

Four paired trials on the packaged Windows fixture measured 882 ms
median at the original pace and 484 ms with the shorter replay pause.
Four stops during the pause prevented the queued move. Independent
counts included every approved undo. The stop signal was synthetic.
Check the shorter reaction window and remaining in-flight provider
risk before adopting the faster pace. [Evidence](../docs/replay-evidence.json)

## Grounding

No window crop events recorded.
- Tab metadata only. Names, page content and process IDs omitted.
- Ask previews omit the request, selected app, filter term, labels and destinations.
- Batch time includes inter-step pauses. Interrupted sequences count verified steps only.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
{"event":"tabs","status":"verified","tab_ms":30.668}
{"event":"ask","status":"sequence","ask_ms":14.592}
{"event":"tabs","status":"verified","tab_ms":32.519}
{"event":"tabs","status":"verified","tab_ms":40.08}
{"event":"batch","status":"verified","steps":2,"completed":2,"batch_ms":879.925,"replayed":true}
{"event":"ask","status":"preview","ask_ms":15.284}
{"event":"tabs","status":"verified","tab_ms":31.469}
{"event":"ask","status":"sequence","ask_ms":15.494}
{"event":"tabs","status":"verified","tab_ms":33.905}
{"event":"batch","status":"interrupted","steps":2,"completed":1}
{"event":"ask","status":"preview","ask_ms":23.403}
{"event":"tabs","status":"verified","tab_ms":30.762}
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +5 -0
file 02   +96 -0
file 03   +2 -1
file 04   +25 -0
file 05   +13 -0
file 06   +43 -0
file 07   +6 -0
file 08   +1 -1
file 09   +2 -0
file 10   +2 -0
file 11   +3 -1
file 12   +4 -2
file 13   +4 -1
file 14   +6 -1
file 15   +2 -0
file 16   +45 -0
file 17   +45 -0
```
