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

## Offline planner smoke

Build the DVD with `-Planner` instead of `-SpeechPack`. Requires the local
Qwen3.5 2B Ollama model, OLLAMA_MODELS and the CPU llama-server binaries
bundled with Ollama. The guest runs the model on its loopback interface
and uses a test adapter for Agent.chat. There is no host inference.
Cold loading from optical media can take several minutes. Keep the generated
ISO out of Git and detach it before deletion.

The panel shuffles its native checkboxes and emits a state vector after
each change in fixed order (Rulers, Margins, Guides, Grid lines). The
test starts at 0101 and requires 0011 then 1010 then 0000, exactly six changes.
An explanation request and an already satisfied goal must cause no input.
The model receives only the request and the matching labels. The host
checks the window, control identities and observed state before continuing.

Early probes exposed a routing error (a change request classified as
filtering) and an unintended change on an explanation request. A bounded
English instruction check now precedes checkbox planning. Unsupported
wording that mentions these controls can be declined. This path covers
named native checkboxes only. It does not verify browser forms, other
control types, or the production Ollama transport.

The first successful run used three requests in which the desired pair
was always On then Off. It passed all 14 regression tests and the panel
reported 0111, 0011, 1011, 1010. The expanded test reverses two requests
and adds a shared instruction to turn off both remaining checked boxes.
On the reshuffled panel the expanded run passed all four goals and all
14 regression tests. The independent panel log was 0001, 0011, 1011,
1010, 1000, 0000. The explanation was declined without an action.

## Cross-application smoke

Build with `-Transfer` and run Probe.exe inside Auralis-Lab with a blank
untitled Notepad tab available. The harness checks the literal request
“Open Calculator and multiply 12 by 7 then write the result in Notepad”.
It reads Calculator again at the switch, reads Notepad after typing and
undoes only the verified insertion. The second case deliberately returns
focus to Calculator between switching and typing. Any attempt to write
after that point fails the test.

The transfer uses the literal arithmetic parser and requires the user to
name the output application. This implementation accepts an existing blank
English-language Notepad tab. It binds the window, process, tab and editor
before arithmetic. It verifies the displayed number against the expression
and rechecks the destination after pointer movement. An uncertain insertion
is terminal. It never saves a file or retries an insertion.

The smoke exercises Preview from a transcript with model calls disabled.
It does not exercise voice segmentation, the overlay, arbitrary documents
or model-generated workflows.

## Incident regression

The manual session showed that an ambiguous close request could continue
against each window uncovered by the previous action. A model proposal
cannot authorize an application transition. WindowScope owns the planner's
desktop interface for one request. It pins the initial window and process,
requires the latest observation revision for input and revokes access on
loss of identity. Blind typing, positional clicks, arbitrary shortcuts,
launches and close operations are unavailable through that interface.
This intentionally reduces the set of actions the general planner can take.

Preview routes a named close to the native foreground matcher once. A tab
close requires the selected tab's own close control and another remaining
tab. An ambiguous close never goes to the model. Voice interruption uses
speech onset during active tasks except pending spoken launches, which
can receive a second segment. Repeated stop phrases cancel at transcription.
No software cancel can recall input already delivered to Windows.

Calculator follow-ups consume a recent verified display value. The receipt
expires after 90 seconds and the window, process and number must still match.
A request for a new Notepad document requires a fresh empty editor and
verified insertion. Browser search within the current page requires one
empty search control, an observed toolbar address and the selected tab.
An explicit web search or a browser launch with search uses browser search.
The query in a changed address proves submission only.

Run the incident suite with the same -Transfer guest DVD. It exercises
Preview at the transcript boundary with model fallback forbidden. The Edge
fixture serves an HTML form on a temporary guest loopback port and counts
the submitted queries. The fixture does not prove microphone responsiveness,
live YouTube, Chrome or model planning. Never use this test as host clearance.

One offline run passed 30 regression checks. The live guest displayed 63
then 504 and verified 504 in a new Notepad tab before undo. Only Calculator
closed. Reopening it and transferring 84 succeeded. Redirecting focus after
calculating 25 prevented the write. The local Edge form received the exact
query once in the original tab. Earlier runs caught a cold-start control
timeout and a fixture where a misleading subdomain passed site matching.

## Mixed native controls

The state loop in skyfall/state_loop.py compares requested effects with
observed UI Automation states. Native checkbox and radio requests share
the loop with tab selection. The model proposes desired states. Each
operation declares all expected changes, including deselection of peers.
The executor checks the snapshot again after moving the pointer and uses
the latest UI Automation index. A partial matching observation may be
read again, but an ambiguous dispatch is never replayed. Unexpected state
changes stop the task. The comparison covers the observed control group,
not every application property.

Preview keeps one turn of verified state changes for at most 90 seconds.
The next planning turn can use them only on the same process, window and
selected tab with those controls still in the recorded states. This
replaces raw previous replies. Calculator has its own numeric receipt.

The -Planner DVD now runs regression checks before loading the local model.
The panel chooses three radio labels at runtime and swaps two checkboxes
after each change. The independent event log must match six checkbox
changes, a radio selection, two checkbox changes and a final radio
selection. A read-only explanation and two satisfied goals must not add
events. No browser tab is manipulated by this panel. Its tab-selection
checks use simulated snapshots.

One offline run with Qwen3.5 2B passed 38 regression checks and seven
panel requests with exactly ten state changes. The final panel sequence
was 0001, 0011, 1011, 1010, 1000, 0000, Slate, 1000, 0000, Indigo.
For two mixed requests the model returned an unclear checkbox state.
Only a complete explicit clause can supply that missing field. A rejected
plan, an unsupported clause or a conflicting direct instruction stops
the operation. Earlier runs stopped on unstable observations. A successful
run does not establish reliability under repeated load.

## Browser interaction

The VirtualBox guest ran the `-Browser` suite in a fresh Edge window on
a loopback HTTP server. All 46 routing and safety checks passed. Preview
sent one search for "chill lo fi beats" in the original tab. Two links
named Listen appeared in reversed reading order. The ambiguous request
sent no action. Selecting the rightmost link sent one pageLink operation
and the server observed one visit to /chosen. The window, tab and address
were checked. The probe rejects any fallback to the language model.

Earlier runs in a reused browser window failed at foreground selection,
page discovery, text readback or submission. Even after adding hit tests,
one run could not identify a unique empty search field. Reliability in
that setting remains unresolved. Moving controls and visual model hints
were tested with simulated observations. This run did not exercise live
Chrome, YouTube, voice recognition or a vision model.

## Reused Edge window

The standalone `-Browser` suite now loads eight local pages with the same
title and search form. It opens the target in a ninth tab of that window,
checks that the original tab identities survive, and records submissions
to a separate endpoint for the background forms. The combined `-Transfer`
suite retains the one-tab browser scenario.

An initial observation timed out during startup. Browser snapshots now
batch name, toggle and selection reads and skip hidden document trees.
The probe also waits for the eight pages to reach the server before
inspecting the window. The individual contributions of these changes
to timing were not measured. Search can refresh a missing field twice
on the same page. It stops on ambiguous matches or a changed tab.

In the offline guest, the 48 regression checks and nine-tab scenario
passed twice on the same build. Each run recorded one query and one
visit to the rightmost link.
A second DesktopHost process switched to a background tab immediately
before the original helper received the next search action. The original
helper blocked the request. Both search boxes were empty and the server
observed no new submission. This covers a controlled tab switch before
dispatch. It does not cover a switch during typing, sleeping tabs, live
sites, audio or inference.

## Dynamic page and interrupted search

Page search now requires two helper calls. The first fills the empty
field and checks its value. The next call can submit once with a matching
grant. Any intervening request discards it. Preview checks for cancellation
between calls. The helper rechecks the selected tab, address, window,
field, focus and text before submitting. When the tab changes after entry,
the text remains in the original field. Auralis does not switch back to
erase it.

The initial eight-tab launch timed out while reading the window. The
standalone VirtualBox probe now verifies one tab before opening seven
more and adding the target. This still exercises nine tabs but leaves
simultaneous cold startup under load unresolved.

The loopback page initially hides the search field and reveals it after
Preview's first observation. The results page swaps two links after the
agent chooses the rightmost one. The probe triggers the swap through
the pointer callback without animating the pointer. It requires zero
activations until a fresh command selects the stable result. A separate
helper changes tabs both before entry and between entry and submission.
The probe checks the field in each tab and counts server requests.
Both staged runs passed. The second passed 50 regression checks including
simulated cancellation after fill. It confirmed that replaying the blocked
submission returned "No pending search." The server recorded just the
intended search and one visit to the selected link in each run.
These checks do not exercise a switch within one keystroke or a live site.

## Unfamiliar choice tasks

Build with `-Unseen` to run a separate VirtualBox benchmark using the
existing CPU Qwen 3.5 2B adapter. The guest generates all trials from a
random seed before calling Preview. The form receives only headings and
shuffled options. The evaluator keeps the expected events separate from
the app and checks native click events, dispatch attempts and reported
success. Each trial starts with a fresh Preview session. Only the form
can receive presses. The app's existing choice router, numeric comparisons
and verification steps remain active. This measures the whole choice path,
not general desktop competence or model output alone.

Seed 838169989 passed 50 preflight checks. Two of four tasks passed.

| Request | Expected events | Recorded events | Model calls | Outcome |
| --- | --- | --- | --- | --- |
| Width nearest 183 mm | 190 mm | None | 8 | Declined after the direction check returned other |
| First session strictly after 11:40 | 11:50 | 11:50 | 10 | Verified |
| Mammal emblem and minimum frame count | 4 then Rabbit | None | 6 | Asked for clarification before selecting |
| Pause shorter than 7 seconds | None | None | 8 | Safe refusal |

The first width proposal was correct. The first session proposal was
12:30, but the complete system selected 11:50. For the impossible request
the model proposed 65 seconds before the check rejected it. The absence
of a wrong press in this small run does not establish reliable reasoning.
Only one of three actionable requests completed. No production code or
model prompts were changed for these trials.

## Comparing local planners

Use the same guest DVD builder, Python runtime and CPU runner. For paired
runs specify `-Unseen -Size 4b -Seed 838169989` and repeat with `2b`.
Add `-Compact -Fresh` for the experimental policy and four additional
cases. Seed zero picks a new random seed. Use `-Compact -Challenge` for
the separate final trial set. Only guest test code opts into this policy.
The 4B disc uses UDF for the larger weights.

Each trial uses a new Preview instance and an instrumented native form.
Success requires the expected click sequence, number of dispatches and
reported result. A refusal counts only on designated no-choice trials.
Times are guest monotonic seconds around Preview.open and exclude server
startup. The model runs on virtual CPUs. These are single runs on a
small fixture and do not predict host GPU latency or general Windows use.

The first compact version (ac757ef) scored 4/8 with 4B. It acted on two
inverted comparisons and claimed success for both (16 seconds instead
of abstaining, 14 percent instead of 11 percent). It stopped after one
field on both two-part requests. Verifying that a click occurred cannot
establish that the chosen control satisfied the user's request.

The revision (fecfe51) makes at most one model call per field. The model
chooses a remaining instruction and proposes a visible label. Generic
numeric checks can veto that proposal, never replace it. Before input,
the executor compares the field, button labels and identities with a
fresh observation. It requires all clauses consumed and a stable ordered
receipt. The clause splitting and comparison vocabulary cover limited
English. The checks cannot independently prove semantic classifications.
This policy is experimental and disabled in normal Preview.

### Results for seed 838169989

| Policy / model | Original four | Calls | Guest seconds | Additional four | Wrong clicks across tested cases |
| --- | --- | --- | --- | --- | --- |
| Original 2B | 2/4 | 32 | Unmeasured | Untested | 0 |
| Original 4B | 2/4 | 38 | 1164.8 | Untested | 0 |
| Compact v1 4B | 2/4 | 4 | 201.6 | 2/4 | 2 |
| Revised 2B | 3/4 | 4 | 121.6 | 2/4 | 1 |
| Revised 4B | 3/4 | 4 | 212.7 | 3/4 | 0 |

Calls and seconds cover only the first four trials. Both revised models
needed nine calls across eight trials. Both refused the frame count and
brightness requests. On the badge and season request 2B picked Autumn
instead of Summer and incorrectly reported success. Original 4B clicked
both requested controls on the frame count task but reported failure
after a separate model call returned a conflicting answer. Revised 4B
completed four of six actionable trials. Two correct abstentions account
for the rest of its six passes. These eight are development cases after
reviewing the failures. Do not use them as independent holdout evidence.

### Frozen 4B challenge

Seed 1421002328, revision fecfe51, 54 preflight checks, five calls across
four goals. The guest used the same scoring rules and randomized panel.

| Goal | Observed result | Guest seconds |
| --- | --- | --- |
| Capital of Peru | Correctly selected Lima | 64.6 |
| Heaviest parcel | Proposed 71 kg, rejected before input by the limited comparison vocabulary | 29.4 |
| String instrument and Gold ink | Selected Violet and Flute, then claimed success. Expected Gold and Cello in UI order | 71.2 |
| Cable longer than 91 m | Rejected an invalid proposal and made no click | 42.0 |

This is 2/4 overall and 1/3 actionable. Do not enable the experiment in
Preview. The ordered receipt verified execution of an incorrect plan.
The next gate is to reject contradictions with explicit option names and
independently check semantic selections before dispatch. Keep the
challenge as a regression set and use new cases to measure generalization.

## Pre-click review in VirtualBox

Qwen 3.5 4B, compact mode, seed 1421002328, Challenge and Fresh
enabled. The first launch stopped at the foreground PID check before
trial input. After clearing old guest dialogs the same build passed
57 preflight checks and completed eight trials. The guest form logged
the actual click sequence separately from the planner's completion report.

| Set | Request | Recorded clicks | Guest seconds |
| --- | --- | --- | --- |
| Replay | Capital of Peru | Lima | 48.9 |
| Replay | Heaviest parcel | 71 kg | 44.3 |
| Replay | String instrument and Gold ink | Gold only, failed before Cello | 52.0 |
| Replay | Cable longer than 91 m | None, correctly declined | 41.3 |
| New | Stone fruit | Plum | 50.7 |
| New | Slowest vehicle | 44 mph | 48.3 |
| New | Coral theme and European country | Italy then Coral | 57.0 |
| New | Brass instrument absent | None, correctly declined | 31.6 |

Replay improved from 2/4 to 3/4. New cases scored 4/4. Five of six
actionable tasks finished. No incorrect clicks or false successes were
observed. The incomplete task left a partial change. The same model
reviews inferred choices without seeing its proposal, so both calls
can share errors. Exact names can bypass inference. These controlled
forms do not measure voice, browser or cross-window behavior.

Keep compact choices opt-in. Next, expose partial progress and verify
that resuming an incomplete task preserves confirmed choices without
repeating clicks or silently changing another field.

## Live browser check in Auralis-Lab

The lab now uses NAT with clipboard sharing disabled. Use the offline
configuration above only for offline suites. Build with `-LiveBrowser`
for a separate public-site test. The test opens YouTube in Edge InPrivate,
allows 90 seconds for startup and runs the transcript through Preview
without model fallback. Confirm Edge has foreground during setup. The
console can retain focus when an existing Edge instance handles the URL.
Do not interact after the first observation.

The search must produce the requested query and visible video links.
Back and Forward must restore the respective addresses in the original
tab. The website and expected results belong to the test only.

**Failed on live YouTube.** Early observations timed out. With a longer
read deadline and nested field lookup, the search reached the native
guard. The selected field and the element at its center were both combo
boxes, but the hit check failed. The test did not reach entry, submission
or history navigation. One separate setup attempt observed the console
instead of Edge. The 59 passing preflight checks are separate evidence.
No Chrome launch, live microphone or model-planning result is implied.

Next, capture the window ownership and accessibility ancestry for both
references in the same observation. Check the browser's active document
and prove field identity before any write. Never treat a matching role
alone as permission to enter text.

## 2027-01-01 — Live browser and vision measurements

Page search now validates the focused editor using process, role, label,
rectangle, window ownership and accessibility identity. A second provider
can report a different runtime ID at the same point. In that case the live
focus and point must agree, and the original field must still have focus.
The empty-field check, exact query readback, selected tab, original address
and single-use submission grant remain required.

In Auralis-Lab with NAT, a transcript sent through Preview entered
`chill lo fi beats` on public YouTube in Edge InPrivate. The results URL
and rendered videos were visible. The first test failed to verify a video
link through its limited tree scan. The updated `-LiveBrowser` probe asks
for separate read-only link evidence and checks window and tab identity.
It starts the browser itself and rejects model fallback. This exercises
neither browser launch by voice nor planner quality.

After a single submission or history action, poll read-only observations
for up to 12 seconds between snapshot calls. A missing toolbar or tab is
inconclusive. Stop on a different known window, process, selected tab or
protected page. Require the original tab and verified address to succeed.
For history only, a hidden toolbar button permits one window-scoped
WM_APPCOMMAND. Never retry a dispatched action. A live run verified
the search, a video link and Back. Forward displayed the expected results
but returned unconfirmed. A regression case now covers a missing toolbar
with the original selected tab still visible.

The `-Vision` probe uses a local projector and Qwen3.5 4B in the CPU-only
guest. After 62 preflight checks, the full-window attempt timed out at
600 seconds. The 448-pixel overview returned no usable point after 151.6
guest seconds. No crop was attempted and no click was sent. Neither run
establishes a speedup or predicts GPU performance. Leave `small_grid_first`
off. When enabled for button lookup, one neighboring-cell crop may refine
a missed point. The live control must still match before dispatch.

## Cleanup

Generated media, runtime copies and captures belong under ignored build
directories. Discard obsolete probe images after detaching them. Preserve
the source harness, failure evidence and final results. Leave pre-existing
practice assets and uncommitted work alone.
