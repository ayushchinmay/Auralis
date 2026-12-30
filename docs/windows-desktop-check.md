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
