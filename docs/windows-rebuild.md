# Windows interaction notes

The reference was [Open Skydive 0.6.7](https://github.com/Valen-Team/open-skydive/tree/93d7897e34cd1e3810fef69a39db58cdec73f1a6). I examined the source and observed its Windows behavior with local Qwen. The implementation here keeps the Windows shell and Parakeet. It does not depend on Electron or include third-party source.

## In this branch

* [The prompt and feedback UI](https://github.com/Valen-Team/open-skydive/blob/93d7897e34cd1e3810fef69a39db58cdec73f1a6/ui/app.mjs) shares a compact surface for voice and typing. Our bar directly owns its input, settings and feedback. Opening settings preserves the draft. The mic gives immediate status while the CPU recognizer starts off the UI thread.
* [The session](https://github.com/Valen-Team/open-skydive/blob/93d7897e34cd1e3810fef69a39db58cdec73f1a6/src/session.mjs) invalidates outstanding work on interruption. Each capture here has its own cancellation event. A late transcript from an older session cannot submit over a new draft.
* No workbench is constructed. No model, microphone, or capture opens on startup. The × closes the bar. The launcher accepts a complete request to open an installed app. The separate experimental agent is covered in [the Windows test record](windows-desktop-check.md).

## Design and remaining gates

1. Use a persistent Windows host, foreground identity and stable element IDs. [The Windows reader](https://github.com/Valen-Team/open-skydive/blob/93d7897e34cd1e3810fef69a39db58cdec73f1a6/desktop/ax-windows.mjs) filters sensitive controls and handles coordinate scaling. Discover apps from installed metadata. Verify the actual foreground and read text back after typing, as in [the input verifier](https://github.com/Valen-Team/open-skydive/blob/93d7897e34cd1e3810fef69a39db58cdec73f1a6/desktop/windows-input-verifier.mjs). Do not replay ambiguous text.
2. One request should drive many observe, act and verify steps. Show progress in plain language. Keep the original request if interrupted. When the user stops a task, cancel pending input, drop approvals and never resume it automatically. On a temporary takeover, re-observe the target after idle.
3. Treat screenshot coordinates as proposals only. [The grounding checks](https://github.com/Valen-Team/open-skydive/blob/93d7897e34cd1e3810fef69a39db58cdec73f1a6/desktop/grounding-candidates.mjs) compare proposals with live labels. Immediately before every screenshot-selected click, read the label at that point using UI Automation or OCR. Block a mismatch. Ask the user when unreadable. Recheck after a focus, scale, scroll or layout change.
4. A model response cannot prove success. Compare each outcome against actual Windows state. During the reference trial all three attempted scenarios failed. A proposal targeted the wrong app. No wrong clicks were approved. Keep the task, target and Stop control visible throughout review.

The voice endpoint retains the existing energy detector while allowing longer utterances. Live speech, Silero VAD, a global hotkey, action follow-ups and task completion still need their own gates.
