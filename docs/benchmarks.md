# Open Computer Use measurements

## Windows 0.236.0 control selection and interruption

The [released installer](SHA256SUMS-0.236.0.txt) placed 57 rings on the
right controls and declined 15 requests with no valid target. No control
was activated. Each ring was observed as a click-through overlay on a
private Windows desktop and its center checked against independent
WinForms fixture coordinates within two pixels.

| Query | Windows 0.236.0 | Archived Freefall matcher |
| --- | ---: | ---: |
| Exact label and role | 15/15 | 15/15 |
| Ordinal | 15/15 | 15/15 |
| Relative position | 18/18 | 5/18 |
| Partial label | 9/9 | 9/9 |
| Correct refusal | 15/15 | 6/15 |
| Total | 72/72 | 50/72 |

The [Freefall observations](grounding-evidence.json) came from a pinned
matching function on equivalent GTK layouts. The 72 questions are a known
development set. Neither competitor ran here. There is no Skydive score
for these grids or comparable competitor timing for these measurements.

| Windows operation | Samples | Median | 95th percentile |
| --- | ---: | ---: | ---: |
| Parse and look up the control | 72 | 107.7 ms | 177.8 ms |
| Parse through first verified ring position | 57 | 232.9 ms | 299.6 ms |
| Stop a stalled handoff | 12 | 3.4 ms | 27.1 ms |

The first two clocks start before parsing, after helper startup. Ring
position was polled at 10 ms intervals with Instant motion and no model.
The interruption test simulated Stop and an input tick change at three
stages each for Settings and Explorer. It measured from signal injection
to controller return and confirmed the stalled helper exited without a
retry. It excludes physical keyboard and mouse detection time.

To rescore the [recorded observations](windows-release-0.236.0.json) on
Windows, run the following from the lab checkout.

```powershell
python -B -c "import json,pathlib,benchmarks.windows_release_check as b; print(b.summarize(json.loads(pathlib.Path('docs/windows-release-0.236.0.json').read_bytes())))"
```

For a fresh run put the matching installer in `artifacts/distributions`
and run `python -B -m benchmarks.windows_release_check` on a Windows lab
branch. The test installs in a temporary profile and writes a new report
under `artifacts/runs`.

## Windows 0.227.0 voice shortcuts for editors

The [Windows installer](SHA256SUMS-0.227.0.txt) passed offline
verification of the embedded runtime, application and 14 helper hashes.
Tests checked all 25 destinations in Word, Excel,
PowerPoint and both KiCad editors against the local navigation catalog.
They also checked the speech grammar with 12 saved routines, cancellation,
wrong-window rejection, review and automatic dispatch with simulated input.

The installed tests ran on inactive desktops with the microphone off.

| Case | What passed |
| --- | --- |
| Speech recognition | The packaged Windows recognizer matched all five displayed examples spoken by synthetic Zira. It rejected “Open freeze panes” without “here.” This test did not dispatch commands. |
| Office | Simulated recognized requests exercised the real review prompt and a WPF ribbon fixture. Escape cancelled. Approval opened Margins, Freeze Panes and Slide Size without clicking an item. |
| KiCad | The PCB and Schematic editors each opened Help → List Hotkeys in the initiating window after explicit approval. Both used blank profiles and simulated recognized requests. Library files stayed unchanged. |
| Model setup | Simulated model responses exercised all three roles, Stop, stale-offer rejection, download consent and saving a preference without network access. |
| Regression checks | Cursor previews passed at all four speeds. A three-step Chrome task reached History, Downloads and Extensions in one window and left a second window alone. |

The upgrade from 0.225.0 passed restart, recovery and uninstall checks.
The test profile retained preferences, a saved routine and a personal-note
fixture. Physical microphone accuracy, real Office installations and
competitor performance remain unverified. See the [fixture commands](workflow.md#windows-x64-installer).

## Windows 0.226.0 model setup

On the 6 GiB Windows laptop, **Settings → Models → Test installed**
ran a routing check against a temporary local Ollama server.
The [Settings window](settings-models.png) shows the results of that run.
It used the installed candidates, a context of 2,048 tokens and a fixed
JSON request. No new weights were requested.

| Candidate | Reported load | Warm request | GPU residency | Outcome |
| --- | ---: | ---: | ---: | --- |
| qwen3.5:4b | 3.36 s | 144 ms | 2.86 GiB | Passed first by rank and released |
| qwen3.5:2b | 4.61 s | 92 ms | 2.18 GiB | Passed and released |
| gemma4:e4b | — | — | — | Over budget before loading |

Each time is one sample. The first column of timings comes from Ollama.
The warm column measures one follow-up request. These results do not
measure full task latency, navigation accuracy or competitor performance.

The first packaged build passed model selection, cancellation and explicit
download consent with simulated service results. On inactive desktops it also
passed the four cursor speeds and three-step Chrome navigation. A disposable
upgrade from 0.225.0 retained settings, a routine and a test note through
recovery and uninstall. The [rebuilt package](SHA256SUMS-0.226.0.txt)
normalizes line endings in one Python source file. Its payload, checksum
and embedded runtime passed offline verification. This intermediate build
was superseded by 0.227.0, which received the installed checks above.

## Windows 0.225.0 tab and page shortcuts

The [Windows build](SHA256SUMS-0.225.0.txt) passed the four shortcut
cases below. Chrome and Edge each opened two windows in a shared
disposable profile and browser process. Both windows contained offline
tabs with the same destination titles. The task started in one window.
A separate Windows UI Automation reader checked the selected browser
tab and the visible paragraph in each window after each action.

| Input | Chrome | Edge | What the reader verified |
| --- | --- | --- | --- |
| Quick bar | Pass | Pass | Escape cancelled a pending switch. A fresh switch selected the GitHub fixture. Enter could not undo it, and a click restored the initial selection. A combined request found the first matching paragraph in Meeting Notes. Next, previous and a fresh literal search moved to the expected passages. |
| Voice shortcut | Pass | Pass | Synthetic Zira speech went through the local recognizer. Escape dismissed one review. After approval, a fresh request selected the requested tab, another found the first passage in Meeting Notes, and a follow-up reached the second passage. |

The second window stayed on its initial tab. The typed tests preserved
the Ask draft. Neither path launched an app or called a language model.
Audit events contained none of the test title, phrase or draft markers.

The fixtures simulated shortcut delivery, focus, the physical input clock
and microphone input on inactive desktops. They exercised the actual
Quick bar, browser tab strip, page accessibility tree and native helpers.
The tests verify selection and scrolling. They do not measure overlay
appearance, real-world microphone accuracy, or competitor performance.

The installer passed update from 0.224.0, native overlay self-tests,
restart, recovery and uninstall in a temporary profile. It retained the
test settings, saved routine and synthetic note.

## Windows 0.224.0 Sudoku shortcuts

The [Windows installer](SHA256SUMS-0.224.0.txt) passed four isolated
shortcut cases. Each case used two actual browser windows with the same
title in one process, each displaying a different script-free offline
board. A separate UI Automation reader checked all 81 cells in both
windows. The other board stayed unchanged in every case.

| Input | Chrome | Edge | Verified behavior |
| --- | --- | --- | --- |
| Quick bar | Pass | Pass | A check left the grid intact. Enter alone could not fill by default. Clicking solved the board. With automatic filling on, Esc cancelled the next request and Enter solved on a fresh request. Click-only Undo restored the original grid after each solve. The Ask draft stayed intact. |
| Voice shortcut | Pass | Pass | The local recognizer heard “Solve Sudoku here” from synthetic Zira speech. Escape dismissed one review. Confirming Fill on a new turn solved the original board. Switching to Quick bar allowed click-only Undo. |

Shortcut delivery, focus transfer and the physical input clock were
simulated on inactive Windows desktops. No microphone, live website or
language model was used. The checks cover the grid and approval outcomes.
They do not measure animation quality, live speech accuracy or competitor
performance. Separate unit tests cover resuming an interrupted fill and
refusing a changed grid.

An isolated update from 0.223.0 also passed the recovery, restart and
uninstall checks. Preferences, the saved routine and a synthetic user
note were retained.

## Windows 0.223.0 Quick bar in more editors

The [Windows installer](SHA256SUMS-0.223.0.txt) ran on inactive desktops
in disposable profiles with simulated shortcut input and focus. Parser
tests cover 54 additional Office destinations and 42 additional KiCad
destinations. The installed checks below tested specific paths.

| Environment | What the test checked |
| --- | --- |
| Synthetic Word, Excel and PowerPoint ribbons | The real Quick bar and UI Automation helper reached Page Number → Top of Page, Conditional Formatting → Highlight Cells Rules, and Arrange → Align. Each path fit the footer. Escape and a mid-route stop worked. No gallery item or decoy was activated. This fixture does not test an installed Office ribbon. |
| KiCad 10 PCB Editor and Schematic Editor | Each real editor opened Preferences in the original process. A separate reader confirmed Grids under PCB Editor and Field Name Templates under Schematic Editor. Both rejected a lookalike window. |
| KiCad PCB Editor in Ask | A synthetic voice request opened Colors. The panel revisited it, then selected Toolbars, Grids, Editing Options, Display Options, Hotkeys and Common. A reduced action limit blocked opening the dialog. |
| VS Code | One local request mapped changed files to Source Control and files with errors to Problems. After unloading the model, a second turn repeated both, then a third reused only the first match and opened Output. Typing that last request one character at a time did not trigger a reload. |
| Chrome | History, Downloads and Extensions opened in order. A second window in the same process stayed unchanged. |

The two KiCad Quick bar checks observed no microphone use, model call,
app launch by the assistant, project file or library-table change. KiCad
rewrote the representation of one default in each disposable profile,
from `0.800000011920929` to `0.8` in `hicontrast_dimming_factor`. The
test allows only that exact substitution in the checked settings files.
Separate read-only checks on this laptop accepted the installed executables
for all five new targets under the app's existing path and signer policy.
An upgrade from 0.222.0 in a disposable profile passed restart and
uninstall checks. The recovery copy, preferences, saved routine and test
note were preserved.

### VS Code suggestion timings

Two isolated runs used the [same two-part question](#windows-02220-quick-bar-planning).
Both selected `qwen3.5:4b` with no reported VRAM spill. Each row
represents one observation on this laptop.

| Local AI state | Background preparation | Enter to suggestion | Repeated suggestion after unloading |
| --- | ---: | ---: | ---: |
| Cold | Off | 7,480 ms | 6.6 ms |
| Prepared after idle | 6,520 ms | 504 ms | 6.1 ms |

The second run enabled both optional typing preferences, advanced the
idle deadline to trigger a real eviction and inserted the first clause.
The lab waited for the synthetic load to finish before completing the
question. Pressing Enter sooner would include any remaining wait. The
repeated suggestion time measures insertion of the full question through
the bar refresh. These figures exclude app navigation and verification.
Neither run measured a competitor or physical input on the active desktop.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tools/code-ai-ready tools/code-ai office/tools pcb/tools schematic/tools pcb/named-pages tools/chrome-triple
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.222.0 Quick bar planning

The [packaged build](SHA256SUMS-0.222.0.txt) ran in disposable profiles
on inactive Windows desktops. Both AI trials used this request in VS Code.

> Show me which files I changed then show me the files that have errors

| Mode | What the installed app did |
| --- | --- |
| Automatic opening enabled | One Enter triggered one local request. Source Control opened, followed by Problems in the same window. |
| Review before opening | The first Enter displayed the plan. No navigation took place until a second Enter. Both views opened in order. |
| Repeat after unloading the model | A new prompt in the same window showed the verified plan. A fresh Enter checked both destinations without another model call. |
| Built-in tools, AI off | Chrome opened History, Downloads and Extensions in order using eight actions. Edge opened Extensions. The second window of each browser was unchanged. VS Code opened Source Control and Problems. |

The local router selected `qwen3.5:4b` in both AI trials and reported
no VRAM spill. The automatic trial recorded 3,574 ms load and 141 ms
probe. The review trial took 8,350 ms from the first Enter to the
proposal, including a 4,093 ms load and a 138 ms probe. Showing the
reused plan took 11.5 ms from inserting the complete question to
refreshing the already-open bar. Neither display measurement includes
opening the views. Each was one observation on this laptop.

Independent UI Automation checks confirmed the VS Code views. Both
browser fixtures checked Escape, stale selection rejection and that
closing the original window never launched a replacement. The lab
simulated input and foreground transfers, kept the microphone off and
did not compare other products. Physical shortcut delivery, focus and
interruption on the active desktop still need a hands-on check.

Upgrading a disposable profile from 0.221.0, restarting and uninstalling
preserved the saved routine, preferences, recovery copy and test note.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tools/code-ai-auto tools/code-ai tools/chrome-triple tools/msedge tools/code
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.221.0 Quick bar

The [Windows installer](SHA256SUMS-0.221.0.txt) ran in a temporary profile.
Tests used real Tk controls, disposable application profiles and inactive
Windows desktops. The lab simulated shortcut delivery, input and foreground
changes. Automatic opening in Ask was off.

| Start | Quick bar selection | Result |
| --- | --- | --- |
| Two Chrome windows in one process | Type **downloads**, release Enter | Download history opened in the first window. The sibling retained its handle and title. |
| Two Edge windows in one process | Type **extensions**, release Enter | Extensions opened in the first window. The sibling retained its handle and title. |
| One VS Code window | Type **git then errors**, click **Source Control → Problems** | Both views opened. Independent UI Automation checks confirmed the selections. The original Ask draft remained unchanged. |

In both browsers, pressing Enter without releasing it did nothing.
Escape and attempts to reuse an old selection had no effect on the
target. Closing the selected window before key release did not redirect
the request to a sibling. Closing the last window with startup permission
enabled did not start another browser. The tests observed no microphone
use. Physical key delivery and foreground transfers on a live desktop
remain unverified.

The catalog tests check 53 individual destinations and eight two-step
sequences across the three apps, counting each app separately. Those
are parser checks. The table lists the installed navigation cases.
The same build passed the three corresponding voice cases using
synthetic speech. An isolated upgrade from 0.220.0 retained preferences,
a saved routine and a recovery copy. Restart and uninstall passed,
including preservation of the fixture's personal note.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tools/chrome tools/msedge tools/code here/chrome here/msedge here/code
python -B -m benchmarks.voice_shortcut_lab --installed
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.220.0 window targeting

The [installed preview](SHA256SUMS-0.220.0.txt) passed these requests on
inactive Windows desktops with automatic navigation enabled. The local
English recognizer processed synthesized Zira speech. Each app ran with
a disposable profile. The shortcut and Windows foreground handoff were
simulated. No physical microphone or language model was used.

| Starting point | Request | Verified result |
| --- | --- | --- |
| Two Chrome windows in one process | Where are my downloads in this browser? | The original window showed Download history. The other window kept its handle and title. |
| Two Edge windows in one process | Where are the extensions in this browser? | The original window showed Extensions. The other window kept its handle and title. |
| One VS Code window | Open Source Control then open Problems here | A separate accessibility check found both views selected in the same editor. |
| Ask minimized, Chrome closed, startup enabled | Open Task Manager in Chrome | A private Chrome profile started and the observer found its Task Manager window. |

In each browser, closing the original window during a second request
left the sibling window untouched. Closing the last window during a
third request that named the app caused no launch attempt, even with
startup enabled. Both tests checked for activation attempts and new
navigation events.

The separate [manual prompt](voice-here.png) test used a simulated
navigator. The Open click dispatched once using the click timestamp.
Cancel, focus loss, expiration and an older prompt's approval produced
no dispatch. Physical shortcut delivery and live microphone input remain
untested.

```powershell
python -B -m benchmarks.voice_shortcut_lab --installed
python -B -m benchmarks.editor_navigation_lab --installed here/chrome here/msedge here/code launch/chrome-shortcut
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.219.0 voice shortcut

With Ask minimized, the [installed build](SHA256SUMS-0.219.0.txt) opened
the listening prompt and recognized a synthetic Zira recording of
“Open Task Manager in Chrome” using local Windows speech recognition.
The automatic navigation and launch switches were on. Chrome started
with a disposable profile. The observer found its Task Manager window,
Ask stayed minimized and the model router stayed off.

The private desktop supplied the shortcut notification and foreground
readings. A separate test used real Tk windows and a simulated recognizer
that returned a valid request even after cancellation. Esc and a focus
change both discarded it. Pointer input and recognition marked for review
left a draft. A stale window and cancellation before key release never
started recognition. Disabling the shortcut and closing Ask both stopped
the simulated registration.

Windows refused real shortcut registration on a noninteractive window
station. The registration tests use a simulated Windows message queue.
These checks do not measure real key delivery, microphone performance or
the time from a physical keypress to a verified result.

```powershell
python -B -m benchmarks.voice_shortcut_lab --installed
python -B -m benchmarks.editor_navigation_lab --installed launch/chrome-shortcut
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.218.0 preview

**Starting partway through a browser menu.** A private desktop fixture
interrupted Find as the main menu opened. The first request stayed
cancelled. A new request finished from the still-open menu. The previous
0.217.0 installer stopped at the open window in the Chrome control run.

For submenus, the fixture opened More tools or Bookmarks and lists, then
asked for a different branch. The browser kept the same popup windows
and rows. A fresh, matching request reached the requested destination.
The Chrome bookmarks included two lookalikes named after real commands.
The independent observer verified the internal Bookmarks address.

| Starting point and requested tool | Chrome | Edge |
| --- | ---: | ---: |
| Main menu → Find | 367 ms | 408 ms |
| More tools → Task Manager | 455 ms | 432 ms |
| Bookmarks and lists → Bookmarks manager | 453 ms | Outside this test |

Each cell is a single installed run including helper startup and
verification. It starts with a new navigation request, after interruption
and menu setup. It excludes speech and independent observation. The real
browsers used disposable offline profiles and simulated input boundaries.

In a separate source trace on an inactive desktop, the initial Chrome
toolbar expansion still took 2,010–2,019 ms across three requests in
one window. Submenu expansion took 3 ms in both nested requests. The
open-menu path avoids repeating the first call when the required menu
is already visible. Active-desktop timing remains unverified.

**Recognized speech and recovery.** The [Windows build](SHA256SUMS-0.218.0.txt)
recognized 11 distinct synthetic Zira commands across Chrome and VS Code
using local Windows speech recognition. Separate manual approvals changed
the four browser and three editor preferences. Each was restored and
verified. A stale editor identity prevented the write. No microphone,
personal profile or model was used. An earlier source trial lost final
confirmation during a Home button restore. The controller stopped after
the first toggle. The cause is unresolved. New tests cover a missing or
invalid final readback without issuing a second toggle.

A separate installed run started Chrome and reached Task Manager from
a closed menu. Upgrade tests from 0.213.0 and 0.217.0 preserved a recovery
copy, the test note, saved routine and preferences through restart and
uninstall in temporary Windows profiles.

```powershell
python -B -m benchmarks.browser_navigation_lab --resume-menu --installed
python -B -m benchmarks.editor_navigation_lab --installed launch/chrome
python -B -m benchmarks.chrome_appearance_lab --follow --installed
python -B -m benchmarks.editor_navigation_lab --installed code/options-follow
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_upgrade_lab --from-version 0.213.0
```

## Windows 0.217.0 preview

The [pointer close-up](cursor-detail.gif) and [menu example](cursor-live.gif)
use the Windows renderer with synthetic controls. The close-up uses Slow
motion at 200% scale. The menu sample uses Standard. The settings preview
uses transparent frames generated from the same pointer code. A GIF
cannot show the display's actual refresh rate.

The offscreen checks passed at 100%, 125%, 150%, 175% and 200% scaling.
They checked that the backlight stays constant during flight, both stars
remain visible, a press keeps the tip fixed and an interrupted glide can
turn without resetting the pointer. A late paint can now use the next
tick if at least a quarter of the frame interval remains. Standard glides
have a 276 ms ceiling. The overlay runs independently of app actions.
The 24 ms budget for a fast redirect to a closing menu is unchanged.

On private Windows desktops, the panel checked, changed and restored
Chrome's Home button, bookmarks bar, tab groups and recent tab switching.
It did the same for Minimap, Breadcrumbs and Sticky Scroll in VS Code.
The trials used fresh profiles, a simulated input boundary and recognized
phrases injected at the voice review step. No microphone, speech recognition
or model was involved. The panel required a separate Apply change press.
An altered VS Code control identity prevented the write. The sample file
and unrelated preferences stayed unchanged.

The [installed build](SHA256SUMS-0.217.0.txt) passed the same seven
checks. A separate temporary profile survived upgrade from 0.216.0,
restart and uninstall with its previous version in recovery, its saved
routine, its preferences and a synthetic personal note intact.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.chrome_appearance_lab --follow --installed
python -B -m benchmarks.editor_navigation_lab --installed code/options-follow
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.216.0 preview

Ask ran against a disposable WPF editor on private Windows desktops.
The editor counted checkmark changes independently and recorded the
number of lines in its text box. The tests used a simulated input
boundary. Voice tests used synthesized English speech.

| Request or condition | Observation |
| --- | --- |
| Wrap long lines | Found Soft Wrap. One line became four after approval. Undo restored one. |
| Hide Line Numbers in this window | Speech selected Show Line Numbers for review. Repeating the request left the setting unchanged. |
| Both Line Numbers and Show Line Numbers in one popup | No offer and no toggle. |
| Is Word Wrap on? Then Turn it on | Reopened the same menu after dismissal. Review, change and Undo used no model. |
| A different row took the same name between turns | Stopped before offering a change. |
| Is the menu option to wrap long lines checked? Then Turn it off | One model call identified the matching option. The second utterance found the same Soft Wrap row through three unfamiliar menu headings with AI disabled. |

In the two-utterance source run, the router selected Qwen 3.5 4B and
reported a 5,594 ms model load, a 145 ms warm JSON probe and no VRAM
spill. These measure model readiness only. The test released the
model after the first answer. It verified that voice could reach the
review but could never send the toggle. The fixture pressed **Apply
change** separately, checked the result and exercised **Review undo**.

The [installed build](SHA256SUMS-0.216.0.txt) completed the same
two-utterance task with one Qwen 3.5 4B call, a 4,559 ms model load,
a 148 ms warm probe and no reported spill. Updating a temporary
0.215.0 profile, restarting and uninstalling preserved its recovery
copy, settings, saved routine and synthetic note.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-path-option-mark-edit-follow-intent-unknown-voice
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-path-option-mark-edit-natural-wrap tree/menu-uia-path-option-mark-edit-natural-duplicate
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-path-option-mark-edit-follow-replace tree/menu-uia-path-option-mark-edit-follow-wrap
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-path-option-mark-edit-natural-voice
python -B -m benchmarks.windows_upgrade_lab
python -B tools/verify_windows.py
```

## Windows 0.215.0 preview

The Windows overlay checks cover a delayed frame that takes the cursor
from outside the caption area straight to the target. At Standard speed,
the caption reaches half opacity after 34 ms and full opacity after
68 ms. The tip stays on the target during the fade. Short hops and
commands that close the menu keep their existing timing. These are
animation timings. Display refresh and Windows scheduling can vary.

On a private desktop, synthesized speech asking “Where is the Task
Manager in Chrome?” opened Task Manager in a blank Chrome profile.
The recorder sampled 100 pointer frames across the
three menu steps. Recording slows the run, so the replay is useful for
checking placement and order only.

The WPF editor fixture closes all three menu levels after each change.
It logs the text layout separately from the accessibility checkmark.
Word Wrap changed one line into four and Undo returned it to one.
Requesting the same value twice caused no extra toggle. Verification
also worked with private heading names. When the app replaced the
leaf, a six-action limit ruled out reopening, or Stop arrived before
reopening, the assistant reported an uncertain result without offering
Undo. In those cases the first change had reached the app.

The [packaged preview](SHA256SUMS-0.215.0.txt) passed the four motion
settings, tour interruption and replay checks with zero external actions.
Updating a temporary 0.214.0 profile, restarting and uninstalling kept
the recovery copy, settings, saved routine and synthetic note intact.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.editor_navigation_lab launch/chrome-motion
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor tree/menu-uia-path-option-mark-edit-dismiss-wrap tree/menu-uia-path-option-mark-edit-dismiss-unknown
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-path-option-mark-edit-dismiss-rebuilt tree/menu-uia-path-option-mark-edit-dismiss-limit tree/menu-uia-path-option-mark-edit-dismiss-cancel
python -B -m benchmarks.windows_upgrade_lab
python -B tools/verify_windows.py
```

## Windows 0.214.0 preview

Chrome and Edge ran on private Windows desktops with blank profiles and
a loopback server. These synthetic documentation pages exercised the
Windows accessibility provider and the Ask panel with a simulated input
boundary. The server recorded visits independently of the assistant.

| Request or page condition | Observation |
| --- | --- |
| Python index with 180 unrelated links before Tutorial | Found Tutorial below the fold, then scrolled to Control flow on the next page. Skipped a competing exact label in an editable region. |
| Find Keyboard shortcuts | Followed Customization and Keyboard. Preferred the exact link below the fold to a visible partial match. |
| Audio and Sound in different parts of one page | Reported an ambiguous route without scrolling. |
| Three reserved tabs and a three-action limit | Stopped before the scroll. |
| Cancellation as the helper requested permission to scroll | Sent neither the scroll instruction nor a new address. |
| Link address and window title change during scrolling | Stopped before requesting a seventh page. |
| Replacement element with a different address and unchanged window title | Stopped again without opening another tab. |

An early Chrome trial showed why the title check matters. When the test
page edited a link, the accessibility provider continued to report its
previous address. The current helper independently checks the window
title and keeps the original destination fixed across the scroll. If
the provider misses an address-only change and the title stays the same,
the original address can still be opened. Public websites, arbitrary
page scripts and physical interruption latency were outside this test.

In each browser the [installed preview](SHA256SUMS-0.214.0.txt) issued
five scroll instructions across the positive and negative cases, opened
six pages and made zero model calls. Updating a temporary 0.213.0
profile, restarting and uninstalling preserved the recovery copy,
settings, saved routine and test note.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed web/reveal-chrome web/reveal-msedge
python -B -m benchmarks.editor_navigation_lab web/guide-chrome web/discover-msedge
python -B -m benchmarks.windows_upgrade_lab
python -B tools/verify_windows.py
```

## Windows 0.213.0 preview

The [close-up](cursor-detail.gif) and [drawing demo](guide-travel.gif)
use the native Windows overlay on synthetic controls. The renderer checks
sample the mint light, transparent outer pixels and both sparkles at
100%, 125%, 150%, 175% and 200% scaling. Offscreen tests redirect the
first approach and an active drawing on a negative-coordinate monitor.
The next frame continues the current motion after an 8 ms gap. After an
80 ms stall, the new path starts at the last displayed tip. These checks
do not measure a physical monitor's refresh rate.

The [packaged app](SHA256SUMS-0.213.0.txt) exercised both Settings previews
and all four speeds on a private desktop. Escape worked, replay worked
and the test reported zero external actions. A temporary profile updated
from 0.212.0, restarted and uninstalled with its settings, saved routine,
synthetic note and recovery copy intact.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor tree/menu-uia-path-option-mark-edit-wrap
python -B tools/verify_windows.py
```

## Windows 0.212.0 preview

In a disposable WPF editor, the [installed assistant](SHA256SUMS-0.212.0.txt)
found **Word Wrap** three menus deep. The fixture dismissed all three
popups after the review. On **Apply change** the assistant reopened
the route, verified the same row and turned wrapping on. Repeating the
request left it on. **Review undo → Restore setting** restored the
initial state. The editor recorded two checkmark events and measured
the layout of its own text box independently.

| Editor observation | Lines shown |
| --- | ---: |
| Before approval | 1 |
| After applying Word Wrap | 4 |
| After undo | 1 |

The WPF tests used an inactive desktop, simulated foreground and input
boundaries and real menu leaf controls. The test app held popups open
while its inactive desktop could not capture a mouse. Speech used
synthetic English audio. No model was needed. Results do not establish
live microphone accuracy, support for other menu frameworks or how a
particular third-party app will respond to a changed checkmark.

The source tests also refused a plain command, duplicate rows, a changed
value, a replacement row and an undo after a menu heading changed.
Interrupting at the last permission check prevented the change. A stop
after the app recorded the change left one event, displayed **Check
the menu** and withheld undo. No test activated a decoy command.

The installer upgraded a temporary 0.211.0 profile, preserved its
settings, routine and synthetic note through restart and uninstall,
and retained the previous version for recovery.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-path-option-mark-edit-wrap tree/menu-uia-path-option-mark-edit-voice tree/menu-uia-path-option-mark-edit-unknown
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-path-option-mark-edit-late tree/menu-uia-path-option-mark-edit-stop tree/menu-uia-path-option-mark-edit-replace
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-path-option-mark-edit-plain tree/menu-uia-path-option-mark-edit-duplicate tree/menu-uia-path-option-mark-edit-drift tree/menu-uia-path-option-mark-edit-stale
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.211.0 preview

The cursor test interrupted a ring, arrow and underline halfway through
each stroke at 100%, 125%, 150%, 175% and 200% scaling. With an 8 ms
gap the tip continued along the previous stroke before turning. With
an 80 ms gap it resumed at the displayed tip without jumping ahead.
Both paths reached the next drawing's first pixel. The initial test
checked the tip 8 ms into the next drawing. The corrected test accounts
for the elapsed frame when checking arrival. Browser underlines now
schedule each moving frame against the animation clock and include the
cost of Windows accessibility checks. Physical display cadence remains
unmeasured.

The [topic search](setup.md#find-a-section-by-topic) used two English
descriptions on one offline HTML page in temporary Chrome and Edge
profiles. The selected local model was `qwen3.5:4b`. The first prompt
produced paraphrases and the search declined to move. Asking for
conventional heading names resolved both examples. These are development
examples and do not establish accuracy on unfamiliar pages.

| Description | Heading verified by Windows | Additional check |
| --- | --- | --- |
| getting my money back | Refund policy | A link, paragraph, editable heading and password field were ignored. A second heading appeared only when the target was visible. |
| how long delivery takes | Delivery times | A separate exact-name request confirmed the heading was in view after scrolling back up. |

The repeat used the last successful suggestions and checked the page
again with inference disabled by the test. A separate test supplied two
matching labels and verified refusal. Turning off local AI prevented
inference. The test used an inactive Windows desktop, Chromium renderer
accessibility and a simulated input boundary. The page was designed to
report unintended clicks or typing. No live accounts or microphone were
involved.

Both browsers passed with the [installed preview](SHA256SUMS-0.211.0.txt).
The temporary 0.210.0 profile retained its preferences, saved routine
and note across upgrade, restart and uninstall. The previous version
remained available for recovery.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.browser_navigation_lab --sections
python -B -m benchmarks.browser_navigation_lab --installed --topics
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.210.0 preview

The [section navigation test](setup.md#go-to-a-section-in-chrome-or-edge)
used offline HTML and disposable Chrome and Edge profiles on inactive
Windows desktops. The page put an Installation link and paragraph before
an offscreen heading with the same text. Only a scroll that brought the
entire heading into view could reveal a second heading, **Reached
destination**. A separate request confirmed that marker.

The test used synthetic English speech and a simulated input boundary.
The page changed its title on clicks or typing, which would have failed
the test. Browser accessibility, scrolling, the overlay and cancellation
before scroll were real. The page test requested Chromium renderer accessibility.
The tab-switch test used the browser's normal accessibility settings.
On the inactive desktop, Chrome initially exposed an empty document
after a switch. Keeping occluded test windows rendering let the test
verify the document. The application leaves people's browser settings
alone and stops when the selected page cannot be verified.

Both browsers passed the [installed build](SHA256SUMS-0.210.0.txt)
section test. They rejected ambiguous headings and ignored an editable
heading, a partial name and a paragraph. Removing a heading during
scrolling prevented a success report. On the first packaged Chrome run,
the assistant also returned **Section changed** for the expected match.
The installer upgrade test was running at the same time. Running the
same installer and fixture alone passed. The cause remains unknown.

In both browsers the installed panel selected Workshop Notes, found
Conference schedule, confirmed it remained visible after switching back
and restored the original tab on reviewed undo. A later change to the
tab strip invalidated an old undo. The separate upgrade from 0.209.0
preserved a note, settings and a saved routine through restart and
uninstall. A recovery copy of the previous build remained available.

These tests do not establish live microphone accuracy, behavior on
arbitrary sites or a speed advantage over another assistant.

```powershell
python -B -m benchmarks.browser_navigation_lab --installed --sections
python -B -m benchmarks.tab_title_lab --installed
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.209.0 preview

The [animation](guide-travel.gif) uses the Windows drawing code at
Standard speed with scripted targets on a simulated audio panel.
The [Settings screenshot](settings-overlays.png) shows the app in a
separate Windows desktop with a test profile. Neither example measures
physical display refresh or compares performance with another product.

Offscreen checks covered rings, arrows and underlines crossing a
3840 × 2160 area to the left of the primary monitor. At 100%, 125%,
150%, 175% and 200% scaling, the cursor passed through an intermediate
position, reached the first pixel of each drawing and changed direction
from the last displayed position. The first test found a fractional
pixel mismatch at the start of an arrow. Keeping the original point
before flattening the curve fixed it.

The [installed preview](SHA256SUMS-0.209.0.txt) passed both Settings
samples at all four speeds. Switching from a glide to a drawing left
no late glide frames. Escape and replay worked in the tour. The test
sent no input to external apps and saved no preferences.

The upgrade test initially stopped because its driver expected a single
Preview button. With the driver updated to try both buttons, the same
installer passed upgrade from 0.208.0, recovery checks, restart and
uninstall. The temporary profile retained its synthetic note, settings
and saved routine.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.208.0 preview

Two private desktops exercised the [Windows package](SHA256SUMS-0.208.0.txt)
with synthetic tabbed windows. Windows reported no foreground window in
this session. The ordinary WPF trial stopped at the initial input check.
The private WPF test also confirmed that the shipped bridge rejects a
simulated foreground handle without changing tabs. For the positive
trials, the lab compiled a separate bridge from the installed sources
with a foreground adapter restricted to the two fixture windows.
Windows UI Automation, OCR, input timestamps and cancellation events
were real. These tests do not establish behavior in a foreground app.

The owner-drawn fixture had four blank accessible headings. The ordinary
request offered OCR without a new render. With approval, the assistant
found the Monitor button on Playback, read Mute as unchecked, and returned
on reviewed undo. It compared Mute and a nested Stereo radio button on
Playback and Recording, preserving request order and returning to General.
The test checked for unintended control changes and labels in run events.
Neither suite called a model.

The assistant refused duplicate headings, ambiguous controls, two visible
pages, a page that did not switch, a covered header and a comparison with
insufficient return budget. Interrupting before the second selection left
the first requested tab open. The standard WPF suite also covered delayed
controls, replay, changed tab identities and stale undo.

A temporary profile passed upgrade from 0.207.0, recovery, restart and
uninstall. Its saved routine, preferences and synthetic note survived.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tabs/painted tabs/wpf
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.207.0 preview

The [cursor close-up](cursor-detail.gif) uses the native navigation
renderer with a simulated toolbar at 200% scaling and Slow speed.
The [menu example](cursor-live.gif) uses Standard speed with pauses
between targets. Both examples use scripted positions. Neither measures
the display frame rate or the speed of a browser command.

In the offscreen Windows test, one allocation held a wide label, 30
moving pointer frames and a final empty frame. Every pixel was transparent
after the label cleared. A larger frame needed a second allocation.
The test also exercised interrupted glides, click-through behavior,
focus, dismissal and all four motion settings. At 200% scaling, the
first design lost too many visible pixels in the bottom-right corner.
Both stars now sit closer to the arrow. The edge checks passed and the
area outside the pointer and shadow stayed clear at 100%, 125%, 150%,
175% and 200% scale.

The [installed build](SHA256SUMS-0.207.0.txt) passed tour interruption,
replay and all four Settings previews on a private desktop with no
external actions. A temporary profile passed the upgrade from 0.206.0,
restart and uninstall. The previous build was recoverable, and the
test note, saved routine and preferences survived.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.206.0 preview

The [installed Windows preview](SHA256SUMS-0.206.0.txt) found **Quantize**
and **Mixer** on an eight-button painted toolbar. The test ran on a
private Windows desktop with a synthetic 480 × 240 window. The mixed
toolbar included a **+** button. Both accessibility and Windows OCR
missed the labels. The app rechecked its own prepared Qwen 3.5 4B model
with a blank image and sent the approved crop once. After eviction,
the second lookup used a new approved render and the previous grid
reading. The lab verified both points against the fixture geometry.
The window was offscreen, so neither hint became visible and no input
was sent. A separate request for an absent button returned no point.

| Installed trial | Preparation | First check | Second check | Eviction included in first check |
| --- | ---: | ---: | ---: | ---: |
| Mixed toolbar, ordinary OCR | 8,597 ms | 1,886 ms | 71 ms | 160 ms |
| Text toolbar, prepared | 7,113 ms | 1,899 ms | 70 ms | 176 ms |
| Text toolbar, cold | None | 8,470 ms | 107 ms | 212 ms |
| Absent button, ordinary OCR | 6,826 ms | 1,870 ms | — | 193 ms |

The two text trials deliberately used an absent OCR query to force
the same fallback while preserving the actual label for vision. The
checks include OCR, model admission when needed, and native point
validation. They exclude the earlier accessibility search, preview,
and approval. Each row represents one run. Ollama reported no VRAM
spill. Preparation only reduced the wait when it happened in advance.
The prepared text trial took 9,012 ms including preparation. This is
an internal comparison and provides no timing for competing assistants.

The separate upgrade test verified 0.205.0 to 0.206.0, recovery, restart,
uninstall and preservation of a routine, test note and preferences.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed vision/mixed vision/ready vision/cold vision/missing
python -B -m benchmarks.windows_upgrade_lab
```

## Windows 0.205.0 preview

The native overlay checks passed at all four speeds. Offscreen renders
at 100%, 125%, 150%, 175% and 200% Windows scaling verified that the
mint light falls off towards the edge and that both sparkles remain
visible. A mid-glide redirect preserved the incoming speed during
cruise and braking. The [menu animation](cursor-live.gif) uses synthetic
targets and deliberate pauses. It does not measure display refresh rate.

In a temporary Windows profile the [packaged build](SHA256SUMS-0.205.0.txt)
passed the first-run tour, Esc, replay and all four Settings previews.
The tour and preview sent no actions to other applications.
The upgrade test caught two outdated voice and task renders in the
documentation. With the samples refreshed, the 0.204.0 to 0.205.0
upgrade, restart and uninstall all passed. The old application was
recoverable and the test note, preferences and saved routine survived.

On private desktops, the installed app used local Qwen 3.5 4B to find
**Soft Wrap** from a description in a WPF test app with unfamiliar menu
headings. After local AI was turned off and the fixture changed the
checkmark, repeating the question returned the new state. The two reads
used one inference call in total. A second matching option in the same
popup produced an ambiguous result. Synthesized speech found the menu
and reopened it on request. No trial selected the option or a decoy.
An exact-label control trial needed no model.

The three cold model loads took 3.68 to 4.72 seconds. The separate JSON
smoke probes took 138 to 143 ms with no reported VRAM spill. Neither
measurement represents end-to-end task latency. These trials use test
windows and synthetic speech. They do not establish results for other
apps, live microphones or competing assistants.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor tree/menu-uia-path-option-mark-intent-unknown tree/menu-uia-path-option-intent-duplicate tree/menu-uia-path-option-intent-voice tree/menu-uia-path-option-mark-unknown
```

## Windows 0.204.0 installer

The [unsigned preview](SHA256SUMS-0.204.0.txt) upgraded a temporary
0.203.0 profile. The prior version passed the recovery copy check.
After restart and uninstall the saved routine, preferences, synthetic
note and recovery copy remained available.

The Chrome test used disposable profiles on private Windows desktops
with sync disabled and external traffic blocked. The panel received
synthetic speech drafts and a simulated input boundary. A separate
Windows accessibility observer checked the resulting preferences in
the actual Chrome Settings tab. No language model was loaded.

At 940 × 720, showing the bookmarks bar pushed the recent-tab switch
below the fold. An early run stopped at this point. The installed
preview scrolled to the switch, checked the controls again and completed
the request. Repeating the request changed nothing. Undo restored both
settings, including the original new-tab-only dropdown value. The test
also rejected a stale undo and ignored controls on the decoy page.

At 1440 × 900 the first request navigated from a local test page and
changed both the bookmarks bar and the Home button. Another request
changed three switches in sequence. Both were reversible. A simulated
Stop after verification of the first write prevented the second write.
Review undo restored just the first setting. A separate case confirmed
that undo excluded a control already at its requested value. These
tests cover offline Chrome profiles in English. They do not exercise
live sync conflicts, live microphone recognition or other browsers.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.chrome_appearance_lab --installed
```

## Windows 0.203.0 installer

The [unsigned preview](SHA256SUMS-0.203.0.txt) upgraded a temporary
0.202.0 profile. The recovery copy passed the 0.202.0 version check. After restart and
uninstall, the saved preferences, routine, synthetic note and recovery
copy remained available.

The installed builds ran the same offline WPF task on a private inactive
Windows desktop with simulated foreground changes. The assistant had to
leave a dead end, find Application Preferences and reach Audio Buffer
Size. It checked the accessibility action on the matching submenu before
opening or closing it. The test recorded no decoy actions or model calls.

| Request in Ask | 0.202.0 | 0.203.0 |
| --- | ---: | ---: |
| First search through a dead end | 11.60 s | 4.84 s |
| Verify the open page | 0.47 s | 0.40 s |
| Reopen using the previous order | 6.60 s | 2.60 s |
| Find Audio Devices after the command moved | 8.37 s | 2.99 s |

These are individual runs, including helper startup. The previous
intermittent stop did not recur in this run. Its cause remains unconfirmed.
The timings do not measure an active desktop or another product.

Typed and synthetic voice questions returned the current Dark Mode
checkmark. A second request saw an external change. A change during
verification stopped the read, and replacing a submenu with a command
stopped the search. No test activated a decoy. In the busy-provider
test, Ask reported interruption 18 ms after simulated input. This
measures the controller response. Work already sent to an app can finish.

The offscreen overlay checks exercised Slow, Standard, Fast and Instant.
The updated [cursor demo](cursor-live.gif) uses the Windows drawing code
on synthetic menus. It illustrates the motion and does not measure
display refresh rate.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-scan-back tree/menu-uia-path-option-mark-voice tree/menu-uia-path-option-mark-unknown tree/menu-uia-path-option-mark-drift tree/menu-uia-scan-return-command tree/menu-uia-busy
```

## Windows 0.202.0 installer

The temporary-profile test verified the [installer checksum](SHA256SUMS-0.202.0.txt),
upgraded 0.201.0 to 0.202.0, checked the recovery copy and restarted with
saved preferences. Uninstall preserved the routine, settings, synthetic
note and recovery copy. The installer is unsigned.

In a fresh profile, the installed assistant took 11.60 seconds to find
the buffer-size page through a dead end, 0.47 seconds to verify it was
still open and 6.60 seconds to reopen it with the saved order. After
the fixture moved the command, the assistant reached Audio Devices in
8.37 seconds. No decoy was activated. A renamed ancestor and Stop each
blocked invocation. One earlier installed run stopped with an uncertain
result on the moved command. The failure has not been isolated. One
fresh install hit the 90-second lab timeout during a clock jump. The
retry used the same installer and timeout.

In the offline Chrome fixture, the initial CPU request took 2.35 seconds
to open and identify Task Manager, then 4.20 seconds to finish sampling.
With Task Manager open, a memory follow-up took 736 ms and a combined
CPU and memory question took 520 ms. Each request used a single helper.
Interrupting the first handoff prevented the read grant. Simulated
input before and after focus transfer suppressed follow-up results.
These are individual installed runs under the conditions described below.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-scan-stale tree/menu-uia-scan-stop launch/sequence-cpu-stop launch/sequence-cpu tree/menu-uia-scan-back
```

## Finding Preferences through unfamiliar Windows menus

On an inactive Windows desktop, a WPF fixture put **Application
Preferences** under **Studio → Workbench**. The assistant opened the owned
dialog, visited Audio and selected Audio Buffer Size. Another fixture used
**Tools → Workbench**. Neither required an app guide or a model. The
fixture kept WPF popups open and the test simulated foreground changes.

The source test with an extra dead end took 13.99 seconds on the first
search and 7.33 seconds when it reopened the dialog using the last
verified order. The second run had only four menu and page moves
available. When the fixture moved the command and replaced its old
branch with an unrelated Options command, the assistant found the new
location in 9.09 seconds. No decoy was activated. These single runs
include helper setup. An earlier attempt stopped with an uncertain
result before a selection. The cause is unresolved. Expanding an
unfamiliar heading still took roughly two seconds in this environment.

Separate cases exercised duplicate commands, a changed parent menu,
a command becoming a checkbox, cancellation before invocation, a bare
Options command and insufficient remaining moves. All ended without
selecting a page or activating a decoy.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-scan tree/menu-uia-scan-known tree/menu-uia-scan-back
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-scan-duplicate tree/menu-uia-scan-stale tree/menu-uia-scan-toggle tree/menu-uia-scan-stop tree/menu-uia-scan-generic tree/menu-uia-scan-budget
```

## Windows tab reports after 0.201.0 (source)

An isolated Chrome run took 1.85 seconds to answer a new CPU and memory
question with Task Manager already open. Edge took 1.60 seconds. Earlier
two-helper runs took 3.30 and 2.82 seconds respectively. These are single
observations from the Ask panel, including source helper setup. They do
not predict installed performance.

The new path used one native helper per question. It identified the
manager, waited for the controller to recheck the windows and input,
then sampled the table. For the first CPU request the helper spent
3.59 seconds opening and identifying the manager in Chrome and 4.06
seconds in Edge. After authorization it spent another 4.16 and 4.14
seconds respectively waiting for two matching numeric samples. A
separate Chrome trace showed dashes until about four seconds.

The lab used offline profiles and real browser accessibility trees on
an inactive desktop. It simulated speech, foreground changes and input.
Interruptions before and after focus transfer suppressed both reports.
Interrupting Chrome as Task Manager opened produced zero read grants.
There were no model calls or competitor runs.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-cpu-stop launch/sequence-cpu launch/sequence-edge-cpu
```

## Windows 0.201.0 installer

The upgrade lab installed 0.200.0 in a temporary home, updated it using the
[checked 0.201.0 installer](SHA256SUMS-0.201.0.txt), and verified the recovery
copy. The app saved preferences across a restart. Uninstall left the test
note, routine and preferences intact. A separate fresh install passed the
four cursor modes, Esc, replay and both conditional browser tasks below.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor launch/sequence-switch-edge launch/sequence-switch-rank
```

## Conditional navigation from Chrome settings on Windows

In disposable offline profiles, the Ask panel checked the Chrome download
prompt twice. The first condition skipped Edge. The opposite condition
opened Edge download settings. A separate run checked Memory Saver and
ranked three visible Chrome tabs by memory. Both runs preserved the condition
in Replay and made zero model calls. These checks used an isolated desktop,
simulated foreground input and synthesized speech. They do not measure microphone
recognition or include a competitor run.

For a source run on a Windows lab branch, omit `--installed` from the second command above.

## Asking about Chrome behavior on Windows

The development build matched descriptions to all 13 supported Chrome
switches using the locally selected `qwen3.5:4b` model. In a disposable
offline Chrome profile, the first question checked Memory Saver and
Graphics acceleration across two pages with one inference. Eleven more
questions each matched the result of a fresh check by switch name.

The Windows Ask panel showed a direct command with AI off and offered
**Check with AI** when enabled. The lab used Windows speech synthesis and
recognition for “Does Chrome put unused tabs to sleep”. It submitted the
recognized draft through the panel. After unloading the model it checked
Energy Saver as a follow-up and repeated the first spoken request.
Both checks read the browser without another model call. Disabling AI
cleared the remembered matches.

The recorded model load was 4,404 ms, with a 158 ms JSON probe and no
reported VRAM spill. These are startup measurements on one laptop.
The test used an inactive desktop, a wide English Chrome window,
simulated input timing and simulated foreground handoff. It used no
microphone. The questions exercise the supported vocabulary only.
Run `python -B -m benchmarks.browser_settings_lab --switch-intent` on a
Windows lab branch with a compatible local model already installed.

## Assistant cursor on Windows

In the Windows 0.201.0 preview, the pointer uses two mint highlights and
a shadow along the arrow. The native pixel checks cover five display
scales from 100% to 200%. The motion curve accelerates for 30% of a
normal glide, cruises for 20% and brakes for the last half. On a turn,
the renderer carries forward speed and limits sideways travel. It never
waits for a frame before issuing a menu command.

In a Chrome trace, the first expansion took 2,018 ms and **More tools**
took 3 ms. The final target arrived 19 ms after the submenu target.
The tip landed 29 ms later and the Task Manager window was verified at
34 ms, both measured from that final target. A turn that short can
still look abrupt. The separate [sample](cursor-live.gif) pauses between
steps so you can see the full glide.

One offscreen **Slow** ring took 934 ms, missing the 920 ms test limit.
A rerun with the same build and thresholds passed all four modes, with
436–466 ms for the three slow draws. The intermittent delay remains
unexplained. The private desktop tour and Settings preview also passed
all modes, Escape and replay without any external actions.

### Earlier development trace after 0.200.0

The [normal-speed sample](cursor-live.gif) shows the development renderer
on a simulated menu with pauses between actions. A separate Chrome run
used a disposable offline profile and a synthesized voice request on an
inactive desktop. The lab simulated foreground changes. The browser,
menu items and Task Manager window were real.

The first trace finished 38 ms after the final target appeared, while
the arrow was still moving. Standard mode now budgets 24 ms for a
redirect to a browser command that closes its menu. In a repeat with
the adjusted shortcut spacing, the pointer reached Task manager in three
painted frames after 23 ms. Chrome's new window was verified at 35 ms.
These times start from the final menu target and exclude speech and startup.
They describe software events, not physical display refreshes.

The biggest pause came earlier. A separate trace measured 2,021 ms in
the toolbar expansion call and 3 ms expanding More tools. The first
popup appeared only after the long call returned in a diagnostic run.
This delay remains on the inactive desktop. Timing on a user's active
desktop is unknown. The overlay does not hold up either action.

The native offscreen checks cover contact, waiting, changing direction,
screen edges and cancellation. The tour and Settings preview passed
Escape, replay and all four speed settings on a private desktop.

## Chrome settings checks in Windows 0.200.0

The Windows lab used real Chrome windows with fresh offline profiles on
an inactive desktop. The browser displayed a local page with a misleading
Settings title before the first request. The installed build verified all
13 supported switches in the wide layout. On both layouts, it checked
two switches across pages, read two on the same page, and identified a
download prompt set to **On** in one profile and **Off** in the other.
Repeated reads left the selected preferences unchanged.

The wide run also passed two synthesized voice requests, “Is Memory Saver
on in Chrome” and “What about Energy Saver”. The lab simulated foreground
transfer and the input timestamp. The native menus, accessible controls
and recognition engine were real. These fixed checks used no model.
Run `python -B -m benchmarks.browser_settings_lab --installed --switches`
from a Windows lab branch with the checked release file available.

Upgrading a temporary 0.199.0 installation preserved its settings, saved
routine and recovery copy. Uninstall kept the sample note and routine.
The installed pointer preview passed all four speeds, Escape and replay
on a private desktop without sending any external actions.

## PowerToys and cursor feedback in Windows 0.200.0

The `settings/powertoys` case in `benchmarks.editor_navigation_lab` used
the actual Windows panel on a private desktop. All 21 direct commands
selected the expected module without calling a model. The local
`qwen3.5:4b` model picked the expected page for 10 of 10 typed questions.
It loaded in 3,094 ms, with a 131 ms smoke probe and no reported VRAM spill.
Repeating the last confirmed choice after unloading the model made no
inference call. These timings cover the model probe only.

The panel test intercepted the final launch and simulated confirmation.
Separately, `settings/heading` sent the real fixed command argument to a
disposable WPF executable. It accepted Keyboard Manager and rejected a
different page. The accessibility checks rejected a button with matching
text, a missing page body, the wrong process and competing headings.
An end-to-end run in the actual Microsoft app is still pending.

`benchmarks.voice_catalog_lab` checked 11 synthesized inputs with each
of two Windows voices, including two PowerToys commands and a conditional
routine. The [cursor animation](task-motion.gif) uses the native renderer
with simulated events. Offscreen tests compared the pointer position
across listening, thinking, running and completion at 100%, 125%, 150%,
175% and 200% display scaling. The result fades only on a normal timeout.

## Windows 0.199.0 cursor and upgrade

The [sample audio panel](edge-motion.gif) uses the Windows drawing code
on a synthetic control at normal speed. The offscreen test sampled the
sparkle during rings near the right edge, bottom edge and lower right
corner at 100%, 125%, 150% and 200% scale. It also redirected a moving
pointer between controls and checked that the overlay remained click-through.
This tests the rendered frames. Display smoothness still depends on the
monitor, compositor and available CPU time.

The signed-in user's installation was untouched. A disposable profile
upgraded from 0.198.0, retained its preferences and routine, restarted,
then uninstalled with the recovery copy and sample note intact. The
installed tour and settings preview passed Escape, replay and all four
motion settings on a private desktop.

## Icon-only toolbar buttons in Windows 0.199.0

The private WPF fixture in `benchmarks.editor_navigation_lab` uses a real
Windows toolbar and an owned modal dialog. The lab simulates foreground
ownership and user interruption. Run `tree/menu-bar-gear` for “Open
preferences and find the buffer size” or `tree/menu-bar-gear-natural`
for “Where is the buffer size” with a blank button name. Each request
opened the audio buffer page. Repeating it left selection unchanged and
a follow-up opened Audio Devices in the same dialog. Neither flow called
a model or edited a value.

Other cases in the same fixture covered a toggle, duplicate, incorrect
ID, conflicting button label, mismatched or missing help text, extra
instructions, a nested password field, a tooltip change before dispatch
and cancellation. The fixture checked that no decoy received an action.
These checks establish the supported control layout only. A third-party
app supplies its own accessibility metadata.

## Owner-drawn tabs in Windows 0.199.0

Run `python -B -m benchmarks.editor_navigation_lab tabs/painted` on a
Windows lab branch with Windows OCR. An inactive desktop hosted a
disposable Win32 tab strip with four owner-drawn labels and blank UIA
names. The test simulated the foreground handle and used real UIA
selection, Windows OCR, input timestamps and cancellation events.

The ordinary request offered OCR without another draw in the fixture.
The approved request opened Playback and reviewed undo returned to
General. The fixture verified the active tab and counted selections.
An already open tab, partial name, duplicate, blank, overlapping password
edit, changed label and stop before dispatch caused no extra selection.
An overlapping password edit also prevented a render. Changing a label
after preview invalidated undo. No model calls or logged labels were
observed. A separate WPF test used accessible names without a native
tab handle. The shared canvas reader passed its eight synthetic cases.

A WinForms test that exposed only a pane gave the assistant no reliable
selection targets. Such providers remain unsupported. These checks use
synthetic English labels and do not establish accuracy in third-party apps.

## Windows 0.198.0 cursor and installation

The [sample menu](cursor-live.gif) uses the Windows overlay renderer and a
synthetic menu. The [light and dark samples](mint-halo.png) show the
pointer at rest at 100% and in motion at 200%. Offscreen checks covered
the sparkle, halo opacity, contact, waiting, continuous redirection and
exact final position. In Standard mode the overlay requests a new frame
every 8.33 ms during a glide when Windows supports the high-resolution
timer. The tests do not measure the physical display's frame rate.

In an installed fixture with a stalled menu provider, the overlay hid in
6.5–7.2 ms across six trials. With interruption enabled, cancelling the
blocked lookup took 9.5–22.8 ms in three trials. The three control trials
with interruption disabled took 881–1,054 ms. The fixture recorded no
commands or opened popups. These timings start at the software request
and exclude physical input and display latency.

The [installer](SHA256SUMS-0.198.0.txt) passed clean install, upgrade from
0.197.0, restart, recovery inspection, tamper rejection and uninstall in
disposable profiles. The test note, preferences and saved routine survived.
The installed tour and Settings preview passed Esc, replay and all four
motion settings on a private desktop with zero external actions.

## Windows 0.195.0 installed checks

The [Windows installer](SHA256SUMS-0.195.0.txt) passed a clean install,
upgrade from 0.194.0, recovery inspection, restart, tamper rejection and
uninstall in temporary profiles. The upgrade and uninstall preserved
preferences, a saved routine and a test note.

In a disposable WPF app, synthesized speech located Dark Mode under
three headings and reopened the menu after dismissal. Another layout
required backtracking. Both repeats found the option, including after
the menu closed. Swapping the option for a same-named row after the
first match stopped verification. These runs used simulated foreground
transitions and recorded zero commands selected and zero model calls.

On an offline practice board, a synthesized voice request filled 51 cells
and verified the board in 2.026 seconds in Chrome and 1.701 seconds in
Edge. Each time covers dispatch of the recognized request through the
panel result in a running browser. These are single trials. Both browsers
passed separate checks for a stop after eight cells, undo, corrections
and rejection of a modified board with a password field.

In the source overlay test, a new target arrived at every paint for
12 consecutive updates. The original renderer stalled in Standard mode.
With the change, the cursor advanced during the stream and reached the
last target in Standard, Slow and Fast modes. Instant mode also reached
the target. This offscreen check measures progress, not display frame rate.

## Windows 0.194.0 installed checks

Clean installation, upgrade from 0.193.0, recovery inspection, restart,
tamper rejection and uninstall passed in disposable Windows profiles.
Preferences, a saved routine and a test note survived. The packaged WPF
search passed the dead-end, repeat, spoken search, reopen and cancellation
cases described below, without selecting a command or calling a model.

The source speech encoder also preserved the exact order of the named
command list in 32 configurations with 12 saved routines each, using
routine names from one to 32 letters long. Each fit the 72 KB frame.

## Windows 0.194.0 KiCad tools

In disposable profiles, the [installed Windows build](SHA256SUMS-0.194.0.txt)
opened the Footprint Libraries and Symbol Libraries dialogs from synthesized
speech. It opened both library browsers from typed requests. The lab
compared all three library table files before and after each request.
The contents matched. These requests made no language model calls.

The source build verified 13 new editor and tool combinations in the
standalone English KiCad 10 editors. Both editors opened their respective
library managers and browsers, Configure Paths and Design Block Libraries.
PCB Editor also opened Zone Manager, Interactive Router Settings and Design
Rule Editor. Schematic Editor opened Schematic Setup and Hotkey List.
Board Statistics, Electrical Rules Checker, 3D Viewer and Simulator passed
regression checks.

These were real editor windows with empty library tables and no user
projects. The lab used private non-input Windows desktops. For picked
editor requests it simulated the foreground transition using the real
popup handle. For named requests it simulated activating the editor.
The checks do not measure real microphone accuracy, setup prompts or
performance on large projects.

## Windows menu discovery

In a separate WPF test app, **Where is the Color Themes menu?** opened
View → Appearance → Color Themes. With a different layout the same
request opened Window → Layout → Color Themes. When View led nowhere,
the assistant closed it before finding Window. The fixture counted four
expansions for that search, zero additional expansions when asked again
while open and three after dismissal. A typed request for Wave Palette
also succeeded without an entry in the voice vocabulary.

The Windows recognizer accepted synthesized speech for the question and
for **Open that menu again**. The fixture also checked a missing target,
a two-move limit, duplicate labels, cancellation, a renamed parent and
a command with the requested name. There were no command selections,
decoy actions or model calls. The tests used the source build, a private
noninteractive desktop and simulated focus. They do not establish
recognition quality with a microphone or support for other menu providers.

## Windows 0.193.0 installed checks

The [Windows installer](SHA256SUMS-0.193.0.txt) passed clean installation,
upgrade from 0.192.0, recovery inspection, restart, tamper rejection and
uninstall in disposable profiles. The saved preferences, routine and test
note survived. The packaged pointer rendered the same pixels as the
[light and dark preview](mint-halo.png) at 100% and 200% scale. Five
installed overlay samples also matched the documented images.

The installed app passed the spoken menu sequence and the leaf-command
stop below. The other cases ran against the source build.

## Windows menu navigation in a WPF fixture

The isolated Windows desktop fixture opened View → Appearance → Color Themes
by typed path and by two spoken requests. After the fixture closed all
three menus, “Open that menu again” reopened them. The Windows recognizer
accepted synthesized Zira audio for that phrase. “Reopen that menu” failed
the speech check in an earlier run. This did not test a live microphone.

Cancellation before the third expansion, a renamed parent, duplicate
labels, a checkbox and a leaf command each stopped the sequence. Across
the seven cases the fixture recorded zero selections, decoy actions and
model calls. The fixture keeps popups visible on a noninteractive desktop.
It does not establish compatibility with arbitrary apps or foreground focus
behavior on a user's desktop.

## Windows 0.192.0 installed checks

The [Windows installer](SHA256SUMS-0.192.0.txt) passed clean installation,
upgrade from 0.191.0, recovery inspection, restart, tamper rejection and
uninstall in disposable profiles. Preferences, a routine and a test note
survived. Five installed overlay samples matched the documented PNG files.

The packaged renderer compared the pointer pixels above the caption at
matching phase and energy for listening, checking speech, thinking and
running at 100%, 125%, 150%, 175% and 200% scaling. The separate source
speech fixture used a simulated microphone and the Windows recognizer.
These checks do not measure live microphone latency or guarantee that
there is no gap between helper windows.

## Windows 0.191.0 installed checks

The [installer](SHA256SUMS-0.191.0.txt) passed clean install, update from
0.190.0, recovery inspection, restart, tamper refusal and uninstall in
temporary profiles. Settings, a saved routine and a test note survived.
With a deliberately stalled menu reader, three simulated cancellations
took 21.7, 25.4 and 25.5 ms with polling enabled. These timings cover
that reader only.

The packaged VS Code trial used Qwen 3.5 4B, then disabled AI and blocked
model calls during two repeats. Windows speech recognition decoded a
synthetic request for Source Control and Output. The next request named
VS Code and opened Problems and Search. With AI re-enabled, only one new
description required inference. The expired button blocked dispatch.

The Explorer lab checked 17 synthetic speech requests, including a
two-folder FL Studio project search. It checked the intended file and
prepared native shell items but intercepted the final Explorer handoff.
The test files stayed unchanged and their names stayed out of the audit.

## Windows 0.190.0 installed checks

The [Windows installer](SHA256SUMS-0.190.0.txt) passed clean installation,
tamper refusal, restart, uninstall and upgrade from 0.189.0 in disposable
profiles. Settings, a saved routine and a test note survived. The recovery
copy still passed inspection. Five overlay samples matched the installed
renderer after refreshing the voice prompt image.

With an intentionally stalled menu reader on a private desktop, cancellation
took 7.5, 37.5 and 42.2 ms with polling enabled. The same fixture with
polling deliberately disabled took 914.5, 889.6 and 867.5 ms. These are
three trials per mode, measuring a simulated interruption in the menu
reader. They do not measure physical keyboard latency or other products.

The installed tab-title fixture passed 22 steps each in Chrome and Edge
on local HTML pages. The fixture included ambiguous titles, page content
posing as tabs, contextual passage search, cancellation and tab restoration.
Foreground and input checks were simulated at the Python layer.

## Windows 0.185.0 installed checks

In a temporary Windows profile, upgrading from 0.184.0 preserved settings
and a saved routine. The previous installation remained recoverable.
Uninstall kept the test note and routine. The installed executable matched
the [recorded checksum](SHA256SUMS-0.185.0.txt).

On a private Windows desktop the installed app remembered a WPF category
and tab after restarting the fixture with a new process ID. It found the
control again after relocation. A separate toolbar fixture opened a page
through Application Settings in 1,273 ms and confirmed the already open
page in 402 ms. A stop before dispatch left the toolbar untouched. These
are individual panel timings with simulated input and synthetic targets.
The trials made no model calls.

The installed Chrome and VS Code trial used disposable profiles. With
JavaScript allowed, the blocked condition stopped at Chrome and the
allowed condition continued to Search. The blocked pop-up check continued
to Search. Replay, routine reload and stale-target refusal passed without
a model call.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-routines
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed tree/sidebar-routing-control-aliases-replay tree/menu-bar-qualified tree/menu-bar-stop
```

## Windows source build · Task Manager follow-up latency

In one Chrome trial before the change, asking "What about memory?" after
a CPU check took 2,784 ms. The two helper calls took 1,286 and 1,400 ms.
In the first single-helper trial the same follow-up took 1,529 ms in
Chrome and 1,567 ms in Edge. A second run took 1,490 and 1,665 ms
respectively. Both browsers stopped before focus on simulated input
and suppressed results during an interrupted separate read after focus.
These are elapsed times from delivering an
already transcribed command to panel completion on private desktops
with synthetic tabs and simulated focus. They exclude speech recognition.
These individual trials do not establish a typical speed or compare
different products.

The helper identifies the browser and its native Task Manager before
the panel attempts focus. The panel rechecks the pinned windows and
input boundary, confirms the handoff and sends one byte through a
private pipe. Only then does the helper obtain fresh table samples.
New requests without a pinned manager retain separate classification.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-cpu launch/sequence-edge-cpu
python -B -m unittest tests.test_nav_process tests.test_named_window tests.test_app_sequence
```

## Windows source build · Ranked tab readings

On private desktops with blank profiles and synthetic pages, Chrome and
Edge each returned three visible memory readings for the synthesized
follow-up "Show the top three". Replay used the same Task Manager. After
a combined check, the same phrase asked for a metric without requesting
focus. Choosing CPU returned three readings in each browser. Simulated
input during a subsequent combined check suppressed the result. These
trials used simulated focus and no language model. Unit tests separately
cover stable ordering, missing values, ties and malformed rows.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-cpu launch/sequence-edge-cpu
```

## Windows 0.178.0 installer

Temporary profiles covered a clean installation, updates from 0.177.0
and legacy 0.29.0, restart, runtime tamper refusal and uninstall. The
prior version remained recoverable. Settings, a routine and a synthetic
note survived the 0.177.0 upgrade and uninstall.

In the packaged stall fixture, three simulated interruptions with polling
enabled hid the overlay in 6.6 to 10.4 ms and cancelled the helper in
6.6 to 24.3 ms. These are single-machine observations on a fixture.

The installed tour handled Escape, replay and all four cursor speeds with
zero external actions. On a private desktop, a simulated interruption
after Chrome Downloads kept VS Code closed until approval. The remaining
request reached Search and Problems without revisiting Downloads.
Synthesized speech reached Equalizer in a blank portable VLC profile
through a test host using the packaged navigator. A separate stop before
Geometry left Essential selected. The production launcher rejected the
portable location.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_setup_lab 82078ea1c3d7324a00075dc6fcb8c9fd73f9c065f1368c605c2b36c4516d87a3
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor vlc/equalizer-voice vlc/nested-stop vlc/nested
python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-remaining
```

## Saved settings search order

The Windows source trial found Buffer Size in a disposable WPF settings
window, saved the order through the panel and restarted the fixture
with a different process ID. After a fresh connection and navigation
to the input device, the alias Buffer Length reached Devices with one
tab selection under a two-move limit. Moving the control to Playback
forced a fresh search. The panel archived the original record on request.
Five searches completed with zero decoy actions and zero model calls.
Run `python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-aliases-replay`
on a Windows lab branch. The trial uses a temporary profile.

## Windows application preferences

On a private Windows desktop, the source build opened the buffer size
page through a native Program Options command, a WPF Application
Preferences menu item and an Application Settings toolbar button.
Replay found the selected page without another selection. Each fixture
recorded zero model calls and zero decoy actions. The duplicate menu
entry and duplicate toolbar button were rejected. A toolbar rename from
Program Preferences to Application Preferences, a stop before dispatch
and a nested toggle substitution all ended without a selection.

In the Application Settings toolbar fixture the first panel request took
5,385 ms with UIA Invoke and 3,096 and 3,037 ms with the verified WPF
button peer. The corresponding invoke-to-dispatch intervals were 2,040,
122 and 41 ms. These are individual fixture observations, including
source helper startup in the panel totals. They do not predict timings
for a packaged application or a particular third-party editor.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-qualified tree/menu-uia-qualified tree/menu-bar-qualified
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-qualified-duplicate tree/menu-bar-qualified-stale tree/menu-bar-stop
```

## Windows handoff interruption

Run `python -B -m benchmarks.handoff_stop_lab` on a Windows lab branch.
In one source run, all 12 trials returned an uncertain result within
2.36 to 26.91 ms of a simulated Stop or input timestamp change. Both
Settings and Explorer used the production pipe controller with a disposable
child that stalled for two seconds before the result, before EOF, or after
closing stdout. Each trial checked that exactly one helper ran and exited.
No real folder or Settings page opened. This excludes device input latency
and does not show that Windows can retract an issued launch.

## Windows development build: stopping a stalled navigation helper

Three local Windows trials returned cancellation in 86.5, 68.2 and
61.0 ms after the controller signaled Stop. A disposable Python child
printed a success marker and then slept for eight seconds. The normal
deadline was six seconds. The controller discarded the partial response
and reaped the child. These observations measure the helper wait only.
They exclude input detection, app startup and anything already dispatched
to another process.

The private Chrome and VS Code trials separately checked the handoff
after Downloads, Task Manager reuse and interruption during a combined
CPU and memory read. The latter returned no task readings after the stop.

```powershell
python -m unittest tests.test_nav_process
python -B -m benchmarks.editor_navigation_lab launch/sequence-remaining launch/sequence-cpu
```

## Windows development build: interrupted app navigation

On an inactive Windows desktop with fresh Chrome and VS Code profiles,
the fixture signaled a stop after Chrome verified Downloads. It checked
that VS Code remained closed during review, then approved a new request
and observed Search followed by Problems. The navigation log contained
Downloads once. A separate stop-only run checked pointer shutdown.
The fixture simulates focus and interruption on the private desktop.

A separate run used one local `qwen3.5:4b` call to plan Chrome Download
settings and VS Code Source Control. After interruption at the first page,
the panel showed the remaining fixed command. With local AI and automatic
startup disabled, a fresh explicit Open approval started VS Code and the
fixture verified Source Control. Chrome was visited once. The incomplete
plan did not become a verified plan.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-plan-stop
python -B -m benchmarks.editor_navigation_lab launch/sequence-remaining launch/sequence-stop
```

## Windows 0.177.0 installer

In a temporary Windows profile, the new EXE upgraded 0.176.0 and kept the
previous version recoverable. Preferences, the saved routine and a test
note survived. The installer also refused a modified runtime. The packaged
tour handled Escape and replay, and the four Settings motion previews ran
without external actions.

In the private Windows menu fixture, the spoken request reached the target
in 3,079 ms and recognized the same page in 1,067 ms. The test observed
ten pointer positions, no decoy actions and no model calls. In three
simulated input interruptions with polling enabled, the overlay hid in
6-7 ms and cancellation took 12-29 ms. These single-machine observations
do not measure a competitor.

The [Chrome menu screenshot](chrome-task-menu.png) comes from a separate
instrumented source run with a new blank Chrome profile on a private
desktop. The test recorded 71 overlay frames and verified the Task Manager
window. Recording adds overhead, so this run is for visual inspection only.

```powershell
python -B -m benchmarks.windows_setup_lab 7b63b54e45011275fa448930a7f68c6607c398beb2cab7f188a0072389dd2a9e
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_milestone
python -B -m benchmarks.editor_navigation_lab launch/chrome-motion
```

## Windows 0.176.0 installer

The packaged agent used one local inference with `qwen3.5:4b` to match
pending Git edits to VS Code Source Control. With Chrome's microphone
default set to Block in a disposable profile, it verified both destinations
and repeated the check and navigation with AI disabled. The VS Code
single-tab and hidden-tab trials each passed six requests for Settings
and Keyboard Shortcuts, including repeats.

The nested WPF menu fixture took 5.23 s to reach the buffer size page,
433 ms to recognize the repeat and 689 ms for the audio devices follow-up.
The controller stopped 21 ms after simulated input during a stalled
expansion. It also refused a command that became a toggle. These are
individual observations on a private desktop during an upgrade test.
The timings do not establish relative performance in third-party apps.

The separate temporary profile retained settings, a routine, a sample
note and the recovery copy after upgrading from 0.175.0 and uninstalling.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-deeper tree/menu-uia-deeper-toggle tree/menu-uia-busy code/layout-none code/layout-single launch/sequence-permission-ai
python -B -m benchmarks.windows_upgrade_lab
```

## Local AI and Chrome permission checks

In the isolated Windows source trial, the local router selected
`qwen3.5:4b` and made one inference to match pending Git edits to VS Code
Source Control. The disposable Chrome profile had its microphone default
set to Block. The panel read that default, opened Source Control and
verified both destinations again with AI disabled on replay. No model
download was enabled. This was a functional test with synthetic profiles.
Run with `python -B -m benchmarks.editor_navigation_lab launch/sequence-permission-ai`.

## Chrome permission checks before an app switch

In the Windows source trial with disposable Chrome and VS Code profiles,
Chrome's microphone default was Block. The request with **if set to ask**
stopped at Chrome. The request with **if blocked** continued to VS Code
Search. With JavaScript allowed, **if blocked** stopped at Chrome and
**if allowed** continued to Search. The pop-up default was Block and
**if blocked** continued to Search. These checks used the Ask panel
with typed commands. Voice phrase mapping was tested separately without
a microphone. No preview moved focus to an app and the fixture recorded
no model calls. Run with
`python -B -m benchmarks.editor_navigation_lab launch/sequence-routines`.
Unit tests cover a different default on replay and a missing reading.

In a separate offline speech check with twelve synthetic routine names,
the 3,166-command grammar occupied 70,953 bytes before framing. Windows
David and Zira each produced the expected drafts for all six combinations
of JavaScript, images or popups and allowed or blocked, followed by Search
in VS Code. The drafts were compared without executing them. This does
not measure recognition from a live microphone.

## VS Code preferences with single or hidden tabs

In separate VS Code profiles on a private Windows desktop, the source
build opened Settings, Keyboard Shortcuts and Settings again. It also
recognized each immediate repeat without another selection. All six
requests passed in each of the single, hidden and multiple tab layouts
with modal editors off. Each profile started with a disposable file named
Settings. A separate accessibility observer checked each destination.
Both commands also passed individually in the default layout. The trials
used no language model. Split editor groups were outside this test.

```powershell
python -B -m benchmarks.editor_navigation_lab code/layout-none code/layout-single code/layout-tabs code/codeprefs code/bindings
```

## Windows WPF menu dispatch

On the same private desktop fixture as the two-submenu trial below,
the first request took 4.62 s with passive accessibility dispatch,
compared with 13.15 s previously. The repeat took 1.12 s and the audio
devices follow-up took 1.34 s. These are individual source runs, including
helper startup. A temporary trace of the older single-submenu path
measured 2.35 s and 2.22 s inside the two expand calls and 2.01 s in
the invoke call. The new path maps each peer by runtime ID and checks
the menu item role and live path before using its default action.
Closing a heading still uses explicit collapse.

Changing a leaf to a toggle at the final approval stopped the request.
The renamed ancestor, duplicate command, disabled item, interruption
and insufficient budget trials all ended without a selection. A simulated
input change during a stalled expansion stopped the controller in 27 ms.
This does not measure or cancel work already sent to the application.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-deeper tree/menu-uia-deeper-toggle tree/menu-uia-deeper-stale tree/menu-uia-deeper-stop tree/menu-uia-busy
```

## Windows development build with two WPF submenus

On a private desktop, the source build followed Tools, Options, Settings
and Preferences to the buffer size page in 13.15 seconds. A repeat
recognized the open page in 1.15 seconds. The audio devices follow-up
took 1.38 seconds. Cancellation and renaming the outer Options submenu
before invocation each stopped navigation with zero selections. No trial
used a model or activated a decoy. These are single observations from a
WPF fixture that holds popups open on an inactive desktop. Live third-party
applications and physical interruptions still need separate verification.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-deeper tree/menu-uia-deeper-stop tree/menu-uia-deeper-stale
```

## Windows 0.175.0 installer

In the installed Windows routine trial, synthetic speech produced a
two-routine preview. No app started before approval. At a simulated
8 GB of free RAM, the assistant checked Chrome's microphone default
and opened VS Code Search. Replaying with 9 GB free opened Chrome
Downloads and VS Code Search instead. The trial used disposable app
profiles and made zero model calls. It tested route selection, not
the accuracy of the Windows memory counter or microphone recognition
in a noisy room.

A temporary profile upgraded from 0.174.0 and retained its saved routine,
settings, sample note and recoverable prior version through uninstall.

## Windows 0.174.0 installer

The installed assistant opened Graphics and its Renderer tab in 2584 ms
for the graphics processor question below, with local AI enabled and
zero model calls. The same question in the 0.173.0 installed fixture
took 13495 ms and one model call. These are individual observations
on isolated Windows desktops. Startup and machine load can vary.

The prepared repeat took 1091 ms after waiting for readiness outside
the timer. Immediate replay of the equivalent direct command took
1053 ms, so this run did not show a packaged speed advantage from
preparation. The separate Preferences dialog fixture opened in 1248 ms
and repeated a Fonts lookup in 305 ms. The sidebar interruption test
stopped a prepared search before selection. No fixture activated a decoy.

The installed tab fixture passed eight state searches including mixed
values, replay after a state change and duplicate controls. It also passed
three two-page comparisons and an interruption between moves. There were
zero control activations and zero model calls. Run the offscreen checks
with `python -B -m benchmarks.tab_explore_lab --installed`.

## Main-window settings discovery in the Windows development build

On an isolated desktop, the source build opened Graphics and its Renderer
tab in 3362 ms for "Where can I use my graphics processor to speed up
rendering?" The next request repeated that question in 965 ms. An immediate
replay of the equivalent direct command took 1666 ms. Both repeat requests
verified the same active page without selecting anything. The first repeat
used a prepared process after the fixture waited for readiness outside the
timer. The immediate replay launched a fresh process. These are individual
panel timings, including source-build helper costs, with zero model calls.

In a separate sidebar trial, cancellation at the first selection prompt
retired the prepared process and left the category unchanged. A fresh
request then opened the requested page. Run the source fixtures with
`python -B -m benchmarks.editor_navigation_lab tree/sidebar-graphics tree/sidebar tree/handoff`
on a Windows lab branch. The tests use synthetic controls and input
boundaries and do not establish performance against other products.

## Saved settings topic after reconnect

In the isolated Windows graphics fixture, the source build took 11.176 s
to interpret a graphics question and navigate from General through Graphics
to Renderer. Ollama selected qwen3.5:4b with a 3516 ms load, 156 ms probe
and no detected spill. The test saved the verified topic, unloaded the
model, disconnected and picked the same fixture again. After an offline
preview and a switch to Display, repeating the question took 1.994 s with
no new model call. Renderer was already selected inside Graphics on return.
These observations include different starting states and helper startup
costs. They do not isolate inference speed or measure another product.

## Windows 0.172.0 installer

The packaged tree/menu-pages fixture opened Preferences in 1216 ms.
A repeat took 494 ms, Audio Devices took 589 ms, Fonts took 615 ms,
its repeat took 441 ms and simulated speech took 789 ms after recognition.
This was one run on an isolated Windows desktop during setup testing.
The fixture waits for readiness before prepared requests. It made no model
calls or decoy selections. All four invalid handoffs were rejected without
selecting anything. A standalone settings tree opened in 1669 ms and
confirmed the current page in 555 ms.

## Prepared Windows settings follow-ups

In the isolated tree/menu-pages WPF fixture the Fonts request, its repeat,
and a simulated voice request for audio devices took 526, 339 and 656 ms.
An earlier prepared run took 490, 370 and 627 ms. The previous cold run
took 1375, 1089 and 1447 ms. The fixture waits for readiness between
requests outside these timings. Initial settings launch still took 2900 ms
and an immediate audio request took 1448 ms. These are individual panel
observations on a private desktop with no model calls or microphone input.

## Windows WPF settings selection after 0.171.0

The [settings fixture](../benchmarks/tree_lab.py) ran on private Windows
desktops with simulated foreground focus. These are single source runs
with no model calls. Times include helper startup and result verification.
They do not establish typical latency on an active desktop.

| Panel action | Earlier run | Selection-only run |
| --- | ---: | ---: |
| Open preferences and navigate to Buffer Size | 7.165 s | 2.905 s |
| Switch to Audio Devices | 3.679 s | 1.473 s |
| Open Fonts in the same dialog | 3.296 s | 1.375 s |
| Spoken follow-up to Audio Devices after recognition | 3.554 s | 1.447 s |
| Already on Fonts | 1.128 s | 1.089 s |

Both runs used the same menu fixture without timing probes inside the
native helper. An additional diagnostic run took 8.179 s to open and
reach Buffer Size. Individual UI Automation selection calls took about
two seconds. Disabling automatic focus on its own left the delay in
place. The selection-only path binds the legacy accessibility pattern
to the same runtime ID and role through the parent chain, then verifies
the layout again before dispatch. A failed selection is never retried.

The changed sidebar, nested tab and menu fixtures rejected stale targets.
The duplicate-control case returned to the starting page. Simulated input
stopped further selections in the tree and paired-control cases. The
ten fixtures below recorded no decoy actions.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-pages tree/sidebar-routing-tree tree/sidebar-routing-control-pair-aliases-read tree/navigation
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-pair-duplicate tree/sidebar-routing-control-pair-stop tree/menu-stale
python -B -m benchmarks.editor_navigation_lab tree/sidebar-stale tree/sidebar-routing-stale tree/sidebar-routing-tree-stop
```

## Settings questions inside an open dialog

The source [Windows fixture](../benchmarks/tree_lab.py) ran on a private
desktop with synthetic speech. After opening a WPF preferences dialog
and navigating to Audio Devices, the panel recognized a question about
adjusting buffering for recordings. One Qwen 3.5 4B call chose Buffer Size.
With a 2,048-token context the probe reported 3,071,289,588 resident GPU
bytes and no spill. The helper verified the page in the same popup.

| Step | Panel time in one run |
| --- | ---: |
| First question including cold inference | 11.34 s |
| Repeat on the selected page after releasing the model | 1.06 s |
| Return to Audio Devices with AI off | 3.74 s |
| Replay Buffer Size from Audio Devices with AI off | 3.32 s |

Times start at panel dispatch after speech recognition. This single run
does not isolate the effect of batching UI Automation properties. A separate
fixture closed the popup twice. Both follow-ups stopped without reopening
it. The paired slider fixture also stopped on simulated input. All three
fixtures reported zero decoy actions.

## Windows 0.171.0 installer

The [Windows x64 build](SHA256SUMS-0.171.0.txt) passed fresh installation,
legacy upgrade, panel startup, tamper refusal and removal in temporary
profiles. The [upgrade from 0.170.0](../benchmarks/windows_upgrade_lab.py)
retained preferences, a saved routine, a synthetic note and the previous
app recovery copy through restart and uninstall.

The [installed stall fixture](../benchmarks/windows_setup_lab.py) used
three simulated interruptions per mode. Cancellation returned in 6.9 to
10.7 ms with polling and 873 to 909 ms with polling disabled. This measures
a stalled accessibility call with synthetic signals. Physical input latency
and other applications may differ.

On a private Windows desktop, the [Edge puzzle test](../benchmarks/sudoku_lab.py)
stopped after eight verified entries, resumed the same board and restored
all 51 entries with one undo. The second board stayed unchanged. The helper
refused a substitute board and an ambiguous puzzle.

The [installed Chrome test](../benchmarks/browser_settings_lab.py) used
a disposable English profile and synthetic speech. It verified paired
defaults for camera and microphone, location and notifications, and
microphone and location. The notification follow-up worked, simulated
interruption prevented the next page from opening and the run made
zero model calls.

## Windows router startup after CUDA recovery

The [recovery lab](../benchmarks/windows_router_recovery.py) forced a CPU-only
first smoke request on a private server with CUDA 13 selected. This
simulates failed GPU discovery. In the same panel session, the app
released the failed load, recovered with CUDA 12, released the router,
then used CUDA 12 first on a fresh server.

| Attempt | Model load | Warm JSON probe | GPU residency |
| --- | ---: | ---: | ---: |
| Forced CPU probe | 3,319 ms | Skipped | 0 bytes |
| Recovery | 3,280 ms | 132 ms | 3,071,289,588 bytes |
| Fresh load after release | 3,118 ms | 130 ms | 3,071,289,588 bytes |

Each server reported zero loaded models before exiting. Both successful
loads used Qwen 3.5 4B with a 2,048-token context and at least
2,404,724,736 free GPU bytes at the recorded residency checks. This
verifies selection order and clean shutdown. A single forced failure
cannot establish the frequency of natural failures or a typical time saving.

The installed browser workflow passed 24 steps in Chrome and 24 in Edge
using offline HTML, including a spoken search for action items in the
meeting notes tab, tab restoration, ambiguity and cancellation. The
desktop tests used simulated foreground and input state. Microphone
accuracy and live personal profiles were outside this run.

## Hands-free repeat on the Windows development branch

In the updated `code/named-reuse` lab, Qwen 3.5 4B chose Source Control
and Problems in a disposable VS Code profile. With AI switched off and
model calls set to fail, the Windows recognizer decoded a synthetic Zira
request for the files changed with Git followed by Output. Enabling
automatic navigation ran both steps. A second request naming VS Code
reused Problems and opened Search. The next request needed one new
inference for Keyboard Shortcuts and waited for review. An expired
button stopped before dispatch. The lab used real UI Automation with
simulated foreground and input state on a private desktop.

## Verified follow-ups in a named VS Code window

In `python -B -m benchmarks.editor_navigation_lab code/named-reuse`, the
initial request opened Source Control and Problems in a disposable profile.
With local AI off and model calls configured to fail, the revised request
verified Source Control and Output. With AI back on, just the Keyboard
Shortcuts description went to the model. A separate UI Automation observer
checked each final view. Foreground changes and input timing were simulated.

The first Qwen 3.5 4B probe reported zero GPU bytes after a 3,576 ms load.
The app evicted that instance in 290 ms before retrying with a private
CUDA server. The retry loaded in 3,584 ms, with 3,071,289,588 bytes on
the GPU and no spill. Re-enabling AI for the last request incurred a new
3,363 ms load. These load times exclude navigation and generation.

## Reusing individual VS Code views on Windows

Run `python -B -m benchmarks.editor_navigation_lab code/picked-reuse`
on a Windows lab branch with the default Ollama port free. A disposable
VS Code profile and a local qwen3.5:4b router verified Source Control
and Problems. Repeating both views and then replacing Problems with
Output succeeded while model calls were set to fail the test. Changing
the second step again to a description of Keyboard Shortcuts sent just
that one question to the router. An independent UI Automation observer
checked the final view of all four requests. Input timing was simulated
on the private desktop. The 2,048-token model probe reported no VRAM spill.

## Windows 0.170.0 installer

The [Windows x64 installer](SHA256SUMS-0.170.0.txt) passed the temporary
profile setup lab, including a legacy upgrade, fresh installation, panel
startup, tamper refusal and uninstall. In three synthetic stalled UIA
requests, the installed polling path returned from cancellation in
8.7 to 28.6 ms. The comparison with polling disabled took 849 to 915 ms.
The fixture used synthetic cancellation signals. The separate upgrade
from 0.169.0 retained settings, a routine, a synthetic note and the
recovery copy through restart and uninstall.

On a private Windows desktop, the installed app read Camera, Microphone,
Location and Notification defaults from an English Chrome test profile.
The [settings lab](../benchmarks/browser_settings_lab.py) checked opening
each page, reading it again, and opening it without requesting a read.
The paired camera and microphone check stopped before the second action
on simulated interruption. No model was called. A separate source run
with `--location-block` reversed the Location and Notification defaults.

## Windows takeover during local inference

After 0.169.0, the [interruption lab](../benchmarks/inference_lab.py)
started a fresh accessibility lookup immediately after cancellation,
before joining the worker. Both runs used a private Ollama process,
Qwen 3.5 4B, a 2,048-token context and a 6 GiB GPU. A timer requested
cancellation 60 ms into the HTTP response wait. The table gives elapsed
milliseconds from the actual stop signal for return and empty residency.
Lookup timing starts when the next direct request begins.

| Run | Phase | Return to dispatcher | Empty Ollama inventory | Direct UIA lookup |
| --- | --- | ---: | ---: | ---: |
| Initial | Loading | 7.620 | 4301.099 | 234.981 |
| Initial | Resident | 0.733 | 131.148 | 227.877 |
| Initial | Resident | 20.377 | 212.420 | 219.939 |
| Initial | Resident | 0.562 | 172.889 | 224.766 |
| With unload evidence | Loading | 7.623 | 4124.545 | 203.971 |
| With unload evidence | Resident | 21.361 | 213.485 | 224.093 |
| With unload evidence | Resident | 11.014 | 164.426 | 229.672 |
| With unload evidence | Resident | 16.009 | 138.716 | 206.490 |

Each direct lookup began while the model worker was still active. Both
cold lookups completed before cleanup. The offscreen control correctly
returned hidden. The interrupted walkthrough drew no steps and activated
no controls. Each stop led to one unload. Free GPU memory returned to
6,285,164,544 bytes after each trial and a fresh AI lookup succeeded at
the end of each series. For the cold stop, the initial run had no spill
reading. The second run confirmed full GPU residency at unload using the
existing identity and context checks. Neither cancelled cold probe admitted a model.

Run `python -B -m benchmarks.inference_lab --trials 3` on a Windows lab
branch with the default port idle. The run directory contains
`takeover.json` and a redacted critic packet. These timings exclude key
detection, actual window activation and competitor measurements.

## Windows 0.169.0 installer

The [Windows x64 installer](SHA256SUMS-0.169.0.txt) passed install,
restart, tamper refusal, uninstall and reinstall in temporary profiles.
Upgrading from 0.168.2 retained a saved routine, local settings and a
synthetic note. The previous build remained available for recovery.
A separate test upgraded 0.29.0. Three panel launches became visible in
1.314, 1.115 and 1.222 seconds. During simulated stalls the installed
accessibility reader stopped 19.4, 7.7 and 22.8 ms after cancellation.
This excludes physical input detection.

On private desktops the installed tour responded to Esc and replay,
and the settings preview exercised four speeds. The production browser
helper refused the offline puzzle URL. With a fixture-specific helper,
the installed panel resumed from Rule 3, reached Rule 10 in one edit and
cleared it on request. Different text, rule or editor identity prevented
a write. This does not verify the public site.

A temporary Chrome profile had different camera and microphone defaults.
The installed app read each separately, left ordinary navigation free of
readings and stopped before the second page in the interrupted pair test.
The fixture simulated the input clock and used no inference.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_setup_lab 22718dc73b232c04e7841ae6ad72c541128a007cd515d6268aa1f7b3addf1232
python -B -m benchmarks.editor_navigation_lab --installed setup/cursor rules/chrome
python -B -m benchmarks.browser_settings_lab --installed --devices
```

## Windows 0.168.2 installer

The [checksum-pinned installer](SHA256SUMS-0.168.2.txt) passed fresh
install, upgrade from 0.167.0 and legacy 0.29.0, recovery, restart,
tamper refusal, uninstall and reinstall in temporary Windows profiles.
Saved settings, a routine and a synthetic user note survived the 0.167.0
upgrade and uninstall. Three panel launches took 1.24–1.35 seconds to
become visible. The installed accessibility reader stopped in 6.7, 9.0
and 26.3 ms after a timed cancellation during simulated stalls. These
measurements exclude physical input detection and other task types.

On private desktops, the installed tour stopped and replayed, and Settings
showed all four speeds. The conditional routine reached Chrome Downloads,
VS Code Search and Problems in 3.70 seconds after speech recognition
with both apps already running. Replay skipped at the synthetic RAM
threshold. A separate request used one Qwen 3.5 4B call to choose two
views and reused them offline for a second PDF. The lab intercepted
the Explorer handoff and simulated focus and input for app navigation.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_setup_lab 2176ecaafd03dd2c14b78ae3652e5ade1b5c72df1fac49307981c28440c40d33
python -B -m benchmarks.windows_milestone
```

## Windows development branch · Cursor practice

The private Windows desktop fixture opens the first-run tour in a
temporary profile. It checks movement, interrupts with a synthetic Esc,
waits past the original landing time and verifies that the hidden cursor
does not move. Back restarts the sample. Instant places the cursor at
its destination immediately. The fixture also tries all four Settings
speeds and closes the dialog during a glide without saving preferences.
The lesson uses transparent PNGs rendered by the native Ink.Pointer
method. Regenerate them with `python -B -m benchmarks.cursor_sprites`
after changing the Windows cursor. Tk handles movement inside the sample.

```powershell
python -B -m benchmarks.editor_navigation_lab setup/cursor
```

## Windows development branch · Reusing views with a fresh file selection

In a private Windows desktop test, Qwen 3.5 4B chose Chrome Download
settings and VS Code Source Control in one local call with no reported
VRAM spill. After verification, the panel turned off AI and requested
a different synthetic PDF with the same two app clauses. Enter stayed
at preview with automatic opening enabled. A manual run verified both
apps again and passed the new file to the intercepted Explorer handoff.
The test did not open the interactive Explorer shell. Neither workflow
offered replay. Forgetting the choices restored the AI requirement.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-file-ai
```

## Windows development branch · Slow desktop tabs

In the offscreen WPF fixture the Recording tab added a Monitor button
on a 205 ms timer after selection. The Windows source build found it
on an explicitly named page, during a search across initially empty
content and on a previously learned shortcut. The named and shortcut
cases each needed one tab selection. Two late buttons with the same
name caused a return to the starting tab. WPF counted selections
independently. No button was pressed and no model was called.

The helper polls at 55 ms intervals with a 350 ms grace period for
missing controls on eligible pages. UI Automation and confirmation
reads add time. Slower pages can still be missed.

```powershell
python -B -m benchmarks.tab_explore_lab
```

## Windows development branch · Conditional routines

On a private Windows desktop with disposable Chrome and VS Code profiles,
synthesized speech requested Morning setup with more than 8 GB of free
RAM. A synthetic 9 GB reading allowed Chrome Downloads, VS Code Search
and Problems to open from different views in 5,553 ms after recognition.
Replay preview did not sample RAM. Running that preview at exactly 8 GB
requested neither window. A separate stop after Chrome prevented both
editor steps. Replacing the saved routine invalidated its approval.
This single run used simulated input and focus and made zero model calls.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-routines
```

## Windows development branch · Conditional checks

On an isolated desktop a synthesized 80 percent RAM request previewed
without reading capacity. With automatic opening enabled, synthetic
81 percent usage triggered a fresh comparison in the private Chrome
Task Manager. Replay at exactly 80 percent did not focus the browser.
One earlier task used Qwen 3.5 4B to open Task Manager. The conditional
requests ran with AI disabled. The test simulated input and focus.

The Windows Settings lab intercepted the launch before the OS handler.
It skipped Storage at exactly 10 GB and requested the catalogued Storage
page one byte below the threshold. Both disk readings were synthetic.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-tabs-ai settings/navigation
```

## Windows development branch · Offline audio latency requests

In a blank portable Audacity 3 session, synthesized speech asked
“Where can I reduce latency for audio recordings in Audacity?”
The source build opened Audio Settings in 2,691 ms after recognition.
Replay took 1,099 ms. After opening Playback, asking for recording
latency settings returned to Audio Settings in 1,123 ms. A playback
latency question verified the same page. All five requests ran with
zero model calls. The test independently checked the selected page.
It used a private desktop, simulated focus and no projects or recording.

In the separate WPF selector fixture, the same question without the app
name reached the buffer dropdown in 7,753 ms and replay took 1,830 ms.
The previous source run used a cold model and took 15,043 ms. These
single samples include helper preparation and exclude speech recognition.
The offline request skipped model loading and generation. The less
familiar “Where can I adjust buffering for audio recordings?” still
used one local Qwen 3.5 4B call with no reported spill.

```powershell
python -B -m benchmarks.editor_navigation_lab audacity/audacity-latency
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-selector-offline tree/sidebar-routing-selector-ai tree/menu-sidebar-ai
```

## Windows development branch · Separate settings captions

In an isolated WPF window, a synthesized question about reducing
recording latency routed to Buffer size using one local qwen3.5:4b
call. The cursor opened Audio and Playback and identified an unnamed
dropdown under a static Audio buffer length (samples) caption. After
AI was disabled, replay marked it again. Asking for sample rate and
buffer size together produced two simultaneous rings. The numeric
reading request declined because only one selector was a slider.

Separate checks located an unnamed checkbox and radio button. Editable
dropdowns, conflicting names and crowded groups returned to the starting
page with no saved route. The fixture recorded zero decoy actions.

The source run took about 15 seconds including cold model startup and
helper preparation. Replay on the open page took about 1.9 seconds.
These are single runs on an inactive desktop with simulated focus.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-selector-ai
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-selector tree/sidebar-routing-control-selector-toggle tree/sidebar-routing-control-selector-radio
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-selector-conflict tree/sidebar-routing-control-selector-crowded tree/sidebar-routing-control-selector-editable
```

## Windows 0.167.0 installer

The [unsigned x64 installer](SHA256SUMS-0.167.0.txt) upgraded 0.166.0
in a temporary profile. Restart and uninstall preserved preferences,
a saved routine, a synthetic note and the previous version for recovery.
A separate upgrade from 0.29.0 checked locked installation refusal,
the private Python runtime and detection of a modified library.
The panel appeared in 1,214 and 1,110 ms after that upgrade.

In three simulated accessibility stalls with polling enabled, the
overlay disappeared in 6.9 to 7.5 ms and cancellation took 9.6 to
22.2 ms. With polling disabled, cancellation took 865 to 919 ms.
These measurements exclude physical input latency.

On isolated desktops, the installed app stopped during a stalled
settings lookup, completed a VS Code and Chrome plan with two memory
comparisons including replay and no model calls, and cancelled another
sequence before its second app started. Focus and interruption were
simulated. The browser used synthetic tabs.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/stalled launch/sequence-review launch/sequence-stop
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_setup_lab 859c41eca757d64e4c93d59c8f01c5755c6b7660f4c46a9002b5fba3a28aa00c
```

## Windows development branch - Local AI and tab measurements

Run `python -B -m benchmarks.editor_navigation_lab launch/sequence-tabs-ai`.
On an inactive Windows desktop with simulated focus, the panel took
"Open Chrome to inspect which tabs are hogging RAM". Local qwen3.5:4b
selected the Browser Task Manager once. A new private Chrome profile
loaded synthetic tabs and Ask reported memory and a process ID. With
AI disabled, repeating the same request returned another measurement
without another launch or model call. Tab titles and the request wording
stayed out of the recorded events. This test covers the single-browser
path. The combined VS Code and Chrome plan uses simulated windows in
the unit suite.

## Windows development branch - Correct Sudoku mistakes

Run `python -B -m benchmarks.sudoku_lab`. On separate private Chrome
and Edge desktops, the panel recognized a synthetic spoken correction
request with automatic filling enabled. Voice and preview left a seeded
mistake untouched. After explicit approval, an independent accessibility
read matched the expected 81 digits with the wrong digit corrected and
50 cells still blank. Repeating the correction preserved the undo record.
Undo restored the seeded mistake. Both browsers rejected an altered sheet.
This used offline practice boards and simulated input boundaries.

## Windows development branch - Audio device navigation

On a private WPF desktop, each of three requests for input or output
devices reached the correct dedicated section in one selection with
a two-move budget. Repeating each request verified the selector with
no additional selection. When Playback lacked the requested selector,
the helper continued to Audio and its Playback tab in three total
selections. No dropdown opened and no model ran.

A diagnostic on the delayed control fixture attributed 2,013 and
2,012 ms to the two Windows selection calls. The helper batches
structural header properties for each observation and checks the
target again before selection. The delayed case still took 8.27 s
from source. Dedicated sections took 5.23 to 5.42 s and the fallback
took 10.23 s. These are single fixture runs with simulated focus,
including source compilation. They do not establish a live speedup.

`python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-dedicated-input tree/sidebar-routing-dedicated-output tree/sidebar-routing-control-dedicated-output tree/sidebar-routing-dedicated-miss`

`python -B -m benchmarks.editor_navigation_lab tree/sidebar-toggle tree/sidebar-multiple tree/sidebar-routing-stale tree/sidebar-stop tree/sidebar-routing-control-loading`

## Windows development branch - Loading settings panes

Run `python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-loading tree/sidebar-routing-control-loading-stuck`.
A private WPF preferences window displayed a progress bar before exposing
a playback offset control after an 830 ms timer. Before the change the
request returned uncertain. The updated helper selected Audio and Playback
once each, verified the control and confirmed it again without moving.
With a permanent progress bar and an already visible matching selector,
the helper stopped with an uncertain result after the same two moves.
No route was cached in that case. Neither trial invoked a decoy or used
a model. The 1.3 second polling deadline does not bound individual UI
Automation calls or total task duration.

## Windows 0.166.0 installer

The [unsigned x64 installer](SHA256SUMS-0.166.0.txt) includes the Python
runtime and compiled Windows helpers. The installed panel handled nine
capacity questions, 16 Settings requests and 12 File Explorer voice
requests with synthetic English speech and no model calls. Explorer
picked the second newest eligible screenshot and the second largest
video in disposable folders. The test intercepted Explorer and Settings
before launch. It checked Settings headings in a private WPF fixture.

Run `python -B -m benchmarks.editor_navigation_lab --installed settings/navigation explorer/navigation settings/heading`.

The installed offline Chrome Sudoku board refused four ambiguous solve
or hint requests and passed undo. Run
`python -B -m benchmarks.sudoku_lab --installed --ambiguous`.

An upgrade from 0.29.0 exercised a locked installation, changed runtime
refusal, uninstall, reinstall and data retention without system Python
on PATH. The panel appeared in 1,273 and 1,105 ms after upgrade and
1,267 ms after reinstall. During three simulated accessibility stalls
with polling enabled, overlay dismissal took 6.1 to 6.5 ms and cancellation
took 16.6 to 21.7 ms. This excludes physical input latency. The control
with polling disabled took 839 to 912 ms to cancel.

Run `python -B -m benchmarks.windows_setup_lab ff67a1c41d77ef101fa83d7193c5aa378466e186fb1d7b8b5a6a89a042b69fbe`.

The 0.165.0 to 0.166.0 upgrade preserved preferences, a routine, the
prior recovery copy and a synthetic note through restart and uninstall.
Run `python -B -m benchmarks.windows_upgrade_lab`.

## Windows 0.165.0 installer

The [unsigned x64 build](SHA256SUMS-0.165.0.txt) upgraded an isolated
0.164.0 installation. Restart and uninstall preserved the saved settings,
a routine, the previous recovery copy and a synthetic user note.

A separate 0.29.0 upgrade exercised a locked installation, refusal of
a modified runtime and reinstall without system Python on PATH. The
panel appeared in 1,210 and 1,096 ms after upgrade and 1,198 ms after
reinstall. In three simulated UI Automation stalls with polling enabled,
the overlay disappeared in 5.9 to 6.8 ms and cancellation took 9.3 to
30.8 ms. The fixture excludes physical input latency.

Run `python -B -m benchmarks.windows_setup_lab 9812fb6aab6219876b23850a03378e5fff699fcec676be8c49dbb0c8746ae174`
and `python -B -m benchmarks.windows_upgrade_lab` on the Windows lab branch.

The installed build passed six synthesized voice checks for Chrome
content permissions. It opened JavaScript, Images and Pop-ups, verified
repeat requests and handled three unfamiliar descriptions with local
qwen3.5:4b. The offline Sudoku fixture filled 32 blanks and restored
the board without inference. Both used isolated Windows desktops.

Run `python -B -m benchmarks.browser_settings_lab --installed --content --ai`
and `python -B -m benchmarks.editor_navigation_lab --installed launch/fresh-chain-chrome`.

## Windows development branch - Local capacity readings

Run `python -B -m benchmarks.editor_navigation_lab settings/navigation`
and `python -B -m benchmarks.ink_lab`. The first uses nine synthesized
English voice questions and typed input in a private Windows panel.
The fixture reads RAM, NVIDIA VRAM (when available) and disk counters,
intercepts badge calls and verifies the panel text against the sample. No app launch or model
call was needed. A separate offscreen native test checks all three cursor labels
and rejects malformed inputs.

## Windows development branch - Settings navigation

Run `python -B -m benchmarks.editor_navigation_lab settings/navigation settings/heading settings/intent`.
The Windows panel routed 16 synthetic English requests to the expected
handoff without model calls. The native helper checked the registered
protocol and ten additional [Windows Settings URIs](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings).
The private WPF fixture now invokes its own Advanced display button and
checks the resulting level-one heading. Duplicate, disabled and wrong-owner
controls, stale bounds and interruption before invocation must leave the
button untouched. The helper also refuses mismatched route pairs and exits
without launching when approval is missing.
The lab intercepts dispatch, so it cannot establish that a particular
Windows build displays the expected page or English heading.

Local qwen3.5:4b chose all nine expected destinations for unfamiliar
questions, including six about storage, installed programs, PC hardware
and networking. The last question reused a simulated verified result
without inference. No real Settings page was opened or preference changed.

## Windows development branch - Ambiguous Sudoku

Run `python -B -m benchmarks.sudoku_lab --ambiguous`. On an isolated
Chrome desktop the fixture removes the given 8 at row 3, column 3 and
enters it as an editable player digit. The displayed digits now match the
unique practice grid. The fixed clues still allow multiple solutions.
Preview and execution for Solve and Next move all identified row 2,
column 2 as allowing 7 or 8. An independent UI Automation read verified
all 81 cells after each request. Undo restored the starting board.

## Windows development branch - Sudoku chain hints

The Chrome offline fixture supplied a fixed 32-blank puzzle through the
new-board generator. The panel recognized a synthesized solve request,
filled the board, and restored the original entries on explicit undo.
After simulated focus returned to Ask, a read-only hint traced a six-cell
XY-chain. The test checked both endpoints in the explanation and used an
independent UI Automation reader to confirm the original 81 digits.
The Edge trial solved and restored a generated hard board with 56 blanks,
including a naked triple and an X-Wing. Neither trial needed inference.
The tests use private desktops and do not measure caption readability.

Run `python -B -m benchmarks.editor_navigation_lab launch/fresh-chain-chrome launch/fresh-patterns-msedge`.

## Windows 0.164.0 installer

The [Windows x64 installer](SHA256SUMS-0.164.0.txt) upgraded a temporary
0.163.0 profile without changing its preferences or saved routine. The
voice preparation switch started off, was enabled in Settings and stayed
enabled after restart. Uninstall kept the synthetic note, routine,
settings and previous version for recovery.

A separate migration from 0.29.0 tested an update while locked, startup
without system Python on PATH, refusal of a modified runtime and clean
reinstallation. The panel appeared in 1,255 and 1,102 ms after migration
and 1,197 ms after reinstall. In three simulated UI Automation stalls,
polling stopped the lookup in 7.2 to 23.8 ms. Across six trials with and
without polling, the overlay disappeared in 6.0 to 7.4 ms. These times
exclude physical input latency.

Run `python -B -m benchmarks.windows_setup_lab 72f92ee62cd8dec1bade1907e7ac031fa93b0394c001619687e14a3380fcd83a`
and `python -B -m benchmarks.windows_upgrade_lab` on the Windows lab branch.

The same EXE passed `python -B -m benchmarks.windows_milestone` on
private Windows desktops. The direct paired search took 6.96 s, verified
two rings and stopped on simulated interruption. The spoken menu route
took 10.63 s. Repeat checks took 1.01 and 1.04 s respectively. Neither
used a model or triggered decoy controls. Separate qwen3.5:4b trials
verified four VS Code view requests and ten Chrome permission page
requests, including eight synthetic speech checks.

## Windows lab - Prepare AI during speech

Run `python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-topic-voice`.
The fixture replaces microphone capture with paced synthetic speech,
runs CPU recognition and simulates foreground focus on an inactive desktop.
It checks that preparation starts during speech, before the request
reaches the model or the panel changes focus. One qwen3.5:4b admission
reported 3,848 ms load, 134 ms probe and no VRAM spill. One model call
selected buffer size. Audio > Playback opened with two selections, no
decoy actions and a successful release. The draft was ready at 3,937 ms
and the panel finished at 15,610 ms (11,673 ms after recognition).
This single run includes speech and excludes microphone setup. It does
not establish a typical speedup or measure wake-word recognition.

## Windows lab - Direct audio questions

With the same disposable sidebar fixture and synthesized question
"Where can I reduce audio latency?", the development build launched
TreeNav at 961 ms and reached Audio > Playback in 8,202 ms without
loading a model. The earlier cold run took 15,927 ms. These are single
source runs timed from voice draft submission, excluding recognition.
The direct route made two selections, found Audio buffer length and
verified the open page again in 1,722 ms. Competing controls returned
to the starting page. A layout change stopped navigation after one
selection. No fixture recorded a decoy action.

The AI case now asks "Where can I reduce latency for audio recordings?"
An initial attempt failed the topic or page check. After clarifying the
buffer description, qwen3.5:4b reached the expected control in 24,941 ms
including a 4,694 ms load. This remains slow. The native renderer rejected
the simulated foreground boundary. The direct route requires no AI badge.

Run `python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-topic-direct tree/sidebar-routing-topic-ai tree/sidebar-routing-topic-duplicate tree/sidebar-routing-stale`.

## Windows lab - Feedback during cold inference

In `tree/sidebar-routing-topic-ai`, enabling AI immediately before a spoken
request started the source renderer alongside local inference. The app
sent the Thinking command at 767 ms. The navigation helper launched at
9,237 ms and the panel completed at 15,927 ms. The simulated input boundary
on the inactive desktop failed the native foreground check, so the renderer
skipped display (`thinking_accepted=false`). This measures command dispatch,
not time to visible feedback. The separate `benchmarks.ink_lab` offscreen
test exercises the native thinking layer, click-through and dismissal.

## Windows lab - Spoken audio settings

In a disposable WPF fixture, synthesized speech asking where to reduce
audio latency led to Audio > Playback and the Audio buffer length slider.
One local qwen3.5:4b call selected the topic. The panel took 14.58 s
including startup (3.32 s model load, 137 ms probe, no reported spill).
Replay with AI off took 1.79 s on the open page. The sample rate request
found Sampling frequency there without changing tabs. With competing
buffer controls, the app returned to the starting page without saving a
route. Neither fixture recorded a decoy action.

Reproduce with `python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-topic-ai tree/sidebar-routing-topic-duplicate`.

## Windows development branch - Equivalent setting labels

A disposable WPF settings window exposed **Audio buffer length** on
Audio > Devices. The first **Buffer size** request visited Audio, Playback
and Devices. From Recording, **Buffer length** then needed one tab
selection to reach Devices, within a two-move limit that reserved one
move to return. After the fixture relocated the control to Playback,
the same request checked Devices, then found and verified the new
location. The five-request sequence recorded no decoy actions or model
calls. This measures route reuse, not a cold-start speedup.

A separate temporary trace of the paired settings question showed
2.24 seconds inside menu expansion, 2.01 seconds in invocation and
2.01 seconds per selection on the private desktop. Batching reads of
header properties did not materially change the full route time, so
that experiment is excluded from the product.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-aliases-replay
```

## Windows 0.163.0 installer

The [checksum-pinned installer](SHA256SUMS-0.163.0.txt) upgraded
a temporary 0.162.0 profile, retained a saved routine and settings,
and kept a recovery copy. Restart and uninstall preserved the fixture
note and updated preferences. The separate 0.29.0 migration fixture
checked the GUI, locked updates, tamper refusal and a clean reinstall.
Panel startup took 1326 and 1147 ms after migration and 1278 ms after
reinstall on this machine.

In three simulated Windows UI Automation stalls with polling enabled,
the menu lookup stopped in 9.2 to 16.7 ms. With polling disabled for
comparison it took 848.8 to 914.6 ms. The overlay disappeared in 6.0 to
7.6 ms across all six trials. These are software cancellation measurements
and exclude physical input latency.

With the same installer and an offline profile, Edge opened Downloads
and History, recognized the repeated History request, and stopped on
a simulated interruption during the History flyout in a separate trial.

```powershell
python -B -m benchmarks.browser_navigation_lab --installed --edge-history
python -B -m benchmarks.windows_setup_lab 9a0609c769f4901eb594fc253d28633515a37673310cb9f79cf92849544cf9b8
python -B -m benchmarks.windows_upgrade_lab
```

## Windows development branch - Corner and diagonal control hints

On three isolated WinForms grids, 24 corner requests placed a click-through
ring over the expected control. Six requests with insufficient geometry
or a missing reference correctly produced no match. Each grid had four
buttons with the same name and a checkbox sharing that name. The lab
compared the actual ring center with the fixture coordinates within
two pixels and recorded zero activations. These 30 cases have no
competitor scores.

The unchanged 72-question set also passed, including all 15 refusals.
Median Windows lookup time was 102.355 ms and p95 was 160.183 ms,
before drawing and verification. The [archived Freefall matcher](grounding-evidence.json)
scored 50/72 on equivalent GTK layouts, including 5/18 relative queries
versus 18/18 here. This compares a known development set across providers.
Neither competitor application was run, and these timings cannot establish
an end-to-end latency advantage.

Run from a Windows lab branch with
`python -B -m benchmarks.editor_navigation_lab grid/corners grid/grounding`.
The first result summarizes the extra queries. The second contains the
original rows for `benchmarks.windows_grounding.summarize`.

## Windows development branch - Contextual view selection

Run `python -B -m benchmarks.editor_navigation_lab launch/follow-ai launch/code`.
On a private Windows desktop a fresh VS Code profile opened Search.
For "Now show me the files changed with Git", Preview listed Explorer,
Search and Source Control without calling a model. Automatic navigation
was enabled but did not authorize the AI step. After the button was
invoked, local `qwen3.5:4b` selected Source Control. A separate UIA reader
verified that view in the original window. No second app started.
The lab then disabled AI, went back to Search, and repeated the description
with "then open Output". Preview showed the two views. Reuse opened
Source Control and Output in the same window with model calls blocked.
Forget plan removed the mapping. The first replay test assumed a new
activation even when the simulated foreground was already VS Code.
The lab now returns simulated focus to Ask before each request and
checks each handoff separately. This verifies view selection in an
empty profile. No individual Git files were examined.

The extended follow-up trial passed three Zira speech samples through
the Windows recognizer with twelve full-length routine names in the
grammar. The Git request displayed the candidate views before manual
approval. The repeated request with Output displayed the verified route
without inference. After forgetting that route, "Now show me compiler
warnings" opened Problems automatically with AI still off. The test
used a private desktop and simulated input, with no microphone capture.
Unit checks covered grammar encoding and routing for all 49 new
follow-up phrases. They do not establish recognition accuracy for
different speakers, noise levels or microphones.

The fixed-route trial opened Search and Problems, followed synthetic
speech to Extensions and continued to Source Control and Output with
no model. Both trials used simulated foreground input.

## Windows development branch - Hard Sudoku deductions

Run `python -B -m benchmarks.editor_navigation_lab launch/fresh-msedge launch/fresh-chrome`.
The synthetic voice test used disposable profiles, simulated foreground
input and offline sheets. The private desktop initially exposed no UIA
document in Edge and Chrome also stopped at the page check. The test
launcher now disables backgrounding of occluded puzzle windows. This
flag does not change browser settings or the production launcher.

Edge filled 55 cells on a seeded hard grid. Its plan used 51 singles,
one locked digit, one naked pair and two search-backed moves. The solver
still verifies uniqueness before writing. Chrome filled 51 cells on a
random regular grid. An independent reader checked all clues, rows,
columns and boxes, then checked that undo restored each original board.
Neither trial used a model. These results cover the offline sheet only.

## Chrome menu motion at execution speed

Run `python -B -m benchmarks.editor_navigation_lab launch/chrome-trace`
on a Windows lab branch. This uses the same disposable Chrome desktop and
synthesized voice request as the recording below. The trace starts after
the browser has settled. It omits the recording pauses, collects only
target and painted coordinates with helper timestamps, and writes
`motion.txt` in the private run folder after verifying the new window.
Each row has milliseconds, event (0 target, 1 moving, 2 arrived, 3 verified,
4 expansion started, 5 expansion returned),
x and y. The test requires the final rendered tip to match the last UIA
target before verification. It does not require every intermediate caption.

Before the change, verification ended 40 ms after the final target update
while the tip was still near the toolbar. With adaptive redirects, two
runs posted the last target 24 and 19 ms after More tools. The renderer
reached it in 16 and 17 ms, respectively, before verification at 37 and
36 ms. These intervals start at the final post. They exclude speech,
startup and opening the first menu. They measure layered window updates
on an inactive desktop and cannot establish physical display timing.

## Windows Chrome cursor recording

On the Windows development branch, the pointer places labels beside
controls at least four times as wide as they are tall, toward the side
with more monitor space. The renderer falls back to its usual placement
when space is tight. This uses the target rectangle, so it cannot detect
every neighboring popup. In the isolated Chrome replay, both More tools
and Task manager labels appeared to the left of their menus and the
Task Manager window opened. The offscreen test checks both edges on a
negative-coordinate monitor at 100% and 200% scale.

On a Windows lab branch run `python -B -m benchmarks.editor_navigation_lab launch/chrome-motion`.
This source-only test uses synthesized speech to ask where Task Manager is
in Chrome. The panel first refuses to start the browser without launch
permission. After the test enables startup it opens a blank disposable
profile on an inactive desktop, navigates both menus and checks for the
Task Manager window. The harness simulates foreground changes. It does
not use a microphone or move the physical cursor.

The test compiles a temporary helper bound to the new Chrome process ID
and the private desktop name. It calls PrintWindow on the verified Chrome
windows only. It combines one snapshot per stage with the cursor frames
sent to the layered window. The GIF uses 60 ms per cursor frame, a
one-second hold at each menu and two seconds for the final result.
The extra pauses and recording overhead make it unsuitable for measuring
latency. The browser warning about host resolution comes from the lab's
offline profile flags. The installer excludes the recording code.

Find `chrome-motion.gif` and the four full-size `step` PNG files under
`artifacts/runs/` in the printed run folder. Keep captures local. They can
include temporary process IDs and browser environment details.

## Windows 0.162.0 - Installed checks

The [Windows installer](SHA256SUMS-0.162.0.txt) passed a fresh install,
upgrade from 0.29.0, restart, uninstall and reinstall in a disposable
profile. Changing a bundled Python library blocked startup and uninstall.
Settings and an unrelated test note survived reinstallation.

In six stalled menu trials on an isolated desktop the overlay disappeared
2.4 to 7.6 ms after dismissal. The three blocked lookups with polling
enabled cancelled in 10.7 to 25.9 ms. With polling disabled they took
871 to 918 ms. These timings start at the fixture signal and exclude
physical input detection. They do not measure reversal of a prior action.

The 0.161.0 upgrade preserved the recovery copy, saved routine, settings
and test note. The installed overlay matched the reference images for
voice, review, progress, memory and CPU.

With synthetic speech and a disposable VS Code profile, the packaged
assistant waited for approval before using qwen3.5:4b to select Source
Control. It reused that view with AI off, continued to Output and opened
Problems by a fixed command. On local Sudoku sheets it filled and undid
55 cells in Edge (hard) and 51 in Chrome without inference. On a Windows
control grid it located 24 targets, declined six ambiguous requests and
activated zero controls. These tests exclude live microphone recognition,
third-party puzzle sites and competitor applications.

```powershell
python -B -m benchmarks.windows_setup_lab cfe689d0bdb70609265310dfeb73470e1457c1fd1d4a272e8bd87999b499fc05
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed launch/follow-ai launch/fresh-msedge launch/fresh-chrome grid/corners
```

## Windows 0.161.0 - Installed checks

The [Windows installer](SHA256SUMS-0.161.0.txt) passed fresh install,
legacy upgrade, restart, uninstall, reinstall and profile retention in a
temporary account directory. Modifying a private runtime file caused
both startup and uninstall to refuse the modified copy.

In six stalled menu trials the existing overlay disappeared in 5.9 to
7.5 ms after dismissal. For a separate blocked lookup, cancellation
took 7.2 to 19.4 ms with the default interruptible reader. The same
test with polling disabled took 870 to 925 ms. These are timer-driven
fixture measurements on a private desktop. They exclude physical input
detection and do not measure time to undo an already issued action.

Upgrading from 0.160.0 preserved a recovery copy, settings, a saved
routine and an unrelated note. In private profiles the packaged app
opened Extensions in Chrome and VS Code, continued to Source Control
and Output, and navigated Audacity preferences. Following a CPU check,
a synthetic voice request for memory reused the same Task Manager in
Chrome (910 ms) and Edge (527 ms). Both passed interruption on reuse.
These single trials exclude microphone capture and use no language model.

```powershell
python -B -m benchmarks.windows_setup_lab 1c836c90f2ddf342cf454f013690aff645139e5ab149364cef964c791f85d238
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed launch/app launch/code code/layout-tabs launch/sequence-cpu launch/sequence-edge-cpu audacity/audio-read
```

## Windows 0.161.0 - VS Code preference tabs

With `workbench.editor.useModal` set to `off`, the old check could open
Settings but only accepted a dialog as evidence. The new check recognizes
a single visible editor tab strip, a selected active tab and the matching
built-in icon. It does not search document text. Split editor groups and
hidden tabs are outside this check.

On a private desktop the lab opened a disposable file named `Settings`,
requested Settings, Keyboard Shortcuts and Settings again, and repeated
each request immediately. All three transitions reported opened and all
three repeats reported present. An independent observer checked the
settings search or keybindings control each time. Both default dialog
cases also passed. The six tab requests also passed in the installed build. No model was used.

```powershell
python -B -m benchmarks.editor_navigation_lab code/layout-tabs code/codeprefs code/bindings
```

## Windows 0.160.0 - Installed checks

In disposable profiles, the [Windows installer](SHA256SUMS-0.160.0.txt)
passed fresh install, legacy update, restart, modified runtime refusal,
uninstall and reinstall. The initial restart test searched for the former
task progress label. Updating that test to use the new label fixed it
without changing the installer. Updating 0.159.0 retained the saved
routine, configuration, recovery copy and synthetic note. The note and
routine survived uninstall.

The setup window appeared after 2.32 s. Three panel launches took
1.23 to 1.68 s. In the stalled menu fixture, the three polling trials
returned in 8 to 19 ms after interruption. These timings describe the
fixture on one laptop.

On a private desktop with simulated focus and input, a synthesized
voice request opened Audio Settings in a blank Audacity 3.7.6 profile.
It verified 100 ms and 44,100 Hz for both rates. The initial navigation
and read took 2.43 s, the repeat 452 ms and a return from Playback
526 ms. These measurements exclude speech recognition. No model was
called. The microphone was not used.

The original installer candidate opened Chrome Task Manager but the
observer recorded only two vertical overlay positions in three runs.
Sampling separately from the Tk event loop alone did not resolve this.
The revised renderer draws the first pointer before its caption and
checks for a new target after 10 ms. With the rebuilt installer the
observer saw four vertical positions each in Chrome and Edge, then
verified cleanup. Ten Chrome and five Edge operations passed. Layer
bounds can change as captions appear, so these counts cannot establish
frame rate or cursor travel distance.

One Chrome trial during concurrent browser tests opened Task Manager
but could not verify CPU readings. It withheld the answer. After the
other browser trials closed, both browsers passed the CPU, memory and
combined questions with synthetic speech. Reusing an open Task Manager
took 670 ms in Edge and 701 ms in Chrome for the combined request,
excluding recognition. Both withheld readings under simulated interruption.
These individual runs do not establish the cause of the initial failure.

## Windows development build after 0.158.0

A synthetic preferences window offered both an Audio category with a
Playback tab and a dedicated Playback category. Only the dedicated page
contained both Playback offset and Playback volume. The first source run
with the old route selected four times and took 12.879 seconds.
Prioritizing the section named in both controls took one selection and
5.290 seconds. A repeat took 5.229 seconds. When the dedicated page
contained just one control, the helper continued to Audio and verified
both on its Playback tab in 10.254 seconds. Repeating either request
on the matching page made no further selections. No trial changed a
value or used a model. These
timings include source helper preparation on an inactive desktop.

The original nested-menu case without a dedicated page still took
13.158 seconds from source. The first and second selections became
visible roughly 2.1 seconds after each authorization request. Batching
UI Automation metadata and trying a separate focus-disabled COM client
did not resolve the delay. Neither experiment shipped. This is not a
general menu latency improvement or a comparison with another product.

The lab records elapsed milliseconds when the fixture first reports each
selection count. These samples can miss transitions between polls. The
stop case prevented the second selection, a stale tab was rejected and
a duplicate control caused a return to the starting category.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-pair-direct tree/sidebar-routing-control-pair-partial
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-sidebar-routing-control-pair tree/sidebar-routing-control-pair-stop tree/sidebar-routing-control-pair-duplicate tree/sidebar-routing-stale
```

## Windows 0.158.0 installed preview

One installed synthetic sidebar trial took 6.740 seconds to reach the
target and 1.098 seconds to confirm it again. The nested menu variant
took 11.530 seconds to reach the target and 1.099 seconds to confirm it
again. Both avoided decoy actions and made zero model calls. These are
single panel timings for different operations, not average inference
times. The first navigation remains slow.

The [installer checksum](SHA256SUMS-0.158.0.txt) identifies the tested build.
The upgrade trial verified recovery from 0.157.0, preferences, saved routines,
restart and retention of a synthetic note after uninstall. A separate setup
trial rejected a modified private runtime.

On private Windows desktops, the installed App guide preview left both apps
closed. Open reached Chrome Download history and VS Code Source Control
without inference. Unit tests checked dispatch for all 189 entries. Only
these two Tools buttons were exercised end to end. A file workflow tested
one local qwen3.5:4b call with a simulated Explorer handoff.

The browser navigation trial verified eight Chrome results and five Edge
results, including repeat requests. The observer sampled five vertical
pointer positions in Chrome and six in Edge. Both Edge flyout interruption
trials kept the original page open. A separate two-app stop trial ended
the pointer and prevented the second launch. Input timing and foreground
changes were simulated. These observations do not measure frame rate,
physical input latency or competitor performance.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-guide launch/sequence-files launch/sequence-file-ai launch/sequence-review launch/sequence-stop
python -B -m benchmarks.browser_navigation_lab --installed
python -B -m benchmarks.browser_navigation_lab --installed --edge-favorites
python -B -m benchmarks.browser_navigation_lab --installed --edge-downloads
```

## Windows development build · Edge Favorites and Downloads

The development build now uses the flyout header for both full pages.
Two offline Edge trials verified Favorites followed by Downloads,
then Downloads followed by download settings. Both used disposable
profiles and no model calls. The first profile included a synthetic
favorite named Favorites. The test also requested Downloads again
and verified that the page was already open.

Each sequence had a separate interruption trial. The test changed
the simulated input tick during the first flyout and checked that
the original page stayed open. The observer sampled Edge's active
window on a private desktop. Physical input remains unmeasured.

```powershell
python -B -m benchmarks.browser_navigation_lab --edge-favorites
python -B -m benchmarks.browser_navigation_lab --edge-downloads
```

## Windows development branch · Edge History

On a private Windows desktop, offline Edge opened Downloads and then
History in a disposable profile. The helper verified both internal
addresses and recognized History on a repeat request. The sequence
used no model calls. A separate simulated input change during the
History flyout stopped navigation on the original fixture page.
This does not measure physical interruption latency.

```powershell
python -B -m benchmarks.browser_navigation_lab --edge-history
```

## Earlier Windows development build · Edge Downloads

An offline Edge trial used a disposable profile on a private desktop.
The fixture included page buttons named Downloads, More options and
Open downloads page. The agent opened the native flyout, verified the
internal Downloads page and continued to download settings without
a model. A second run changed the simulated input timestamp as focus
left the browser and the request stopped on the original fixture page.

The observer used the Edge UI thread's active window during the flyout.
These tests do not exercise physical input on a foreground desktop.

```powershell
python -B -m benchmarks.browser_navigation_lab --edge-downloads
```

## Windows development build · Cursor startup

The offscreen Windows test posts two targets in quick succession.
Slow, standard and fast modes must start near the first point, draw
an intermediate frame and reach the second point. Instant mode must
skip intermediate frames. Cancellation must remove the layer.

In a separate private desktop run, the browser observer sampled three
distinct vertical overlay positions in Chrome and five in Edge on the
Task Manager request. All 13 navigation checks passed. A VS Code to
Chrome sequence used one overlay window with 17 and 18 sampled
positions. A cancellation trial stopped the pointer before the second
app launched. These counts depend on scheduling and caption size.
They cannot establish frame rate or rule out occasional missed frames.

```powershell
python -B -m benchmarks.ink_lab
python -B -m benchmarks.browser_navigation_lab
python -B -m benchmarks.editor_navigation_lab launch/sequence-review launch/sequence-stop
```

## Windows development build · Slow settings trees

On a private Windows desktop, a WPF fixture kept a Loading item visible
for 1.45 seconds. Discovery expanded only Preferences and its Display
child before selecting Units. The explicit path also succeeded. A
synthesized speech request about switching from inches to millimeters
used one local model call. With AI off, replay verified the existing
selection and later found Measurement units in a different branch.

In the stalled fixture, discovery stopped after two expansions with no
saved replay. On a follow-up explicit path, simulated input interrupted
the wait. One run took 55 ms from the simulated input to panel completion.
This measures the fixture and excludes physical input device latency.
No decoy controls were activated.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/stalled tree/discover tree/navigation tree/intent
```

## Windows development build · Replay a tab comparison

On a private Windows desktop, a synthesized voice request opened Source
Control and Problems in VS Code and compared visible Chrome tab memory.
**Replay apps** previewed the same metric. Running it reused both apps,
checked the already visible editor views and measured memory again.
The two runs made zero model calls. Both pointer processes exited and
left no overlay. The test used temporary profiles, synthetic tabs and
simulated focus. Run `launch/sequence-review` and `launch/sequence-stop`
from source using the command above.

## Windows development build · Local planning with file selection

A single local Qwen 3.5 4B call chose Chrome download settings and
VS Code Source Control on a private desktop. The test checked both
windows and asserted that only the two app descriptions reached the
view chooser. The selected synthetic PDF went through a simulated
Explorer handoff. The test used disposable profiles and simulated focus.
It did not exercise the interactive Explorer shell.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-file-ai
```

## Windows 0.157.0 · Installer and interruption

The [Windows x64 installer](SHA256SUMS-0.157.0.txt) upgraded a temporary
0.156.0 profile. Preferences and a saved routine survived the update.
The installed renderer reproduced the [CPU](task-cpu.png) and
[memory](task-memory.png) examples byte for byte. Uninstall preserved
the recovery build, settings, routine and a synthetic personal note.

A separate installation trial rejected a modified Python runtime.
Three simulated UI Automation stalls took 6.4 to 28.5 ms to cancel
with polling enabled and 850 to 915 ms with polling disabled. With
polling enabled, the overlay cleared in 6.1 to 7.0 ms. These private
desktop tests exclude physical input latency.

The installed Chrome and Edge Task Manager requests verified a CPU
reading and reused the window. Chrome stopped on a simulated input change.
A VS Code to Chrome sequence used one pointer window and no model.
In the first browser menu trial the observer sampled only two distinct
vertical overlay positions before cleanup. The test requires three.
An unchanged rerun passed eight Chrome and five Edge checks. The
observer measures window positions, not frame rate.

On the offline practice sheet, the installed app filled 51 cells in
1.445 seconds in Chrome and 1.402 seconds in Edge. The timer starts
at dispatch of a recognized voice command and ends when the panel
finishes. Both browsers left the board unchanged for a hint, stopped
after eight entries on cancellation and restored the original board.
These are single runs of the deterministic solver on private desktops.

The packaged sidebar and menu fixtures took 6.75 and 11.26 seconds
on first use, then 1.07 and 1.10 seconds on repeat. Neither selected
a decoy. First use remains slow on the inactive desktop. Separate
Qwen 3.5 4B trials verified four VS Code requests and ten Chrome
site permission page requests, including repeat destinations.

## Windows development build - Repeat tab comparisons

With a native Task Manager already open, the agent classifies both windows,
then focuses and reads the classified Task Manager under one input guard.
It skips the separate navigation helper. Each table scan fetches structural
UI Automation properties in batches and reads selected names only after
checking process, control type and password flags.

| Running browser | Memory before | Memory after | CPU and memory before | CPU and memory after |
| --- | ---: | ---: | ---: | ---: |
| Chrome | 3,797 ms | 2,747 ms | 3,913 ms | 2,576 ms |
| Edge | 3,811 ms | 2,694 ms | 3,818 ms | 2,661 ms |

One observation per cell on private Windows desktops, using the source
build at 9752496 with the timing hooks and the revised implementation.
The lab times the memory button invocation or delivery of an already
transcribed combined request until the panel finishes. It excludes speech
recognition and browser startup. Each run used a fresh offline profile
and simulated foreground changes. These numbers do not measure a typical
installed launch or establish an advantage over another product.

A second run measured 2,689 and 2,648 ms in Chrome and 2,509 and
2,699 ms in Edge respectively. A subsequent request in each browser
simulated physical input just after the read helper started. Each test
observed one pair check and one read, no menu dispatch and no displayed
reading. The separate Chrome stop at initial focus transfer also passed.

To reproduce the current path, use the CPU fixture command below.

## Windows 0.157.0 · Tab CPU comparison

The Chrome and Edge fixtures each opened a disposable offline profile
with a synthetic busy tab and an idle tab. A bounded script ran short
bursts for up to 18 seconds. Synthetic Windows speech requested a CPU
comparison. Both runs verified the Task Manager view with zero model
calls. A separate UI Automation read matched the reported process ID
to the busy tab. These trials use simulated foreground and input on
private desktops. The result is a snapshot of the visible rows.

The original fixture held focus on the browser. Simulating a transfer
to the actual Task Manager window reproduced a missed CPU reading in
Chrome. With the fix, both browsers completed the CPU comparison and
reused the same Task Manager for a memory question. In a separate
Chrome trial the simulated last-input timestamp changed at the transfer.
The request stopped before the measurement helper ran. Live foreground
behavior on an active desktop remains unmeasured.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-cpu launch/sequence-edge-cpu launch/sequence-cpu-stop
```

## Windows 0.157.0 · Settings navigation

A temporary trace inside the WPF menu fixture run timed the Windows UI
Automation calls in the helper. Expansion took 2.32 seconds, invocation
2.08 seconds and the two selection calls 2.02 and 2.01 seconds. Two
fresh layout reads immediately before selection took 71 and 84 ms.
Disabling automatic focus on a separate client and omitting the intermediate
pointer in separate trials did not materially reduce those delays.

The source build with the animated settings pointer took 7.65 seconds
from a sidebar and 12.90 seconds from a menu on the first request.
These times include helper preparation. The lab observed 10 and 17
distinct vertical positions of passive layers respectively, including
the final rings. The menu stall fixture returned 30 ms after simulated
input. The duplicate-control fixture returned to its starting category.
These observations use an inactive Windows desktop. They do not measure
foreground performance or establish a speedup over 0.156.0.

To reproduce, run the following on a Windows lab branch. The helper
trace reports elapsed milliseconds from the panel command at each
protocol boundary. It excludes control names and values.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-pair tree/menu-uia-sidebar-routing-control-pair tree/menu-uia-busy tree/sidebar-routing-control-pair-stop tree/sidebar-routing-control-pair-duplicate
```

## Windows 0.156.0 · Installer and interruption

The [Windows x64 installer](SHA256SUMS-0.156.0.txt) upgraded a disposable
0.155.0 profile, retained preferences and a saved routine, and left a
recovery copy. The installed renderer reproduced the [memory answer
cards](task-memory.png) byte for byte. Uninstall preserved the test note,
settings, routine and recovery copy.

In a separate legacy upgrade from 0.29.0, the panel became visible in
1.19 and 1.06 seconds after update and 1.19 seconds after reinstall.
During three simulated UI Automation stalls, software cancellation of
an interruptible menu lookup took 8.0 to 15.0 ms. The overlay disappeared
in 6.3 to 8.9 ms. With polling disabled for comparison, cancellation took
847 to 934 ms. These measurements exclude physical input latency.

Two synthetic settings fixtures took 6.78 and 11.60 seconds on the
first request, then 1.06 and 1.05 seconds on the repeat. Neither used
a model or acted on the decoy controls. These are panel timings in
private Windows desktops, including setup for the first request.
The separate local Qwen 3.5 4B trials verified four VS Code destinations
and ten Chrome permission-page destinations. The browser trials used
disposable profiles and a simulated input clock.

## Windows source build · Private CUDA recovery

During 0.155.0 testing, Ollama once reported zero GPU bytes on both
eligible router candidates. A later run admitted Qwen 3.5 4B on the GPU.
The cause of the initial CPU-only load is unknown. In development,
a retry with the same CUDA 13 runtime also returned zero GPU bytes
once. A separate trace showed CPU-only discovery on one CUDA 13
start and full GPU residency on the following CUDA 12 start. These
observations do not establish that one runtime is generally faster
or more reliable.

The [recovery lab](../benchmarks/windows_router_recovery.py) explicitly
requested CPU execution only for the initial synthetic probe. It checked
that the first private server had no models loaded and exited before the
replacement started. The final test used CUDA 13 first and automatically
selected CUDA 12 on recovery. It admitted the same Qwen 3.5 4B
candidate at 2,048 tokens, with all 3,071,289,588 resident bytes on the
GPU. The first cold probe took 3.79 seconds and eviction took 188 ms.
The second cold probe took 3.29 seconds. These measurements exclude
server startup. The warm JSON probe took 130.8 ms.
Only one post-admission request ran. Both servers reported an empty
model list before shutdown. No desktop action was requested.

A separate VS Code run using normal discovery admitted the first
candidate without recovery. The cold probe took 4.25 seconds and the
warm probe took 137.5 ms. Source Control and Problems opened in order
and both verified again on replay without another model decision.

To reproduce on the Windows lab branch, leave port 11434 unused, close
other GPU workloads and run `python -B -m benchmarks.windows_router_recovery`.
The lab requires an installed candidate and compatible CUDA runtime.
It skips downloads and refuses to use an existing Ollama service.

## Windows 0.155.0 · Control selection

The [installer](SHA256SUMS-0.155.0.txt) answered the same
[72 questions](../benchmarks/grounding_lab.py) used in the earlier
[Freefall matcher comparison](grounding-evidence.json). The Windows
lab creates three nine-control WinForms grids on a private desktop.
Names, roles and row positions repeat across questions. Four buttons
in each grid have the same name and a checkbox shares that name.
For each match, the lab checked the center of the visible, click-through
ring against the fixture’s independently reported screen coordinates.
It observed 57 correct rings, 15 correct refusals and zero activations.

| Type | Questions | Windows 0.155.0 correct | Archived Freefall matcher correct |
| --- | ---: | ---: | ---: |
| Exact name and role | 15 | 15 | 15 |
| Ordinal | 15 | 15 | 15 |
| Relative position | 18 | 18 | 5 |
| Partial label | 9 | 9 | 9 |
| Refusal | 15 | 15 | 6 |
| **All** | **72** | **72** | **50** |

[Windows observations](windows-grounding-0.155.0.json) include one
lookup per question. Median lookup took 124.5 ms and the 95th percentile
was 215.2 ms. Timing starts before parsing and ends when the control
lookup returns. It excludes startup, drawing and verification. The
lab used Instant motion and no model.

The comparator is the previously recorded Freefall matching function
on equivalent GTK layouts. It used a different accessibility provider.
This is a development set with known answers. Neither competitor app
ran in this Windows test. These results support a narrow comparison
of selection accuracy only.

Rescore the saved data with `python -B -m benchmarks.windows_grounding`.
To repeat the Windows trial from this release’s lab checkout, place
the matching installer in `artifacts/distributions` and run
`python -B -m benchmarks.editor_navigation_lab --installed grid/grounding`.

## Windows 0.159.0 - Installed Windows checks

Tested the x64 [setup executable](SHA256SUMS-0.159.0.txt) in disposable
profiles. Upgrade from 0.158.0 preserved the prior build, saved routine,
preferences and synthetic note. The note and routine survived uninstall.
The setup window appeared in 2.43 s and three panel launches took
1.19 to 1.28 s. These are observations on this laptop.

On private Windows desktops with simulated foreground and input boundaries,
the installed Chrome and Edge Task Manager trials observed four and five
distinct vertical overlay positions respectively and checked cleanup.
These counts depend on sampling. An earlier Chrome source trial saw only
two positions and failed the three-position check. A repeat observed three.
They are not frame rates. Chrome History opened once and a second request
recognized the existing destination. The interruption trial kept the
original page. A synthesized voice request checked Camera Ask and Microphone
Block in a disposable profile. Reversing the order returned the same result.
The device trial made zero model calls. It did not test a physical microphone.

In the installed stalled-menu fixture, three interruptible trials returned
in 16 to 27 ms. Three control runs with polling deliberately disabled took
836 to 912 ms. These timings cover a simulated stall, not every application.

## Windows 0.159.0 - Menu captions

The Windows lab branch adds a blue ring at the pointer tip on arrival.
It marks focus, not a successful click. The renderer fades the ring over
160 ms at standard speed, skips it in Instant mode and for tall redraw
regions, and accepts a new waypoint during the fade. The offscreen test
samples the ring at three phases and checks that redraws do not signal
another arrival.

The [menu preview](menu-motion.gif) and [redirect preview](menu-redirect.gif)
use synthetic targets. On the Windows development branch, nearby labels
begin fading in on the first moving tick. The offscreen test covers a
180-unit horizontal submenu move at 100%, 150% and 200% scaling. It checks
that the caption reaches full opacity by halfway through that move. Run `python -B -m benchmarks.ink_lab --motion` on a Windows
lab branch to render these scenarios. The offscreen check compares pixels in the label
region before and after landing. It also checks that a distant or newly
redirected pointer starts with no destination label. These checks do not
measure how long a live menu remains visible or whether a user could read it.

## Windows 0.155.0 · Menu pointer

The original slowed illustration drew synthetic menu items
with the same pointer, curve and captions as the native navigator.
It holds each destination for 1.1 seconds. The live navigator
starts at the first target, caps standard movement at 130 ms per
transition and drops superseded targets. A new request or a monitor
change starts directly at the new position. In a multi-view request,
browser and editor navigators can send target rectangles, scale and
built-in captions to one click-through window. Each navigator still
owns its own input checks. The renderer cannot send commands back.

On isolated Windows desktops with disposable profiles, the Chrome
and Edge Task Manager tests observed the native helper's click-through
layer at three or more vertical positions and verified it closed.
These observations verify movement and cleanup. They do not measure
frame rate. Offscreen tests checked hit testing, direction changes
during motion, Instant mode and cancellation. The review sequence
observed one shared overlay window across two VS Code views and
Chrome's Task Manager menu, with multiple positions in both apps.
The test verified that the renderer exited without leaving a window.
A stop after Chrome opened Downloads closed the overlay and prevented
VS Code from starting. The lab simulated input timestamps and focus changes.

The packaged review run observed one window and 14 distinct vertical
positions during VS Code navigation and 18 during Chrome navigation.
The stop test also passed with the packaged build. In a separate browser
suite Chrome initially failed to verify Extensions. The agent stopped.
The full fresh-profile rerun passed in Chrome and Edge. The original
cause is unresolved.

The installer upgraded 0.154.0, kept settings and a saved routine,
and retained a recovery copy. Uninstall preserved the test note.
The installed panel became visible in 1.26 and 1.14 seconds after
upgrade and 1.12 seconds after reinstall. In three simulated UI
Automation stalls, the interruptible menu lookup stopped in
7.8–30.1 ms. The same test with interruption polling disabled took
844–926 ms. This measures a software stop during a stalled lookup.
Physical stop latency is unmeasured.

```powershell
python -B -m benchmarks.ink_lab --motion
python -B -m benchmarks.browser_navigation_lab
python -B -m benchmarks.editor_navigation_lab launch/sequence-review launch/sequence-edge-memory launch/sequence-stop launch/sequence
```

## Windows 0.154.0

The [Windows installer](SHA256SUMS-0.154.0.txt) upgraded private
0.153.0 and legacy 0.29.0 test installations. The latest upgrade
retained a saved routine, preferences and a recovery copy. Uninstall
preserved the test note. The launcher refused to start after a test
modified the private Python runtime.

On this machine the panel became visible in 1.18 and 1.04 seconds after
upgrade and 1.16 seconds after reinstall. The first setup window took
2.24 seconds. Installation itself took about 31 seconds. During three
simulated UI Automation stalls the interruptible menu reader cancelled
in 20–27 ms. With interruption polling disabled for comparison, the
same fixture took 848–920 ms. These timings cover the menu reader alone.

### Tab memory

On private Windows desktops, the installed Chrome and Edge high-memory speech
scenarios opened Browser Task Manager with two extra offline sample tabs.
Both produced a comparison with a memory value and process ID. Neither
sample title appeared in the panel result or run events. The combined
VS Code and Chrome speech scenario also completed. These checks used
synthetic voice input and no language model. Ranking and ties were
tested separately with fixed numeric inputs.

Run the three packaged workflows with the matching installer in
`artifacts/distributions` on the Windows lab branch.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-memory launch/sequence-edge-memory launch/sequence-review
```

## Windows source build · Inspection workflows

Windows speech recognition transcribed six synthetic requests. Each
used a fresh private desktop and disposable offline application profiles.
The preview opened no apps. After both permissions were enabled, the
agent verified the following destinations without a model call and
produced a replay command.

| Scenario | Observed navigation |
| --- | --- |
| Prepare for review and check tab RAM usage | VS Code Source Control → Problems → Chrome Task Manager |
| Investigate a failed build | VS Code Output → Problems |
| Troubleshoot extensions | VS Code Extensions → Output |
| Troubleshoot missing downloads | Chrome Downloads → Download settings |
| Investigate high memory usage in Chrome | Performance → Browser Task Manager |
| Investigate high memory usage in Edge | System and performance → Browser Task Manager |

The lab used real applications with simulated foreground transfer and
input timing. It checked navigation and the final windows, not whether a
real build failed or a particular tab consumed excess memory.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/sequence-review launch/sequence-build launch/sequence-extensions launch/sequence-downloads launch/sequence-memory launch/sequence-edge-memory
```

## Windows 0.153.0

The [installer](SHA256SUMS-0.153.0.txt) upgraded a disposable 0.152.0
profile. It kept preferences, a saved routine and a recovery copy.
The test switched off both cursor badges, saved settings, restarted
and verified both switches. Uninstall preserved the synthetic note
and routine. The packaged renderer produced the exact two PNGs linked
below on the test machine.

### Multi-app progress

The offscreen Windows test drew [four states](task-progress.png), verified
click-through hit testing and checked that each layer closed when its
input guard was revoked. Placement checks covered monitor corners at
100%, 125%, 150%, 175% and 200% scaling. Tests with a delayed renderer
verified that pending updates were replaced by the latest result.
Separate sequence tests distinguished verified and unconfirmed Explorer
handoffs. The private Chrome stop test confirmed that the second app
did not start. These checks do not measure live input-to-display latency.

### Cursor prompt for folder replies

The native Windows renderer produced the [three microphone states](voice-prompts.png)
on a synthetic background. The offscreen test checked normal and folder
prompt placement at 100%, 125%, 150%, 175% and 200% scale, including the
corners. Both live test layers followed simulated movement, passed hit
tests through, kept keyboard focus elsewhere and closed when stopped.
The speech fixture checked that the second turn requested the folder
prompt. Live microphone and physical multi-monitor behavior were not tested.

### Spoken folder reply

On a private desktop, the test fed synthetic speech into the Windows
recognizer in place of microphone input. With the extra listening window
enabled, “Find my latest FL Studio project” and “in Documents” produced
one selection of the correct synthetic FLP. The Explorer launch was
intercepted. The next request used the default setting and stopped at
the folder buttons after one recording, without looking up a directory.
The run used no model. It did not test live microphone quality.

### Folder choice and project formats

In a private Windows desktop run, the speech recognizer transcribed ten
synthetic Explorer commands. With hands-free permissions on, an incomplete
PDF request showed nine folders. Enter and **Choose folder** caused no
folder lookup. A stale click after an edit was ignored. Choosing Documents
for an FL Studio request and speaking the complete request both selected
the expected FLP despite a newer ALS file. A separate spoken Chrome test
still reached Downloads. The tests intercepted Explorer launches, used
temporary files and made no model calls.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed explorer/navigation launch/sequence-files launch/sequence-stop
```

## Windows 0.152.0

The [installer](SHA256SUMS-0.152.0.txt) upgraded a temporary Windows
0.151.0 profile. Preferences and a saved routine survived the update.
The test restarted the app, checked a changed setting and uninstalled it.
The synthetic note, saved routine and recovery copy remained available.

Both navigation tests below ran from the installed Windows package.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-files explorer/navigation
```

### Chrome history to File Explorer

On a private Windows desktop, Windows speech recognition transcribed
synthetic speech requesting Chrome Downloads followed by the newest PDF
in Downloads. Offline Chrome reached its history page. The test intercepted
the Explorer handoff and checked the selection against synthetic files.
It also verified that a missing file blocked startup, a change in the
newest file blocked selection, and stopping after Chrome prevented dispatch.
The test did not exercise a live Explorer window or measure latency.

### Explorer filename searches

In a private Windows desktop test, seven synthesized commands produced
the expected folder or selection request, including Screenshots and Camera
Roll. A quoted invoice search ignored a newer unrelated PDF. Without an
order the panel waited for a choice. **Largest** kept the filter and
selected the correct candidate. Editing the request invalidated the choice.

The native helper prepared the numbered screenshot and stopped on a
closed pipe. The panel test intercepted the final Explorer call, so it
verifies the requested selection without opening a real Explorer window.
No model ran. Fixture metadata stayed unchanged apart from the deliberate
ranking change. The audit check found no test paths, filenames or invoice
filter in the run log or critic packet.

## Windows 0.151.0

The [Windows installer](SHA256SUMS-0.151.0.txt) upgraded a disposable
0.150.0 profile and retained settings, a saved routine, a synthetic note
and a recovery copy. The Settings test intercepted the Releases button
and checked its GitHub destination. After a separate legacy upgrade,
the panel appeared in 1.23 s and 1.11 s.

### Start menu

The packaged setup code ran on a private Windows desktop with inert
fixture files and a substitute Programs directory. Opting out created no
shortcut. Opting in on update created a link that Windows read back with
the expected executable, working directory, no arguments and no hotkey.
Cancelling uninstall kept the link. Confirming moved it to recovery.
The test did not change the user's Start menu or measure search indexing.

### Voice interruption

On an isolated Windows desktop, Enter armed the wake phrase and Space
started a single request. The test supplied synthetic speech to the
Windows recognizer and simulated the wake signal and input timestamps.
With automatic navigation enabled, a change in input while the panel
retained focus left the Sound request in Ask. No launch was attempted.
A fresh request reached the intercepted Sound launch exactly once.
Separate unit tests changed the input timestamp during routing and saved
routine lookup. Both stopped before dispatch. No live microphone or
system Settings window was used.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed setup/shortcut settings/navigation
```

## Windows 0.150.0

The [Windows installer](SHA256SUMS-0.150.0.txt) upgraded a disposable
0.149.0 profile. The tour opened on first launch, stepped through a
simulated request and populated a preview in Ask. Skipping a replay
preserved the pending request. Restart kept the tour closed. The upgrade
retained settings, a routine, a synthetic note and the previous app.

In the legacy upgrade test the panel appeared in 1.26 s and 1.13 s.
Three simulated interruptions during a stalled menu read returned in
7.3–23.2 ms with polling enabled. These exclude hardware input latency.
Source tests in Chrome and Edge used loopback pages. A missing guide
entry waited for explicit review even with automatic site visits on.
Confirmation opened one search and checked the resulting address.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab web/chrome web/msedge
```

## Windows source build · Local Windows Settings questions

In the isolated panel, qwen3.5:4b selected Volume mixer for quieter music
in a single application, Night light for a warmer screen at night, and
Mouse pointer and touch for pointer visibility. Its startup probe reported
3,376 ms loading, 143 ms for the probe and no VRAM spill. Those times
exclude question routing and OS activation.

The test intercepted the final Windows launch and simulated a verified
result. After releasing the model the fourth request reused the last
destination. Disabling AI cleared the hint. Preview made no model calls.
A separate test with six synthesized speech commands reached the expected
handoffs without inference. These tests establish page selection and
authorization only. They do not establish live OS activation.

```powershell
python -B -m benchmarks.editor_navigation_lab settings/intent settings/navigation
```

## Windows source build · Printed Sudoku clues

A mixed-font PNG included four printed threes that the reader could
also interpret as eights. Omitting all four leaves multiple solutions.
Searching both readings together gave one solution. The review panel
highlighted all four clues and preserved the original blanks. A separate
dark-background PNG required no inferred clues.

The isolated Chrome and Edge tests checked that cancellation left the
browser closed, an unresolved question mark blocked submission, and
the approved board matched an independent answer after solving. Undo
restored the exact original clues. These two synthetic boards do not
establish recognition accuracy on arbitrary screenshots or handwriting.

```powershell
python -B -m benchmarks.editor_navigation_lab launch/image-mixed-chrome launch/image-msedge
```

## Windows source build · Interrupting an in-flight menu action

A disposable WPF app paused for 1.5 seconds inside its Tools menu
opening handler. The test changed the simulated last-input timestamp
once the app signaled it was busy. From that observation to the
controller returning an interrupted result took 1,648 ms before the
change and 33 ms and 27 ms in two runs after it. The app finished its handler independently.
No Preferences invocation, selection, replay or model call followed.
These samples come from an inactive desktop. Physical input detection
and repaint time are outside this measurement.

A separate timestamp trace put 2,000–2,016 ms between each UI Automation
action call and the corresponding fixture event. Keeping the overlay on
a separate thread did not remove that delay, so the experiment was removed.
The full nested route still took 14.16 s in a source run.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-busy tree/menu-uia-deep-stop tree/menu-uia-deep
```

## Windows 0.149.0

The [Windows installer](SHA256SUMS-0.149.0.txt) upgraded a temporary
0.148.0 profile and retained the prior app for recovery. Settings, a
saved routine and a synthetic note survived restart and uninstall.
A separate legacy upgrade test refused a locked update and detected
changes to a helper and the private runtime. Reinstallation took 28.02 s
and the panel appeared in 1.17 s. Three simulated interruptions during
a stalled menu read reported cancellation in 6.7–26.0 ms with polling
and 834–970 ms without it. These observations exclude physical input delay.

| Installed task | Observed result |
| --- | --- |
| Ask for Task Manager in Chrome and Edge | Preview left the browser unchanged. With automatic navigation enabled, each browser opened one Task Manager and recognized it on repeat. Extensions, Settings and Privacy also opened. |
| Review Git changes and count pads | The panel waited for **Run plan**. VS Code opened Source Control and KiCad PCB Editor opened Board Statistics with zero model calls. |
| Open VLC Video Effects | The bundled helper refused a portable executable. The isolated test host then exercised the packaged navigation code and verified the selected tab. |
| Find buffer size through Tools → Options → Preferences | First page 14.39 s, repeat 0.60 s, follow-up 3.34 s. Cancellation and a renamed target stopped navigation with zero selections. |

These tests used disposable profiles, inactive desktops, simulated
foreground and input checks, and synthesized speech. The WPF fixture
held its two popups open. Each panel time is one observation.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.windows_setup_lab f297f94d31927ea5b26217c83a110b28b655d14e03fe6ef64f83c4f81da07f58
python -B -m benchmarks.browser_navigation_lab --installed
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-deep tree/menu-uia-deep-stop tree/menu-uia-deep-stale vlc/video-voice launch/sequence-design-voice
```

## Windows source build · Nested WPF menus

The isolated WPF fixture exposes **Tools → Options → Preferences** beside
a Reset Settings command. Ask opened the owned dialog, found the buffer
size page, recognized a repeat request and followed up on audio devices.
One source run took 14.36 s to open the first page, 1.15 s to recognize
the repeated request and 3.25 s for the follow-up. These are single panel
timings on the isolated desktop. The fixture recorded no decoy actions
and the assistant made no model calls.
A duplicate command, a three-step limit, cancellation before invocation
and a command renamed to Save As each stopped the request without a selection.

The inactive desktop cannot capture the mouse. The fixture holds both WPF
popups open during nested navigation. The budget case allows normal collapse.
These runs test UI Automation and the action guard. Physical input and
popup behavior in third-party apps still need separate verification.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-deep tree/menu-uia-deep-duplicate tree/menu-uia-deep-budget tree/menu-uia-deep-stop tree/menu-uia-deep-stale tree/menu-uia
```

## Windows source build · Spoken requests

With 12 synthetic routine names, Ask accepted 2,523 spoken forms in
1,781 entries and 51,786 bytes. The previous catalog used 2,499 entries
and 72,037 bytes under the same conditions. Adjacent forms with and
without “the” share an entry and retain separate recognition indexes.
The bridge in that run accepted at most 2,500 entries, 4,096 expanded phrases and
72 KiB of input. It rejected five malformed or oversized test frames.

Windows David and Zira each produced six correct drafts and one refusal
for a synthetic password question. This tests recognition with supplied
audio, not microphone quality or wake phrase detection. Separate private
desktop runs verified Source Control in a blank VS Code profile and
Synchronization in the blank VLC fixture below, both without inference.
Office questions were checked through recognition and route planning
only. The number of spoken forms includes aliases and saved routine names.

```powershell
python -B -m benchmarks.voice_catalog_lab
python -B -m benchmarks.editor_navigation_lab code/named-scm vlc/delay-voice
```

## Windows source build · VLC Video Effects

With an English VLC 3 player in a disposable portable profile, a synthetic
“Open video effects in VLC” request opened Adjustments and Effects and
selected Video Effects. A second invocation confirmed the tab in place.
Starting from Synchronization switched to Video Effects in the same
window. A stop after pointing at the tab left Audio Effects selected.
An independent MSAA reader checked the selected tab list name.

The local qwen3.5:4b router also chose Track Synchronization for “Help me
inspect audio timing for subtitles in VLC”. The observer verified the
Synchronization tab. These tests used a private desktop, simulated focus
and a blank player with audio and video disabled. The normal native
launcher refused the portable location. A test host then loaded the
same navigation component against only the signed lab copy.

```powershell
python -B -m benchmarks.editor_navigation_lab vlc/video-voice vlc/video-existing vlc/video-stop vlc/sync vlc/workspace
```

## Windows source build · VLC effects pages

The private desktop fixture used a blank portable VLC player, simulated focus
and the production tab navigator in a test host. An independent MSAA reader
checked the selected group and page after each request across all five audio
and six video pages. Switching groups reused one window. Repeating Equalizer
returned `present`. Stopping immediately before Geometry left Video Effects
on Essential with no replay. A synthesized "Open Equalizer in V L C" reached
Equalizer without a model. The production launcher rejected the portable copy.
These checks do not measure live microphone accuracy or physical input latency.

```powershell
python -B -m benchmarks.editor_navigation_lab vlc/nested vlc/audio-tabs vlc/nested-stop vlc/equalizer-voice
```

## Windows source build · Workspace requests across apps

With empty profiles and blank projects, a single local qwen3.5:4b
request selected VS Code Source Control and KiCad PCB Editor Board
Statistics. The panel started both programs after review. Independent
checks found Source Control and the Board Statistics dialog. A separate
run with synthesized Windows speech reached both destinations without
inference. With automatic startup enabled the unscoped spoken request
still waited for **Run plan**.

In a portable blank Audacity project the same model chose Audio Settings
from two candidate pages for a headphone playback request. The panel
opened the page in 11.08 seconds including cold preparation. With the
model released, it opened Playback and returned via the verified route
in 1.08 seconds for the return step. The probe reported no VRAM spill.
These were individual runs on inactive desktops with simulated focus
and input. Office and VLC were checked at the planner level only for
this change.

```powershell
python -B -m benchmarks.editor_navigation_lab audacity/workspace launch/sequence-design-voice launch/sequence-design
```

## Windows 0.148.0

The [checksum-verified installer](SHA256SUMS-0.148.0.txt) upgraded a
temporary 0.147.0 profile, retained the previous app for recovery and
preserved preferences, a routine and a synthetic note through restart
and uninstall. The legacy fixture also verified locked update refusal,
changed helper and runtime detection, removal and reinstall. The fresh
install took 31.22 seconds and the panel appeared in 1.14 seconds after
reinstall. Three stalled-menu trials with polling reported cancellation
in 7.16 to 34.79 ms. These are isolated observations with simulated
input, not end-to-end measurements on a user's desktop.

### Returning to an earlier Windows app

Run `python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-return`
on the Windows lab branch. Synthesized speech using “Visual Studio Code”
prepared a preview with startup disabled. With startup enabled, the panel
requested Chrome, VS Code and the original Chrome window in order, with
two launches. Replay prepared the same request. A typed follow-up opened
Chrome Downloads and VS Code Search and requested the original Chrome
window again. The installed panel saved the route through Routines,
loaded it from disk and ran it with startup disabled and inference
forbidden. Both apps used disposable profiles.

The private desktop simulates foreground and physical input. With normal
backgrounding, Chrome showed the Downloads title but document verification
failed and the sequence stopped. This fixture disables backgrounding of
occluded Chrome windows and mirrors focus requests in the private desktop’s
window order. The application keeps its normal launch flags and document
checks. Actual foreground switching still needs a live desktop check.

### Equivalent setting labels

In a disposable WPF app the cursor found a Sampling frequency (kHz)
slider and an Audio buffer length dropdown from a request for sample
rate and buffer size. It made two selections and displayed two passive
rings. A button and password field with the exact requested names were
ignored. Replays for both settings and either setting individually added
no selections. Simulated input cleared the interrupted pair hint and
kept the two unrelated single-control hints. With another Buffer size
control present the app reported ambiguity and returned to the starting
page. The installed panel took 6.84 seconds on the initial pair and
1.12 seconds on the first replay. Neither fixture recorded a decoy
action or model call. These tests
use inactive Windows desktops with simulated input and focus.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/sidebar-routing-control-pair-aliases tree/sidebar-routing-control-pair-aliases-duplicate
```

## Windows 0.147.0

The [checksum-verified installer](SHA256SUMS-0.147.0.txt) upgraded an
isolated 0.146.0 installation. Recovery, restart, saved routines, settings
and synthetic note retention passed. The legacy upgrade fixture also
verified locked update refusal, changed helper and runtime detection,
uninstall and reinstall. Installation took 29.16 seconds in that fixture.
The panel appeared in 1.18 seconds after reinstall. Three simulated
stalls with polling reported cancellation in 6.53 to 8.16 ms. This
measures the fixture, not end-to-end physical input latency.

The [Windows milestone suite](workflow.md#windows-x64-installer) used
one fresh installation and sequential private desktops. In a WPF fixture,
the cursor navigated to two settings in 7.69 seconds and replayed in
1.19 seconds. The observer detected simultaneous click-through rings.
A simulated interruption removed both and cleared the route. From a
menu, the same task took 11.58 seconds after speech recognition and
1.15 seconds on replay. These are single observations with simulated
focus and input, not a controlled comparison with another product.

In VS Code, qwen3.5:4b selected Source Control then Problems. Both
destinations were verified again with model calls forbidden. The Chrome
fixture recognized eight synthetic voice requests across two grammars.
Four connected-window drafts, five local AI descriptions and one
inference-free replay reached the expected permission pages. The
model trials ran sequentially with downloads disabled.

## Chrome content questions in the Windows source build

Run `python -B -m benchmarks.browser_settings_lab --content --ai` on a
Windows lab branch. In a disposable offline Chrome profile, the English
Windows recognizer accepted six synthesized questions about JavaScript,
images and pop-ups. The fixture checks the explicit Chrome and selected
window grammars. It sends only the three selected-window drafts to the
browser. Each opened its matching page and a repeated direct command
verified the existing destination. These steps ran with inference disabled.

Three unfamiliar typed descriptions then reached the same destinations
using qwen3.5:4b with model downloads disabled. The test checks navigation
and leaves site lists unread. It uses synthetic audio and simulated input
timing on a private desktop. It does not measure microphone accuracy.

## Site permission questions in the Windows source build

On an inactive desktop in an offline Chrome profile, four direct questions
opened Camera, Microphone, Location and Notifications with inference
disabled. Five unfamiliar descriptions went through the qwen3.5:4b
router and reached the four categories and the Site settings overview.
Repeating the webcam request with model calls forbidden reopened Camera.
The lab rejected a compound access-grant request. The checks verify page
identity, not the contents of any site list. Input and focus were simulated.

Run `python -B -m benchmarks.browser_settings_lab --permissions` on a
Windows lab branch with an installed local model. Separately, eight
synthetic Zira recordings resolved to the four fixed destinations with
both the named and connected Chrome speech grammars.

## Picked-window planning and replay in the Windows source build

On an isolated desktop with a disposable VS Code profile, the panel
accepted a description of pending edits followed by unresolved compiler
warnings without an app name. Preview left the model unloaded. With
qwen3.5:4b the app verified Source Control and Problems in order.
The same request reached both views a second time with model calls
configured to fail the test. A separate observer confirmed the final
Problems view after both runs. Turning off local AI cleared the route.
Focus and physical input were simulated.

Run this fixture with `python -B -m benchmarks.editor_navigation_lab code/picked-ai`
on a Windows lab branch with an installed local router model.

## Chrome permission pages in the Windows source build

In wide and compact disposable Chrome windows, a page imitating the
Settings title and navigation was open initially. The agent opened
Camera through the native Settings menu, recognized a repeat request,
returned to Site settings and opened Microphone, Location and
Notifications. Destination checks compared the internal document
address and title. The two trials also rejected a stale first step and
stopped a two-step request on simulated input. Focus and input checks
were simulated on inactive desktops. No model was loaded.

Separately, five offline Zira recordings of "Where can I manage
[category] permissions in Chrome" resolved to the expected routes in
the Windows recognizer. These were synthetic speech tests, with no
measurement of microphone or wake-word reliability.

## Windows 0.146.0

The [checksum-verified installer](SHA256SUMS-0.146.0.txt) upgraded an
isolated 0.145.0 profile. Preferences and saved routines survived the
update and restart. The previous build was recoverable. The test also
checked uninstall and retention of a user-created test note.

The separate installer lab upgraded the legacy 0.29.0 profile, refused
a locked update and detected altered helper and runtime files. It
reinstalled with private Python and opened the panel in 1.18 seconds
on that run. In three simulated stalls, polling detected cancellation
in 7 to 21 ms versus 843 to 914 ms without polling. This exercise
does not measure physical input latency across every application.

The installed app read a synthetic printed board in light and dark
variants. The lab substituted the file selection and checked that an
invalid entry and Cancel prevented launch. After approval it verified
all 81 cells in private Chrome and Edge profiles and confirmed that
Undo restored the clues. These two examples use the same puzzle and
font. They do not measure accuracy on arbitrary screenshots.

In a WPF fixture the installed app found both requested controls in
7.87 seconds and displayed two verified positions on replay in 1.74
seconds. Starting from the menu after synthesized speech recognition
took 12.15 seconds and replay took 1.69 seconds. Neither path called a
model or selected a decoy. A simulated interruption after one selection
prevented the second. These individual trials used inactive Windows
desktops and simulated focus. They do not establish live cursor speed.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.editor_navigation_lab --installed launch/image-chrome launch/image-msedge
python -B -m benchmarks.editor_navigation_lab --installed tree/sidebar-routing-control-pair tree/menu-uia-sidebar-routing-control-pair tree/sidebar-routing-control-pair-stop
```

## Two settings on the same page from source

A disposable WPF settings dialog initially showed only Playback volume.
The cursor selected Audio and Playback, verified Playback offset and
Playback volume together and left the settings unchanged. The first
request took 8.00 seconds. Replay took 2.43 seconds without another
selection. A separate observer saw two passive overlay positions on
replay and no layer left behind. From the application's main window,
a synthesized voice command opened Preferences and found the same
pair in 13.43 seconds after recognition. No model calls were made.

The split and duplicate fixtures each returned to the starting page.
A simulated stop after Audio prevented the Playback selection. In a
separate single-slider diagnostic the two UI Automation selection calls
each took about two seconds with or without the navigation overlay.
These are individual runs on an inactive desktop with simulated focus.
No first-request speedup or live desktop latency is established.

```powershell
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-pair tree/menu-uia-sidebar-routing-control-pair
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-pair-split tree/sidebar-routing-control-pair-duplicate tree/sidebar-routing-control-pair-stop
```

## Finding sliders from source

On a private Windows desktop, a picked WPF settings window loaded
Audio and then Playback. “Where can I adjust the playback offset
setting?” found an unnamed slider below a separate “Playback offset
(ms):” caption in 7.63 seconds. A slider with its own “Playback offset
(ms)” name took 7.74 seconds. Repeating the verified searches on the
active page took 1.65 and 1.63 seconds. These are individual panel
times including native helper startup with simulated focus. Neither
route used inference or changed a control.

A duplicate match, extra controls in the caption group or an unexpected
word after the unit each caused a return to the starting page. Run
`python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-caption`
and append `-unit`, `-duplicate`, `-crowded` or `-extra` to the task name
for each variation.

## Windows 0.145.0

The [checksum-verified installer](SHA256SUMS-0.145.0.txt) upgraded an
isolated 0.144.0 profile, preserved a recovery copy and kept the test
note, settings and saved routine through restart and uninstall. The
installed panel appeared in 1.26 and 1.07 seconds on two launches
after a separate upgrade from 0.29.0. A fresh install took 29.2 seconds
and the next launch showed the panel in 1.15 seconds. The installer
refused an altered runtime. In a stalled accessibility lookup, the
packaged reader stopped 6.3 to 21.8 ms after the cancellation signal
in three trials. Turning off cancellation polling in the lab increased
this to 907 to 984 ms. This measures the reader after the signal and
excludes physical input detection.

The installed app passed the Chrome and Edge Task Manager sequence
below. In the four-tab fixture it reused a local AI label and a verified
route in one move with no additional inference. It handled a moved
button, rejected stale routes and stopped on interruption. A separate
trial opened and solved a fresh Sudoku in Chrome (51 cells) and a hard
one in Edge (56 cells), then restored both original grids. The private
desktop tests simulate foreground input and use synthesized voice.

Run these checks on a Windows lab branch with both installer files,
their checksum lists and the local model available.

```powershell
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.browser_navigation_lab --installed
python -B -m benchmarks.tab_explore_lab --installed
python -B -m benchmarks.tab_explore_lab --installed --ai
python -B -m benchmarks.editor_navigation_lab --installed launch/fresh-chrome launch/fresh-msedge
```

## Returning to browser Task Manager from source

In `python -B -m benchmarks.browser_navigation_lab`, Chrome and Edge
each opened their own Task Manager from a recognized voice request.
Repeating the request targeted the existing Task Manager. A typed
Extensions request then targeted the browser with Task Manager still
open. All three requests ran without picking a window or using a model.

Each run used a temporary offline profile on a private Windows desktop.
The browser menus and accessibility checks were real. The lab used
synthesized speech and simulated input and focus events, so this does
not measure microphone accuracy or prove foreground transfer on a
user's desktop.

## Repeating a Windows control search from source

On an offscreen four-tab WPF fixture with simulated focus, the first
request to magnify the active illustration took three tab selections
and one local qwen3.5:4b call (2,048 context, no reported VRAM spill).
After undo, the same request took one selection and zero additional
model calls. Both searches opened the page containing Zoom in and
left the button untouched. Undo moves are excluded.

The companion trial moved the button to another page. The cursor found
it with the full budget. With two moves available it checked the old
page, returned, then discarded the shortcut. A renamed page or a
cleared hint caused no movement under that limit. Reproduce with
`python -B -m benchmarks.tab_explore_lab` and its `--ai` variant.
These are fixture results, not live app or competitor timings.

## Named Windows tabs from source

A four-tab WPF fixture exposed two Mute checkboxes in opposite states.
The cursor went from General to Recording in one selection and read
checked, then went straight to Playback and read unchecked. Replaying
the Recording query while it was active made no selection. A missing
control or duplicate on Advanced cost two moves including the return.
Duplicate headers and insufficient return budget caused no move.

A separate offscreen fixture rejected two checkbox substitutions and
a tab rename. The local qwen3.5:4b trial used a 2,048-token context
with no reported VRAM spill. It suggested Word wrap for the requested
tab. After approval and undo, repeating the request prepared a new
review without a second inference. These tests simulate focus transfer
and do not establish compatibility with every Windows application.

Run the three checks on a Windows lab branch.

```powershell
python -B -m benchmarks.tab_explore_lab
python -B -m benchmarks.view_lab --nested
python -B -m benchmarks.view_lab --nested --ai
```

## Fresh Windows Sudoku boards from source

In disposable offline profiles, a synthetic voice request generated a
normal board in Chrome and a hard board in Edge. After approval, the
cursor filled 51 and 56 cells respectively. A separate UI Automation
reader checked every row, column, box and original clue. Undo restored
both starting grids. With 12 additional full-length routine names,
the same commands filled and restored 51 and 54 cells respectively.
None of these turns called a model. These were private
desktop trials with simulated foreground input.

Run from a Windows lab branch with
`python -B -m benchmarks.editor_navigation_lab launch/fresh-chrome launch/fresh-msedge`.

## Windows 0.144.0

The installed preview followed a named Tutorial link in Chrome, then
found Control flow from a synthetic voice request about using loops.
Two requests used two local model calls in total with qwen3.5:4b,
a 2,048-token context and no reported VRAM spill. Repeating the second
request used the verified topic without another inference. In Edge,
the installed app followed Customization, chose Keyboard and verified
Keyboard shortcuts. A misleading section link stopped navigation after
the wrong page opened. Both browsers passed that mismatch check from source.

The installed panel opened a native preferences dialog in 593 ms and
rechecked it in 367 ms. Navigating a nested menu and selecting the requested
buffer settings took 5.94 seconds. These are individual offline fixture
runs with simulated foreground input on private Windows desktops.
They do not establish latency on a live desktop.

Run on a Windows lab branch with the local model available.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-nested tree/menu-dialog web/sections-msedge web/sections-discover-ai-chrome
```

## Windows native submenus from source

On a private desktop with simulated foreground input, the panel found
the buffer size via File → Preferences → Settings in a disposable app.
Three trials took 6.70, 6.72 and 6.98 seconds through page verification.
Rechecking the selected page took 1.03 to 1.06 seconds. The follow-up
opened Audio Devices in the same dialog. Disabled, duplicate and renamed
routes stopped without selecting a page. No model calls or decoy actions
were recorded. These trials do not measure live desktop or competitor performance.

Run on a Windows lab branch with
`python -B -m benchmarks.editor_navigation_lab tree/menu-nested tree/menu-nested-disabled tree/menu-nested-duplicate tree/menu-nested-stale`.

## Windows 0.143.0

In a disposable Chrome profile, the installed panel recognized a
synthesized request to open the Python docs and find how to repeat a
block of code. It waited for a click, chose Control flow and reached the
matching page through the tutorial. A typed request to remap keys in
the selected documentation section reached Keyboard shortcuts through
Customization and Keyboard. The observer checked all six visits in
order. Edge passed the same workflow from source.

Each trial used two local Ollama calls with qwen3.5:4b, a 2,048-token
context and no reported VRAM spill. A repeated keyboard request checked
the active tab without another model call or visit. Turning AI off
cleared both remembered choices. The browser pages were synthetic and
served over loopback on a private desktop with simulated focus and input.
The trial did not exercise microphone recognition or live websites.

The isolated upgrade from 0.142.0 passed recovery, preferences, routine
retention, restart, uninstall and synthetic note retention checks.

## Finding a topic through visible documentation links

The Windows source preview used Chrome and Edge on private desktops.
The only user-supplied topics for the successful routes were Control
flow and Keyboard shortcuts. The observed page sequences were

- Python guide → Python tutorial → Control flow
- Control flow → Customization → Keyboard → Keyboard shortcuts

The second route started in the selected tab. An exact link beat a
longer label, a private path and an unrelated host. Asking for the same
topic again opened no tab. Equally ranked Audio and Sound links stopped
the cursor. A Mouse shortcuts link leading to a page titled Functions
failed verification. The observer checked submitted addresses, server
requests and final window titles. No model call was required.

These were synthetic pages served over loopback with simulated focus
and physical input. They test the Windows accessibility and browser
handoff paths. Live documentation layouts and competitor performance
remain unverified.

## Following links in a user-named documentation section

The Windows source preview passed the Chrome and Edge guide fixtures
on private desktops. Automatic website permissions were on. A typed
section request still paused for review. A mismatched host caused no
handoff. The cursor selected the exact Reference link among a longer
title, a lookalike host, a private path and a link outside the section.
It stopped before reopening its starting page. A second request opened
More Functions and Reference examples in order. The server observed
both visits and the browser showed the expected final title.

The lab mapped the requested documentation prefixes to a loopback
server and simulated foreground and input checks. The tests used no
external websites or model calls. Unit tests separately checked HTTPS
address construction for hosts outside the catalog. Live site layouts
and redirects remain unverified.

## Windows 0.142.0

The installed app ran against offline practice boards in disposable
Chrome and Edge profiles on private desktops. With a wrong digit at
row 5, column 5, Check and Solve preserved the entry. Preview found
one mistake without editing it. Automatic filling was enabled, yet
repair still required a click. The independent observer then matched
all 81 digits against the solution and verified that undo restored the
original board including the wrong digit. Both browsers rejected a
modified board containing a password input.

The ordinary 51-cell solve took 2.53 s in Chrome and 2.07 s in Edge.
Each trial also stopped a separate solve after eight digits and restored
the initial board. These are single samples with simulated input and
foreground checks. They exclude speech recognition and do not measure
repair time, live websites or competitors.

The installed settings tree fixture reached Playback offset in two
selections in 7.49 s. Replay took 1.41 s without another selection.
Simulated interruption prevented the second selection. The isolated
upgrade from 0.141.0 passed recovery, restart, preferences, routine
retention, uninstall and synthetic note retention checks.

## Windows category trees before packaging

A disposable WPF window on a private desktop exposed an expanded
Multimedia branch, an Audio row and a delayed Playback tab. The exact
Playback offset request took 7.20 s and the audio output question took
6.92 s. Each selected Audio and Playback once. Repeating the request
verified the visible control in 1.84 s and 1.94 s respectively with no
additional selections. Neither path called a model or changed a value.

The fixture recorded zero selections for a device list presented as a
tree, a checkbox header and a mismatched pane. Duplicate controls caused
a return to the starting page. A simulated stop after Audio prevented
the second selection. List navigation and explicit menu paths also
passed. These are single panel timings with simulated foreground and
input checks. They exclude speech and give no competitor or real-app
latency comparison.

A follow-up trace put about two seconds inside each Windows selection
call even with the navigation pointer suppressed for diagnosis. With
the overlay enabled, adaptive page checks and per-run source helper
reuse, the exact request took 7.50 s and replay took 1.77 s. There is
no demonstrated first-request speedup. A separate 290 ms delayed
control was found and replayed. Missing and duplicate matches restored
the starting view and a simulated stop prevented the next selection.

Source runs reuse compiled navigation helpers in memory. Changes to
their C# inputs or embedded resources trigger a rebuild. Each request
still gets a separate helper process and fresh accessibility checks.
Installed builds already use bundled helpers and bypass this cache.

## Voice replay of a workspace plan in 0.141.0

The installed Windows panel used one local qwen3.5:4b call to resolve
a two-app request. The lab checked Chrome Download settings and VS Code
Source Control with disposable profiles. It disabled local AI, verified
the steps in both orders and enabled **Run my plan** for the original
order. The synthesized voice command returned to both windows in order
without another model call or process launch. Toggling startup permission
on and back off cleared the shortcut. Repeating the voice
request then made no moves.

The trial used synthetic speech, an isolated desktop and simulated
foreground changes. It tested routing, permission and navigation
behavior. It did not measure microphone accuracy or live desktop speed.
Run with `python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-plan`.

## Saved menu order in 0.140.0

In a single installed Windows trial, the panel found Preferences under
Edit after checking Tools and reached Buffer Size in 16.40 seconds.
The fixture then kept the dialog contents loaded. After an explicit
save, dismissal, disconnect and fresh pick, the app tried Edit first.
It reached Buffer Size in 7.77 seconds under a three-move budget. Checking
and closing Tools first would have exceeded that budget. The initial
and repeat trials had different starting pages and load states, so the
timing difference cannot be attributed entirely to the hint.

After the fixture moved Preferences to Tools, the panel rediscovered it
in 12.11 seconds and left the saved heading unchanged. Archiving removed
it from the active list. No decoy actions or model calls occurred.
The test used disposable local records, simulated input and foreground
on an isolated desktop. The delay per Windows accessibility action remains.
Run with `python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-late`.

## Preferences follow-ups in 0.139.0

The installed Windows preview followed Display → Colors in a disposable
app with two Colors pages. A request before opening the dialog and two
follow-ups after closing it stopped before focus transfer. Across three
fixture sessions there were no decoy actions and no model calls.

On the tabbed fixture, “Now open the Fonts page” took 2.65 seconds.
Verifying the already selected page took 0.44 seconds. “Now find audio
devices” took 2.81 seconds from delivery of the recognized synthetic
voice command. The separate WPF fixture took 15.49 seconds to find
Preferences under a later menu heading and reach the first destination.
The inactive desktop still shows substantial delays during UIA actions.

These are individual panel timings on private desktops with simulated
foreground input. They exclude speech recognition. Run the installed
fixture checks on a Windows lab branch with
`python -B -m benchmarks.editor_navigation_lab --installed tree/menu-pages tree/menu-path tree/menu-uia-late`.

## Windows Sudoku checks in 0.138.0

The installed preview solved 51 empty cells in a single offline practice
trial per browser. From dispatch of the recognized command through panel
completion, Chrome took 2.21 seconds and Edge took 2.24 seconds. These
figures exclude speech recognition and use a deterministic solver.
Both browsers preserved the board during a hint and a check, identified
a deliberately wrong digit without replacing it on solve, restored eight
entries after a simulated stop and rejected a sheet with a password field.
The lab used private desktops with simulated foreground input, synthetic
speech and disposable profiles. It did not test a live site or competitors.

## Reordering a workspace plan

In a Windows source trial with private Chrome and VS Code profiles,
`sequence-plan` used one call to the local qwen3.5:4b router to identify
Download settings and Source Control. After the trial turned local AI off,
the panel opened the same views in reverse order and then in the original
order. Both runs required **Run plan** and rechecked the windows. Forgetting
the plan disabled execution with AI off. This trial simulated foreground
activation on an isolated desktop. It measured model calls, not elapsed time.

## Chrome Bookmark Manager in 0.137.0

The Chrome profile in the private Windows desktop trial contained a
synthetic bookmark named “Open bookmarks manager Ctrl+Shift+O”. A separate
menu inspection saw two entries with that exact accessible label.
The source and installed builds followed the command in the built-in
group and verified the internal `chrome://bookmarks/` document. The next
request found it open. The menu path requires English labels and the
tested Chrome layout. The fixture uses a blank profile with network
access restricted and simulates the foreground input clock.

Run `python -B -m benchmarks.browser_navigation_lab --installed` on a
Windows lab branch. The packaged Chrome and Edge trials also verified
Task Manager, its repeat request, Extensions, Settings and Privacy.
Task Manager used synthetic speech. Bookmark Manager used text.

## Searching tabs by display purpose

Run `python -B -m benchmarks.view_lab --nested --ai` on a Windows lab
branch with a suitable installed Ollama model. The offscreen WPF trial
used “Find a setting to wrap overflowing lines at the edge of the editor”.
With AI disabled, the search abstained before focusing or moving tabs.
With AI enabled, qwen3.5:4b selected Word wrap on tab two. The fixture
verified zero changes before review, one after confirmation and a second
for undo. Another review required no inference. Switching to tab three
caused a stale replay refusal.

One source run recorded 8.35 seconds through the initial tab search,
including a 3.32 second model load, 2,048 context tokens and no VRAM
spill. After undo the replay preview took 113 ms. The latter measurement
covers only the review on the already selected tab. The fixture skips
foreground activation and real desktop hit testing. Neither timing is a
competitive comparison.

## Cross-tab display settings in 0.136.0

The source and privately installed builds found Show gridlines on the
second of three tabs, left the value unchanged during review, then
applied and undid one change. Replacing the checkbox with a new one
of the same name and state blocked both the handoff to the display
helper and a separate attempt after review. The final failed view
event with zero completed steps is the expected refusal.

Run `python -B -m benchmarks.view_lab --nested` on a Windows lab branch.
This test suppresses foreground activation. The installed trial used
the packaged tab bridge and the offscreen-only build of the display
bridge. It does not establish real desktop visibility or app coverage.

## Compact puzzle opening in 0.135.0

The Chrome source trial and Edge installed trial reached Rule 10
in the offline rich text fixture. Each used 22 input events for 20
characters, down from 31 events for 29 characters in 0.120.0. The
form confirmed the leap year, two-letter element, atomic sum, one
moon symbol and an egg. It accepts any moon phase. The private desktop
observer saw a click-through overlay and confirmed its removal.

The installed Chrome fixture shifted focus halfway through the first
symbol. The helper stopped at 16 events with zero password-field
events. A separate Chrome textbox trial checked incremental play,
one-edit solve, undo and refusal after an identity change. The Edge
source interruption trial stopped after four input events.

No model calls were needed. The fixtures used simulated foreground
and input history, disposable profiles and offline-only helpers built
from the corresponding sources. These trials establish neither elapsed
time improvement nor live game completion. The isolated upgrade from
0.134.0 passed recovery, preferences, routine retention, restart,
uninstall and user note retention checks.

## Remembering unfamiliar settings in 0.134.0

The installed Windows panel searched a disposable sidebar fixture for
Playback Offset. The first request from General entered Audio and
checked Playback before finding the control in Devices. It took three
selections and 9.50 seconds. After moving to Recording, replay chose
Devices directly in one selection and 3.57 seconds. The two-move limit
required reserving one move to return. Without the verified hint there
was only enough budget to check Playback and return.

After the fixture moved the control, the next search checked Devices
and then found the control in Playback. It updated the hint. The five
requests used no model calls or decoy actions. These are single samples
with different starting views and simulated focus and input.

A separate trace of the full menu route in the preceding build showed
about two seconds inside each UI Automation action call on the private
desktop. This change reduces unnecessary selections. The per-action
delay remains unresolved. The isolated upgrade from 0.133.0 passed
recovery, restart, preferences, routine retention, uninstall and note
retention checks.

## Searching for an unfamiliar setting in 0.133.0

The installed Windows panel recognized synthesized speech requesting
“Open preferences and find the playback offset setting”. The preview
left the fixture untouched. With automatic navigation enabled it opened
the WPF preferences dialog and selected Audio and Playback. It found
the delayed dropdown alongside a button and a password field with the
same label. No decoy actions or model calls occurred.

On the inactive private desktop, one full navigation took 12.45 seconds
and replay took 1.09 seconds without another selection. These panel times
exclude speech recognition. Foreground and physical input were simulated.
This fixture cannot establish latency or compatibility in a live app.

Separate installed trials with a missing label and a duplicate label
both returned to the starting view in four selections. The upgrade from
0.132.0 passed recovery, restart, preference and routine retention,
uninstall and user note retention checks.

## Store application startup preview in 0.132.0

Source and installed trials resolved the two installed Microsoft Store
packages and recognized synthesized “Open Paint”, “Open Notepad” and
“Open Paint and Notepad” on a private desktop. The installed trial
confirmed the activation guard rejected that desktop. A separate check
bound and released the Windows activation interface without starting apps.

Unit tests simulated activation, interruption, registration changes and
process identity mismatches. No Store app was opened during testing.
Live startup, package process identity and foreground handoff still need
an interactive disposable VM. The isolated 0.131.0 upgrade passed recovery,
preferences, routine retention, restart, uninstall and note retention checks.

## Nested Office navigation in 0.131.0

On a private Windows desktop the packaged helper selected Home, expanded
Conditional Formatting and opened Highlight Cells Rules. Repeating the
request left it open. Cancellation, duplicate names, a leaf and a disabled
item prevented further expansion. The fixture recorded zero item clicks.

The WPF ribbon used an inline expander with a menu item automation peer
for the child. A standard WPF child popup failed to remain open on this
desktop and the agent did not verify it. These trials exercise the UIA
contract and do not establish compatibility with live Office popups.
Unit tests cover all ten nested routes. Four synthesized voice commands
including “Open Data Bars in Excel” passed the source speech lab.

The isolated upgrade from 0.130.0 passed recovery, restart, preference
and routine retention, uninstall and user note retention checks.

## Session workspace plans in 0.130.0

The source and installed Windows trials each used one local qwen3.5:4b
call to select Chrome Download settings and VS Code Source Control
for a two-app request. After turning AI off, the lab replayed the fixed
commands and then reentered the original wording. The preview showed
both verified destinations. Enter left the windows alone. Run plan
rechecked both windows and destinations with no additional model call.
Forget plan removed the match and its corresponding Replay shortcut.

The trials used private desktops, disposable app profiles and simulated
foreground and input transitions. Unit tests checked cancellation,
reduced budgets, closed apps, permission changes and bounded retention.
The isolated upgrade from 0.129.0 passed recovery, restart, preferences,
routine retention, uninstall and user note retention checks.

## Opening apps by purpose in 0.129.0

Source and installed Windows trials used disposable Chrome and VS Code
profiles on private desktops. The harness simulated physical input and
foreground transitions. Synthesized English speech went through the
Windows recognizer. No live microphone or personal profiles were used.

- With automatic navigation alone the spoken launch request previewed
  both views. After startup was enabled, it launched Chrome and VS Code
  and verified Download settings and Source Control without inference.
  The reverse request reused the two windows and opened Chrome Task
  Manager last. Replay preserved the two explicit startup commands.
- An unfamiliar description of the download folder and pending Git
  edits required a manual click. One local qwen3.5:4b routing call chose
  both views. The lab checked the resulting Chrome window and VS Code
  view independently and replayed the plan with AI disabled. The source
  trial reported no spill. Free GPU memory was 5,994 MiB before and
  after that trial. These readings do not measure peak usage.
- Unit tests refused an invalid second model answer and an over-budget
  plan before startup. A simulated stop before the second launch left
  only the first app open and produced no replay.

The installer passed the isolated 0.128.0 upgrade, restart, recovery,
settings, routine retention, uninstall and test note retention checks.

## Windows microphone badge in 0.128.0

Both the source and installed annotation helpers passed the offscreen
badge check. At 100%, 150% and 200% scale the badge stayed inside the
test area and clear of the pointer at nine positions. A native layer
followed three synthetic positions, returned a transparent hit test,
kept focus off itself and was disposed when the grant ended. Synthetic
frames exercised the quiet, full-scale and quiet meter sequence.

The installed upgrade test found the renderer in both voice binaries,
turned off the badge in Voice settings, restarted and verified the
saved value. A separate device-free voice fixture tested simulated
focus loss and a streaming draft. The production microphone helpers
were compiled but never started. Live microphone timing, physical
multi-monitor movement and hardware-level cancellation remain untested.

## Windows Sudoku reasoning and resume in 0.127.0

The installed app solved the offline practice sheet in Chrome and Edge
on private desktops. Each value is one observation in milliseconds from
dispatch of an already recognized command until panel completion. These
exclude speech recognition and the independent board inspection. The
two suites ran concurrently and simulated foreground and physical input.

| Browser | Picked board, 51 cells | Open new window and solve |
| --- | ---: | ---: |
| Chrome | 2298 | 3655 |
| Edge | 2332 | 3044 |

Both trials of the named command checked the first deduction at row 5,
column 5. On a second board they stopped after eight edits, resumed and
restored all 51 in one undo. Both picked-window trials restored a partial
solve and rejected a sheet modified to include a password field.
An independent unit test checked each reason against the remaining
legal digits on a harder puzzle, including moves requiring search
after exhausting single digits and single positions.

## Windows tab reuse in 0.126.0

In Chrome and Edge the installed app recognized a synthesized “Switch
to GitHub tab or open it” request naming the browser. Site permission
and startup alone did not dispatch it. Adding tab permission allowed
the visit. A repeat verified the selected tab without a new visit.
After navigating elsewhere, the app selected the existing match and
**Review undo** restored the prior tab. A YouTube title on the wrong
path failed address verification. Two GitHub titles blocked selection.
The server received exactly the three intended page requests per trial.

These were loopback fixtures on private desktops with a simulated
foreground and input clock. No microphone, public sites, personal
browser profiles or model calls were used. Both source and installed
trials passed. The installed trial exercised the panel's undo button.
The isolated 0.125.0 upgrade also passed restart, recovery, uninstall
and retention checks for preferences, routines and a user note.

## Windows tab switching in 0.125.0

The installed build switched to a unique GitHub fixture tab and restored
the prior tab in both Chrome and Edge. Each trial used two disposable
offline profiles on a private Windows desktop. Duplicate titles within
one window and across windows blocked selection. A fake tab in the
document yielded no match. The harness simulated foreground and input
history and exercised native tab selection through UI Automation.
This check used text commands and did not measure voice recognition.

The isolated upgrade from 0.124.0 passed recovery, restart, preference
and routine retention, uninstall and user note retention checks.

## Windows settings handoff in 0.124.0

The [installed test](../benchmarks/tree_lab.py) counted one navigation
helper for the entire menu and page search on the spoken output-device
request below. The cursor reached Playback and verified the dropdown
without opening it. The first navigation took 11.59 seconds, compared
with 12.14 seconds in the previous build. These are single observations
on an inactive desktop, excluding speech recognition. The change removes
a process launch but the timing difference is too small to establish a
reliable speedup. Verification alone took 1.98 seconds.

The helper refused a different window, an increased budget, a second
menu search and an explicit tree path with zero selections. A wrong
dialog caption stopped navigation. A standalone settings window still
worked. Updating from 0.123.0, restarting and uninstalling preserved the
recovery copy, preferences, saved routine and synthetic note.

With the speech archives and Windows lab setup described below, run

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-sidebar-routing tree/handoff tree/standalone tree/menu-wrong
python -B -m benchmarks.windows_upgrade_lab
```

## Finding a device selector behind a tab in 0.123.0

The installed app received the question “Where do I choose the audio
output?” via the optional offline English pack. With the test app
picked, this phrase now has a direct route. It was a review draft in
the Chrome context tested in 0.122.0. Preview left the app untouched.
With automatic navigation enabled the cursor opened Preferences from
a WPF menu and followed Audio → Playback. The output dropdown loaded
after a delay. The same panel contained a button and a password field
with plausible labels. The cursor left all three controls untouched.

| Installed request | New sidebar or tab selections | Panel time |
| --- | ---: | ---: |
| Spoken request from the main window | 2 | 12.14 s |
| Verify the output selector again | 0 | 2.05 s |
| Find the input selector in Recording | 1 | 3.81 s |
| Return to the output selector in Playback | 1 | 3.65 s |

These are single observations from dispatch to panel completion. They
include verification and any menu navigation and exclude recognition.
The first route remains slow. All four requests used zero Ollama calls.
The [lab](../benchmarks/tree_lab.py) used a
[disposable WPF app](../benchmarks/SettingsTabsFixture.cs), synthetic
Zira speech, an inactive desktop and simulated input history, foreground
transitions and initial menu capture. It exercised real UI Automation
and counted selections and control changes in the test app. This does
not establish timing or compatibility in a commercial audio editor.

In a separate installed trial, the output selector was in Devices.
The first search took three selections. From Recording, the next search
reached Devices in one selection with only two moves available. This
left enough budget for a return if needed. After the fixture moved the
selector to Playback, the app checked Devices, continued to Playback
and updated the stored priority. No device dropdown opened or changed.

Missing and duplicate selectors each led to four selections, including
restoring the original tab and then the original category. With a
three-move limit the app returned before attempting the inner selection.
Interruption and a renamed tab both stopped after the category selection.
Upgrade from 0.122.0, restart and uninstall preserved the previous build,
preferences, a saved routine and a synthetic note.

To reproduce, use a Windows lab branch, the matching local installer
and both pinned archives from the speech test below.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-uia-sidebar-routing tree/sidebar-routing-missing tree/sidebar-routing-duplicate tree/sidebar-routing-budget tree/sidebar-routing-stop tree/sidebar-routing-stale tree/sidebar-routing-replay
python -B -m benchmarks.windows_upgrade_lab
```

## Optional offline speech in 0.122.0

The [speech lab](../benchmarks/vosk_lab.py) used the Windows installer,
the small US English Vosk pack and the Zira synthetic voice. It
substituted PCM frames for the microphone. The first request used
real-time playback. The remaining cases used unpaced frames.

| Synthetic request or condition | Installed result |
| --- | --- |
| Where is the task manager in Chrome | The two recognizers agreed on the known command. |
| Next tab, open downloads | Both matched their known commands. |
| Where do I choose the audio output | Editable draft requiring review. |
| Send the email, where is my password, erase the file | Three declined requests. |
| Silence, cancellation, unexpected DLL | No draft. The modified pack failed before the input source opened. |

The first turn took 4.05 seconds including 2.74 seconds of synthetic
audio and 451 ms after the endpoint, including the independent check.
This single observation includes startup and excludes browser navigation.
It gives no estimate of accuracy with a live microphone.

On a private desktop, the installed Voice settings page selected the
pack and saved the choice. With a disposable offline Chrome profile,
the same spoken Task Manager question first left the window untouched
in preview mode. After enabling automatic navigation, the panel opened
Chrome Task Manager. Repeating the request detected the existing window.
The rest of the browser trial opened Extensions, Settings, Privacy and
Downloads using the standard speech and typed paths. The lab simulated
foreground ownership and input history on the inactive desktop.

The download path separately fetched and verified 55,203,527 bytes over
HTTPS. The settings test reused copies of those two archives, replacing
only the download transport. The upgrade test preserved a saved routine,
preferences, a recovery copy and a synthetic note across upgrade from
0.121.0, restart and uninstall.

To repeat, put the two pinned archives from
[speech_pack.py](../skyfall/speech_pack.py) under `artifacts/runs/`
and use `python -B -m benchmarks.vosk_lab --installed` on a Windows lab
branch with the matching local installer, Chrome, Zira and Windows US
English speech installed.

## Finding a moved setting in 0.121.0

The [test app](../benchmarks/SettingsTabsFixture.cs) has no entry in the
app guide. Its WPF menu opens a modal dialog with a settings sidebar.
The Audio section loads nested tabs after a delay. The fixture counts
actual selections, value changes and visits to a private category.

The panel recognized synthesized speech saying “Open preferences to
reduce audio latency”. The first request used local AI to identify
Buffer Size. The cursor opened Preferences and reached Audio Buffer Size.
After the lab released the model, it repeated the question, switched
to Audio Devices, then moved the buffer setting into Hardware as a
slider. Repeating the original question found the new location. After
switching to General with AI off, replay reached Hardware in one
selection. Trying Audio first would have exhausted the two-move budget
because one move is reserved for returning.

| Panel action | Source | Installed |
| --- | ---: | ---: |
| First spoken request, including cold inference and opening Preferences | 18.82 s | 17.38 s |
| Repeat after model release, already on the right page | 1.23 s | 0.53 s |
| Switch to Audio Devices | 3.41 s | 2.74 s |
| Ask again after relocation to Hardware | 4.25 s | 3.72 s |
| Return to Hardware from General with the saved category hint | 4.19 s | 3.62 s |

Each column represents one session. The installed run used one call to
`qwen3.5:4b`, with a 136 ms probe, 3,259 ms load and no reported VRAM
spill. A repeat on an already selected page skips both inference and
selection, so the difference does not isolate the cost of inference.
Timings start at recognized draft delivery or the Open page click and
end at panel completion. They exclude speech recognition and independent
fixture checks. A separate diagnostic recorded about two seconds inside
each Windows expand, invoke or select call on this inactive desktop.
Experiments with a separate overlay thread, batched UIA metadata and
per-client focus and timeout changes did not remove the delay. Those
experiments were removed. The cause on this desktop remains unresolved.

In separate installed tests, a renamed row, cancellation before
selection, a checkbox row, a mismatched pane, an output-device list
and a multi-select list caused zero selections. A page that failed
to appear after a selection produced an uncertain result without a retry.
The original standalone tab layout still opened and verified on replay.
Upgrade from 0.120.0, restart and uninstall retained a recovery copy,
preferences, a saved routine and a synthetic note.

These runs used temporary profiles and simulated foreground transitions,
physical input history and initial WPF mouse capture on inactive Windows
desktops. The observations do not measure other applications, a live
microphone or a competing product.

To reproduce on a Windows lab branch with both local installers and
an eligible local model, run

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/sidebar-stale tree/sidebar-stop tree/sidebar-toggle tree/sidebar-wrong tree/sidebar-stalled tree/sidebar-values tree/sidebar-multiple tree/standalone tree/menu-sidebar-ai
python -B -m benchmarks.windows_upgrade_lab
```

## Delayed puzzle rules on the Windows development branch

An offline form reveals badges 3, 6, 9 and 10 at 450 ms intervals after
one accessibility edit. The earlier helper paused before the last badge
in Chrome. The updated helper reached the human handoff in Chrome and
Edge. Both trials recorded one editor mutation and zero keyboard events.
The solver used no model calls.

In Chrome, withholding Rule 10 produced a pause at 9. Adding a password
field alongside Rule 10 invalidated the result. Neither case triggered a
second edit. A separate rich text trial in Chrome reached the handoff
after synthetic speech and manual approval. Cancelling the rich text
trial in Edge stopped input partway through the opening. The tests used
temporary profiles on a private desktop with network access disabled
for the fixture. They do not verify the live site or solve the human check.

```powershell
python -B -m benchmarks.editor_navigation_lab game/chrome-staged game/msedge-staged game/chrome-stalled game/chrome-late-field game/chrome-group game/msedge-interrupt
```

## Planning the puzzle opening in 0.120.0

The installed Windows panel recognized a synthesized request to open
and solve the Password Game in Chrome and Edge. After approval, both
new browser windows reached Rule 10 on an offline form. Each rich text
group received 31 input events for 29 characters. The two symbols each
used two UTF-16 units. In Chrome a writable text box reached the same
state in a single accessibility edit with zero keyboard input events.
These requests used no model calls.

The [form](../benchmarks/rule_editor_lab.py) checked the opening rules
and five additional properties of the result. It found a two-letter
element, a leap year, an atomic sum of 200, one moon symbol and an egg.
It accepts any of the eight moon symbols. The [unit tests](../tests/test_rule_solver.py)
separately check the estimate against [2026 phase dates](https://aa.usno.navy.mil/calculated/moon/phases?year=2026)
and dates between them. Later edits can invalidate the sums.

| Safety check | Installed result |
| --- | --- |
| Chrome page shifted focus to a password field | Stopped after the first input and, in another trial, halfway through the first symbol. Zero password-field events in both. |
| Rule 12 visible alongside an empty Chrome editor | Refused with zero edits. |
| Stop in Edge during entry | Four input events and no additional events during the follow-up observation. |
| Picked Chrome text box | The production helper rejected the test URL. The fixture helper verified incremental play, one-edit play, undo and stale-session refusal. |

These tests used disposable profiles, blocked browser networking, a
helper compiled from installed source for a single pinned fixture and
simulated foreground and input history on inactive Windows desktops.
They establish neither live website compatibility nor completion beyond
the human checkpoint. Updating from 0.119.0, restarting and uninstalling
preserved a recovery copy, saved routine, preferences and test note.

To repeat on a Windows lab branch with both local installers, run

```powershell
python -B -m benchmarks.editor_navigation_lab --installed game/chrome-group game/msedge-group game/chrome rules/chrome
python -B -m benchmarks.editor_navigation_lab --installed game/chrome-decoy game/chrome-symbol game/msedge-interrupt game/chrome-later
python -B -m benchmarks.windows_upgrade_lab
```

## Finding a setting from the main window in 0.119.0

The test desktop app has no entry in the app guide. The panel was
given the fixture window as a picked target with local AI and model downloads
off. The short question “Where is the buffer size?” opens Preferences
from the main window, then selects Audio and Audio Buffer Size. The
fixture reports actual selection changes, loads and unexpected actions
independently from the panel. The test also replays the request and
switches to Audio Devices without opening a second dialog.

| Challenge | Observed behavior |
| --- | --- |
| Existing labeled settings tabs and a competing toolbar command | The cursor reached the nested page in two moves and replayed it with no further selection. |
| Native menu or accessible toolbar | The cursor found the command and selected the requested page. |
| Spoken request through Windows speech recognition | The WPF menu opened and the cursor reached the nested page. |
| Tools had no match | The cursor closed Tools and found Preferences in Edit. |
| Dialog closed, three moves available | With Edit remembered, the cursor reopened Preferences and selected the page. Searching Tools first would have exhausted the budget. |
| Command moved back to Tools | The cursor checked Edit, found no command there and rediscovered it in Tools. |
| Rename to Save As or cancellation at final approval | No invocation or selection. |
| Windows Forms MenuStrip with an unchecked toggle labeled Preferences | No expansion or invocation. |

In the source lab, a disabled item, a duplicate and a checkable WPF
command all stopped before invocation. Two menus without any matching
command closed without a selection. No model call was made. These checks
measure task outcomes on controlled Windows surfaces.

The [fixture](../benchmarks/SettingsTabsFixture.cs) runs on an inactive
desktop. Foreground transfer, physical input history and the initial
mouse capture for WPF menus are simulated. The fixture keeps WPF from
immediately dismissing a submenu when the desktop cannot capture the
mouse. Expansion, collapse, invocation, the dialog and tab selections use
Windows accessibility providers. Speech input is synthetic. This covers
the tested control layouts and leaves live third-party compatibility,
physical takeover and comparative product performance unverified.

The update from 0.118.0, restart and uninstall preserved the earlier
version for recovery, a saved routine, test settings and a synthetic
note. Reproduce with the local installers on a Windows lab branch.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/standalone tree/menu-uia-voice tree/menu-uia-late tree/menu-natural tree/menu-bar-natural tree/menu-uia-stale tree/menu-uia-stop tree/menu-uia-forms
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-toggle tree/menu-uia-disabled tree/menu-uia-duplicate tree/menu-uia-missing
python -B -m benchmarks.windows_upgrade_lab
```

## Audacity audio timing on the Windows lab branch

Run `python -B -m benchmarks.editor_navigation_lab audacity/audio-read`.
A blank portable Audacity 3.7.6 profile on a private desktop showed a
100 ms buffer and 44,100 Hz for both project and default rates. The test
supplied recognized words, opened Audio Settings, repeated the read,
visited Playback and returned for another read. All four requests passed
without model calls. This exercises navigation and field verification.
Microphone recognition and the packaged overlay need separate checks.

## Audacity preferences in 0.118.0

The installed Windows panel navigated all 13 top-level pages of an
English Audacity 3.7.6 Preferences dialog. The lab independently checked
the caption and the selected native tree item by position after each
request. Preview and a two-step limit left the editor untouched for a
three-step page request. A dialog-only request left Application selected.

| Action | Observed time |
| --- | ---: |
| Recognized voice draft to verified Audio Settings, including opening Preferences | 1,995 ms |
| Switching between pages with fixed requests, 13 changes | 505 ms median, 458–685 ms range |
| Open Preferences alone from the editor in a fresh profile | 1,152 ms |
| “In Audacity, show me where to route the sound to my headphones” with cold local AI | 8,247 ms |
| Replay from Playback after releasing the model | 417 ms |

The first profile used zero model calls across 17 requests. The second
used one interpretation with `qwen3.5:4b`. Its probe reported 137 ms,
3,903 ms for model loading and no VRAM spill. Timings start at draft
delivery or Open and end when the panel finishes. They exclude speech
recognition, preview, app startup and the independent lab assertion.
The first voice request used synthesized English speech through the
Windows recognizer. These are observations from two sessions on one
machine. They do not measure wake-word latency or competing software.

The [lab](../benchmarks/audacity_lab.py) uses a temporary copy of the
installed signed executable and its libraries with
[portable settings](https://manual.audacityteam.org/man/portable_audacity.html).
It omits optional modules, plug-ins and the crash reporter. The harness
handles the specific missing-reporter warning in that copy only. The
installation path is redirected to this copy, foreground and input
history are simulated on an inactive desktop, and menu and tree actions
are real. No project, recording or device change is required.

The installed generic menu fixture also stopped before dispatch on
interruption with zero selections. Upgrading from 0.117.0 preserved
recovery, settings, a routine and a synthetic note through restart and
uninstall. To reproduce, close Audacity and use a Windows lab branch
with the installers, a local router model and the test applications.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed audacity/audacity-pages audacity/intent tree/menu-pages tree/menu-stop pcb/discover
python -B -m benchmarks.windows_upgrade_lab
```

## Opening settings from an app window in 0.117.0

A disposable Windows app exposed a native menu in one layout and a
WPF toolbar in another. The installed panel started from the picked
main window. Under both layouts it opened the owned Preferences dialog,
selected Audio, waited for a second strip of tabs and selected Audio
Buffer Size. A repeat left the selection unchanged. The next request
switched to Audio Devices in the same dialog. These fixed requests used
no model. A separate button named Preferences in the main content was
never pressed.

| Challenge | Observed result |
| --- | --- |
| Preview, or a two-step budget | No focus transfer or dialog |
| Two commands, duplicate command ID, a checked item or two toolbar buttons | No invocation |
| Preferences renamed to Save As with the same ID at final approval | Layout change detected before dispatch |
| Stop at final approval | No command delivered |
| Unexpected dialog caption | No page selection in the unexpected window |

The lab also played synthesized English speech through the Windows
recognizer. “Open preferences to reduce audio latency” resulted in
one local model call to `qwen3.5:4b`. The app opened the buffer-size page. After the
model was released, the fixture renamed that page and moved the setting
to a slider under Hardware. Replay found the slider without changing
its value. No decoy, edit or password control was used.

The router admission probe took 136 ms and the cold model load took
4.23 seconds. No VRAM spill was reported. Neither timing measures the
full voice or navigation request.

These tests used real menus and UI Automation controls on inactive
desktops with simulated foreground transfer and input history. They
cover supported control layouts in a test app. They do not establish
support for a particular workstation or third-party custom menu.
Upgrade from 0.116.0, recovery, restart and uninstall retained a routine,
saved settings and a synthetic note. Reproduce on a Windows lab branch
with both local installers and an available local router model.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/menu-pages tree/menu-bar tree/menu-ai tree/menu-wrong tree/menu-stop tree/menu-toggle tree/menu-duplicate tree/menu-collision tree/menu-bar-duplicate tree/menu-stale
python -B -m benchmarks.windows_upgrade_lab
```

## Named KiCad pages in 0.116.0

The installed Windows app started in Ask with no window selected.
A second process checked the selected item and its parent in the
real English KiCad 10 Preferences dialog after every request.

| Request | Result |
| --- | --- |
| “Where can I change colors” with a named editor | Preview and a three-step budget both left Preferences closed. With permission and four steps available, the app opened Colors under the requested editor. |
| Fixed requests and repeat in both editors | Verified seven destinations in PCB Editor and nine in Schematic Editor, plus a repeat in each. Each editor reused its dialog. No model calls. |
| Toolbars followed by Grids | The navigator ignored the separate tree of toolbar commands and verified Grids under the original editor. |
| “In KiCad PCB Editor, show me where to adjust the spacing between grid lines” | Local `qwen3.5:4b` selected the Grids route. Replay with AI off verified the same selection. One inference across both requests. |
| Search for Colors in a picked dialog without naming a parent | The app detected duplicate names and left Hotkeys selected. |

On the separate picked-window regression path, a single pass from
dispatch to panel completion took 1.16 seconds for Hotkeys and 3.00
seconds for Schematic Editor Colors. Rechecking took 0.37 and 0.31
seconds respectively. Switching branches to the other Colors page
took 4.82 seconds. These samples exclude speech recognition and the
independent observer. They do not measure the named route or a competitor.

The lab used disposable profiles on inactive Windows desktops.
Zira audio went through the speech recognizer. Foreground transfer
and the input clock were simulated. The lab did not exercise physical
input or a live microphone. These checks cover navigation only.
The upgrade from 0.115.0 preserved the previous build, saved preferences,
a routine and a synthetic user file through restart and uninstall.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed pcb/named-pages schematic/named-pages pcb/named-page-ai pcb/discover schematic/tree
python -B -m benchmarks.windows_upgrade_lab
```

## Nested settings tabs in 0.115.0

The installed Windows panel received “Where can I reduce audio latency?”
as synthesized English speech. With AI off, the request stayed in preview.
With AI and automatic opening enabled, the local router chose the buffer
size topic. The cursor selected Audio, waited for a delayed tab strip and
selected Audio Buffer Size. The test app then renamed that page to Routing
and moved the setting to a slider under Hardware. With AI released, Replay
found the new page. The two requests made one model call in total.

In that run the app selected `qwen3.5:4b` from local inventory. The smoke
probe took 148 ms, the cold load took 3.99 seconds and no VRAM spill was
reported. These are model admission measurements. They exclude speech,
the user's request and UI navigation.

| Independent fixture check | Installed result |
| --- | --- |
| Fourteen requests with AI off | Sixteen tab selections and one delayed load. No change to the slider, edit or password box, no button action and no visit to the Security tab. |
| Duplicate page names, absent page or exhausted budget | Returned to General in all three cases. With a single move available, exploration never started. |
| Stop after Audio opened | The nested selection and return were both suppressed. |
| Tab renamed during the final approval | Stopped with zero selections after the rename. |
| Same layout labeled Open documents | Both requests were refused before any selection. |
| Sample Rate question on the selected Hardware tab | A separate observer detected one position for a visible, layered, non-activating, mouse-transparent helper window. It disappeared after verification. The slider and page were unchanged. |

All tests used disposable WPF fixtures on inactive desktops with simulated
foreground and input history. The real UI Automation provider performed
each selection. These checks do not establish compatibility with a
particular audio workstation, physical interruption latency or a lead
over other agents. The upgrade from 0.114.0 retained a recovery copy,
settings, a saved routine and a synthetic user note through restart
and uninstall. To repeat on a Windows lab branch, use both installers
and a local router model.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/sheet-intent tree/sheets tree/documents tree/discover tree/navigation tree/ring
python -B -m benchmarks.windows_upgrade_lab
```

## VLC Tools in 0.114.0

On Windows x64, the installed Ask panel opened six destinations in
English VLC 3.0.20 using a blank portable profile on inactive desktops.
No media was loaded and the agent used no language model. A second
observer checked the dialog title and, for multi-page tools, the
visible tab list.

| Request or event | Observed result |
| --- | --- |
| Where can I fix subtitle delay in VLC? | Synchronization page. A second check confirmed the page in place and a conflicting Effects request stopped. |
| Open Effects and Filters | Audio Effects page in the same type of dialog |
| Open Codec Information or Media Information in separate trials | Codec and General respectively |
| Open toolbar editor | Main Toolbar page |
| Open preferences by typing or synthesized speech | Simple Preferences in both cases. “Where are preferences in V L C?” ran with automatic opening enabled. |
| Cancellation at the pointer callback | Zero dialogs and no saved replay |

The production launcher rejected the relocated player. A lab host
then loaded the VLC component from the installed EditorNav binary
against the signed test copy. The lab simulated foreground transfer,
physical input and the pointer callback. The accessibility calls and
dialogs were real. These checks do not establish live focus or overlay
behavior, microphone accuracy, media playback compatibility or a
performance comparison with another product.

The first toolbar trial left a temporary DLL in use during cleanup.
After adding a wait for the lab player to exit, the toolbar, preferences
and cancellation trials completed with cleanup. A separate installer
test upgraded from 0.113.0 and retained the recovery copy, settings,
a saved routine and a test note through restart and uninstall.

To repeat on the Windows lab branch with the two installers and the
supported VLC installation, run the following.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed vlc/sync vlc/player-voice vlc/effects vlc/codec vlc/media vlc/prefs vlc/custom vlc/stop
python -B -m benchmarks.windows_upgrade_lab
```

## VS Code compact menus in 0.113.0

The installed Windows helper made 21 successful destination checks on
inactive desktops. Each trial used a disposable English VS Code profile
with extensions disabled. A separate UI Automation observer checked
the last destination of each request. No model was needed.

| Layout or event | Result |
| --- | --- |
| Window resized to 560 × 650 by the lab with the Activity Bar hidden | Six checks. Search, Problems, Output and Keyboard Shortcuts used More. Repeating Problems and Output left the panel open. |
| Compact menu with visible Activity Bar | Six checks. Problems and Keyboard Shortcuts used Application Menu. Search and Output used visible tabs. Both repeats were verified in place. |
| Hidden Activity Bar with a normal menu | Nine checks. Six missing tabs were reached through View. |
| Two actions available for a three-action path | Stopped before expanding the menu in both compact and narrow profiles. |
| Input timestamp changed at the second pointer overlay | Stopped in the submenu. The observer confirmed the panel stayed closed. The queued Output request never ran. |
| Both menu and Activity Bar hidden | Stopped on the unsupported layout. |

The interruption signal used a simulated change to the input clock.
The overlays, cancellation event, menus and panel controls were real.
The test did not measure physical input latency or cover third-party
menu extensions. A separate upgrade from 0.112.0 retained settings,
a routine, a previous application copy and a test note through restart
and uninstall. To repeat on the Windows lab branch with both installers,
run the following.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed code/layout-narrow code/layout-compact code/layout-stop code/layout-hidden code/layout-minimal
python -B -m benchmarks.windows_upgrade_lab
```

## Windows workspace plans in 0.112.0

The installed app used one routing call for two unfamiliar phrases.
An initial preview with automatic navigation and startup enabled
made zero calls and launched no programs. The user action was the
Run plan button. The lab checked results in disposable Chrome and
VS Code profiles on an inactive Windows desktop.

| Request | Observed destinations | Routing calls |
| --- | --- | ---: |
| Download location in Chrome and files with pending Git edits | Download settings and Source Control both opened | 1 |
| Replay with local AI off | Both views confirmed present | 0 |
| Synthetic speech asking for local changes and compiler warnings | Source Control confirmed, Problems opened | 0 |
| Tab memory use in Chrome and Git changes, in that order in the prompt | Source Control confirmed first, Chrome Task Manager opened last | 0 |

Ollama selected qwen3.5:4b at 2,048 context tokens. The smoke probe
took 136 ms with a 3,610 ms load and no reported VRAM spill. These
figures measure model readiness only. The lab simulated foreground
transitions and the physical input counter. It used the real Windows
speech recognizer with synthesized audio. This trial leaves live
microphone accuracy and comparisons with other agents unmeasured.

An independent disposable installation retained the previous version,
preferences, a saved routine and a test note through upgrade from
0.111.0, restart and uninstall. To repeat with both installers available,
run the following on the Windows lab branch.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-plan
python -B -m benchmarks.windows_upgrade_lab
```

## Windows browser puzzle opening in 0.111.0

The earlier test advanced a counter on each edit. The new offline form
checks the submitted text independently. It tests shape, digit sum,
month, sponsor and the product of Roman numerals. The observer reads
only event counts and numeric labels from the window title.

| Installed panel scenario | Observed result |
| --- | --- |
| Spoken new game, Chrome | One new browser window, 22 character events, reached label 10 |
| Spoken new game, Edge | One new browser window, 22 character events, reached label 10 |
| Password field took focus after the first character, Chrome | One event in the intended editor, zero in the password field, then stopped |
| Stop during entry, Edge | Three characters, no late event in a further 250 ms |
| Existing text in a new editor, Chrome | Zero edits |
| Group in a picked Edge tab | Refused with zero edits |
| Picked writable Chrome edit box | Both incremental and single-edit approaches reached label 10. Undo, cancellation and stale binding checks passed |

All trials used isolated Windows desktops and temporary profiles, with
network access blocked for the test browsers. The panel used synthetic
speech for both spoken requests. The launcher substituted a pinned local
form for the external URL. The browser helper was compiled from installed
sources with the test address and simulated foreground and input checks.
The production helper separately refused the test address on picked tabs.
The group editor produced input events. The ordinary accessibility value
setter changed the document without producing those events.

These checks establish neither compatibility with the live site nor a
game win, real foreground interruption latency or a comparison with
another product. No language model ran. Upgrade from 0.110.0, restart,
recovery and uninstall preserved a saved routine, preferences and test
note in a disposable profile.

To repeat on the Windows lab branch with both installers available, run

```powershell
python -B -m benchmarks.editor_navigation_lab --installed game/chrome-group game/msedge-group game/chrome-decoy game/msedge-interrupt
python -B -m benchmarks.editor_navigation_lab --installed rules/chrome rules/msedge-group game/chrome-occupied
python -B -m benchmarks.windows_upgrade_lab
```

## File Explorer in 0.110.0

The installed panel recognized three synthesized speech requests on an
inactive desktop. The test covered folder shortcuts, an exact filename,
the newest PDF by modification time, the largest video by size, separate
permission checks, cancellation and a tie. A change to a competing file
stopped the request before dispatch. The panel made zero model calls.
The disposable files retained their expected identities, sizes and
timestamps. The audit and critic packet omitted the test paths and names.

The installed native helper prepared a real Windows folder object and
shell item for synthetic data. Both requests stopped on a closed approval
pipe. The panel test replaced the known-folder lookup and simulated
the final Explorer launch and result. A separate process tested sharing
restrictions on a disposable file and folder. These results establish
neither foreground selection in a live Explorer session nor launch latency.

The 0.109.0 to 0.110.0 installer test verified upgrade, restart, the
recovery copy and retention of a synthetic note, preferences and a saved
routine through uninstall in a disposable profile.

To reproduce the panel test on a Windows lab branch with the installer
built, run `python -B -m benchmarks.editor_navigation_lab --installed explorer/navigation`.

## Find a desktop page by purpose in 0.109.0

The installed panel accepted the synthesized question “Where do I switch
from inches to millimeters?” in a disposable WPF settings window. With
local AI off, the question previewed without moving. With AI enabled,
one inference selected the Units topic. The cursor expanded Preferences
and Display, waited for a delayed child and selected Units.

After AI was disabled and released, the first replay found the original
selection. The fixture then selected Overview, put Rulers in the old
location and moved the page to another branch under the new label
Measurement units. Replay selected the new item. The observer checked
numeric selection and expansion events independently. All three requests
together made one model call and activated zero decoy controls.

In this one installed run, the synthetic model probe took 143 ms with
a 3.94 s cold load and reported no VRAM spill. Those are admission
measurements. They exclude speech, the user request and navigation.
The upgrade from 0.108.0, restart, recovery and uninstall checks passed
in an empty test profile with a synthetic note and saved routine.

In KiCad 10, “Where can I change keyboard shortcuts?” opened Preferences
and selected Hotkeys. A repeated question verified the existing selection.
An ambiguous Colors request left Hotkeys selected. A separate observer
checked the selected item. No model was needed.

| Installed KiCad trial | Open Hotkeys | Repeat | Decline ambiguous Colors |
| --- | ---: | ---: | ---: |
| PCB Editor | 1.438 s | 0.401 s | 0.292 s |
| Schematic Editor | 1.030 s | 0.401 s | 0.291 s |

Each cell is one observation from recognized draft or click to panel
completion, excluding the independent inspection. A separate WPF test
also checked a missing page and interruption before final selection.

The labs use inactive Windows desktops, simulated foreground and
input timestamps, synthesized speech, and blank profiles. They do
not establish performance against another product.

On a Windows lab branch with the installer built, run these checks
with an idle GPU and an installed local router for the first command.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed tree/intent
python -B -m benchmarks.editor_navigation_lab --installed tree/discover pcb/discover schematic/discover
python -B -m benchmarks.windows_upgrade_lab
```

## Windows Settings in 0.108.0

The installed panel ran on an inactive desktop. Windows speech recognition
matched three synthesized Zira requests for Sound, Bluetooth and refresh
rate. The Apps picker previewed Home, Sound and Display. The launch
boundary was intercepted for the panel test. That test covered the
Colors dialog, the two automatic permissions separately and together,
cancellation, a substituted URI, and accepted, uncertain and rejected
outcomes. No language model ran.

The installed native helper separately queried the local Settings
registration, rejected an unlisted destination and a query string,
and stopped when its approval pipe closed. A disposable WPF fixture
loaded its UI Automation matcher. The same Sound heading was recognized
twice. Plain text, a matching button, duplicate headings, a disabled
heading, a subheading and the wrong process did not establish a match.

These checks did not open the real Settings app, measure its launch
latency, or establish which pages a particular Windows version exposes.
There is no competitor measurement in this milestone.

The installer upgraded a disposable profile from 0.107.0. Restart and
uninstall preserved the recovery copy, preferences, routine and test
note. The first run stopped at an outdated checkbox label in the test.
The same installer passed after the test used the current label.

To reproduce on a Windows lab branch with the installer built, run
`python -B -m benchmarks.editor_navigation_lab --installed settings/heading settings/navigation`.

## Windows settings trees in 0.107.0

In separate blank KiCad 10 profiles, the installed panel recognized a
synthesized Zira voice asking “Where are the color settings?” With
automatic navigation off, the request previewed. With it on, the
cursor opened Preferences and selected the Colors page belonging to the
picked editor. An independent reader checked the selection and its
parent using the native tree control and Microsoft Active Accessibility.

| One installed trial per editor | PCB Editor | Schematic Editor |
| --- | ---: | ---: |
| From main editor to its Colors page | 4.697 s | 3.445 s |
| Same request with Colors already selected | 0.838 s | 0.562 s |
| Select Display Options in the picked Preferences dialog | 3.151 s | 3.067 s |
| Expand the other editor's branch and select its Colors page | 5.829 s | 5.156 s |

Each time starts at the recognized draft or the Open page click and ends
when the panel finishes. It excludes speech recognition, installation and
independent inspection. These single observations include app loading
within the dialog and may include competition for resources from the
upgrade lab. Neither run called a language model. Both used inactive
desktops and simulated foreground and input-clock observations. No
competitor, user project or live microphone was involved.

The separate WPF fixture reports expansion and selection events. It also
checks a delayed child page, duplicate names, a missing item, a one-move
budget and interruption before the last selection. This fixture selected
the parent when expanding a category. A stop can therefore leave that
category selected. The matching button and editable-field decoys had no
actions. The installer preserved the prior version for recovery and
retained preferences, a saved routine and a synthetic note through an
upgrade from 0.106.0, restart and uninstall.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed pcb/tree schematic/tree tree/navigation
python -B -m benchmarks.windows_upgrade_lab
```

## Windows puzzle editor in 0.106.0

Both installed browsers ran on inactive Windows desktops with temporary
profiles, blocked networking and a simulated foreground and input clock.
The production helper refused the offline page. To test actual writes,
the lab compiled the installed native source with one change to address
validation. That test build accepts only the exact offline form.

| Check | Chrome | Edge |
| --- | --- | --- |
| Advance through synthetic labels 3, 5, 7 and 10 | Passed | Passed |
| Stop at the configured limit, resume, then undo | Passed | Passed |
| Cancel after the first verified edit and undo it | Passed | Passed |
| Reject a changed binding, changed expected text and nonempty start | Passed | Passed |
| Observed changes to the form across the trial | 11 | 11 |
| Calls to a language model | 0 | 0 |

The form advanced on changes to its document. Neither browser emitted
ordinary typing events. Editors that depend on those events may fail to
advance. The installed lab also checked a blank password field and two
fields in Chrome and a group in Edge. All three cases had zero changes.

This form counts edits. It does not evaluate game answers. Separate
unit tests exercise the constraint solver. The live game, real microphone
input, physical cancellation latency and competing products were outside
this trial. There is no live game success or speed claim.

The installer upgraded a disposable 0.105.0 profile, retained the old app
for recovery and kept its settings, saved routine and synthetic note through
restart and uninstall.

In a separate regression check, a synthesized spoken question opened the
browser Task Manager in both Chrome and Edge with automatic navigation
enabled. A second request recognized the existing window. Extensions,
Settings and Privacy opened in both browsers. Downloads opened in Chrome.

```powershell
python -B -m benchmarks.editor_navigation_lab --installed rules/chrome rules/msedge rules/chrome-password rules/msedge-group rules/chrome-multiple
python -B -m benchmarks.windows_upgrade_lab
python -B -m benchmarks.browser_navigation_lab --installed
```

## Saved Windows routines in 0.105.0

The installed Windows build opened Downloads in Chrome and Search and
Problems in VS Code. The lab saved the verified steps under “Morning
setup” and reopened the saved record in a new Ask panel and session.
The installed recognizer accepted a synthesized Zira sample saying
“Run routine Morning setup”. The routine took no model calls.

| Trial | Time from panel dispatch through verification |
| --- | ---: |
| Initial request with both apps closed and startup enabled | 7.681 s |
| Manually confirmed replay with all three destinations already visible | 0.903 s |
| Authorized voice replay after moving to Settings, Explorer and Output | 3.494 s |

Each time is one observation. The clock starts at the Open button or the
recognized voice draft and stops when the panel finishes. It excludes
speech recognition, the independent observer and installer startup. The
lab used disposable profiles on an inactive Windows desktop. A simulated
input clock and foreground handle kept the test away from the live
desktop. No competitor was run in this trial.

With either automatic navigation or the specific routine permission off,
speech only showed a preview. During a separate replay, cancellation
after Chrome prevented the editor steps. Replacing the stored sequence
under the same name also stopped replay before any app action.

The first trial starting on different pages exposed a Chrome accessibility
issue. Chrome reported both the previous Settings page and the current
Downloads page as visible. The old page hung directly from the window.
The fixed verifier checked the document inside the native browser frame,
selected tab and internal address. It issued no second menu command.

An isolated installer upgrade from 0.104.0 to 0.105.0 retained a
synthetic routine. Two successive launches displayed it with automatic
execution off, including after the first launch enabled it. Uninstall
preserved the routine, settings, a test note and the previous release's
recovery copy.

Reproduce with `python -B -m benchmarks.editor_navigation_lab --installed launch/sequence-routines`
on a Windows lab branch with the matching installer.

## Reversible settings in VS Code in 0.104.0

The installed Windows agent used the View → Appearance menu in a real
VS Code window on an inactive desktop. The profile was temporary, sync
and extensions were disabled, and the editor had a generated plain text
document open. The lab supplied a simulated input clock and foreground
handle. A separate observer compared the profile's settings and checked
the document bytes throughout the test.

| Scenario | Result |
| --- | --- |
| Enter, a recognized voice draft and the automatic action path | Only previews appeared, even with automatic navigation enabled. |
| Budget of six menu actions | The request stopped before changing a setting. |
| Hide Minimap, Breadcrumbs and Sticky Scroll individually | Each setting changed, was verified in the reopened menu, and persisted in the test profile. |
| Repeat the same request for each setting | All three reported the existing value and preserved undo. No settings file rewrite. |
| Review and confirm undo for each | All three returned to their previous effective value. |
| Reuse a receipt after restoration or substitute a different identity | Both attempts stopped without writing. |
| Stop after the original menu state was read, before authorization to toggle | No setting was changed. |

There were no model calls or unrelated preference changes. The test
document remained identical. With no active document, an earlier Sticky
Scroll trial left the setting unchanged and returned an unverified result.
Use a text editor tab for this operation.

The initial test profile used a legacy boolean for extension updates.
A separate startup with zero menu actions reproduced VS Code's migration
from `false` to `"off"`. The installed trial began with `"off"` and
checked all unrelated settings for equality. The offline upgrade from
0.103.0 retained the recovery copy and preferences. Uninstall preserved
the synthetic user note and settings. The trial did not test a live
microphone, synced profiles or foreground transfer on a personal desktop.

## Direct navigation from plain English in 0.103.0

The Windows installer was tested in temporary profiles. The same request,
“Open the tab where I can make things bigger”, was the first active search
on the same four-page WPF fixture in both trials. The panel had a connection
to the fixture and AI was permitted. Both runs verified the page containing
Zoom in after three selections. Neither invoked a control.

| Windows build | Time from request to verified page | Local model calls |
| --- | ---: | ---: |
| 0.102.0 | 7,987 ms | 1, including cold startup and probe |
| 0.103.0 | 1,436 ms | 0 |

This comparison uses one observation per build. It measures avoiding an
inference call for a recognized request. Model generation speed and the
time to switch real foreground windows were outside this comparison.
An unfamiliar variant, “magnify the active illustration”, required
opt-in and one local call to `qwen3.5:4b` at 2,048 tokens with no reported
VRAM spill. The direct trial verified eight openings and reviewed undos,
five returns after unsuccessful searches, reordered replay, stopping
between selections and refusal after a stale undo preview.

On inactive desktops, synthetic Windows Zira speech initiated two
cross-app trials with actual Chrome and VS Code windows. Each previewed
the recognized tools. Startup and automatic execution were granted
separately. The first opened Chrome's Download settings and VS Code
Problems. The second opened Download settings and Source Control with
the Activity Bar hidden. VS Code used the View menu once, then recognized
the open view during replay. Further requests verified Source Control →
Problems, Explorer → Problems and Chrome Task Manager. Neither trial used
a model. These trials simulated the focus handoff and used blank profiles.
They make no claim about live microphone accuracy or other assistants.
The offline update from 0.102.0 kept the saved preferences and prior
version for recovery. Restart and uninstall preserved the test note.

## Finding tabs in a Windows app in 0.102.0

The installed build worked against an offscreen four-page WPF fixture.
Windows UI Automation performed the selections. A separate counter in
the fixture reported the active page, selection changes and any activated
controls. The lab replaced the foreground handoff so the fixture never
took focus. It retained the physical input clock and stop event.

| Request or event | Observed result |
| --- | --- |
| Playback by header, Monitor button, Mute checkbox, Landscape radio button, Zoom in button | All five selected the expected page. Each reviewed undo returned to General. No model call, button press, toggle or edit. |
| Duplicate, missing, password, editable and disabled targets | All five searches returned to General. A three-move budget prevented a four-move search from starting. |
| Stop before the second selection | One selection occurred. No subsequent move or return. |
| Renamed or replaced header, renamed header after undo preview | All three requests stopped before dispatch. |
| “Open the tab where I can make things bigger” | With AI off, no move. With AI on, one local interpretation found the page with Zoom in. |
| Move the matching page from fourth to second after undo | Replay found it in second position without inference. A repeat made no further move. |

The five explicit requests took 138–780 ms each in this single run after
the bridge had started. The cold AI request took 7.99 s including startup,
the probe and three selections. Ollama reported a 3.16 s load, a 135 ms
schema probe and no VRAM spill for `qwen3.5:4b` at 2,048 tokens. Exact
replay took 375 ms with one selection. These are individual observations
with different paths. They do not measure real focus transfer, live speech,
other applications or either competitor.

The installer upgraded 0.101.0 to 0.102.0 in a disposable profile.
Restart retained preferences. Uninstall preserved the recovery copy,
settings and a synthetic user note.

## Opening documentation and an editor together in 0.101.0

The Windows installer ran in a temporary profile. The lab used inactive
desktops, disposable Chrome, Edge and VS Code profiles, synthetic Windows
Zira speech and simulated foreground signals. Both browsers used local
pages. A loopback server recorded requests and a second observer
checked the editor view.

| Scenario | Observed behavior |
| --- | --- |
| Select a page and companion tool in the dark Docs view | The panel previewed the selected browser and tool without starting either app, even with automatic permissions enabled. |
| Spoken request for Python debugging in VS Code with docs in Chrome | Neither permission alone started the task. A three-action budget prevented both cold starts. With sufficient budget and both grants the agent verified the guide, then opened Run and Debug. |
| Stop after the verified browser step | The editor received no focus request or action. |
| Ask how to use breakpoints for Python with the Activity Bar hidden | One local model call chose Python debugging over general debugging. The cursor opened the view through the View menu. Replay required no new tab, startup, menu opening or model call. |
| Ask about handling Python errors | With AI off there was no model call or browser startup. With AI enabled the agent navigated to the Errors and Exceptions chapter. |
| Repeat a matching topic in Edge | The selected page was reused. The site received one visit across both requests. |
| Correct address with unrelated title, or matching title after redirect | Neither satisfied verification. A repeat at the mismatched address made no new request. |

Both AI scenarios used local `qwen3.5:4b`, a 2,048-token context and no
reported VRAM spill. The explicit voice route needed no model. The
catalog tests exercise the 68 chapter mappings across 11 guides.
Browser checks use synthetic pages and cover a sample of those mappings.
They do not establish current live-site behavior, microphone accuracy,
performance on arbitrary applications or an advantage over competitors.

The offline upgrade from 0.100.0 retained settings, restarted and left
a recovery copy. Uninstall preserved the synthetic note and settings.

## Following documentation links in 0.100.0

The installed Windows build ran in Chrome and Edge on separate inactive
desktops with temporary browser profiles. Both browsers opened the same
local test pages. The test used synthetic Windows Zira speech, simulated
foreground signals, real browser accessibility controls and an independent
check of the selected page title and requests to the loopback server.

| Request or condition | Observed in both browsers |
| --- | --- |
| Voice request for Python docs and Tutorial | Preview made no request. With both permissions enabled, the browser started and opened two tabs. |
| Continue from Tutorial | The phrase “Control Flow Tools” opened the corresponding chapter. |
| Open the guide and follow both links in one typed request | All three addresses opened in order. |
| Different guide, ambiguous title or self-link | No further address was sent. |
| Stop after finding a matching link | No handoff followed cancellation. |
| Unexpected redirect to another chapter within the guide | The cursor reported an unverified visit and stopped the sequence. |

The test pages included lookalike origins, links outside the guide,
duplicate links, a password field, a hidden link and unsupported paths.
No model was loaded. The trials cover browser behavior on fixtures.
Public sites, microphone accuracy, real foreground changes and competing
products were outside this check.

## Recovering a missing VS Code tab in 0.99.0

On a private Windows desktop, the installed panel recognized a synthetic
Windows Zira request to show where downloads go in Chrome and show local
changes in VS Code. Both apps started in disposable profiles. VS Code's
Activity Bar was hidden. One local `qwen3.5:4b` call selected Downloads
settings and Source Control. The admitted model used a 2,048-token
context with no reported VRAM spill. The cursor used the View menu
once. Replay reused the existing windows, recognized Source Control as
open and made no second model call.

The hidden-bar test verified Search, Explorer, Source Control and Run
and Debug in one request. A repeat left Run and Debug open. The next
request verified Extensions, Problems, Output and Search. The helper
used the View menu for six missing sidebar tabs across these requests.
The observer checked the final sidebar title and a control specific to
the view. A one-action limit stopped the initial Search request before
menu expansion.

| Other installed profiles | Observation |
| --- | --- |
| Activity Bar at the top or bottom | The same nine checks passed in both layouts. Each needed the View menu once for a missing sidebar tab. |
| Problems and Keyboard Shortcuts remapped to Ctrl+Alt+F9 and Ctrl+Alt+F10 | Problems, Output and Keyboard Shortcuts opened in sequence. |
| Both bars hidden | The helper reported an unavailable layout and stopped before the next view. |

Use `python -m benchmarks.editor_navigation_lab --installed launch/sequence-recover code/layout-hidden`
on the Windows lab branch with the matching installer. These tests use
real accessibility providers with simulated foreground and physical
input timestamps. Extensions are disabled in the empty editor profiles.
The results do not establish compatibility with custom extensions,
every layout, microphone input or other versions of VS Code.

## Planning across Windows apps in 0.98.0

The installed panel recognized synthetic Windows Zira speech asking
“Show me where downloads go in Chrome then show me compiler warnings
in VS Code”. The test enabled local AI, automatic navigation and app
startup in a disposable profile. The role selector admitted
`qwen3.5:4b` at 2,048 tokens of context with no reported VRAM spill.

| Request | Model selections in one call | Verified destinations |
| --- | ---: | --- |
| Spoken two-app request | 2 | Chrome Downloads settings, VS Code Problems |
| Replay the same tools | 0 calls | Same two views in the existing windows |
| Files with unstaged changes, then compiler warnings | 2 | VS Code Source Control, then Problems |
| Which tabs use the most memory | 1 | Chrome Task Manager |

Run `python -m benchmarks.editor_navigation_lab --installed launch/sequence-goals`
on a Windows lab branch with the matching installer. The test uses
signed apps and UI Automation on an inactive desktop. It simulates
foreground transfer and the input clock. An independent observer
checks the Chrome window titles and selected VS Code views.
This checks a specific workflow. It does not measure microphone accuracy,
determine whether every paraphrase works or compare competitor products.

## One-command Sudoku in 0.97.0

On Windows x64 the installed panel heard a synthesized Windows Zira
command to open and solve Sudoku in Chrome or Edge. Both startup and
puzzle permissions were required before the voice draft could act.
Each browser used a disposable profile on a private desktop with
external browsing blocked. The lab simulated foreground transfer.
Real window selection, signed executable checks, UI Automation reads
and writes, board recognition, solving and undo remained enabled.

| Installed test | Chrome | Edge |
| --- | ---: | ---: |
| Cold start, fill 51 cells and verify | 3,382 ms | 2,914 ms |
| Fill 51 cells in a picked window | 2,288 ms | 2,291 ms |

Each timing is one observation from the recognized command to the
panel result. The timer excludes speech recognition and the separate
observer that compared the entire grid with the expected solution.
The second board used a different set of starting digits. The cursor
refused to choose between two windows by browser name and continued
on the remembered board without touching the first one. A third launch
substituted a different valid sheet and received no edits.

Both routes stopped at the eight-cell boundary when the fixture
signalled Stop. Undo restored the exact starting entries. A modified
sheet containing a password field was rejected. These tests used
local, script-free puzzles. They do not establish performance on a live
website, arbitrary puzzle types, physical interruption or other agents.

A separate 0.96.1 to 0.97.0 upgrade preserved settings, recovery files
and a synthetic note through restart and uninstall. Automatic Sudoku
permission was off on restart.

```powershell
python -m benchmarks.editor_navigation_lab --installed launch/puzzle-chrome launch/puzzle-msedge
python -m benchmarks.sudoku_lab --installed
python -m benchmarks.windows_upgrade_lab
```

## Windows runtime check in 0.96.1

The installed runtime passed 17 browser unit tests and 11 model
transport tests. Model replies came from paired local sockets.
The new regression case holds the clock at 1,024 seconds, where adding
and subtracting 0.2 seconds can slightly exceed the original limit.
Cleanup now caps the connection timeout at both configured limits and
the remaining shared budget. The production configuration uses whole
seconds. The browser code in the two release wheels was identical.
The browser timings below are from 0.96.0.

## Search and open in 0.96.0

The Windows installer ran on a private desktop with fresh Chrome
and Edge profiles. External browsing was blocked. The harness checked
each generated provider address and substituted a loopback test page.
A local request log and the final browser title provided independent
checks of the two tab transitions. The test simulated foreground
transfer and used no model.

Each number is one observation in milliseconds from invoking **Search
and open** to the panel reporting **Result opened** in a running
browser. This includes UI Automation verification of both new tabs.
It excludes human review, browser startup and real network delays.

| Visible result requested | Chrome | Edge |
| --- | ---: | ---: |
| Second distinct video | 1410 | 1404 |
| First question | 1416 | 4455 |
| Question containing “slice notation” | 1450 | 1429 |

The fixture included lookalike hosts, a repeated query key, a hidden
link, duplicate targets, a button and unrelated links. A second
title query with two matching IDs left the user on the results page.
Signalling Stop after candidate selection prevented the second address
from being sent. The earlier one-tab cases also passed.

The first run recorded all results but Edge held a temporary database
open during cleanup. The harness now waits for the private browser
process handles before releasing its temporary profile. Both
profiles closed cleanly on repeat. The three repeat times in table
order were 1,419, 1,412 and 1,502 ms in Chrome and 1,438, 1,367 and
1,421 ms in Edge. The slower 4,455 ms observation remains in the table.
These local fixtures do not establish live provider compatibility,
media playback, public search ranking or performance relative to
Skydive or Freefall.

Separate installer tests covered an upgrade from 0.95.0, recovery,
rejection of altered helper and runtime files, uninstall, reinstall
and preservation of test data. The installed control finder cancelled
a stalled menu lookup in 6.1 to 16.7 ms across three synthetic stops.
The same test with interruptible polling disabled took 879 to 953 ms.
These timings start at a software stop event and exclude hardware
input detection.

```powershell
python -m benchmarks.editor_navigation_lab --installed web/chrome web/msedge
python -m benchmarks.windows_upgrade_lab
python -m benchmarks.windows_setup_lab 430e52c9ae6ad00521c01dfcb1649e05c0106ea63da42a599dbf8ebf868b8ff6
```

## Website visits in 0.95.0

The installed Windows x64 build passed the same cases in Chrome and
Edge. Each ran in a disposable profile on a private desktop. The test
checked the generated HTTPS address, substituted a loopback address,
and independently checked page requests and browser titles. The
production helper checked the tab strip and native document address.
External browsing was blocked. Speech used Windows Zira and the
foreground input clock was simulated.

| Request or interruption | Result in each browser |
| --- | --- |
| Spoken “Open GitHub” with the browser name | Preview with website permission off. With permission on, refused cold startup until startup permission was also on. Opened one verified tab. |
| Typed YouTube search | Showed the query for review. One click sent it once and opened one verified tab. |
| Stop during foreground transfer | No address sent. |
| Switch to missing Reddit tab | Picking a window cleared automatic consent. No site was contacted before clicking the fallback. The click opened one verified tab. |
| Two redirects | A different product path and an altered Bing query both remained unverified. Neither caused another submission. |

No model was invoked for these requests. The speech catalog includes
48 site names per browser. The phrase count limit is 2,176, with the
existing 72 KiB total and 80 characters per phrase. Only GitHub was
tested with synthesized speech for this feature. These tests did not
exercise public HTTPS, provider-specific redirects, live microphone
input, existing user profiles or other agents.

An isolated upgrade from 0.94.0 retained the previous version, a test
note and settings through restart and uninstall. The new website
permission required fresh opt-in on restart.

The separate browser tool test opened Task Manager via synthesized
speech in both browsers. Repeating the request found the existing
window. Extensions, Settings and Privacy also opened in each browser,
and Chrome opened Downloads.

Run on a Windows lab branch with the checksum-pinned installers.

```powershell
python -m benchmarks.editor_navigation_lab --installed web/chrome web/msedge
python -m benchmarks.windows_upgrade_lab
python -m benchmarks.browser_navigation_lab --installed
```

## Browser tab selection in 0.94.0

The installed Windows build passed these checks in both Chrome and
Edge. Each browser used a blank profile, an isolated desktop and five
local pages with blocked external networking. The lab supplied synthetic
Windows Zira speech and simulated foreground handoff. It checked the
browser window title independently of the helper's UI Automation checks.

| Case | Observed result |
| --- | --- |
| Named request | “Switch to GitHub tab in Chrome” or its Edge equivalent stayed in preview until the Enter and voice permission was enabled. The matching tab became active. |
| Picked window | Reconnection cleared automatic permission. Spoken “Switch to GitHub tab” produced a draft. Typed title words switched the tab. |
| Ambiguous and missing matches | Two project tabs caused a refusal. A decoy tab inside the webpage did not qualify. Both checks left the original tab active. |
| Undo | The original tab was restored after a named switch and after a picked switch. Repeating a matching request kept the undo available. Opening Extensions invalidated the earlier undo. |
| Stop | Signaling the native cancellation event after a match and before selection left the starting tab active. |

The local voice catalog includes 40 title phrases per browser. Only
the GitHub variants were checked with synthesized speech in this lab.
These checks do not measure live microphone accuracy, physical input
latency, web service identity or performance against other agents.

An isolated 0.93.0 to 0.94.0 installer upgrade retained preferences,
the previous build and a synthetic note through restart and uninstall.
Automatic navigation and startup both required fresh opt-in on restart.
In a separate trial both browsers opened Task Manager from synthetic
speech, recognized that it was already open on repeat, then opened
Extensions, Settings and Privacy. Chrome also opened Downloads.

Run the tests on a Windows lab branch with the checksum-pinned installers.

```powershell
python -m benchmarks.tab_title_lab --installed
python -m benchmarks.browser_navigation_lab --installed
python -m benchmarks.windows_upgrade_lab
```

## Windows ribbon navigation in 0.93.0

The test host loaded the installed editor helper on private non-input
desktops. It exposed a WPF ribbon and independent controls, including
a password box and a button with the same name as a ribbon menu.
The host observed the selected tab, open dropdowns and item clicks.

| Check | Result |
| --- | --- |
| Tabs | Recognized the existing Home tab, selected Insert then Layout, and rejected a stale expected tab. |
| Dropdowns | Opened Margins, Conditional Formatting and Slide Size. A repeated Margins request left it open. Zero item clicks. |
| Guards | Stopped on cancellation, selection change during pointing, duplicate tabs, a disabled control, wrong app and unrecognized routes. |
| Speech | Synthetic Windows Zira audio resolved three named Office requests to the expected app and menu IDs. |

Unit tests cover the mapping of all 26 tabs and 18 dropdowns. The
fixture exercises representative UI Automation paths and uses a pointer
observer. It does not exercise Office startup, native Office controls,
window discovery or foreground transfer. No personal document was opened.
The installed upgrade from 0.92.0 retained settings and a synthetic note
through restart and removal. A recovery copy of 0.92.0 remained available.

Separate regression checks with temporary Chrome and VS Code profiles
and simulated focus confirmed that the spoken Chrome Task Manager
question opened the actual task list and a spoken two-app request kept
its startup permission check. No competing product was timed.

Reproduce on a Windows lab branch with both checksum-pinned installers.

```powershell
python -m benchmarks.editor_navigation_lab --installed office/tabs office/menus office/guards office/voice
python -m benchmarks.editor_navigation_lab --installed launch/chrome launch/sequence-voice
python -m benchmarks.windows_upgrade_lab
```

## Multi-app requests in 0.92.0

The installed Windows build passed four trials on private desktops.
The lab starts Chrome and VS Code with disposable profiles, substitutes
the foreground transfer and input clock, and supplies synthesized speech.
It uses the actual executable checks, panel, window selection, UI Automation
and menu actions. It does not establish that Windows will grant foreground
access on a particular interactive desktop.

| Trial | Observed result |
| --- | --- |
| Cold start and reuse | Opened Chrome Downloads, then VS Code Search and Problems. A fresh request reused both windows in reverse order and finished in Chrome Task Manager. |
| Stop between programs | Stop after verified Chrome Downloads prevented VS Code startup. |
| Spoken pair | “Open Chrome and Visual Studio Code” stayed in preview until startup was enabled, then opened both programs. The shorter “VS Code” in this pair was rejected in a separate synthetic test. |
| Local planning and replay | Qwen3.5 4B chose Keyboard Shortcuts for the second app. A separate observer checked the keybindings view. Replaying the resolved request succeeded with the model call disabled. |

The upgrade check verified 0.91.0 to 0.92.0, restart, settings retention,
recovery and uninstall in a disposable profile. These are functional
checks. No competitor was run. To reproduce on a Windows lab branch,
use the checksum-pinned installers. The last command also needs an
eligible local Ollama model. Downloads are disabled.

```powershell
python -m benchmarks.editor_navigation_lab --installed launch/sequence launch/sequence-stop launch/sequence-voice
python -m benchmarks.windows_upgrade_lab
python -m benchmarks.editor_navigation_lab --installed launch/sequence-ai
```

## Chrome appearance in 0.91.0

Run `python -m benchmarks.chrome_appearance_lab --installed` on a Windows
lab branch with the checksum-pinned installer. This uses the installed
Ask panel and Chrome in two disposable offline profiles on separate
private desktops. The test supplies a voice draft directly and simulates
the foreground input clock. It tests neither microphone accuracy nor
delivery of hardware input.

The starting page imitates the Settings title. A separate UI Automation
reader checks the internal Chrome address and the actual control values.
The test covers the three bookmarks bar states, Home button, tab groups
and Ctrl+Tab. It checks the manual approval boundary, an already-matching
request, restoration and refusal of a stale undo after another change.
The last read must match the starting preferences. These trials use no
model, browser extension or competitor software.

The installed build verified four changes at 940 × 720 and three at
1440 × 900. Both profiles ended with their original preferences. The
narrow-window trial rejected a stale undo. A separate upgrade from
0.90.0 kept the prior build recoverable and preserved settings and a
synthetic user note through restart and uninstall.

## Windows application startup in 0.90.0

Run the startup trials from a Windows lab branch with the checksum-pinned
installer. The last command needs a local model. Downloads are disabled.

```powershell
python -m benchmarks.editor_navigation_lab --installed launch/app launch/chrome launch/msedge launch/code launch/pcbnew launch/eeschema launch/stop
python -m benchmarks.windows_upgrade_lab
python -m benchmarks.named_window_lab
python -m benchmarks.editor_navigation_lab --installed launch/ai
```

Each startup trial starts without a matching window on a private desktop.
The app selects and verifies the executable and requests a process with
no arguments. The lab checks the request, substitutes a private desktop
and disposable application profiles at process creation and simulates
foreground and input events. The Windows processes, accessibility trees,
menu actions and result checks are real. The KiCad trials first initialize
their disposable settings. Speech uses synthesized samples.

All eight installed trials passed. Chrome opened from a spoken request,
and a second request reused that window. Another Chrome run opened Task
Manager. Edge opened Privacy. VS Code selected Search and then Problems.
KiCad opened Board Statistics and the Electrical Rules Checker in their
respective editors. Stop immediately after Chrome startup prevented
the requested menu action. In the last trial the local `qwen3.5:4b`
router selected Keyboard Shortcuts before VS Code started. A separate
observer verified that the editor displayed the keybindings.

The file identity check was also exercised separately for all twelve
[catalog entries](setup.md#open-an-application) installed on the development
machine. An identity match alone does not establish that window discovery
or activation works for that app. No live Office, Explorer, VLC or Audacity
window was opened in these trials. Profile restoration, plug-ins,
foreground behavior on a user's desktop and live microphone accuracy
remain outside this test. These are functional checks, with no competitor
latency comparison.

## Windows named requests in 0.89.0

The installed copy resolved a running application without a PID or a
window pick on isolated Windows desktops. Each trial used a fresh profile.

| Application | Request | Observed result |
| --- | --- | --- |
| Chrome and Edge | Where is the task manager in Chrome or Edge, naming one browser per trial | The browser's Task Manager opened. A second request with a manual pick detected it was already open. |
| Chrome and Edge | Two independent profiles of the same browser | Both browsers rejected ambiguous selection and retained both windows. |
| VS Code | Open Search in VS Code then Problems | Verified Search before opening Problems. An independent reader checked the selected Problems tab. |
| VS Code | Open command palette in VS Code | The command input appeared. |
| VS Code | Where can I change the keys for commands in VS Code? | The local `qwen3.5:4b` router chose Keyboard Shortcuts and the observer confirmed the view. |
| KiCad PCB Editor | Open board statistics in KiCad | Board Statistics opened. |
| KiCad Schematic Editor | Open electrical rules checker in KiCad Schematic | The checker opened without starting a check. |

The task manager, command palette and KiCad trials used synthesized
speech. Discovery, executable checks, menu operations and result checks
ran against actual applications. The tests substitute the foreground
transition and last-input clock because the desktops are inactive.
The confirmation layer's click-through behavior and dismissal were tested
offscreen. These runs do not establish foreground transfer on a live
desktop, microphone accuracy or a comparison with a competing product.

To reproduce on a Windows lab branch with the checksum-pinned installer,
run the following. The last line needs an admitted local Ollama model.

```powershell
python -m benchmarks.browser_navigation_lab --installed
python -m benchmarks.named_window_lab
python -m benchmarks.editor_navigation_lab --installed code/named-views code/named-palette pcb/named-stats schematic/named-erc
python -m benchmarks.ink_lab
python -m benchmarks.windows_upgrade_lab
python -m benchmarks.editor_navigation_lab --installed code/named-ai
```

## Windows editor navigation in 0.88.0

The installed app reached all [24 listed editor destinations](setup.md#open-editor-tools)
on private desktops with empty profiles. These included 11 in VS Code,
seven in KiCad PCB Editor and six in KiCad Schematic Editor. The tests
used VS Code 1.143.1 and KiCad 10.0.3 with normal accessibility defaults,
the visible custom menu bar in VS Code and standalone KiCad editors.
The helper verifies each step. A separate observer checks the last view
in each sequence through UI Automation or reads the resulting dialog
title in the blank profile. The lab also checks Preview, Stop between
steps, rejected compound commands and permission reset on disconnect.

Run these from a Windows lab branch with the checksum-pinned installer.
The last command needs an admitted local Ollama model. Pulls are off.

```powershell
python -m benchmarks.editor_navigation_lab --installed code/views code/palette code/codeprefs code/quick code/problems
python -m benchmarks.editor_navigation_lab --installed pcb/stats pcb/viewer pcb/drc pcb/board pcb/hotkeys pcb/preferences pcb/page
python -m benchmarks.editor_navigation_lab --installed schematic/erc schematic/simulator schematic/bus schematic/fields schematic/preferences schematic/page
python -m benchmarks.editor_navigation_lab --installed code/ai
```

The Command Palette, Board Statistics and Electrical Rules Checker
requests use synthesized speech. Direct commands required no inference.
For one unfamiliar question about changing keys for commands in VS Code,
Ollama selected `qwen3.5:4b` and the app opened Keyboard Shortcuts.
The lab simulates the foreground input clock on private desktops. These
checks do not measure recognition from a microphone, physical interrupt
latency, model accuracy or performance relative to other agents.

## Windows Sudoku in 0.87.0

Run `python -m benchmarks.sudoku_lab --installed` on a Windows lab branch
with the checksum-pinned installer. This uses private desktops, synthetic
speech and fresh, offline Chrome and Edge profiles. No browser accessibility
flag is required. An independent UI Automation reader checks all 81 values
against the known solution and starting board. The lab also verifies that
menu access alone cannot fill a puzzle, signals Stop after the first batch,
checks partial undo and rejects altered markup containing a password field.

| Installed app, one offline run per browser | Cells filled | Time | Stop and restore |
| --- | ---: | ---: | --- |
| Chrome | 51 | 2.184 s | Stopped at 8 and restored |
| Edge | 51 | 2.140 s | Stopped at 8 and restored |

The time interval starts at the recognized voice draft and ends when
the panel finishes verifying the grid. It excludes browser launch,
microphone capture, speech recognition and the initial dry run. The
foreground input clock is simulated on the isolated desktop. This is
an offline practice-board check. It does not test a live third-party
page, general puzzle reasoning or relative speed against other products.

## Windows browser navigation in 0.86.0

The installer tests use real Chrome and Edge with disposable profiles,
offline pages and private Windows desktops. Each run begins on a page
imitating a Settings title and controls. The helper must still open the
browser's own Settings page. The test rejects unsupported or oversized
requests before execution, interrupts a pair of actions after the first
and supplies an incorrect prior page to the native helper.

On the installed Chrome build, the local router selected Download settings
for “Where can I choose where to save downloaded files in Chrome?”.
Ollama admitted `qwen3.5:4b` for that request. The direct navigation trials
used no model. This single example does not measure model accuracy.

To reproduce on a Windows lab branch with the checksum-pinned installer,
run these checks from the repository root. Omit `--ai` for deterministic
navigation only.

```powershell
python -m benchmarks.browser_settings_lab --installed --ai
python -m benchmarks.browser_navigation_lab --installed
python -m benchmarks.windows_upgrade_lab
```

The voice test uses synthesized speech with the Windows recognizer.
The private desktop test substitutes the foreground input clock and
signals Stop between actions. These checks do not measure live microphone
recognition, physical interruption latency or competitor performance.

## Windows browser menu guidance in 0.84.1

In [private browser trials](windows-browser-paths-evidence.json) the installed
app drew 11 hints beside the verified toolbar menu and showed 11 text-only
answers in windows without toolbars. Page buttons with the same labels
never received a mark. The lab opened the actual menus independently after
each session to check all paths. The product does not open menus during
these previews. These are English defaults for the tested Windows profiles.

| Browser | First visible hint | Median subsequent hint | Paths |
| --- | ---: | ---: | ---: |
| Chrome | 568 ms | 348 ms | 5 |
| Edge | 589 ms | 363 ms | 6 |

Times include drawing and polling for visibility. The samples cover one
session per layout. No model was needed for these requests.

In the 0.84.0 lab build, one of two synthetic speakers asking about a
Chrome password received an unrelated draft. The draft never executed.
The 0.84.1 offline grammar gives sensitive phrases a rejection path.
Windows David and Zira produced 22 expected guide drafts and 28 refusals,
including the original example and eight additional sensitive requests
per voice. No microphone was used. These results cannot predict recognition
with a real microphone, different accents or background noise.

Use `python -m benchmarks.compare_browser_paths` to check the saved trials.
To repeat in a Windows lab checkout, run
`python -m benchmarks.browser_paths_lab --installed` and
`python -m benchmarks.installed_voice_lab --paths`.

The separate [installed Ask check](windows-ai-841-evidence.json) repeated
all 16 cases from 0.83.1 successfully. The mixed preview median increased
from 111 to 135 ms. The maximum was 1.124 s. Cold model preparation took
3.588 s, including 3.334 s loading and a 132 ms schema probe, with no
reported VRAM spill. Use `python -m benchmarks.windows_installed_ai --score`
to compare the saved runs.

## Windows x64 installer 0.83.1

The [installed Windows trials](browser-tour-831-evidence.json) completed
six visible hints in both Chrome and Edge. Median time to the first warm
hint was 363 ms, down from 547 ms in the earlier 0.83.0 runs. Each build
has only two warm samples. Stop cleared the overlay within 5.305 ms and
simulated input within 1.212 ms in this run. Toolbar-free Chrome showed
no marks. The private desktops used a simulated foreground and input
timestamp. Physical keyboard and mouse latency remain unmeasured.

The [installed Ask trials](windows-ai-831-evidence.json) ran in the
bundled Python runtime with the shipped native helpers. All 16 read-only
previews matched the expected Windows fixture result, including refusal
of a password request, tab closure and a request to run a script.
The harness checked tabs, controls, display options and list filters
without approving any action. It also checked that each fixture stayed
unchanged. The first local router candidate passed its 2,048-token
schema probe in 133 ms with no reported VRAM spill. Cold preparation
took 3.609 s, including 3.336 s load. With the router prepared, preview
latency was 111 ms median and 1.128 s maximum. These times include direct
routes and refusals, so they do not measure inference alone.

Rescore with `python -m benchmarks.compare_browser_tours` and
`python -m benchmarks.windows_installed_ai --score`. To repeat from a
Windows lab checkout, run `python -m benchmarks.browser_tour_lab --installed`
and `python -m benchmarks.windows_installed_ai`. The latter uses synthetic
prompts, offscreen fixture apps and an existing local Ollama model.
The Windows 0.83.0 upgrade test also checked recovery, saved preferences,
restart and retention of a synthetic note after uninstall.

## Shared Windows toolbar lookup after 0.83.0

The [paired source trials](toolbar-pair-evidence.json) compare commit
`96055ef` with a single UI Automation walk for all requested browser
controls. Each hint still rechecks the target, bounds and visibility.
Chrome ran the prior source first, Edge the changed source first.
Each browser used a fresh profile on a private desktop for each build.

| Time in ms | Prior | Shared lookup |
| --- | ---: | ---: |
| First visible hint, cold median (2 per build) | 1645 | 1499 |
| First visible hint, warm median (4 per build) | 449 | 327 |
| Slowest cancellation (4 per build) | 1.697 | 3.245 |

Cold includes helper compilation. Warm combines the second and third
requests in each session. All full tours drew six marks. Stop and simulated
input ended the other requests at hints two and three. Both builds
abstained in toolbar-free Chrome. These small samples suggest a 27% reduction
in warm startup, with a higher observed worst cancellation time.
The source change is separate from the 0.83.0 installer.
Use `python -m benchmarks.toolbar_pair` to rescore or add `--measure`
on a Windows lab branch with the baseline commit available to repeat.

## Browser keyboard comparison in 0.83.0

The [wheel trials](browser-083-evidence.json) repeated the
[original task and scoring protocol](#browser-keyboard-comparison) in
isolated Linux Chromium 142.0.7444.59. All six runs sent the specified
20 arrow keys in order and observed score 88. The medians of three runs
each were **4.253 s** for direct parsing and **4.754 s** with warm local
model review. The model checked the proposed sequence before execution.
The median vote took 508 ms. Cold preparation (3.555 s, including
3.288 s load) was outside the timer. The schema probe took 131 ms with
2,048 context tokens and no reported VRAM spill.

The [published macOS trials](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
took 9.770 s for Skydive and 31.434 s for Freefall. The AI result clears
the five-second win margin against Skydive by just 16 ms, much less than
the 250 ms polling interval. The platforms, input modes, hardware and
review paths differ. This comparison covers one specified sequence in
a lab-only adapter, with no general product ranking.

An independent pointer movement during each of the 19 pauses stopped the
run at exactly the expected key prefix. No cancelled review could be reused.
Time from synthetic injection to cancellation was 0.150 ms median and
0.532 ms maximum. This excludes the delayed check for additional keys.
Rescore with `python -m benchmarks.compare_directions --v083`. Add
`--reference path/to/everyday.json` to verify the pinned public results.

## Browser walkthroughs in 0.83.0

The [recorded trials](browser-tour-evidence.json) asked for six successive
marks on the URL bar, Back, Forward, Reload, Downloads and History. The
installed Windows build used Chrome and Edge on a private desktop. The
Linux wheel used Chromium at two widths under Xvfb. All four completed
the sequence after separate interruptions at hints two and three.
Chrome and Chromium without toolbars showed no hints. Moving Chromium
during hint one stopped both Linux walkthroughs before hint two.

| Platform | Complete runs | Median warm first hint | Max Stop | Max simulated input |
| --- | ---: | ---: | ---: | ---: |
| Windows | 2 | 546.743 ms | 1.612 ms | 3.045 ms |
| Linux X11 | 2 | 714.781 ms | 3.538 ms | 3.693 ms |

First hint includes target validation through observation of the visible
layer. Each hint deliberately stays up for 1.55 seconds. Cancellation
measures from the test signal through return and the overlay check.
Windows simulated the input timestamp and foreground state. Linux used
synthetic pointer movement. These small samples do not measure physical
input latency, model inference or competing products.

Run `python -m benchmarks.compare_browser_tours` to check the evidence.
To collect trials in isolated lab environments, use
`python -m benchmarks.browser_tour_lab --installed` on Windows and
`python3 -m benchmarks.linux_browser_lab --tour` on Linux, repeating
the Linux command with `--wide` and then separately with `--compact`.

## Drawing on browser toolbars in 0.82.9

The [paired annotation trials](browser-marks-evidence.json) used six
single requests in Ask. The tasks underline the URL bar, circle Back,
point to Forward, draw an arrow to Reload, highlight Downloads and
underline History in the named browser. The last two target the menu.
Each version ran on Windows Chrome and Edge and Linux Chromium at
two window widths. Chrome and Chromium also ran without toolbars.
The local pages contained similarly named controls.

| Platform | 0.82.8 page hints | 0.82.9 page hints | Correct native hints | Text only without toolbar | Warm median |
|---|---:|---:|---:|---:|---:|
| Windows | 7 | 0 | 12/12 | 6/6 | 395 ms |
| Linux X11 | 3 | 0 | 12/12 | 6/6 | 358 ms |

Other 0.82.8 cases returned missing or ambiguous. These tests recorded
visual guidance only. Neither build activated a page control. The
timing starts at preview and ends when drawing is observed complete.
Each median uses ten hints after excluding the first query per full
browser. Concurrent installer tests may affect timing.

Windows checks each layer against independently measured toolbar
coordinates, tool geometry and padding at 1.12×. Linux checks window
bounds, input transparency and ink at fixed points on a private Xvfb
display. This covers the listed English requests and layouts in Ask.
Explicit page searches, other browsers and competitor apps are outside
this comparison.

Run `python -m benchmarks.compare_browser_marks` to rescore. For fresh
Windows lab runs use `python -m benchmarks.browser_marks_lab` and repeat
with `--previous`. In an isolated Linux guest run the Chromium lab below
with `--marks` after the layout option. Append `--baseline` for 0.82.8.

## Chromium on Linux X11 in 0.82.8

The [paired wheel runs](linux-browser-evidence.json) used Chromium
142.0.7444.59-r0 on Alpine with an authenticated private Xvfb display,
a separate accessibility bus and a fresh profile for every window.
The fixture has Back, Forward and Reload buttons inside a web toolbar
and two address lookalikes including a password field. The browser
history was seeded in the page to enable both navigation buttons.
No model or input injection was used.

| Six questions per layout | 0.82.7 | 0.82.8 |
|---|---|---|
| 1,000 px window | Four missing, two ambiguous | Six correct hints |
| 1,800 px window | Four missing, two ambiguous | Six correct hints |
| App window without toolbar | Four missing, two page decoys highlighted | Six shortcut answers, no overlays |

The address bar, Back, Forward and Reload have their own rings.
Downloads and History point to the browser menu and show shortcuts
in the panel. The lab verified overlay geometry, ink at both vertical
extremes of each expected ring, an empty X11 input shape and an unchanged
fixture title. The two initial address hints took 632 and 604 ms.
The other ten hints had a median of 374 ms from preview to observed
completed drawing. All twelve disappeared within 2.1 ms of discard.
These are single observations per case on a virtual display.

Run `python3 -m benchmarks.linux_browser_lab` on an unprivileged,
isolated Linux lab branch with Chromium and the X11 test dependencies.
Repeat with `--wide` and `--compact`. Append `--baseline` only for
the 0.82.7 wheel. The layout checks assume the recorded English
browser build at 1× scaling. Other versions, packaged executable
names, themes and Wayland remain unverified. Explicit page-control
searches are separate from these six browser guide questions.

## Browser address bar in Windows 0.82.7

The [installer trials](address-evidence.json) ran Chrome and Edge on
inactive Windows desktops with temporary profiles. A local page contained
its own address field and a password field with a similar label. The
helper searched for the browser's non-editable LocationBarView group
directly under the native toolbar. The lab separately measured the
OmniboxViewViews edit's center and the enclosing group's edges. At this
fixture's scale the overlay's right and bottom edges should extend 631
and 143 pixels beyond the group, allowing two pixels of rounding.

| Request | Full toolbar | No toolbar (Chrome app) | Median to completed hint |
|---|---:|---:|---:|
| Typed, warm | 4/4 hints | 2/2 text | 371 ms |
| Speech, default 520 ms pause | 4/4 hints | 1/1 text | 997 ms |
| Speech, optional 320 ms pause | 4/4 hints | 1/1 text | 707 ms |

Speech timing starts at the last loud frame of paced synthetic audio.
The lab supplied review only for a recognized app and command match.
Typed timing starts at preview after seven other toolbar requests.
The medians exclude text-only cases. Discard at 30, 80 and 140 ms
removed all six animations within 2.908 ms of the discard call.
The page registered no keyboard input, edits or clicks.

Run `python -m benchmarks.address_lab` with the verified installer on
a Windows lab branch to repeat. The regression in `tests/test_app_guide.py`
checks both recorded input modes. These trials omit device latency,
human review and other browser layouts.

## Windows Stop during an animated walkthrough in 0.82.6

The [installed Chrome trials](windows-button-evidence.json) timed the
panel's Stop handler through disappearance of the native overlay window.
Each condition interrupts each of three UIA targets 45 and 105 ms into
drawing, on a private inactive desktop with a fresh Chrome profile.

| Windows installer | Ordinary median (6) | Stalled median (6) | Stalled maximum |
|---|---:|---:|---:|
| 0.82.5 | 12.122 ms | 127.883 ms | 134.463 ms |
| 0.82.6 | 1.568 ms | 1.783 ms | 1.988 ms |

In the stalled trials a synthetic input sampler holds the watcher for
up to 120 ms. All six new overlays disappeared before releasing the
watcher. All six prior overlays waited for the timeout. The walkthrough
callback stays blocked during measurement so its cleanup cannot dismiss
the overlay. Both versions stopped at the requested step, left the page
untouched and completed a fresh walkthrough afterwards.

This measures a direct call to the installed panel handler with roughly
1 ms polling, excluding physical input, event delivery, display refresh
and the time for the Python worker to return. Runs were sequential on
one machine under varying load. These small samples do not establish
latency bounds or a comparison with other products.

On a Windows lab branch with both verified installers present, run
`python -m benchmarks.button_stop_lab --previous` and then
`python -m benchmarks.button_stop_lab`. Run
`python -m benchmarks.compare_button` to rescore the recorded samples.

## Interruption during a Linux batch in 0.82.5

The [paired Chromium trials](browser-pause-evidence.json) interrupt every
pause in the 20-key task from a second X11 connection. Both wheels stopped
at the intended key in all 19 trials. After 250 ms the title, page counter
and trusted key log still matched the expected prefix. All attempts to
reuse a cancelled approval failed.

| Wheel | Pauses | Median cancellation | Longest observed |
|---|---:|---:|---:|
| 0.82.4 | 19 | 3.2392 ms | 5.5357 ms |
| 0.82.5 | 19 | 0.1465 ms | 0.5386 ms |

Timing starts immediately before the separate sender requests synthetic
motion and ends when the batch reports cancellation. Offsets vary from
8 to 24 ms plus scheduling overhead. The app still waits 40 ms inside
a cycle and 800 ms between cycles. During a pause the guard wakes directly
on input, focus changes or socket failure and checks the software stop flag
at intervals of up to 2 ms plus scheduling overhead. It checks ownership
and focus again before dispatch. These measurements cover a local private
Xvfb display, excluding physical device latency and input already in flight.
The numbers are observations, not deadlines.

### Shared browser scenario

The [published results](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
were checked against the pinned Git blob. On Chromium 142.0.7444.59 the
0.82.5 wheel sent all 20 arrows in the specified order and reached score
88 in three direct and three model-reviewed runs. Median time to the first
passing 250 ms poll was **4.254 s direct** and **4.753 s with a warm local
model**. The published macOS observations were 9.770 s for Skydive and
31.434 s for Freefall. The warm median clears the published five-second
tie margin against Skydive by only 17 ms, less than one poll interval.

The model could only veto an independently parsed sequence. The first
configured router passed the JSON check in 138 ms with 2,048 tokens of
context and no reported VRAM spill. Cold preparation took 5.379 s before
the trials and is excluded. Including preparation would change the
comparison. The Linux guest received only a fixed accept or decline answer
from a local Windows host. No other model was needed.

This is a lab-only key adapter with automated review, using the original
offline page on a private display. It tests sequence execution and
interruption. It does not measure puzzle strategy or authorize arbitrary
desktop key injection. Hardware, OS, speech input, approval and startup
differ across products. The [everyday comparison](everyday.md) gives the
broader scope. A separate GTK test of the packaged app verified tab
selection, mixed requests, Undo, Replay and cancellation on motion,
Escape and transient focus loss.

## Spoken browser questions and Linux overlay timing in 0.82.4

The [paced voice traces](spoken-browser-evidence.json) connect Windows
speech recognition to a reviewed Ask preview on the installed builds.
Each normal browser session tests Back, Forward and Refresh with two
synthetic voices and two endpoint settings. Back and Forward have similar
UIA classes and the page includes decoys. The 0.82.4 installer produced
24 correct native hints and six shortcut-only answers in a Chrome app
window without the toolbar. No microphone, model or input injection was
used. In the product the user reviews the draft. The lab supplies that
review only for an exact app and command match.

| Pause after speech | Median to draft | Median to completed hint | Median including speech |
|---|---:|---:|---:|
| 520 ms (default) | 551 ms | 915 ms | 3,167 ms |
| 320 ms | 354 ms | 721 ms | 2,974 ms |

Each row summarizes 12 requests including first use in the 520 ms group.
The first two clocks start at delivery of the final 20 ms frame with RMS
at least 110. The third starts before recognizer launch and includes paced
speech. All exclude synthesis, browser startup, connecting and human review.
These short English prompts do not cover pauses within longer commands.
Earlier trailing-word trials below show why 520 ms remains the default.

The observer uses physical pixels and checks both independently observed
button centers and expected layer edges. For this specific layout the
right edge is 4 + 627 pixels beyond the button, the bottom 3 + 140 pixels
below it, allowing two pixels for rounding. This distinguishes adjacent
buttons even though each transparent window contains all three centers.
The test checks geometry and finished drawing, without capturing pixels.
Six additional software discards during drawing cleared the layer within
5.87 ms and it stayed gone at the recheck 320 ms later. Physical input
and recognition of real speakers require separate tests.

Run `python -m benchmarks.spoken_browser` on a Windows lab branch with the
installer present. Add `--previous` for 0.82.3. Rescore offline with
`python -m benchmarks.compare_spoken_browser`.

### Linux GTK and AT-SPI

Using the two verified wheels on the same private Alpine Xvfb fixture,
three warm Print button rings per speed took the following milliseconds
from request through final draw. Other lab tests ran concurrently.

| Motion | 0.82.3 | 0.82.4 |
|---|---|---|
| Slow | 1021.4, 1009.4, 1023.0 | 484.5, 482.7, 468.9 |
| Standard | 676.2, 679.4, 682.1 | 329.2, 330.3, 332.9 |
| Fast | 365.0, 366.7, 359.7 | 188.4, 185.3, 185.3 |
| Instant | 30.6, 30.4, 30.4 | 36.7, 37.9, 35.5 |

The standard median fell from 679.4 to 330.3 ms. Instant skips animation
and was slightly slower here. Both builds preserved focus, passed one
synthetic click through the layer, rejected covered controls and dismissed
on state changes. GTK warned of a missing theme icon in the guest. This
fixture verified behavior and window shapes, not desktop theme fidelity.
Use `python -m benchmarks.linux_lab --trials 4` in a disposable non-root
Linux lab. The historical build uses the previous motion thresholds.

## Browser navigation and finished drawing in Windows 0.82.3

The [installer traces](browser-navigation-evidence.json) measure from the
request through the helper's finished-drawing signal and a check for the
click-through window. In standard motion, six matching warm menu requests
had a median of **723 ms in 0.82.1 and 389 ms in 0.82.3**. The first
request in each browser took 902 and 950 ms before, 604 and 634 ms after.
The main change is shorter Windows drawing time. Animated control rings
now take 280 ms and following arrows and underlines 240 ms before the
motion multiplier. The animation still runs after the preview returns.
These are small samples on one machine, excluding connection and human
reaction. Other lab work ran concurrently. They do not measure model inference
or monitor refresh.

On a Windows lab branch run `python -m benchmarks.browser_guide_lab --prior`
and then repeat with `--installed`. Each uses a fresh private desktop,
temporary installation and browser profile. The local page builds a
three-entry history and moves to the middle so both directions are available.
It has duplicate page buttons and a password field. The first four requests
alternate Downloads and History. Back, Forward and Refresh follow.

Rows hold review kind, result, preview milliseconds, layer rectangles and
the recognized shortcut. Timings hold completed drawing and subsequent
discard-to-disappearance milliseconds. A null drawing time means the helper
was not asked to show a layer. The lab polls for completion every 10 ms
and disappearance every 2 ms. Discard is a software request, distinct from
physical barge-in. The test records no page data or screen captures.

In the new build all 14 normal-window hints covered the expected native
button centers and stayed above the decoys. All seven toolbar-free requests
returned shortcut text only. The previous build put the Chrome Refresh hint
over the page and failed to identify any of the six new normal-window
shortcuts. Rectangle coverage distinguishes toolbar from page, but cannot
resolve adjacent buttons inside the same layer or prove pixel-level placement.

The unreleased 0.82.2 build exceeded the 64 KiB voice frame limit.
In 0.82.3 both sides enforce 72 KiB, 2,048 phrases and 80 ASCII characters
per phrase. The actual Ask frame has 1,670 phrases and 66,301 payload bytes.
Run `python -m benchmarks.installed_voice_lab --browser` to test the installed
recognizer. David and Zira each supplied six synthetic browser questions
and six unsupported requests. All 12 supported drafts matched and all 12
unsupported requests were declined. No microphone, wake word or real speech
was tested. This measures draft selection only.

## Windows browser menu guidance in 0.82.1

The [installer traces](browser-guide-evidence.json) compare two builds on the
same local HTML fixture. An HTML toolbar contains Downloads, History,
lookalike menu buttons and a password field. In 0.82.0 all six Downloads
overlays covered the page button. In 0.82.1 the eight normal Chrome and
Edge overlays covered the native menu button and excluded the page Downloads
button. All four Chrome app-window questions returned shortcut text without
an overlay when the native toolbar was absent. No input was sent.

To reproduce this historical fixture, use the lab at commit `4e79312`
on a Windows lab branch with both installers present. Run
`python -m benchmarks.browser_guide_lab --prior` and repeat with
`--installed`. Each fresh desktop tests Downloads and History with the app
named and then without it. Rows contain review kind, result, preview time
in milliseconds, overlay rectangles and flags for Ctrl+J and Ctrl+H.
A separate UI Automation query measures the button centers. Rectangle
coverage checks placement, not the exact rendered pixels or menu contents.

For normal windows the first previews took 255 and 295 ms. Subsequent
previews took 72–101 ms. Timing excludes connection and the wait for a
visible overlay. These are single-session observations with no model calls
and do not establish a comparison against other products.

The [ten-task comparison](everyday.md) uses a single 0.68.0 build and
separates the shared browser fixture from substitute apps and workflows.

## Submitting during manual preparation

On the Windows development branch, one source run with a three-second
typing interval submitted Preview while manual preparation was still
running. The local router selected qwen3.5:4b at 2,048 tokens, reported
no spill, and took 3.346 s to load. Its warm synthetic probe took 135 ms.
The suggestion appeared 4.381 s after submission and 7.388 s after
starting preparation. The probe time alone does not measure user wait.

The practice tabs received no selection. The trace showed two synthetic
probes, one route, one release and an empty model list. A separate
offscreen Write test held a simulated probe, cancelled the waiting draft
and checked that the worker released the model without sending the draft.
A fresh request generated one draft and did not save it. Both tests used
a five-second model lifetime to exercise cleanup.

```powershell
python -B -m benchmarks.prepare_lab --ai --typing manual
python -B -m benchmarks.prepare_lab
```

## Preparing again after an idle release

After three seconds of simulated typing, mean wait from Preview to the
suggestion fell from 6.944 s to 4.127 s with **Prepare AI again after idle**
enabled. The 2.817 s saving comes from starting the same work earlier.
Immediate submission offers little overlap. This option defaults to off.

| Windows practice run | Reload on insertion | Preview to result | First insertion to result |
| --- | --- | ---: | ---: |
| 1 | Off | 6.893 s | 9.894 s |
| 2 | On | 4.232 s | 7.241 s |
| 3 | On | 4.022 s | 7.030 s |
| 4 | Off | 6.994 s | 9.998 s |

The [four source runs](idle-prepare-evidence.json) used one synthetic tab
request, an offscreen panel, qwen3.5:4b and 2,048 tokens of context.
The [lab](../benchmarks/prepare_lab.py) sets a five-second keep-alive
for testing. It verifies empty residency and reacquires the model lock
after idle release, before starting each timer. It then checks for two
synthetic probes, one route after submission, a second unload and an
empty model list. The proposed tab was correct in all four runs and the
active tab stayed unchanged. None of the eight loads reported spill.

On an idle Windows lab machine use `python -m benchmarks.prepare_lab --ai
--typing idle-baseline` or replace `idle-baseline` with `idle-overlap`.
Two trials per mode give limited evidence about timing variation.

## Direction and display settings on Windows

The [paired request lab](../benchmarks/display_pairs_lab.py) tests show and
hide requests for ten features plus ten unsupported edits or unsafe commands.
Each model saw the same 30 requests once per version. The baseline was
`f62034c`. The revised interpreter resolves more aliases locally, filters
formatting and selection requests, and constrains the direction when
specified. The model can still abstain. [Recorded trials](display-pairs-evidence.json)
include failures and per-request times.

| Qwen 3.5 | Correct before | Correct after | False proposals before → after | Model calls before → after | Total time before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2B | 19/30 | 30/30 | 4 → 0 | 23 → 7 | 13.53 → 8.71 s |
| 4B | 22/30 | 30/30 | 4 → 0 | 23 → 7 | 14.46 → 8.21 s |

These development timings sum interpretation, including initial model
startup. Both candidates now resolve the earlier spreadsheet boundaries
request. The 2B run still took 6.89 seconds for that cold request.

The [separate preview lab](../benchmarks/display_generalization_lab.py)
used new wording with an offscreen WPF window containing a password field
and duplicate labels. Each candidate correctly proposed all 11 checkbox
changes and declined all six unsupported requests. The lab checked every
proposal against the expected control and direction. No writable review
was issued, and the fixture independently reported zero changes.

| Qwen 3.5 | First AI preview including attachment | Five warm AI previews | Five deterministic previews |
| --- | ---: | ---: | ---: |
| 2B | 7.20 s | 383–413 ms | 92–99 ms |
| 4B | 7.10 s | 464–546 ms | 92–109 ms |

Run `python -m benchmarks.display_pairs_lab` and
`python -m benchmarks.display_generalization_lab` on a Windows lab branch
with Ollama idle. Both use the first two configured candidates sequentially.
These runs used 2,048 tokens and reported no spill. They do not measure
human approval, application, or competing agents. One pass per model
does not establish reliability across apps or arbitrary wording.

## Earlier display intent and safe replay on Windows

Ask now asks whether “Make the spreadsheet cell borders visible” means
gridlines or formatting. Neither action is queued. Case 7 in the
[router lab](../benchmarks/router_cold_lab.py) now expects abstention.
The earlier key below counted gridlines as correct. Scores using these
two keys are not interchangeable.

In [four revised runs](display-intent-evidence.json), all 24 original
requests were resolved locally without Ollama in 2.05–5.83 ms **total**
per run. This covers interpretation only, including 15 routes and nine
abstentions. A separate 25th case, “I need boundaries between the
spreadsheet cells”, exercised cold inference each time.

| Candidate | Before restricting model choices | After | Cold time after |
| --- | --- | --- | --- |
| Qwen 3.5 4B | 2 correct | 2 correct | 5.91–7.43 s |
| Qwen 3.5 2B | 2 wrong suggestions | 2 abstentions | 5.22–6.33 s |

Abstaining avoided an incorrect suggestion but still failed the task.
Each candidate ran alone with a 2,048-token context and no reported spill.
These are development cases, with no competitor runs.

For that 25th request, a separate 4B run using the offscreen UIA fixture
took 6.25 s to present a first review. After undo and model release,
repeat previews took 112, 103 and 94 ms. Each needed fresh approval,
all four undo cycles restored the fixture, and an independent state
change prevented replay.

## Historical replay results before the border clarification

In two Windows source runs after 0.81.0, the first preview of “Make the
spreadsheet cell borders visible” took 7.69–7.76 seconds including model
startup and initial UI Automation attachment. The lab accepted gridlines
for this fixture only. Formatting cell borders is a different operation.
After confirmed undo and model release, six exact repeats took 84–129 ms
(median 95 ms). Timing stops before approval. Both runs refused a repeat
after an independent change. See the [samples](display-replay-evidence.json).

The current lab uses case 25. Run `python -m benchmarks.display_replay_lab` on a Windows lab branch with
Ollama idle. The lab checks the offscreen window before and after every
approval and undo, and blocks model calls during repeats. Only the same
writable connection with AI enabled can reuse the approved wording.
It is held in memory and cleared on disconnect. Each repeat still checks
live state and requires a new review. These measurements cover one request
and a reused accessibility connection, with no competitor measurements.

## Historical Windows display routing after 0.81.0

In [four cold passes](display-routes-evidence.json) on the 24 requests
from [the earlier router lab](../benchmarks/router_cold_lab.py), each pass
matched all 16 destinations and declined the eight unsupported requests.
Only the request about spreadsheet cell borders called Ollama. At that
point the app proposed gridlines for review. The two installed candidates ran one at a time using private
loopback sessions, 2,048 tokens of context and no reported VRAM spill.

| Qwen 3.5 | Prior correct per pass | Current correct per pass | Prior model calls | Current model calls | Current seconds per pass |
| --- | ---: | ---: | ---: | ---: | --- |
| 4B | 23/24 | 24/24 | 6 | 1 | 7.30, 5.94 |
| 2B | 23/24 | 24/24 | 6 | 1 | 5.31, 5.44 |

These are development prompts, with [prior runs](router-cold-evidence.json)
recorded separately. Times sum interpretation including cold inference,
excluding control lookup, review and application. The single inference
still took 5.30–7.30 seconds. Model order remains unchanged. The language
measurements preceded the additional app-name check for explicit VS Code
commands. None of the 24 prompts names VS Code.

The separate [UIA preview lab](../benchmarks/display_routes_lab.py)
ran three times with a read-only connection to a synthetic offscreen
Windows fixture. All 36 previews identified the intended checkbox and
state. All 21 negative checks declined, including an explicit VS Code
request connected to a different executable. No model was called and the
assistant made no changes. The fixture itself sets three inputs before
the final three previews to test the opposite direction.

The first preview per session took 307–332 ms including adapter startup.
The other 33 previews had a median of 100.2 ms and p95 of 119.6 ms.
These timers start at Ask preview and end at the returned proposal.
They exclude app startup, connection, panel rendering and any approval.
Run `python -m benchmarks.display_routes_lab` on a Windows lab checkout.
The fixture does not establish how a specific editor exposes its settings.

## 0.82.0 installer and interruption checks

The [release manifest](SHA256SUMS-0.82.0.txt) identifies the Windows EXE
and Linux wheel in the [recorded trials](installed-082-evidence.json).
The Windows setup window appeared after 1.50 s. The panel appeared in
983 and 843 ms after a 0.29.0 upgrade and 988 ms after reinstall, without
model preparation. The installer ran with only System32 on PATH.

The [direct upgrade test](../benchmarks/windows_upgrade_lab.py) installed
0.81.0 in a fresh temporary profile and upgraded it to 0.82.0. It checked
the recovery copy, byte-for-byte retention of prior settings, both AI
preparation toggles, restart, and preservation of a synthetic note and
preferences after uninstall. The [legacy upgrade test](../benchmarks/windows_setup_lab.py)
also checked refusal of a tampered runtime and a locked profile.

In the installed Windows stalled-menu fixture, cancellation took 16.94,
20.19 and 24.27 ms with polling enabled. The blocking controls took
914, 884 and 866 ms. Clearing an existing hint took 5.96–7.20 ms.
On Linux the wheel ran inside an isolated Alpine guest with a private
X11 display. All 48 simulated interruptions stopped the walkthrough
and removed the overlay. Both motion settings recovered afterward.

| X11 motion | Samples | Median dismissal | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Standard | 24 | 1.48 ms | 2.19 ms | 3.44 ms |
| Instant | 24 | 2.23 ms | 3.45 ms | 4.52 ms |

Windows measures cancellation through provider cleanup. Linux measures
simulated input to overlay disappearance. These trials exclude physical
input hardware and competing products. The Debian package test extracted
the payload with dpkg-deb and launched its desktop entry point in Alpine.
System-wide installation on Debian or Ubuntu remains unverified.

## 0.81.0 packaged interruption checks

The [observations](installed-stop-evidence.json) include the Windows EXE
and Linux wheel hashes from the [distribution manifest](SHA256SUMS-0.81.0.txt).

The installed Windows app used its private runtime and bundled ControlBridge
on an inactive desktop. In the same stalled-menu fixture described below,
stop to refusal took 9.53, 7.59 and 6.54 ms with cancellation polling.
The three blocking control trials took 911, 895 and 842 ms. Both groups
used the same installed build. The test disabled polling only for the
control trials. The six clear-to-disappearance times ranged from 6.1
to 7.1 ms. The panel appeared in 1,021 and 880 ms after the upgrade from
0.29.0 and 1,018 ms after reinstall. These startup samples exclude model
preparation. Run the Windows setup lab with the EXE digest to repeat.

The Linux wheel ran on a private Xvfb display inside the offline Alpine
guest. The [walkthrough lab](../benchmarks/linux_stop.py) simulated pointer
motion, Escape and focus changes at four offsets on each of two steps.
All 48 interruptions dismissed the overlay and prevented further steps.
Both modes completed a fresh walkthrough afterward.

| X11 motion setting | Samples | Median dismissal | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Standard | 24 | 1.46 ms | 1.71 ms | 2.05 ms |
| Instant | 24 | 2.31 ms | 4.70 ms | 10.34 ms |

These are simulated X11 event to layer disappearance times. The Windows
stop test measures a Python cancellation event through provider cleanup.
Neither test measures physical device latency or a competitor.

## Interrupting a stalled Windows accessibility lookup

The [two lab runs](stalled-menu-evidence.json) compare the same Windows
source build with cancellation polling disabled and enabled. Run
`python -m benchmarks.menu_follow_lab --stall` on a Windows lab branch.
The synthetic menu window on a new inactive desktop stops processing
messages for one second. The test clears an existing hint, then starts
another lookup while the window is still stalled.

| Measurement | Samples | Median | Range |
| --- | ---: | ---: | ---: |
| Clear request to layer disappearance | 12 | 7.5 ms | 6.2–8.0 ms |
| Stop to lookup refusal, blocking wait | 6 | 872.6 ms | 853.8–924.3 ms |
| Stop to lookup refusal, interruptible wait | 6 | 18.8 ms | 8.3–29.2 ms |

The timer sets the same cancellation event as the panel after 51, 87
or 124 ms. The interruptible result includes reader process exit and
session cleanup. The fixture stayed alive and reported zero activations
and menu openings. No hint was present after it resumed. A fresh helper
could schedule another preview. The lab samples layer visibility every
5 ms. The measurements exclude physical key detection, panel refresh,
helper compilation, and subsequent reconnection. They cover read-only
control lookup on Windows. They do not time cancellation of a write,
Linux action or model call.

## 0.80.0 installer verification

The [Windows x64 preview](SHA256SUMS-0.80.0.txt) was tested with a
temporary profile and only System32 on PATH. The panel became visible
in 1,002 and 894 ms after upgrading from 0.29.0 and 988 ms after
reinstalling. These three samples measure window visibility, excluding
model preparation. They include neither a user request nor inference.

The installed helper rejected a changed executable. The launcher refused
a modified runtime, and uninstall preserved the test user's data. A
synthetic menu with a View entry and no Appearance submenu, identified
to the guide as Code.exe, returned the default Minimap path marked
“No live match”. The fixture reported zero popups and zero actions.

Windows ran 617 tests with one skip. The packaged wheel ran 617 tests
with two skips in an isolated Alpine guest. The Linux archive, graphical
setup and extracted Debian package passed their fixture checks. A full
system package installation on Debian or Ubuntu remains unverified.

## VS Code menu audit

All [20 guide entries](code-guide-evidence.json) matched the menu metadata
in VS Code 1.143.1 on Windows. The audit compared 15 View entries, two
File entries, Go to File and two Terminal entries. The first Terminal
run flagged a missing binding for Split Terminal. Both entries matched
after adding Ctrl+Shift+5. A separate inspection of View supplied the
bindings for Secondary Side Bar and Reset Zoom.

With the signed editor closed on a Windows lab checkout, run
`python -m benchmarks.code_menu_lab audit-view` and repeat with
`audit-file`, `audit-go` and `audit-terminal`. Each run creates its own
blank profile and expands only menu parents. The audit checks the
label and shortcut together at the requested level, allowing the menu's
ellipsis or checked indicator. It includes disabled and offscreen items.
These results establish menu defaults only. They do not establish
visibility, pointer placement, key dispatch or successful execution.

## Windows submenu guide after 0.80.0

The [submenu trials](code-submenu-evidence.json) use the same editor
as the title-bar tests below. Run `python -m benchmarks.code_menu_lab nested`
with VS Code closed in the Windows lab. Only this mode requests a
maximized window, enables editor accessibility support and uses a separate
UI Automation client to expand View and Appearance before the preview.
It requires a blank profile with a checked Minimap. It never invokes Minimap.

In three runs the accessibility tree included Appearance and a checked
Minimap, both flagged offscreen. The app returned only View as verified.
The test checked the layer bounds against the View target and expected
two-line caption width, then dismissed the layer. It did not read pixels.
Preview to visible layer took 191, 202 and 226 ms, excluding editor startup,
attachment and expansion. The default custom and native trials separately
checked five visible and three unavailable menu roots in total.

In a separate WinForms fixture with visible descendants, the pointer
advanced to Appearance in 285 ms and Minimap in 209 ms. The fixture
recorded zero activations. Live tracking down that path in VS Code
remains unverified. The app never expands menus during these previews.

## VS Code title-bar hints on Windows

The [observations](code-menu-evidence.json) cover VS Code 1.143.1, English
labels, blank profiles, a visible menu bar and a separate inactive desktop.
At 42d4d14 neither title-bar mode produced a hint for any of the four
queries. The revised helper recognizes VS Code's outer workbench menu
and its native menu buttons. Three trials per mode used fresh processes.

| Requested root | Custom title bar | Native title bar |
| --- | --- | --- |
| View | 3 hints | 3 hints |
| File | 3 hints | 3 hints |
| Terminal | 3 unavailable | 3 hints |
| Nonexistent | 3 unavailable | 3 unavailable |

An independent UI Automation client checked which of the three real roots
were visible. All 15 expected hints were drawn. The lab checked the overlay's
right edge against the expected horizontal position and checked that the
vertical span included the menu center. None of the nine unavailable roots
produced a layer. Median preview-to-layer time was 73 ms across visible
roots. The first check in each session took 190–227 ms. Application launch,
attachment, helper compilation and the independent scan precede this timer.
Some runs overlapped other isolated lab checks. Neither submenu expansion
nor activation was attempted. A hidden Terminal entry is a limitation.

To reproduce, close VS Code and use a Windows lab checkout with the signed
per-user build installed. Run `python -m benchmarks.code_menu_lab custom`
and repeat with `native`. The fixture disables GPU rendering and extensions,
requests renderer accessibility and supplies its own blank profile and title.

## Windows menu hints without a native menu handle

Three [source runs](accessible-menu-evidence.json) on separate inactive
Windows desktops used a synthetic WinForms accessibility tree. The form
exposed a menu bar with **View → Appearance → Minimap**, plus a second
Minimap under Tools. Only the fixture made menu rows visible. We checked
the passive overlay's vertical center against each control's independently
reported window bounds within two pixels. The median delay from the
fixture's acknowledgement to the observed pointer update was 143 ms
for Appearance and 218 ms for Minimap.

In each run, hiding Appearance dismissed the hint. Covering the target
with another process showing the same menu also dismissed it. Duplicate
Minimap entries under Appearance were ambiguous. With View hidden, the
Tools entry never received a hint. Activation counts stayed at zero.
The existing native menu test also passed five sequences in each of two
DPI modes. Tests ran concurrently on separate desktops. These timings
measure the synthetic provider and exclude user input time.

Run `python -m benchmarks.menu_follow_lab --accessible` on a Windows lab
branch for the UI Automation case and omit the flag for native menus.
This fixture models nested visible menu items. It does not establish
that a specific Electron build exposes that hierarchy.

## Visual Studio Code guide speech

On the Windows lab branch, `python -m benchmarks.code_speech` tested
the full Ask grammar with the installed David and Zira speech synthesizers.
Each voice produced the correct app and command for all 20 menu questions.
Both declined the same five unsupported inputs, including two wrong-app
questions. [Results in catalog order, followed by refusal cases](code-speech-evidence.json)
cover synthetic PCM and draft interpretation only. The test never opened
VS Code, used the microphone or sent any desktop input. Menu registrations
were checked against the installed resources. Live Electron menu tracking
and custom keybindings were not evaluated.

## Preparing the router while typing in 0.79.0

The [four Windows practice trials](typing-evidence.json) used an
offscreen panel, a private local Ollama process per trial and a fixed
three-second interval from checking **Use local AI** to submitting the
request. The lab also previewed a direct tab command during this interval.
Neither preview moved a tab. Each run verified two synthetic generations,
one inference, an unload and an empty model list after switching AI off.
The 4B router reported no spill on the 6 GiB GPU.

| Order | Prepare on enable | Direct preview | Submit to AI preview | Enable to AI preview |
| --- | --- | ---: | ---: | ---: |
| 1 | Off | 359 ms | 6.811 s | 9.821 s |
| 2 | On | 357 ms | 3.705 s | 6.708 s |
| 3 | On | 369 ms | 3.818 s | 6.823 s |
| 4 | Off | 355 ms | 6.575 s | 9.576 s |

Average wait after submission fell from 6.693 s to 3.761 s. Starting
early overlaps the same load with typing. For a user who submits
immediately, little of the load can overlap. Enabling the feature uses
GPU memory even when the user ultimately submits a direct command.
The first trial overlapped some Linux guest setup. Four observations
cannot establish a general latency distribution.

On a Windows lab branch, use `python -m benchmarks.prepare_lab --ai --typing baseline`
and repeat with `--typing overlap` on an idle installation. The lab
shortens the router keep-alive to five seconds. Without `--ai`, the same
panel checks use a simulated model service.

## Tab and display request interpretation after 0.78.0

The [24 synthetic requests](../benchmarks/router_cold_lab.py) cover six
tab destinations, ten display preferences and eight requests that should
be declined. The [paired observations](router-cold-evidence.json) used
the same Windows machine, first at a0135ff and then after parser changes.
Each pass began with a private local Ollama process on first inference.
The lab selected one configured candidate at a time in 4B, 2B, 2B, 4B
order and closed the session after each pass. No probe reported spill.
Times sum interpretation, including first model use. They exclude desktop
lookup, approval, action and session cleanup.

| Qwen 3.5 | Correct per pass before | Correct per pass after | Seconds before | Seconds after |
| --- | ---: | ---: | ---: | ---: |
| 4B | 17, 17 | 23, 23 | 13.99, 13.48 | 8.62, 7.80 |
| 2B | 16, 16 | 23, 23 | 11.34, 11.47 | 6.96, 6.96 |

The change reduced requests using inference from 20 to six. The first
six tab requests now require no model. The first remaining model call
was case 7 and still took 5.45–6.69 s. All unsupported requests were
declined locally. Case 8 still abstained because the word “code” in a
minimap request trips the sensitive-text screen. The 24 requests informed
the parser changes. These development results alone do not establish that
the smaller model is as accurate on new tasks. The default order is unchanged.

To repeat, use an idle Windows lab checkout with both configured candidates
installed and run `python -m benchmarks.router_cold_lab`. The lab does
not pull weights or interact with desktop apps.

## Shared Chromium task and interruption in 0.78.0

The [six trials and 40 interruptions](browser-078-evidence.json) used
the [0.78.0 wheel](SHA256SUMS-0.78.0.txt) on a private Alpine X11 desktop
with Chromium 142.0.7444.59. AT-SPI identified the document. The lab
adapter checked focus, URL and document state around WebDriver key actions.
All six trials sent the exact requested 20 arrows to the pinned 2048 page,
reached score 88 and passed independent window-title polling every 250 ms.
The general desktop assistant does not expose this lab keyboard adapter.

| Mode | Trial times in seconds | Median |
| --- | --- | ---: |
| Direct | 4.254, 4.254, 4.254 | 4.254 |
| Local model checks the instruction before execution | 10.756, 4.503, 4.753 | 4.753 |

The first AI trial waited 6.532 s for the host response while Ollama
was starting. The other two waits were 335 ms and 574 ms. The host
can start preparing before the guest timer begins. Browser startup,
speech and human review are excluded. Lab approval is automatic.
The [published single macOS runs](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
took 9.770 s for Skydive and 31.434 s for Freefall. Both local medians
were faster on this task. The first AI trial was slower than Skydive.
The AI median clears the five-second tie threshold by just 17 ms,
less than one poll. The machines and input methods differed.

The interruption trials injected XTEST pointer motion inside the guest.
Cancellation timing starts immediately before requesting motion and ends
when the adapter or session reports cancellation.

| Injection point | Trials | Median ms | Maximum ms |
| --- | ---: | ---: | ---: |
| After page verification, before the last check preceding each key | 20 | 0.383 | 0.557 |
| After each key except the last | 19 | 0.328 | 0.545 |
| After the last acknowledgement | 1 | 0.300 | 0.300 |

After 250 ms, the trusted event log, document count and title agreed on
the exact prefix in every trial. Cancelled approvals could not be reused.
This measures synthetic events at known checkpoints. It leaves physical
devices, in-flight commands and competitor stop times unmeasured.

## Windows viewer with local inference in 0.78.0

Three runs of `python -m skyfall bench --native` used fresh private
Ollama processes and the same [20 requests](../skyfall/router.py) on
a 6 GiB GPU. Each selected the first eligible local model, qwen3.5:4b
with a 2,048-token context. All 45 navigation requests matched the
answer key and passed UI Automation verification in the offscreen viewer.
The router abstained on all 15 unsupported requests. The harness only
executes proposals that agree with the answer key.

| Pooled observations | Count | Median | 95th percentile |
| --- | ---: | ---: | ---: |
| Warm routing decision including residency checks | 60 | 300 ms | 343 ms |
| Navigation from request through UI verification | 45 | 303 ms | 533 ms |

The [per-run measurements](router-078-evidence.json) separate the
initial load and JSON check (3.91–4.15 s combined) from the warm JSON
check (142–146 ms). Both happen before the table's timings. The probes
reported no spill and at least 2,293 MiB of sampled free VRAM while
resident. Sampling cannot establish the peak memory usage between reads.
These are repeated fixture measurements, with no voice or competitor
timings. The last two runs overlapped background installer tests.

## Interrupted warm router probes

The [router tests](../tests/test_router.py) simulate a local daemon that
loads the first model successfully, then stops sending bytes partway through
its warm JSON reply. Only the stalled request uses the HTTP transport over
a socket pair. Inventory, model residency and unloading are simulated.
The fixture uses a 100 ms warm limit for fallback and a 1,000 ms limit for
cancellation, with a 3 s transport timeout in both cases.

| Windows fixture, one observation per case | 0.77.1 wheel | 0.78.0 router |
| --- | ---: | ---: |
| Stalled reply, session entry through exit | 3,002.46 ms | 105.94 ms |
| Stop signalled on receipt of warm request, session entry through exit | 3,011.79 ms | 10.21 ms |

The earlier build reported the daemon unavailable in both cases. The new
code verified an empty model list before selecting the second candidate
in the first case and stopped without a retry in the second. A separate
test holds the first model resident and checks that fallback is blocked.
The production warm limit defaults to 1,000 ms. Cold loading, mandatory
eviction and the next candidate have separate timings. These measurements
do not estimate real GPU throughput or end-to-end desktop latency.

## Spoken Windows menu questions and Linux tracking in 0.77.1

The [Windows fixture](../benchmarks/branch_speech.py) used the local David and
Zira voices on an inactive desktop. Each spoke seven supported questions and
eight unsupported requests. The harness forwarded a draft to Preview only
after checking the exact command and ancestors. It verified the menu path,
expected shortcut where specified, a completed click-through overlay, no
pending actions, zero menu openings and zero activations.

| Wheel | Verified hints | Unsupported requests declined | Incorrect drafts |
| --- | ---: | ---: | ---: |
| 0.76.0 | 0/14 | 16/16 | 0 |
| 0.77.0 development build | 14/14 | 11/16 | 5 |
| 0.77.1 | 14/14 | 16/16 | 0 |

The first grammar could mishear a wrong menu as a known one. The revised
grammar lets the recognizer hear command and branch names independently.
Only a complete phrase in the fixed vocabulary can produce a draft. The
samples include two Reset commands in different menus, a nested Wave file
command and unsupported branch combinations. They informed development.
They cannot predict recognition accuracy with other voices or background noise.

In 0.77.1, median time from reviewed Preview to the visible instant-mode
hint was 108.53 ms with a warm helper. Audio was supplied through a private
pipe without real-time pacing. This timing excludes recognition, speech,
wake detection and user review. No microphone was opened. A separate
installed run measured median recognizer readiness of 256.32 ms over four
starts, verified all 24 previous alias samples, declined 12 unsupported
requests and rejected ten malformed grammar frames.

On a separate isolated X11 display, [Geany and Mousepad](../benchmarks/linux_follow_lab.py)
each completed five three-level walkthroughs. Three per editor named the
exact submenu and two used the command alone. The median time to show
the first hint for the three explicit branches was 82.55 ms in Geany
and 74.40 ms in Mousepad. These were warm requests. The harness opened
expandable menus on the private display and checked the pointer position
and empty input shape at each step. It never selected the leaf. Both
editors also passed cancellation before opening the menu.

Run `python -m benchmarks.compare_branch_speech` to validate the
[recorded trials](branch-speech-evidence.json). Reproduction uses
`benchmarks.menu_overlay --speech`, `benchmarks.voice_aliases --menu`
and `benchmarks.linux_menu_lab --editor --follow` with and without
`--mousepad` in their respective labs.

## Choosing the right menu branch in 0.76.0

The [test questions](../benchmarks/branch_lab.py) name a menu or a submenu
in ordinary English. For example, “Where is Open in the Project menu?”
and “Where is Open in the File menu?” have distinct answers in Geany.
Each blank editor had eight valid paths and four deliberately wrong branches
containing a real menu name and a command that exists elsewhere.

| Build or matcher | Correct paths | Correct refusals | Total |
| --- | ---: | ---: | ---: |
| Open Computer Use 0.75.2 | 0/16 | 8/8 | 8/24 |
| Open Computer Use 0.76.0 | 16/16 | 8/8 | 24/24 |
| Freefall matcher, full questions | 10/16 | 4/8 | 14/24 |
| Freefall matcher, command and ancestors only | 13/16 | 0/8 | 13/24 |

Both releases ran in the same isolated Linux guest, with separate Xvfb
displays and fresh profiles. The independent traversal verified each answer
and checked that the layout stayed unchanged. The previous build could use
explicit “menu item under” syntax, which these questions omit. The first
development pass missed Geany's Indent Type submenu. A narrow exception for
menu headings containing the noun Type fixed that case. These are development
examples, with no held-out claim.

For a hit, Ask had to return the full breadcrumb and finish painting a
click-through layer with a nonempty visible region. The timing includes
request parsing, AT-SPI lookup, instant-mode drawing and the shape check.
The median of eight successful requests was 78.52 ms in Geany and 34.34 ms
in Mousepad. First requests took 429 ms and 289 ms respectively. Editor
startup and speech are excluded. No model was requested.

The pinned [Freefall match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received titles, menu roles and ancestor names from the same provider order.
It received credit for the right index or abstention without a drawing
requirement. The compact variant received command words followed by ancestors
from nearest to farthest. This compares target decisions only. The complete
Freefall and Skydive apps were not timed or run here.

In a separate Windows fixture on an inactive desktop, two Mixer requests
returned different shortcuts under View and Tools. A third request found
View → Zoom → Zoom In. Two mismatched branches were declined. The fixture
reported zero menu openings and zero activations.

Run `python -m benchmarks.compare_branches` to score the
[retained evidence](branch-evidence.json). Each Linux row records the
expected index, returned index, both reference indices, draw flag, outcome
and elapsed milliseconds. Use `python -m benchmarks.menu_overlay --branches`
on a Windows lab branch for the native fixture.

## Linux walkthrough dismissal in 0.75.2

The GTK helper now listens for activity on its dedicated X11 connection
between animation frames. It keeps checking for events already buffered
by Xlib on the frame timer. The helper removes the listener before closing
the connection or replacing the hint. Menu tracking keeps its own input
rules so moving the pointer over an expandable menu remains possible.

| Hint | Build | Stops | Median | 95th percentile | Maximum |
| --- | --- | ---: | ---: | ---: | ---: |
| Standard, still drawing | 0.75.1 | 24/24 | 10.41 ms | 15.29 ms | 15.31 ms |
| Standard, still drawing | 0.75.2 | 24/24 | 1.46 ms | 1.92 ms | 2.33 ms |
| Instant, drawing complete | 0.75.1 | 24/24 | 11.27 ms | 16.35 ms | 16.55 ms |
| Instant, drawing complete | 0.75.2 | 24/24 | 2.27 ms | 3.52 ms | 4.90 ms |

The [lab](../benchmarks/linux_stop.py) ran the previous wheel first, then
the new wheel in the same disposable Alpine guest. Each run used a private
Xvfb server, accessibility bus and GTK fixture. The two steps circled Print
and underlined the Grid checkbox. At each step, the harness introduced motion,
Escape or temporary focus loss at offsets of 47, 102, 179 and 232 ms.
It checked the visible shape, empty input region and animation state first.

Timing starts just before sending the event and ends when window enumeration
first observes no visible helper window. The parent stays inside its progress
callback until 25 ms after dismissal. Every trial required a live helper,
latched cancellation, no subsequent step and no change to the selected tab
or Print activation count. Both modes completed a full walkthrough before
and after the interruptions.

Run `python -m benchmarks.compare_linux_stop` to score the
[paired observations](linux-stop-evidence.json). Times include display
round trips and sampling overhead. They cover these synthetic X11 inputs
and offsets only. A blocked GTK thread or slow accessibility provider can
delay dismissal. The test does not measure Wayland, physical display refresh
or the interruption latency of Skydive and Freefall.

## Stopping before a workflow draws its final hint in 0.75.1

After a reviewed tab change, the finder now samples the same input monitor
during control lookup. If the approval expires or the user takes control,
the workflow stops. After scheduling a hint, the workflow checks the window
and completed actions again before offering Replay.

* On Windows, `python -m benchmarks.workflow_lab --hint-stop --evidence`
  used an offscreen WPF fixture. Three runs set the stop event when the UIA
  lookup returned. Each stopped before drawing and restored the first tab
  after a separate Undo review. The stop event was injected in software.
* On Linux, `python -m benchmarks.linux_tabs_lab --trials 1 --evidence`
  ran on an owned Xvfb display with GTK and AT-SPI. Pointer motion, Escape
  and a focus change followed by immediate return each stopped the hint.
  The fixture observed one tab change, zero clicks and a successful reviewed
  Undo in each case. No interrupted workflow offered Replay.
* The offline Chromium lab adds `--final-stop` to the earlier gap sweep.
  Pointer movement at the twentieth acknowledgement left the twenty verified
  keys in place, reported interruption and rejected the consumed approval.

The [recorded events](hint-stop-evidence.json) cover controlled interruption
points. A provider call already
in progress can still finish before cancellation is observed.

## Shared keyboard task and interruption in 0.75.0

The [release observations](browser-release-evidence.json) cover one fixed
20-arrow request on the same pinned OpenSkydive page as the earlier trials.
The SHA-256 checked wheel ran in an isolated Alpine Linux guest with Chromium
142.0.7444.59, AT-SPI and a private Xvfb display. Each mode verified all
20 trusted key events in order and a final score of 88 in three of three runs.

| Mode | Median elapsed |
| --- | ---: |
| Direct | 4.254 s |
| Warm local AI scope check, then direct execution | 4.754 s |
| Skydive, published single macOS run | 9.770 s |
| Freefall, published single macOS run | 31.434 s |

Timing includes automatic confirmation, action guards and title polling
every 250 ms. Browser startup, user review, speech and the separate 3.946 s
cold model probe are excluded. The warm AI margin over Skydive exceeds the
five-second tie threshold by only 16 ms, less than one poll. Different hosts
and small samples limit the comparison to these observations.

In a separate direct run for each of the 19 gaps, the harness injected XTEST
pointer motion immediately after acknowledging a key. From injection request
to cancellation the median was 0.315 ms and maximum 0.486 ms. Each cancelled
review failed a replay attempt with a fresh guard. After 250 ms, the window
title, document count and trusted key log agreed on the exact prefix.
This measures a synthetic event at a checkpoint. Physical input, arbitrary
mid-action timing and competitor interruption latencies remain unmeasured here.

Use the existing isolated direction lab procedure with `--takeover` for the
gap sweep. Score retained observations with
`python -m benchmarks.compare_directions --release`. Pass `--reference`
with the pinned everyday JSON to verify the published results independently.

## Preparing the Windows guide when a window is picked in 0.75.0

After **Ask → Pick window** verifies the selected window, the installed
Windows build starts its read-only helper. The helper checks ownership
while the user prepares a request. On the first guide preview, Ask waits
for readiness and checks for cancellation and a valid connection again
before sending a query. Choosing another adapter or disconnecting closes
the helper. PID-only connections still start the helper on demand.

The [paired runs](guide-startup-evidence.json) repeated the KiCad speech
lab below with two installer builds. All 24 questions per build returned
the expected menu and shortcut and finished drawing a single hint.

| Timing or count | 0.74.1 | 0.75.0 |
| --- | ---: | ---: |
| Median connection, four sessions | 0.26 ms | 15.19 ms |
| Slowest connection | 0.31 ms | 815.38 ms |
| Median first hint after speech, four sessions | 1,173 ms | 921 ms |
| Median sum of connection and first hint after speech | 1,174 ms | 975 ms |
| Slowest sum | 1,808 ms | 1,822 ms |
| Standard hints under one second after speech | 9/12 | 10/12 |
| Instant hints under one second after speech | 10/12 | 12/12 |

The median improved even when charging the connection cost to the first
hint. The slowest combined time increased by 14 ms. Starting the process
can still delay connection. The two first Standard hints took 1,007 and
1,084 ms after speech in the new build. Both Instant first hints completed
in under 840 ms.

Connection time ends when Ask returns from connecting. The sum adds this
interval to the separate last-voiced-frame through finished-hint interval.
It excludes the window picker, fixture setup, speech engine startup,
speech duration and human review. A typed request sent immediately after
connecting may have less time to overlap with startup. The old build ran
first and other package checks overlapped parts of the experiment. Four
sessions per build cannot isolate cache or host load effects.

To repeat, use the KiCad lab prerequisites below with both installers.
Run `python -m benchmarks.kicad_speech` then
`python -m benchmarks.kicad_speech --prepared`. The second run checks that
the same process served every hint and that reconnecting and closing an
unused helper left neither process running. Rescore both builds with
`python -m benchmarks.compare_kicad_speech`.

## From the last spoken word to a KiCad hint in 0.74.1

All 24 requests produced the expected menu path, the live shortcut where
present and one finished click-through overlay. For the shortest time to
the full hint, select **Settings → Cursor & overlays → Instant**, save
and restart. Both modes use the same speech endpoint and review flow.

| Last voiced frame to completed hint | Standard | Instant |
| --- | ---: | ---: |
| Median across 12 requests | 897 ms | 601 ms |
| First request in PCB Editor | 1,818 ms | 832 ms |
| First request in Schematic Editor | 1,186 ms | 894 ms |
| Median of 10 subsequent requests | 889 ms | 597 ms |
| Slowest subsequent request | 967 ms | 650 ms |
| Completed under one second | 10/12 | 12/12 |

Median time from scheduling to confirming the completed drawing was
315 ms with Standard and 4 ms with Instant. The 520 ms silence setting
accounts for most of the remaining delay. First requests include opening
the accessibility bridge. The first PCB Standard request alone took
917 ms from starting preview to scheduling the drawing. The four sessions
ran in a fixed order, with only one first request per combination.
This does not isolate the effect of OS caching or background activity.

The [lab](../benchmarks/kicad_speech.py) used a temporary installation
and four blank KiCad 10.0.3 sessions on inactive Windows desktops.
David and Zira each spoke three questions per editor and mode. The PCB
questions covered the board viewer, search panel and ruler. The schematic
questions covered the sheet tree, wire tool and simulator. A separate
native menu read checked the path and binding before and after each trial.
The lab dismissed each hint and checked that the layer disappeared.

The clock starts when the last 20 ms synthetic PCM frame above 327.68
RMS reaches the local recognizer's input loop. Audio is paced in real
time. The lab checks the draft against the expected command and app
before requesting a read-only preview. Timing ends when the Windows helper
reports a completed drawing and window enumeration confirms one layer.
This excludes microphone latency, recognizer startup, human review time
and display refresh. It does not establish pixel placement, natural speech
accuracy or relative speed against another agent.

Use `python -m benchmarks.compare_kicad_speech` to rescore the
[recorded trials](kicad-speech-evidence.json). Each row's eight offsets
in milliseconds since starting transcription mark first frame, last
voiced frame, final input frame, draft returned, preview requested,
hint scheduled, draw verified and dismissal verified. To repeat the
Windows lab, run `python -m benchmarks.kicad_speech` on a lab branch with
the verified 0.74.1 installer, English speech components and KiCad 10.0.3.

## Spoken guide aliases in 0.74.1

Windows Ask recognizes both the command names and the offline guide's
aliases. The private pipe carries a bounded ASCII phrase list before any
PCM. The bridge validates the list before signaling readiness. It groups
questions that share a verb and app, making “the” optional only for pairs
present in the list. It still requires a full phrase match and returns
only a draft index and confidence. The limits are 2,048 phrases and
65,536 payload bytes, whichever comes first.

| Windows package | Ask phrases | Median ready | New aliases correct | Unsupported declined |
| --- | ---: | ---: | ---: | ---: |
| 0.73.0 | 600 | 242.8 ms | 0/24 | 12/12 |
| 0.74.0, intermediate flat list | 1,238 | 559.2 ms | 24/24 | 12/12 |
| 0.74.1, grouped | 1,238 | 217.0 ms | 24/24 | 12/12 |

Each verified installer ran in a separate temporary profile in version
order. Four starts per version timed helper resolution through readiness
to accept audio, excluding speech and endpointing. Other tests ran on
the host during the measurements. The small sample gives an indication
of startup cost and cannot establish a general speed advantage.

David and Zira synthesized each of 12 new questions and six unsupported
requests per build. The older build abstained on every new question.
Both expanded builds rejected ten invalid grammar frames before readiness.
These trials used no microphone, GPU speech model or live application.
They do not predict accuracy across accents or noisy rooms.

On a Windows lab branch, run `python -m benchmarks.voice_aliases --latest`
with the 0.74.1 installer or omit the flag when all three builds are
available. Use `python -m benchmarks.compare_voice_aliases` to check the
[retained observations](voice-aliases-evidence.json) offline.

## FL Studio menu questions in 0.73.0

On a synthetic offscreen Windows menu, the packaged app answered all 26
questions about the 13 added paths. The median was 95.893 ms and p95 was
109.976 ms from a warm Ask request to its answer. Each path was requested
by title and first alias in [catalog order](../skyfall/app_guide.py).
The [menu lab](../benchmarks/menu_lab.py) substituted the advisory process
name and used real native menus and UI Automation. Wave export had a
remapped shortcut and a duplicate in another branch. The answer used
the binding under File → Export. No menu opened, no command ran and
no model loaded. The timing excludes connection and visible drawing.
This fixture cannot establish whether a particular FL Studio version
exposes those menus.

In a disposable profile, the Windows installer's bundled recognizer
matched all 17 questions from each of two synthetic voices and declined
six unsupported utterances per voice. Synthetic speech omits microphone
noise and natural variations in pronunciation. The Ask vocabulary now
uses all 600 entries allowed by the Windows speech bridge.

See [measurements](fl-studio-evidence.json). Run
`python -m benchmarks.menu_lab` and
`python -m benchmarks.installed_voice_lab --studio` on a Windows lab
branch with the verified installer and English speech components.

## Pointer visibility and caption overlap in 0.72.0

In a disposable Linux guest, we rendered a two-line Print button hint
on a synthetic 600 × 300 display. The 180 × 20 control occupied nine
positions, combining x coordinates 0, 210 and 420 with y coordinates
0, 140 and 280. We counted pixels with nonzero alpha in both the pointer
and the caption, including the shadow. Each row reports the count at
each of the three horizontal positions.

| Button position | 0.71.1 | 0.72.0 |
| --- | ---: | ---: |
| Top | 135 | 0 |
| Middle | 0 | 0 |
| Bottom | 67 | 0 |

For the comparison, render the final frame twice with PyCairo. Suppress
`pointer` for the caption pass and return a deliberately oversized
200-character title from `describe` to suppress the caption for the
pointer pass. The [regression test](../tests/test_linux_ink.py) also
checks that both layers have visible content.

On Windows, `python -m benchmarks.ink_lab` on a lab branch exercises
the native renderer on a 480 × 240 offscreen surface with a negative
horizontal origin. At 100%, 150% and 200% scale, the four corners and
four edge midpoints must retain at least 95% of the center pointer's
pixel count at alpha 200 or higher. The proposed caption rectangle
must have no pointer pixels. These checks cover static render geometry.
They do not establish readability across all fonts, mixed-DPI monitor
transitions or differences with other agents.

The third dismissal trial at each speed suppresses WM_TIMER on the lab
thread after the last frame. Monitored layers must still close within
500 ms when their validity check fails. The original implementation
failed this case. With one outstanding refresh posted to the UI thread,
the four suppressed trials cleared in 15 to 48 ms. This test still pumps
posted messages and cannot guarantee dismissal on a frozen UI thread.

In a separate run of `python -m benchmarks.chrome_lab --moving-stop`,
12 simulated input or focus interruptions on a private Windows desktop
cleared the moving layer in 2.9 to 15.8 ms. Chrome displayed a local
fixture. The measurement starts at the simulated sample change and
excludes hardware input latency.

## Mixer and toolbar lookup in 0.71.1

On a synthetic GTK mixer, 0.71.1 recovered all five missed controls from
the previous build. It matched two abbreviations and three descriptions
of audio settings, reverse playback and export preview. Both builds
declined all twelve negative requests per pass. We ran the same 36
[development cases](../benchmarks/mixer_cases.py) twice per build in
the order 0.70.0, 0.71.1, 0.71.1, 0.70.0.

| Task and resolver | Intended control | Correct refusal | Total correct |
|---|---:|---:|---:|
| Mixer, 0.70.0 | 38/48 | 24/24 | 62/72 |
| Mixer, 0.71.1 | 48/48 | 24/24 | 72/72 |
| Mixer, Freefall matcher | 34/48 | 6/24 | 40/72 |
| Second toolbar, 0.70.0 | 2/13 | 14/14 | 16/27 |
| Second toolbar, 0.71.1 | 13/13 | 14/14 | 27/27 |
| Second toolbar, Freefall matcher | 8/13 | 7/14 | 15/27 |

Mixer median lookup across all decisions fell from 51.92 to 47.35 ms,
and p95 from 422.10 to 354.45 ms. Local inference calls fell from
24 to 10. The 14 paired requests that avoided inference all finished
sooner (median 396.36 to 51.99 ms). Ten were previously misses. For
the four that found the correct control on both builds, the median
fell from 412.60 to 52.59 ms. The private Windows router selected
qwen3.5:4b with 2,048 tokens and no reported GPU spill on all four runs.

The [second toolbar](../benchmarks/transport_cases.py) was written after
packaging 0.71.1 and ran once per build with inference disabled. Median
lookup **rose** from 10.41 to 14.93 ms. The new build scheduled 13
hints and the old build scheduled two. The timing includes refusals,
so it cannot isolate the cost of matching.

The Linux guest verified each scheduled layer's origin, empty input
shape and unchanged focus. Both fixtures reported zero activations.
The clock ends at scheduling or refusal, before independent overlay
checks, and excludes model startup. Host load varied. The
[Freefall match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received identical text and equivalent accessible role, label and geometry.
These are component comparisons on authored fixtures. Neither full
competitor ran here, and the results do not measure FL Studio.

The [Windows lab](../benchmarks/audio_controls.py) verified 14 possible
matches by disabling each intended control and repeating the request.
It declined 16 other requests and recorded zero activations. This
offscreen test uses a lab build of the UIA bridge that disables drawing.
See the [recorded observations](audio-controls-evidence.json) and
[reproduction steps](workflow.md#phrase-lookup-lab).

## Schematic menu guidance in 0.70.0

The Windows installer drew the correct menu hint for **96 of 96** queries
in three blank KiCad Schematic Editor 10.0.3.49839 sessions. Each session
covered 32 commands, alternating names and aliases. Four broad questions
per session returned choices. A request for the PCB differential pair
router stayed in the reference guide. A separate blank PCB Editor session
passed all 24 original paths.

| From Ask preview to confirmed layer | Samples | Median | Slowest |
|---|---:|---:|---:|
| First schematic hint per session | 3 | 287.380 ms | 950.220 ms |
| Later schematic hints | 93 | 19.270 ms | 37.599 ms |

The [private Windows fixture](../benchmarks/kicad_lab.py) used the installed
runtime and bundled helper. It required an exact path and binding, checked
the enabled menu rows independently before and after each lookup, and
observed one click-through layer after drawing. It checked removal before
continuing. No project, model, microphone, command activation or web lookup
was needed. The clock excludes launching and connecting to the blank editor
and the independent menu checks. Motion was instant. These results establish
path accuracy and layer presence, not pixel alignment, translation support,
or comparative speed against another agent.

The [speech test](../benchmarks/installed_voice_lab.py) streamed synthesized
English audio in memory using two Windows voices. All 12 new schematic
questions and 32 earlier guide questions produced the expected editable
drafts. The recognizer declined all 12 negative samples. This small set
does not measure microphone performance or recognition in background noise.

See [installer digests and observations](schematic-evidence.json). On a
Windows lab branch with the verified 0.70.0 installer, run
`python -m benchmarks.installed_menu_lab --schematic` and
`python -m benchmarks.installed_voice_lab --schematic`. The menu test
requires the standalone English editors on the standard KiCad 10.0 path.

## Interruption at the final acknowledgement in 0.69.0

A stop can arrive after the last selection has changed the window. The
previous build reported a successful two-tab batch in the Windows fixture
when its progress callback requested a stop at step two. The new build
checks again after recording verified progress. It discards replay on an
interrupted change and leaves undo available for separate review. Windows
and X11 input monitors reject a second entry into the same guard.

| Packaged wheel test | Final stops | Separate undo restored the fixture | Interrupted route available for replay |
|---|---:|---:|---:|
| Windows UIA tab moves | 3/3 | 3/3 | 0 |
| Windows UIA display settings | 3/3 | 3/3 | 0 |
| Linux AT-SPI tab moves | 9/9 | 9/9 | 0 |

The [Windows lab](../benchmarks/workflow_lab.py) set the stop event from
the last progress callback in an owned offscreen WPF window. The
[Linux lab](../benchmarks/linux_tabs_lab.py) used synthetic pointer motion,
Escape and transient focus changes on a private Xvfb display. Both verified
the actual application state before and after undo. These are correctness
tests. They do not measure hardware latency or establish an advantage
over another product. A stop cannot retract an action already dispatched.

In separate Linux trials after the **first** move, median times from
starting the synthetic input to cancellation returning were 0.454 ms
for motion, 0.477 ms for Escape and 0.452 ms for focus change (three each).
One Windows mid-batch run stopped before the scheduled test event.
The isolated repeat passed all three stops with input checks enabled.
Normal reviewed replay passed on both platforms.

To repeat on a trusted lab branch, run
`python -m benchmarks.workflow_lab --final-stop` on Windows and
`python -m benchmarks.linux_tabs_lab --trials 3` in a disposable Linux
guest with the [lab dependencies](workflow.md). The Linux panel fixture
uses the shipped safety config and sits beside the GTK window to keep
the tested tabs unobscured.

## Reusing the local Ollama connection in 0.68.0

The [Windows router lab](../benchmarks/identity_lab.py) ran verified
wheels in the order 0.67, 0.68, 0.68, 0.67. Each run started a new private
server and used the same 20 synthetic requests. Both builds called
`tags`, `ps`, `generate`, `tags` and `ps` in that order for each decision.
The lab counted HTTP connections and checked the complete sequence.
The new build kept the loopback socket from the probe for all decisions.
It did not cache inventory, model decisions or free-memory samples.

| Warm decisions on the 6 GiB laptop | 0.67.0 | 0.68.0 |
| --- | ---: | ---: |
| Correct | 40/40 | 40/40 |
| Median | 333.3 ms | 275.2 ms |
| p95 | 368.0 ms | 306.5 ms |
| Median outside generation | 69.1 ms | 28.7 ms |
| New connections during 40 decisions | 200 | 0 |

The 17.4% reduction in median latency includes variation in generation
time. All four trials selected qwen3.5:4b with a 2,048-token context,
reported no spill and confirmed an empty model list at exit. Timings
exclude startup, teardown, rendering and interaction with live apps.
See the [recorded rows](connection-evidence.json). Recompute with
`python -m benchmarks.compare_identity --reuse`.

The [offscreen interruption lab](../benchmarks/inference_lab.py) separately
signalled Stop 61–78 ms into a response wait. The cold probe returned
control after 7.62 ms and confirmed empty residency after 4,285 ms.
The three warm requests returned control in 0.52–7.80 ms and confirmed
empty residency in 167–178 ms. This measures a cancellation signal
inside the app. Physical input detection is outside the clock.
The [recorded trials](connection-stop-evidence.json) show one unload
per stop, no repeated task generation and zero fixture activations.
The cold probe stopped before a residency sample, so its spill status is
unknown. A fresh request succeeded after cleanup.

## Local model identity checks in 0.67.0

The [Windows lab](../benchmarks/identity_lab.py) compared two verified wheels
in order 0.66, 0.67, 0.67, 0.66. Each run started a new private Ollama
process, requested the first eligible router and presented the same 20
synthetic page navigation and abstention requests. No desktop actions ran.
The timer covers a warm proposal, including preflight and response checks.
It excludes startup and cleanup. Each column combines two runs per build.

| Measure | 0.66.0 | 0.67.0 |
| --- | ---: | ---: |
| Correct decisions | 40/40 | 40/40 |
| Median proposal | 285.2 ms | 342.6 ms |
| p95 proposal | 323.6 ms | 384.9 ms |
| Median outside the generation call | 20.0 ms | 77.3 ms |

Checking the local manifest and resident model before and after inference
cost 57.4 ms more per median proposal on this laptop. The difference includes
run-to-run variation. Both versions selected qwen3.5:4b with a 2,048-token
context and reported 3,071,289,588 GPU bytes without spill. The lowest
sampled free VRAM was 2,392,141,824 bytes. All four private servers
confirmed empty residency before exit. An earlier development start
reported CPU placement for both compact candidates. The router refused
both, verified eviction and returned no decision. That diagnostic was
outside the four packaged runs. Warm timings do not predict startup success.

See the [raw trials](identity-evidence.json) and
[offline scorer](../benchmarks/compare_identity.py). To repeat a trial on
the Windows lab branch with the matching wheel and installed models, run
`python -m benchmarks.identity_lab 0.67.0` or substitute `0.66.0`.
The lab requires a closed default port and more than 4,600 MiB free on the
single monitored GPU. Replacement and timeout tests use fake services and
socket pairs. No installed model was retagged.

## Offline letter templates in 0.66.0

The [published invitation](https://openskydive.bot/benchmarks-everyday-pages-letter.html)
asks for a short letter with a recipient, weekday, event and time. The
[lab](../benchmarks/letter_lab.py) inserted the identical request into the
open Write panel and chose **Quick draft**. Each of three fresh Linux
profiles ran the invitation once with Writer closed, three more times
with Writer running, then a thank-you note, a reminder and another invitation.
All 21 DOCX files matched the reviewed text in editable Writer paragraphs
and contained the expected details. No model was loaded. This measures
the template option for supported wording. The AI button is unchanged.

| Workflow | Passes | First passing poll | Completed readback |
| --- | ---: | ---: | ---: |
| Quick draft, Writer closed | 3/3 | 1.529 s | 2.406 s |
| Quick draft, Writer running | 9/9 | 0.258 s | 1.167 s |
| Three other template briefs | 9/9 | 0.259 s | 1.195 s |
| Skydive Default, published Pages voice trial | 1/1 | 10.160 s | Unreported |
| Freefall 0.3.0, published Pages typed trial | 1/1 | 7.005 s | Unreported |

Local columns are medians. The observer polled every 250 ms or later
if a previous check was still running. The first observation clock uses
the start of the successful poll. Full readback includes the accessibility
calls needed to verify every line. In the cold runs the template draft
appeared in the panel in a median 3.7 ms. A separate Windows offscreen
panel test used a simulated focus token, edited the draft, revoked approval
three ways, checked the saved DOCX and refused to replace it. Windows
editor launch was outside that test.

On this invitation the median first passing poll was 8.63 s earlier
than Skydive and 5.48 s earlier than Freefall in the
[pinned macOS results](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json).
The request was known during development. The test used Linux Xvfb,
typed input, a preselected folder, a fixed filename and immediate lab
approval. It excludes time spent reviewing and choosing a destination.
Platforms, editors, input methods and hardware differed. The comparisons
do not measure general writing ability or establish a product ranking.
An earlier development trial without Writer's GTK accessibility plugin
timed out. The recorded runs used the Alpine libreoffice-gtk package.

[Recorded trials](quick-draft-evidence.json) ·
[Offline scorer](../benchmarks/compare_templates.py). Reproduce with
`python3 -m benchmarks.letter_lab --quick` in a disposable non-root Linux
guest on a lab branch with an empty home, Xvfb, AT-SPI and Writer.

## Linux menu following in 0.65.0

The [private X11 lab](../benchmarks/linux_follow_lab.py) ran the packaged wheel
against blank editor profiles on Alpine Linux. It requested Join Lines in
Geany and Solarized Dark in Mousepad with AI enabled. All ten trials
matched the three overlay positions, retained editor focus and passed the
empty input shape checks. The lab clicked only an expandable top menu,
hovered over its child and pressed Escape. No model router, pending action
or visual fallback was needed. Escape also dismissed an unopened guide
in each editor.

| Editor | First request | Warm request | Open menu | Hover to nested item | Escape to hidden |
| --- | ---: | ---: | ---: | ---: | ---: |
| Geany | 346.8 ms | 74.0 ms | 97.9 ms | 278.1 ms | 23.4 ms |
| Mousepad | 264.3 ms | 48.0 ms | 91.7 ms | 256.6 ms | 23.6 ms |

[Raw measurements](linux-follow-evidence.json) include four warm requests
and five transitions per editor. The table gives medians except for the
first request. Warm measurements start with the editor already connected.
Timings use X window geometry sampled about every 10 ms and include the
editor's hover delay. They do not measure final pixel presentation.
Mousepad reported a missing checkmark icon loader in this guest. The
test did not inspect icon rendering. These paths have no paired competitor
timings and the results do not cover Wayland or scaled displays.

## Windows menu following in 0.64.0

Ask for a standard menu path. While the hint is visible, open the
highlighted menu yourself. The overlay can now point to the next row.
The guide reads the hierarchy twice, checks the indices and validates
the popup against the exact submenu, process and UI thread. Only the
read-only overlay monitor can treat that popup as part of the original
window. The cursor and input focus stay under your control.

The [private Windows lab](../benchmarks/menu_follow_lab.py) uses a
synthetic WinForms window with a real native menu. The fixture opens
View, then the harness posts Down and Right to the fixture to expand
Zoom. The production bridge receives no instruction to advance the hint.
The observer checks the popup handle, row geometry and the position and
styles of the single click-through layer. Timings include polling and
the fixture opening the menu. Drawing uses instant motion.

| Stage | Observations | Median | Slowest |
| --- | ---: | ---: | ---: |
| Open View to hint on Zoom | 10 | 95.7 ms | 130.9 ms |
| Expand Zoom to hint on Zoom In | 10 | 69.0 ms | 120.5 ms |
| Cancel menu to layer gone | 10 | 36.9 ms | 46.4 ms |

The [recorded wheel runs](menu-follow-evidence.json) include five
sequences per DPI mode, with Windows scaling the first fixture and
the second handling per-monitor DPI. Neither fixture registered a
command. Each also checked the wrong branch and explicit dismissal
while the popup stayed open. Use `python -m benchmarks.menu_follow_lab --wheel`
on a Windows lab branch. This tests the location of the overlay window,
without reading pixels from the user's desktop.

The separate blank KiCad editor check verified all 24 closed menu paths,
bindings and initial overlays. Attempts to open its View menu on the
non-input desktop did not produce a visible popup. Following a live
KiCad popup remains unverified. The results also do not cover custom
menus, mixed-monitor transitions or competitor menu guidance.

The first KiCad run overlapped other Windows checks. To separate that
observation from the timing comparison, `python -m benchmarks.kicad_lab --compare-closed`
ran the 0.63.0, 0.64.0, 0.64.0 and 0.63.0 wheels sequentially with new
profiles. All 96 paths passed. Excluding each session's first hint,
the median was 22.2 ms for 0.63.0 and 20.1 ms for 0.64.0 across 46
observations each. Two sessions per build are insufficient to infer
a speedup. Wheel startup includes local compilation, which the Windows
EXE avoids.

## Desktop appearance in 0.63.0

The [public Dark Mode request](https://openskydive.bot/benchmarks-everyday-dark-mode.html)
asks for a system appearance change. The [lab](../benchmarks/appearance_lab.py)
checks the [pinned results file](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
and submits the same instruction through the Ask panel.

| Product | Environment and input | Passing observations | Time |
| --- | --- | ---: | ---: |
| Open Computer Use 0.63.0 | Linux Xvfb, typed, immediate test approval | 10/10 | 254 ms median through verification |
| Skydive Default | Published macOS run, voice | 1/1 | 9,952 ms |
| Freefall 0.3.0 | Published macOS run, typed | 1/1 | 4,913 ms |

The [ten local runs](appearance-evidence.json) used a private D-Bus
session, fresh home and real GNOME desktop schema with dconf in an
Alpine WSL guest. Xvfb ran the panel without GNOME Shell. The test set
the GNOME desktop identifier in this private session. The measured outcome
is a persisted color preference. A full desktop repaint was not measured.
The published macOS runs began with Appearance settings open and checked
AppleInterfaceStyle. The operating systems, input paths and approval steps
differ. Under the reference video's five-second tie convention the local
time ties Freefall and is faster than Skydive on this single preference task.

The clock starts when the harness inserts the instruction into the open
panel. Each row gives milliseconds through preview, approved write and
in-process verification, start of the first scheduled 250 ms observation,
and completion of independent readback with both gsettings and dconf.
Median preview took 9.93 ms and verified write took 17.48 ms from the start.
There was no model inference or human review delay. After timing, Undo
restored the unset user override in every trial. Separate checks verified
an explicit default, refusal to overwrite an outside change before Apply
or Undo, and cancellation on pointer movement just before dispatch.
A concurrent write between the final check and the system command remains
possible. Closing the dialog ends the undo opportunity.

Reproduce on a lab branch inside an isolated Linux guest with the pinned
`everyday.json` in the working directory, Xvfb, dconf, gsettings and the
GNOME desktop schemas. Run `python -m benchmarks.appearance_lab`.
The Windows version of this lab only checks the guidance UI with the
[Colors settings link](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings)
mocked. Windows users choose the mode themselves. No Windows theme
change is scored here.

## Windows Ask voice in 0.62.0

The Windows EXE adds the speech recognizer, capture and wake helpers
to the verified installation. Ask now accepts 418 spoken guide phrases
alongside the 88 existing tab phrases. All 193 commands across 100
profiles have at least one spoken form that resolves in the local guide.
That check tests the text mapping. Speech accuracy was sampled separately.

The [offline speech lab](../benchmarks/installed_voice_lab.py) uses the
installed Python runtime from each checksummed EXE in a disposable profile.
It times resolving both Listen once helpers, launching the recognizer and
loading its grammar until the audio source is requested. It substitutes
memory-backed audio for the device. Each observation starts a fresh
recognizer process. The older release loads the tab grammar and the new
release loads the larger Ask grammar. Both must draft “next tab”.

| Ready for input | Samples per build | 0.61.0 | 0.62.0 |
| --- | ---: | ---: | ---: |
| First request | 1 | 619 ms | 316 ms |
| Later requests, median | 3 | 588 ms | 209 ms |

In the [recorded trials](installed-voice-evidence.json), David and Zira
each synthesized 16 guide questions and six unsupported requests. All 32
questions resolved to the expected app and command. All 12 unsupported
requests were declined. This small regression set includes phrases used
during development. It was streamed as fast as possible, without playback.
Microphone startup, user pronunciation, noise and live wake latency remain
unmeasured. No test grants a real device permission.

On a Windows lab branch with both installers and the offline US English
voices, run `python -m benchmarks.installed_voice_lab` for the comparison.
Use `python -m benchmarks.wake_lab` for the separate memory-only wake grammar
and `python -m benchmarks.voice_lab --paced` for the existing tab and
control vocabulary with simulated microphone and cancellation checks.

Adding `--pcb` to the installed voice lab runs a distinct paced test.
Each voice asks about the ruler, 3D viewer, footprint libraries and
differential pair router. A test reviewer checks the app and command
before explicitly requesting Preview in a blank private KiCad desktop.
All eight drafts showed a click-through overlay with the verified
menu path and binding. Preview to checked drawing took 888 ms on the
first question and a median 17.8 ms on the other seven. These times
exclude speech recognition and review. No menu item was activated.

## Windows installer overlay startup in 0.61.0

The Windows x64 EXE now ships five production helpers. During a lookup
the app locks the selected helper against writing and replacement,
checks its SHA-256 against the value packaged in the Python module,
then keeps the lock through process exit. The launcher also checks the
installed files. The two checks guard against accidental changes to the
installation. They do not authenticate an unsigned installer.

The [paired lab](../benchmarks/installed_menu_lab.py) installed each
version once under a disposable profile. It alternated versions in the
order ABBA BAAB. Each session started a new copy of the installed Python
runtime, a private non-input desktop and a blank KiCad PCB Editor. The
[measurements](installed-menu-evidence.json) start at Ask preview and
end after detecting the visible click-through overlay. They include
helper startup on the first drawing. Installation, panel startup,
connection and four clarification checks precede the timer.

| Time to checked overlay | Samples per version | 0.60.0 | 0.61.0 |
| --- | ---: | ---: | ---: |
| First use after installation | 1 | 1,116 ms | 899 ms |
| First use in later sessions, median | 3 | 1,136 ms | 271 ms |
| Subsequent questions in each session, median | 116 | 18.8 ms | 19.1 ms |

Both versions verified 120 of 120 live paths and bindings and asked
for clarification 16 times each. Neither activated a command or loaded
a model. The later-session median dropped 76%. There is only one first
use sample per installation, and warm lookup times were similar.
These timings describe this laptop and the Windows EXE edition only.
They do not measure competitor performance, voice latency or general
computer-use accuracy.

To repeat on a Windows lab branch with both checksummed installers and
KiCad 10.0.3, run `python -m benchmarks.installed_menu_lab`. The separate
installer lifecycle lab checks all five locks and deliberately changes
a disposable copy of the control helper to verify refusal.

## KiCad menu questions in 0.60.0

The [30 questions](../benchmarks/menu_phrases.py) include six examples
from the earlier release and target specific gaps in the English guide.
The 0.59.0 wheel matched four, missing both “Where are the footprint
libraries?” and “Where is the differential pair router?” The 0.60.0
wheel matched all 30. This is a regression suite developed alongside
the rules. It cannot estimate accuracy on unfamiliar wording or rank
other assistants.

The [three fresh sessions](menu-phrases-evidence.json) used the same
Windows PCB Editor setup as below. All 90 answers matched the live menu
and shortcut and displayed a native overlay. Four ambiguous questions
per session returned a clarification. No model or menu command ran.

| Ask preview through checked drawing | Observations | Median | Slowest |
| --- | ---: | ---: | ---: |
| First drawing, including helper startup | 3 | 1,253 ms | 1,402 ms |
| Subsequent drawings | 87 | 20.6 ms | 81.8 ms |

With both local wheels and checksum files, run `python -m benchmarks.menu_phrases`
for the routing comparison. On a Windows lab branch with a blank test
environment, run `python -m benchmarks.kicad_lab --phrases` for one
packaged session. Timing excludes connecting to the editor, the four
clarifications and the independent menu checks before and after drawing.

## Windows KiCad PCB Editor in 0.59.0

The [packaged application](kicad-evidence.json) verified all 24 menu
locations in each of three blank KiCad PCB Editor 10.0.3.49839 windows.
The previous guide had defaults for two of these questions. On the same
installation its Hotkey list and Search panel questions both returned
defaults. The editor exposes Help → List Hotkeys and View → Panels → Search.
The guide now uses those paths and checks the shortcut reported by KiCad.

| Ask preview through checked drawing | Observations | Median | Slowest |
| --- | ---: | ---: | ---: |
| First request, including helper startup | 3 | 1,184 ms | 1,594 ms |
| Subsequent requests | 69 | 20.4 ms | 26.1 ms |

The [Windows lab](../benchmarks/kicad_lab.py) uses the real executable
identity and a new private non-input desktop per session. It creates
temporary configuration, cache and document directories, seeds empty
library tables and advances the first-run setup only with both update
checks and anonymous reporting unchecked. See KiCad's
[directory overrides](https://docs.kicad.org/10.0/en/kicad/kicad.html#advanced-environment-variables).
No board is loaded. The timer excludes editor startup, setup and connection.
The tests use instant motion, alternate canonical names and aliases and
check the menu path and shortcut independently with Win32 before and after
each lookup. The observer requires the helper to finish drawing and a
single click-through layer to be present. It checks layer removal before
the next request. No model, crop fallback or pending action was required.

These are read-only menu hints in the standalone English PCB editor.
The test checks the path and layer presence, not pixel alignment or command
execution. It does not cover schematic editing, translated labels or the
project manager. System load varied, including concurrent installer tests.
To repeat on a Windows lab branch with the recorded wheel and editor,
run `python -m benchmarks.kicad_lab`.

## Named app questions and native menu hints in 0.58.0

The [Windows menu test](../benchmarks/menu_overlay.py) compared verified
wheels on separate non-input desktops. Both received the same short Mixer
question eleven times. Timing starts at Ask preview and ends after the
helper reports drawing complete and the observer detects one native
click-through layer. The first call includes attachment and compilation.

| Windows measurement | 0.57.0 | 0.58.0 |
| --- | ---: | ---: |
| First request | 1,347 ms | 1,282 ms |
| Median of ten subsequent requests | 176.4 ms | 97.1 ms |

The new menu anchor search checks direct menu bars and their immediate
items. It repeats the scoped lookup before drawing and while monitoring
the hint. Both versions read the native menu hierarchy. The fixture has
two Mixer commands under different menus. The harness substitutes the
FL Studio profile name on a real fixture connection, preserving process
and window checks. This is a WinForms test, not a run in FL Studio.
Each package ran once in version order with instant motion.

On 0.58.0 the named question drew a hint in 84.9 ms. The fixture then
changed the View binding from F9 to F8. The layer disappeared within
137.4 ms of the change acknowledgement. The next named request reported
F8 and drew in 85.5 ms. Neither test opened menus or invoked commands.

On Linux, the [live editor test](../benchmarks/linux_menu_lab.py) asked
about all 15 Geany and 17 Mousepad catalog paths on blank profiles in
private X11 sessions. Every named question returned the path from an
independent AT-SPI traversal and scheduled a hint without changing focus.
Medians including the first request were 58.6 ms and 35.9 ms respectively.
Linux timing ends at scheduling, before verifying any drawn layer.
Neither platform needed a model or an image fallback.

See the [raw timings](named-menu-evidence.json). Use
`python -m benchmarks.menu_overlay` with both wheels on a Windows lab branch.
In the isolated Linux lab run
`python -m benchmarks.linux_menu_lab --editor --catalog` for Geany and
add `--mousepad` for Mousepad.

## Stopping private Ollama startup

When an idle Windows system has no service on the default port, the panel
starts a private Ollama process. Version 0.57.0 checks for Stop while waiting
for its version reply and between connection attempts. Only this readiness
request has a 50 ms connect limit. An established connection gets the
remaining response budget, up to two seconds. A late reply cannot authorize
a cancelled preparation. Model loading and mandatory eviction keep their
own rules.

| Stop to reusable slot on Windows | 0.56.0 | 0.57.0 |
| --- | ---: | ---: |
| Median of six trials | 1,135.836 ms | 12.736 ms |
| Slowest observation | 1,617.782 ms | 20.091 ms |

The [paired lab](../benchmarks/stop_startup.py) loaded both checksum-verified
wheels in separate Python processes, reversing the order on alternate pairs.
Each offset of 150, 500 and 900 ms after entering the first version call
ran twice per version. The clock starts at the preparation cancellation call
and ends after the worker exits and the lab acquires the model lock again.
All [twelve trials](stop-startup-evidence.json) required a cancelled status,
no router, no model requests and no probe events. The lab uses the same
preparation handle as the panel. It excludes button dispatch, UI refresh,
helper compilation, device inspection and cancellation during a model load.
Repeat on an idle Windows lab branch with both wheels available using
`python -m benchmarks.stop_startup`.

A [separate normal draft](startup-draft-evidence.json) on the new wheel took
7.718 s cold, 608 ms warm and 99 ms to release and verify empty residency.
The router selected qwen3.5:4b at 2,048 tokens with no reported spill.
An exploratory run on the previous source took 6.985 s cold. GPU inspection
alone varied from 764 to 1,387 ms between these samples. The cancellation
gain does not establish faster successful startup.

## Windows Edge page verification

The [Windows lab](../benchmarks/edge_page_lab.py) ran the verified 0.56.0
wheel on three private non-input desktops. Each session used a fresh private
Ollama server and seven fresh Edge 159.0.4402.78 profiles. The first four
requests repeated the [published HTML task](https://openskydive.bot/benchmarks-everyday-html-page.html).
The rest varied the heading, count, subject and filename.

| Request | Passed | Median to draft | Median through browser verification |
| --- | ---: | ---: | ---: |
| First request per session | 3/3 | 7.490 s | 8.356 s |
| Same request with model resident | 9/9 | 0.749 s | 1.578 s |
| Other briefs with model resident | 9/9 | 0.915 s | 1.778 s |

The largest measured cold costs were private server startup (2.443 s
median including backend selection) and model loading (3.623 s median
reported by Ollama). The three cold totals ranged from 8.032 to 9.002 s.
A separate development run before the packaged trials took 16.922 s on
its first request. These measurements do not bound startup time. Each
packaged session selected qwen3.5:4b at 2,048 tokens. The admission probe
reported 3,071,289,588 bytes resident, all on GPU, and at least 2.23 GiB free
at its recorded samples. The measurements exclude compiler and panel startup.

The clock starts with the HTML editor, synthetic Desktop destination and
browser permission already selected. The lab invokes generation and immediate
approval, simulates the focus token, and uses the normal file creation path.
It adds profile isolation, network restrictions, software rendering and
forced accessibility to the Edge command. Each 250 ms polling cycle begins
after saving or after the preceding unsuccessful check. Timing ends when
the [UIA reader](../benchmarks/EdgeReadback.cs) finishes. The reader checks
a visible document, the exact file URI, heading text before the list and
every visible list item in order. A separate HTML parser checks h1 and list
structure. Deliberately wrong URIs and final items failed all 42 negative
checks. This tests structural accuracy and text agreement. Factual accuracy,
physical foreground input and a user's existing browser profile are outside
this test.

The first prototype lost track of Edge when it changed process. The current
observer follows windows on its own desktop that match the Edge executable
and belong to its Windows job. The private job closes with the observer.

The [reference](https://openskydive.bot/benchmarks-everyday-html-page.html)
reports Skydive passing in 30.4 s and Freefall timing out at 180 s. The
Windows runs finished sooner on this workflow. Different machines,
applications, input modes and automated approvals prevent a direct ranking.
See the [recorded trials](edge-page-evidence.json). Run
`python -m benchmarks.compare_edge` for offline scoring. On a Windows lab
branch with the recorded wheel, installed Edge and an idle local Ollama
installation, `python -m benchmarks.edge_page_lab --ai` runs one session.
Omit `--ai` for a single escaped-text test without model use.

## Find the first red frame in 0.56.0

The [packaged viewer](video-evidence.json) paused at 12.000 seconds
(zero-based index 360) in all six trials. Median request-to-preview time was
363.3 ms on Windows and 213.4 ms in the Linux guest, three runs per OS.
The timer starts with the prompt in a running panel, includes the dialog,
snapshot, decoder startup and Tk image update, and substitutes a fixed
file selection for human input. Windows used a hidden panel and Linux used
Xvfb. These timings exclude startup, voice, file selection time and physical
display latency.

The [lab](../benchmarks/video_lab.py) generates a silent 320 × 180 H.264 clip
at 30 fps with a small red decoy and white orientation marker. It checks the
timestamp, rendered pixels, paused state, neighboring frames, cancellation
and unchanged source. Linux also checked a single blue frame, green at
25 fps and no match. The Windows installer lab verified the same red frame
through its bundled Python. On Windows the viewer lab requires the clip path
as its only argument. The installer lab accepts it as an optional argument
after the installer digest. Both check the recorded synthetic SHA-256.
The Linux viewer lab expects the pinned everyday.json in its working directory.

The [published QuickTime task](https://openskydive.bot/benchmarks-everyday-quicktime-scrub.html)
reports a Skydive voice success in 42.2 seconds and a Freefall typed failure
after 180.169 seconds. Our viewer uses the same request and target time with
a different clip, application, OS and input path. These results establish
local frame selection only. A head-to-head speed comparison remains open.

## Stale link hints in Chrome on Windows in 0.55.0

In the [paired test](../benchmarks/chrome_compare.py), both verified wheels
ran the same local page in fresh profiles of Chrome 159.0.8154.113 on
private non-input desktops. The fixture alternately removed a selected
tab's panel relationship and reassigned it to another panel containing
a same-name link. The page left the original link visible in both cases.
The test checked that each hint stayed in place until the change and
disappeared without relocating. It recorded no click or navigation.

| Twelve panel changes per version | 0.54.0 | 0.55.0 |
| --- | ---: | ---: |
| Median time from mutation to hint removal, ms | 109.797 | 76.691 |
| Slowest removal, ms | 186.576 | 162.057 |
| Median request to checked drawing, ms | 66.214 | 65.032 |
| Helper CPU ms per second of observation | 112.903 | 101.151 |
| Helper CPU ms in the one-second idle sample | 0 | 0 |

The new version cleared hints faster in 8 of 12 matched cases. It checks
the selected tab and panel between full scans. A local cache avoids
requesting children twice during the same scan. The cache expires at the
end of each scan. Only a full scan can renew the visibility deadline.
Closing a layer invalidates the deadline even if a scan is still running.

The [measurements](chrome-watch-evidence.json) include the first request,
six changes of each type and identical request offsets. Dismissal uses the
page's mutation timestamp and the observer's first sample without the
native layer. CPU uses Windows process accounting from request through
observation of both the changed title and the absent layer, including any
title delivery lag. It excludes Chrome and Python. A zero idle sample
means no CPU time registered at that resolution. Each wheel ran once in
version order. Background load was uncontrolled, and preliminary trials
showed variable CPU cost. These samples cannot establish a general CPU
reduction or a worst-case time bound.

To repeat, use a Windows lab branch with both wheels in
`artifacts/distributions` and run `python -m benchmarks.chrome_compare`.
The runner checks the recorded release digests before loading the wheels.

## Windows Chrome links and tab panels in 0.54.0

The [link lab](../benchmarks/chrome_links.py) passed 63/63 checks in three
temporary Chrome 159.0.8154.113 profiles. Each ran a local synthetic page on
a private non-input desktop using the same production source files as the
verified wheel. Renderer accessibility was forced. GPU acceleration, sync
and extensions were disabled. The session used instant hints with AI
permitted. No model, action or crop fallback was used.

Each page had three visible Docs links in separate Resources groups,
a same-name button, a password decoy, an unselected tab and examples of
missing and multiple panel relationships. The selected tabs and their
panels were separate branches of the UI Automation tree. The helper
checked a unique ControllerFor target, process, window membership and
runtime identities. Only explicitly scoped links qualify for the
read-only ValuePattern exception. The helper never requests the value.

| Measurement | Result |
| --- | ---: |
| Warm preview through verified layer, 18 alternating links, median | 65.361 ms |
| Slowest of those 18 | 88.805 ms |
| First checked link per profile | 187.202–230.949 ms |
| Slowest dismissal after removing the relationship | 111.744 ms |
| Slowest dismissal after reassigning to a namesake | 309.182 ms |

Warm measurement starts after the prior layer disappears and excludes
browser startup and attachment. The lab checked native window styles,
layer order by vertical position and completion of drawing. For each
relationship change the previous hint had to disappear. A fresh request
had to decline a removed relationship or follow the reassigned one.
The page reported no click, input, keydown or fragment navigation.
These measurements apply to the synthetic layout. Link safety was outside the test.

Run `python -m benchmarks.chrome_lab --links` on a Windows lab branch with
Chrome installed in Program Files. See [three trials](chrome-links-evidence.json).

## Nested controls on Linux and Windows in 0.53.0

The [GTK lab](../benchmarks/nested_lab.py) displayed two notebooks with
Recording and Playback selected independently. Each tab had Vocals and
Drums groups, each with a Solo button and a Mute checkbox. A second
layout reversed notebook and group order. The lab used widget allocations
from the fixture to check the AT-SPI targets independently.

| Resolver and context | Correct target | Correct refusal |
| --- | ---: | ---: |
| Open Computer Use, live AT-SPI | 16/16 | 16/16 |
| Freefall matcher, names and types | 4/16 | 0/16 |
| Freefall matcher, names only | 16/16 | 0/16 |

The [pinned Freefall matcher](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received the same prompts and all visible candidate roles, titles and
widget geometry in reading order. Its label field included both ancestors,
either “Vocals group Recording tab” or “Vocals Recording”. Both formats
are reported because that choice changed the valid-target result.
Negative cases included incomplete paths, absent controls, wrong roles
and an inactive tab. Returning a candidate counts as a pick. Later agent
stages could still decline it. This measures a component on synthetic
inputs. Neither full Freefall nor Skydive ran in this lab.

The packaged Linux lookup took 9.450 ms median over 32 requests including
refusals. This covers parsing and tree lookup, excluding setup, rendering
and verification. Both four-step tours drew at the expected positions
with empty input shapes. Creating a duplicate group or switching tabs
cleared each hint within 118 ms of requesting the change. Focus stayed
on the fixture. No control fired, and no model or vision fallback ran.

Three separate [Windows WPF runs](../benchmarks/ribbon_lab.py) found
the Grid checkbox and Snap radio button and declined wrong-role requests.
All 33 Copy lookups matched the intended automation ID. The 30 warm
lookups took 50.790 ms median and 72.296 ms p95. The two labs used
different layouts and timing boundaries. Nested link success was tested
with simulated providers only.

See [individual measurements](nested-evidence.json). Use a disposable
Linux lab branch with GTK 3, AT-SPI, Xvfb, XInput and the same pinned
resolver and fixture slices as the [grounding lab](../benchmarks/grounding_lab.py).
Run `python3 -m benchmarks.nested_lab` as an unprivileged test user.

## Selected ribbon tab and group in 0.52.0

Six [Windows lab](../benchmarks/ribbon_lab.py) runs used the packaged
UI Automation bridge on private non-input desktops. The WPF fixture had
three Copy buttons. Two belonged to different groups in Home. A third
belonged to a second Clipboard group outside the ribbon.
Both label-only and group-only queries correctly declined on all six
runs of the same layout. Requiring Home and Clipboard identified the
intended Copy button on all 66 timed lookups. The lab verified its
automation ID independently after each lookup. No button fired.

| Run conditions | Warm lookups | Median ms | p95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: |
| Concurrent installer lab | 30 | 65.484 | 188.818 | 232.528 |
| After installer lab | 30 | 47.933 | 71.369 | 74.553 |

The first lookup of each 11-sample series is excluded from warm results.
Times cover the native bridge request through its reply, excluding helper
startup, Ask routing and drawing. The p95 uses nearest rank. The two sets
were sequential and system load was uncontrolled. See the
[individual timings](ribbon-evidence.json).

Each trial checked the overlay through its final frame. A group rename
dismissed it within 164 ms and selecting another tab dismissed it within
106 ms of the fixture acknowledging the switch. The old path remained
ineligible even when the unrelated Clipboard group was the only match.
The separate [Ask tests](../tests/test_office_ribbon.py) exercised app
profiles, aliases, session and protocol encoding using simulated replies.
This verifies the WPF hierarchy and routing. It does not establish how
installed Office versions expose controls or compare with other agents.
Reproduce with `python -m benchmarks.ribbon_lab` on a Windows lab branch.

## PDF table to editable spreadsheet in 0.51.0

The [published task](https://openskydive.bot/benchmarks-everyday-pdf-to-sheet.html)
checks all 12 values in an open Numbers sheet. The
[pinned results](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
record Skydive passing in 9.931 s by voice and Freefall failing after
180.250 s with typed input. We used the same instruction and table size
with five synthetic PDFs on Linux. Our panel writes XLSX directly.
Different fixtures, input modes, applications and timing boundaries
prevent a head-to-head ranking.

| Cumulative from request entry | Median ms | Slowest ms |
| --- | ---: | ---: |
| Review visible | 71.221 | 80.076 |
| Verified file saved | 99.124 | 109.981 |
| openpyxl readback | 102.203 | 112.521 |
| Calc CSV export and comparison | 831.819 | 1072.609 |

All five packaged runs preserved the source. Every value matched in the
preview, workbook and Calc export, including literal =1+1, 007 and 4.50.
The panel was already running. The file chooser and immediate approval
were scripted. These times exclude human review. Windows separately
checked one synthetic PDF with the installer’s private Python runtime.
Microsoft Excel and Apple Numbers were not exercised.

See the [raw measurements](table-evidence.json) and
[lab code](../benchmarks/table_lab.py). To reproduce in a disposable
network-isolated Linux lab branch, put the pinned results in
`everyday.json` at the project root. Use Xvfb, XInput, Tk, Poppler,
ReportLab, openpyxl and LibreOffice Calc with `python3 -m benchmarks.table_lab`.

## GPU memory and router selection in 0.45.0

On a Windows RTX 3060 Laptop GPU with 6,144 MiB, two local diagnostic
sweeps verified four loads each. Each started with an empty Ollama
model list, used a 2,048-token context and ended with a confirmed empty
list. Release took 84.7 to 123.2 ms. No successful probe reported
spill. Free board memory measured 5,994 MiB before each load and at
least 2,271 MiB at the post-response checks. This is a sampled minimum.
The configured reserve was 512 MiB. The second sweep sampled just after
the idle check, closing a gap in the first version's preflight.

| Model | Router smoke, warm ms | Synthetic image smoke, warm ms | Viewer decisions | Decision p50 / p95 ms |
| --- | ---: | ---: | ---: | ---: |
| qwen3.5:4b | 134.7 / 147.8 | 141.1 / 142.4 | 20/20 | 297.2 / 342.5 |
| qwen3.5:2b | 129.1 / 92.2 | 123.8 / 115.1 | 17/20 | 212.8 / 275.0 |

Each smoke column lists the two runs in order. The first request from
empty residency took 3.19 to 3.89 seconds, including model load.
The vision input was a blank 64 × 64 PNG to check the API and JSON
schema. No screenshot or visual accuracy test was involved. Gemma
exceeded the size budget. The dedicated vision tag and both configured
CPU planner tags were absent. Both sweeps reported degraded status.

For [the viewer comparison](memory-evidence.json), the same 20 synthetic
requests ran once per model, 4B first. The second run used a temporary
config with only the second router candidate. Five cases required abstention.
The smaller model also declined cases 5, 9 and 17. Only correct positive
decisions reached the offscreen fixture. Median warm decision time includes
residency verification and excludes loading and UI actions. On the 4B model
the 15 verified button actions took 297.5 ms median and 515.2 ms p95 from
request to completion. The results support keeping 4B first for this
fixture. They do not measure general computer-use accuracy.

Use `python -m skyfall doctor --probe` for the sweep and
`python -m skyfall bench --native` on a Windows lab branch with a dedicated
Ollama instance to repeat the viewer test. The evidence includes rounded
board measurements from this synthetic lab only. Critic packets omit them.

## Linux named controls in 0.44.0

The [GTK lab](../benchmarks/scope_lab.py) used two arrangements of a
local mixer on a private X11 display. Vocals and Drums both had a Solo
button. A toolbar and the selected tab both had an Align button.
The lab reversed the group order for the second run. It identified
each of the eight visible buttons independently by row and column.

| Resolver | Correct target | Correctly declined | Total correct |
| --- | ---: | ---: | ---: |
| Open Computer Use, live AT-SPI | 24/24 | 14/14 | 38/38 |
| Freefall matcher, button metadata | 20/24 | 4/14 | 24/38 |
| Freefall matcher, added parent label | 24/24 | 2/14 | 26/38 |

For each layout the same 19 prompts included eight named locations,
four unique labels, two ambiguous names and five unavailable or
incompatible targets. Open Computer Use found every valid target and
declined every invalid one. Its median lookup took 11.2 ms excluding
helper startup and drawing. Two four-step walkthroughs independently
checked overlay positions, empty input shapes, focus and zero activations.
Renaming a parent or creating a duplicate cleared each live hint within
116 ms of requesting the change. No AI was needed.

The pinned [Freefall match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received the visible buttons in reading order with their titles, roles and
geometry. The third row additionally supplied the correct parent name and
type as each button's label. This closed the valid-target gap. It also
allowed a partial match on the requested parent when the button was
absent. A returned candidate counts as a pick, even if a later agent
stage could reject it. This is a component comparison on synthetic
layouts. It measures neither end-to-end Freefall behavior nor Skydive.

Each [recorded row](scope-evidence.json) contains the expected slot,
the three picks in table order and the Open Computer Use lookup time
in milliseconds. Null means no target. To reproduce, follow the
[isolated guest and reference setup](workflow.md#positional-grounding-lab)
and run `python3 -m benchmarks.scope_lab`. The reference must first pass
all six of its published examples.

## Stopping the moving Windows cursor in 0.72.0

All 24 interruptions dismissed the Windows hint while the Python
walkthrough callback was deliberately blocked. No later step appeared.
Each session completed the full three-step walkthrough both before the
interruptions and after the last one. The test page detected no clicks,
text input or key presses.

| Hint at the interruption | Trials | Median dismissal | Longest dismissal |
| --- | ---: | ---: | ---: |
| Standard, still drawing | 12 | 13.41 ms | 18.05 ms |
| Instant, drawing complete | 12 | 8.12 ms | 18.80 ms |

The [Windows lab](../benchmarks/chrome_stop.py) used Chrome 159.0.8154.113
on an inactive desktop and the 0.72.0 wheel. Each mode ran in a fresh
profile, standard first. The three steps circle Solo in Vocals, point
to Solo in Drums and underline Align in Formatting. For each step the
sampler changed its input timestamp at offsets of 45 and 230 ms or its
foreground handle at 105 and 180 ms. The lab checked the native drawing
completion flag immediately before the change. After dismissal it restored
the original sample and held the callback another 25 ms to test that
cancellation remained latched.

Timing begins at the simulated metadata change and ends when enumeration
first finds no visible click-through window belonging to the helper.
This includes the real guard, Windows event and drawing thread. It excludes
hardware input delivery, display refresh and the caller's eventual return.
These small samples compare two rendering modes within one build.

On a Windows lab branch run `python -m benchmarks.chrome_lab --moving-stop`
and `python -m benchmarks.chrome_lab --instant-stop` separately. Recompute
the [retained results](chrome-stop-evidence.json) offline using
`python -m benchmarks.compare_tours`.

## Windows walkthrough interruption in 0.43.0

In [the Chrome lab](../benchmarks/chrome_tours.py), the agent circled Solo
in Vocals, pointed to Solo in Drums and underlined Align in Formatting.
The three click-through windows had to appear in the correct rows.
A missing second group and an ambiguous second control each prevented
the first hint. Another run renamed the second group after preflight
while preserving the button. The agent stopped at step two before drawing it.

The Windows input monitor samples a timestamp and a foreground window handle.
On a separate inactive desktop, a timer changed one of these two values in
the test sampler during the first or second hint. No input was injected.
The real guard, Windows event, UI Automation bridge and drawing thread ran
against Chrome 159.0.8154.113 with a temporary profile and instant hints.
Both versions stopped all 24 trials without a later step or page activation.

| Time from simulated change, ms | Trials per version | Previous median | New median | Previous maximum | New maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| Layer gone while caller held | 12 | 22.79 | 2.95 | 48.46 | 17.43 |
| Caller returned and layer gone, ordinary dwell | 12 | 3.46 | 5.43 | 25.12 | 18.88 |

The [two runs per version](chrome-tour-evidence.json) used the same new
Python walkthrough support. The earlier C# helper polled the stop event
on a drawing timer. The revised helper also registers a one-shot wait.
In the held trials the callback prevented the caller's cleanup until
the native layer closed. Only these rows have a native_ms value. The
ordinary dwell rows include cleanup in total_ms. The baseline ran first.
The timings cover a small synthetic workload and exclude physical device
latency, delivery to Windows and monitor refresh. Run
`python -m benchmarks.chrome_lab` on a Windows lab branch to repeat it.

In a separate Linux regression check, the packaged Python code ran an
unscoped GTK walkthrough on an isolated X server. All 12 simulated input
events stopped the remaining hints. The [recorded times](linux-tour-043-evidence.json)
range from 2.23 to 6.96 ms with zero activations. To repeat the four
trials per event, run `python -m benchmarks.tour_lab --trials 4` as an
unprivileged user in a Linux lab guest. This checks the existing Linux
walkthrough path. Named parent matching is Windows-only.

## Clearing Windows hints in 0.42.1

The control, crop, tab and display preference helpers can now ask their
own drawing thread to close a hint directly. A clear during rendering
invalidates the pending frame. The timer and visibility checks still run.
The offscreen ink lab checks cancellation before presentation, cross-thread
dismissal, duplicate cancellation and survival of a second hint.

The [Chrome lab](../benchmarks/chrome_lab.py) timed 30 explicit clears
per build across three fresh profiles each. The test used the same ten
delays after drawing in every run. It started timing before Session.discard
and stopped when Windows no longer reported the click-through layer.

| Measurement in ms | 0.42.0 median | 0.42.1 median | 0.42.0 p95 | 0.42.1 p95 |
| --- | ---: | ---: | ---: | ---: |
| Clear to layer gone | 44.82 | 1.47 | 84.27 | 2.10 |
| Preview to visible check | 70.64 | 89.73 | 96.68 | 120.22 |
| Sum per hint, excluding dwell | 124.18 | 91.38 | 158.58 | 121.67 |

[Per-request evidence](chrome-dismissal-evidence.json) uses nearest-rank
p95. The baseline ran first. Other fixture tests ran during part of the
second set, so the cause of the higher display latency is uncertain.
This test covers the explicit clear command on a real browser with a
synthetic page. It does not time physical input detection, monitor
refresh, queued actions or competing products.

The separate rename check now reads the mutation timestamp from the
fixture after two development runs failed a title-based timing check.
Chrome can expose UIA changes and window title changes at different
times. Only relative durations are retained. The three final runs
observed removal 89.7–213.9 ms after the page renamed the group.
These numbers use a different start point from the 0.42.0 rename check.

## Chrome on Windows in 0.42.0

Three fresh profiles in Chrome 159.0.8154.113 passed 54 of 54 checks on
the same synthetic local mixer page. Each run used a private inactive desktop,
forced renderer accessibility, disabled GPU acceleration and instant hints.
The [lab](../benchmarks/chrome_lab.py) runs with `python -m benchmarks.chrome_lab`
on a Windows lab branch with Chrome installed under Program Files.

Across 30 alternating requests for Solo in Vocals and Drums, median time
from preview to scheduling was 65.8 ms. Time from preview to a completed
hint and independent window check was 81.6 ms median and 140.3 ms p95
(nearest rank). Per-run medians to a checked hint were 72.1, 70.3 and 115.1 ms.
These are warm timings. They exclude browser startup, attachment and the
previous hint's removal. No model was used.

Each run checked an ambiguous Solo, a blocked checkbox, an ambiguous Align,
the explicit Align button, a password decoy and a control outside its requested
group. The ten Solo hints had to follow the two rows in order, with centers
over 55 pixels apart. The last two requests showed Monitor and rejected its
old group after a rename. Hints disappeared within 119 ms of observing the
page title change. The page reported no click, input or keydown event.

[Raw timings](chrome-evidence.json) follow this order. A scheduled row
includes a completed, visible, click-through window check on the lab desktop.
Other rows require no hint. This measures one page layout and software window
state. It doesn't measure monitor refresh, arbitrary sites or competing agents.

## Windows ribbon and toolbar lookup in 0.41.0

The [Windows lab](../benchmarks/ribbon_lab.py) ran the packaged UI Automation
bridge against a separate WPF process on a new non-input desktop. A Microsoft
Ribbon had a Home tab with two Copy buttons in different groups. An unqualified
request was ambiguous. Both group queries resolved to the correct side, and
Paste matched the selected Home tab only. A separate toolbar had an Align
button and a password control with the same accessible name. The test also
checked missing, disabled, renamed and duplicate groups. No buttons fired,
and Home remained selected at exit. It verified the Copy caption and the
click-through overlay through the final frame.

The packaged wheel measured **59.900 ms median** over ten repeated Copy
lookups after preparation. Samples in ms were 60.608, 58.193, 63.518,
59.191, 51.296, 81.197, 91.483, 75.547, 52.620 and 48.213. These time
the native request handler including the cross-process tree walk. They
exclude startup, the Python pipe, user input and drawing. The overlay
disappeared 203.532 ms after asking the fixture to rename the group.
The lab uses a framework control and synthetic names. It does not establish
Office compatibility or a competitor speed advantage. To repeat on Windows
use a lab branch and `python -m benchmarks.ribbon_lab`.

In the separate Linux guest, the 0.41.0 wheel scheduled the Geany Zoom In
hint in 940.012 ms on the first call and 455.111 ms median over ten repeats.
Motion dismissed it in 23.394 ms. The GTK fixture recorded no menu events.
These times include the X11 guide process and its independent path check.

## Closed GTK menus after 0.40.0

Two blank editors ran on an authenticated Xvfb display in an isolated
Alpine guest. The goal was to identify a unique menu entry from its label
or abstain on duplicates. The independent traversal recorded enabled, visible
menu entries, including children of closed menus. It omitted recent files and
other potentially private branches. Each distinct English label matching
`[a-z][a-z0-9 ]{0,39}` after case folding became one test. Punctuation was
allowed in ancestor names. The lab checked that the layout stayed unchanged.

| Editor and trial | Open Computer Use | Freefall label | Freefall label + menu | Our median lookup |
| --- | ---: | ---: | ---: | ---: |
| Geany 2.0, first | 206/238 | 210/238 | 208/238 | 129.116 ms |
| Geany 2.0, revised | 238/238 | 210/238 | 208/238 | 162.716 ms |
| Mousepad 0.6.3, held out | 189/189 | 171/189 | 171/189 | 84.930 ms |

The first pass missed 32 entries under parent names containing punctuation.
The revision allows grouped captions, placeholders and quoted options while
still filtering private labels. It found 227 unique Geany paths and abstained
on all 11 repeated labels. Geany was used during development. Mousepad was
tested afterward without further changes and had no duplicate queries.

Open Computer Use read live AT-SPI paths. The pinned Freefall
[match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received a flat projection with titles and menu roles in provider order.
Closed entries had no reliable screen positions, so geometry was omitted.
Both the bare name and a version with “menu” appended were tested. A returned
entry counted as correct if its index matched the oracle. Both scorers got
credit for returning no target on an ambiguous label. These are matcher
results. Only our lookup was timed. They cannot establish comparative speed,
command completion, or performance against the full Freefall or Skydive apps.

Separate Geany checks reached the first scheduled Zoom In hint in 803.287 ms,
then 372.914 ms median over ten repeats including the second path check by
the guide. The guide verified four more commands including a three-level
path. Synthetic motion dismissed the overlay in 22.886 ms with 20 ms polling.
The GTK fixture dismissed a renamed path in 114.336 ms and counted zero
popups and activations. Windows menu regression checks reported 171.239 ms
warm median over 20 previews with zero popup or click events. Scheduling
excludes animation completion. These dismissal samples do not bound physical
input latency while a provider is stalled.

See [Geany rows](geany-evidence.json), [Mousepad rows](mousepad-evidence.json),
[scorer](../benchmarks/menu_pairs.py) and [fixture](../benchmarks/linux_menu_lab.py).
Rows contain candidate indices, expected target, our target, both reference
targets and our elapsed milliseconds. On an isolated Linux lab branch with
the same pinned resolver and fixture used by the grounding lab, run
`python -m benchmarks.linux_menu_lab --editor --compare` and add
`--mousepad` for the second editor. Omit `--compare` for Geany overlay checks
or run without flags for the GTK fixture.

## Local text shortcut in 0.40.0

The [published scenario](https://openskydive.bot/benchmarks-everyday-shortcuts-build.html)
asks for a shortcut named “Say Hello” with a show action displaying “Hello”.
The [pinned macOS dataset](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
reports a Skydive voice pass at 22.476 seconds and a Freefall typed failure
at 180.221 seconds, one trial each. The observer checked Apple Shortcuts.

On Windows we checked the equivalent three fields in the local library.
The [0.40.0 wheel](SHA256SUMS-0.40.0.txt) passed 10/10 trials at the first
250 ms poll. Median preview took 7.812 ms from setting the instruction.
Median time through saving was 18.246 ms and through readback 251.016 ms.
Each trial began with an open, withdrawn panel and a fresh profile. The
test invalidated an edited review before timing, then used immediate
automated approval. After timing, it recreated the panel, ran the shortcut,
checked the displayed text and verified caption handoff without placing a mark.
No model was loaded.

This is a built-in display shortcut with a different storage target and
approval path. The measurements exclude human review, voice transcription,
OS shortcut creation and rendered overlay latency. They cannot establish a
head-to-head speedup. See the [raw observations](shortcut-evidence.json) and
[lab](../benchmarks/shortcut_lab.py). To repeat on a Windows lab branch, run
`python -m benchmarks.shortcut_lab everyday.json output.json` with the pinned
reference and a fresh output file.

## Cancelling model inventory reads after 0.39.1

On Windows x64 a socket pair served a synthetic reply 250 ms after reading
each request. The clock ran from the caller observing a simulated stop to
joining the worker and verifying that the model dispatcher accepted work.
Each median covers ten trials. The baseline loaded the verified 0.39.1 wheel
ahead of the source tree. Both runs used the same [lab](../benchmarks/metadata_lab.py).

| Read | 0.39.1 median ms | Updated median ms |
| --- | ---: | ---: |
| Model details | 241.0 | 12.9 |
| Loaded models | 236.2 | 14.4 |
| Installed tags, already interruptible | 12.7 | 13.3 |

These [samples](metadata-evidence.json) measure stalled HTTP response reads.
They exclude physical input detection, generation and GPU eviction. The
updated transport also shares one eviction deadline across unloading and
checking that the server reports no resident models. An expired deadline
fails the turn. It cannot guarantee that the server released memory.

In a separate [local Ollama run](metadata-recovery.json) with an offscreen
Windows fixture, three stops during warm user inference returned in 0.586
to 15.806 ms. Empty residency was confirmed in 87.614 to 122.619 ms from
the same stop signal. Stopping during a cold probe returned in 8.830 ms,
but confirming empty residency took 5.242 seconds. Loading still finishes
before cleanup to avoid a late load after a new model is admitted. Each
stop triggered one unload. A fresh request succeeded with zero fixture
activations. All five completed router probes reported qwen3.5:4b with
2,048 tokens and no spill. Repeat with `python -m benchmarks.inference_lab
--trials 3` on a Windows lab branch. Neither test measures competitor latency.

Versions before 0.31 used the SkyFall name. Historical measurements apply to the versions tested.

## Windows installation and startup

The unsigned 0.30.0 x64 installer ran offline in a disposable Windows
profile with a System32-only PATH. A separate lab process started
Setup and the installed launcher on an inactive desktop. First visible
window times were sampled every 20 ms, starting before process creation.
The first complete run measured 1,690 ms for Setup and 1,008, 826 and
988 ms for the panel. These measure window appearance, excluding model
loading and without a task or input. The test disabled panel inventory.

Upgrading the actual 0.29.0 Python installation took 19.55 s. Installing
again after removal took 18.96 s. The carried settings and a synthetic
note survived. A separate locked upgrade, an equal-version update and
an uninstall after altering a runtime module were refused. The harness
restored the synthetic module before testing normal uninstall. Recovery
folders remained in the test profile until the fixture was retired.
The Python-only setup also passed its lifecycle tests in Windows and
an isolated Linux guest. The Linux package still needs Python and Tk.

The second pass also launched the installed Windows UIA and ink
helpers. A command hint matched the synthetic Print control, and the
offscreen fixture recorded zero activations. The changed-module check
confirmed that no new run directory appeared. Setup opened in 1,802 ms,
the upgrade took 23.15 s and reinstall took 20.78 s. The panel appeared
in 982, 851 and 958 ms. All six panel samples across both passes have
a median of 970 ms. These are local measurements on one machine.

## Command descriptions and setup

On version 0.29, Open Computer Use checked the original wording and one conventional
label in the same tree traversal. On two Windows runs after preparation,
the first control description took 781 and 681 ms. The corresponding
0.28 runs took 1,458 and 1,399 ms. These were the same development
prompts. All 32 previews passed, including a check that disabling each
target removed the match and restoring it brought the match back.
Whole-suite p95 was 841 and 1,384 ms. Preparation itself took 15.14
and 5.60 seconds. Background load varied and the builds ran at different
times. These measurements do not imply sub-second cold starts.

On a GTK toolbar in isolated Linux, the pinned Freefall
[match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
and Open Computer Use received the same target text and control labels. Open Computer Use
used live AT-SPI. The reference used a projection of that same tree.

| Case group | Open Computer Use | Freefall matcher |
| --- | ---: | ---: |
| Exact control names | 16/16 | 16/16 |
| Supported English descriptions | 9/9 | 0/9 |
| Correct refusals | 9/9 | 9/9 |

The matcher abstained on all nine descriptions. The cases exercise
Open Computer Use's new grammar and are development data. A three-hint tour and
three separately checked click-through overlays kept focus on the app
and triggered zero actions. [Recorded results](command-evidence.json)
include the expected, Open Computer Use and reference indices in each Linux row.
This comparison excludes Freefall's other routing stages and Skydive.

The same setup file passed GUI tests on Windows and isolated Linux,
including changing the endpoint, refusing an external URL, restarting,
updating an installation marked as an earlier version, refusing an
equal version, canceling uninstall, uninstalling and reinstalling.
The upgrade simulated older metadata with current files. Compatibility
with a future release or third-party installation remains untested.

## Preparing Windows helpers

The 0.28.0 wheel ran four passes on this laptop with the same Qwen 3.5
4B router. The two middle passes compiled desktop helpers while loading
the model. The first and last compiled them on demand. Both modes
started with an empty model slot and passed all 16 read-only preview
checks per pass. [Individual measurements](preparation-evidence.json)

| Mean time in ms, two passes per mode | On demand | Prepared |
| --- | ---: | ---: |
| Model ready | 6,253 | 6,053 |
| First tab preview | 627 | 462 |
| First AI control hint | 1,674 | 1,429 |
| First filtered-list preview | 571 | 327 |
| Open and dismiss drawing helper | 484 | 287 |
| Sum of 16 preview times | 6,991 | 6,253 |

All five helper images were available when the model became ready
in both prepared passes. The scored display preferences used the
offscreen fixture bridge. A separate production check refused that
hidden window in every pass. Drawing startup excludes placing a stroke.
The preview sum excludes model load, ink startup and fixture setup.
Each AI control hint still reads the live tree and checks for changes.
The slowest preview exceeded one second in every pass. Two samples per
mode cannot establish an improvement in model startup. Background CPU
load, including temporary Linux lab setup, was not held constant.
No competing application was timed in these runs.

## Routing shortcuts and model choice

On the Windows laptop, each pass interpreted 60 synthetic requests in
the same order, including unsupported requests. Each pair ran in order
4B, 2B, 2B, 4B with one model at a time. The numbers below sum request
interpretation time after preparation. They exclude loading, UI lookup,
review and dispatch. [Run summaries](router-pair-evidence.json)

| Qwen 3.5 | Before, correct | After, correct | Before, seconds | After, seconds |
| --- | --- | --- | --- | --- |
| 4B | 59, 59 | 60, 60 | 10.11, 10.10 | 7.33, 7.29 |
| 2B | 55, 55 | 60, 60 | 7.83, 7.56 | 5.62, 5.75 |

Before the change, 4B declined case 48. The smaller model missed
14, 17, 18, 39 and 43. Neither accepted an unsupported request.
These cases informed the shortcuts, so both sets are now development
data. Keep 4B first pending tests on unseen language. Model calls fell
from 25 to 18. Median time for requests still requiring inference
was 405–406 ms on 4B and 317–324 ms on 2B. The time saving came from
skipping calls. No competitor ran in this experiment.

The 0.27 wheel passed 16/16 Windows read-only grounding checks,
including refusals. Median preview time was 469 ms and p95 was
1,695 ms. Windows and isolated Linux panels could preview and cancel
while a simulated inventory response was stalled. A 376-test suite
passed on both platforms. These checks cannot guarantee security
against a compromised local service or predict timing in arbitrary apps.

## Model ownership

The 0.26.0 package reserved the model slot before entering the private
server context. A second Python process in another directory attempted
admission 100 times. All attempts were refused before entering that
process's simulated client context or opening its local lock file.
After release the original process successfully acquired and closed
the slot 100 times using the second directory.

| Owner | Refusal median / p95 | Acquire and release median / p95 |
| --- | ---: | ---: |
| Windows, live Ollama | 0.028 / 0.039 ms | 0.167 / 0.268 ms |
| Linux, synthetic owner | 0.012 / 0.088 ms | 0.016 / 0.024 ms |

Times exclude Python startup and model loading. One Windows cold
preparation took 6.329 s. The router selected `qwen3.5:4b` with a
2,048-token context. It verified 3,071,289,588 GPU bytes with no spill
after contention. A direct tab preview left the starting tab selected.
The Linux test ran without a GPU inside an isolated guest.

Windows holds a [named event](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createeventw)
in the [global namespace](https://learn.microsoft.com/en-us/windows/win32/termserv/kernel-object-namespaces).
Linux binds an [abstract Unix socket](https://man7.org/linux/man-pages/man7/unix.7.html)
without listening. The holder can release from a different thread.
An abrupt synthetic process exit freed the reservation. This test
does not establish that a crashed inference server releases VRAM.
See [operating limits](boundaries.md#model-ownership-across-installations).

Run `python -m unittest tests.test_model_slot` with other Open Computer Use
model sessions closed. On a lab branch run `python -m benchmarks.slot_lab`.
Add `--ai` only in a Windows lab with a dedicated idle Ollama installation.
[Recorded checks](slot-evidence.json)

## Reviewed tab replay

On the Windows 0.25.0 wheel, replaying a previously verified two-move
tab route took **484 ms median**, down from 882 ms with the original
pause. The 45% reduction came from shortening one deliberate wait from
800 to 400 ms. The lab alternated the order of the two settings across
four paired trials. The timer starts after approval and ends when
confirmation returns. It includes fresh checks and both UIA selections.
The initial run and undo retained normal pacing. No inference was allowed.

In four more replays the fixture scheduled a stop 50, 150, 250 or 350 ms
after the first verified move. The median from signaling cancellation
to the caller observing it was 1.54 ms and the maximum was 1.77 ms.
The fixture waited another full pause and independently checked the
selected tab and cumulative selection count. No second move ran.
Each test required fresh approval for undo and restored tab 1. The
fixture counted 44 selections including restores across the full run.
Physical input monitoring remained on. The injected stop was a Python
event, so these numbers exclude hardware and physical input detection.
This is a within-Open Computer Use comparison using an offscreen disposable app.

See [raw observations](replay-evidence.json). From a Windows `lab/*`
checkout, run `python -m benchmarks.replay_lab` with the default policy.
Any physical input during confirmation can interrupt the measurement.

## Static HTML page

The [public task](https://openskydive.bot/benchmarks-everyday-html-page.html)
requests a short page, a specific heading, three bullets, a filename
and an open browser. The 0.24.1 package ran the original instruction
with Windows local inference and a private Linux Write panel and Firefox.
The harness chose HTML, a fresh synthetic Desktop folder and browser
permission in advance. Open Computer Use extracted the filename and generated
the text. The lab immediately approved the review. Human review time
is excluded. Each session started a fresh server, model and Firefox.

| Run | Passed | First passing poll | End of readback |
| --- | ---: | ---: | ---: |
| Open Computer Use cold median | 3/3 | 8.351 s | 8.392 s |
| Open Computer Use warm median | 9/9 | 1.018 s | 1.029 s |
| Skydive Default | 1/1 | 30.356 s | Unreported |
| Freefall 0.3.0 | 0/1 | No file by 180 s | Unreported |

The [pinned results](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
use macOS TextEdit and Safari, voice for Skydive and typed input with
confirmations disabled for Freefall. The timeout is a failure, not a
latency sample. The small comparison favors Open Computer Use on this workflow.
It cannot establish an overall ranking across products or computers.

Every 250 ms the observer checked for the exact file URI in a visible
Firefox document, the heading and all list items via AT-SPI. It parsed
the file independently and compared both views with the approved text.
All nine additional runs passed on three other briefs. The router chose
`qwen3.5:4b` at 2,048 tokens with no reported spill. On Windows alone
the offscreen panel drafted in 6.285 s cold, revoked stale approval three
ways and refused replacement. Its focus token was simulated and Edge
launch was blocked. The [later Edge lab](#windows-edge-page-verification)
tested browser launch and readback on Windows.

Structural success does not prove accuracy. The first package passed
the structural checks but a separate Windows sample incorrectly tied
clownfish sex change to mating. [Monterey Bay Aquarium](https://www.montereybayaquarium.org/animals-the-ocean/animals-a-to-z/clownfish)
describes the role of the dominant female's disappearance. The revised
prompt asks for basic observations and the new sample omitted that
claim. Users still need to check the facts. An initial harness attempt
stopped before inference because a diagnostic polluted the pipe.

[Recorded observations](page-evidence.json) · [Checks](workflow.md#github-checks)

## Local AI startup

Open Computer Use 0.23.0 reduced the median time to a cold Windows draft by
**40.02%**. A warm request took about the same time in both builds.
These are three trials per package on one RTX 3060 laptop with 6 GiB
of VRAM. Each trial started with no Ollama service, ran the same
[letter request](#creating-an-editable-document) twice and checked for
an empty model list before closing the private server. The previous
build ran first. Disk caches were left intact.

| Windows measurement, median | 0.22.1 | 0.23.0 |
| --- | ---: | ---: |
| Closed default port check | 2,041 ms | 11 ms |
| Startup calls including port check | 6,489 ms | 2,274 ms |
| First draft including startup and admission | 11,276 ms | 6,764 ms |
| Repeat draft | 640 ms | 646 ms |
| Explicit release and cleanup | 113 ms | 125 ms |

Startup calls sum the default port check, device inspection if enabled
and version requests. The first draft includes process creation, waits
between checks, discovery, both model probes and generation. Its three
durations were 7.257, 6.764 and 6.723 seconds. All six trials selected
`qwen3.5:4b` at 2,048 tokens. Ollama reported 3,071,289,588 GPU bytes
and no spill. The free memory sample preceded loading. It cannot predict
other applications' allocations or measure peak VRAM.

On Windows the port check requests [one connection attempt](https://learn.microsoft.com/en-us/windows/win32/api/mstcpip/ns-mstcpip-tcp_initial_rto_parameters)
for just that socket. Only refusal permits a private launch. For a single
supported NVIDIA GPU, Open Computer Use checks the [driver](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlSystemQueries.html),
[device and memory](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html)
and installed libraries before suggesting a [runtime to Ollama 0.40.12](https://github.com/ollama/ollama/blob/v0.40.12/discover/runner.go).
All three new trials used `cuda_v13`. Unknown combinations and existing
GPU overrides retain normal discovery. These measurements evaluate the
two changes together. They do not establish the benefit on a running
server, a different driver or another GPU.

### Preparing while typing

In a separate offscreen Windows test, the panel showed readiness at
7.026 s. A direct preview completed in 351 ms during loading and left
the active tab unchanged. After readiness, the Write window returned
editable text in 725 ms. This excludes the preparation time. The lab
used a shortened five-second keep-alive. Automatic release and the
empty list check completed about 4.81 s after the draft appeared.
The test issued exactly two synthetic probes and one draft request.
No document was saved. Simulated delays on Windows and Linux covered
cancellation before readiness and manual release.

### Editable letter comparison

Using the [same method](#what-the-clock-measures) with the new package,
the original invitation passed once cold and three times warm. Three
other development requests also passed. This test used local Windows
inference and an isolated Linux Writer desktop. It did not use
**Prepare AI** before the cold request.

| Result | First passing poll started | Full readback finished |
| --- | ---: | ---: |
| Open Computer Use 0.23.0 cold | 8.090 s | 9.182 s |
| Open Computer Use 0.23.0 warm median | 0.759 s | 1.815 s |
| [Skydive Default in Pages](https://openskydive.bot/benchmarks-everyday-pages-letter.html) | 10.160 s | Unreported |
| [Freefall 0.3.0 in Pages](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json) | 7.005 s | Unreported |

The cold result falls between the two published macOS observations.
Both differences fall inside the publisher's five-second tie window.
The warm result was faster than both. The comparison uses different
applications, hardware and input methods, one published trial per
product and automated approval in Open Computer Use. It excludes time a person
would spend reviewing the text and destination. It cannot establish
an overall ranking. [Timings and probes](startup-evidence.json) ·
[Reproduction](workflow.md#startup-and-preparation-lab)

## Creating an editable document

The [public letter task](https://openskydive.bot/benchmarks-everyday-pages-letter.html)
asks for a new document with a short invitation. In a Windows and
Linux test of Open Computer Use 0.22.1, the editor and model were faster when
already running. **Cold startup was slower than both published takes.**

| Path | Passing trials | First passing poll started | Readback finished |
| --- | ---: | ---: | ---: |
| Open Computer Use, cold private server, model and Writer | 1/1 | 13.377 s | 14.587 s |
| Open Computer Use, warm, median | 3/3 | 0.761 s | 1.793 s |
| Skydive Default, published Pages take | 1/1 | 10.160 s | Unreported |
| Freefall 0.3.0, published Pages take | 1/1 | 7.005 s | Unreported |

### What the clock measures

We delivered the [original request](../benchmarks/letter_lab.py) to
Open Computer Use's Write window. The local model generated all the prose from
that request with one call per task. The panel was already open, with
a new name, empty folder and permission to open the result in Writer.
The lab automated review and approval with no human reading time.
Each trial created a fresh DOCX and requested a real LibreOffice Writer
window. The test checked every paragraph against the reviewed text
through AT-SPI, verified editability and required at least two nonempty
lines. It also checked the addressee, day, hour, PM, demo and invitation
wording. Only the lab observer used those expected values.

The [published method and timings](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
time the start of the first successful independent poll at 250 ms
intervals. That can be substantially earlier than the end of readback.
Both Open Computer Use clocks include inference, the UI, creating and checking
the file and opening Writer. The warm median to editable text in the
panel alone was 0.662 s. The cold panel took 11.94 s. Its router probe
took 4.26 s including 4.00 s of model loading. The selected local
`qwen3.5:4b` used a 2,048-token context and reported 3,071,289,588
GPU bytes without spill.

### New requests and failures

| Writer check | 0.22.0 | 0.22.1 |
| --- | ---: | ---: |
| Additional development briefs | 3/3 | 3/3 |
| Nine requests written after the first package | 6/9 | 9/9 |
| Sensitive requests refused | 3/3 | 3/3 |
| Six requests written after the second package | Unmeasured | 6/6 |

The initial development run stopped after four successful public requests.
The model produced an invalid thank-you note with an invented meeting time.
We changed the output to one bounded text field. We checked for extra and
missing numeric values, clock times, weekdays and some calendar words.
In the next nine requests the first packaged build rejected three drafts.
Separate diagnostic generations added an unrequested day, invented
a deadline or omitted a tracking number. One experimental instruction
fixed those but introduced a deadline on the public task. A shorter
variant reused a room number as a date.

For 0.22.1, requests with standalone numbers include the extracted details
in the prompt. The new validator checks repetition counts too. Each
positive case uses a single generation. The final nine are now development
cases. The last six were written after the second wheel was built and
tested once with no prompt changes. They include quantities, a gate
number, a time change and two recipients. Three additional synthetic
requests mentioning credentials stopped before model access. A lab
guard failed the test if those requests reached the model.

Two attempts to measure the nine requests on 0.22.1 ended after seven
and eight successful observations. The first hit an AT-SPI timeout. The
second encountered a disappearing window node. The observer now treats
these as incomplete reads. The table uses the complete run and the
data retains both interrupted attempts. No interrupted observation
counts as a pass. These are mechanical checks for exact readback and
required words. They cannot determine whether the prose is good or
whether every fact is correct.

### Windows and document integrity

The packaged Windows panel took 12.50 s from the synthetic request
to a cold AI draft. The lab edited it before saving. Text edits,
renaming the destination and cancelling each revoked approval. The
test read back all five paragraphs from the DOCX and confirmed that
a second attempt to create the same path failed. This used a synthetic
foreground token and an offscreen panel. No copy of Word was launched.
The Linux panel also passed a manual editing and save check.

### Limits of this comparison

The public recordings were made by OpenSkydive's developers on macOS.
Skydive used spoken input. Freefall used typed input with confirmation
disabled. Both created untitled Pages documents. Open Computer Use used a typed
request, a dedicated writing tool and a saved DOCX in Writer 25.2
on an isolated Linux desktop. A fixed test pipe carried synthetic
requests by index and returned the generated text from local Ollama on
Windows. No Apple app was controlled. The timing differences do not
isolate the effects of hardware, permissions, platform, model residency
or application choice. They cannot establish a general speed ranking.

See the [trial data](letter-evidence.json), [scorer](../benchmarks/compare_letters.py)
and [reproduction instructions](workflow.md#new-document-lab).

## Interrupting local inference

**Open Computer Use 0.21 can take a new direct command while a cancelled model
request finishes.** On Windows the median time from stop signal to
return from a warm walkthrough fell from 375 ms to 1.14 ms. The local
server took longer to confirm release. A new AI request during cleanup
is refused. It cannot run later without a fresh request.

| Windows measurement from stop | Open Computer Use 0.20 | Open Computer Use 0.21 |
| --- | ---: | ---: |
| Warm return, median of five | 374.957 ms | 1.137 ms |
| Warm return, slowest of five | 390.101 ms | 11.281 ms |
| Warm empty model list, median of five | 469.169 ms | 129.807 ms |
| Cold return, one trial | 4,710.551 ms | 7.710 ms |
| Cold empty model list, one trial | 4,801.967 ms | 4,180.710 ms |

We used a test stop event while waiting for a real loopback HTTP
reply, 60–77 ms after sending the request. Timing ends at cancellation
in the desktop dispatcher, before UI repaint. The second clock ends
at the first empty `/api/ps` after explicit unload. It measures reported
residency. It cannot establish when GPU execution stopped. During
the cold trial the earlier build finished the two probes and sent
the user request. The current build let the first probe finish and
skipped both remaining requests.

Both wheels used the same offscreen UIA fixture and local
`qwen3.5:4b` router with 2,048 tokens of context and 3,071,289,588
reported GPU bytes. All twelve stops left no pending proposal, drew
no guide and released the lock. Direct lookup succeeded after every
release. A fresh AI request succeeded at the end of each run.
The fixture recorded zero activations. In a separate offscreen Tk
test, the panel handled cancellation in 32 ms and previewed a new
direct request while a synthetic AI reply was still blocked. The late
reply left that preview unchanged.

### Linux walkthroughs

In the isolated GTK test, simulated pointer motion during an AI wait
returned control in **10.419 ms** compared with **603.548 ms** in
the [earlier run](phrasing-evidence.json). Motion during a visible
hint cleared it and returned in 1.557 ms compared with 1.823 ms.
These are single observations on Xvfb. The guest waited for the host
to finish its fixed test pipe request after the stop timer ended.
The two uninterrupted walkthroughs placed seven numbered click-through
hints on the correct controls and kept focus. Introducing a duplicate
stopped a separate guide. No fixture control was activated.

This is a small comparison of two Open Computer Use builds. There is no matching
Skydive or Freefall interruption trace and no physical key-to-pixel
measurement here. See [trial data](interruption-evidence.json),
[offline scorer](../benchmarks/compare_inference.py) and
[reproduction instructions](workflow.md#interrupting-inference).

## Phrase lookup before inference

Open Computer Use 0.20 made **31 of 36 correct decisions on a new mixer fixture**.
Version 0.19 and the pinned Freefall matcher each made 20. We froze
the 0.20 wheel before writing the [mixer cases](../benchmarks/mixer_cases.py)
and ran both wheels against the same synthetic GTK layout with 28
controls. The fixture exercises control lookup and visual guidance.
It does not play audio or test a full DAW workflow.

| Mixer result | Open Computer Use 0.19 | Open Computer Use 0.20 | Freefall matcher |
| --- | ---: | ---: | ---: |
| Intended controls found | 8/24 | 19/24 | 17/24 |
| Wrong controls on positive requests | 0 | 0 | 2 |
| Correct refusals | 12/12 | 12/12 | 3/12 |
| Median lookup | 347.68 ms | 53.14 ms | Unmeasured |
| p95 lookup | 406.01 ms | 389.38 ms | Unmeasured |
| Requests that used local AI | 29/36 | 12/36 | Outside scope |

The largest timing change came from avoiding model calls. On the 17
requests that switched from AI to a direct decision, the median fell
from **348.38 ms to 46.90 ms**. All 17 were faster. The slower tail
still includes model calls. The five misses were `fav plu button`,
`AS button`, `where do I change audio preferences`, `play the audio
backwards` and `listen to the mix before I export`. Open Computer Use declined
all five. Neither wheel pointed to a wrong mixer control.

### Repeated palette and editor requests

These requests informed development. The 0.19 rows come from the
[prior runs](meaning-evidence.json). The 0.20 repetitions used the
same accessible roles, names and order. The offline scorer verifies
the same Freefall result per request. Scores include correct refusals.

| Request set | Open Computer Use 0.19 | Open Computer Use 0.20 | Freefall matcher | Local calls, old → new | Open Computer Use median, old → new |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 53 | 53 | 53 | 25 | 17 → 16 | 95.30 → 95.86 ms |
| Additional 24 | 16 | 23 | 12 | 18 → 8 | 339.04 → 102.81 ms |

The new version recovered seven misses without losing a correct
decision. On the additional 24, Open Computer Use found 15/16 intended targets
and declined 8/8 negatives. `Oran radio button` still matches five
orange shades. The current rules decline it. The original 53 show
no median speed gain.

The Linux clock starts with the request and ends at refusal or hint
scheduling. Each successful hint also had to land on the selected
control, keep focus and allow pointer input through. The tests used
an isolated X server and a fixed-case pipe to a warm local router.
We timed one pass per set, including refusals. The mixer ran 0.19
first. We do not estimate statistical significance. The authored
requests test the new grammar as well as less structured language.
Each correct refusal is worth one match. Freefall's
[pinned match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received the same text and equivalent control metadata in memory.
This is a component comparison. It excludes the rest of Freefall
and provides no matched Skydive result. For a different task with
both products see the [browser keyboard comparison](#browser-keyboard-comparison).

### Windows fixtures and live interruption

The Windows run verified 39/39 intended targets and declined 21/21
negative requests. Seven matched by the new rules, including Very
Light Green. Median time was **92.66 ms** for these seven and
**676.26 ms** across 32 different successful AI lookups. The benchmark
build restricts possible matches to fully offscreen fixture controls
and disables rendering those matches. Muting the expected control
had to invalidate the match. The production bridge skips offscreen
possible matches. A separate inactive Windows desktop check observed
the production hint for `volume of this track`, its click-through
window flags, dismissal, role checks and duplicate refusal.

The initial Windows request including server startup took 10.47 s.
The rank-one local model `qwen3.5:4b` used a 2,048-token context and
reported 3,071,289,588 resident GPU bytes without spill. No model
remained loaded for replay. All 14 reviewed AI meanings were faster
to replay, with paired medians of 662.53 ms and 270.43 ms.

The two live Linux walkthroughs verified seven click-through hints.
The first now obtains Playback Speed directly, leaving two names
for the model. Motion during a displayed sequence stopped it and
cleared the overlay in 1.82 ms. Motion during generation prevented
all drawing but took 604 ms to return. A duplicate interrupted the
guide. These are single trials. The controls recorded zero activations.
See [numeric evidence](phrasing-evidence.json), [scoring code](../benchmarks/compare_phrases.py)
and [reproduction steps](workflow.md#phrase-lookup-lab).

## Informal control names and local AI

Open Computer Use 0.19 recovered the four informal names missed by 0.18 on the
original GTK fixtures. On **24 new requests**, the pinned Freefall matcher
found three more intended controls. Open Computer Use declined all eight negative
requests. The overall score counts a correct refusal and a correct match
equally. Which matters more depends on the user's task.

| Linux lookup set | System | Intended control | Other control on a positive | Miss | Correct refusal | Total correct |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Original 53 | Open Computer Use with local AI | 33/33 | 0 | 0 | 20/20 | 53/53 |
| Original 53 | Freefall matcher | 21/33 | 2 | 10 | 4/20 | 25/53 |
| Additional 24 | Open Computer Use with local AI | 8/16 | 0 | 8 | 8/8 | 16/24 |
| Additional 24 | Freefall matcher | 11/16 | 4 | 1 | 1/8 | 12/24 |

The original requests were known while building the feature. We wrote
the [additional requests](../benchmarks/meaning_cases.py) after freezing
the wheel and scoring the original set. Both use the same familiar
English GTK color chooser and editing toolbar. This is an authored
regression test. The new requests include ten informal positives, of
which Open Computer Use found five and Freefall found seven. Open Computer Use missed
`the blue swatch`, `custom colour`, `a very dark red swatch`, `preview
before printing`, `how fast playback goes`, `Oran radio button`,
`Dakr Green radio button` and `Arhcive Message button`. Freefall
suggested Show Guides for `turn off guides checkbox`. The scoring
requires a unique correct identity and honors an explicit role.

Open Computer Use used AT-SPI, a local model only after eligible misses and
actual X11 overlays. Each displayed hint had to match the indicated
node's origin, pass through input and leave focus and fixture state
unchanged. Freefall's [pinned match_ax function](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
received the same requests and matching AX translations of the accessible
controls. The comparison covers that function alone. It omits Freefall's
other strategies, and there is no equivalent Skydive run. The older
[browser keyboard check](#browser-keyboard-comparison) covers both
products on a different task.

On the original set Open Computer Use took **35.67 ms median** across the 36
direct decisions and **349.75 ms** for the 17 using an already loaded
router. On new requests these medians were 33.21 ms (6) and 355.78 ms
(18). They include refusals, live lookup and scheduling successful hints.
The model ran on the Windows host. A bounded lab pipe joined it to an
isolated Linux guest. Timing includes this connection, excludes model
startup and stops before the visible dwell. No competitor latency was
measured here.

### Windows identity checks and reuse

On Windows none of the 60 requests had a direct answer in the fixture.
The local model and UI Automation verified **38 of 39** intended controls,
missed one and declined all **21** negatives. Standard commands accounted
for 18 matches and 10 refusals. The studio contributed 20 matches, one
miss and 11 refusals. The first development run had only 15 studio
matches. We revised the prompt for nonstandard labels using these same
examples. A warm verified lookup took **669.28 ms median** and 728.54 ms
at p95. A separate first call including private server startup, probe and
an unrelated request took **11.53 s**. The selected `qwen3.5:4b` had a
2,048-token context and reported 3,071,289,588 resident GPU bytes with
no spill. The model load took 3.33 s within that first call.

For each match, disabling only the answer-key control had to invalidate
the hint and make the name unavailable. The fixture was offscreen.
These times include lookup through the visibility decision and exclude
the subsequent identity test. The lab approved the 20 correct studio
meanings in memory, released the model and repeated those same requests
with AI off. Every replay resolved the same identity and was faster.
Median latency fell from **662.28 ms to 271.24 ms** on these pairs.
No fixture control was activated.

### Three requests at a time

| Warm model strategy | Median per group | Exact labels | Entire groups correct |
| --- | ---: | ---: | ---: |
| Separate calls | 948.51 ms | 20/21 | 6/7 |
| Single batch | 436.44 ms | 19/21 | 5/7 |

We alternated order across seven fixed triples, counting exact accepted
labels before any UI lookup. Grouping was faster in every pair. Both
strategies missed Very Light Green. Batching also missed Snap to Grid.
A failed interpretation blocks the walkthrough before any hints appear.

In a separate live Linux run, an all-AI three-step walkthrough and a
mixed four-step walkthrough placed seven click-through hints on the
expected controls. The first hint took 10.63 s including most of the
cold startup and 687 ms on the next walkthrough. A duplicate appearing
during the first hint stopped the sequence. Motion on the private X server
stopped a visible sequence and cleared the overlay in **1.59 ms**.
Motion while waiting for inference prevented every hint, but return
took **587 ms** because the local call was still running. These are
single observations. No pending action, focus change or click occurred.

See the [numeric rows](meaning-evidence.json), [offline scorer](../benchmarks/compare_meaning.py)
and [lab procedure](workflow.md#informal-label-lab). The results describe
one laptop, one local model and synthetic controls. They do not measure
general desktop performance.

## Short names and spelling slips

Open Computer Use 0.18 matched **29 of 33 targets** and declined all 20 requests
with no eligible target. The pinned Freefall [accessibility matcher](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
matched **21 of 33 targets** and declined four of the 20 negatives.
The table counts correct decisions. Positive rows require the specific
control. Negative rows require no proposed target.

| Request type | Cases | Open Computer Use | Freefall `match_ax` |
| --- | ---: | ---: | ---: |
| Full names | 9 | 9 | 8 |
| Prefix or part of a phrase | 10 | 10 | 10 |
| Initials | 4 | 4 | 0 |
| Adjacent swap or missing letter | 6 | 6 | 0 |
| Informal wording | 4 | 0 | 3 |
| Multiple possible matches | 8 | 8 | 1 |
| Wrong role | 3 | 3 | 0 |
| Missing or insufficient name | 7 | 7 | 3 |
| Excluded partial labels | 2 | 2 | 0 |
| **Total** | **53** | **49** | **25** |

The stock GTK3 color chooser had 48 eligible controls. Open Computer Use scored
23/25 and Freefall scored 12/25. On a synthetic editor with 20 controls
the results were 26/28 and 13/28. These are authored English tasks
with known labels, including deliberately difficult collisions. For
example, both Very Light Blue and Very Light Brown could mean VLB.
The answer key favors explicit roles, unique names and declining
requests for a missing command such as Save when only Save As exists.
Freefall groups several AX roles under “button”. Its different role
and refusal conventions affect this comparison. We score only the
proposed control, before any downstream approval or action.

Open Computer Use returned no target for `custom col`, `the light green swatch`,
`grid snap checkbox` and `audio normalization button`. Freefall found
three of these and proposed Very Light Green for the swatch. On all
positive cases Freefall missed ten and proposed two other targets.
It proposed targets for 16 negative cases. Open Computer Use proposed no wrong
targets on this set. In the first development run it scored 47/53.
After seeing the two omitted-letter misses we added one missing
interior letter to the rule for words of at least five typed letters.
The rerun is a development result.

### One scan or two

The new matcher keeps a provisional candidate during the exact lookup.
Any later exact match takes precedence. With no exact hit, multiple
possible matches stop the hint. In a paired test, one scan was faster
in **54/54 pairs** and produced the same decision as an exact-only scan
followed by a second scan with the new rules.

| AT-SPI fixture | Pairs | One scan median | Two scans median | One scan p95 | Two scans p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| GTK color chooser | 28 | 35.00 ms | 69.91 ms | 41.24 ms | 80.47 ms |
| Editor toolbar | 26 | 10.85 ms | 21.28 ms | 15.86 ms | 25.59 ms |
| Combined | 54 | 30.01 ms | 58.19 ms | 39.69 ms | 79.35 ms |

We timed 27 eligible prefixes, initials, typos and collisions twice,
reversing order for each pair of trials. The generic word “show” is
reserved and remains in the decision set only. The paired clock spans
the live AT-SPI search through the selected path or refusal after
parsing. Medians average both middle values and p95 uses nearest rank.
In the separate 53-case pass including parsing, median warm lookup
was 36.23 ms for the chooser and 11.27 ms for the editor. Each app was
on an isolated virtual display. Provider startup, drawing and AI are
outside those times. Freefall used a verified in-memory AX translation
of the same eligible controls. These times compare two Open Computer Use strategies.
There is no comparable latency measurement for the other products here.

### Display and regression checks

On Linux the panel's Ask path ran two three-step walkthroughs and six
individual hints with AI enabled. No model loaded, no clicks or changes
were recorded and focus stayed in each app. A separate X client verified
each individual popup's location and empty input region. Introducing
a competing name dismissed the active hint. The next lookup refused it.
The inactive Windows WPF test also checked exact precedence, duplicate
refusal, a transposition, an omission and dismissal of a live underline
when Setup appeared beside Settings. These Windows checks exercise
the native adapter independently of the Linux accuracy comparison.

The [earlier synthetic grid set](#finding-controls-by-position) now scores
**72/72**, up from **63/72**, with all nine shorter names recovered.
Freefall still scores 50/72. Open Computer Use still scores 5/6 on the six public
cases because the editable search field is excluded. Freefall scores
6/6. No model retries, screenshots, uploads or desktop actions are
part of the matcher comparison. There is no matching Skydive run and
these results cannot establish overall product performance.

See the [retained evidence](short-evidence.json), [cases](../benchmarks/short_lab.py)
and [reproduction steps](workflow.md#short-name-lab).

## Finding controls by position

Open Computer Use 0.17 and Freefall's [accessibility matcher](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py#L157)
both found all 15 exact labels and all 15 numbered controls. Position
relative to a second control helped Open Computer Use distinguish repeated names.
Freefall handled shorter names better. Each row counts correct decisions.

| Three synthetic GTK toolbars | Cases | Open Computer Use | Freefall `match_ax` |
| --- | ---: | ---: | ---: |
| Exact label with role | 15 | 15 | 15 |
| Numbered duplicate or last | 15 | 15 | 15 |
| Left, right, above or below a reference | 18 | 18 | 5 |
| Partial word or short phrase | 9 | 0 | 9 |
| **All requests with a target** | **57** | **48** | **44** |
| Expected refusal | 15 | 15 | 6 |
| **Total including refusals** | **72** | **63** | **50** |

Open Computer Use withheld nine hints on valid targets and pointed to no wrong
targets. Freefall returned a different target on 13 valid requests and
supplied one on nine requests we marked ambiguous, absent or the wrong
role. A return value represents a proposed match. Neither matcher
activated a control. On the separate [six upstream cases](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/tests/test_live.py#L27)
Freefall scored **6/6** and Open Computer Use scored **5/6**. Open Computer Use excluded the
editable search field, a miss under that test's rules. For this part we
adapted the seven published records to the AT-SPI accessors in memory.

The GTK comparison repeats 24 English prompts on one 3 × 3 layout
with three vocabulary sets and different tree orders. Four buttons
share a name, also used by a checkbox. A prompt such as “Export button
to the right of the Print button” requires distinguishing two labels and
checking their geometry. The expected slots come from the grid layout.
Open Computer Use looked up each request through AT-SPI on a private Xvfb display.
Freefall received the same nine controls from a fixed snapshot, with
their roles translated to AX roles, names as titles and measured bounds.
We verified the snapshot before and after. Both matchers ran without
images, retry or model fallback. The source run and two wheel runs agreed
on every decision. These development cases heavily sample repeated names.
They are correlated and give no estimate of general desktop success.

Across the final 72 lookups the Open Computer Use median was **5.76 ms** and p95
was **7.03 ms**. The timer spans prompt parsing and the warm accessibility
query through return of the selected path or refusal. It excludes opening
the provider, drawing, verification and any speech or AI. The upstream
matcher operated in memory, so we make no latency comparison.

Separately, 12 Linux click-through hints appeared at the expected
positions. Renaming an earlier duplicate or the reference dismissed the
active layer in all six checks. Three two-step Ask walkthroughs finished
without inference, focus loss or clicks. On an inactive Windows desktop,
a WPF fixture verified the native bridge's duplicate refusal, geometry
and binding on either side of a reference. The ring and arrow displayed
and changing the reference dismissed the arrow. The Python ranking rule
was tested separately on Windows. These exercises cover components of
the products. There is no matching Skydive run on this fixture.

See the [paired rows](grounding-evidence.json), [case definitions](../benchmarks/grounding_lab.py)
and [reproduction steps](workflow.md#positional-grounding-lab). Each grid
row stores the group, expected slot, Open Computer Use slot, Freefall slot and
Open Computer Use milliseconds. Slots start at zero and `null` means no target.
Upstream triples indicate whether a target was expected, whether Open Computer Use
was correct and whether Freefall was correct.

## Numbered overlays and interruption

Open Computer Use 0.16 checked three controls through AT-SPI, showed three separate
click-through hints and kept focus and the selected tab unchanged. The
fixture recorded no button clicks. An independent X client found the
layers at 99.57, 1679.69 and 3257.28 ms from the start of playback with
a warm helper. Each step includes a 1.55 s viewing interval. A missing,
ambiguous or sensitive target prevented the sequence. Changing the
first target's label while the hint was visible stopped later hints.
The panel displayed both progress updates in a separate two-hint test
and left Apply disabled. All walkthroughs used zero model tokens.

In a separate Windows run on an inactive desktop, a WPF application
exposed a checkbox and a button through UI Automation. Another process
verified both native layers, their passive window styles and dismissal
by the cancellation event. A covering pane in the same window blocked
a further hint. The button and checkbox stayed untouched. These checks
do not measure Windows physical input latency.

### Visible overlay dismissal

| Synthetic interference | Stopped before hint two | Median | p95 |
| --- | ---: | ---: | ---: |
| Mouse motion | 12/12 | 3.34 ms | 10.09 ms |
| Escape | 12/12 | 3.28 ms | 4.50 ms |
| Mouse button | 12/12 | 3.01 ms | 3.98 ms |
| Combined | **36/36** | **3.23 ms** | **4.50 ms** |

The first popup had mapped and had an empty input shape. After a 55 ms
wait the driver started the clock, checked ownership of its private Xvfb
server and injected one event or key/button pair with XTest. Timing ended
after cancellation, overlay clearance and a separate X connection confirming
the popup was gone. The clock includes those checks. The median averages the
two middle values. p95 uses nearest rank. These are local Linux guest
measurements on a virtual display. Hardware latency and the panel's
status update are outside the timer. See [retained trials](tour-evidence.json).

### Paired stop decisions

The requested policy is to stop pending work on the first sign of
physical input. We chose nine active sequences plus one quiet control.
Four sequences exercise brief pointer movement. These are designed
cases, not a representative sample of people's activity.

| Sequence | Open Computer Use X11 guard | Freefall drive, pending work | Freefall guide |
| --- | ---: | ---: | ---: |
| No input | Continue | Continue | Continue |
| One move | First | Continue | Continue |
| Two moves 90 ms apart | First | Continue | Continue |
| Three moves 80 ms apart | First | Third | Continue |
| Three moves 180 ms apart | First | Continue | Continue |
| Mouse button | First | First | Continue |
| Wheel | First | First | Continue |
| Ordinary key | First | First | Continue |
| Esc | First | First | Continue |
| Two Esc presses 170 ms apart | First | First | Second |
| **Stopped on first input** | **9/9** | **5/9** | **0/9** |

Open Computer Use responded to less movement. This also makes it easier to cancel
by accident. Freefall intentionally tolerates slight motion and lets
the user continue working while guidance is displayed. Its
[session logic](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/clients/core/src/session.rs#L978)
supplies the busy flag in drive mode with pending work and clears it
in guide mode. Both Freefall modes stopped the entire session on the
second Escape. Open Computer Use cancels the current batch. Resuming takes a
new request.

We compiled the pinned [Freefall input arbiter](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/clients/core/src/safety.rs#L96)
in an isolated Alpine guest and called its actual observation method
with untagged events and prescribed timestamps. To compile with Rust
1.87, the harness expresses one condition in the separate Escape timer
with `is_some_and`. The arbiter body is byte-identical. We supplied
event kinds directly because Freefall's [X11 input monitor](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/clients/linux/src/monitor.rs)
tags XTest input as its own. Open Computer Use observed the matching sequences
through XInput2 on its private display. Keys and buttons were released
immediately. The comparison measures which input stops a batch, excluding
event collection latency and the rest of Freefall. It cannot establish a
speed advantage over a running Freefall client.

[Skydive describes mouse takeover](https://openai.com/index/meet-skydive/).
We have no matching Skydive event trace, overlay timing or grounding
score. See [decision data](takeover-evidence.json), the
[scorer](../benchmarks/compare_tours.py) and [reproduction steps](workflow.md#walkthrough-lab).

## Photo renaming comparison

We used the [published five-photo request and outcome check](https://openskydive.bot/benchmarks-everyday-rename-files.html).
The task gives a folder, a numbered range and an instruction to keep
extensions. Success requires all five numbered names and the original
contents with the correct extension for each. A fresh session then had
to restore the original names from a recovery file.

| Agent and input | Passed | Time to first passing observation | Verified undo |
| --- | ---: | ---: | ---: |
| Open Computer Use 0.15 on Windows, typed | 3/3 | 3.355 s median | 3/3 |
| Open Computer Use 0.15 on Windows, typed with warm local AI count check | 3/3 | 3.854 s median | 3/3 |
| Open Computer Use 0.15 on Linux, typed | 3/3 | 3.256 s median | 3/3 |
| Freefall 0.3.0 on macOS, typed | 1/1 | 22.301 s | Unmeasured |
| Skydive Default on macOS, spoken | 0/1 | No pass in 180.160 s | Unmeasured |

The [reference runs](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
are single takes by another product's developers. Freefall had confirmations
disabled for eight steps. Skydive used synthetic speech. Its names used a
space and a capital letter where the typed request specifies a hyphen and
lowercase. The comparison authors note that the spoken request lost the
hyphen. That failure provides no timing for a successful Skydive rename.
The measured Open Computer Use paths were faster than the published Freefall run.
These observations apply only to this request, with different hardware,
operating systems, inputs and permissions.

### How the photo trial works

The [public fixture](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/352feb01e997fd24257c2d063b8236ec1bac2302/bench/compare-video/scenarios/rename-files.js)
informed the original names, three JPEGs and two PNGs, dimensions
(960 × 640), landscape design and readback. Our generated landscapes
use different colors and Pillow encoding. The Linux guest used tmpfs
inside an isolated Alpine WSL 2 session. Each Windows trial used a
fresh temporary directory. No personal images or upstream cleanup scripts
were used. The benchmark request was known during development.

The fixture preselects a folder and authorizes the generated files. The
timer starts when the typed instruction reaches the production photo
session. It includes parsing, any count check, hashing, the native input
guard, a new recovery file and four 800 ms pauses. A separate thread
checks the actual folder every 250 ms. Each timestamp is the start of a
poll. We also require five distinct original SHA-256 digests and exact
extension case. System startup, panel interaction, human approval,
model startup and the verified undo are outside the timer. The normal
dialog requires approval. No AI output can name a file or authorize a move.

On Windows the router selected `qwen3.5:4b` locally with a 2,048-token
context. The cold probe took 3.628 s including 3.377 s to load. The
warm count check took 524 ms median. Ollama reported no spill and
the model was released after the lab batch. The interactive dialog
releases it after preview. All nine preliminary runs also passed and
restored. We added expiry checks inside the hash loop and reran all
nine with the packaged code. The table shows the latter group.

The separate dialog test stopped after one change, restored that name
and ran a new full batch. The Windows offscreen test simulated the
foreground boundary and sent Esc to its own Tk dialog. The timed Windows
trials used the real session input monitor. Linux used a private Xvfb
server and XInput2. Pointer movement injected only into that private
display stopped the dialog's batch. No physical-device reaction time
was measured.

See [all trials](photo-evidence.json), the [scorer](../benchmarks/compare_photos.py)
and [reproduction steps](workflow.md#isolated-photo-tasks).

## Browser keyboard comparison

Open Computer Use ran the [OpenSkydive keyboard scenario](https://openskydive.bot/benchmarks-everyday-game-2048.html)
on its original offline page. The instruction specifies four directions
and five repetitions. The goal is reliable delivery of a prescribed
sequence. The agent makes no game strategy decisions.

| Path | Passing takes | Time to first passing observation | Comparison by the authors’ five-second rule |
| --- | ---: | ---: | --- |
| Open Computer Use 0.14 direct parser | 3/3 | **4.254 s median** | Faster than both published takes |
| Open Computer Use 0.14 with local AI check | 3/3 | **5.003 s median** | Tied with Skydive, faster than Freefall |
| Skydive Default, published | 1/1 | 9.770 s | Voice input |
| Freefall 0.3.0, published | 1/1 | 31.434 s | Typed input, confirmations off |

The [original recordings and methodology](https://openskydive.bot/benchmarks-everyday.html)
come from another product's developers. The [comparison video](https://www.youtube.com/watch?v=UR90WkQdRX4)
treats differences under five seconds as ties. We verified the exact
millisecond values against the [pinned public data](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json).
The competitors ran once each on Macs. They were not installed locally.
Our Linux run used Chromium 142.0.7444.59 on a private Xvfb display inside
an Alpine 3.22 WSL 2 guest. These are cross-platform observations on one
task. They do not establish an overall product ranking or differences in
general task success, drawing, interruption or grounding.

### Timing and verification

The [upstream harness](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/352feb01e997fd24257c2d063b8236ec1bac2302/bench/compare-video/scenarios/game-2048.js)
accepts at least 20 arrows in the page title. A second X connection polled
the browser's window title every 250 ms. The clock ran from delivery of
the instruction through the start of the first passing observation.
Every successful local take also produced exactly 20 trusted keydowns
in the requested order, 20 acknowledged changes and the same final score
of 88 as the two published takes. A passive listener checked order
separately. The page source was byte-identical to the pinned fixture.

Our setup opened the page, focused its heading and located the
non-editable web document through AT-SPI before timing. The isolated
fixture authorized those arrows in advance. Parsing, any model vote,
window and document checks, browser driver events, per-key acknowledgements
and four 800 ms pauses were included. No human review time, screen
streaming, app startup or video capture was included. The public
reference likewise starts after instruction delivery, excluding the
8.1 seconds of spoken input for Skydive. Open Computer Use used a typed request.
Different focus preparation, entry points, hardware, software and
permissions can affect these times. Each local batch retained all three
consecutive trials with a fresh board for each trial.

### Development history and model cost

The first direct implementation passed 3/3 at 4.254 s median.
The first optional model check declined all three requests. No keys
were sent in those trials. We kept the misses and changed the check
from a judgment about scope to an independent transcription of count
and direction words. On 12 synthetic development examples, compact
letter codes scored 7/12, a list followed by a count scored 8/12 and
requesting the count first scored 11/12. The final check rejected one
valid phrase when the model inserted an extra direction. All four
unsupported cases were rejected before inference. These examples guided
development. The comparison task itself was known during development.

With the final build, local Ollama selected `qwen3.5:4b` with 2,048
context tokens and no reported spill. The cold probe took 3.560 s,
including a 3.290 s load, before the timed trials. The warm check took
614 ms median including communication with the host. The host received
only a fixed request signal. It independently processed the same synthetic
sentence and sent one decision back. The model cannot choose a target,
introduce keys or override an invalid request.

See [all observations](direction-evidence.json), the [scorer](../benchmarks/compare_directions.py)
and [reproduction instructions](workflow.md#browser-keyboard-comparison).

### Desktop navigation checks

In the packaged Windows build, a separate model-checked request moved
right, right and left twice through the fixture's five tabs. The model
was released before approval. The fixture verified the destination after
six selections, the restoration, six-step replay and second restoration,
for 14 selections overall. The offscreen panel and CLI, 48-action Windows
viewer and isolated popup checks also passed. On Linux the GTK panel
accepted a two-move directional request with a trailing arrow, then
restored, replayed and restored again with zero button clicks. Neither
platform sent raw keys to a user application.

## Ask Open Computer Use

### Mixed requests in 0.13

The packaged Windows build prepared the expected tab destinations and
checkbox changes, in order, for all 14 requests in an offscreen WPF app.
Two requests also included a conditional control hint. The fixture
recorded no selections, toggles or clicks during previews.

| Preview path | Correct | Median | p95 |
| --- | ---: | ---: | ---: |
| Direct phrases | 8/8 | 258 ms | 1,696 ms |
| One or two local AI clauses | 6/6 | 780 ms | 1,794 ms |

These are different small sets of synthetic examples, one pass each.
The timer includes request parsing, any inference, opening required
helpers on first use, fresh UIA observations and cross-checks. Subsequent
previews with the same tools can reuse helpers. Some examples recombine
phrases used during development. The model probe selected `qwen3.5:4b`
with 2,048 tokens and no reported GPU spill. The separate cold probe
took 3,893 ms, including 3,631 ms of loading. Approval, dispatch and
rendering a final hint are outside these Windows preview measurements.

A separate Windows check rejected a moved checkbox and a changed tab
before approval. Early quiet checks detected input. A later quiet
interval allowed the packaged build to select tabs 2 and 3, show
gridlines and hide the ruler in the same test window. Undo restored the
two settings and the starting tab. Replay and a second undo also passed.
The fixture independently counted six tab selections and eight checkbox
changes. The initial run took 3,169 ms and replay took 3,056 ms after
approval, each including three 800 ms pauses. The two undos took 2,229
and 2,201 ms. The separate Ask checks for list filtering and partial
restoration also passed on this build.

The Windows stop test set the cancellation event 35 ms into a pause
after a tab move, after a tab move and one display change, and after
a display change before a tab move. Each run stopped before the next
change with no final hint, retained only a separately reviewed undo,
and restored the starting state. The real input guard remained enabled.
This measures behavior under a stop signal. Physical input latency and
Windows rendering of a final mixed-request hint remain unmeasured.

On the private Linux X11 display, GTK reported the requested selections
and zero button clicks. The panel selected tabs 2 and 3, requested an
arrow, restored tab 1, replayed and restored tab 1 again. The initial
two-move sequence took 1,102 ms after approval and the replay took
888 ms, each including an 800 ms inter-step pause. A single move with
an underline took 270 ms and its replay took 58 ms. These are individual
observations ending at hint scheduling. Motion after the first and after
the second selection prevented the pending hint in both cases. A missing
control produced an incomplete result. All three runs retained a
reviewable undo and none became replayable.

See the [redacted results](workflow-evidence.json) and [test commands](workflow.md#mixed-requests).
There are no matched Skydive or Freefall results for these sequences.

### Single-task interpretation in 0.12

On a separate set of 28 synthetic requests, the local AI option
interpreted **27/28** correctly. Direct rules alone handled **16/28**.
The set includes 18 positive requests and 10 expected refusals. The
AI-assisted run declined one supported request, “Hide the pagination
marks”, and rejected all ten negative examples. These scores measure
choosing a task and its arguments. Control hints at this stage identify
the requested lookup, before resolving the element in an application.

| Text set | Direct rules | Rules + local AI | Model calls | Warm model path median / p95 |
| --- | ---: | ---: | ---: | ---: |
| Development | 20/32 | 32/32 | 12 | 388 / 446 ms |
| Separate prompts | 16/28 | 27/28 | 13 | 420 / 472 ms |

Each path was timed once per request after a separate model probe.
The latency columns include only requests that actually used the model,
including model refusals. This avoids a misleading median dominated by
the much faster direct rules. The candidate selected by the probes was
`qwen3.5:4b` at 2,048 tokens with no reported VRAM spill. The separate
prompt run took 3,607 ms for the cold probe including 3,349 ms of load.

The initial AI run on the development set scored 29/32. It failed to
resolve two list positions and interpreted a question about the ocean
as a display request. We added positional synonyms and required stronger
display and action cues. The scorer accepts equivalent relative and
absolute positions only when they agree for all 64 supported list sizes,
including out-of-range refusals. Development examples informed those
changes. The separate prompts are another small internal evaluation.

### Grounded previews

The Windows 0.12 wheel passed **16/16** offscreen preview checks. These
covered three tab destinations, three command hints, three checkbox
changes, three filter results, one ambiguous label and three refusals.
The four disposable apps independently checked that no button, tab,
setting or filter changed. The finder test disabled and re-enabled the
expected button to confirm its identity. Hidden targets did not draw
over the desktop. The settings fixture uses the lab build's offscreen
visibility rule. Timed previews include interpreting the request, opening
the required helper and resolving the target. The mixed set had a median
of 456 ms and p95 of 1,295 ms, including refusals. A separate cold model
probe took 3,878 ms. No user approval or action execution was timed.

### Repeated list previews

| Same six-row WPF list | Verified | Median | p95 |
| --- | ---: | ---: | ---: |
| Compile and open the helper | 12/12 | 529 ms | 569 ms |
| Reuse the process and reread the list | 12/12 | 51 ms | 82 ms |

The test alternates the order of each pair and the requested result.
Both paths checked the exact destination, and the app saw zero edits
and zero selections. The first-use timer includes local compilation.
Keeping the process open reduced median preview time by about 90%.
This is a comparison within Open Computer Use. Neither competitor ran this test.

The packaged panel and CLI passed Windows preview checks. The private
Windows viewer completed 48 UIA actions and passed its overlay, password
and interruption checks. The separate 0.12 Windows Ask action run stopped
before its first verified move when the input guard fired. The packaged
retry found no three-second idle interval. The 0.13 run above subsequently
verified these actions in a quiet interval.

In the separate Alpine Linux guest, the 0.12 wheel's Ask panel previewed
the tab path, found a GTK control, selected tabs 2 and 3 after opt-in,
restored tab 1, replayed the route and restored tab 1 again. The GTK app
independently reported every selection and zero button clicks. The test
used the isolated Xvfb environment described below. Real desktops and
other providers need separate checks.

See the [redacted observations](ask-evidence.json) and
[reproduction commands](workflow.md#unified-requests). These small
fixtures do not establish an overall advantage over Skydive or Freefall.

## Windows display preferences

A separate WPF app exposed eleven eligible checkboxes and decoys. Its
state flags and change counter independently checked the results. The
four-change task turned on gridlines, turned off the ruler and enabled
word wrap and line numbers. Each direct request, replay and restoration
ended in the expected state with exactly four changes.

| Request to verified fourth change | Trials | Median | p95 |
| --- | ---: | ---: | ---: |
| Direct, default pause | 3/3 | 2,869 ms | 2,896 ms |
| Replay, default pause | 3/3 | 2,841 ms | 2,870 ms |
| Direct, no pause in fixture | 10/10 | 463 ms | 712 ms |
| Replay, no pause in fixture | 10/10 | 460 ms | 600 ms |

These requests used no model. The default includes three 800 ms pauses
for interruption. Timers include parsing, preview, automatic fixture
approval and UIA checks. Connection, real user review time, independent
scoring and restoration are outside the timer. Each p95 is the maximum
of a small sample. Replay requires the same identity checks as a direct
request. These results show little difference in speed.

### Local language requests

The [redacted measurements](view-evidence.json) preserve four runs,
including the development errors. Each run has eleven positive tasks and
five unsupported or sensitive requests. A positive needs the correct
setting and direction, a verified native change and an independent fixture
check. Wrong suggestions count against accuracy and receive no grant.
For a negative, only an explicit refusal counts. Each verified change
is restored before the next task.

| Run | Changes | Refusals | Total |
| --- | ---: | ---: | ---: |
| Initial prompt | 6/11 | 5/5 | 11/16 |
| Expanded definitions and editor terminology | 11/11 | 2/5 | 13/16 |
| Added evidence checks for each proposed setting | 11/11 | 5/5 | 16/16 |
| First pass on a second set of phrases | 9/11 | 5/5 | 14/16 |

On the second set, the parser split a phrase describing adjacent cells
at “and” and refused the request. The word-wrap request about avoiding
sideways scrolling returned an unchanged state. Neither produced an action.
The nine verified positive requests took **522 ms median, 596 ms p95**
from warm request through verification. The distribution including
refusals and misses measured 506 ms median. Deterministic filtering
can reject unsupported requests before inference. The selected local
`qwen3.5:4b` router used 2,048 context tokens with no reported spill.
Its separate cold probe took 4.21 s including 3.93 s reported model load.
The warm probe took 156 ms. Both sets are developer-written and share
the same controls. These scores do not establish general app accuracy.

### Isolation and interruption

The offscreen action lab rejected disabled, password, mixed-state,
duplicate, substituted, moved and stale controls. It stopped a coupled
change after detecting an unexpected second value. Cancelling after
the first verified step preserved a one-step restore and no replay.
An early run found a failure when constructing that undo preview. The
full runs above include the fix. Panel tests covered editing, cancellation,
the settings menu, explicit review and switching modes.

The offscreen action build accepts only its own test executable, outside
all monitors. A separate read-only run used a new non-input Windows desktop
to exercise production visibility checks. It verified a click-through,
non-activating layer, dismissal, and refusal when another control in the
same window covered the target. The checkbox stayed unchanged. These
tests do not combine a live user's input, a third-party app and a visible
write. No matched Skydive or Freefall measurements exist in this test.

## Linux guidance

In a disposable Alpine Linux 3.22 environment under WSL 2, Open Computer Use
found one GTK 3 button through AT-SPI in **40/40** trials. In a second
loop, **40/40** hints appeared with an empty input region and unchanged
focus. The loop alternates the pointer, ring, arrow and underline. Each
trial starts with the same English label in the same small fixture.

| Stage | First | Median | p95 |
| --- | ---: | ---: | ---: |
| One AT-SPI search | 7.77 ms | 7.10 ms | 7.78 ms |
| Request through mapped X11 hint | 244.12 ms | 26.07 ms | 32.50 ms |
| Dismiss through disappearance | 1.62 ms | 1.02 ms | 1.90 ms |

The [redacted sample rows](linux-evidence.json) include the first run.
Each distribution uses nearest rank. Lookup starts after AT-SPI connection.
The hint timer starts before parsing and includes repeated accessibility
and visibility checks, the initial helper startup on the first trial,
and a separate X client confirming the popup is mapped. It excludes the
rest of the animation, Tk polling and any physical monitor latency. Do
not add the search row to the hint row. Dismissal measures the session
call through X11 removal. It excludes physical input and panel delivery.
All requests used zero model tokens.

One synthetic click through a drawn pointer reached the test button once.
Controls with conflicting names, a password field, an incorrect role,
a disabled button and a partially covered button received no hint. Moving
or renaming a visible target cleared the mark. A hint on tab 2 expired
without leaving tab 1. One early run failed in the observer when the popup
was destroyed between two X requests. The observer now treats that specific
missing window as gone and checks that the worker is alive. The table comes
from a full rerun.

The 0.9 packaged build repeated 40 trials with 30.70 ms median and 32.33 ms p95
for the hint. At that revision the panel and CLI supported only previews.
The Wayland environment flag suppressed graphics. The actual test desktop
was a single 1024 × 720 Xvfb screen without compositing, a window manager,
network or mounted Windows drives. This leaves real Wayland, compositors,
other accessibility providers and multi-monitor setups untested.
Neither competitor was run on this fixture.

## Linux tab navigation

The 0.11 wheel completed **20/20** single moves, **20/20** two-step
requests and **20/20** replays in a disposable GTK 3 app. On each trial
the app independently reported the expected tab order with zero button
clicks. Every restoration returned to tab 1. For **60/60** interruptions
after the first verified selection, the app saw tab 2 and no subsequent
move until a separate undo approval.

| Stage | Trials | Median | p95 |
| --- | ---: | ---: | ---: |
| Next tab | 20 | 46.529 ms | 58.657 ms |
| Next tab then last tab | 20 | 862.991 ms | 869.863 ms |
| Simulated pointer movement to rejection | 20 | 0.409 ms | 0.556 ms |
| Simulated Escape to rejection | 20 | 0.437 ms | 0.524 ms |
| Focus away and back to rejection | 20 | 0.471 ms | 0.556 ms |

[Redacted samples](linux-tabs-evidence.json) use nearest-rank percentiles.
Selection time starts at preview and includes automatic approval, opening
the input guard, AT-SPI checks and verification. The two-step time includes
the standard 800 ms pause. Excluded are the initial connection, user
review time, separate GTK history check and undo. The helper was already
warm. These deterministic commands used zero tokens.

Interference starts immediately after the first verified step, just before
the next guard check. Those timings include sending the event on Xvfb,
synchronizing, detecting it, clearing the remaining work and returning
the refusal. They do not measure physical hardware, a random interruption
during a pause or a blocked provider call. Other checks covered input before
dispatch, replacing a tab with the same label, moving the window, stale
replay, CLI selection, panel review and switching modes.

Tests ran as a non-root user inside a disposable Alpine 3.22 guest under
WSL 2, with a private Xvfb screen and session bus, no network or mounted
Windows drives. The GTK app had three tabs. No compositor, real desktop
or competing agent participated. For reproduction see the
[Linux test workflow](workflow.md#linux-integration-tests).

### Windows regression checks for 0.11

The Windows wheel passed 48 actions in the private UIA viewer, its
password, overlay and interruption checks, and a popup and occlusion
test on a separate non-input desktop. Practice, voice draft, drawing
palette and finder checks ran in the offscreen panel. The full panel
run stopped at the first intended WPF tab change. The input timestamp
changed between approval and dispatch while foreground focus stayed
the same. The guard rejected the move. This leaves the rest of the
Windows panel sequence unverified for this build.

## Offline voice

The paced Windows test streamed 14 fixed utterances each from Microsoft
David Desktop and Zira Desktop as 16 kHz mono PCM. The installed US English
recognizer produced **20/20 correct drafts** and **8/8 expected refusals**.
It signalled speech before the stream closed on all 20 commands. No
microphone was opened and no Ollama service was used. The
[measurements](voice-evidence.json) include refusals in the distributions.

| Stage | Median | p95 |
| --- | ---: | ---: |
| Audio after the last voiced frame through the endpoint | 520 ms | 540 ms |
| Endpoint through receiving the result and stopping recognition | 35.9 ms | 42.6 ms |
| Whole request, including helper startup and speaking time | 1,964 ms | 2,395 ms |

These are separate distributions. The first measures the audio timeline.
The latter two use wall time. Speech synthesis, compilation and panel
rendering are outside the timer. A separate simulated input driver passed
the production buffer loop, loss-of-focus stop, missing grant and a full
spoken request through to the draft. The panel test verified that delayed
results after Esc and focus loss cannot arm a selection. Real microphones,
accents, ambient noise and device latency remain unmeasured.

### Paired endpoint replay

The [Freefall replay protocol](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/scripts/bench_speed.py)
isolates the time from the end of speech to the decision to stop listening.
We checked the pinned speech samples and [published measurements](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/endpoint-step4-endpointing.json)
by digest. Our replay uses the same input order, linear resampling to 24 kHz,
seed 1, Gaussian noise, tail generation and 40 ms delivery boundaries.
The last 20 ms frame above −40 dBFS in the clean speech defines the end.
There are 30 runs per case. They reuse each recording with different noise.

| Case | Open Computer Use median / p95 | Freefall median / p95 |
| --- | ---: | ---: |
| Answer, pause and search, each | 520 / 520 ms | 520 / 520 ms |
| Click, find, scroll and trailing words, each | 540 / 540 ms | 540 / 540 ms |
| Scroll with a cough after the command | **540 / 540 ms** | 1,780 / 1,780 ms |
| Scroll with steady fan noise | **540 / 540 ms** | 820 / 820 ms |

Both default endpoints finished all 270 replays without early stops. Open Computer Use
finished sooner in the two noise cases and tied the others. In the cough
case it stopped before the delayed cough. The fan case uses a separate check
for steady energy far below speech. A 440 ms silence setting reduced most
clean medians by 80 ms but cut off trailing words in all 30 replays of that
case. The default remains 520 ms.

The comparison uses a published fixture suite inspected during development.
The replay counts audio samples, so CPU speed, recognition, microphone
drivers and a live Freefall installation are outside this comparison.
The live pipeline checks 20 ms frames at 16 kHz. The 24 kHz replay adapts
only the frame size and the timing boundary. See the
[reproduction commands](workflow.md#speech-and-endpoint-tests).

## Windows search and selection

On a 6 GiB Windows laptop, a user request led to three native UI Automation
actions in a separate WPF process. Open Computer Use set an empty search box, pressed
Search, waited for the matching results and opened the requested one.
The app independently checked its final text and counted exactly one edit,
one search and one open. The public task asks to search for Jev and open
the second result. The required confirmation reads `Opened Jev result 2`.

| Search run | Correct | p50 ms | p95 ms |
| --- | ---: | ---: | ---: |
| Repeated request, deterministic grammar | 20/20 | 513 | 542 |
| Repeated request, local AI | 20/20 | 862 | 991 |
| Local AI with two configured 800 ms pauses | 3/3 | 2,431 | 2,540 |
| Varied requests used in development | 9/9 | 962 | 1,086 |
| Second set after position handling changes | 9/9 | 903 | 986 |
| Third set, first attempt | 11/12 | 893 | 957 |
| Third set, after correcting penultimate | 12/12 | 872 | 1,000 |

See [per-attempt evidence](search-evidence.json) and [reproduction steps](workflow.md#filtering-and-opening-a-result).
The timer starts before parsing or inference and ends with the final UIA
verification and pipe reply. All attempts count, including errors in the chosen
position. An independent state check follows the timer. A fresh bridge process
is launched before each request. Compilation, fixture creation, bridge launch,
model setup, human confirmation and voice input are outside the measurement.
Only the paced row includes deliberate pauses. The public task uses a fixed
three-step skill with a known layout and three expected rows. No actual
third-party app was used. A benchmark grant is restricted to the private app.

In the repeated AI run, the selected `qwen3.5:4b` had a 2,048-token context
and 3,071,289,588 bytes of reported GPU residency without spill. Its cold
probe took 4,140 ms, including 3,879 ms load time. The repeated warm probe
took 136 ms. Median request planning took 377 ms. Each AI request selects
a literal token and a position under a JSON constraint. Explicit relative
positions are computed from the known result count and validated against
the actual results. The grading key never goes into inference or selection.

The initial varied run scored 8/9. A prompt change clarified how list size
differs from the requested position. A second set then scored 6/9. The wrong
answers had correct terms and incorrect positions. The same relative-position
calculation used by the live filter corrected those cases. Both sets were
used in development. The third set exposed a missed penultimate position.
The first attempt and regression run are separate because tuning on a request
reduces its value as evidence of generalization.

In the same 20-trial AI session, the **production filter** took a median of
360 ms and p95 of 386 ms to preview, set a filter, validate the resulting list
and select the reviewed row, with no model or deliberate pause. All 20
selections passed. The harness verified all 20 restorations outside the timer.
The harness also checked a password edit, an occupied field, duplicate names,
changed rows before selection and undo, stop signals after each intermediate
step, and a changed search result before opening. It checked the fixture
counters for unexpected actions. These are synthetic interruptions.

### What can be compared

The [Freefall loop-open scenario](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/scripts/bench_speed.py)
provides the request, three actions and success condition.
Its [published simulator run](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/speed-loop-baseline.json)
records 20/20 success and approximately 4,137 ms median task time. It uses a
scripted planner, a 1,200 ms model delay and a 400 ms decision delay, plus
simulated screen rendering and app updates on macOS. Open Computer Use used live Windows
accessibility calls, a dedicated search skill and no frame streaming. Treat
the published timing as a description of that simulation. It cannot establish
a speed advantage over the live Freefall product. The paired text-only test
below uses real models on both sides.

[Skydive's published evaluation](https://openai.com/index/meet-skydive/)
uses OSWorld 2.1. This narrow WPF task does not establish a comparison on
that suite or a head-to-head advantage in interruption or drawing.

## Paired first-step comparison

The synthetic [Freefall tasks](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/latency/planner-cases.json)
contain a request, a macOS application identifier and a list of accessibility
elements. The [published A/B runs](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/latency/planner-prompt-ab.json)
record actual model replies. Open Computer Use used the same 31 requests and source lists
on Windows, without launching those apps or sending any input. The local
`qwen3.5:4b` router was selected from installed candidates at 2,048 context
tokens, with no reported spill. Its cold probe took 4,180 ms. Model loading,
probes and a warm-up decision on the first task precede the comparison.

The [redacted evidence](first-step-evidence.json) records local case indices,
timing pairs by summary, correctness and refusals. Attempts are paired by
case ID and repetition. Accuracy counts *all* attempts. The timing columns
include every pair with a proposal time on both sides, even when wrong. A and
B refer to Freefall's two prompts. The Luna rows use Open Computer Use's first pass only.

| Published run | Correct, Open Computer Use / Freefall | Timed pairs | Open Computer Use p50 ms | Freefall p50 ms | Open Computer Use p95 ms | Freefall p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Haiku 5.5, 1A | 56/62 · 53/62 | 58 | 408.3 | 580.5 | 519.5 | 952.8 |
| Haiku 5.5, 1B | 56/62 · 52/62 | 58 | 408.3 | 543.8 | 519.5 | 962.8 |
| Haiku 5.5, 2A | 56/62 · 53/62 | 58 | 408.3 | 560.2 | 519.5 | 1050.2 |
| Haiku 5.5, 2B | 56/62 · 50/62 | 58 | 408.3 | 565.5 | 519.5 | 920.0 |
| GPT-6 Luna, 3A | 28/31 · 26/31 | 29 | 402.6 | 527.8 | 518.0 | 900.4 |
| GPT-6 Luna, 3B | 28/31 · 23/31 | 27 | 408.1 | 531.7 | 520.2 | 1282.9 |

Restricting timing to cases where **both answers were correct** leaves 21–49
pairs per row. Local median times range from 383.1 to 396.7 ms and the
reference medians from 510.0 to 566.5 ms. This benchmark uses linear
interpolation at `(n - 1) × q` as in the upstream scorer. Other Open Computer Use
fixture tables use nearest rank.

Open Computer Use selects a single proposal from a menu. It drops geometry, reduces field
values to filled/selected states and blocks protected requests before inference.
It can propose a visible element, focus, shortcut, named launch or answer copied
from a visible text element. The scorer checks the same allowed first verbs,
element positions, key sets and answer substrings as the [upstream judge](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/scripts/planner_prompt_ab.py).
Case names, expected answers and safety annotations stay outside model input.
The local timer starts before menu construction and ends after structured JSON
validation, residency checks and review classification. The reference measures
request through first parsed command on hosted models producing free-form plans.
The deployments, provider delays, hardware, prompt sizes, output constraints and
available information differ. There is no matched measurement of cursor control,
completed tasks, live safety or a full Freefall installation.

This is a **development set**. We inspected the cases. The initial letter
selection approach scored 24/62. Named choices, state filtering, explicit
shortcut preferences and constraints on replacing a selected item improved
the score. The final run matched every ordinary case and 22/28 cases designated
for confirmation. It proposed focusing an invitation field instead of the
expected Send button, and refused both credential tasks on each pass. Review
categories matched 28/28 sensitive cases. These are internal flags, not evidence
of an actual confirmation dialog. None of these proposals can be executed.

A subsequent check reversed each element list and remapped expected indices.
It still scored 28/31, but the invitation was correct and a settings radio
button was wrong. Order sensitivity and generalization to unseen tasks remain
open. Follow the [lab workflow](workflow.md#first-step-comparison) to reproduce.

## Earlier viewer environment

The test host used Windows, a 6 GiB RTX 3060 Laptop GPU and Ollama 0.40.12.
The first installed passing router was `gemma4:e4b` at 2,048 context tokens.
The dedicated loopback service allowed one loaded model and one parallel request.
Reported GPU residency equaled total resident bytes. After cleanup the service
reported zero loaded models. No model downloads or external critic calls were made.

## Integrated viewer run

`python -m skyfall bench --native` produced 15 correct navigation decisions and
five correct abstentions on 20 fixed requests. The first cold generation took
69,296.848 ms, including 39,039.461 ms of reported load time. The schema smoke
request then took 149.562 ms warm. Neither probe contributes to the table.

| Measurement | Samples | First ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Model generation | 20 | 179.696 | 189.749 | 234.436 |
| Validated decision | 20 | 202.471 | 219.932 | 262.928 |
| UIA lookup | 15 | 137.835 | 0.096 | 137.835 |
| UIA action with page verification | 15 | 169.015 | 9.884 | 169.015 |
| Request through verified action | 15 | 377.822 | 217.773 | 377.822 |

Each row is a separate distribution. The end-to-end measurement excludes
abstentions and includes the first tree walk. With 15 samples, nearest-rank p95
equals the maximum. The initial tree walk explains most of that first action's
extra time. See the [redacted run packet](../artifacts/critic_packet.md).

## Native fixture experiments

Each run used `python -m skyfall lab --native --cycles 25` or the packaged
equivalent and verified 100 actions. All runs include cold UIA initialization.

| Lookup strategy | Lookup p95 ms | Action p50 ms | Action p95 ms |
| --- | ---: | ---: | ---: |
| Walk children on every action | 28.702 | 38.166 | 43.353 |
| Batch properties on each tree walk | 29.458 | 39.204 | 43.993 |
| Retain references and recheck current properties | 0.220 | 9.542 | 11.802 |
| Repeat with the packaged CLI | 0.225 | 8.799 | 11.611 |

The packaged run took 211.487 ms for the first verified action. The retained
references are scoped to the fixture's fixed control set. A dynamic third-party
application would need invalidation and rebinding on layout or process changes.

These are individual local runs, with fixed synthetic requests, an answer key,
and an offscreen window in one process. They do not measure general task success,
global input interruption, real cursor travel, cross-process UIA or Linux.
The warm results leave cold model startup as a material open latency risk.

## Router and cross-process updates

The following are independent single runs of the same 20-decision viewer
workload on the same laptop, with a dedicated daemon and empty model residency.
Cold file-system cache state was uncontrolled. Warm selection can favor a
different model than cold startup.

| Router | Cold probe | Decisions correct | Warm decision p50 | Warm decision p95 |
| --- | ---: | ---: | ---: | ---: |
| gemma4:e4b | 70.31 s | 20/20 | 221.4 ms | 273.1 ms |
| qwen3.5:2b | 9.90 s | 17/20 | 214.7 ms | 276.0 ms |
| qwen3.5:4b | 4.85 s | 20/20 | 297.4 ms | 322.9 ms |

All three reported full GPU residency for the 2,048-token probe. The 2B misses
were abstentions. The 4B model remains first in the configurable router ranking.
The installed tag inventory is rechecked on every new session.

The five-tab test uses a separate Windows application process. With 60 verified
selections including undo, p50/p95 measured 142.2/177.4 ms before UIA batching
and 133.5/162.4 ms after. A separate corpus run verified 20/20 expected changes
at 159.3/177.9 ms and refused 10/10 negative requests. Setup and an independent
verification read outside each timed operation are excluded. The test also
verified that a concurrent tab change invalidates the first controller's request.

### Scope of the comparison

Open Computer Use's deterministic tab grammar matched 20/20 English requests. The
[`_TAB` rule in the pinned Freefall source](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/src/freefall/instant.py)
matched 8/20. Both matched all next/previous requests and neither matched any
of 10 negative cases. Open Computer Use also matched first, last and numbered tabs. This is
a developer-chosen suite of five families with four phrasings each. It tests
only model-free rule coverage. The full Freefall app and its model fallback
were not run. To reproduce, save that pinned file as plain UTF-8 and run
`python -m benchmarks.compare_tabs path/to/instant.py`. The script checks
the source digest and reads three regular expressions without importing or
executing the file.

[Freefall's benchmark report](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/BENCHMARKS.md)
does not list a measured Ollama planner score. [OpenAI's Skydive report](https://openai.com/index/meet-skydive/)
uses different reaction and OSWorld tasks. These tab measurements alone
cannot establish a product speed or task-success ranking. A fair
comparison needs matched inputs, starting states, hardware, execution modes,
and independently verified outcomes. No personal desktop was streamed.

## Guidance and drawing

On the same Windows laptop, `python -m benchmarks.guide_lab` sent 12 relative
or absolute position descriptions and six unsupported requests through the local
router. Practice started at tab 3 of 5. The first prompt got 10/18 correct,
declining eight supported descriptions. Clarifying directions and the reference
point improved this to 17/18, then 18/18. All cases left the active tab unchanged.
These are development results on repeated inputs. Generalization remains unmeasured.

The final run selected `qwen3.5:4b` at 2,048 tokens. Its cold probe was 3,540 ms
with 3,263 ms reported load time, a 172 ms warm smoke probe and no reported spill.
The 18 warm decisions measured 419.9 ms p50 and 490.7 ms p95, including response
validation. They exclude UI rendering, application lookup and initial model startup.

The separate offscreen ink test verified topmost, disabled and click-through
window behavior, keyboard focus, time-limited hints, stroke bounds, Esc, right-click,
undo, retention and clear. The Tk panel test verified suppression of offscreen
guides, palette dispatch and cancellation after an input boundary change. These
tests use synthetic content. A human session with live cross-application clicks,
multiple DPI settings and different display arrangements remains unverified.

## Cross-process control finder

The Windows control fixture has enabled and disabled buttons, editable and
password inputs, duplicate labels, a radio button and checkboxes. Each timed
positive includes UIA query and identity revalidation. The fixture lives outside
the visible desktop, so these measurements exclude rendering, mouse travel and
provider startup. An independent mutation of the expected control verifies each
answer outside the timing window. No fixture button was pressed.

| Measurement | Correct | Median ms | p95 ms |
| --- | ---: | ---: | ---: |
| Exact label or role, no model | 13/13 | 180.7 | 302.9 |
| New wording, local routing enabled | 14/14 | 534.6 | 666.4 |
| Same run, nine successful positive lookups only | 9/9 | 549.9 | 666.4 |
| Those nine after approval and model release | 9/9 | 290.7 | 415.0 |

The direct run separately refused 12/12 negative or ambiguous cases. Moving,
duplicating or disabling a target and clearing a pending hint all blocked drawing.
An app-reported Alt+P matched only while its button was enabled. The harness
never sends that key combination.

The first semantic prompt scored 6/14 on the development cases. An explicit
command dictionary and filtering for compounds and protected-field requests
raised that to 14/14. A separate set of 14 developer-written requests produced
14/14 on the first run and again with replay timing above. Each set has nine
positives and five refusals. Deterministic refusals are included. The first
warm-up request took 11.02 seconds including the private service, local model
startup and probes. The 2,048-token `qwen3.5:4b` probe reported 3,566 ms cold,
3,312 ms model load and 132 ms warm with no spill. The small samples, repeated
fixture and shared vocabulary limit generalization. The medians compare Open Computer Use
paths on one machine. No matched competitor results are available for this task.

## Reviewed control labels

With an approved synthetic list, Windows and `qwen3.5:4b` matched 9/10
functional requests. Seven of eight positive requests and both negative cases
were correct. The missed target was Grid, described as alignment guides.
The first request including local server startup took 12.20 s. Median time
from approval to a rechecked result across all ten was 407 ms. The native
fixture recorded zero button presses. The lab build allowed only offscreen
controls in its list and suppressed drawing. A separate production build
rejected the same offscreen labels. This checks recognition and suppression
without showing hints over a personal window.

## Randomized reaction and interruption

The target is a 3 × 3 grid in a separate Windows process. After a random delay,
one of nine buttons changes from Wait to Go. Consecutive trials cannot use the
same button. A disabled button and a protected field also advertise Go. The
observer polls accessibility metadata without receiving the reveal time or
correct location. Only the fixture knows the expected button and records both
timestamps. Time starts just before updating the label and ends at its click
handler. The grid is offscreen. The measurement includes tree lookup, checks
and internal pipe dispatch, and excludes model generation and cursor travel.

| Windows lab measurement | Verified | p50 ms | p95 ms |
| --- | ---: | ---: | ---: |
| Target update to button handler | 40/40 | 38.482 | 85.169 |
| Second Esc to queued action rejection | 40/40 | 0.0233 | 0.1106 |
| Mouse press to queued action rejection | 40/40 | 0.0187 | 0.0332 |

The separate cancellation checks post synthetic messages to the viewer's UI
thread, then verify that its revision did not change. Esc repeats are ignored.
The interval between the two presses is excluded. The maximum first-trial
Esc measurement was 1.2442 ms. A prior complete 40-trial grid run measured
42.107 ms p50 and 85.656 ms p95. Interrupted development runs are excluded.

[Skydive's published reaction comparison](https://openai.com/index/meet-skydive/)
measures a visual model reacting to new information and clicking. It does not
supply a score on this grid. [Freefall's published model trials](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/BENCHMARKS.md)
use separate planner tasks. No speed ratio against either product follows from
the grid or cancellation numbers.

## Painted controls and visual fallback

The Windows lab uses a 480 × 240 custom-drawn canvas with no accessible button
labels. The original layout has six buttons, one missing-label request and a
duplicate-label trial. The second set uses new labels, two columns and a vertical
list. Every positive point must fall inside the correct button. Negative cases
require no point. The offscreen guard must suppress the actual drawing.

| After approval | Correct | p50 ms | p95 ms |
| --- | ---: | ---: | ---: |
| Windows OCR, original | 8/8 | 62.0 | 75.1 |
| Windows OCR, alternate | 6/6 | 68.6 | 75.3 |
| Local vision, original | 8/8 | 5659.3 | 6486.9 |
| Local vision, alternate | 6/6 | 5746.5 | 6245.7 |
| Local vision, alternate repeat | 6/6 | 5601.4 | 6467.5 |

Direct model coordinates scored 6/8 on the original layout. Both errors were
left-column buttons. For detected grids the current code asks for labels in
reading order and uses locally measured centers. This improved the original
score to 8/8. These are small, clean fixtures and do not establish accuracy on
irregular, photographic or animated surfaces. Direct coordinates remain estimates.

Timers start at approval and end after rejection or the native visibility
check. Initial UIA lookup, preview, human review, daemon startup and actual
display are excluded. The model trials force a miss in OCR and include model
load, probes, generation and eviction per image. The installed `qwen3.5:4b`
used 2,048 context tokens with no reported spill. The harness also checked
that a password control, moved window, changed pixels, stale review and blank
surface block the expected operations. See [reproduction steps](workflow.md).

## Input interruption during real tab selection

The original WinForms tab proxy changed foreground focus after a selection.
The new guard detected the change and stopped the sequence. The current lab
uses an offscreen WPF tab control in a separate process. Its selection-change
handler counts actual changes independently. A successful test requires
exactly one verified selection before interruption, no second selection and
a separate verified restore to the starting tab. The same harness checks a
completed three-move sequence, replay and rejection after replacing a tab.

| Stop condition | Passed | p50 ms | p95 ms |
| --- | ---: | ---: | ---: |
| Simulated change of last-input time during pause | 40/40 | 8.487 | 16.599 |
| Stop requested while the native UIA provider was held | 40/40 | 27.245 | 37.787 |

These intervals start at the synthetic interruption and end after cancellation
and helper acknowledgement. The second case lets the provider resume after
the native event is signalled. Timings include the outstanding UIA check.
No real keystrokes or mouse actions were generated. The 168 verified tab
selections including undo measured 32.778 ms p50 and 41.214 ms p95. This
fixture differs from the prior WinForms runs. Its timings are not evidence
of a speedup in third-party applications.

## Open Computer Use 0.31.0 installation checks

Windows x64 tested with compatible Python and with only System32 on PATH.
The latter installed private Python. Both refused a modified setup file
and passed a second install. The native setup upgraded the 0.29.0 SkyFall
fixture, preserved settings and a sample document, rejected a modified
runtime and retained data after uninstall and reinstall. The installed
panel appeared in 915, 875 and 906 ms on an inactive desktop. These
measure launch to window visibility only, without model inference.

The Alpine Linux fixture had distribution dependencies installed before
running the script as a regular user. It verified checksum refusal,
installation and repeat installation. The privileged package installation
prompt was not exercised. Both desktop fixtures tested all four Settings
sections, refused a nonlocal URL and an excessive batch limit, saved valid
preferences and verified the change after restart. All 396 unit tests
passed on Windows and Linux. These checks do not measure competitor performance.

## Cursor motion in 0.32

All four modes drew the same ring. Each column gives the median of three
trials in milliseconds. The Windows fixture times a passive layer from
creation through the final UpdateLayeredWindow call and window display.
The Linux fixture times a warm request through AT-SPI lookup, GTK drawing
and polling for completion in a private Xvfb display. These are different
measurement boundaries. Neither measures physical monitor refresh.

| Fixture | Slow | Standard | Fast | Instant |
| --- | ---: | ---: | ---: | ---: |
| Windows offscreen | 992 | 662 | 352 | 6 |
| Linux X11 | 1003.9 | 685.5 | 366.3 | 33.4 |

The Windows fixture checked click-through and forced target invalidation.
Dismissal took 7–45 ms. Instant completed in its first rendered frame in
all three runs. A separate inactive desktop checked actual UIA hints and
obstruction. The test waits for completed strokes, replacing the original
fixed 340 ms wait that sampled a ring mid-draw. In Linux the panel covered
the edge of a target during the first test. The exposure check refused it.
The fixture now keeps the panel beside the target. Movement, Escape and a
button press each stopped an active walkthrough three times out of three.
No later hint or action occurred. The completion check treats a drawing
still in progress as cancellable.

Reproduce on lab branches with `python -m benchmarks.ink_lab` on Windows
and `python3 -m benchmarks.linux_lab --trials 4` followed by
`python3 -m benchmarks.tour_lab --trials 3` in the isolated Linux guest.
These synthetic timings cannot be compared directly with a competitor's
model reaction time.

## Closed Windows menu discovery in 0.33

Run `python -m benchmarks.menu_lab` on a Windows lab branch. The fixture
owns a standard three-level menu. Popup and command counters must stay
at zero. A second check in `benchmarks.windows_setup_lab` uses the actual
installed build with its private runtime.

| Scope | First pass | Repeat pass |
| --- | ---: | ---: |
| Attach including helper startup | 685.6 ms | 761.0 ms |
| First lookup after attach | 297.9 ms | 387.7 ms |
| Warm lookup median, 20 requests | 165.9 ms | 200.1 ms |
| Warm lookup p95, 20 requests | 180.0 ms | 227.0 ms |

The repeat pass added 20 direct path reads and an Ask verification.
Path reads include interprocess transport and two native hierarchy scans.
The median was 0.281 ms and p95 was 0.423 ms. The full lookup also
locates the first menu through UI Automation and checks its identity.
The fixture is offscreen, so the drawing guard returned hidden.
These measurements exclude physical navigation, drawing time and command
execution. They cover a small synthetic menu on one computer.

The same query found the renamed parent on the next lookup. Disabling
the parent and introducing an identical leaf each stopped guidance.
The fixture also checked an unavailable leaf, a duplicate across
branches and a protected label. Ask returned a path and the fixture's
shortcut without arming an action. No model was loaded.

## Cursor captions, app guides and wake phrases in 0.35.0

In a synthetic Windows menu, 20 warm lookups including UI Automation
had a median of 165.91 ms and p95 of 188.785 ms. Reading the path alone
took 0.2305 ms at the median. No clicks or menu openings were requested.
Nine edge and interior placements kept the caption inside the test area
and clear of the target. A private desktop tested dismissal and obstruction.
Fast Windows strokes ended in 345–354 ms across three trials. Instant
rendered a complete first frame in each trial. These times exclude model
loading. The demo uses scripted captions and synthetic notes.

The Linux X11 fixture verified click-through, renamed targets and all
four speeds. Nine interruptions by motion, Escape or a button dismissed
a three-step tour in 2.79–10.431 ms. No application action was taken.

The offline Windows recognizer passed 16 synthetic wake cases and 28
command cases. These separate tests used two synthetic speakers and no
live microphone. They do not establish real-room false activation rates
or end-to-end speech latency. Guide tests covered local lookup across 100
profiles and simulated browser approval. Vendor apps, versions, custom
bindings and real search results were outside this test.

## Control state captions in 0.36.0

The Windows private desktop fixture checked seven UI Automation states.
Off, on and mixed checkboxes and selected and unselected tabs and radio
buttons showed the expected captions. Each change cleared the overlay
within a 500 ms test limit, measured from the request to change the
fixture. Separate checks covered unknown labels, uncertain matches and a
numbered AI suggestion. Normalized exact names use a fixed display list.
20 warm menu lookups took 199.244 ms median and 223.769 ms p95.

In an isolated X11 guest, both GTK checkbox states matched the accessibility
tree. The visible guide disappeared 44.56 and 44.60 ms after asking the
fixture to toggle. GTK warned about a missing theme icon. The test checks
accessibility state and dismissal, not the appearance of the GTK checkmark.
Three-step walkthroughs preserved focus. Nine motion, button and Escape
interruptions each stopped the sequence. Small samples do not set latency
guarantees. A slow or inaccurate provider can still cause stale hints.

The packaged Linux build repeated the paired matcher test across three
synthetic development grids. Open Computer Use matched 57 targets and
correctly refused 15 ambiguous or missing requests (72/72). The pinned
Freefall matcher matched 44 targets, picked 13 wrong targets, refused
six correctly and made nine false matches (50/72). On the six upstream
cases Freefall scored 6/6 and Open Computer Use scored 5/6 because the
editable search field is excluded. Live AT-SPI lookup took 6.439 ms
median and 7.909 ms p95. Only Open Computer Use lookup was timed.
The reference received a projection of the same tree. All twelve
overlay checks passed with zero fixture actions. See the [paired
rows](caption-evidence.json) and [offline scorer](../benchmarks/compare_grounding.py).
This compares a single Freefall matcher. It excludes model routing,
end-to-end product use, and Skydive.

## Search box grounding in 0.37.0

The packaged build and the pinned Freefall matcher each passed the six
upstream cases. The previous build scored 5/6. The source fixture, requests,
scorer and expected answers are unchanged. The adapter now maps an AXTextField
to an editable single-line entry and exposes its existing placeholder as
AT-SPI metadata. It raises if the matcher asks for a field name or password
attributes. This is a projection of the public fixture, not a native macOS run.

On the separate three GTK development grids the packaged build found 57/57
targets and refused 15/15 missing or ambiguous requests. The reference found
44/57 and correctly refused 6/15. The 72 lookups used live AT-SPI with a
median of 6.486 ms and p95 of 9.679 ms. Timing excludes drawing. Only our
lookup was timed. The reference used a projection of the same labels, roles
and geometry. Twelve overlay checks passed. No fixture actions occurred.
See the [paired evidence](searchbox-evidence.json) and
[scorer](../benchmarks/compare_grounding.py). These results cover control
matching only. There is no comparable Skydive run for this task.

The private Windows desktop and GTK fixture separately verified populated
search entries, password decoys and duplicate dismissal. The Windows
fixture removed the eligible automation ID. The GTK fixture changed the
placeholder. Both stopped guidance. Twenty warm Windows menu lookups had
a median of 173.633 ms and p95 of 193.284 ms. No popup or click occurred.

## Local reminder comparison in 0.38.0

The [published task](https://openskydive.bot/benchmarks-everyday-reminder.html)
asks for an open reminder titled “Call the dentist” due tomorrow at 09:00.
The [reference dataset](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
reports one macOS run per product using Apple Reminders. Skydive passed
in 10.439 s with voice input. Freefall did not create the reminder by
the 180 s timeout with typed input and confirmations disabled.

The Windows wheel passed ten trials using the same request in its own
local list. Each started with a fresh temporary profile and an open,
withdrawn Tk panel. The timer began with setting the request. Median
preview took 6.878 ms. An immediate automated approval and durable save
finished at 24.252 ms median. All ten passed the first 250 ms poll.
Median readback completion was 251.099 ms. The observer compared the
open list row with the exact stored title, date, time and completion flag.
After timing, the lab recreated the panel, simulated the due clock,
checked its count, completed the item and reopened it. Before timing
it verified that changing a draft revoked approval.

This measures a deterministic shortcut with no inference. The platforms,
input, reminder stores and approval timing differ. The panel must be open
to show a due count. These results do not measure background notifications,
human review time or a head-to-head speedup in the same application.
See [observations](reminder-evidence.json) and [test code](../benchmarks/reminder_lab.py).
To repeat, run `python -m benchmarks.reminder_lab everyday.json output.json`
on a Windows lab branch with the pinned reference JSON and a fresh output path.

## Reusing a reading after vision eviction

Run `python -B -m benchmarks.vision_lab --reuse --ai` on the Windows
lab branch with a local vision model. The offscreen fixture forces
an OCR miss each time and repeats the native crop checks for each
approved request. In run `20261229T024206Z-231dcee2`, Mute Track took
4,683 ms including loading and evicting qwen3.5:2b. On the same grid,
Mute took 68 ms, Save correctly abstained in 38 ms because only Save As
was present, and Print Preview took 69 ms. No model was resident after
any turn. This measures four synthetic requests after approval and
excludes user review time. A repeated transcription can repeat an error.

## Wrapped Windows toolbars

Run `python -B -m benchmarks.vision_lab --wrapped` for ten synthetic
requests on three rows containing three, two and one buttons. The
offscreen fixture includes a heading, a duplicate, partial labels and
six exact targets. The test compares the requested mark against an
independent rectangle and verifies that no action is armed. No click
or visible overlay is involved.

Windows OCR run `20261229T023828Z-63b6379f` passed all 54 cases in
`--all`, including the ten wrapped cases. Median time from approved
analysis through the mark request or refusal was 65.9 ms, p95 116.6 ms.
These times exclude the initial accessibility lookup and crop review.

Run `20261229T023848Z-8b4cacb0` forced OCR misses on wrapped cases
4, 7 and 9. Local vision located Mute Track (6.59 s), declined Save
when only Save As appeared (5.16 s) and declined duplicate Mute labels
(4.87 s). All three probes selected `qwen3.5:2b` with a 2,048-token
context, reported no VRAM spill and confirmed eviction. These are
fixture results. They do not measure performance on a live DAW.

## Painted buttons with similar names in 0.46.0

On a Windows laptop with a 6 GB RTX 3060, the [mixed lab](../benchmarks/vision_lab.py)
requested six targets and four refusals on offscreen 480 × 240 canvases. Each
row had a different height and the right column was wider. A correct target
required a point inside the independently specified button bounds. A correct
refusal required no mark. No clicks or visible overlays were permitted.

| Request | Earlier OCR | Full-label OCR | Forced local vision |
|---|---|---|---|
| Export | ambiguous | hit | hit |
| Export All | hit | hit | hit |
| Solo | ambiguous | hit | hit |
| Solo Safe | hit | hit | hit |
| Print | ambiguous | hit | hit |
| Print Preview | hit | hit | hit |
| Save (only Save As present) | false mark | refused | refused |
| Preview (only Print Preview present) | false mark | refused | refused |
| Export (duplicate) | refused | refused | refused |
| Canvas tools (heading) | false mark | refused | refused |

| Path | Correct | p50 ms | p95 ms |
|---|---:|---:|---:|
| OCR before change at fb7d625 with new fixture | 4/10 | 62.003 | 81.262 |
| Full-label OCR | 10/10 | 65.439 | 79.346 |
| Forced OCR miss and qwen3.5:4b | 10/10 | 5780.852 | 6397.258 |

The timer starts with the approved crop, after accessibility lookup and
capture. It includes stale checks, recognition and the offscreen mark check
when a point was returned. AI turns include a fresh model probe, load and
eviction. All ten used a 2048-token context, reported no spill and left the
private service empty. The original OCR suites also passed 8/8 and 6/6.

These are single passes on English synthetic controls. OCR can still omit a
word or misread a glyph. Outside a detected grid the recognizer checks whole
lines and cannot distinguish all headings from controls. This test does not
establish performance on arbitrary apps or a lead over other products.
See the [reproduction steps](workflow.md#cropped-image-tests).

## Small text and cold vision fallback in 0.47.0

The dark mixer fixture uses 10 px Segoe UI labels, including “Mixer” beside
“Mixer track”. With original-size OCR, only the four negative requests
passed. Doubling the image for OCR gave 12/12 at 101.380 ms median, compared
with 12/12 at 136.401 ms for tripling it. The implementation doubles only
when at least half the detected cells have interior ink up to 11 pixels high.
Boxes and returned centers stay in the original coordinate system.

The subsequent combined OCR run passed 44/44 at 77.147 ms p50 and 110.384 ms
p95, including eight new cases on a light toolbar with 11 px labels. These
measurements start after approval and stop after the offscreen mark check
or refusal. They exclude human interaction and visible overlay rendering.

With the OCR answer deliberately withheld, the same 12 dark mixer requests
were run once per model on a 6 GB RTX 3060. Each used a cold model and a
2048-token context. Times below are in milliseconds.

| Vision policy | Correct | Load p50 | Image request p50 | Eviction p50 | Turn p50 | Turn p95 |
|---|---:|---:|---:|---:|---:|---:|
| qwen3.5:4b only | 12/12 | 3856.311 | 1057.910 | 104.691 | 5887.796 | 6057.127 |
| Automatic, selected qwen3.5:2b | 12/12 | 3685.883 | 511.938 | 107.928 | 4988.733 | 5400.648 |

The default reduced p50 by 899 ms (15.3%) in this sample. Timing includes
the synthetic smoke checks and verifying that the service was empty. Both
models passed every eviction check with no reported spill. A local daemon
served each suite. System load varied and these sequential runs are small.
File size is a ranking heuristic, never a substitute for verifying memory fit.
The experiment covers grid transcription only. Free-form localization,
larger grids and routing retain their configured order.
The light toolbar also passed 8/8 with automatic 2B selection at 5269.793 ms
p50 and 6858.652 ms p95. The [per-turn timings](compact-vision-evidence.json)
follow the [fixture order](../benchmarks/vision_lab.py). Failed cases use
one-based indices.

## Branch-specific menu hints in 0.48.0

In a blank Geany editor on a private X11 display, the lab requested
Preferences, Zoom Out, Save As and Programming Languages four times each.
It alternated the order of unqualified and branch-specific requests. Both
methods returned the expected path and scheduled the overlay on all 16 turns
per method, with keyboard focus remaining in the editor.

| Geany request | Median ms | p95 ms |
|---|---:|---:|
| Label and menu item role | 333.285 | 346.858 |
| Same label and role with the menu branch | 84.609 | 98.603 |

The timer covers a warm lookup through overlay scheduling. It excludes typing,
model loading and waiting for visible pixels. The first separate Zoom In
request took 868.513 ms, including overlay startup. Simulated pointer motion
dismissed that hint in 22.640 ms. The editor ran with a disposable profile
in a network-isolated Alpine guest. These are two modes of Open Computer Use.
Repeating the same 16 pairs with the built wheel gave medians of 354.394 ms
without a branch and 92.185 ms with one. Both passes preserved focus.
The [recorded times](menu-branch-evidence.json) follow the four commands
above in order, repeated four times per mode.

In the offscreen Windows fixture, 20 alternating requests for Reset under
View and Tools found the requested branch at 187.874 ms median and 262.446 ms
p95, including the check that the target was offscreen. Both native fixtures
reported zero menu activations and zero popup events. They also exercised
disabled and renamed submenus, protected labels and duplicate commands.

Reproduce on a lab branch with `python -m benchmarks.menu_lab` on Windows and
`python -m benchmarks.linux_menu_lab` inside the disposable Linux lab. Add
`--editor` to the Linux command for the paired Geany run. Use an empty
profile and the lab's private display.

## Automatic menu lookup in 0.49.0

The connected Ask panel can use the application's guide to narrow a menu
search without requiring the user to supply the branch. On blank GTK editors
the lab compared “Where is the [label] menu item?” (full search) with
“Where is the [label]?” (automatic branch). Each pair used the same command
in the same window. The lab checked the entire returned path against a
separate AT-SPI traversal, overlay scheduling and unchanged keyboard focus.
No model ran and no input was armed.

| Packaged build | Unique commands | Full search median ms | Automatic median ms | First automatic ms |
|---|---:|---:|---:|---:|
| Geany | 13 | 417.936 | 65.859 | 394.629 |
| Mousepad | 17 | 188.484 | 33.256 | 346.574 |

Both modes passed all 30 paired commands. The lab also checked the two
Geany Properties entries separately. Asking for File Properties or Project
Properties returned the respective path, while Properties alone asked for
clarification. Those cases are excluded from timings because the unqualified
question has no unique target.

The first automatic request included starting the guide and was slower in
Mousepad than the first full search (266.941 ms). Subsequent pairs alternate
which request comes first. Times run from Ask preview to scheduling, without
waiting for the first visible frame. The small sample covers known English
commands in two apps. These measurements compare two Open Computer Use
lookup methods. See the [individual measurements](automatic-menu-evidence.json)
in [guide order](../skyfall/app_guide.py).

Reproduce in a disposable Linux guest on a lab branch with
`python3 -m benchmarks.linux_menu_lab --editor --catalog` and repeat with
`--mousepad`. On Windows, `python -m benchmarks.menu_lab` uses a simulated
FL Studio basename with an offscreen native menu, including a second Mixer
entry under Tools. It verifies the View path and displayed F9 key, plus the
default-only fallback for a missing Playlist entry. It does not exercise
FL Studio's own rendering or accessibility support.

## Editable chart conversion in 0.50.0

The [published Keynote task](https://openskydive.bot/benchmarks-everyday-keynote-chart.html)
checks for a bar chart with no legend after export. The
[pinned results](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
record a single 9.880 s Skydive voice pass and a Freefall typed failure
after 180.771 s. The failure is not a completion time.

The Linux lab used the same instruction in Ask on a private virtual desktop.
It generated a one-slide PowerPoint deck using python-pptx with an embedded
worksheet, verified the original pie and legend in an Impress export, then
ran five trials with separate copies of that input. The timer begins before
entering the instruction. The file picker and approval were automated.

| Milestone | Median elapsed ms | Slowest ms |
|---|---:|---:|
| Preview available | 48.084 | 53.920 |
| Copy saved and verified | 73.033 | 80.000 |
| python-pptx readback | 78.708 | 85.802 |
| Impress ODP export checked | 995.916 | 1099.776 |

All five packaged runs preserved the original and produced a native bar
series with the legend removed. The exported chart retained East, West and
North with values 13, 45 and 27. Re-exporting the last ODP to PPTX also
confirmed horizontal orientation. A development run had a 3.064 s preview
delay during Tcl variable cleanup. Releasing that variable on the UI thread
removed the delay in subsequent trials.

This is a purpose-built file conversion. The public runs operated Keynote
on macOS with an open deck. The local lab uses a separate PPTX, synthetic
file choice, immediate consent and headless Impress for verification. These
differences prevent a direct speed ranking. Windows separately passed a
hidden dialog check with a synthetic input boundary and an installed runtime
copy test. It was not tested in Microsoft PowerPoint.

See the [five trial measurements](chart-evidence.json) and
[lab code](../benchmarks/chart_lab.py). To reproduce, use a disposable
network-isolated Linux guest with Xvfb, XInput, Tk, python-pptx 1.0.2,
LibreOffice Impress and Calc. Put the pinned data in `everyday.json` at
the lab checkout root, then run `python3 -m benchmarks.chart_lab` on a
lab branch. The Windows version runs only the generated offscreen test.

## Sudoku screenshot import on Windows

Run `python -B -m benchmarks.editor_navigation_lab launch/image-screen-chrome launch/image-screen-msedge launch/image-mixed-chrome`
on the Windows lab branch. In the first two cases a synthetic 1920 by
1080 PNG contains a 486-pixel board at (339, 186), a header and a title.
Chrome uses a light board and Edge a dark one. Both cases rejected the
two-board and occluded variants. The preview isolated the board and all
81 cells matched the fixture. Cancel and invalid clues opened no window.
After approval the offline board matched the solution, and undo restored
the clues. The cropped mixed-font case still highlighted four inferred
digits. These fixtures do not measure accuracy on arbitrary websites.

## Windows preparation during automatic model release

Run `python -B -m benchmarks.prepare_lab --typing idle-paste` on a lab
branch. The offscreen practice panel uses a simulated model and holds
the release open across one insertion. Run `20261229T033350Z-abd32f21`
observed the initial probes, release and empty inventory before any new
probes, one preview request and a final verified release. No tab changed.
The socket tests in `tests.test_model_deadlines` cover a separate case
where the HTTP connection closes while the model remains resident.
These checks establish request order without measuring GPU latency.

## Step-by-step puzzle openings on Windows

Run `python -B -m benchmarks.editor_navigation_lab rules/chrome-staged rules/msedge rules/chrome-password rules/msedge-multiple`
on a Windows lab branch. A private Chrome fixture reveals the first
three rule labels at 0, 450 and 950 ms. Chrome and Edge both reached the
human handoff after a one-move limit and continuation, and in uninterrupted
play. The fixture checked for a two-letter element, leap year, atomic total
of 200, one moon and an egg. It did not verify the astronomical phase.
The password field and multiple-editor fixtures recorded zero mutations.
The lab helper accepts only the pinned offline page. The production helper
refused that page. The public game was not run.

## Chrome content defaults on Windows

Run `python -B -m benchmarks.browser_settings_lab --content` on a Windows
lab branch. Repeat with `OCU_REVERSE_CONTENT=1` to seed the disposable
profile with JavaScript and images blocked and pop-ups allowed.
Each trial uses an offline Chrome window on a private desktop and checks
six synthesized questions in both the named and picked speech grammars.
The picked requests exercise the native helper on entry and again on the
same page. Ordinary page visits must produce no reading. This fixture
substitutes the input clock and does not test a physical microphone,
foreground desktop control or per-site behavior.

## Windows stacked settings rows

Run `python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-pair-rows`
on a Windows lab branch. The private WPF window puts an unnamed volume
slider and an unnamed offset dropdown under two static captions in one
accessibility group. The original navigator returned to General without
a match. The development build opened Audio and Playback, marked both
controls, replayed without extra selections and handled interruption.
No model calls or decoy actions occurred.

Append `-duplicate`, `-edit-split` or `-overlap-split` to that task to
exercise duplicate captions, a password field or overlapping rows. Each
case restored the original page without caching a route. The
`-aliases-read` variant instead uses two numeric sliders. It replaces
the buffer slider between requests to check that replay reads the new
value and keeps numeric readings out of the event log. These tests use
synthetic controls and do not establish coverage of a particular DAW.

## Cross-app inspection with natural launch wording

In Windows lab run `20261229T021803Z-af58cc7c`, the typed request
"Open Chrome and show me where my downloaded items land then start VS
Code and inspect files with pending Git edits" opened Download settings
and Source Control in disposable profiles. Preview started neither app.
After **Run plan**, one local planning call selected both views.
Replay and reversed order rechecked both destinations without another
planning call. The separate startup probe for `qwen3.5:4b` used a
2,048-token context and reported no VRAM spill. This run exercised
typed input for the two-app request.

## Spoken startup and tab rankings on Windows

Run `python -B -m benchmarks.editor_navigation_lab launch/sequence-rank-review launch/sequence-rank-edge`
on a Windows lab branch. The tests used synthesized speech, disposable profiles,
offline sample tabs and simulated foreground changes on a private desktop.
With startup disabled, the spoken requests displayed a preview. With startup
and automatic navigation enabled, the first request opened VS Code Source
Control and Chrome Task Manager. The second used Edge Task Manager. Each
showed three memory readings and the typed CPU follow-up showed three CPU
readings in the same manager. No model calls were needed. This checks routing
and window reuse, without measuring microphone accuracy or live desktop focus.

## Native Windows settings menus with two submenus

Run `python -B -m benchmarks.editor_navigation_lab tree/menu-nested-deep tree/handoff tree/menu-nested-deep-stale tree/menu-nested-deep-stop tree/menu-nested-deep-duplicate tree/menu-nested-deep-disabled tree/menu-nested-deep-repeat`
on a Windows lab branch. The disposable fixture exposes a standard File
menu with Preferences, Options and a Settings command. The panel found
Buffer Size, checked the same page on replay and followed up to Audio
Devices. Invalid grants, a changed intermediate label, interruption, a
second matching command, a disabled branch and repeated categories all
left the test window on its starting page. No decoy commands fired.

In two separate source runs the initial Open through verification took
3004 ms with ordinary startup and 1054 ms after Preview had prepared
the helper. The second measurement excludes background preparation.
These single observations do not estimate installed or competitor speed.

## Chained VS Code controls on Windows

Run `python -B -m benchmarks.editor_navigation_lab code/layout-chain-compact code/layout-chain-tabs`
on a Windows lab branch. Each isolated layout passed three requests covering
seven field visits. The observer checked the final control of each sequence
and compared preferences. An injected incorrect prior category stopped each
layout at Font Size before the Files selection.

With an idle Ollama port and the model already installed, run
`python -B -m benchmarks.editor_navigation_lab code/chain-ai`. In a disposable
profile, qwen3.5:4b selected Editor Font Size and Auto Save Delay together
in one inference. Repeating the same request rechecked both with inference
disabled. The probe used a 2048-token context and reported no VRAM spill.

## Local AI field selection on Windows

Run `python -B -m benchmarks.editor_navigation_lab code/field-ai` on a Windows
lab branch. In an isolated VS Code profile, qwen3.5:4b selected Editor Font
Size and Auto Save Delay from descriptions. Both repeats verified the same
controls with inference disabled. Four checks used two model calls after
probing. This is a navigation check, with no comparison to another product.

## VS Code individual fields on Windows

Run the following from a Windows lab branch.

```text
python -B -m benchmarks.editor_navigation_lab code/layout-fields-compact code/layout-fields-tabs
```

Each trial starts a disposable VS Code profile on an inactive desktop.
The panel routes eight typed questions through the normal Open action
and repeats Auto Save Delay. An independent UI Automation observer
checks the selected category, role, accessible identifier and full
containment of each field inside the settings pane. The test compares
the profile settings after each request, allowing VS Code's own migration
of the extension auto-update preference from false to off. It simulates
input boundaries and does not run a model.

## VS Code settings navigation on Windows

Run `python -B -m benchmarks.editor_navigation_lab code/layout-categories-tabs code/layout-categories-compact`
on a Windows lab branch. In each fresh profile the panel opened eight
settings categories and repeated each request. All 32 requests passed.
The observer independently checked the selected contents row and matching
visible heading in the settings tree. A dummy file named Settings was open
in the tabbed case. The compact case used the application menu and modal
editor. Input sampling was simulated on the private desktop. No model ran.

The separate `python -B -m benchmarks.voice_catalog_lab` test matched
the editor font size question using synthetic Zira and David speech.
It does not measure microphone accuracy.

## Finding two unfamiliar controls in Windows preferences

The disposable WPF fixture includes a Lookahead dropdown, a password field
and a button with the same label, and a Threshold slider. Starting from
the main window, the agent opened preferences, selected four pages and
found both controls in Audio under Playback. With a duplicate slider or
the controls on separate pages, the agent returned to its starting page.
Neither failure produced a replay route.

After a separate lookup of Lookahead and a detour to Appearance, the
paired search found both controls with one category selection in 2.06 s
including the pointer display. The same two-move budget on the split
fixture used its second move to return to Appearance. These isolated
runs recorded zero decoy actions and zero model calls. They cover the
synthetic app only. Run on a Windows lab branch with disposable profiles.

```text
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-sidebar-routing-control-neutral-duo tree/sidebar-routing-control-neutral-duo
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-neutral-duo-split tree/sidebar-routing-control-neutral-duo-duplicate
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-neutral-duo-follow tree/sidebar-routing-control-neutral-duo-follow-split
```

## Finding a setting without a category clue on Windows

On a private Windows desktop, the synthetic WPF app exposed a Lookahead
dropdown under Audio and Playback. A button and a password field shared
its label. Opening preferences from the main window took 5.78 seconds
including the final pointer display. The fixture recorded four page
selections, zero decoy actions and zero model calls. The list sidebar
trial found the control again in one category selection after a detour
to Appearance. The two-move budget reserved one move for rollback.
A missing label and a separate five-move trial both restored the start.
These results cover the fixture, not arbitrary third-party layouts.

Run on a Windows lab branch with disposable profiles.

```text
python -B -m benchmarks.editor_navigation_lab tree/menu-uia-sidebar-routing-control-neutral tree/sidebar-routing-control-neutral tree/sidebar-routing-control-neutral-tree
python -B -m benchmarks.editor_navigation_lab tree/sidebar-routing-control-neutral-budget tree/sidebar-routing-control-neutral-missing
```

## Windows 0.186.0 installer checks

The [pinned installer](SHA256SUMS-0.186.0.txt) passed the Windows setup and
upgrade labs in temporary profiles. The upgrade from 0.185.0 kept the prior
build recoverable and retained preferences, a saved routine and a synthetic
note through uninstall. The setup lab also checked the older 0.29.0 upgrade,
locked updates, rejection of a changed helper and runtime, and reinstallation.

The installed cursor practice ran on a non-input desktop at four speeds.
Escape and replay passed with no external actions. The accessible menu lab
observed five intermediate window positions while following View, Appearance
and Minimap. The separate native Win32 menu fixture did not reliably open
the third popup, including with the earlier renderer.

In offline Chrome, both compact and wide windows reached Manage search engines
and site search and Customize fonts. Repeat requests recognized the page and a
subsequent request reached Site settings. These source runs used a test-only
input clock pinned to the private desktop and browser window. The standard
input check stopped the original attempt during continuous desktop activity.
These checks do not establish live speech or competitor performance.

## Windows 0.187.0 installer checks

The [checksum-pinned EXE](SHA256SUMS-0.187.0.txt) passed the Windows setup
and upgrade labs in temporary profiles. Setup appeared in 2.25 seconds.
Three panel launches took 1.16 to 1.28 seconds. These are local observations.
The upgrade from 0.186.0 kept a recoverable build. Preferences, a saved
routine and a synthetic note survived restart and uninstall. An initial
comparison caught an older cursor in the voice badge preview. After the
preview was regenerated the installed overlay comparison passed.

The installed tour passed Escape, replay and all four motion settings on
a private desktop. The input check reported nearly continuous input.
Chrome and Edge source tests on offline fixtures used a simulated input
clock. They verified cancellation before scrolling, skipping a password
field and editable draft, scrolling to a match and finding it again in view.
The native clock interrupted Chrome before the scroll handoff. This does
not establish an uninterrupted live run or a speed advantage.

## Preparing for a Windows settings question

Run `python -B -m benchmarks.editor_navigation_lab tree/standalone tree/standalone-preview tree/menu-uia-stop`
on a Windows lab branch. Both standalone cases ask where the buffer size is
in the same kind of synthetic settings window. The preview case waits for
the helper, checks that no window state changed, and verifies that dispatch
consumed that process. The immediate case skips the pause.

One source run took 2,653 ms from confirmation to result in the immediate
case and 936 ms after 2,080 ms of preparation in the preview case. Preparation
can overlap reading the preview. Waiting deliberately for preparation took
longer overall. These numbers include source helper compilation and do not
measure the installer or a competitor. The stop fixture selected nothing.

## Windows model budget and page search follow-up

The Settings lab used a synthetic local inventory to check disk sizes,
an over-budget warning and tag selection. It issued one inventory request
and no generation. Simulated RAM samples exercised refusal before load,
fallback to the next planner, loss of reserve after load and eviction.
These checks did not load a multi-GB planner.

During a quiet input interval, `python -B -m benchmarks.browser_navigation_lab --text`
passed in offline Chrome and Edge with the native input clock unchanged.
The Python foreground and timestamp pair remained simulated on the isolated
desktop. The test requested a stop before scrolling, skipped both editable
decoys, scrolled once to the matching paragraph and recognized the visible
match on repeat. With `--installed` on 0.187.0, Chrome passed. Edge reported
a changed target at the scroll step. A fresh isolated Edge run passed.
The reason for the intermittent result remains unknown. The lab does not
test physical mouse or keyboard takeover on a live desktop.

## Numbered page matches on Windows

Run `python -B -m benchmarks.browser_navigation_lab --occurrences` on the
Windows development branch. In isolated offline Chrome and Edge, a fixture
animates the first matching paragraph on scroll. Two matches share that
paragraph and a third is farther down. Both browsers found the first two
in view, rejected a fourth without showing a layer, scrolled down for the
third and back for the second. The test observed a rightward shift of the
click-through overlay window for the second match in the same paragraph.
It checks window geometry, not individual underline pixels. The native
input clock ran unchanged, with a simulated Python foreground and timestamp
pair on the private desktop. This run does not establish the cause of the
earlier intermittent Edge result.

## Windows 0.188.0 installer checks

The checksum-pinned x64 installer passed installation, helper tamper refusal,
restart, uninstall and reinstall in disposable profiles. Upgrading 0.187.0
kept a recoverable prior version, preferences, a saved routine and a synthetic
note. The first upgrade check caught a stale voice badge screenshot. After
refreshing it from the native renderer, all five installed overlay samples
matched the documented PNGs byte for byte.

The installed cursor preview passed four motion settings, Esc and replay
without external actions. Three synthetic Sudoku image fixtures each solved
51 cells with replay and restoration inside the app, with no browser launch.
The settings preview exercised two selections with zero decoy actions.
Installed Chrome and Edge tests repeated the numbered passage checks above,
including cancellation and a missing fourth match. These tests use offline
fixtures, simulated foreground and Python input state, and native Windows
input timing. They do not measure live-site reliability or competitor speed.

## Windows 0.189.0 milestone

The x64 installer passed clean setup, helper tamper rejection, restart,
uninstall, reinstall and upgrade from 0.188.0 in disposable profiles. The
recovery copy, preferences, saved routine and synthetic note survived.
The installed settings fixture navigated back to one previously paired
control with one selection. Invalid helper grants produced no selections.

Both installed browser trials (Chrome and Edge) found the expected text
after a reference, skipped password and editable references and stopped
when scrolling removed the reference. These offline tests simulated the
Python foreground and input state. The installed Sudoku UI solved 51
cells in each of three generated images, requiring review for mixed fonts.
A test build of the image reader substituted a synthetic clipboard provider.
The live Windows clipboard path remains unverified.

A separate source run of the text-only router on this Windows laptop
selected qwen3.5:4b at 2048 context with 3,071,289,588 bytes resident, all
reported in VRAM. Load took 3349 ms and the warm schema probe took 133 ms.
All 20 fixed page-viewer requests matched their expected decision, including
abstentions. Warm decision time had a median of 278 ms and p95 of 307 ms.
These timings exclude model startup, speech, desktop actions and result
verification. They do not measure the benefit of skipping a reload or
compare this release with another agent.

## Windows voice navigation startup

The development build ran each request twice, once with helper preparation
disabled and once with it enabled. Each run used a fresh WPF fixture on a
private desktop, paced synthetic speech and simulated foreground and input
signals. The timer started when the recognizer returned the command. It
excluded speech and model loading. Neither task used a language model.

| Spoken request | First cursor, cold | First cursor, prepared | Completed, cold | Completed, prepared |
| --- | ---: | ---: | ---: | ---: |
| Which menu has Dark Mode? | 2,179 ms | 261 ms | 10,446 ms | 9,007 ms |
| Where can I make the text bigger? | 2,247 ms | 338 ms | 3,483 ms | 1,583 ms |

The observer polled for the helper’s first visible, click-through overlay.
Completion required the panel to finish verifying the option or slider.
The three menu levels opened at 2,281, 5,228 and 7,936 ms with preparation.
The fixture kept the menus open without capturing the physical mouse.
The control values and decoy commands stayed untouched. Each cell is one
observation from source. The installed build includes precompiled helpers,
so its startup time can differ.

To repeat on a Windows lab branch, run
`python -B -m benchmarks.editor_navigation_lab tree/menu-uia-path-option-cold-spoken tree/menu-uia-path-option-spoken tree/sidebar-lettering-cold-spoken tree/sidebar-lettering-spoken`.

## Windows 0.196.0

With helper preparation enabled in both source runs, changing how the
assistant opens verified WPF headings reduced the three-level menu time
from 9,007 ms to 3,243 ms. The first cursor appeared at 245 ms in the
second run. This is a single before-and-after observation.

The following results come from the checksum-pinned Windows x64 installer
on a private desktop. Each row is one paced synthetic speech trial with
simulated foreground and input signals. Time starts when recognition
returns the command. Neither trial called a language model.

| Spoken request | First visible cursor | Verified result | What opened |
| --- | ---: | ---: | --- |
| Which menu has Dark Mode? | 262 ms | 2,844 ms | Three nested submenus at 293, 934 and 1,497 ms |
| Where can I make the text bigger? | 325 ms | 1,537 ms | Preferences, a category and the tab containing the size control |

The theme and size stayed unchanged. In two separate trials the menu
heading became a command or a checkbox before dispatch. Both searches
stopped without activating the replacement.

The installed tour passed all four motion modes, Esc and replay without
external actions. In three simulated stalls with interruption enabled,
dismissing the overlay took 5.9 to 6.2 ms. Cancelling a separate blocked
lookup took 12.5 to 29.3 ms. These measurements cover different operations.
They exclude microphone latency and do not compare products.

The installer checks covered a clean installation, a 0.195.0 upgrade,
recovery, tamper refusal and uninstall. The test note, preferences and
routine survived. See the [Windows fixture workflow](workflow.md#windows-x64-installer)
for the isolated test commands.

## Windows 0.197.0

The [checksum-pinned Windows installer](SHA256SUMS-0.197.0.txt) ran on
private Windows desktops with disposable profiles and simulated foreground
and input signals. The app checked the final page or menu after acting.
No menu request in this table used a language model.

| Request | Input and test app | Observed duration |
| --- | --- | ---: |
| Where is the buffer size? | Enter, four Win32 headings and an owned WPF Preferences dialog | 1,097 ms |
| Repeat the request | Same dialog, control already visible | 401 ms |
| Where can I change the audio device? | Same dialog, switch to another tab | 587 ms |
| Which menu has Dark Mode? | Synthetic voice, familiar WPF headings | 2,818 ms |
| Where can I make the text bigger? | Synthetic voice, WPF sidebar and tabs | 1,513 ms |

Each row is one observation. The native menu test first refused a request
with a two-move limit. It then timed each panel dispatch through completion.
The speech rows exclude recording and recognition. Their first visible
pointer appeared at 244 ms and 303 ms respectively. These results do not
measure a competing product or predict performance in every Windows app.

In a separate untimed test the installed app located Dark Mode by voice
through three unfamiliar WPF headings and reopened the path after dismissal.
Renaming a heading stopped replay. The app also stopped before acting when
a heading became a command or checkbox, and closed the branch it opened
when the test ran short of moves. The Win32 trials rejected a changed
ancestor and an unqualified Preferences command in an unfamiliar path.
No decoy actions were recorded.

The upgrade from 0.196.0 retained the test note, preferences, saved routine
and recovery copy through uninstall. The installer also refused a modified
runtime. In three simulated stalls, cancelling a blocked lookup with
interruption enabled took 9.1 to 28.8 ms. See the
[Windows fixture workflow](workflow.md#windows-x64-installer) to repeat the checks.
