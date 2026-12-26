# Open Computer Use critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Closed Windows menu discovery in 0.33

Run `python -m benchmarks.menu_lab` on a Windows lab branch. The fixture
owns a standard three-level menu. Popup and command counters must stay
at zero. A second check in `benchmarks.windows_setup_lab` uses the actual
installed build with its private runtime.

| Scope | First pass | Repeat pass |
| --- | ---: | ---: |
| Attach including helper startup | 685.6 ms | 761.0 ms |
| First lookup after attach | 297.9 ms | 387.7 ms |
| Warm lookup median, 20 requests | 165.9 ms | 200.1 ms |
| Warm lookup p95, 20 requests | 180.0 ms | 227.0 ms |

The repeat pass added 20 direct path reads and an Ask verification.
Path reads include interprocess transport and two native hierarchy scans.
The median was 0.281 ms and p95 was 0.423 ms. The full lookup also
locates the first menu through UI Automation and checks its identity.
The fixture is offscreen, so the drawing guard returned hidden.
These measurements exclude physical navigation, drawing time and command
execution. They cover a small synthetic menu on one computer.

The same query found the renamed parent on the next lookup. Disabling
the parent and introducing an identical leaf each stopped guidance.
The fixture also checked an unavailable leaf, a duplicate across
branches and a protected label. Ask returned a path and the fixture's
shortcut without arming an action. No model was loaded.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +14 -1
file 02   +2 -2
file 03   +3 -3
file 04   +10 -5
file 05   +28 -0
file 06   +16 -0
file 07   +10 -6
file 08   +1 -1
file 09   +1 -1
file 10   +1 -1
file 11   +75 -0
file 12   +25 -1
file 13   +3 -0
file 14   +52 -0
file 15   +4 -0
file 16   +1 -1
file 17   +1 -1
file 18   +40 -0
```
