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

By default the test enters at the transcript boundary. For audio coverage
add `-SpeechPack <parakeet-cpu-directory>` when building. Only the model
files, tokens and two wheels listed in the build script are included. The
guest verifies the pack against the application checksums. Speech synthesis
stays in memory. This does not exercise the microphone, overlay, model
planner or the full acceptance suite.

## VirtualBox smoke record

The inherited route opened Calculator but left the display at zero. Correcting
the operator names alone still failed. A guest snapshot contained 18 text and
button controls but no digits. The revised scan batches UI Automation metadata
per node and keeps live checks at dispatch.

One run passed five routing tests and both guest Calculator checks without
calling the model. The transcript "open calculator. Multiply 9 by 7" produced
63, followed by "Multiply 8 by 6." producing 48. Both matched the display
and fresh accessibility text. Chrome was absent.

The first offline Edge run launched the browser, opened a new tab and
produced a Bing search URL with q=youtube. Edge showed a connection error.
Only the submission succeeded. The revised smoke requires the assistant
to report an offline failure and separately checks the query in a fresh
browser snapshot. Never infer page load from the address alone.

The audio fixture produced two separate Calculator segments after the wake
gate. A follow-up can arrive while the app is still opening. The smoke
forces that ordering by deferring the second segment before the launch
returns, then consuming it once with the original window handle. The bar
still handles stop ahead of dispatch. This exercises Preview directly,
without Tk event timing or physical microphone capture.

On another Edge run the new tab appeared but the empty toolbar field could
not be verified. The helper now counts native tabs only and makes up to
three fresh observations after one new-tab shortcut. It sends no search
text unless it finds one additional tab and an empty focused toolbar field.

The revised audio run passed eight fixture checks. Parakeet decoded the
Calculator launch and multiplication separately. The live display reached
63 and then 48 on a typed follow-up. Edge submitted the decoded YouTube
query, confirmed by a fresh address read. Preview returned failure with an
offline explanation as expected. This is one successful guest run, with
no evidence yet for Chrome, online results or microphone capture.

## Cleanup

Generated media, runtime copies and captures belong under ignored build
directories. Discard obsolete probe images after detaching them. Preserve
the source harness, failure evidence and final results. Leave pre-existing
practice assets and uncommitted work alone.
