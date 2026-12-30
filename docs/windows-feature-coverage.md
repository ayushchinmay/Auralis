# Windows feature coverage

This is the checklist for Open Computer Use, based on the feature list supplied on 30 December 2026. It separates the **floating bar** from the **local engine**. A feature counts as tested only for the specific behavior observed. See the [Windows checks and failures](windows-desktop-check.md).

The immediate goal is one smooth session for typing, speaking, checking an action and correcting it. Today the bar opens installed apps and explicit HTTPS links. The [separate supervised preview](windows-desktop-check.md#supervised-bar-preview) adds supervised sequences, a click-through pointer and verified input. See the [latest tests](windows-desktop-check.md#supervised-sequences-and-cursor-30-december). The broader agent remains gated. A successful app launch does not establish that we can do the user's work inside it.

## Core interaction

| Requested feature | Evidence on Windows | Next acceptance check |
| --- | --- | --- |
| Live screen understanding | Partial. The engine reads up to 150 named or editable controls on request and after actions. No continuous video. | Refresh after menus and dialogs change. Exclude sensitive fields. Use cropped vision only where needed. |
| Real-time voice commands | Partial. Synthetic speech passed through CPU Parakeet and the bar’s transcript handler. | Test a real mic with multiple accents, short pauses, a 15-second request and a follow-up. Do not run on an unfinished transcript. |
| Text commands | Tested in part. The bar handles single app launches. Local Qwen handled two natural-language tasks and a window query. | Run all six initial scenarios from the same input surface. |
| Switching between voice and text | Partial. Typing cancels capture and stale recognition cannot overwrite the draft. | Alternate speech and typing during one task without losing its target. |
| Mouse control | Partial. UI Automation activated Settings and Chrome controls. No general coordinate clicking or dragging. | Verify the intended label at every proposed image point, block mismatches and ask on unreadable targets. |
| Keyboard control | Partial. Short Unicode input into an empty document passed readback and undo. | Verify shortcuts and longer text, preserving existing selections and clipboard data. |
| Scrolling and navigation | Partial. Settings navigation, Chrome New Tab and a verified browser address were observed. | Scroll a document in both directions and confirm the viewport moved. Exercise nested menus. |
| Cross-application workflows | Partial. One supervised request calculated a result and then searched the web in another app. | Repeat with unfamiliar requests and different layouts. |
| Real-time intervention | Partial. The bar can cancel a pending launch or discard a stale transcript. | Correct an in-flight task by voice, preserve the goal, and reobserve before acting. |
| Visual feedback | Partial. The engine compares live controls, window identity, editor readback and browser addresses. | Check visual changes on custom canvases without declaring success from the model’s message. |

## Assistance and teaching

| Requested feature | Evidence on Windows | Next acceptance check |
| --- | --- | --- |
| Screen annotations | Pending. Drawing source exists outside the active action loop. | Highlight a verified control and clear the mark after the window moves. |
| Virtual pointer | Pending. A grounded control location is available as text. | Point without clicking or taking the physical cursor. |
| Drawing overlays | Pending. | Draw and clear a temporary diagram without modifying the underlying document. |
| Text overlays | Partial. The bar shows status, voice state, failures and results. | Place a short explanation beside the relevant control without covering it. |
| Interactive tutorials | Pending. | Advance only once the user has reached the expected screen. |
| Overlay customization | Pending. The bar has a fixed dark appearance. | Change and restore contrast and text size without touching system settings. |
| Contextual assistance | Tested in part. The read-only engine identified three visible Calculator controls, returning their current name, role and location. | Test changing layouts, selected and expanded states, and an unnamed canvas. General explanations remain open. |

## Customization and control

| Requested feature | Evidence on Windows | Next acceptance check |
| --- | --- | --- |
| Persistent preferences and instructions | Partial. Local model configuration exists. The bar has no instruction editor. | Save and restore preferences, with a visible reset. |
| Configurable global shortcuts | Pending. Ctrl+, and Esc are local to the bar. | Register and release a user-selected shortcut, and handle conflicts. |
| Action speed | Pending. Timing is fixed. | Offer paced and fast operation while keeping state checks. |
| Model speed | Pending. Model choice uses installed candidates and local inference settings. | Compare cold and warm starts on the 6 GB laptop. Never load two large models together. |
| Mic mute and unmute | Partial. The bar supports direct activation, mute and a 30-second idle timeout. | Verify the physical capture device releases after mute, sleep and closing the app. |
| Manual mouse and keyboard takeover | Partial. The host checks focus and some physical keys around input. | Distinguish the user from injected input. Pause, resnapshot and resume only the interrupted task. |
| Immediate cancellation | Partial. Pending launches can be stopped. An action already delivered to Windows may finish. | Test double-Esc outside the bar and spoken stop during model inference. |
| Memory reset | Pending. Session state is transient. | Explicitly clear prior target, conversation, queued work and any approvals. |
| Usage monitoring and notifications | Partial. On-screen status exists. | Show local model readiness and task duration without collecting transcripts. |
| Real-time safety monitoring | Partial. Password exclusion, fresh control references, readback and duplicate guards are present. | Test focus changes, UI replacement and conflicting instructions in page content. |
| Sensitive action review | Partial. Supervised engine presses require confirmation. Read-only snapshots cannot be used for input. | Bind a decision to one target and one operation. Reject stale approval and never automate irreversible deletion. |

## Workflows to test

These are proposed checks using copies or disposable projects. They are not app-specific routes or compatibility claims. The same desktop controls should handle all of them.

| Environment | First useful task | Independent evidence |
| --- | --- | --- |
| MATLAB | Adjust axis limits on a sample waveform. | The plot inspector reports the requested limits. |
| VS Code | Locate the first diagnostic in a scratch project. | The editor has the expected file and line selected. |
| KiCad | Find a reference designator and inspect its properties. | The selected symbol and reference agree. |
| LTspice | Inspect a sample simulation and locate the plotted trace. | The trace name and active plot match. |
| DAQNavi | Inspect an offline device configuration. | The expected channel is shown. No acquisition or hardware changes. |
| Photoshop and Lightroom | Adjust exposure on a disposable image. | The slider and preview change and undo restores the original. |
| Hermes Agent | Locate a profile setting. | Correct profile and setting shown without exposing secrets. |
| Windows | Navigate Settings and create a folder in a test location. | Settings navigation was observed. Verify folder creation and restoration separately. |
| Excel | Format a sample range and add a chart. | Values remain intact and the chart references the expected range. |
| Web browsers | Visit an explicit address, navigate a page and fill a practice form. | Address and new-tab checks passed in isolated Chrome. Check fields and stop before submission. |

## Boundaries and order

The supplied comparison includes product names, speed multipliers, operating-system versions and subscription estimates. Those are not measurements of this project. The Windows design uses local inference, CPU speech and accessibility observations. It does not require a particular cloud subscription or a continuous recording. No claim of zero retention across Windows, third-party browsers or model servers has been audited.

The next two engine checks are dark mode and test-folder creation. Verify all six scenarios on the same build before moving general multi-step execution into the bar. Next come intervention, live microphone and follow-up tests, then visual fallback and pointing. Persistent preferences should remain behind the gear.

Other platforms, an external SDK, MCP, simultaneous independent control of multiple monitors, unattended scheduling and webcam access have no acceptance result in this branch.
