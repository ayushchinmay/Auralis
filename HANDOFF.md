# Auralis | Independent review handoff

Read [PROGRESS.md](PROGRESS.md) first for evidence and [PLAN.md](PLAN.md) for the proposed direction. Please challenge the architecture before suggesting more command-specific fixes.

## Version boundary

This GitHub review branch adds three documents to lab/windows-rebuild at a722b1d. Its source predates the changes described here. The current source is in the local worktree artifacts/runs/auralis-rehaul, branch lab/auralis-rehaul, implementation commit 126191c. The prior local baseline is c647215. These local commits were not uploaded with this packet. For a code-level review, use that worktree. The longer local record is docs/rehaul.md.

## Where to look in the local worktree

| Area | Files and review questions |
| --- | --- |
| Request lifecycle | skyfall/preview.py, skyfall/core_loop.py. Are deterministic and planned actions governed by the same scope and cancellation rules? |
| Browser verification | skyfall/page_context.py. Can a delayed renderer, changed selected tab or stale URL cause a false result? A changed address alone is weak evidence of history direction. |
| Windows bridge | skyfall/host.py, skyfall/DesktopHost.cs, skyfall/DesktopElements.cs, skyfall/DesktopActions.cs. Inspect PageSearch, SearchFocus, SubmitSearch, PageHistory and DocumentLinks. Check identity across providers, focus races and the hidden-button fallback. |
| Model path | skyfall/field_plan.py, skyfall/grounding.py, config.yaml. Review candidate filtering, abstention, resident model reuse and the experimental crop transform. |
| Evidence | tests/test_compound.py, benchmarks/guest_transfer.py, benchmarks/guest_planner.py, benchmarks/BuildGuestSmoke.ps1. Distinguish test assertions from real task outcomes. |

## Reproduce safely

All test interaction belongs in the Auralis-Lab VirtualBox guest. No host desktop input, files on the desktop or host preview tests. NAT is authorized for live sites. Use a signed-out test window. Preserve existing snapshots and the practice disc. Do not enter credentials or upload user data.

From the local worktree, package with Windows PowerShell using the project's 64-bit Python 3.14 environment.

```powershell
powershell.exe -NoProfile -File benchmarks/BuildGuestSmoke.ps1 -Python <python.exe> -LiveBrowser
```

Attach the new ISO to the empty SATA 1 optical drive. Run D:\Probe.exe inside the VM. Read the new result dialog and actual guest state. The test opens Edge itself, supplies transcripts and rejects model fallback. Eject only after completion. For the separate CPU vision probe use -Vision -Size 4b with the model assets available and a public YouTube search field already in front. No coordinate clicks are required.

## Decisions requested from the reviewer

- What minimal browser interface would reliably bind a page action and its result to one tab? Compare UI Automation with an extension on permissions, maintenance and latency.
- Which failure modes require an intent model, and which should be solved in observation or dispatch?
- What would falsify the current design quickly? Propose one small benchmark with independent scoring, unfamiliar tasks and interruption cases.
- Audit the close-window incident first. An unrelated app must never become the next target after a close.
