# Open Computer Use critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Local reminder comparison in 0.38.0

The [published task](https://openskydive.bot/benchmarks-everyday-reminder.html)
asks for an open reminder titled “Call the dentist” due tomorrow at 09:00.
The [reference dataset](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
reports one macOS run per product using Apple Reminders. Skydive passed
in 10.439 s with voice input. Freefall did not create the reminder by
the 180 s timeout with typed input and confirmations disabled.

The Windows wheel passed ten trials using the same request in its own
local list. Each started with a fresh temporary profile and an open,
withdrawn Tk panel. The timer began with setting the request. Median
preview took 6.878 ms. An immediate automated approval and durable save
finished at 24.252 ms median. All ten passed the first 250 ms poll.
Median readback completion was 251.099 ms. The observer compared the
open list row with the exact stored title, date, time and completion flag.
After timing, the lab recreated the panel, simulated the due clock,
checked its count, completed the item and reopened it. Before timing
it verified that changing a draft revoked approval.

This measures a deterministic shortcut with no inference. The platforms,
input, reminder stores and approval timing differ. The panel must be open
to show a due count. These results do not measure background notifications,
human review time or a head-to-head speedup in the same application.
See [observations](../docs/reminder-evidence.json) and [test code](../benchmarks/reminder_lab.py).
To repeat, run `python -m benchmarks.reminder_lab everyday.json output.json`
on a Windows lab branch with the pinned reference JSON and a fresh output path.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +1 -0
file 02   +24 -2
file 03   +8 -2
file 04   +2 -2
file 05   +23 -0
file 06   +16 -3
file 07   +1 -0
file 08   +3 -3
file 09   +53 -0
file 10   +39 -1
file 11   +15 -6
file 12   +1 -1
file 13   +1 -1
file 14   +1 -1
file 15   +47 -8
file 16   +32 -1
file 17   +2 -0
file 18   +22 -1
file 19   +13 -2
file 20   +2 -0
file 21   +9 -1
file 22   +50 -2
file 23   +1 -1
file 24   +1 -1
file 25   +1 -1
```
