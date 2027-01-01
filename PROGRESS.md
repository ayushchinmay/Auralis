# Auralis | Evidence through 2027-01-01

**Status: experimental.** The complete user workflow has no demonstrated end-to-end pass. All new interactive tests ran in VirtualBox. The request to share this review packet pauses further feature work.

## User-reported failures

The first Calculator operation worked, then “multiply that by 8” produced narration without a second calculation. Browser link selection needed retries. A follow-up search escaped YouTube into a new tab. A request to close Chrome also closed Calculator and ChatGPT before the user intervened. That last incident is the highest-severity failure.

## Changes on the local branch

- Bound the planner to a window, process and current revision. Named close routes separately and should execute once. Calculator follow-ups use a verified display receipt with a 90-second expiry.
- Search requires one empty page field. Check the focused editor's owner, geometry, role, label and live identity, then verify exact text before consuming a one-use submit grant. Nonempty fields remain a limitation.
- Observe after dispatch without reissuing input. Reject known scope changes. Use a window-scoped history command if the corresponding browser toolbar button is hidden.
- Added a read-only document link query for the live test. It can inspect loaded links below the fold when ads fill the viewport. This does not demonstrate clicking those links.

## What was actually observed

| Experiment | Outcome | Interpretation |
| --- | --- | --- |
| Qwen3.5 4B frozen choice challenge at fecfe51 | 2/4 overall, 1/3 actionable. One wrong pair was reported as successful. | Unacceptable for unattended use. |
| Later choice checks | 3/4 replay and 4/4 fresh on a small synthetic panel. | Replays are contaminated by prior debugging. No web generalization claim. |
| CPU vision, real YouTube | Full frame timed out at 600 guest seconds. A 448-pixel overview yielded no usable point after 151.6 seconds. | No usable zone prediction, no crop evaluation, no click. Grid disabled by default. No GPU timing or training. |
| Regression suite | 63 checks explicitly observed passing before a further toolbar regression was added. | Mocks and routing checks cannot establish product usability. |
| Live Edge InPrivate, real YouTube | Search rendered the requested results on multiple runs. One verified a video URL and Back. Forward visibly returned to results but verification failed. Another encountered sponsored cards and found no visible video link. | Several setup runs also failed window identification or focus. No reliable success rate. |

## Final run at 126191c

One live run passed the updated preflight suite and verified the exact search query, a YouTube watch link, Back to the original address and Forward to the results in the same Edge tab. The test itself launched Edge on YouTube. It sent “Good, now search for chill lo fi beats in YouTube.” followed by “Go back.” and “Go forward.” Model fallback was disabled. The runner left multiple test windows open in the guest, a source of setup variance.

This is one successful transcript run. It does not test launching Chrome, choosing a YouTube result from a web search, inferring the site from an unqualified follow-up, clicking a video, using the microphone, or closing a window safely. The user has not accepted this build.

Local evidence in the original worktree's ignored build directory includes archJ5.png (final pass), archF1.png (Forward unconfirmed), archG1.png (sponsored results) and archSmall3.png (vision abstention or unusable output). No screenshots, recordings, models or new implementation files accompany this three-document upload.
