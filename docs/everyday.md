# Ten everyday tasks on Open Computer Use 0.68.0

Only the **20-key browser task** uses the same fixture. In three Linux Chromium
trials the median was **4.254 s**, compared with 9.770 s for Skydive and
31.434 s for Freefall. All three trials delivered the exact key sequence
and reached score 88. This tests following a specified sequence, not playing
2048 strategically.

The [published macOS measurements](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
are one trial per tool and task. Skydive used voice input and Freefall used
typed input with confirmations off. Our harness supplies the request directly
and automates review in isolated fixtures. Human decision time, speech, hardware,
OS and app differences preclude a product ranking. Neither competitor ran here.

## First passing observation

Seconds from request to the start of the first passing observation, polling
every 250 ms. Local values are medians of three trials. A timeout has no
successful completion time.

| Task | Local | Skydive | Freefall | Scope |
|---|---:|---:|---:|---|
| 20 arrow keys | 4.254 | 9.770 | 31.434 | Original HTML, verified offline |
| Rename five photos | 3.260 | timeout | 22.301 | Synthetic originals, verified contents, extensions and undo |
| Editable invitation | 1.016 | 10.160 | 7.005 | Quick draft in Writer instead of Pages |
| Local HTML page | 8.599 | 30.356 | timeout | Local AI and Firefox instead of Safari |

The last three rows compare similar outcomes. The rename includes four
800 ms pauses. Restoration succeeded after all three runs and is outside
the timer. Only the HTML path invokes a model. Each first request includes
a fresh local Ollama session on Windows with qwen3.5:4b, 2,048 tokens
of context and no reported GPU spill. The Linux guest checked the visible
page. Full cold readback finished at a median 8.618 s for HTML and 2.455 s
for Writer. The nine warm repeats per task had median first passing observations
of 1.016 s and 0.257 s respectively. Nine additional variants per task
passed and are excluded from those times.

## Different operations

These six checks exercise substitute workflows. Their end points differ
from the Apple app tasks, so the table gives local times only.

| Local check | Trials | Median seconds | What the harness measured |
|---|---:|---:|---|
| GNOME appearance | 10 | 0.254 | Preference readback, excludes repaint. Undo passed 10/10 |
| Presentation | 5 | 1.000 | Generated chart deck through Impress export |
| PDF table | 5 | 0.696 | Synthetic sales PDF through Calc verification of 12 cells |
| Video | 3 | 0.212 | Paused preview of generated clip at frame 360, 12 seconds |
| Shortcut | 10 | 0.251 | Windows app library save and verification, replay checked separately |
| Reminder | 10 | 0.251 | Windows app library save and verification, restart checked separately |

## Verification

All runs used the [same wheel](SHA256SUMS-0.68.0.txt). The Windows tests
used temporary profiles. Linux used a disposable private desktop.
Run `python -m benchmarks.compare_everyday` to rescore the
[retained observations](everyday-evidence.json) offline. Add
`--reference path/to/everyday.json` to verify a local copy of the
published source against its pinned Git blob and the task instructions.
The [scorer](../benchmarks/compare_everyday.py) checks trial counts, readback,
timing order and safety flags. It cannot independently prove how a recording
was made. See the [lab instructions](workflow.md) for fresh measurements.
