# Desktop control check

30 December 2026, physical Windows laptop. Local source checkout. The helper ran directly. No model selected actions. This is not a voice or end-to-end task result.

| Requested operation | Observation |
| --- | --- |
| Open Calculator | The first launch timed out because Windows owned the outer frame. After resolving the child process identity, the host found the same running Calculator window. A normal foreground request initially failed. The accessibility focus fallback succeeded and a subsequent foreground query matched. |
| Open Task Manager | The launch produced a matching foreground window. A later switch failed before the focus correction. The corrected switch was independently checked after 400 ms. |
| Open Spotify | Both a fresh launch and a switch to the running app produced the intended foreground window. No playback action was issued. |
| Type in Notepad | Checked a new untitled editor was empty. Sent 11 characters, read back exactly “hello world” on a new snapshot, undid the test text and confirmed the document was empty. |
| Press a Settings button | Opened System from Home. The screen changed from 47 to 65 elements. Home was no longer a button. Re-read the controls and pressed Back. The original 47-element Home screen returned. No setting was changed. |
| Press a Chrome button | A private profile opened without focus on three attempts. On the first later attempt with a focusable child fallback, Chrome came forward. Invoking New Tab changed the observed tab count from one to two. The private browser closed with exit code 0. |

The program treats a provider accepting an invocation as dispatch only. The counts above came from new snapshots. None of these checks clicked a model-selected coordinate or used a personal browser profile.

The gate exercises a subset of the host. Full takeover monitoring, global double-Esc, screenshot capture, menu windows, long-text paste and broad keyboard control have not been validated. Short text entry is limited to an empty editable field. Presses require an accessible control. There is no blind click fallback.

## Local model checks

The run used Qwen 3.5 4B on the laptop via a local Ollama process, with thinking disabled and an 8,192-token context. Each run used the same helper and model session. The two target applications were already open. The timing below is the final engine test, including initial model load in the first cell. This did not time the microphone, first startup of the UI or a new install.

| Exact request | Run 1 | Run 2 | Run 3 | Independent check |
| --- | ---: | ---: | ---: | --- |
| Can you open up Calculator please | 16.80 s | 0.99 s | 0.69 s | Foreground handle matched the running Calculator on all three attempts. |
| Open Notepad and type hello world | 2.07 s | 1.69 s | 1.62 s | Open, type into the currently observed document, new snapshot, exact comparison, undo and blank check on all three attempts. |
| What windows do I have open? | 0.32 s | 0.18 s | 0.15 s | Eight titles matched a second live enumeration and the foreground remained unchanged. This uses the same enumeration implementation, so the comparison does not prove that it listed every window. |

No wrong click or false success was observed in these runs. No button presses were proposed in these three scenarios. These runs preceded the browser work below. System theme changes and folder creation have not passed the three-run gate. The agent remains separate from the everyday launcher.

## Bar check

The Windows bar smoke check showed only the 460 × 60 bar at the laptop’s current scaling, opened the dark settings panel and closed via the hover button. It also rejected a late transcript after typing started. The first check read the window before layout settled. The first standalone audio helper build lacked its System.dll reference. Both passed on rerun.

In a separate interactive test the bar received typed “Open Calculator”. A synthesized English “Open Notepad” was decoded as “Open notepad” by the local CPU recognizer and passed into the bar’s transcript handler. Comparing the result to the older engine run’s window handles failed. Checking current process ownership confirmed both new windows. This did not test microphone capture, room noise, accents or endpoint latency.

## Website navigation and read-only questions

**Go to bbc.co.uk** ran three consecutive times with local Qwen in 7.43, 0.75 and 0.72 seconds. Each run used a separate disposable Chrome profile on Windows. The harness substituted an owned Chrome launch for the normal default-browser dispatch, leaving the user's usual profile alone. It checked the process that owned the foreground window and re-read the address after the engine returned. The browser exited after each test and the temporary profiles were removed.

The first two development trials opened the requested site but Qwen proposed going there again. The duplicate guard stopped both requests. The next attempt completed twice before repeating. A simple yes/no prompt also confused single and multiple tasks in a text-only check. The final implementation asks Qwen for an action count and rechecks the address in the same window. The count is a heuristic. A change of window or a second, unverified step prevents confirmation. A matching toolbar address is evidence of navigation only. It does not establish that a specific article loaded or that a form was submitted. The default browser handoff and voice recognition of URLs still need live testing.

**Questions about Calculator** used the running Windows application. The helper reported Backspace at middle right, Open Navigation at upper left and Decimal separator at lower right. The foreground stayed unchanged in each check. Windows did not expose the history or division controls in the tested view. The assistant declined to identify them. The native host also rejected an action using a read-only observation. The model can still select a semantically wrong visible control. Rechecking the UI verifies its identity, not the model’s understanding.

See the [feature checklist](windows-feature-coverage.md) for remaining acceptance checks.

## Supervised bar preview

The separate preview uses the same command bar and a restricted engine session. It does not mark the full automation or voice gates complete.

- A synthetic English request for Calculator passed through the speech endpoint, CPU Parakeet, the bar and local Qwen. The foreground title matched. A second synthetic question on the same mic activation listed the same windows as a new Windows enumeration and left focus unchanged.
- The first automated Return key was sent to a background test widget and timed out. The typed retest used the bar’s Send button. The controller brought Notepad forward and typed “hello world”. An independent snapshot confirmed the exact text. Undo restored a blank document.
- Stopping the first request prevented dispatch, but the next launch timed out. After limiting native process interruption to an in-flight action, Stop preserved the foreground and the next Calculator launch succeeded.
- Synthetic speech also completed the two-step Notepad request with text readback and verified undo. The speech source in the test was synthesized PCM, with no physical microphone access. Ambient noise, accents and the user’s own input device remain untested.

## Supervised sequences and cursor, 30 December

This check used the separate Windows preview on the laptop with Qwen 3.5 4B. Test code restricted permitted button sequences and other actions to the expected test operations. Interactive use requires approval in the bar. The checks used fresh accessibility observations, actual window handles and isolated browser profiles. The captures and temporary profiles stay in ignored artifacts.

| Request | Observed Windows state |
| --- | --- |
| Open Calculator and add eight plus nine | The display read 17 and the expression read 8 + 9 =. A separate close request removed the Calculator window handle. |
| Open Calculator and calculate six times four | The warm bar run took 2.37 s. The expression read 6 × 4 = and the display read 24. An earlier run timed out on window activation. The host now retries focus on a matching window if the previous foreground is unchanged. |
| Open Chrome and search for Gmail | A new tab in the isolated Chrome instance had the search term in its address. The warm engine run took 1.36 s. |
| Open Calculator and calculate six times four, then open Chrome and search for Gmail | One engine request took 17.61 s including cold start. The display changed to 24. The browser gained a tab and the loaded Google results showed Gmail. The harness started an isolated Chrome instance before dispatch. |
| Open Paint and draw a mountain | Partial. A first output exceeded its budget. A second failed a canvas check. The revised path generated two physical strokes with 169/169 and 134/134 sampled points changed. The result looked more like a tent. The subject was not verified. The ambiguous speech transcript with “and paint” remains unreliable. |

The system pointer stayed independent during UI Automation. A screenshot showed the separate pointer with mint sparkles over a live button. Native hit testing reached the Calculator window and keyboard focus stayed there. Contact animation was not measured frame by frame.

A local synthetic speech sample entered Parakeet through the audio endpoint, producing “Open calculator and add 8 plus 9.” The bar verified 17 in 2.15 s from transcript dispatch. This excludes recording time and human approval time. The initial harness exited before the speech worker and produced a DLL cleanup error. Waiting for the worker as the preview does resolved the error on the next run. The physical microphone is untested.

A read-only visual test deliberately requested the Equals control even though accessibility provided it. Qwen was unloaded, Holo returned [877,909], and the native lookup read Equals. No point was clicked. The running list became empty and Qwen answered the next window query. This tests the swap and label check. It does not establish automatic recovery on an inaccessible app.

The earlier fallback-only probe scored 8/14. The subsequent full next-step check scored 9/14 on synthetic screens. These checks use different paths. The final failures were opening a new tab, saving, scrolling, explaining a dialog and closing a tab. The model proposed the Close button for a Save task. No generated action ran in these probes. Review every proposed button. The preview still needs supervised use. The full release gates remain open.
