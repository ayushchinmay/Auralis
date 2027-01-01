# Auralis rebuild log

The isolated worktree on `lab/auralis-rehaul` starts at the inherited
Preview checkpoint `c7b9173`. The original worktree remains available.

## First milestone

Preview converts a literal operation into a typed step, resolves a named
application through Windows and checks its foreground window before input.
It uses the same execution functions as planned steps. A rejected action
after launch ends the attempt. Never repeat a partial action through planning.

## Reproduction

From the repository root, package with Windows PowerShell and the local
64-bit Python 3.14 environment using
`powershell.exe -NoProfile -File benchmarks/BuildGuestSmoke.ps1 -Python <python.exe>`.
Mount the resulting ISO in the empty SATA 1 optical drive of Auralis-Lab.
Leave the practice disc and snapshots alone. Run Probe.exe inside VirtualBox.
Check the new console for Loading Preview, the test count, both readbacks
and PASS. A process exit or an old terminal window proves nothing.
Eject the disc afterwards. Keep the guest offline.

The test enters at the transcript boundary. Check the live Calculator display
separately from the assistant reply. Browser fixtures only check routing.
Voice capture, model planning, browser results and the full acceptance suite
need separate evidence before a release.

## VirtualBox smoke record

The inherited route opened Calculator but left the display at zero. Correcting
the operator names alone still failed. A guest snapshot contained 18 text and
button controls but no digits. The revised scan batches UI Automation metadata
per node and keeps live checks at dispatch.

One run passed five routing tests and both guest Calculator checks without
calling the model. The transcript "open calculator. Multiply 9 by 7" produced
63, followed by "Multiply 8 by 6." producing 48. Both matched the display
and fresh accessibility text. Chrome was absent. Next, verify browser launch
and navigation in a disposable guest profile, then test voice and the
general planner before integrating this branch.

## Cleanup

Generated media, runtime copies and captures belong under ignored build
directories. Discard obsolete probe images after detaching them. Preserve
the source harness, failure evidence and final results. Leave pre-existing
practice assets and uncommitted work alone.
