# Windows preview trial

These observations apply to the development preview on the 6 GB Windows laptop. The standard launcher and public installer are separate builds.

## Context and vision follow-up

A temporary Chrome profile with three local test tabs exercised the actual floating bar with synthetic speech and one wake phrase. The first page asked about the color of a square painted on a canvas. The labels and their order stayed fixed across two runs. The second screen asked which item was a fruit.

| Spoken turn | Independent observation |
| --- | --- |
| “Hey Cursor, I want you to solve this.” | Qwen chose Orange on the orange variant and Blue on the blue variant. Both then selected Plum. The test page entered its success state. |
| “Close this Chrome tab.” | Only the selected tab disappeared. Two remained in the original window. |
| “Go to the next tab.” | The active tab identity changed. |
| “Now close it.” | Only the newly selected tab disappeared. The other tab remained. |
| “Undo.” | The remaining page received the Undo action and entered its expected state. |

No approval dialog appeared. All six dispatches on each run had the visible AI pointer at the target. A separate last-tab attempt was blocked. Before the context fix, “Now close it” failed because the model supplied a generic browser name.

Windows also opened Network & internet from “The network settings on Windows.” A new snapshot showed the selected navigation item and matching heading. No setting was changed.

A separate read-only trial opened the public Absurd Trolley Problems page in a temporary profile. The first scan filled the 150-control budget with individual letters. After prioritizing browser controls and filtering isolated glyphs, Windows returned both answer buttons. Qwen chose “Pull the lever” and the native label check matched at the target point. No selection was submitted. This checks grounding only. There is no claim of a correct moral answer or of completing the game.

## Earlier voice session

The input was Windows speech synthesis streamed as 16 kHz PCM through the normal endpoint detector, CPU Parakeet decoder, wake gate, floating bar, local Qwen planner and Windows executor. The test replaced microphone capture only. No approvals were granted by the harness. Times below run from accepted transcription to the bar's receipt and exclude speech recognition and initial model startup.

| Spoken request | Independent observation | Seconds |
| --- | --- | ---: |
| Hey Cursor, open Calculator and multiply nineteen by eighteen times twelve divided by four plus five. | Windows exposed “Display is 1,031” after evaluating the expression. | 9.31 |
| Show the Sound settings in Windows. | Settings was foreground with Sound exposed as both a button and a text heading. No setting was changed. | 1.01 |
| Close Calculator. | Calculator was in the background before the request. Its original window handle ceased to exist after normal close. | 0.97 |

Only the first request included the wake phrase. During the first task the cursor occupied 69 sampled positions. Windows reported the cursor visible between requests. On launching the preview separately the microphone helper reported ready. Recognition of live speech, accents and noisy rooms is unmeasured.

## Visual grounding

The local vision model was `ahmadwaqar/holo-3.1:4b-q4`. The app requests a pair of integers on a 0–1000 grid with thinking disabled. It checks the proposed point against a Windows button label and rechecks it before dispatch. The original image stays in memory. The planner and visual model take separate turns on the GPU.

- A disposable Windows form replaced all four button labels after the first action. Holo located Details at [752, 229] and Preview at [258, 729]. Both labels matched and the form independently reached its success state. Initial attempts to bring the fixture forward failed. A separate attempt stopped when the legacy button provider omitted the optional password property. The host now accepts a missing value only on non-password buttons. The first successful trial reloaded the model for each step and took 7.18 and 5.95 seconds for visual lookup.
- After adding reuse within a single task, two attempts to repeat the form test could not acquire foreground focus. The executor did not interact with another window.
- On a fresh Calculator window with forced vision, Seven and Plus matched. Three returned [500, 835] with no readable button at the point. The task failed safely. The display still showed 7 with a pending addition. Lookup times were 6.48, 0.50 and 0.53 seconds. Ollama reported 8,192 context and full GPU residency for Holo. After the task the loaded model list was empty.
- The normal path uses Windows accessibility for named controls. The optional image check can cost several seconds and can fail even when a native label exists. A changed screen is evidence of a transition only. Review actual outcomes for open-ended tasks.

## Remaining limits

The model can omit steps, select the wrong target, or produce poor drawings. New sketch geometry was inspected separately from Paint to avoid changing an existing document. No final visual-quality pass was awarded. A blank drawing area can receive strokes immediately. A marked or uncertain area requires review. A save prompt stays open for the user.

No Gemma model was run in this trial. No weights were changed or trained. Results here are local observations, with no competitor benchmark.
