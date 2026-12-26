# Slice 1 measurements

The test host used Windows, a 6 GiB RTX 3060 Laptop GPU and Ollama 0.40.12.
The first installed passing router was `gemma4:e4b` at 2,048 context tokens.
The dedicated loopback service allowed one loaded model and one parallel request.
Reported GPU residency equaled total resident bytes. After cleanup the service
reported zero loaded models. No model downloads or external critic calls were made.

## Integrated viewer run

`python -m skyfall bench --native` produced 15 correct navigation decisions and
five correct abstentions on 20 fixed requests. The first cold generation took
69,296.848 ms, including 39,039.461 ms of reported load time. The schema smoke
request then took 149.562 ms warm. Neither probe contributes to the table.

| Measurement | Samples | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Model generation | 20 | 179.696 | 189.749 | 234.436 |
| Validated decision | 20 | 202.471 | 219.932 | 262.928 |
| UIA lookup | 15 | 137.835 | 0.096 | 137.835 |
| UIA action with page verification | 15 | 169.015 | 9.884 | 169.015 |
| Request through verified action | 15 | 377.822 | 217.773 | 377.822 |

Each row is a separate distribution. The end-to-end measurement excludes
abstentions and includes the first tree walk. With 15 samples, nearest-rank p95
equals the maximum. The initial tree walk explains most of that first action's
extra time. See the [redacted run packet](../artifacts/critic_packet.md).

## Native fixture experiments

Each run used `python -m skyfall lab --native --cycles 25` or the packaged
equivalent and verified 100 actions. All runs include cold UIA initialization.

| Lookup strategy | Lookup p95 ms | Action p50 ms | Action p95 ms |
| --- | ---: | ---: | ---: |
| Walk children on every action | 28.702 | 38.166 | 43.353 |
| Batch properties on each tree walk | 29.458 | 39.204 | 43.993 |
| Retain references and recheck current properties | 0.220 | 9.542 | 11.802 |
| Repeat with the packaged CLI | 0.225 | 8.799 | 11.611 |

The packaged run took 211.487 ms for the first verified action. The retained
references are scoped to the fixture's fixed control set. A dynamic third-party
application would need invalidation and rebinding on layout or process changes.

These are individual local runs, with fixed synthetic requests, an answer key,
and an offscreen window in one process. They do not measure general task success,
global input interruption, real cursor travel, cross-process UIA or Linux.
The warm results leave cold model startup as a material open latency risk.
