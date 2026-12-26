# Open Computer Use critic packet

Review rejected routes, schema failures, latency and missing safety evidence.
Local review only. Inspect before sharing. Candidate numbers refer to config order.
A dash denotes an unavailable measurement.

## Probe timings

| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |

No candidate measurements for this run.

## Open Computer Use 0.31.0 installation checks

Windows x64 tested with compatible Python and with only System32 on PATH.
The latter installed private Python. Both refused a modified setup file
and passed a second install. The native setup upgraded the 0.29.0 SkyFall
fixture, preserved settings and a sample document, rejected a modified
runtime and retained data after uninstall and reinstall. The installed
panel appeared in 915, 875 and 906 ms on an inactive desktop. These
measure launch to window visibility only, without model inference.

The Alpine Linux fixture had distribution dependencies installed before
running the script as a regular user. It verified checksum refusal,
installation and repeat installation. The privileged package installation
prompt was not exercised. Both desktop fixtures tested all four Settings
sections, refused a nonlocal URL and an excessive batch limit, saved valid
preferences and verified the change after restart. All 396 unit tests
passed on Windows and Linux. These checks do not measure competitor performance.

## Grounding

No window crop events recorded.
- Vision probes using a synthetic crop — 0

## Redacted run.jsonl slice

```jsonl
```

## Redacted diff

Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.

```text
file 01   +2 -0
file 02   +1 -1
file 03   +2 -0
file 04   +64 -61
file 05   +0 -9
file 06   +2 -2
file 07   +1 -1
file 08   +1 -1
file 09   +1 -1
file 10   +1 -1
file 11   +20 -7
file 12   +6 -6
file 13   +103 -83
file 14   +33 -10
file 15   +44 -20
file 16   +11 -9
file 17   +4 -2
file 18   +1 -1
file 19   +1 -1
file 20   +1 -1
file 21   +1 -1
file 22   +1 -1
file 23   +4 -0
file 24   +1 -1
file 25   +1 -1
file 26   +1 -1
file 27   +31 -25
file 28   +11 -11
file 29   +2 -2
file 30   +1 -1
file 31   +1 -1
file 32   +260 -67
file 33   +1 -1
file 34   +1 -1
file 35   +7 -7
file 36   +3 -3
file 37   +1 -1
file 38   +4 -4
```
