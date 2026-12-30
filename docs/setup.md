# Windows preview setup

## Local development build 0.243.0

The Windows EXE includes the English-capable Parakeet Ultra speech pack
and runs transcription on the CPU. A floating bar appears near the top
of the screen. Click the microphone once, wait for **Listening** and say
**Open Paint**. Then say **Draw a house**. Leave the mouse still while the
agent uses the Pencil tool on a blank Paint canvas. Use **Save As** to keep
the drawing. You can also type
**Open Paint and draw a house** and press Enter. Drag the rim to move the bar.

While visible, the bar listens locally even when another app takes focus.
Start hands-free with **Hey cursor**. Follow-up commands need no wake phrase
until 90 seconds of inactivity. Up to three follow-ups can wait during a task.
Say **Stop** to cancel and clear the queue. Say **Stop listening** during a
conversation, click the active microphone, or use **Mute microphone** under
the gear to mute. A typed draft, settings, or a locked desktop pauses capture.
Microphone mute lasts for the session. The next launch listens for the wake phrase.

The bar prepares one local model on startup if available. Install Ollama
and use **Local AI models** under the gear to get a compact router model
such as Qwen 3.5 4B. The installer includes speech recognition but not the
Ollama model. The planner receives your command, running application names and
previous target app locally. It does not need document titles or screenshots.
It can select open windows by application, launch from a trusted catalog,
switch, minimize, maximize and request a normal close. Handle any save
question yourself. A mouse move or Esc interrupts a drawing. The current
drawing tool targets modern Windows Paint with an English UI and white canvas.

Click the gear on the left, right-click the bar or press **Ctrl+,** for settings. **Local AI models**
opens model setup and **Advanced controls** opens the earlier workbench.
Try **Show my RAM** to open
the Windows About page. Known website requests without a browser name
default to Chrome and may use the browser's signed-in profile.
The underlying app remains a preview. See the [audit](windows-product-audit.md).

For a local build, run `python -B tools/fetch_speech.py` before the Windows
build scripts. This downloads approximately 651 MB. Standalone Python
source setups do not bundle these assets.

## Published 0.238.0 installer

## Install the Windows preview

The voice cursor shows **Listening** while the microphone is active.
When recognition takes longer, **Checking speech** indicates that capture
has ended. With progress enabled, the same pointer shows the current app
and step count. Move the mouse to interrupt automatic navigation.

Two small mint sparkles identify the [assistant pointer](cursor-detail.gif).
The [soft backlight](mint-halo.png) stays steady throughout a glide.
The smaller star lifts as the pointer moves. The larger star catches
the light as the pointer settles. The tip stays on the target.
After a long glide, the text can finish fading in as the pointer lands.
The stars show movement. Check the result caption for confirmation.
Your Windows mouse pointer stays unchanged.
In **Settings → Cursor & overlays**, choose **Standard** for everyday
use, **Fast** for shorter glides or **Slow** to follow each step.
Choose **Instant** to skip animation. **Preview glide** visits three tools
and returns to the first. **Preview drawing** circles a sample button.
Both run inside Settings and send no input to other apps. Changing speed
replays the current sample. [See a drawing demonstration](guide-travel.gif).

1. Get **Open-Computer-Use-0.238.0-Windows-x64-Setup.exe** from a trusted source.
   The preview is unsigned. Check the [release checksum](SHA256SUMS-0.238.0.txt)
   and keep Windows protections enabled.
2. Double-click the file and choose **Install**. Setup includes private Python
   3.14.11, Tk and pypdf 7.4.2. It requires .NET Framework 4.8, works offline and runs
   under your account without changing any existing Python installation.
3. Leave **Add a Start menu shortcut for this account** checked to open the
   app from Windows Search. Uncheck it to skip creating a shortcut.
4. Select **Launch**. Keep the installer for maintenance.

The first time you launch the app, **Quick tour** walks through a simulated
Chrome request. Try **Preview example → Start sample**, then press **Esc** to
interrupt it. The sample cursor travels from the
menu to **More tools** inside the tour. Press **Esc** to stop it, or use
**Back** after stopping to replay it. Instant mode skips the glide. No
browser opens during practice. Choose **Preview in Ask** to review the real command without
running it. You can skip the tour or reopen it with **Tour**. It stores a
completion marker in the local profile. No model, microphone or browser is
needed for the lesson.

In Windows 0.238.0, choose **Check local AI** on the last tour page
to open Models and test installed routing models. If Ollama is missing,
choose **Get Ollama**, install it and choose **Test installed** again.
If a download is available, the button shows its estimated size. Testing
alone never downloads a model.

After a successful check, choose **Enable local AI in Ask** to use local
AI for this session. This leaves automatic navigation off if it was off.
If you edit settings, save and restart to use those changes instead.

**Try the animated pointer in Windows 0.166.0.** With an English Chrome
window open, type “Where is the Task Manager in Chrome?” in Ask.
Review the destination and choose **Open**. The on-screen pointer
follows the menu while your physical mouse stays put. Moving your
mouse or pressing a key interrupts navigation. To skip animation,
select **Settings → Cursor & overlays → Instant**, save and restart.

If you already use Open Computer Use, close the panel and choose
**Update** in the new installer. Setup keeps the previous application
for recovery. Saved routines with a “switch back” step require 0.148.0
or newer. Older versions may refuse to load the routine library if it
contains one of those steps.

The EXE includes 14 Windows helpers for controls, browser and editor navigation,
tabs, display settings, lists, annotations, voice, Settings, File Explorer and Sudoku image recognition. Open Computer Use checks their hashes
before use. If a helper is missing or changed, the app refuses to use it.
Keep the installed files together. First use can take longer while
Windows starts a new executable. Setup does not open the microphone.
For offline voice, use the Windows US English desktop recognizer and
allow microphone access for desktop apps. Choose **Ask → Voice → Listen once**
and ask “Where is the preview pane in File Explorer?” Review the draft
and select **Preview**. A connection to File Explorer is optional for
the built-in guide.

The optional paused video viewer uses Windows Media Foundation with H.264
support. It may be unavailable on Windows N editions.

## Try your first task

With Chrome already open, type “Where is the Browser task manager in
Google Chrome?” in **Ask**. Choose **Preview**, then **Open in Chrome**.
Look for **Verified open**. Move the mouse or press a key to interrupt
navigation. This task works without a microphone or model download.

[Voice requests](#ask-for-a-tool-by-describing-the-task) ·
[Find a file](#find-a-file-in-explorer) · [VLC tools](#open-a-vlc-tool)

## Find a file in Explorer

In **Ask**, leave the PID empty. Try **Apps ▾ → Downloads folder** or
type a request. **Preview** does no folder lookup. Choose **Open folder**
or **Show file** to continue. The latter selects one file in its parent
folder. Explorer may display thumbnails, previews and other filenames.

| Request | How to use it |
| --- | --- |
| Open my Downloads folder | Type or speak |
| Select the newest PDF in Downloads | Type or speak |
| Select the largest video in Videos | Type or speak |
| Select the newest image in Pictures | Type or speak |
| Select Report.pdf in Documents | Type a single filename |
| Select the oldest project on my Desktop | Type a category and order |

**Two-folder searches in Windows 0.191.0**

Say **Find my latest FL Studio project across Documents and Downloads**
or **Find the newest PDF across Downloads and Documents**. If you leave
out the location in a ranked search, you can choose **Documents and
Downloads** in the panel. For another pair, type a request such as
**Select the second largest image across Pictures and Screenshots**.

The assistant ranks eligible files from both folders together. A scan
covers up to 4,096 entries total and skips subfolders. Both folders must
be available and distinct. A tie at the requested rank stops selection.
The assistant checks the ranking again before asking Explorer to select
one file. Exact filenames still require one folder.

**In Windows 0.171.0**, type or say **Show me my latest
screenshot from yesterday** or **Select the newest PDF in Downloads from
today**. The assistant uses the local calendar date of the last modification,
including for files downloaded earlier. It checks the date before ranking
and stops if there is no match. To combine filters, type
`Find the largest Photoshop file matching "Banner" in Pictures from today`.

Two more spoken requests are **Find my latest Photoshop document in
Pictures** and **Find my latest Blender project in Documents**. Type
**Illustrator document**, **Premiere Pro project**, **After Effects project**
or **LTspice symbol** as the file type in a ranked search. The assistant
matches .psd, .blend, .ai, .prproj, .aep and .asy by extension. It skips
.asc files because that extension can also contain exported keys.

**Folder choice in Windows 0.153.0**

Say “Show me my latest PDF” or “Find my latest FL Studio project”,
“Find my latest Word document”, “Find my latest Excel workbook” or
“Find my latest PowerPoint presentation”. Choose one of nine folders
to search it and select the file. Even in hands-free mode, the assistant
waits until you choose. Editing the request replaces the previous choice.
Add “in Documents” to any of those five phrases to specify the folder
by voice. With automatic navigation and **Start apps if needed** enabled,
the complete phrase can run hands-free.

To answer by voice instead of clicking, choose **Voice** and check
**Listen again once if a file request needs a folder** before starting
the microphone. Say “Find my latest FL Studio project”. When the panel
shows **Listening · Which folder?**, say “in Documents” or “in Downloads”.
The [microphone badge](#optional-windows-voice-activation) also shows
**Which folder?** beside your pointer. Its example is fixed and does
not reveal a filename, a transcript or a search result.
Use “in” followed by any of the nine folder names. Say “cancel” or
press Esc to stop. Moving the mouse or leaving the panel interrupts the
answer. If speech is unclear, use the folder buttons or review the draft.

The extra listening window lasts up to seven seconds and only applies
to this request. It does not enable automatic navigation or app startup.
Without both permissions, review the completed request and choose
**Show file**. By default, the microphone stays off after the first command.

For typed requests, try `Find my latest KiCad schematic in Documents`
or `Find the largest WAV matching "bass" in Music`. The named formats
narrow the search to one extension. Newest means most recently modified.

| File type | Extension |
| --- | --- |
| FL Studio project, Ableton project, Reaper project | .flp, .als, .rpp |
| KiCad project, KiCad schematic, KiCad board | .kicad_pro, .kicad_sch, .kicad_pcb |
| Fusion 360 project | .f3d |
| Excel workbook, Word document, PowerPoint presentation | .xlsx, .docx, .pptx |
| CSV, WAV, MP3, PNG, MP4 | .csv, .wav, .mp3, .png, .mp4 |

**Windows 0.153.0** also supports these requests.

| Request | How to use it |
| --- | --- |
| Show me my latest screenshot | Type or speak to select the newest eligible image in Screenshots |
| Show me my second newest screenshot | Type or speak in Windows 0.166.0 |
| Select the second largest video in Videos | Type or speak in Windows 0.166.0 |
| Open my Screenshots folder | Type or speak |
| Open my Camera Roll folder | Type or speak |
| Select the newest photo in Camera Roll | Type or speak |
| Open my Saved Pictures folder | Type or choose it in Apps |
| `Find the newest PDF matching "invoice" in Downloads` | Type a quoted filename fragment |
| `Find a project in Documents with "Drum loop" in its name` | Type a filter and choose an order if needed |

In Windows 0.166.0, use **second** or **third** before newest,
oldest, largest or smallest. For example, type
`Find the third newest PDF matching "invoice" in Downloads`.
Only eligible matches count. If too few qualify or the requested
position is tied, the assistant stops without selecting a substitute.

Filtering checks the filename before the extension, ignoring letter case.
Use 2–40 characters and up to six words with single spaces, underscores
or hyphens. The agent reads file metadata only. It does not send the
filter or filenames to a model. If more than one file matches, choose
**Newest**, **Oldest**, **Largest** or **Smallest** to scan again and
select one, or edit the request to dismiss the choices. A tie on the
chosen order still requires a narrower request. Windows copy numbers
such as `Screenshot (12).png` and `Invoice (2).pdf` are supported.

For automatic execution in this session, enable both **Open tools, tabs,
folders or Settings on Enter or voice** and **Start apps if needed**.
These permissions also cover other supported app requests. Choose
**Voice → Arm wake phrase**, say “Hey cursor”, wait for Listening and
say a supported phrase. The [voice requests](../skyfall/explorer_goals.py)
have fixed wording. Type exact filenames. No language model is needed.

Choose Downloads, Documents, Desktop, Pictures, Music, Videos,
Screenshots, Camera Roll or Saved Pictures. The
cursor checks up to 4,096 entries directly inside the folder. Newest
and oldest refer to last modification time. Largest and smallest use
file size. The [extension list](../skyfall/explorer_goals.py) covers
PDFs, images, video, audio, spreadsheets, presentations, documents,
text, ZIP archives, drawings and projects. Only eligible files compete.
Use simple names of at most 80 ASCII characters with one extension.
Hidden files, links, shortcuts, cloud placeholders and names that look
sensitive are excluded. Some synced folders will be unavailable.

If two files tie, specify the filename. Moving the mouse or pressing
Esc before handoff cancels the request. **Check File Explorer** means
the cursor could not verify the result. Windows may still open the
folder. Check the foreground window before trying again.

## Check a condition before opening a tool

In Windows 0.171.0, leave the PID empty in Ask. Try
**If RAM usage is above 80%, check Chrome tab memory usage**. Preview
shows the rule without reading memory or opening anything. Choose **Run
check** to sample Windows once. Above the threshold, the assistant uses
the running browser’s English Task Manager and compares visible tabs.
It never starts a browser for this check. Try Edge in place of Chrome.

You can also say **If free disk space is below ten gigabytes open Windows
Storage settings**. This checks space available to you on the Windows
drive. It never starts cleanup or deletes files. For hands-free checks,
enable opening tools on Enter or voice. Opening Storage automatically
also requires **Start apps if needed**.

Voice supports the 80 percent and 10 GB examples. To customize, type a
whole percentage from 1 to 99 or a whole number of GB or GiB, for example
**If available RAM is below 4 GiB, check Edge tab memory usage**.
GB uses decimal units and GiB uses binary units. Exact equality skips
the action. A missing reading stops the request. **Replay apps** after
a verified result keeps the condition and samples again. These checks
use no model and do not monitor the computer in the background.

## Check RAM, video memory and disk space in Ask

In Windows 0.166.0, leave the PID empty and press Enter
or use voice. Try "How much RAM do I have?", "How much RAM is available?"
or "How much free disk space do I have?" These read-only questions work
with automatic navigation, app startup and local AI turned off. Preview
shows a fresh reading in the panel. With cursor progress enabled, Enter
and voice also show a short result beside the pointer.

For one NVIDIA GPU with driver telemetry, say "How much video memory is
free?" or type "How much VRAM is available for local AI?" The cursor
shows free and total VRAM. Ask also shows the smaller of free memory and
the configured ceiling, minus the reserve, rounded down to 0.1 GiB.
This estimate does not authorize another model to load. A model still
needs to pass its probe and the single-model limit still applies.
Missing or ambiguous readings show as unavailable.

The RAM result separates installed capacity from memory usable by Windows.
If Windows cannot confirm the installed amount, the panel labels it
unavailable. The drive result covers the fixed Windows volume only and
reflects space available to your account. It does not scan directories
or accept paths. Values are snapshots rounded to tenths of a GiB.

To open a settings page instead, ask "Where can I check how much RAM I
have?" or "Open Windows storage settings".

## Open a PowerToys page

In Windows 0.200.0, start the standard machine-wide Microsoft
PowerToys installation as a regular user and leave it in the tray.

1. In **Ask**, leave the window selection empty.
2. Say or type “Where can I remap a key in PowerToys?” or “Open FancyZones
   settings in PowerToys”. Choose **Open Settings**. You can also go to
   **App guide → Tools**, search for PowerToys and choose **Open**.
3. Look for **Page confirmed**. If the check fails, look at the page
   yourself. The assistant sends the request once and leaves the controls
   unchanged. Moving the mouse stops the check. A page may already have opened.

All [21 named pages](../skyfall/powertoys.py) work without a model.
For a more general typed question like “How can I arrange windows in a grid
in PowerToys?”, enable local AI. The model can choose from a few related
pages or decline. Only a confirmed choice can be reused in this session.
For automatic navigation on Enter or voice, both permissions described
under Windows Settings below apply.

The assistant checks the signed runner and Settings app before using
[Microsoft's module command](https://github.com/microsoft/PowerToys/blob/main/src/runner/main.cpp#L519-L536).
It requires one running tray instance and an English page heading for
confirmation. Per-user installs, elevated processes and older versions
with a different installation layout may be unavailable. Navigation
has been tested with [isolated fixtures](benchmarks.md#powertoys-and-cursor-feedback-in-windows-02000).

## Open a Windows Settings page

In **Ask**, leave the PID empty. Choose **Apps ▾** to preview Windows
Settings, Sound or Display, or type a request. Enter and voice preview
by default. Choose **Open Settings** to send a single request to Windows.
You make any preference changes yourself.

| Try saying | Requested page |
| --- | --- |
| “Where can I choose my speakers in Windows?” | System → Sound |
| “Open volume mixer” | System → Sound → Volume mixer |
| “Open Bluetooth settings in Windows” | Bluetooth & devices |
| “Where can I make text bigger in Windows?” | Accessibility → Text size |
| “Open startup apps” | Apps → Startup |
| “Where can I change my refresh rate?” | System → Display → Advanced display |

For hands-free navigation, enable **Open tools, tabs, folders or Settings on Enter
or voice** and **Start apps if needed** together. Both permissions also
apply to other supported app requests. Choose **Voice → Arm wake phrase**,
say “Hey cursor”, wait for Listening, then say one of the examples.
Windows 0.166.0 has 51 [Settings destinations](../skyfall/settings_pages.py)
including Home and 39 built-in spoken phrases. Direct phrases work offline
without a model. Try the following additions.

| Say or type | Requested page |
| --- | --- |
| Open installed apps | Apps / Installed apps |
| Open storage sense | System / Storage / Storage Sense |
| Where can I check how much RAM I have? | System / About |
| Where can I find the Windows troubleshooters? | System / Troubleshoot |
| Open advanced network settings | Network & internet / Advanced network settings |
| Open Windows Ethernet settings | Network & internet / Ethernet |
| Open Windows USB settings | Bluetooth & devices / USB |
| Open Windows Auto Play settings | Bluetooth & devices / AutoPlay |
| Open Windows Game Bar settings | Gaming / Game Bar |
| Open Windows capture settings | Gaming / Captures |

These requests open pages only. About may show device identifiers.
Installed apps and network pages may show software names or network
details. Check who can see your screen before opening them. In **App guide
> Tools**, search for terms such as **PC specs**, **network adapters** or
**refresh rate** to find the corresponding page.

| Additional spoken question | Requested page |
| --- | --- |
| “Where can I make one app quieter in Windows?” | System → Sound → Volume mixer |
| “Where can I reduce blue light on my screen?” | System → Display → Night light |
| “Where can I make my mouse pointer bigger?” | Accessibility → Mouse pointer and touch |

For unfamiliar wording, turn on **Use local AI for
unfamiliar phrases** and type a question ending in “in Windows”. Try
“How do I make my screen warmer at night in Windows?” or “Where can I make
my mouse pointer easier to see in Windows?” **Preview** lists possible
pages without running the model. Choose **Open Settings** to continue.

The local router receives the question and a short list of related pages
for sound, display or pointer settings. Windows 0.166.0
also supports questions about storage, installed programs, PC specifications
and networking. Try "Where can I see wired connection properties in Windows?"
The model can decline. Only a built-in
page can open. After Windows confirms a page, repeating the same question
can reuse its destination without another inference. The app still checks
the window again. Turning off local AI clears these session hints.

**Page confirmed** means the app saw a matching heading in the foreground
Settings window. **Check Windows Settings** means the destination remains
unconfirmed. Windows version, hardware, language or policy can affect
availability. [Microsoft documents a Windows 11 exception](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings#system)
for refresh rate. Direct requests for **Advanced display** or
**Graphics** can follow one matching link from Display. **Volume mixer**
and **All sound devices** can do the same from Sound. This requires a
batch limit of at least two and one visible, unambiguous navigation link.
A page chosen by the local model gets only the initial handoff.

Moving the mouse or pressing Esc before dispatch cancels pending navigation.
Windows may still finish a step already sent. If Settings was already open,
use its Back button to
return, or close the window yourself.

## Find a tab by its controls

In **Ask**, choose **Pick window** and select a trusted desktop app.
Use its main window with one visible, enabled tab strip. Try these
requests with labels from your app.

| Request | What happens |
| --- | --- |
| “Open the Playback tab” | **Open tab** selects the matching header directly. |
| “Find the Monitor button on the Recording tab” | Goes directly to Recording and verifies the button. |
| “Find out if the Mute checkbox is checked on the Playback tab” | Checks only Playback, even if another tab has a Mute checkbox. |
| “Find and turn on gridlines on the Display tab” | Checks only Display and prepares a separate review if needed. |
| “Open the tab with the Monitor button” | **Find in tabs** looks for an enabled button with that name. |
| “Open the tab with the Mute checkbox” | A button called Mute is skipped. The checkbox stays unchanged. |
| “Find out if the Mute checkbox is checked” | Opens the first matching tab and reports checked, unchecked or partly checked. |
| “Find out whether the Landscape radio button is selected” | Reads the selection twice and leaves the radio button unchanged. |
| “Find and turn on gridlines” | Searches tabs for Gridlines or Show gridlines and prepares a change only if it is off. |
| “Find and turn off word wrap” | Finds Word wrap and offers a separate review when it is on. |
| “Find a setting to make long lines fit in the editor” | Looks for Word wrap without starting a model. |
| “Find a setting to show spreadsheet cell boundaries” | Looks for Gridlines without starting a model. |
| “Open the tab where I can make things bigger” | Looks for the Zoom in button. No model is needed. The zoom level stays unchanged. |
| “Open the tab where I can undo the last change” | Finds Undo without invoking it. |

Enter previews by default. Choose the action button or enable automatic
tab navigation for this connection. Speech supports a
small fixed vocabulary including these examples. Type other short English
labels. Picking another window or editing the PID clears automatic permission.

### When an app draws its own tab labels

Try “Open the Playback tab”
first. If a supported app draws its own tab labels, choose **Open with OCR**
when offered. You can also type “Open the Playback tab using Windows OCR”
and choose that button. Enter and voice cannot approve OCR.

In the Windows 0.208.0 preview, you can also name a control on a particular
tab or compare its state on two tabs. Pick the trusted app and try one of
these requests with the names from that app.

| Ask | What happens after you choose **Open with OCR** |
| --- | --- |
| “Find the Monitor button on the Playback tab” | Opens Playback, checks for one accessible Monitor button and leaves the tab open. |
| “Is the Mute checkbox checked on the Playback tab?” | Reads the checkbox state through Windows accessibility and offers undo if the tab changed. |
| “Compare the Mute checkbox on the Playback and Recording tabs” | Checks both headings before moving, reads the two states, and returns to the starting tab. |

No button is pressed and no setting changes. For a miss or duplicate
control, the assistant returns to the starting tab if the window stays
stable. Interrupting stops further navigation, including a return trip.
If the tab changes but the old page remains visible, check the app before
trying again. The assistant cannot verify an answer in that situation.

Windows reads only unnamed tab headers in the picked app. The assistant
selects one exact match through accessibility and verifies the open tab.
Use **Review undo** to return. The same local checks apply to undo.
No images are saved or sent to a model. Use only trusted apps with
non-sensitive tab names. OCR can misread text. This requires Windows OCR
language support and a single top row of two to eight standard owner-drawn
Windows tabs with separate accessible selection items. Custom canvases
without these items are unsupported. Control lookups also require one
visible native page inside the strip, with a distinct Windows handle per
tab. Detached pages and custom-painted buttons are unsupported here.
OCR approval does not carry over to a new request or enable replay.

For a display change, check the tab, marked checkbox and direction before
choosing **Apply** within 30 seconds. Automatic navigation can open the
tab and prepare this review. It cannot approve a change. Use a trusted
app and keep the checkbox uncovered. **Review undo** restores the value
after a verified change and leaves the tab open. Mixed checkboxes and
unknown preferences are excluded. An app may save preferences immediately.

Use **Find a setting to** to explicitly search across tabs by purpose.
For less familiar typed descriptions such as “Find a setting to wrap
overflowing lines at the edge of the editor”, enable **Use local AI for
unfamiliar phrases**. The model sees the description and a fixed list of
display preferences. It can suggest one change or abstain. Check the
setting and direction before applying. After Apply and a verified undo,
repeating the same wording on the same connection can prepare another
review without calling the model. A changed layout or value stops replay.

With **Use local AI for unfamiliar phrases** enabled, descriptions outside
the built-in vocabulary can also suggest one button label. Only a matching
control on the selected page counts.

When you name a tab, the cursor requires one matching header. It skips
other pages and reserves a move to return if the control is missing or
ambiguous. Two allowed moves are enough even on a long tab strip.
Replay looks up the header again. For a display change, the cursor
rechecks both the selected tab and the checkbox before applying it.
You can also type “Find a setting to make long lines fit in the editor
on the Display tab”. The model cannot choose a different tab.

In Windows 0.173.0 you can ask **Is Mute checked on the Recording tab?**
or **Where is the Zoom in button on the Advanced tab?** in a picked desktop
app. The cursor opens the named tab and checks only that page. It reads
the checkbox again on replay and never presses the button. If the page
has no match or several matches, it returns to the starting tab when safe.

In Windows 0.178.0, pick a desktop window and try **Open the tab
where Mute is checked** or **Open the tab where the Landscape radio
button is selected**. You can say either command with desktop voice
commands enabled. Type an exact control name for other settings. Use
**unchecked** or **not selected** to look for the opposite state.

The search checks the current tab first, then the other tabs in strip
order. It leaves the first match open and never changes a control.
A partly checked box matches neither checked nor unchecked. If a page
has duplicate matches or an unreadable state, the search stops and
returns to the original tab when safe. The move limit must allow a
return trip. Replay checks current states again without a model call.
If you interrupt, the cursor stops in place.

To compare two pages, try **Compare the Mute checkbox on the Playback
and Recording tabs**. This phrase is also available in the picked-window
voice commands. You can type other exact checkbox or radio button names.
The assistant checks both headings before leaving, reads the two states
in sequence, and returns to the starting tab. Allow three moves, or two
if either page is already selected. Replay reads both states again.
If you interrupt the check or the window changes, the assistant stops
where it is and discards the partial answer.

When a newly selected tab looks empty, the cursor briefly checks again
for controls that load late. It also does this on a named tab or a
previously verified shortcut when other controls are already visible.
The cursor waits without selecting the tab again. A new match must
appear in two consecutive checks. Press Esc or move the mouse to stop.

Without a tab name, the cursor checks the current page first. When you ask
to open the tab containing a control, it can try the last verified tab next.
It checks the tab identity and looks for the control again. If the control
moved, the cursor searches the other tabs in order when the move limit
allows, or returns to the starting tab while the window remains stable.
State questions and changes skip this shortcut.

With local AI enabled, repeating a button description can also reuse its
verified label. **Forget hints** or disconnect to clear both kinds of
shortcuts. They stay in memory and never grant permission to act.

The cursor
leaves the first page with a single match open. The app must expose controls
under the selected tab in Windows UI Automation. A miss or duplicate on a
page returns you to the starting tab if the window is still stable. The
default eight-move budget includes this return. If there are too many
pages, use the header name instead. Switching tabs can load app content.
Move the mouse or press Esc to stop. After a stop or a change in the UI,
check the selected page. No automatic return is attempted.

Choose **Review undo** to check the starting tab before returning to it.
**Replay** previews a fresh search using the verified label. It works
without a second model call even if the tabs have been rearranged.
For state questions, replay reads the control again. The answer describes
the first matching tab only. If the app doesn't expose the state or the
two observations disagree, the cursor stops without guessing.
Browsers and supported editors have separate commands.

## Open a KiCad tool

Use an English standalone KiCad 10 PCB or Schematic Editor. In **Ask**,
pick its main window or name the editor. Choose **Open** after reviewing
the destination. To go directly on Enter or voice, enable automatic
navigation for this connection. Use **key cad P C B editor** or
**key cad schematic** in spoken requests for tools shared by both apps.

| Request | What opens |
| --- | --- |
| Where are the footprint libraries in KiCad? | PCB Editor → Preferences → Manage Footprint Libraries |
| Open the footprint browser in KiCad PCB Editor | View → Footprint Library Browser |
| Open the symbol libraries in KiCad Schematic Editor | Preferences → Manage Symbol Libraries |
| Where can I browse symbols in KiCad Schematic Editor? | View → Symbol Library Browser |
| Open library paths in KiCad PCB Editor | Preferences → Configure Paths |
| Open design block libraries in KiCad Schematic Editor | Preferences → Manage Design Block Libraries |
| Open the zone manager in KiCad PCB Editor | Tools → Zone Manager |
| Open router settings in KiCad PCB Editor | Route → Interactive Router Settings |
| Open the design rule editor in KiCad PCB Editor | Tools → DRC Rule Editor |
| Open schematic setup in KiCad Schematic Editor | File → Schematic Setup |

Both editors support library paths, design block libraries and the
hotkey list. Name the editor for shared tools. The library manager
shows the library tables. The browser lets you inspect individual parts.
These commands stop after opening the requested window. They do not
modify the tables, apply settings, run checks or accept setup prompts.
If KiCad asks to initialize libraries, review the prompt yourself.

## Open a nested settings page

For a standalone English KiCad 10 editor, you can leave the window
blank in **Ask**. Try “Where can I change colors in KiCad PCB Editor?”
Choose **Open** or enable automatic opening on Enter or voice. The cursor
opens Preferences and selects Colors under PCB Editor. Leave the dialog
open and ask “Where can I change the grid spacing in KiCad PCB Editor?”
For speech, say “key cad P C B editor” or “key cad schematic”.

Both editors support Colors, Grids, Toolbars, Display Options, Editing
Options, Hotkeys and Common. The Schematic Editor also supports Field
Name Templates and Simulator settings. “Open the hotkey list in KiCad
PCB Editor” displays the list. “Where can I change keyboard shortcuts
in KiCad PCB Editor?” opens the Hotkeys page for customization.
The cursor stops on the requested page and leaves the settings alone.

Name exactly one editor with a single visible window. Put the page last
in a sequence. Allow four steps for a nested page and one more if the
app needs to start. With local AI enabled, try “In KiCad PCB Editor,
show me where to adjust the spacing between grid lines”. You can use
**Replay** or save the verified route as a routine with AI off.

To work in a window you select, choose **Ask → Pick window**. Select a trusted desktop
app's settings dialog with a tree, labeled tabs or a settings sidebar.
You can also pick a standalone KiCad 10 editor.
**Preview** shows what the cursor will look for. Choose **Open page**.
This action navigates to a page. You make any changes yourself.

In Windows 0.166.0, the pointer moves between settings categories
and tabs. During a search it can show **Checking category** with **Audio**,
then **Checking tab** with **Playback**. These captions describe a search
in progress. Wait for the result in Ask. Move the mouse or press a key
to interrupt. Choose **Settings → Cursor & overlays → Instant** to skip
the glide.

| Picked window | Try this request |
| --- | --- |
| KiCad PCB Editor or Schematic Editor | “Where can I change keyboard shortcuts?” opens Preferences and selects Hotkeys. |
| KiCad PCB Editor or Schematic Editor | “Where are the color settings?” |
| KiCad Preferences | “Open display options” or “Open the Colors page under Schematic Editor” |
| A settings window with an Appearance category | “Open the Fonts page under Appearance” |
| A settings tree with an audio section | “Where can I adjust the buffer size?” |
| An Audio tab with more tabs inside | “Open audio devices in preferences” |
| A settings sidebar with an Audio category | “Where is the buffer size?” |
| A tabbed settings dialog with a Sample Rate slider | “Where is the sample rate in settings?” |
| A tree with an unknown layout | “Find the Units page in settings” searches for that exact page name. |
| A tree with three levels | “Open settings tree Preferences > Display > Units” |
| A top-level item | “Open the Hotkeys tree item” |

With a standalone KiCad 10 editor selected, the cursor can open
Preferences itself. It uses the editor you picked to disambiguate pages
that occur in both sections. The dialog stays open. No setting is
changed by the cursor and it never presses OK.

### Start from another app’s main window

In **Ask → Pick window**, select the main window of a trusted desktop
app. Type “Where is the buffer size?” Check **Preview**,
then choose **Open page**. To act on speech or Enter, enable **Open tabs,
menus or settings pages on Enter or voice** for this connection.

In Windows 0.196.0, the assistant can start the local
menu and settings helper while you speak. Try “Which menu has Dark Mode?”
in a supported WPF app. The helper starts only after **Listening** appears
for a command with automatic navigation enabled. Waiting for the wake
phrase alone leaves it off. The helper gets no microphone audio, partial
transcript or window details during startup. Before acting, the assistant
checks the recognized request, your input and the selected window.
Menu previews can also start this helper while you read. An unused helper
exits after 20 seconds. Menu navigation works with local AI off.

| Try saying | What the cursor looks for |
| --- | --- |
| “Where is the buffer size?” | Buffer settings, including a matching slider |
| “Where do I choose the audio output?” | An output or playback device page or selector |
| “Where do I choose the audio input?” | An input or recording device page or selector |
| “Where are the keyboard shortcuts?” | A page for hotkeys or keyboard bindings |
| “Where are the MIDI settings?” | MIDI or MIDI Devices |
| “Where can I find the grid spacing?” | Grid settings |
| “Open settings and find keyboard shortcuts” | Hotkeys or a keyboard bindings page |
| “Where are the app settings?” | Open the picked app’s preferences without selecting another page |
| “Open preferences and find audio devices” | A page or selector for sound devices |
| “Open preferences and find the Colors page under Display” | Display → Colors in a settings tree |
| “Open preferences and find the sample rate” | The sample rate page or control |
| “Open preferences to reduce audio latency” | Buffer size without a model call. |

Try “Open preferences” in a picked app with a standard settings dialog.
The cursor checks that the dialog belongs to the app and that its accessible
tabs or sidebar have a stable selection. Repeating the request rechecks
the same dialog. Then try “Now find audio devices”. If the app uses a
custom settings surface, the dialog may open without verification. In
that case the cursor stops and does not save a follow-up target.

For a known settings topic, the cursor can use an open settings window
or open the app’s dialog itself. For an exact page name, “Find the
Channels page in settings” stays in the picked window. “Open preferences
and find the Channels page” asks the cursor to open the dialog first.

If several categories have a Colors page, name its parent.
“Open preferences and find the Colors page under Display” opens
the dialog and follows only that branch of its settings tree. For deeper
paths, type “Open settings then open the Units page under Display under
Layout”. The cursor allows up to five levels and checks the minimum move
budget before opening a menu. Expanding a category may select it. If the
path stops partway, the dialog and expanded categories can remain open.
Replaying a verified path checks the current tree again without local AI.
In a Windows UI Automation settings tree, if the category the cursor
expands shows a “Loading” or “Please wait” child, it waits up to about
2.2 seconds for that placeholder to clear. It checks the same branch
without expanding it again. If loading stalls, check the window before
retrying. The cursor also checks for these placeholders when following
an explicit path through an already expanded category.

The cursor looks for **Preferences**, **Options** or **Settings** in a
standard Windows menu, a supported WPF menu bar or an accessible toolbar.
For standard Windows menus, the assistant can follow two nested
categories, such as **File → Preferences → Options → Settings**. Each
category must be named Preferences, Options or Settings, without repeating
a category. The assistant inspects the menu without expanding it and invokes
the unique enabled command directly. Inspection and invocation use two moves
at either depth. Leave at least one more move for the destination page.
If the path changes before dispatch, the assistant stops.

In Windows 0.197.0, **Open app preferences** can also
find a settings command under unfamiliar headings in a standard Win32
menu. For example, **Studio → Workbench → Layout → Tuning → Application
Preferences** opens the app’s dialog. Say **Now find audio devices** to
continue there, or ask **Open preferences and find the buffer size** in
one step.

For these paths the command must explicitly start with **Application** or
**Program** followed by **Preferences**, **Options** or **Settings**.
An unrelated **Options** command stays untouched. The assistant reads
up to four menu levels without opening each one, then checks the full
path, the unique command ID and the picked window before dispatch.
The resulting dialog must belong to that app and have a matching title.
If the wrong window opens, the assistant stops without interacting with it.

When you preview an explicit request to open app preferences, the panel
can prepare one local Windows helper in the background. It receives no
window, process ID or command during preparation. It expires after 20
seconds of waiting. You can choose Open immediately. If the helper is
not ready, navigation starts normally.

Windows 0.185.0 also recognizes **Application Preferences**,
**Program Options** and similar commands on a supported menu or toolbar.
Pick the app window and try **Open preferences and find the buffer size**.
The agent checks the dialog owner and selects the matching page without
editing the value. If the menu label changes while it is checking, it stops.

In Windows 0.199.0, **Open app preferences** can also use
an icon-only button on a WPF toolbar. Pick the app window first. A gear
or blank label needs both a recognized accessibility ID and matching
help text, such as `PreferencesButton` with “Open application preferences”.
The assistant checks both again before opening the dialog. It stops on
ambiguous matches and never clicks a guessed location. If the app omits
these details, open its settings window and pick that window directly.

With WPF it can open Tools, Edit, Settings or File, close a menu with
no match and try another. Each opened or closed heading costs one step.

In the Windows preview, “Open preferences and find the buffer size”
can also follow **Tools → Options → Preferences** before looking for
the page. The assistant can expand one submenu named Options, Settings
or Preferences. It checks the menu path again before opening the dialog.
If two commands match or the target changes, it stops. Allow at least
four steps for a submenu, dialog and page, including the first heading.
A deeper page may need the full eight-step budget.

### Find Preferences under unfamiliar headings

In the Windows 0.202.0 preview, pick a trusted WPF app in **Ask** and
request **Open preferences and find the buffer size**. Choose **Open page**
or use automatic navigation for that connection. The assistant can search
up to four levels of standard WPF menus, back out of a dead end and
continue through a path such as **Studio → Workbench → Application
Preferences**. It checks the dialog owner and title before looking for
the requested page. It leaves the setting unchanged.

On an unfamiliar path, the final command must say **Application** or
**Program** followed by **Preferences**, **Options** or **Settings**.
A bare **Options** command on that path stays untouched. Duplicate
commands in a popup, changes during verification and physical input
stop the request. Custom headings must use short English words.
The search skips sensitive categories such as recent files and passwords.
Opening and closing menus counts toward the action limit.

For two minutes after success, another request to open Preferences in
the same picked window can try the verified headings first. This hint
stays in memory as temporary identifiers. The assistant rechecks each
control and can look elsewhere if a command moved between requests.
Disconnecting clears the hint. A follow-up starting with **Now find**
still requires the original dialog to be open.

Open Computer Use can follow two distinct WPF submenus.
For example, **Open preferences and find the buffer size** can follow
**Tools → Options → Settings → Preferences** and select the page.
Allow at least five steps for that path. Each submenu must have an exact
Options, Settings or Preferences label. The cursor rechecks the open
path before each action. If an earlier menu changes, stop and inspect
the app before retrying. Menus can remain open after interruption.
Open Computer Use uses the verified WPF menu item's accessibility
default action to open it. If Windows cannot match the item to the
same accessible control, the assistant stops without a coordinate click.

Move the mouse or press a key to stop queued navigation. A Windows
command already sent to the app can still finish. Check the open menu
or page before retrying. The assistant leaves the app running.

The cursor checks that the original app owns the English dialog and
leaves it open. After a successful WPF request, the cursor tries the
same heading first on the next search. It checks the controls again.
Disconnecting clears the current session.

### Remember a Preferences menu

In the installed Windows panel, after the cursor verifies a WPF route,
you can choose **Remember Edit menu on this PC**. The button names the
verified heading, which can also be Tools, Settings or File. This is
optional. After a restart, pick the app again and request a settings page.
The cursor checks the saved heading first. If the item has moved, it can
check other supported menus within the usual move limit.

The local **data/menu_hints** folder stores a SHA-256 fingerprint of the
executable path, the heading and save or archive operations. Anyone who
knows a likely path can check whether it matches. The record contains no
window titles, page labels, prompts, control identifiers or permissions.
It only affects the order of the menu search. Automatic actions still
require a fresh opt-in.

Pick the app and choose **Archive Edit menu hint** to stop using the
saved order. Archiving retains earlier records on disk. After a layout
change you can archive the old heading and save the newly verified one.

### Continue in the same Preferences dialog

After a successful menu request, keep the dialog open and the same app
connected. Try “Now find audio devices” or “Now find the Fonts page”.
For a custom label, type “Now find the playback offset setting”. For a
specific branch, try “Now find the Colors page under Display”.
Use **Open page** or enable automatic navigation for Enter or voice.
Preview leaves the app alone.

“Now” limits the search to the last verified dialog. The cursor checks its
owner, process, thread, window handle and caption again. It will not open
a menu to replace a closed dialog. If the search fails or you disconnect,
start again with “Open preferences and find …”. The examples above use
the local accessibility tree and require no model. These follow-ups apply
to the general menu workflow, excluding app-specific KiCad and Audacity routes.

In Windows 0.172.0, after verifying a Preferences dialog the app can
prepare one helper during a pause. It receives no target until the next
request passes validation. It handles one request or exits after 20 seconds
of inactivity. Immediate requests can still use the normal launch path.

In Windows 0.188.0, previewing a recognized settings
question such as “Where is the buffer size?” can start that helper while
you review the request. For questions that require local AI, preparation
requires AI to be enabled. This preparation starts no model, transmits no
question and receives no window handle. Confirmation still checks the
live target. Immediate requests do not wait for preparation.

Windows 0.178.0 also prepares a helper after a successful settings
search in the main window. The next search checks the window, menu and
live controls again. The helper cannot reuse a prior selection or click
before the new request.

You can also ask questions such as **Now where is the sample
rate?** and **Now where are the keyboard shortcuts?** For less familiar
wording, enable **Use local AI for unfamiliar phrases** and try **Now where
can I adjust buffering for audio recordings?** The model receives the
question and a short list of topics. It can choose a topic or decline.
The assistant checks the dialog before inference and again before navigating.
It selects a page or points to a control without changing its value.

After a verified answer, replay uses the topic directly, even with AI off.
For example, **Now find buffer size** searches the same dialog again.
Closing the dialog prevents the replay from opening a replacement.

For a familiar topic, the cursor can also remember which category
contained the answer. For example, if Buffer Size was under Hardware,
it tries Hardware before Audio the next time it needs to search. It
still checks the active page first and looks for the target again.
This works with AI off. Changing connections clears the temporary order.

After finding a supported setting, choose **Remember page order on this PC**
to try the same category and tab first after reconnecting. For example,
**Find the buffer size setting in preferences** can reuse the same order
as **Find the buffer length setting in preferences**. You still pick the
app and approve navigation normally. The agent checks the current controls
and can search other tabs if the setting moves.

This optional local record contains a fingerprint of the app path and
catalog topic plus two numbers for the search order. To retire it, pick
the same app, enter the same request and choose **Archive saved page order**.
Older records stay on disk. The current connection can still use its live
results. Reconnect to clear them.

These paths are experimental. A custom popup, Windows Forms MenuStrip,
an unrecognized label or a dialog in another process can stop the
request. If so, pick the settings dialog directly. An interruption can
leave a menu open. Review the current window before continuing.

### Find a setting by describing it

In Windows 0.196.0, open **Ask**, pick a trusted app or its
Preferences window, then say or type one of these questions.

- “Where can I make the text bigger?”
- “How do I switch to dark mode?”
- “Where can I change the line spacing?”
- “Where can I make scrolling faster?”

Use **Open page** to start. If automatic navigation is enabled, a recognized
voice command can start the search directly. These phrases work with local
AI off. The assistant can open Preferences from a supported menu or toolbar,
then follow accessible categories and tabs. For text size, it checks for a
single visible Font Size or Text Size control, including labels such as
Text Size (px). A Fonts page alone does not count. The control stays unchanged.
You can ask “Now where can I make the text bigger?” to stay in the same
verified dialog. Moving the mouse or pressing Esc stops the search.

For less familiar wording, enable local AI and type **Find the control to
make the lettering easier to read**. The model may suggest font size, line
spacing or color theme, or decline to choose. It gets the question and a
short list of choices. The Windows accessibility check still has to find
the control. Repeating a verified question on the same connection can skip
the model call. To specify the target directly, type **Find the font size
control in preferences**.

### Search inside the dialog

If you know the setting’s label but have never used the app before, try
“Open preferences and find the playback offset setting” from a picked
main window. In an already picked settings dialog, type “Find the line
spacing setting in preferences”. Replace the label with up to six short
English words. Only preset phrases are available by voice. The search
works with local AI off.

On the Windows development branch, you can also type **Open preferences
and find Lookahead** from the main window. In a picked settings dialog, try
**Where is Lookahead in preferences?** An unfamiliar label can lead through public
categories such as Audio and Graphics to related tabs such as Playback
or Renderer. Use the exact control label. The search stops at the first
page with a unique match. It reserves moves to return on a miss, so it
may stop before checking every category. An interruption stops movement
immediately and can leave the last visited page open.

Use **setting** for a checkbox, radio button, slider or dropdown.
You can type “Where can I adjust the playback offset setting?”
A slider caption can include a colon and a unit such as (ms), (Hz),
(dB), (px) or (%). For an unnamed slider, the app also checks a
separate caption directly above or to its left when the accessibility
group contains only that text and slider. Windows 0.183.0
also recognizes up to eight stacked rows in one group. Each row must
have one static label followed by one supported selector. Rows must
stay in order without overlapping. A password field, editable dropdown
or extra control prevents matching by position in that group.

In Windows 0.171.0, separate captions also work with
unnamed checkboxes, radio buttons and closed, non-editable dropdowns.
For example, pick a supported settings window and ask **Where is the
buffer size?** The cursor can find a dropdown below a static **Audio
buffer length (samples)** label and mark it without opening it. The
label and selector must share a group. A conflicting accessible name or label
association blocks this match.
The assistant leaves the selected value alone. **Read sample rate and
buffer size** still requires two numeric sliders with explicit units.

In the Windows preview, Preview lists equivalent labels for eight
common settings. For example, “Find both sample rate and buffer size
settings in preferences” can locate **Sampling frequency (kHz)** and
**Audio buffer length**. Other groups cover input devices, output devices,
font size, color theme, frame rate and hardware acceleration. The app
checks the alternatives in the same pass without extra clicks or a model.
It rejects a pair that asks for two names for the same control. Two
matching controls on a page count as ambiguous, even if one label is
exact. Other control names still require the requested wording.

In Windows 0.166.0, a successful search can help the
next search in the same connection. For example, after finding **Buffer
size**, asking for **Buffer length** can take you straight to the last
verified tab. For pairs you can also reverse the order. This only changes
which category and tab the cursor tries first. It checks both labels
again before reporting success. Reading values requires a separate request.

Use **page** for a page title. The setting search checks the
current view and a limited set of related categories and tabs. A matching
page title alone cannot complete it. The cursor stops at the first view
with one visible match and leaves the value alone. Other views may have
the same label. A duplicate in the current view stops the search.

### Describe views in a picked window

Choose a supported window in Ask and enable
**Use local AI for unfamiliar phrases**. You can omit the app name when
describing a view. For example, in a picked VS Code window try “Show me
files with pending edits then show me unresolved compiler warnings”.
**Preview** does not call the model. **Open with AI** plans the entire
request before navigation. The model receives the descriptions and
matching view choices, without any live file contents or screen captures.
This opens views only. It does not list the files or fix the warnings.

In Windows 0.171.0, try **Show me files with pending edits
then open Output** after the example above. The app reuses the verified
Source Control choice and opens Output directly. If you instead ask
**Show me files with pending edits then show me the shortcut keys for
commands**, only the new description needs the model.

Up to eight verified choices stay in memory for that connection. Each
requires the same description and menu. The app rechecks the action budget,
window and each destination. A failed replay drops the participating
choices. Disconnect, clear hints or turn off local AI to forget them.
Omitting an app name does not authorize starting a program or moving to
another window.

### Find two settings together

In Windows 0.166.0, pick a trusted desktop app in Ask.
Type or say **Where are my sample rate and buffer size?** The cursor
uses the current settings window or looks for Preferences in the app's
menu or toolbar. It searches for both controls on one page and leaves
their values alone. Preview shows the possible menu step. Other supported
pairs are **input device and output device**, **font size and line spacing**
and **playback offset and playback volume**. These questions work offline.
For custom labels on Windows, type **Where are
Lookahead and Threshold in preferences?** in a picked settings dialog.
From the picked main window, try **Open preferences and find Lookahead
and Threshold**. Both controls must appear together on one page. A
previous search for either control can put its category first when the
searches use the same category list. In Windows 0.189.0,
this also works in reverse. After finding both controls, switch pages and
ask **Where is Threshold in preferences?** The assistant tries the shared
category first if prior matches agree, then verifies the requested control
again. It leaves values unchanged. Disconnecting clears these session hints.

While you type a supported control search, the app can prepare one helper
without sending it a window, control name or command. The prepared helper
can search a directly selected top-level settings window only after the
usual permission, identity and focus checks. That search cannot open a menu
or request an audio value reading.

You can also specify the labels directly.

In a picked settings dialog, try “Find both sample rate and buffer size
settings in preferences”. From a picked main window, use “Open
preferences and find both sample rate and buffer size settings”.
Preview checks the wording. Choose **Open page** to run it, or enable
automatic navigation to run it on Enter or a supported voice request.

The cursor checks the selected page first, then related categories and
tabs within one move limit. It looks for one visible control per label
on the same page. A page with just one matching control is insufficient.
When both controls are visible, the cursor marks them together with two
rings and leaves their values untouched. A duplicate on a page stops the search. On a
miss or duplicate, the cursor attempts to return if the layout is stable.
Interruption stops further moves, including the return.

Type two different labels of up to six words each. Voice supports the
example above and three other pairs, “input device and output device”,
“playback offset and playback volume” and “font size and line spacing”.
Use a trusted app with accessible settings pages. Neither names nor
values from the window go to an AI model.

### Read an audio buffer duration

In Windows 0.166.0, pick a trusted app and
say or type **Open preferences and read sample rate and buffer size**.
If the dialog is already selected, use **Read sample rate and buffer size
in preferences**. Preview shows the planned search. Choose **Open page**
or enable opening on Enter or voice for this connection.

The cursor searches related categories and tabs, marks both sliders and
shows the duration of one buffer. Ask keeps the result visible. At
48,000 Hz, a 256-sample buffer spans 5.33 ms. This calculation does not
measure total input or output latency. Replay reads both values again.

This requires two accessible numeric sliders on one page with English
captions and explicit units such as **Sampling frequency (kHz)** and
**Audio buffer length (samples)**. Lists, text fields, unlabeled units
and custom drawn controls cannot provide readings. The regular **Find
both** command still checks labels only. The read command has been tested
in a Windows fixture, not in a production DAW.

### Reusing settings routes

While connected, the cursor remembers up to 32 verified category and
tab preferences across exact labels and built-in topics. For example,
if Playback Offset was under Audio → Devices, it checks Devices first
next time it needs to search Audio. It still checks the current view
before moving. If the setting moved, it can keep searching within your
move limit. Disconnect to clear these preferences.

This search works with accessible tabs and labeled settings sidebars.
The Windows app also supports category trees labeled, for
example, **Settings categories**. Expand the relevant branches first.
The selected category must match the title of a separate visible pane.
For “Find the playback offset setting in preferences,” the cursor can
select Audio and open Playback. It leaves the setting unchanged.

KiCad and Audacity use separate adapters. Open the dialog explicitly
when starting from an app’s main window. A failed search may leave
that dialog open.

The cursor looks at accessible pages and can expand a few relevant
categories. A question about a topic can match equivalent names such
as Units or Measurement units. Duplicate matches stop the search.
If a page is hidden, expand its parent or give a path with up to five
short English labels, starting at the top category.

If there is no tree, the cursor can check a row of settings tabs and
one row inside the selected tab. The window or outer row needs a
recognized English accessibility label such as Settings, Preferences
or Options. The cursor checks matching page names first. For a topic
question it can also recognize a visible slider, dropdown, checkbox
or radio button by its label. It can briefly circle the matching
control and leaves the value alone. “Find the Sample Rate page in
settings” requires an actual page with that name.

The cursor also recognizes single-selection sidebars labeled **Settings
categories**, **Settings pages** or the equivalent with **Preferences**
or **Options**. Each selected row needs a visible content pane with the
same accessible name. Within that pane the cursor can open a tab or find
a labeled control. An unlabeled list or a list of values is ineligible.

For example, in a picked app with an **Audio** category, ask “Where do
I choose the audio output?” The cursor can open Preferences, enter Audio
and check Playback for a visible **Output device** dropdown. Ask about
audio input to check Recording instead. The dropdown stays closed.
These requests work with local AI off. The app must expose recognizable
English labels through Windows accessibility.

In Windows 0.167.0, the cursor tries a dedicated
**Playback** or **Recording** section first for output or input devices
when it has no previously verified route. It verifies the requested
selector before confirming success. If the section lacks that selector,
it can continue to Audio within the remaining move limit.

The cursor can check a short list of related tabs within a category.
It reserves a move for each level it may need to restore. With too few
moves it can stop before checking a tab. On a miss, duplicate match or
move limit it tries to return to the starting view. Interruption or a
changed layout stops further moves, including any return. **Open page**
does not grant permission to change a value.

In Windows 0.167.0, a visible progress bar in the
searched settings pane can pause control discovery. The assistant
rechecks the page without selecting the tab again. A persistent progress
bar, including a meter exposed as one, can prevent verification. If the
page changes during the wait, check the current selection before retrying.

During the same connection, a verified tab can be tried first next
time. The cursor checks for the requested control again. If an update
moved it, the search can continue within the remaining move budget.

In Windows 0.166.0, try “Where can I reduce audio latency?”
with AI off. The cursor looks for buffer size. “Where can I choose my
headphones?” looks for audio output. Neither request edits a value.
An app may have other sources of latency, so finding the buffer control
does not establish what caused a delay.

In Windows 0.171.0, **Where can I reduce latency for
audio recordings?** and **Where can I reduce playback latency?** also
work with AI off. Pick a trusted app window, or say **Where can I reduce
latency for audio recordings in Audacity?** for a running Audacity 3
window. Type **Open Audacity to find recording latency settings** to
include an explicit launch in the plan. The assistant opens Audio
Settings and leaves your devices and buffer values alone.

In Windows 0.173.0, pick a trusted desktop application and try
**Where can I use my graphics card to speed up rendering?** The assistant
looks for hardware acceleration without switching it on. **Where is the
frame rate?**, **Where is vertical sync?** and **Where can I change the
rendering backend?** also work without a model. A matching page may be
enough to finish navigation. The assistant does not read or change GPU
settings. With local AI enabled, less familiar graphics questions can
resolve to one of these four topics.

In Windows 0.178.0, these questions also work with local AI off.

- **Where can I use my graphics processor to speed up rendering?**
- **How do I cap my frame rate?**
- **Where can I switch the renderer?**
- **Where can I adjust the audio buffer length?**
- **Where can I change the sampling frequency?**
- **Where can I remap keyboard shortcuts?**

Each question opens the matching settings page and leaves its values
alone. If you saved a shortcut for a question that the app now handles
directly, you can still archive it. The direct route takes precedence.

For less familiar questions, turn on **Use local AI for unfamiliar
phrases**. Try “Where do I switch from inches to millimeters?” or
“Where can I adjust buffering for audio recordings?” The
local model picks one topic before the cursor moves. The app checks
for a matching page. For example, a buffer size request can find an
**Audio buffer length** slider. If two controls match on the same
page, the search stops without choosing one. The first request
may have to load a model. Basic page requests work with AI off.

With AI still enabled, ask the same question again to reuse the topic.
The cursor remembers up to eight successful interpretations for this
window in memory. Each request checks the live controls and can find a
setting that moved. A failed repeat drops that interpretation. Turn off
local AI or disconnect to clear them all.

### Keep a verified topic across restarts

In Windows 0.173.0 with a local profile, choose **Remember Hardware
Acceleration on this PC** after the assistant verifies an AI interpretation.
The button names the topic it will save. Reconnect to the same application
and ask the same question with local AI enabled to skip the model call.
The usual window selection, navigation permission and live checks still
apply. A failed lookup stops reuse for this connection. You can also
choose **Preview shortcut** with AI off to put the direct command in
the entry box. Review it and choose **Open page** to navigate.

The local **data/page_hints** folder stores the public topic and a
fingerprint combining the executable path, question wording and whether
you explicitly asked to open Preferences. A fingerprint can be guessed
from known inputs. No window identifiers, screen contents or permissions
are saved. In-dialog follow-ups beginning with **Now** stay session-only.
To retire a shortcut, repeat the question in the picked app and choose
**Archive** next to the topic. Earlier records remain in the local folder.

After a verified selection, choose **Replay** to preview the same
search or path. A search checks the live layout again and can follow
a page that moved or changed to a recognized name. The model can
stay off. Changing the selected window or PID clears Replay.

Enter and speech preview by default. To navigate automatically for this
connection, enable **Open tabs, menus or settings pages on Enter or voice** or
**Open editor tools or tree pages on Enter or voice** in KiCad. Speech
supports fixed phrases such as “Open the Colors page under Display”
and “Where are the color settings” in KiCad. Type other paths.

Opening a category can select it, load content or save a preference
about which page to show next. The new task clears previous tab replay
and undo state. Move the mouse or press Esc to stop further steps.
Check the last page after a stop, a missing label or a duplicate.
Expanded branches and intermediate selections can remain in place.

### Open a menu in a picked Windows app

In **Ask → Pick window**, choose a trusted app with a standard WPF menu bar.
Type **Open menu View > Appearance > Color Themes**, substituting exact
English labels. Choose **Open menu** to proceed. Enter and speech preview
the path unless automatic navigation is enabled for this connection.

With the example layout, say **Open the Appearance submenu of View**,
then **Open the Color Themes submenu**. If the menus close, say
**Open that menu again** within two minutes. Each follow-up checks the same
window and retraces the last verified path. Type paths outside the voice
vocabulary. The path can include up to four levels within your action limit.

Windows 0.203.0 can open and close unfamiliar WPF menu headings without
waiting for a focus change at each level. It checks the control's identity,
name, role and state, then checks again before using the accessibility
action **Open** or **Close**. If that action is unavailable, the assistant
can use Windows' explicit expand or collapse operation. A command or
checkbox replacing the heading stops navigation.

**Find a menu without knowing the path** in Windows 0.194.0.
Choose **Open menu** after typing **Where is the Color Themes menu?** or
**Open the Color Themes menu**. With automatic navigation enabled, you
can also say either phrase. For other names, try typing **Find the Wave
Palette menu**, substituting the exact English name. To restrict the
request to a particular path, use **Open menu** followed by the path.

The assistant checks for the requested name first at each level. It
explores common headings such as View, Window, Tools and Appearance,
and closes branches it opened when they lead nowhere. An already open
menu restricts the search to that branch. Each step, including going
back, counts toward the action limit. If there are several matches in
different branches, the search stops at the first verified match. A
duplicate at the same level stops the search. Ask shows the path after
verification. For two minutes, a repeated search in the same window
tries the verified headings first and checks their current layout.

**Find an option inside a menu** in Windows 0.195.0.
In a picked WPF app, type **Which menu has Dark Mode?** or **Open the menu
containing Grid Lines**. Choose **Open menu**. The cursor opens the first
matching menu and points to the row without selecting it. Ask shows the
full path. Use the exact English label for other options.

Both phrasings also work by voice for Dark Mode, Light Mode, Grid Lines,
Snap to Grid, Full Screen, Word Wrap, Line Numbers, Presentation Mode
and High Contrast.
A duplicate on the same level, a disabled option or a changed row stops
verification. **Open that menu again** retraces only the verified menu
headings. Repeat the original question to check the option again.

#### Read a menu checkmark

In Windows 0.203.0, pick a trusted WPF window in **Ask** and try
**Is Word Wrap on?** or **Are Line Numbers checked?** Choose **Open menu**
to search, or enable automatic navigation for that connection. Voice
supports the options above. For a different label, type a question such
as **Is the Smart Guides menu option checked?**

The cursor reads the live checkmark without selecting the row. It shows
**Checked** or **Unchecked** beside the option and in Ask. This describes
what the menu reports. If the app exposes no clear checkmark, Ask reports
**Checkmark unavailable**. If the value changes during verification, the
assistant stops. Asking again always reads a fresh value.

In Windows 0.234.0, direct menu lookups and checkmark questions
recognize common alternate display names without a model call. For
example, **Is Word Wrap on?** can find **Soft Wrap** or **Wrap Lines**
after an app update. Ask reports the name it found. If two alternatives
appear in the same popup, the assistant stops. A later change request
still needs a fresh check of the specific option.

Windows 0.235.0 also checks unfamiliar multiword labels in WPF menus.
For example, type **Is the Phase Correlation Meter menu option checked?**
It can match **Show Phase-Correlation Meter** or **Display Phase Correlation
Meter**. Ask uses your wording for these matches. Word order and qualifiers
must agree. A match based on wording alone cannot authorize a later toggle.

With local AI enabled, try **Which menu keeps long lines inside the editor?**
or **Is the menu option to wrap long lines checked?** The local model
receives your description. Windows checks the live menus for names such
as **Word Wrap**, **Wrap Lines** and **Soft Wrap**. Two matching rows in
one popup stop the search. If the label is unclear, ask for its exact
name instead. For two minutes, repeating the same question in the same
picked window can reuse the last match without another model call.

In Windows 0.234.0, a question about a familiar area such as the
editor can also describe an option outside the built-in list. Try
**Is the menu option for adjusting line spacing in the editor checked?**
The local model can propose **Line Spacing** from your description.
Windows searches for the exact label and reads its current checkmark.
Only a verified match is remembered. Repeating the question checks the
live state again. The model receives your question and the relevant
catalog descriptions. Menu contents stay out of the prompt.
The assistant always checks the current row and never caches its checkmark.

**Windows 0.233.0.** With local AI enabled, you can ask about other
controls in between. Ask remembers up to eight verified menu questions
for two minutes after each successful lookup in the same window. For
example, ask about wrapping long lines, locate a different menu item,
then ask the wrapping question again. The cursor checks the live menus
and reads the current state without asking the model again. A failed
lookup drops the saved route. Turning off local AI clears the history
but keeps the immediate follow-up available. Disconnect to clear both.

Menu searches and checkmark questions leave commands and checkboxes untouched.
If a parent changes, the search stops. Apps can load content as a menu opens.
Move the mouse or press Esc to interrupt. Menus may stay open after a stop.
Custom menus and other UI frameworks need separate support.

**Unfamiliar headings in Windows 0.197.0**

In **Ask**, pick a trusted app with a standard WPF menu. Say or type
**Where is the Dark Mode option?** Choose **Open menu** or enable automatic
navigation for that connection. A search can now follow a layout such as
**Studio → Canvas Styling → Pigment Library → Dark Mode** even when the
assistant has no guide for that app. For other labels, type **Which menu
is Word Wrap in?** and substitute the exact English option name.

The assistant checks for the requested name first. It prioritizes a
previously verified route and relevant categories, then checks unfamiliar
headings before unrelated standard categories. In a crowded menu it can
leave unrelated submenus unexplored to try another top-level menu within
the same move limit. It reserves enough moves to close the branches it
opened on a miss. An interrupted or ambiguous
search can leave menus open. Press **Esc** to close them.

Only visible, enabled WPF submenus qualify for exploration. The helper
skips checkboxes, commands and sensitive categories such as recent files
and passwords. Unfamiliar headings must consist of up to five short words
using English letters, spaces or hyphens. A custom-drawn menu without
Windows accessibility support cannot be explored this way.

The local helper keeps unfamiliar heading names out of the panel, model and
activity log. Ask displays **App menu** or **Submenu** for those steps.
For two minutes, **Open that menu again** uses temporary identifiers to
check the route in the same picked window. A renamed heading stops replay.
Repeat the original question to search the updated layout.

### Open or hide a tool panel (Windows 0.233.0)

In **Ask → Pick window**, select a trusted Windows app with a standard
WPF menu bar. Type **Open the Layers panel** and click **Open panel**.
The assistant searches the menus for **Layers** or **Show Layers**,
checks the current state, then changes it only if needed. Try **Hide the
Layers panel** to reverse it. The app may remember the layout.

The 0.233.0 installer supports Layers, Properties, History, Navigator, Toolbox,
Output, Solution Explorer, Project Explorer, Error List and Timeline.
The menu must expose a checkmark. The assistant verifies that checkmark
and cannot tell whether another window covers the panel. Custom menus
and ordinary command rows are unsupported.

You can also type a panel name outside this list.
For example, **Open the Spectrum Analyzer panel** looks for a checkable
row called **Spectrum Analyzer Panel**, **Show Spectrum Analyzer Panel**,
**Spectrum Analyzer Pane** or **Show Spectrum Analyzer Pane**. The
assistant uses the live menu tree to find the path. Two matching rows in
one menu stop the search. The first verified match in separate branches
wins.

Use up to four short English words for the name. Keep **panel** or
**pane** at the end. For the ten built-in names, the app can omit that
suffix and voice requests still work. For other names, the immediate
parent menu can supply the missing context. For example, **Panels →
Spectrum Analyzer** and **Tool Windows → Show Spectrum Analyzer** both
work. The parent must be **Panels**, **Panes**, **Tool Panels** or
**Tool Windows**. A bare **Spectrum Analyzer** under **Tools** alone
doesn't qualify. The agent checks for a unique checkable row and verifies
its label and identity again before changing it or restoring it with
**Review undo**.

**Teach Voice a panel name.** With the optional local Vosk speech pack,
say **Open the Spectrum Analyzer panel**. Review the first transcript
and correct the name if needed. Choose **Open panel**. With Windows
Speech Recognition alone, type the first request instead.

Once the app verifies the checkmark, open **Voice** and say **Hide the
Spectrum Analyzer panel**. Use **Open**, **Show** or **Hide** followed by
**the**, the name and **panel**. Both speech engines can use the eight
most recently verified custom names in this connection. Picking another
window clears them. These names stay in memory and the assistant checks
the live menu on each request. Hands-free changes still require both
automatic navigation and the tool panel option.

For hands-free use, enable automatic navigation in the picked window,
then **Also show or hide tool panels on Enter or voice**. Say **Open the
Layers panel** or **Hide the Layers panel**. Switching windows through
the picker or turning off automatic navigation clears this choice.
Without the second checkbox, automatic navigation finds the setting
and waits for **Apply change**. Other menu edits still need review.
After a verified change, use **Review undo** and **Restore setting**
within two minutes.

### Show or hide VS Code panels (Windows 0.233.0)

Pick VS Code in **Ask**. Enable automatic navigation and **Also show or
hide tool panels on Enter or voice**. Try **Open the side bar** or **Hide
the panel**. The assistant checks **View → Appearance** and the live
editor layout before and after a change. Asking twice leaves an already
visible panel open. **Review undo** restores the last verified change.

The commands change visibility without choosing a particular
tool. To bring a specific view forward, try **Open Problems** instead.
**Hide status bar** and **Show status bar** require **Change VS Code**
because the setting can sync across devices.

To change both parts of the layout, try **Show
the side bar and panel**, **Show only the panel**, **Show only the side
bar** or **Give me more room to code**. The last request hides both.
These commands leave the secondary sidebar and status bar alone. One
**Review undo** restores the previous pair after a verified change.
Interruption can leave a partially changed layout. Check the window
before trying again.

The assistant looks for accessible layout toggles on the toolbar, even
with a hidden menu bar or a sidebar on the right. If the toggles are
unavailable before it starts, it tries the English **View → Appearance**
menu and accepts recognized shortcut changes. It checks the live editor
layout between steps and skips controls already in the requested state.
If both routes change beyond recognition, the assistant stops. It does
not learn a new control by clicking around.

### Ask about a display setting

In **Ask**, pick a trusted window. Try a question followed by a short
request in the same window within two minutes. For example, say “Is
my minimap enabled?” and then “Switch it off”. You can also say
“Enable it” or “Disable it”. Each spoken request needs its own turn.

| Window | Ask | Follow up |
| --- | --- | --- |
| VS Code | Is the minimap on? | Turn it off |
| VS Code | Are breadcrumbs visible? | Show it |
| VS Code | Is Sticky Scroll on? | Turn it on |
| VS Code | Is the side bar visible? | Hide it |
| VS Code | Is the panel visible? | Show it |
| VS Code | Is the status bar visible? | Turn it on |
| Chrome | Is the Home button on? | Turn it on |
| Chrome | Check the bookmarks bar | Show it on new tabs only |
| Chrome | Check tab groups in the bookmarks bar | Hide it |
| Chrome | Check recent tab switching | Turn it off |

The check may focus the window, open Chrome Settings → Appearance or
open and close VS Code's View → Appearance menu. Use English controls
and the custom title bar in VS Code with an editor open. Leave Chrome's
Appearance tab selected. If the check cannot verify a unique setting,
it stops. You can always ask the full question again.

Voice and automatic navigation can bring up the review. Choose **Apply
change** yourself to save a preference. It may sync to other devices.
If the requested value already matches, **Check again** verifies it.
Changing the window, the control or its value invalidates the request.
Use **Review undo** in the same window to restore a verified change.
Moving the mouse or pressing Esc interrupts the operation. Check the
app before proceeding if a change was already underway.

### Change a display option in a menu

In **Ask → Pick window**, select a trusted app with a standard WPF menu.
Try one of these requests in English.

| Say or type | What Ask checks |
| --- | --- |
| **Wrap long lines** or **Stop wrapping long lines** | Word Wrap, Soft Wrap, Wrap Lines or Wrap Text |
| **Hide Line Numbers in this window** | Line Numbers, Show Line Numbers or Display Line Numbers |
| **Show Grid Lines in this window** | Grid Lines, Gridlines, Show Grid, Show Grid Lines or Show Gridlines |
| **Hide Sidebar in this window** | Sidebar or Side Bar, with or without Show |
| **Show Indent Guides in this window** | Indent Guides or Indentation Guides, with or without Show |
| **Turn off Dark Mode in the menu** | The exact Dark Mode label |

You can also show or hide Toolbar, Status Bar, Minimap, Ruler or Guides in this
window. If several matching rows appear in the same menu, Ask stops.
To choose one explicitly, type the exact name, such as **Turn on Wrap
Lines in the menu**. These direct commands work without a model.

After **Is Word Wrap on?** or **Which menu has Dark Mode?**, try
**Turn it on** or **Turn it off** within two minutes in the same
window. This also works when a description such as **Is the menu
option to wrap long lines checked?** finds a supported setting with
local AI. Ask verifies the same menu path and row again without
calling the model. If the app replaces that row, ask again by name.

1. Choose **Find setting**. With automatic navigation enabled, Enter or
   speech can start this search. The pointer follows the live menu path
   and reads the checkmark. If it already has the requested value, the
   assistant leaves it alone.
2. Check the option, path and current value in Ask. Choose **Apply
   change** within two minutes. The assistant reopens the same path if
   needed, checks that the same option still has the old value and
   changes it once. An app may save the setting across restarts.
3. To reverse the last verified change, choose **Review undo** and
   **Restore setting** within two minutes in the same connection.
   You can also type **Undo menu change** to bring up the review.

If all the menus close after the change, the assistant can reopen the
same path once to verify the checkmark. The menus may stay open for you
to inspect. A change or restore uses one action per level plus one for
the checkmark. Reopening needs another action per level. A three-level
menu needs seven actions in total if it closes.

The assistant checks the app's reported setting. The view may update
separately. If the app replaces a menu item, the action limit prevents
verification or you stop after the change, you may see **Check the
menu**. Inspect it before asking again. The setting may have changed.
The assistant never repeats the toggle to find out.

## Open an application

Start in **Ask** with the PID empty. Choose **Apps ▾** and a program to
preview your request, or type “Open Excel”. Choose **Open Excel** to
switch to a matching window or start the program. Preview and the picker
do not scan installed files or start anything.

Try “Open Chrome then open Task Manager”, “Open Edge and open privacy
settings” or “Start VS Code then open Search then Problems”. The Open
button for an explicit app request allows one startup. A tool question
like “Where is the task manager in Chrome?” normally requires a running
app. Enable **Start apps if needed** to allow startup for tool requests.

For hands-free startup, enable both **Open tools, tabs, folders or Settings on Enter or voice** and **Start apps if needed**. Choose **Voice → Arm wake phrase**,
say “Hey cursor”, wait for Listening and say “Open Chrome”. Try speech
with the switches off first. Both permissions reset when you pick a
window, edit the PID, change modes or restart.

| Windows catalog | Scope |
| --- | --- |
| Chrome, Edge, VS Code, KiCad PCB Editor, KiCad Schematic Editor | Start or switch, then navigate to supported tools |
| Word, Excel, PowerPoint | Start or switch, try [ribbon navigation](#open-an-office-ribbon-menu) in a document window |
| VLC | Start or switch, then [open a Tools dialog](#open-a-vlc-tool) |
| Audacity | Start or switch, then [open a Preferences page](#open-audacity-preferences) |
| OneNote, File Explorer | Start or switch only |
| Paint, Notepad | Start or switch only, Microsoft Store x64 preview |

Try “Open Paint”, “Open Notepad” or “Open Paint and Notepad”. Leave
the PID blank. Windows may restore previous tabs in either app. These
commands never specify a document or type into the window. The preview
requires the Microsoft Store packages on the system drive under Program
Files. An older desktop version or an app execution alias cannot substitute.
Package discovery and speech have isolated checks. Live Store activation
and foreground handoff still need validation in a disposable Windows VM.

Use a trusted installation. The catalog matches specific Windows
installation paths, publishers, products and window classes. It targets
Office16 desktop apps, KiCad 10.0, VLC 3, Audacity 3 and English Windows.
File identity checks and private desktop navigation tests do not establish
that every program will launch or accept foreground control on your desktop.
Other versions, languages, custom locations or updated publishers may
fail the checks.

Programs may restore tabs or documents, load plug-ins or use the network.
No document, URL or user-supplied command-line option is passed. The
agent will not dismiss a setup prompt. Startup costs one batch step.
If an app redirects to a background process, takes over 15 seconds to
show its window or receives new input, check the app before retrying.
Stop cancels the next action and leaves a started program running.

**Windows 0.233.0.** If the authorized process has a foreground splash
or a matching window near the 15-second deadline, the assistant can wait
up to 30 seconds total for a stable window. It never repeats the launch.
If another program in a sequence finishes starting while the assistant
works on an earlier step, it can use that newly available window. It
checks the original installation, process, window and thread again before
continuing. Multiple matching windows, a changed identity or new physical
input stop the handoff.

In the Windows development build, Stop also interrupts waits for a browser
or editor menu, a browser Task Manager reading or the Preferences dialog.
If a Windows accessibility call stalls, Open Computer Use can end its own
navigation helper. Check the current window before trying again. The app
can still finish an action it already received.

## Open Audacity preferences

In **Ask**, leave the PID blank. With a single English Audacity window
open, try “Where can I reduce audio latency in Audacity?” Choose **Open**.
The cursor opens **Edit → Preferences** and selects **Audio Settings**.
Leave it open for your next request. “Open preferences in Audacity”
alone keeps the current page selected.

In Windows 0.166.0, ask **What is my buffer length
in Audacity?** or choose **App guide > Tools > Audacity > Audio timing**.
The assistant reads the buffer length in milliseconds and the project
and default sample rates. Replay reads the current values again. This is
a configured buffer length, not a measurement of round-trip latency.
The reader requires the English Audio Settings layout, standard whole-Hz
rate selections and a positive whole-millisecond buffer length. Custom
rates and other layouts can leave the dialog open without a result.

| Request | Page |
| --- | --- |
| Where can I choose my headphones in Audacity? | Audio Settings |
| Where can I change the sample rate in Audacity? | Audio Settings |
| Open MIDI devices in Audacity | MIDI Devices |
| Open recording settings in Audacity | Recording |
| Where can I change keyboard shortcuts in Audacity? | Shortcuts |

Other supported pages are Playback, Quality, Interface, Tracks,
Import / Export, Directories, Effects, Modules and Application.
For hands-free use enable opening on Enter or voice for this session,
arm the wake phrase and try “Where can I adjust the buffer size in
Audacity” after Listening appears. These requests work without a model.
With local AI enabled, try “In Audacity, show me where to route the sound
to my headphones”. **Replay** checks the selected page again without inference.

The cursor leaves changes to you. It never starts recording, changes
devices or applies preferences. A dialog ends a sequence. This path
targets standard signed installations and was tested with Audacity 3.7.6.
If another dialog is open, a nested page is selected or a label is
obscured, close the dialog or select a supported page and retry.

## Open a VLC tool

In **Ask**, try one of these requests with one English VLC 3 player open
and no dialogs showing. Choose **Open** or turn on automatic navigation
for this session. For voice, try “Where are preferences in V L C?”

| Typed request | Verified destination |
| --- | --- |
| Where can I fix subtitle delay in VLC? | Adjustments and Effects → Synchronization |
| Open audio effects in VLC | Adjustments and Effects → Audio Effects |
| Show me which codec this video uses in VLC | Current Media Information → Codec |
| Open media info in VLC | Current Media Information → General |
| Open preferences in VLC | Simple Preferences |
| Open toolbar editor in VLC | Toolbars Editor → Main Toolbar |

The cursor points at **Tools** and invokes the matching menu command
through Windows accessibility. These requests work without a model. The
agent leaves the dialog open for you. It does not change playback,
read media tags or save settings. A different language, customized menu,
advanced preferences layout or floating window can prevent verification.

Windows 0.178.0 also opens individual effects pages. Try
**Where can I find the equalizer in VLC?** or **Open video geometry in VLC**.
With automatic navigation enabled, the assistant selects and verifies both
the effects group and the page. Otherwise, review the path and choose **Open**.

| Group | Pages |
| --- | --- |
| Audio Effects | Equalizer, Compressor, Spatializer, Stereo Widener, Advanced |
| Video Effects | Essential, Crop, Colors, Geometry, Overlay, Advanced |

Specify **Advanced Audio Effects** or **Advanced Video Effects** to distinguish
the two Advanced pages. The assistant can reuse the same Adjustments and Effects
dialog and leaves a matching page selected. Close it before requesting unrelated
tools. Interruption can leave the dialog on the last page reached. No effect
is enabled and no slider is moved.

## Use several apps in one request

Start in **Ask** with no window selected. Type a request and check the
order shown in the preview. Try these examples.

| Request | Result |
| --- | --- |
| Open Chrome and VS Code | Start or switch to each program in order |
| Open Chrome then open Downloads then start VS Code then open Search then Problems | Open a browser page, then open two editor views |
| Open Explorer in VS Code then open Task Manager in Chrome | Use both running programs and finish at the browser task list |
| Open Downloads in Chrome then where can I change the keys for commands in VS Code? | With local AI enabled, choose an editor view before the first action |

**Cursor progress in Windows 0.153.0**

After the initial checks, a small badge beside the cursor shows the
current app and step number. **Sequence verified** means all steps were
confirmed. **Check the result** means Windows may have accepted an action
that the assistant could not verify. **Sequence stopped** means the
request ended early. Check **Ask** for details before retrying.

The badge accepts no clicks and displays no file names or request text.
Moving the mouse or pressing a key dismisses it on the next input check,
so the stop message may only be visible in **Ask**. Very short steps can
finish before the badge appears. The display does not control cancellation.
The same setting also shows **Thinking** during local AI requests.
In Windows 0.166.0, enabling local AI starts the passive renderer in the background in both source and
packaged builds. This does not load a model. A request can show the bubble
after 120 ms if the renderer is ready. Short replies skip it, and starting
the renderer can take longer on the first request.
The indicator expires after 10 seconds
even if the model is still busy. Moving the mouse, typing or switching focus
hides it. **Instant** keeps the dots, progress ring and listening meter still.
The microphone indicator has its own switch in Voice.

In Windows 0.166.0, **Show task progress by the cursor**
also covers [voice review prompts](voice-review.png). After listening,
a small bubble can point you back to Ask for review, an unclear command,
or a missing app. Select **Open with AI** or **Reuse views** in the panel
when prompted. The bubble never displays the transcript or accepts
clicks. It disappears after 3.5 seconds or sooner if you move the mouse,
press a key or switch windows. Dismissing it does not approve a request.

Disable **Show task progress by the cursor** (formerly **Show multi-app progress by the cursor**) in **Settings → Cursor &
overlays**, save and restart to hide it.

In 0.153.0, finish a request with a [folder or file
selection](#find-a-file-in-explorer). Try “Open Chrome then open Downloads
then open my Downloads folder”. The first Downloads is Chrome history.
The second is your Windows folder. To select a file instead, replace the
last step with “select the newest PDF in Downloads”.

Windows 0.166.0 also accepts a named workflow before
Explorer. Try saying "Open Chrome to investigate missing downloads then
find newest PDF in Downloads". Chrome visits its history and download
settings. Explorer selects the newest eligible PDF in the Windows
Downloads folder, which may differ from Chrome's configured location.
This checks file metadata without reading the PDF or matching it to a
browser history entry.

With VS Code and Chrome already running, you can type "Open VS Code
to prepare for code review then open
Chrome to check where downloads go then select BoardRev.pdf in Documents".
This uses all eight default actions, leaving no budget to start either
app. Use the exact filename of a trusted local file. The preview lists the
views and folder, and omits the filename. Separate dialogs and tab
measurements must end their own request.

Use up to three supported app groups with fixed commands before Explorer.
Review the preview and choose **Open apps**. Hands-free execution also
requires **Start apps if needed**. If the file is missing or ambiguous,
the sequence stops before the first app opens. If the match changes later,
the app stops before selection and leaves the earlier windows in place.
These fixed sequences use no model and cannot be saved or replayed.

For unfamiliar wording, enable local AI and name each app with an
explicit launch verb. Try "Open Chrome to see where my downloaded
items land then start VS Code to inspect files with pending Git edits
then select BoardRev.pdf in Documents". Review the possible views and
choose **Run plan**. This requires a manual click even with automatic
navigation enabled. The model receives only the app descriptions and
permitted views. The final file clause stays outside the model request.
The app checks the selected routes, budget and file before starting any
program. It does not save this plan for replay.

After the entire request succeeds, Ask can reuse the verified app views
during this session. Keep the launch wording and change the filename,
then choose **Run plan** with local AI off. Ask checks the new file
before navigating and again before the Explorer handoff. The view cache
contains only digests of the app clauses and catalog IDs. It never stores
the file clause. **Forget plan** clears the matching choices. A failed
handoff also discards reused choices.

**Open apps** permits startup for the apps you explicitly ask to start
or open. **Run tools** uses running programs. To allow a tool request
to start a missing program, enable **Start apps if needed**. The preview
marks each program as **Open** or **Use running**. Starting an app may
load plug-ins, restore files and tabs or use the network.

For speech, try “Open Chrome and Visual Studio Code”. The English
recognizer supports pairs of catalog app names. Use the full name
“Visual Studio Code” if the abbreviation is unclear. For sequences
involving menus, type the full request. Enter and speech require
automatic opening to run tools and both switches to start apps.

**Finish in an earlier window.** In Ask, say “Open Chrome and Visual
Studio Code then switch back to Chrome”. For a sequence that also opens
specific views, type “Open Downloads in Chrome then open Search in VS Code
then switch back to Chrome”. This final step costs one action and brings
the original Chrome window forward. It leaves the selected tabs alone.
If the window closed or changed identity, the sequence stops. Replay and
saved routines remember the return instruction and check the windows
again on each run.

**Open a tool on return (Windows 0.166.0).** Say "Open
Chrome and Visual Studio Code then switch back to Chrome and open
Downloads". Or type "Open Search in VS Code then open Extensions in
Chrome then switch back to VS Code and open Source Control". Follow
with "Now open the previous view" to reopen Search. The return costs
one focus action plus the selected route. Only a single named Chrome
or Edge page or VS Code sidebar or panel can follow the return. The
assistant checks the original window again and stops if it changed.

Use two to four distinct programs from the catalog. Keep each app's
steps together. Put Task Manager, KiCad, Audacity or VLC dialogs, Office dropdowns,
Quick Open or the command palette last. The default eight-action limit covers the whole
request, including any required startups. Each program must have one
verified installation and at most one matching window.

If a check fails mid-request, the remaining steps stop. Programs and
views already opened stay open. Check them before retrying.

**Review remaining steps (Windows development build).** Try "Open Chrome
then open Downloads then start VS Code then open Search then Problems".
If input interrupts the handoff after Downloads is verified and before
VS Code starts, choose **Review remaining steps**. The panel previews
only the VS Code request. Choose **Open** to run it with fresh window,
permission and input checks. Editing the request clears this option.

Local AI can also plan the original request. For example, try "Open
Chrome and show me where my downloaded items land then start VS Code and
inspect files with pending Git edits". Each inspection belongs to the app
you just named. Choose **Run plan** to let local AI select the views.
For an exact request like "Open Chrome and show the top three tabs by
memory", the assistant can use the built-in route without inference.

If the handoff stops after Chrome,
review the exact VS Code destination the model chose. You can switch off
local AI before running that preview. The assistant rechecks the choices
against the original request and keeps the unfinished plan out of the
verified plan cache.

The panel offers this only at a verified boundary between independent
catalog actions. It skips conditional requests, file selection, returns
to earlier windows and ambiguous dispatches. An explicit panel cancellation
discards the result. No partial request becomes a saved routine.

**Replay apps** puts a verified sequence back into the preview. The app
keeps only fixed app and view names for replay in this session. Replay
checks permissions and windows again and skips inference. A change of
mode, window or PID clears it.

## Open tools for a workspace

In **Ask**, leave the PID blank. Try “Help me review my Git changes
and see which tabs use the most memory in Chrome”. Check the preview
and choose **Run plan**. The cursor opens Source Control in VS Code,
verifies it, then opens Chrome Task Manager. It leaves both windows
open for you. It won’t change files or end browser processes.

| Try typing | What opens |
| --- | --- |
| Help me review my local changes and check for compiler warnings | VS Code Source Control and Problems |
| Help me find my project files and check for build errors | VS Code Explorer and Problems |
| Help me see where Chrome saves downloads and check for compiler errors | Chrome Download settings and VS Code Problems |
| Help me inspect page margins and review modified files | VS Code Source Control first, then the Word Margins menu |
| Help me find the number of vias | KiCad PCB Editor Board Statistics |

Combine up to four short requests. In Ask, you can share one verb across
several views in running apps. Try “Show me my Git changes and compiler
warnings” for VS Code, or “Open Chrome downloads and VS Code problems”
for two apps. Both examples work without model inference. “Help me”
and “Set me up to” also work.
With “and” or commas, the cursor can group views in the same app and
leave a separate window or dropdown until last. Use “then” to insist
on the order. If the order won’t work, separate the requests. Name
Chrome or Edge for browser tasks. For ambiguous tools, name the app.
The normal eight-action budget includes any startups.

For voice, try the opening example or the first two table entries.
Enable **Open tools, tabs, folders or Settings on Enter or voice** and
leave **Start apps if needed** off to run familiar plans in windows
that are already open. For these requests, choose **Run plan** yourself
when startup is enabled.

To name the apps to start, use “Open [app] to [goal]”. Try saying one
of these in Ask with the window picker empty.

- Open Chrome to see where downloads go then open VS Code to review Git changes
- Open VS Code to review my Git changes then open Chrome to check tab memory usage
- Open VS Code to review Git changes and check for compiler warnings

Each goal stays with the last named app, in order. Name a new app
with another “open”, “start” or “launch” clause. Put a separate dialog
or menu last. **Run plan** authorizes launching missing apps you named.
For automatic execution, enable both navigation and startup permissions.
Unfamiliar goals requiring local AI always need a click on **Run plan**.
Starting apps may restore work or use the network. Move the mouse or
press Esc to interrupt. Replay keeps the explicit startup requests.

For other wording, enable **Use local AI for unfamiliar phrases**.
Try “Set me up to see where my downloaded items land in Chrome and
inspect files with pending Git edits”. The preview lists possible
views. Local AI can choose a view for each unfamiliar phrase or decline.
It can pick the wrong view. Use **Replay apps** to see the exact
verified steps or save them as a routine for later.

The Windows preview also accepts inspection requests for a named
Audacity, VLC, Word, Excel, PowerPoint, KiCad PCB Editor or KiCad
Schematic Editor. Use an English interface. The preview lists the tools
the model may choose. Put dialogs and dropdowns last.

| Try typing in Ask | Intended destination |
| --- | --- |
| Help me check playback devices for my headphones in Audacity | Audio Settings in the running editor |
| Open VLC to inspect audio timing for subtitles | Track Synchronization |
| Open Excel to see which rows are visible while scrolling | Freeze Panes menu |
| Open VS Code to inspect files with pending Git edits then open KiCad PCB Editor to check counts of pads | Source Control, then Board Statistics |

For a fixed route without inference, say “Help me review Git changes
and check the number of pads”. With VS Code and KiCad PCB Editor already
open, enable automatic navigation and leave startup off. If the apps
are closed, enable **Start apps if needed** and choose **Run plan**.

These requests navigate to the tools. You choose any new device, timing
or spreadsheet setting yourself. An inferred choice requires **Run plan**.
If a proposed tool falls outside the preview, the entire plan stops
before opening any app.

After a successful AI-assisted **Run plan**, try turning local AI off
and entering “Help me inspect files with pending Git edits then see
where my downloaded items land in Chrome”. **Reusing verified views**
shows the same destinations in the new order. Check that those views are what
you wanted. Choose **Run plan** to check and open them again without
another model call. Enter and voice still preview these inferred plans.
The current startup setting and any explicit launch verbs still apply.

Ask remembers up to 16 individual descriptions as hashes paired with
view identifiers in memory. You can reuse a subset or combine them with
new steps. Only unresolved descriptions go to the local model. Changing
the app, wording or explicit launch scope can require fresh planning.
**Forget plan** clears the remembered descriptions used here, including
matches in other plans, and the matching Replay shortcut. Saved routines
are independent. Failed repeats drop the reused matches. Switching modes,
changing connections or quitting clears the session matches.

### Open several views for one goal

In Windows 0.154.0, use **Ask** with no window
selected. Type or say one of these requests. Preview shows the individual
views in order. Choose **Run plan** to start the named apps if needed.

| Request | Views opened in order |
| --- | --- |
| Open VS Code to prepare for a code review | Source Control → Problems |
| Open VS Code to investigate a failed build | Output → Problems |
| Open VS Code to troubleshoot extensions | Extensions → Output |
| Open Chrome to troubleshoot missing downloads | Downloads → Download settings |
| Open Chrome to investigate high memory usage | Performance → Browser Task Manager |
| Open Edge to investigate high memory usage | System and performance → Browser Task Manager |

These requests open the tools for inspection. They do not analyze the
contents of a log, run a build, end processes or change settings. Some
views share a panel, so the last view can replace the previous one.
In Windows 0.166.0, say "Open favorites in Edge" or
"Open downloads in Edge". The cursor uses the header button in the
English Edge flyout. It checks the browser-owned flyout and verifies
the full page at `edge://favorites/` or `edge://downloads/`. The page
can show saved sites or download history on screen. The command
leaves saved links and files unopened.

Try "Open Edge to investigate download issues". The full Downloads
page and download settings use seven actions, leaving one of the eight
default actions to start Edge if needed. With Edge already running,
try "Open favorites in Edge then downloads" to visit both pages.

In Windows 0.167.0, type **Which Chrome tabs are hogging
RAM?** for a direct comparison. For a multi-app request, enable local AI
and type **Help me review Git changes and inspect which tabs are hogging
CPU in Chrome**. Review the comparison in the preview before clicking
**Run plan**. Repeating the same request can reuse verified destinations
with AI off. The assistant reads the counters again each time.

For a tab memory comparison, ask “Which Chrome tab uses the most
memory?” or “Which tab is using the most RAM in Edge?” Use **Run plan**
with the named browser already open. Ask compares two matching readings
from the English Browser Task Manager. Count visible data rows from one,
including non-tab rows, and use the process ID to check the result if
the table reorders. Only visible rows labeled as tabs enter the comparison.
A shared process can account for more than one tab. The reading does
not establish which page caused a slowdown.

In 0.166.0, a verified comparison at the end of a request
shows the row and memory beside the cursor for up to 4.5 seconds. A tie
shows the first matching row. The badge uses **Show multi-app progress
by the cursor** even for a single browser. The process ID stays in **Ask**.

In Windows 0.166.0, try "Which Chrome tab uses the most CPU?"
or "Which tab is using the most CPU in Edge?" To start the browser
with launch permission, say "Open Chrome to check tab CPU usage".
Keep the Task, CPU and Process ID columns visible in the English
browser Task Manager. The app checks for two matching snapshots and
reports the highest numeric reading among visible tab rows. This is
a momentary reading. A dash counts as unavailable. If no numeric
reading can be verified, the window stays open for inspection.
The assistant never ends a process or closes a tab during this check.

In the Windows 0.202.0 preview, the cursor can show **Reading tab CPU**
or **Reading tab RAM** during the check. A newly opened Task Manager can
show dashes for several seconds. The assistant waits for two matching
readings. Move the mouse or use Stop to cancel. For a faster second
question, leave Task Manager and one browser window open.

### Rank visible browser tabs (Windows source build)

With Chrome or Edge already open, ask **Which three Chrome tabs use the
most memory?** or **Which three Edge tabs use the most CPU?** The Ask
panel shows up to three numeric readings in descending order, including
row numbers and process IDs. The cursor badge shows just the first result.
Ties retain table order. Unavailable CPU readings are counted and skipped.
Two rows can share a process, so avoid adding their memory figures together.

On the Windows development branch, you can also type or say **Open Edge
to show the top three tabs by memory** or **Open VS Code to check Git
changes then open Chrome to rank top three tabs by RAM**. The latter opens
Source Control, then reads visible tabs in Chrome's Task Manager. Choose
**Run plan** after reviewing the apps. Hands-free launch needs both
automatic navigation and **Start apps if needed**.

If the final check verified the Task Manager window, you can say **Show
the top three by CPU** within two minutes. Only that window is rechecked.
This follow-up cannot start an app or repeat the earlier editor steps.

Within two minutes of a single metric check, say **Show the top three**.
After a combined check, specify **Show the top three by memory** or
**Show the top three by CPU**. A follow-up requires the same browser
and Task Manager. Replay obtains new readings. No tabs are closed.

### Continue in the same app

In Windows 0.166.0, start in Ask without a picked window.
After a verified app request, type or say **Now open** followed by a tool
name. The previous app determines the destination. For example, try these
with a single running window of each app.

| Start with | Follow up with | Result |
| --- | --- | --- |
| Open Chrome | Now open Extensions | Chrome opens its Extensions page. |
| Open Search in VS Code | Now open Extensions | VS Code shows the Extensions sidebar. |
| Open Extensions in VS Code | Now open Source Control then Output | VS Code visits both views in order. |
| Open Audio settings in Audacity | Now open Playback settings | The same editor switches its Preferences page. |

Use **Preview** to see the app and path. With automatic tool opening enabled,
Enter or voice runs a recognized route. The last successful app stays in
scope for two minutes. The assistant checks the process and window again,
including ownership for a Preferences dialog. It cannot launch another app
or choose a replacement window for a follow-up. If the previous window is
unavailable, a dialog blocks navigation or the command is unfamiliar, name
the app again. The **Now open** command uses built-in routes without a model.

### Return to the previous tool (Windows 0.166.0)

With no window picked in Ask, try **Open Search in VS Code**, then
**Now open Extensions**. Type or say **Now open the previous view**
to reopen Search. Repeat to switch back to Extensions. Use **Preview**
to see the destination first. Spoken navigation requires automatic
navigation to be enabled to run hands-free.

Only the two most recent distinct verified tool IDs in the same window
are used. The assistant reopens the tool directly without using browser
history, restoring document contents or asking a model. Manual switches
are not recorded. Follow up within two minutes. A missing or replaced
window stops the request.

### Describe the next view in the same app

In Windows 0.166.0, start in **Ask** with no picked window.
Try **Open Search in VS Code**, then type or say **Now show me the files changed
with Git**. With **Use local AI for unfamiliar phrases** enabled, select
**Preview** to see the possible views before the model runs. Choose
**Open with AI** to let the local router select a view and navigate to it.
In this example Source Control shows your changes. Opening the view does
not stage or commit them. The model can choose incorrectly or abstain.

Descriptive requests that need inference require the button even when
automatic navigation is enabled. The local router receives the goal words
and supported view descriptions. It does not receive file contents or the
window title. Keep private details out of your request. The same two-minute
limit applies during planning. No app can start through this follow-up.
For a direct spoken command, try **Now show me compiler warnings** in
VS Code. With automatic navigation enabled, this opens Problems without
a model. In Chrome, try **Now show me where downloads go**. Windows
speech recognition uses a fixed list of phrases. Optional Vosk can
draft other short descriptions for review. Check what it heard before
running them.

### Reuse a verified view without running the model

After the example above, you can switch local AI off. Type **Now open
Search** and open that view. Then type or say **Now show me the files changed
with Git then open Output**. Preview shows Source Control followed by
Output. Choose **Reuse views** to open both.

In Windows 0.191.0, enable automatic navigation in Ask
to use Enter or voice for a verified repeat. Try saying **Now show me
the files changed with Git then open Output**. The assistant checks
the previous window and step limit again. It can combine a remembered
description with a supported command like **open Output**. It cannot
start an app or call the model during replay. A new description that
needs inference still requires review. Leave automatic navigation off
to keep the button confirmation.

In Windows 0.171.0, the first request can also name the
app directly. With local AI enabled, try **In VS Code, show me files with
pending edits then show me unresolved compiler warnings**. After both
views are verified, switch off AI and enter **Now show me files with
pending edits then open Output**. Choose **Reuse views**. If you change
the window or wait more than two minutes, name the app again.

In Windows 0.191.0, you can name the same app again.
After the two VS Code views above are verified, enter **In VS Code,
show me unresolved compiler warnings then open Search** and choose
**Reuse views**. The agent checks the same window, opens Problems and
then Search, and verifies the result without starting an app or running
the model. If the button expires, review the request again.

To mix a remembered description with a new one, enable local AI and try
**In VS Code, show me files with pending edits then show me the shortcut
keys for commands**. Choose **Open with AI**. Only the new description
goes to the model. The previous choice is eligible only when the app,
description and candidate menu still match.

The last verified window keeps up to eight choices in memory using
phrase and candidate-list fingerprints. Follow up within two minutes
of the last successful request. Changing windows, a failed navigation
or an expired context prevents reuse. Select **Forget plan** on the
follow-up to clear these choices. When a request mixes remembered and
new descriptions, only the new ones need inference.

### Follow up on browser resource use

In Windows 0.166.0, start with one running
browser and ask **Which Chrome tab uses the most CPU?** or name Edge.
When Ask offers a follow-up, leave that Task Manager open. For two minutes
after the last successful reading, type or say **What about memory?**,
**What about CPU?**, **Check both again** or **Check again**. The last
phrase repeats the previous measurement. Each request reads fresh values.
Use **Run plan**, or enable opening tools on Enter or voice in Ask.

Follow-ups require the previous browser process and Task Manager window.
They never start a browser. If the window changed, name the browser again.
**Replay apps** after a single Task Manager measurement previews the full
question, including the metric. It may use a different window after a new
review. The follow-up window identifiers stay in memory for this session.
For a multi-step plan ending in a tab comparison, **Replay apps** shows
the verified views and the requested metric. Choose **Run plan** to take
a fresh reading. Review any explicit app launches before running it.

In Windows 0.166.0, try **Which Chrome tabs
use the most CPU and memory?** or name Edge. Start in Ask without a
picked window. For hands-free use with a running browser, enable opening
tools on voice and leave **Start apps if needed** off. Otherwise review
the preview and choose **Run plan**. Keep the memory column visible along with Task, CPU
and Process ID. The assistant compares both metrics in one table and
requires two matching snapshots. Each line identifies the highest
visible reading for that metric. A tie shows the first matching row.
A partial CPU result excludes missing readings. Ask shows how many
were unavailable. If either column cannot be verified, the assistant
reports that instead of presenting a partial comparison.

You can leave Task Manager open and ask another direct CPU or memory
question in Windows 0.166.0. Keep one regular browser window
open alongside its Task Manager. Ask verifies both windows and takes a
fresh reading. Multiple browser windows or profiles can make the choice
ambiguous. Moving your mouse or pressing a key during the handoff stops
the request, even if Task Manager has already opened.

Keep the Task, Memory (Memory footprint in Chrome) and Process ID
columns visible. If the readings cannot be verified, Ask leaves the
window open and reports that the comparison was unavailable. The
navigation replay command only reopens views. Ask the question again
for a fresh reading.

For a combined request, try “Open VS Code to prepare for code review
then open Chrome to check tab RAM usage”. Starting both apps and
navigating all three views fits the default eight-action limit. With
both apps running, try “Help me prepare for a code review and find
memory hungry tabs in Chrome”. The preview maps an unqualified code
review to VS Code. Name the browser explicitly.

The four-view limit applies after expansion. The planner rejects an
unsupported clause, repeated view or over-budget plan before opening
any apps. Familiar goals work without a model. When a plan also needs
local AI, only unfamiliar goals go to the model and you must choose
**Run plan**. A verified plan can be replayed without inference.

### Repeat a workspace plan by voice

Use **Run my plan** to repeat a verified sequence without another model call. Complete
a **Run plan** request and check that its verified views match your goal.
Keep the original request in Ask and turn on automatic navigation. For a
“Help me” or “Set me up to” plan, leave **Start apps if needed** off.
For a plan that explicitly names apps to start, enable it.

Choose **Enable “Run my plan” for this session**. The panel shows the
fixed destinations in order. Enabling the shortcut does not open anything.
Say “Run my plan” through Voice, or type it and press Enter. The cursor
checks the apps and destinations again with local AI off. If you change
the wording or order of an inferred request, review that new plan as usual.

Only one plan can be enabled. To revoke it, choose **Disable “Run my plan”**.
Changing the startup or navigation permission, switching modes or targets,
forgetting a plan, completing a different workspace plan, an interrupted
repeat or closing the panel also disables it. Saved routines are separate.

## Save and run a routine

1. Open **Ask** in the installed Windows app. Leave the PID blank.
   With Chrome and VS Code running, try “Open Downloads in Chrome then
   open Search in VS Code then open Problems”. Select **Run tools**.
2. After the app verifies both windows and all three destinations,
   choose **Routines** next to **Connect**. Review the steps, enter
   “Morning setup” and select **Save routine**. Saving runs nothing.
3. Later, even after restarting, select the routine and choose **Preview
   in Ask**. You can also type “Run routine Morning setup” and choose
   **Preview**. Check the app names, destinations and startup warning,
   then choose **Run routine**.

For hands-free use, select the saved routine, review all its steps and
enable **Allow voice and Enter this session**. Close the dialog and
enable **Open tools, tabs, folders or Settings on Enter or voice**. If the routine explicitly opens an app or a tool needs to start
a closed app, also enable **Start apps if needed**. Use **Voice → Arm
wake phrase**, say “Hey cursor”, wait for Listening and say “Run routine
Morning setup”. Typing the same command and pressing Enter works too.
The per-routine permission clears on restart, a mode change or a PID edit.
Keep voice off if someone else might issue a command.

To check capacity before starting, type **If free RAM exceeds 8 GB, run
routine Morning setup**. For speech, say “If free RAM exceeds eight
gigabytes run routine Morning setup”. Typed requests also accept free
VRAM or free disk space (the Windows drive), whole numbers from 1 to
9999 and GB or GiB. GB means a billion bytes. GiB means 1,073,741,824 bytes.
The panel checks once when you run it. Equal, lower or unavailable
readings skip the whole routine. **Replay apps** keeps the condition and
checks again when you run the preview. This condition applies to this
request only. The saved routine itself can still run without it. Leave
automatic opening off to review speech recognition before execution.

To choose between two saved routines, type **If free RAM exceeds 8 GB,
run routine Morning setup, otherwise run routine Sound setup**. Say
**If free RAM exceeds eight gigabytes run Morning setup otherwise Sound setup**.
Review both paths before choosing **Run routine**. Automatic execution
requires both routines to be enabled and permission to start apps if either
path needs it. At or below 8 GB the second routine runs. A missing reading,
an interruption or a failed step never triggers the alternative. **Replay apps**
checks capacity again. There is no background monitoring.

Routines support one to four distinct named apps. Only a complete set of
verified catalog destinations can be saved. A routine cannot replay
typed content, websites, searches, picked windows, puzzles or preference
changes. Replay checks current permissions, app identity, the action limit
and visible results again. Move the mouse or press Esc to stop. Earlier
steps can leave apps and views open.

Use a public name of one to four English words with up to 32 letters and
spaces. Choose distinct names that sound different. Up to 12 can be
active. **Archive** removes one from the active list and frees its name.
Names and steps stay in plain text in the local profile under
`data/routines`, including archived entries. The history holds up to
1,024 saves and archives. Uninstall keeps the profile.

## Describe what you need

In **Ask**, leave the PID blank and use one visible window per program.
You can also pick a window for a single-app request. The examples below
work with local AI off. You can type or speak common descriptions.

| Try typing | Expected destination |
| --- | --- |
| Show me which tabs are using the most memory in Chrome | Browser Task Manager |
| In VS Code, show me files with unstaged changes then show me compiler warnings | Source Control, then Problems |
| Show me where downloads go in Chrome then show me compiler warnings in VS Code | Chrome Downloads settings, then VS Code Problems |
| Show me where downloads go in Chrome then show me local changes in VS Code | Chrome Downloads settings, then VS Code Source Control |
| Show me where to keep the first row visible in Excel | Freeze Panes menu, with no item selected |
| Where can I make text larger in Edge? | Appearance settings |
| In VS Code, help me find project files then show me the build errors | Explorer, then Problems |
| Show me how to adjust the slide aspect ratio in PowerPoint | Slide Size menu |
| Show me the number of vias in KiCad PCB Editor | Board Statistics |

**Preview** shows the resolved views. Choose the Open button for one
app or **Run tools** for several. **Start apps
if needed** lets the cursor launch a missing app. For voice, also enable
**Open tools, tabs, folders or Settings on Enter or voice**.
Use **Voice → Arm wake phrase**, say “Hey cursor”, wait for Listening
and speak the first example or either two-app request. The Windows recognizer accepts
a limited set of English phrases. Type other descriptions.

Use up to four steps separated by “then”. Name the app at the start
or end of its first step. The other steps in that group use the same
app. All steps, including startups, share the normal action limit.
The cursor opens supported views and verifies them. It cannot infer
permission to change a preference, choose a menu item, type into an
editor or end a process. Existing Office compatibility limits apply.

For other wording, enable **Use local AI for unfamiliar phrases** and
choose **Open with AI** or **Run tools**. Try “Where can I change the
keys for commands in VS Code?”. **Prepare AI** can load a local Ollama
model before you ask. In a mixed request only unresolved descriptions
and their possible views go to the model. Leave
out personal details. It can decline or select the wrong view. If a
step is unclear, try the exact name of the view. **Replay apps** brings
back a completed named request using the verified view names.

## Name a running app

### Switch to a running desktop app (Windows 0.233.0)

Leave the PID blank in **Ask**. Choose **Apps → Switch to** and select
a program to preview it. Choose **Switch app** to bring its window forward.
You can also type “Switch to FL Studio”, “Switch to Photoshop” or
“Bring Fusion 360 to the front”. Try saying “Switch to Chrome”.
Automatic opening lets Enter or voice switch immediately. You can keep
**Start apps if needed** off. Switching never starts the program.

The picker lists 70 names from the offline guide, including Steam,
LTspice and Adobe apps. This list doesn't scan your installed software.
Windows must expose one matching, enabled main window on this desktop
under your account. Matching uses the executable name and installation
folder. Portable installations, elevated windows and some Store apps or
helper windows may not match. Multiple matching windows stop the switch.
The assistant checks the foreground window after switching. It doesn't
type, open files or connect to that window for further control.

If the window is minimized, the assistant requests one restore and
checks that the same window is ready. Interruption can leave it restored.
With several windows open, type **Switch to Chrome window titled Project
Atlas**. Use a unique sequence of whole words from the title. This checks
the window caption, which generally reflects the active tab in a browser.
Use **Switch to my Project Atlas tab in Chrome** for a background tab.
Only the typed window-title request reads captions for app switching.
Caption matching runs locally without a model.

### Switch and open tools in the same window (Windows 0.234.0)

Type **Switch to Chrome window titled Project Atlas then open Downloads**
to target one of several windows. With just one VS Code window, try
**Switch to VS Code then open Explorer then open Source Control**.
Preview checks the entire command. Running it uses the same action budget
for restoring, focusing and opening tools. It never starts a missing app.
The title is checked again before the first tool opens. Further steps
follow the same window even if opening the tool changes its title.

Windows 0.235.0 accepts spoken requests for the first five tool suggestions in each
of Chrome, Edge, Visual Studio Code, Word, Excel, PowerPoint and the two
KiCad editors. In Ask with no window picked, try **Switch to Chrome then
open Extensions** or **Switch to Visual Studio Code then open Problems**.
With automatic navigation off, review the draft and choose **Switch and
open**. Use typing for titles or multiple tools. A spoken switch needs
one matching running window.

In Windows 0.235.0, type **Open Downloads in Edge or Chrome then
open Search in VS Code** in Ask with no window picked. The assistant checks
the whole request before activating a window. If Edge is missing it tries
Chrome. Both choices must support the same tools. No apps are started.
Ambiguous matches, interruptions and failures after activation stop the
request. The assistant checks availability again on the next request.

You can also let the assistant find the app. With Chrome and VS Code
running, type **Open Extensions in my browser then open Problems**. Ask
matches each tool to supported apps and checks their running windows before
moving the cursor. **Open Extensions in a running app** can match both
Chrome and VS Code, so Ask pauses for an app name. For a ribbon tab, try
**Open Insert tab in my Office app** with just one of Word, Excel or
PowerPoint open. These typed requests support up to four tool clauses,
use no model and never launch missing apps.

In Windows 0.236.0, try **Open Extensions in a running app then open
Search** with Chrome and VS Code running. When Ask shows **Which app?**,
choose **Chrome**. Ask rechecks the windows, opens Chrome Extensions and
continues to Search in VS Code. Changing the request clears the choices.
If a selected window closes, run the request again to refresh the list.

With **Local AI** enabled in Windows 0.236.0, you can describe a
tool instead of naming it. With Chrome and VS Code open, type **Where can
I change the folder for downloads in a running app then show me files
with pending Git edits?** The assistant opens Chrome’s download settings
and VS Code’s Source Control view. It leaves settings and files unchanged.

Ask compares descriptions against supported tools in running apps. It
sends the descriptive clauses and candidate tool descriptions to the
local model together, without window titles or document contents. Exact
steps skip inference. If two apps offer the same tool, choose one in Ask.
If the model cannot resolve every clause, navigation stops before the
first move. When a VS Code sidebar or panel is behind the built-in
Keyboard Shortcuts or Settings dialog, the assistant can move the dialog
into an editor tab and continue. This needs one extra action and a visible
destination tab. Other dialogs can still block a later step.

Chrome menu actions look up live accessibility
controls by name and role. Reordering items within a menu usually works.
For Task Manager and Manage extensions in Chrome and Edge, and Find in
Chrome, the assistant also checks the main menu for the command before
expanding its usual submenu. It rechecks the matching control before
invoking it and verifies the result. History and Bookmarks keep separate
rules because saved page titles can look like commands.

Chrome can also recognize renamed Downloads, Find and Task Manager entries
when the native menu label still ends in Ctrl+J, Ctrl+F or Shift+Esc,
respectively. The assistant checks the shortcut in the accessibility tree
and invokes the matching menu item. It sends no keystrokes. If multiple
visible commands match, it stops and can leave the menu open. Edge keeps
using its regular labels. Missing shortcuts on renamed items, different
submenus and changes to the destination itself can still break a route.

On a Windows source checkout, run the isolated menu cases with
`python -B -m benchmarks.editor_navigation_lab switch/chrome-stale switch/chrome-renamed switch/chrome-duplicate`.
These use two disposable Chrome windows. The test helper simulates an
obsolete route, a renamed Downloads item and a duplicate shortcut.
The browser controls, invocation and final page checks are real.

### Open tools by app name

Windows starts in **Ask**. Leave the PID blank and name a running Chrome,
Edge, Word, Excel, PowerPoint, VS Code, Audacity, VLC, KiCad PCB Editor or KiCad Schematic Editor window. These
commands open tools inside an app. Startup is optional as described above.

1. Type “Open privacy settings in Edge” or “Open Search then Problems in
   VS Code”. **Preview** shows the route without looking for any window.
2. Choose **Open in Edge** or **Open in VS Code** for this request.
   To run matching commands as soon as you press Enter or finish speaking,
   enable **Open tools, tabs, folders or Settings on Enter or voice**.
   This starts off.
3. For speech, choose **Voice → Arm wake phrase**, say “Hey cursor”, wait
   for Listening, then say “Where is the task manager in Chrome?” or
   “Open command palette in VS Code”. Each microphone session takes one
   request. Try recognition with the automatic option off first.

To visit another app in the same request, add “then” and name its tool
and program.
The optional local AI setting allows typed questions such as “Where can
I change the keys for commands in VS Code?”. The app name has to be
explicit even with AI enabled. For KiCad tools shared by both editors,
name the editor, for example “Open preferences in KiCad PCB Editor”.

The Windows installer build can show a brief click-through confirmation
on the verified foreground window. In Windows 0.166.0, a mint
checkmark appears beside the result. The caption stays still as the
pointer lands. Once fully drawn, it stays readable for 2.2 to 4.6 seconds
depending on text length. Instant mode skips animation and keeps the same
reading time. Input, focus changes or moving the window dismiss it early. The panel retains the result. An action already delivered can
finish after you interrupt. Check the current window before retrying.

For individual Chrome or Edge tool requests, you can leave the browser's
Task Manager open. Asking for it again brings that window forward. Asking
for Extensions or Settings targets the browser instead. This requires one
normal browser and one native Task Manager on the same UI thread. The
cursor checks both windows using Windows UI Automation. Two browser
windows still need manual selection.

Restore minimized windows and use normal, non-elevated installations.
If more than one window matches or Windows denies focus, use **Pick
window**. A matching draft stays in the field for manual review.
Picking a window, editing the PID, changing mode or restarting clears
automatic permission. To return to named requests, choose **Practice**
then **Ask**. Puzzle edits and other tasks keep their own approvals.

## Open an Office ribbon menu

This is a Windows preview tested with a disposable ribbon fixture.
Compatibility with the installed Office apps still needs verification.
Use a trusted document window with an expanded English ribbon. A start
screen, collapsed group or custom ribbon can prevent verification.

In **Ask**, try “Where are the margins in Word?”, “Open conditional
formatting in Excel” or “Open slide size in PowerPoint”. Choose **Open**
once or enable **Open tools, tabs, folders or Settings on Enter or voice** for this
session. With **Pick window**, say “Open margins” or “Open Insert tab”.
Typing “Open Review then Layout then Margins” in a picked Word window
selects two tabs and leaves the dropdown open.

| App | Tabs | Dropdowns |
| --- | --- | --- |
| Word | Home, Insert, Draw, Design, Layout, References, Mailings, Review, View | Margins, Orientation, Size, Columns, Shapes, Page Number, Table of Contents, Bullets, Numbering |
| Excel | Home, Insert, Draw, Page Layout, Formulas, Data, Review, View | Conditional Formatting, Format as Table, Cell Styles, Freeze Panes, Shapes |
| PowerPoint | Home, Insert, Draw, Design, Transitions, Animations, Slide Show, Review, View | Layout, Arrange, Slide Size, Shapes |

For a submenu, ask for the destination directly. Allow four steps in the
action budget for a single nested route.

| Request | Expanded path | Other choices under the same menu |
| --- | --- | --- |
| Open Highlight Cells Rules in Excel | Home → Styles → Conditional Formatting → Highlight Cells Rules | Data Bars, Color Scales, Icon Sets |
| Open Page Number Top of Page in Word | Insert → Header & Footer → Page Number → Top of Page | Page Number Bottom of Page, Page Number Page Margins, Page Number Current Position |
| Open Align in PowerPoint | Home → Drawing → Arrange → Align | Rotate |

If Office presents the submenu in a detached popup outside the parent’s
accessibility tree, the cursor stops at the parent. These paths are
experimental and depend on the English ribbon layout.

The cursor checks the selected tab and expanded menu. It leaves the
choice to you. Even “Open freeze panes” only opens that menu. No option
is applied. Stop cancels the next action and leaves the current tab or
menu in place. Press Escape to dismiss an open dropdown.

## Open editor tools

1. In **Ask → Pick window**, select a trusted VS Code, Audacity or standalone KiCad
   editor window. A typed process ID grants no menu access.
2. Type a request. **Preview** leaves the editor unchanged. **Open** navigates
   immediately. For repeated requests enable automatic editor navigation.
   This switch starts off and resets when the target changes.
3. For voice, choose **Voice → Arm wake phrase**. Say “Hey cursor”, wait for
   Listening, then say “Open command palette” in VS Code, “Open board
   statistics” in PCB Editor or “Open electrical rules checker” in Schematic
   Editor. Check what the recognizer heard before enabling automatic actions.

| Picked window | Destinations |
| --- | --- |
| VS Code | Explorer, Search, Source Control, Run and Debug, Extensions, Problems, Output, Command Palette, Quick Open, Settings, Keyboard Shortcuts |
| KiCad PCB Editor | Board Statistics, Board Setup, 3D Viewer, Design Rules Checker, Hotkey List, Preferences, Page Settings |
| KiCad Schematic Editor | Electrical Rules Checker, Simulator, Symbol Fields, Bus Syntax Help, Preferences, Page Settings |
| Audacity | Preferences and [13 top-level pages](#open-audacity-preferences) |

For a sequence in VS Code, type “Open Explorer then Search then Problems”
or “Open Problems then Output then Search”. Combine up to four views.
The five sidebar views, Problems and Output can precede another step.
Put Settings, Keyboard Shortcuts, Quick Open or Command Palette last.
The app checks each selection before continuing. KiCad opens a single
destination.

VS Code can keep its Activity Bar hidden or at the top or bottom.
If a sidebar tab is missing, the cursor can use **View**. If a narrow
window or a compact menu hides **View**, it first opens **More** or
**Application Menu**. Try “Open Keyboard Shortcuts in VS Code” to
follow the nested **File → Preferences** path. You can leave the
window at its current size.

In Windows 0.178.0, **Open Settings in VS Code** and
**Open Keyboard Shortcuts in VS Code** also work with a single tab or
hidden tabs when VS Code opens those pages in the editor. Use one editor
group and the English interface. The assistant checks the built-in page
controls and leaves an already open page in place. A file named Settings
does not count as the Settings page.

In VS Code, ask **Open Font Settings in VS Code** to find the category.
You can also ask for **Formatting Settings**, **Minimap Settings**,
**Cursor Settings**, **Files Settings**, **Text Editor Settings**,
**Workbench Settings** or **Window Settings**. Use the English interface
with the settings contents list visible. A filtered list or hidden category
can stop navigation. The assistant leaves the setting values unchanged.

Since Windows 0.182.0, a question such as **Where can I
change the editor font size in VS Code?** takes the pointer to the exact
control. You can also type **Open Format On Save in VS Code** or **Open
Auto Save Delay in VS Code**. The agent leaves the values alone.

| Settings category | Individual controls |
| --- | --- |
| Font | Editor Font Size, Editor Font Family |
| Formatting | Format On Save, Format On Paste, Format On Type, Format On Save Mode |
| Files | Auto Save, Auto Save Delay |

"Where can I make the code easier to read in VS Code?"
opens Editor Font Size offline. With local AI enabled, a typed description like
"Show me the delay for automatically saving edits" in a picked VS Code window
can also find the field. Repeating a verified request rechecks the control
without another inference. Navigation leaves the value alone.

On the Windows development branch, try **Open Editor Font Size then Auto Save
Delay** or **Open Format On Save then Format On Paste then Format On Type**.
The assistant rechecks the previous field before moving on. A follow-up can
scroll once and select a different visible category if needed. If you change
pages or the previous field disappears, the sequence stops. Compact menus
can need an extra move, so split the request if the action limit is too low.

The route reserves one extra move for scrolling a partially visible
control into view. If the control is absent, entirely offscreen, disabled
or ambiguous, navigation can stop at the category without confirming
the field. An English settings editor with the contents list visible
is required.

Going through **View** for a missing sidebar tab costs one extra
action. Opening the compact menu costs one more. The cursor reserves
the actions for later steps and app launches first. If there is no
room for the extra steps, try a shorter request. It can verify
Problems and Output even when **Additional Views** replaces their
tabs. Asking again leaves an already verified panel open.

Direct requests work offline. With **Use local AI for unfamiliar phrases**
enabled, type “Where can I change the keys for commands in VS Code?”
and choose **Open with AI**. The local model receives your task phrase and a
fixed list of destinations. It can select a view or abstain. It may choose the
wrong one. Do not include private information.

Use English menus and standard installation paths. For VS Code menu
commands use the default custom title bar with a regular or compact menu.
KiCad support targets the standalone 10.0 editors. VS Code menu matching
accepts common remapped shortcuts, including Ctrl+Alt+F9. The View menu
route to Run and Debug requires its default Ctrl+Shift+D label. No
shortcut is pressed. An unsupported shortcut, hidden menu, nonstandard
layout or an existing dialog can prevent
verification. Move the mouse or press Esc to stop. An issued action can
finish and leave a menu or window open. Check the app before retrying.

Opening a tool does not start the debugger, execute a palette command,
apply settings, run a simulation or run a rule check. Use trusted projects
and extensions. An editor can perform its own background activity when you
open a view, including source control queries and network requests.

## Change the VS Code display

Use a trusted, non-elevated VS Code installation with an English menu,
the custom title bar and a visible **View → Appearance** menu. VS Code
can persist or sync these preferences beyond the current window.

1. Choose **Ask → Pick window** and switch to the editor. A typed PID
   or an application name alone cannot authorize a change.
2. Type or say “Hide minimap”, “Show breadcrumbs” or “Hide sticky scroll”.
   Each setting supports both Show and Hide. Keep a text file open for
   Sticky Scroll. Check the preview.
3. Choose **Change VS Code**. Enter and voice only preview these requests,
   even with automatic navigation enabled. No model is required.
4. To restore the last verified setting, choose **Review undo**, check
   the proposed value and choose **Change VS Code** again.

The cursor reads the current checkmark and skips a setting that already
matches. After a change, it reopens the menu to verify the value.
Keep the same window connected for undo. Changing the target, reloading
the workbench or changing the setting outside the app can invalidate undo.
The app stores only the last verified change for this connection.

Allow at least seven actions in the batch limit. Move the mouse or press
Esc to stop. A menu may stay open. A change already submitted to the
editor can still complete. If the result is uncertain, check **View →
Appearance** before retrying.

## Try the Password Game opening

This Windows experiment is limited to the opening of
[The Password Game](https://neal.fun/password-game/). Tests used an offline
form. The live site's current editor and rule labels are unverified. Use
only a fresh game and never enter a real password.

In the short opening a leap year supplies every digit. The solver tries
different capitalizations of a sponsor name so its letters can also supply
element symbols. It counts the elements in the Roman numerals too and
balances the total to 200.
**Solve opening** and **Open & solve** also include an egg and an estimated
moon phase in supported editors. In Windows 0.230.0,
**Play opening** and **Continue opening** include them in the final move
when Rule 9 appears with the expected entry. If the first move reveals
Rules 1 and 2 in stages, the cursor waits up to about two seconds for
Rule 3 without typing the same text again. These prepare for [later game rules](https://dotesports.com/word-games/news/every-password-game-rule-full-list).
They do not advance past the human check. The game may choose a different
moon near a phase boundary. Adding text later can change the sums.

**Open and play in one request**

In **Ask** with the PID empty, type or say “Open and solve the Password
Game in Chrome” or “Open and solve the Password Game in Edge”. Click
**Open & solve** once. Voice and Enter only preview this request, even
if other automatic actions are enabled.

The cursor requests a new private window with a separate browser profile
and visits neal.fun. This contacts an external website. It can see the
public puzzle entry. The cursor checks the page and editor before making
one attempt. If the browser exposes a rich text group, the cursor checks
the result after every character. The cursor updates the count every four
verified characters. The moon and egg each count as one. The counter
tracks characters entered. Move the mouse or press Esc to stop.
A character already sent may appear. Check any partial entry yourself.

In Windows 0.166.0, the assistant keeps checking for
about two seconds if the completed opening reveals rules in stages.
It stops earlier when Rule 10 stabilizes. It never resends the entry
to try to force the game to advance.

Take over at Rule 10 for human verification and the remaining rules.
The assistant releases this window after the turn. Keep it dedicated to
the game and close it when done. No automatic undo is available for this
window. The browser can leave profile files in a unique `OCU-Game-…`
directory under the local Windows Temp folder. The app does not reuse
or automatically remove them.

**Play in an existing tab**

In Windows 0.230.0, you can start directly from the game.
Use a regular Chrome or Edge window with only the game tab open and a
blank, visible editor. With Quick bar enabled, press **Ctrl + left Alt +
Space**, type **Solve the Password Game** and click **Solve opening**.
Enter alone never starts this edit. The website can see the entry.
The shortcut offers no undo. Move the mouse or press Esc to interrupt.
Take over at Rule 10 for human verification.

For a picked window in Ask, follow these steps.

1. Open the game in a regular Chrome or Edge window. Leave its editor blank
   and visible. In **Ask**, use **Pick window** to connect to that browser.
2. For one opening, type or say “Solve the Password Game” and click **Solve
   opening**. For incremental moves, use “Play the Password Game” and
   click **Play opening**. Voice and Enter only preview the request.
3. The cursor marks the editor and writes public puzzle text. The website
   can see that text. Each new move requires visible progress. Move the
   mouse or press Esc to stop. An edit already sent may take effect.
4. At Rule 10, take over in the browser. The app leaves human verification
   and all subsequent rules to you. If the move limit was reached earlier,
   try “Continue puzzle opening” and click **Continue opening**.
   After a stop or move limit, you can also say or type **Finish puzzle opening**
   and click **Finish opening**. This replaces a verified partial entry in one
   edit with the planned opening including the moon and egg. The same tab,
   editor, visible rule and text must still match. An unconfirmed edit cannot
   be resumed. Undo clears the replacement and leaves the editor empty.

For a standard text box, keep the same connection, type “Undo
puzzle opening” and click **Undo opening**. The text must still match.
Clearing the editor cannot undo what the site has seen or reset its progress.
Changing connections or closing the app discards the undo record.

If you see **Editor unavailable**, the browser may expose a rich-text
group. For that layout, use the new-window command or
choose **Solve opening** in an existing window
with one tab. It checks each character as it goes. An interruption can
leave a partial entry. Rich-text groups have no automatic undo or resume.
Other fields, embedded frames, existing text or a different page layout
can also prevent a safe edit. Keep playing manually.

## Solve a Sudoku

Start in **Ask** with the PID empty. If you picked an app earlier,
clear its PID and choose **Connect** to return to named requests.
Choose **Puzzle** for a draft, or type one of these requests.

| Request | What happens after approval |
| --- | --- |
| Open and solve Sudoku in Chrome | Fill and verify the standard practice board |
| Open a new Sudoku in Chrome | Generate a random offline puzzle and leave it for you to play |
| Open and solve a hard Sudoku in Edge | Generate a harder puzzle, solve it and verify the result |
| Open Sudoku in Edge | Open an offline board and remember its window for your next move |
| Check my Sudoku | Check entries against the fixed clues and point to the first mistake |
| Fix Sudoku mistakes | Correct wrong entries and leave blanks empty after a click (0.167.0) |
| Fix and solve Sudoku | Replace incorrect entries and finish the board after a click |
| Sudoku hint | Point to the cell and explain the suggested digit without entering it |
| Next Sudoku move | Fill one cell and show why that digit fits |
| Solve this Sudoku in Chrome | Check the visible puzzle in one running Chrome window and solve it |

In Windows 0.195.0, multi-cell edits show a stationary
progress ring outside the grid. Each step counts a change confirmed by
the browser. Ask reports completion after checking the whole board.
If there is no room for the ring, follow progress in Ask. Single moves
and hints keep their explanations beside the cell.

### Read a printed board from a screenshot

In Windows 0.230.0, leave the window picker empty in Ask.
Type or say **Solve Sudoku from my latest screenshot** and choose
**Solve screenshot**. The app checks the newest eligible local image in
the Windows Screenshots folder by modification time. It requires a PNG
and skips subfolders. If the newest eligible image is unreadable, has an
unsupported format or ties with another image, choose a PNG manually.

For a snip you just copied, ask **Solve Sudoku from the clipboard** and
choose **Solve clipboard**. To run either request immediately, enable
**Solve Sudoku from images or fill boards on Enter or voice** for this
session. Clear clues go straight to a local solution with move replay.
Review any uncertain clues first. Both commands leave the source unchanged
and work without a browser or a language model.

In Windows 0.189.0, press **Win + Shift + S** and select
just the board. In Ask, disconnect any picked window and choose **Convert >
Paste and solve Sudoku**. This requests one clipboard bitmap. It does not
monitor the clipboard, request text, save a screenshot or launch a browser.
The original image remains on your clipboard. Windows and your snipping
tool may have their own screenshot history or automatic saving enabled.

The app displays a grayscale crop and attempts a unique local solution.
Check it against the image. Use **Edit clues** to correct any misread digit.
Question marks and inferred digits require review before solving. If the
clipboard changes or the format is unsupported, copy a fresh snip or use
the PNG workflow below. The paste helper checks the Windows window station and clipboard
version before reading a bitmap, then checks the version again before
copying pixels. Paste accepts uncompressed 24-bit and 32-bit
Windows bitmaps.
The detected board must be 225 to 1800 pixels per side.

**Windows 0.233.0.** Both PNG and clipboard input support 4K screenshots
in landscape or portrait, up to 3840 pixels per side and 8,294,400 pixels
total. The board size and PNG file size limits still apply. The reader can
ignore dividers in neighboring panes when all eight internal lines in each
direction form a single grid. If there are multiple grids, crop to just one.

1. In Ask, disconnect any selected window. Choose **Convert > Sudoku from PNG**.
2. Choose a local PNG with one straight, nearly square board, nine rows
   and columns, and visible dividers. Use 8-bit grayscale or RGB, optionally
   with alpha, without interlacing (up to 8 MiB). The reader runs
   locally on the CPU. Only the detected region appears in the preview.
   If the preview shows the wrong grid, cancel and crop the image first.
3. Compare every clue against the preview. Type digits to correct mistakes,
   use Backspace or 0 for blanks and replace every question mark.
4. In Windows 0.188.0, choose **Solve here** for an in-app solution.
   The solver fills blanks only after verifying a single solution. Use **Start**
   and **Next** to review the reasoning from the first move. **Previous**
   steps back and **Solution** jumps to the end. **Edit clues** returns to
   your corrections. No browser, model or network connection is required.
5. For a browser board, choose **Solve in Chrome** or **Solve in Edge**. The solver checks for
   exactly one solution before opening a new private offline board. To
   restore the clues, choose **Review undo** and confirm on the unchanged board.

On Windows, a highlighted square means two digits looked
similar and only one fit a unique solution across the board. Check these
against the image too. A misread elsewhere can affect the suggestion.
Weak readings, conflicting clues and searches without a unique result
leave uncertain digits marked **?**. Blank cells stay blank during review.

Recognition runs locally on the CPU. The image is never edited. The digits
appear in the browser launch arguments. Only import non-sensitive puzzles.

### Generate a puzzle

For a random board, use “Open a new Sudoku” or “Open a hard Sudoku”.
Add “and solve” after “Open” to have the cursor finish it too. These
requests also work by voice with “in Chrome” or “in Edge”. Preview
describes the request. Generation starts only when you run it.

The generator removes clues only while the board still has exactly
one solution. A new board has 45–51 empty cells. A hard board has 52–58
and reaches a point where neither a single possible digit in a cell nor
a single possible location for a digit is available. This is the app’s
own difficulty test. If generation reaches its limit, no window opens.
Undo restores the exact starting puzzle.

In Windows 0.166.0, try **Sudoku hint** when no obvious
move remains. A **Naked pair** means two cells in a row, column or box
reserve two digits. A **Locked digit** means all possible positions for
one digit in a box lie in a single row or column, or the reverse.
The cursor labels these moves when eliminating candidates leaves a
single digit. Ask shows the reason. For example, r1c9 means row 1,
column 9. The solver can use search when no supported deduction helps.

Windows 0.166.0 also explains **Naked triple** and
**X-Wing** moves. A triple reserves three digits for three cells in one
row, column or box. An X-Wing occurs when two rows have exactly the
same two possible columns for a digit, or vice versa. That digit cannot
go anywhere else in those columns. Ask shows the cells or lines involved
when the pattern forces a move. The solver still checks that the whole
board has exactly one solution before filling it.

In Windows 0.166.0, **Sudoku hint** can show an
**XY-chain**. The cursor visits three to six linked cells and labels
each with its two possible digits. Each link shares a row, column or
box with the next. If the first cell cannot take one of its digits,
the other choice forces the next cell's choice, and so on. When the
last cell must then take the excluded digit, a cell that sees both
ends cannot contain that digit. Ask shows the reasoning and the cursor
finishes on the forced move. The walkthrough leaves all cells unchanged.
**Preview** gives the explanation without moving the pointer.

In Windows 0.166.0, **Solve Sudoku** and **Next Sudoku move**
also check that the fixed clues alone have one solution. An editable digit
you typed cannot resolve an ambiguous puzzle for the agent. When it finds
two solutions, the cursor shows a cell where they differ and two possible
digits. There may be other possibilities. Preview explains the same
difference without moving the pointer. Your entries remain unchanged.

Checks and hints use the fixed clues alone to establish a unique solution.
If a player entry rules out that solution, “Solve Sudoku” stops and
identifies the first conflict. Preview skips the on-screen marker.

In Windows 0.167.0, say or type **Fix Sudoku mistakes** to keep
playing yourself. **Preview** counts incorrect entries. Click **Fix
mistakes** to correct just those digits. Existing correct entries and
empty cells stay as they are. The fixed clues must determine a unique
solution. After an interruption, repeat the same command on the unchanged
board to resume, or choose **Undo Sudoku** to restore the original entries.

To correct mistakes and finish the board, ask “Fix and solve Sudoku”.
Use **Preview** to see how many mistakes and blanks it found.
Click **Fix and solve** to authorize replacing incorrect digits on the
current board, then filling the blanks. Voice and Enter alone cannot
authorize replacements. If the fixed clues have multiple solutions or
the search reaches its limit, the cursor leaves the board alone.

After a stop, ask “Fix and solve Sudoku” again on the unchanged board.
**Undo Sudoku** restores the original entries, including mistakes, for
the last verified operation. A live site can see each edit.

**Preview** checks a supplied puzzle without starting a browser.
**Open and solve** runs the whole task. To try your own public puzzle,
type “Solve Sudoku” followed by 81 digits in row order, optionally
followed by “in Chrome”. Use zero or a dot for blanks. Separate the nine
rows with spaces or slashes if you like. New boards default to Edge.
The app requests a private window. The starting digits appear in the
browser command line and in the local page address.

For hands-free use, enable **Solve Sudoku from images or fill boards on Enter or voice**. Also enable
**Start apps if needed** to allow a new board. Choose **Voice → Arm wake
phrase**, say “Hey cursor”, wait for Listening, then say “Open and solve
Sudoku in Chrome”. These permissions start off and reset on reconnect.
If multiple windows match a named request, pick the intended window.
After a successful open or move, you can say “Solve Sudoku” without a
browser name to continue on the same board.

Move the mouse or press Esc to stop. The current digit may finish.
Say or type **Resume Sudoku** and click **Resume Sudoku**.
This continues the interrupted task only if the window, board and all 81
cells still match. A corrections-only task still leaves blanks empty.
On the unchanged puzzle, **Review undo** includes earlier batches too. Choose **Undo cells** to restore the starting
entries. Each “Next Sudoku move” has its own single-move undo.
You can also type “Undo Sudoku”. Undo always
requires a click and checks the whole grid. Refreshing, editing a cell,
starting another board or changing connections can invalidate undo.

The cursor shows why it chose each square. It first looks for a cell
with a single legal digit. Next it checks for a digit with just one
possible location in a row, column or box. If neither applies, it
uses the verified solution at a cell with the fewest candidates.
The panel keeps the explanation visible after a single move.

The solver runs on the CPU. Outside explicit repair and undo, it
preserves your entries. Conflicting clues, ambiguous puzzles and searches that reach
the work limit leave the sheet unchanged. It checks each digit and the whole
grid between batches. It uses no screenshots, browser extension or Ollama
model. The app never presses a submission button.

The verified practice sheet works in Chrome and Edge on Windows. There is
also an experimental adapter for the [direct Web Sudoku board](https://east.websudoku.com/).
The adapter expects a visible 9×9 grid with ordinary digits. Frames, pencil
marks and layout changes can prevent recognition. The website can see
edits on its own page. Live site editing has not been tested.

## Find a section by topic

In **Ask**, turn on **Use local AI for unfamiliar phrases**. With the page
open in Chrome or Edge, try one of these requests.

- **Find the section about getting my money back on this page in Chrome**
- **Go to the section about how long delivery takes in the Store Help tab in Edge**

Choose **Locate text** or **Find in tab**. If automatic navigation is on,
a typed request can run directly. Review free-form speech before running it.
Moving the mouse or pressing Esc cancels further steps.

The local model receives only your short English topic description. It
suggests up to four likely headings. The assistant may switch to the
named open tab, then checks the actual page through Windows accessibility.
It scrolls at most once and underlines a **Possible match**. A model can
misinterpret the topic. Check the result before relying on it. If the
search misses or several headings match, try the exact heading below.
Undo can restore the tab selection only.

The same request in the same window can reuse the last successful
suggestions for two minutes. The assistant checks the page again every
time. This search never clicks a link, types into a form or initiates
a transaction. Keep personal details out of descriptions.

## Go to a section in Chrome or Edge

In **Ask**, type or say **Go to the installation section on this page in
Chrome**. To use a different open tab, try **Go to the installation
section in the documentation tab in Edge**. If you picked a browser
window, leave off the browser name. Choose **Locate text** or **Find in
tab** to run the request, or use automatic navigation if already enabled.

The assistant looks for one read-only heading with that full name,
ignoring capitalization. It can scroll once, check the heading is in
view and underline it. A matching link or paragraph does not qualify.
If several headings match, the assistant stops. For partial text, use
**Find "installation" on this page in Chrome** instead.

For other titles, type **Jump to the Conference schedule heading in the
Workshop Notes tab in Chrome**. The browser must expose the heading to
Windows accessibility. Use 3–64 English letters, spaces or hyphens,
starting and ending with a letter. Page sections that load only after
scrolling, editable content and embedded documents may be inaccessible.
No local language model or screenshot is needed.

Moving the mouse or pressing Esc stops further actions. If a tab switch
has already happened, **Review undo** can return to the previous tab
when its identity still matches. The scroll position stays changed.

## Switch to an open browser tab

In **Ask**, name a running browser and some words from a title. Try
“Switch to my GitHub tab in Chrome” or “Find the tab titled Project
Atlas in Edge”. With several windows open, use **Pick window** and
try “Switch to the Workshop Notes tab”.

If several titles match in one window, try “Switch to the second Project
tab in Chrome”. Count only the matching titles in tab strip order. You can
use first through fifth or last. “Switch to the next GitHub tab in Edge”
and “Switch to the previous GitHub tab in Edge” start from the current
selection and wrap around at the ends. With one match, both select it.
To include a position word in the title itself, type “Find the tab titled
First Project in Chrome”. Ordered selection requires one
window. It cannot search across profiles or open a missing website.

To let the app find the window, leave the window picker empty and type
“Switch to the GitHub tab across Chrome windows”. Edge works too.
This includes other profiles of that browser. Keep up to four normal
windows open and unminimized. The app stops if a window cannot be
checked or more than one tab matches. Undo restores the previous tab
in the matched window. It does not restore the original foreground window.
The cross-window voice commands support GitHub and YouTube, for example
“Switch to GitHub tab across Chrome windows”.

**Preview** explains the action without reading tabs. Choose **Switch
tab** to run it once. For hands-free use, enable the option to open
tools or switch tabs on Enter or voice. Say “Hey cursor” when armed,
wait for Listening, then say “Switch to YouTube tab in Edge”. The
voice list covers 40 common names, including Gmail, GitHub, Google
Drive, ChatGPT and Spotify. Voice also accepts next, previous and second
for GitHub, YouTube, Google Docs and Gmail. Type other title words.

The helper looks for consecutive whole words. Without an explicit
position, multiple matches stop the switch. It never opens a new page or starts
a browser for this request. Selecting a tab may reveal private content
or resume page activity. Any website can choose a title. Check the
address before entering personal information.

If the tab is missing and the name matches a known site, the panel
offers a separate button with the address. Clicking it requests a new
website visit. A missing tab alone never sends a request.

To request both alternatives at once, try “Switch to my GitHub tab or
open it in Chrome”. Choose **Switch or open**. Use one normal browser
window. The agent selects a unique title match and checks the site
address twice. A misleading title can reveal a different page. If the
address check fails, inspect the page before continuing. **Review undo**
can return to the prior tab after a verified selection.

Only a missing title triggers a new visit to the catalog address. A
site with an unrelated title may therefore open twice. A new visit
cannot be undone. Type a catalog name of at least two characters or
say “Switch to GitHub tab or open it in Chrome”. Voice also supports
YouTube and Edge. Hands-free use requires both tab switching and
website visits. Starting a closed browser needs startup permission too.

Choose **Review undo** and then **Restore tab**, or type “Undo tab
switch in Chrome” and choose **Restore tab**. Undo checks the original
window, tab order, current selection and the two titles. It expires on
reconnection or a failed identity check. Undo always needs a click.

Use a standard window with visible horizontal tabs. Hidden or grouped
tabs, other frame layouts, changing titles and private windows may
prevent verification. Only the Windows helper compares live titles.
They stay out of speech recognition, model prompts and run logs.

## Open a website or search

In **Ask**, try “Open GitHub in Chrome” or “Visit Google Docs in Edge”.
If you've picked the browser window, “Open YouTube” is enough. Check
the destination and choose **Open site**. A click can start a closed
browser for a named request. Use one normal Chrome or Edge window
with visible horizontal tabs.

For voice, enable **Visit known sites or follow docs links on Enter or voice**. With the
wake phrase armed, say “Hey cursor”, wait for Listening and say “Open
GitHub in Chrome”. Enable **Start apps if needed** to allow voice or
Enter to start a closed browser. The website permission starts off
and resets on restart, picking a window, changing PID or leaving Ask.
Try speech in preview first. A mistaken recognition can contact a site.

The 48 names come from the [app guide](app-guide.md). Jira and Confluence
need organization-specific addresses and stay in the guide. Custom URLs
are unsupported. Type a search using Google, Bing, GitHub, Stack Overflow, Wikipedia or
YouTube, for example “Search YouTube for KiCad tutorials in Edge”.
“Search the web for drum loops in Chrome” uses Google. Check the
terms and provider, then click the search button. Enter only previews
a search. Keep sensitive information out of queries.

The browser chooses a profile and can load extensions, restore work,
use signed-in accounts or record history. The address and query can
appear in process arguments. Stop can prevent a pending handoff.
Once sent, a visit cannot be recalled. The cursor checks for one new
selected tab and a matching document address. This does not confirm
page contents, successful sign-in or search quality. A redirect or
profile change may leave the visit unverified. Check the browser before
retrying. The assistant never retries a visit on its own.

### Find a topic and open its tool

In Windows 0.166.0, start in **Ask** with no
window selected. Choose **App guide**, then **Tools**. Type `Chrome downloads`
to filter the offline list. Choose **Preview** to review the request or
**Open** to go directly to Download history. Search words only filter
the list. Open uses the selected entry's built-in command.
Windows Settings opens directly. For other apps, start the app yourself
or allow startup in Ask before opening the guide. Move the mouse or press
Esc to interrupt navigation.

Start in **Ask** with no window picked. Choose **App guide → Docs** to
search 68 chapters across 11 guides. Filter by app or topic, pick Chrome
or Edge, then choose **Preview page**. For a paired action, choose a
button such as **With Run and Debug**. Browsing the list and selecting
a preview stay local. Check the destination in Ask and choose **Find
topic** or **Open both** to proceed.

| Example request | Result |
| --- | --- |
| Find for loops in the Python docs in Edge | Opens the [control flow chapter](https://docs.python.org/3/tutorial/controlflow.html). |
| Find window layouts in the PowerToys docs in Chrome | Opens the [FancyZones guide](https://learn.microsoft.com/en-us/windows/powertoys/fancyzones). |
| Find audio latency in the FL Studio manual in Edge | Opens [Audio Settings](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/envsettings_audio.htm) in the manual. |
| Show me how to debug Python in VS Code with docs in Chrome | Verifies the [Python debugging guide](https://code.visualstudio.com/docs/python/debugging), then shows Run and Debug. |
| Open keyboard shortcuts in VS Code with docs in Edge | Verifies the [shortcut guide](https://code.visualstudio.com/docs/configure/keybindings), then opens the keyboard shortcut editor. |
| Open board statistics in KiCad PCB Editor with docs in Chrome | Verifies the [KiCad 10 PCB Editor manual](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html), then opens Board Statistics. |

Named chapters and their aliases work without an AI model. Enable **Use
local AI for unfamiliar phrases** for requests such as “How do I use
breakpoints for Python in VS Code with docs in Chrome?” The model sees
your topic and relevant catalog entries. It can pick one chapter or
decline. It never sees your browser tabs, project or page text. Only the
named app and the tool associated with the chapter can open. KiCad
requires an exact dialog name and an explicit PCB or schematic editor.
Opening a tool leaves the next action to you. No code runs in the
editor, no design checks start and no settings are changed.

The browser checks both the exact address and words in the document
title. A matching active page is reused. Otherwise, the app requests
one new tab. Redirects, regional versions or renamed pages can interrupt
verification. The editor step requires successful verification of the
guide. A page title and address cannot confirm the accuracy of the
material. **Replay apps** previews the verified chapter and tool using
their fixed names. It checks the apps and page again without calling AI.

With speech armed, wait for Listening after “Hey cursor” and try “Show
me how to debug Python in VS Code with docs in Chrome”. To act immediately
on speech or Enter, enable both the website and tool permissions. Enable
**Start apps if needed** for closed apps. The manual button can start
the requested apps. The browser can contact a site and save history.
Interruption stops pending steps and leaves existing windows open.

### Follow documentation links

In **Ask**, type “Open Python docs then follow Tutorial then follow
Control Flow Tools in Chrome”. Check the route and number of new tabs.
Choose **Open guide**. Each stop opens in a new tab so you can return
to earlier pages. To continue in the selected tab, try “In the Python
docs, follow Control Flow Tools in Chrome” from the tutorial. Choose
**Follow links**. This form needs an existing tab in the named guide.

You can type requests for Python, Git, GitHub, VS Code, Rust, MDN,
PowerShell, PowerToys, KiCad, Photoshop and FL Studio. Use “docs”,
“documentation” or “manual” after the name. Include “in Chrome” or
“in Edge” unless you picked the browser. Name up to three links in
order with “then follow”. Each title phrase must identify one eligible
destination by its accessible link label.

**Windows 0.214.0 preview** · The assistant can bring a matching link
into view, even when it starts below the fold. It stops on guide pages
with more than 512 eligible hyperlink controls. It can scroll once per page and
checks the tab, page address, window title, link identity and visible
position before opening a new tab. The action limit reserves room for
startup if needed and all requested tabs. Each scroll needs one spare
step. If the page uses virtual scrolling, the link may be absent from
Windows accessibility until you scroll to that section yourself.

The site can observe scrolling. Stopping the assistant leaves earlier
tabs and scroll positions in place. Browser accessibility data can lag
behind edits to a link. The assistant opens only the original checked
address in the allowed section. Check the resulting page before relying
on it. A site can redirect your browser after it receives a visit.

The voice vocabulary includes “Open Python docs then follow Tutorial
in Chrome” and “Open Python docs”, “Open VS Code docs”, “Open GitHub
docs”, “Open KiCad docs” and “Open PowerToys docs” with either browser.
The same website and startup permissions apply. Type other routes.

The cursor checks the address in each new tab. A redirect, translated
site, different page layout, missing accessibility data or unsupported
link can stop a route. A matching address does not verify that a page
loaded correctly. The browser may contact other sites, redirect or log
visits. Move the mouse or press Esc to stop pending steps.

### Find a page without naming the links

On Windows, give the cursor a topic and it can choose
up to three documentation links to reach it. In **Ask**, type one of these
requests and press Enter to review it. Click **Find page** once.

| Request | Starting point |
| --- | --- |
| Open Python docs and find Control flow in Chrome | Open the Python documentation in a new tab |
| In the Python docs, find Control flow in Chrome | Use the current tab in the Python documentation |
| On docs.example.org/manual/, find Keyboard shortcuts in Edge | Use a documentation section already open in Edge. Replace the example host and path. |

You can name one or two sections before the search. Try “Open Python
docs then follow Tutorial then find Control flow in Chrome”. On a
supported documentation site you already have open, try “On
docs.example.org/manual/, follow Hardware then find Calibration in Edge”.
Replace the site and labels with ones visible in your guide. The cursor
requires the exact link text for each named section and checks its title
after opening it. A mismatch stops the request. Each named section
uses one of the three links. The search stays within the original guide
address prefix and may follow links outside a section’s subdirectory.

After any named sections, the cursor checks the page title first.
It prefers a matching link label,
then a label containing the topic. If neither matches it can try a
short section name from the request or a related category. For example,
it can look under Customization for Keyboard shortcuts. It verifies the
address and title of each page before continuing. A tie between distinct
destinations stops the search. A title match alone cannot establish
content quality.

**Windows 0.233.0.** In Chrome or Edge, a search for **Keyboard
shortcuts** can now follow a link labeled **Shortcuts** in a verified
**Keyboard** section. It can also start on a page titled **Keyboard**.
The destination title must still confirm the complete topic. For example,
**Shortcuts for the keyboard** qualifies and **Shortcuts for the mouse**
does not. The same rule can match **Audio playback latency** to **Latency
in audio playback**.

These variations apply to short English topic searches. Full matches
take priority over reordered phrases and shortened links. An explicitly
named section in a **follow** command still requires its original label.
If a topic search opens the expected address but the title stays unrelated,
the assistant can return to the original tab once. It leaves the incorrect
article open and checks the source page again before trying a distinct
second choice that was already visible there. It ignores links on the
incorrect article. Returning uses one spare navigation move, and the
second choice counts toward the original three-link limit.

Redirects, ambiguous alternatives, a changed source tab or an exhausted
budget stop recovery. Explicit **follow** steps never substitute a different
link.

**Ask by purpose.** Enable **Use local AI for unfamiliar phrases** to
describe the page you need. You can type or say these requests.

- “Open Python docs then follow Tutorial then find how to use loops in Chrome”
- “Open Python docs and find how to repeat a block of code in Chrome”
- “In the VS Code docs, how do I remap keys in Edge?”
- “In the FL Studio manual, how do I reduce audio latency in Chrome?”

The last two examples start in an already open guide. For a supported
documentation host outside the catalog, type a request such as “On
docs.example.org/manual/, how do I remap keys for commands in Chrome?”
Replace the example host and path with the section you are reading.

Click **Find page** to proceed. The local model receives a normalized
question and a short list of public topic descriptions. It can choose
a topic or decline. It receives no browser addresses, page text or
link labels. Supported questions cover programming concepts, drawing
preferences, appearance, input devices and audio. The cursor looks for
the chosen heading and checks each page using Windows accessibility.
For instance, it can look under Customization and Keyboard for Keyboard
shortcuts. It leaves the settings themselves unchanged.

The app remembers up to 16 verified topic choices in memory for the
current workspace. The same question in the same browser and guide
can reuse that choice. The cursor checks the active page again. Turning
local AI off, clearing hints or disconnecting clears the choices.

These requests require a click even with automatic website visits enabled.
Opening a guide can start the browser. Each hop opens a new tab and
leaves earlier tabs available. The site sees visits and can redirect the
browser. Use a public topic and a site you trust. The matching rules run
locally without sending page text to a model. The same
[scroll limits](#follow-documentation-links) apply to topic searches.

### Follow links on another documentation site

On Windows, start on a public documentation page
you trust in Chrome or Edge. Type the host and optionally the section
you want to stay inside. For example, if the selected tab is already
under `https://docs.example.org/manual/`, type this in **Ask**.

> On docs.example.org/manual/, follow Getting started then follow Keyboard shortcuts in Chrome

Replace the example host and labels with the ones you see. Press Enter
to review the route, then click **Follow links**. This action always
requires a click, including when automatic visits to catalog sites are
enabled. It cannot start a browser or navigate to the starting site.

Supported host patterns are `docs.<project>.org`, `.com`, `.net`, `.io`,
`.dev` and `<project>.readthedocs.io`. Google Docs is excluded. Use a
short ASCII project name and up to six directory levels. Omit the
scheme. The starting page and each eligible link must use HTTPS and
stay inside the specified host and directory. Use the full accessible
link label, including words and numbers, with spaces for punctuation.
Each of up to three steps must identify a single eligible destination.
Query strings, many account and download paths, and links that loop
back to an earlier address are rejected.

The site controls its content and can redirect your browser or see
signed-in visits. A redirect can occur before the cursor checks the
new tab and stops. The cursor leaves earlier tabs open. No model reads
page text and the app keeps the route out of its run log.

### Search and open a result

In **Ask**, type one of these requests. Omit the browser name if you
already picked a window.

| Request | What the cursor looks for |
| --- | --- |
| Search YouTube for board design and open the second video in Chrome | Second distinct visible video title link |
| Open the first Stack Overflow question for Python lists in Edge | First distinct visible question link |
| Open the first GitHub repository for board tools in Chrome | First visible repository whose label matches its owner and name |
| Search GitHub for drawing tools then open the repository containing canvas in Edge | One visible repository with “canvas” in its label |
| Search Stack Overflow for Python lists and open the question about slice notation in Chrome | One visible question whose link label contains the words “slice notation” together |
| Search YouTube for KiCad and open the video containing PCB layout in Edge | One visible video with “PCB layout” in its link label |

Check the query and selection rule. Click **Search and open** once.
This approves both steps. The browser can start, show search results
and open a second tab. Video playback may start. Your browser and the
provider can record the search and visit. Only the search terms go
into the search URL. Title matching runs locally.

Position can be first, second or third, in accessibility tree order.
The cursor counts supported links whose centers are in the visible
page area. This order may differ from visual or sponsored rankings.
For “about”, “titled” or “containing”, use consecutive whole words from
the accessible label. There is no automatic scrolling. If several results
match, the cursor leaves the search page open. A stop between steps
prevents the second request.

This preview recognizes standard YouTube watch links, GitHub repository
roots and Stack Overflow questions. For GitHub, specify “repository” and
check the search preview. The assistant opens the repository page without
downloading or running its code. It skips Shorts, playlists and redirect links. Changed
layouts, sign-in prompts, consent screens or delayed results can stop
the task. These flows were tested against local pages in Chrome and
Edge. Live provider behavior still needs verification.

## Open a browser tool

1. Select **Ask → Pick window** and switch to a trusted, visible Chrome or Edge
   window during the countdown. Use a standard Windows installation and English menus.
   A PID alone does not grant menu access.
2. Back in the panel, enable **Open browser tools or switch tabs by title on Enter or voice** for that
   connection. Ask “Where is the task manager in Chrome?” and press Enter. In Edge,
   ask “Where is the task manager in Edge?” The app follows **More tools**, opens the
   requested window and verifies its native Task Manager view. No process is ended.
3. Try “Open extensions” or “Open browser settings” in either browser, or
   “Open downloads” in Chrome. “Where are my bookmarks in Chrome?” opens
   **Bookmarks and lists → Open bookmarks manager**. Chrome displays the
   saved links, which may be private. The agent checks the internal page
   address without opening a saved link. To choose where files go, ask “Open download
   settings”. For speech, use **Voice → Listen once** and say “Open privacy
   settings”. Speech uses a fixed vocabulary and can be misheard.

In Windows 0.166.0, try "Open history in Edge" with
English Edge. The cursor selects **History** in the browser menu, uses
the header button in Edge's own flyout and verifies `edge://history/all`.
This can expose private browsing activity on screen. The command does
not search, open or delete history entries. If the flyout layout or
address differs, navigation stops without confirming success.

In Windows 0.166.0, try "Open history in
Chrome" with English Chrome. The cursor follows **History > Open history
page** and checks `chrome://history/`. History and recently closed tabs
may become visible on screen. The command does not search, reopen or
delete entries. "Open downloads in Chrome" opens download history instead.
Use **Preview** in **App guide > Tools** to review the route first.

### Continue from an open browser menu

If you interrupt navigation with a menu still on screen, the interrupted
request stays cancelled. Make a fresh request in **Ask** to continue.
For example, if **More tools** is still open, ask for Task Manager.
The assistant checks which submenu is expanded and selects the command
there. If only the main browser menu is open, it can open the remaining
submenu itself. This works with supported English Chrome and Edge menus.

If a different submenu is open, the assistant leaves it alone. Close
that submenu yourself before making another request. Switching focus
can close a browser menu. In that case the new request starts from the
toolbar as usual. Keep the panel focused when using voice.

### Read Chrome switches

In Windows 0.200.0, open **Ask** with one regular Chrome window available.
Choose **App guide → Tools**, search for a setting and select **Read**.
You can also choose **Preview** first. The cursor opens the relevant
settings page, points at the switch and reads its state twice.

| Try in Ask | What opens |
| --- | --- |
| “Is Memory Saver on in Chrome?” | Performance |
| “Check Memory Saver and Energy Saver in Chrome” | Performance, once for both switches |
| “Check Memory Saver and graphics acceleration in Chrome” | Performance, then System |
| “Does Chrome ask where to save downloads?” | Downloads |
| “Is the Home button on in Chrome?” | Appearance |

When you name Chrome without picking a window, you can ask “What about
Energy Saver?” within two minutes. The follow-up must find the same window
and cannot start another one. Saved routines check the current values on
each run. To visit without reading a switch, ask “Open Performance in Chrome”.

The [13 supported settings](../skyfall/chrome_status.py) require an enabled,
visible control in English Chrome. Widen the window if the switch is hidden.
Downloads can display your folder path. A switch reports your preference.
For example, graphics acceleration can be enabled even when Chrome is using
software rendering. The assistant leaves the switches alone and does not
save the readings in the run log.

### Describe what Chrome does

This feature is in the Windows 0.201.0 preview. With a
regular English Chrome window open, enable **Use local AI for unfamiliar
phrases** in **Ask**. Name Chrome in the question, even in a picked window.

| Try typing | What it checks |
| --- | --- |
| “Does Chrome pause unused tabs to free up RAM and use my GPU?” | Memory Saver and Graphics acceleration |
| “Will Chrome keep working after I close the last window?” | Background apps |
| “Does Chrome show a shortcut to my homepage?” | Home button |
| “Will Chrome ask me where to save each download?” | Download prompt |

**Preview** shows candidate settings without calling the model or opening
a page. Choose **Check with AI** to run the check. Automatic navigation
also works when enabled. For voice, try **Does Chrome put unused tabs to
sleep**. From an unpicked window, follow up with **What about Energy Saver?**

One local model request can match two descriptions to supported switches.
If either part is unclear, the assistant asks for a setting name before
opening the browser. The model sees the descriptions and candidate names.
The assistant reads the actual settings through Windows accessibility.
A verified match can be reused during the session. The assistant checks the
live switches every time. Turning local AI off clears the matches.

These answers describe preferences. They cannot tell you which tabs are
currently asleep or whether a particular web page is using the GPU.
For a model-free check, type **Check Memory Saver and graphics acceleration
in Chrome**.

### Act on a Chrome switch

In the Windows 0.201.0 preview, open **Ask** with no window selected.
With Chrome running, try **If Memory Saver is off in Chrome, show the top
three Chrome tabs by memory.** Choose **Run tools**. The assistant checks
the live switch and opens the same browser’s Task Manager only if the
switch is off. It ranks the visible tab rows. Chrome settings stay unchanged.

For a second app, have Chrome and Edge running and try **Check download
prompts in Chrome then if off open download settings in Edge**. Both
windows must pass the initial safety checks. If the switch is on or the
assistant cannot verify it, Edge stays where it is. Replay reads the
switch again. The condition cannot be saved as an unconditional routine.

You can type a condition for any one of the supported switches above.
Use **on**, **off**, **enabled** or **disabled**. Named destinations and
tab measurements work with AI off. For a description like **Check Memory
Saver in Chrome then if off show me files with pending Git edits in VS Code**,
enable local AI and review the request manually. The model can choose a
supported view from the second part of the request. The switch name and
its measured value stay out of that prompt.

### Check Chrome camera and microphone defaults

For just one device, say **Check microphone permissions in Chrome** or
**Check camera permissions in Chrome**. With a Chrome window picked, you
can omit **in Chrome**. The agent opens that device page and checks the
selected default twice. Ask means sites can request access. Block means
the default denies access. Individual sites can have exceptions. This
does not identify active recording or read site names. Use **Open camera
settings** to navigate without requesting a reading.

In Windows 0.178.0, type **Check microphone permissions in
Chrome then if blocked open Audio Devices in Audacity** in Ask without
a window picked. Preview the two steps and choose **Run tools**. Both
apps must be available before navigation starts. Enable **Start apps if
needed** to allow launches. The second app only opens or takes focus
when the Chrome default matches.

In Windows 0.185.0, start Chrome and VS Code and try
**Check popups in Chrome then if blocked open Search in VS Code**.
This works from Ask by text or as a voice draft. You can also check
**JavaScript** or **images** with **if allowed** or **if blocked**.
The agent checks the browser default, leaves site exceptions alone and
skips VS Code if the condition fails. Replay reads the default again.
With both apps running this fits the default eight-action limit. Starting
either app needs an extra action, so open both first at the default limit.

For microphone checks you can substitute camera, location or notification, use **if set to ask**,
or name another supported view such as **open Search in VS Code**.
This checks the Chrome default only. An unreadable default stops the
sequence. **Replay apps** checks the condition again. These conditional
requests cannot be saved as routines.

With **Use local AI for unfamiliar phrases** enabled, try **Check microphone
permissions in Chrome then if blocked show me files with pending Git edits
in VS Code**. Start with both programs running. Choose **Run tools** to
let the local model match the second description to a supported view.
The model makes that choice before Chrome is checked and never receives
the permission reading. The assistant checks Chrome even if the page was
already open. If the default matches and the second view is verified,
**Replay apps** can repeat the conditional request with AI turned off.
A skipped inferred view is never saved for replay.

In Windows 0.170.0, try **Check location permissions in
Chrome** or **Check notification permissions in Chrome** in a regular
English Chrome window. Each command reads one browser default. It does
not request your location or send a notification. The page may display
site names. **Open location settings in Chrome** just opens the page.

In Windows 0.171.0, ask **Check location permissions in
Chrome** in Ask with no window picked. Within two minutes, try **What
about notifications?** You can also ask about **the camera**, **the
microphone** or **location**. The assistant checks the same Chrome window
again. If the window changes or the request expires, use the full command.
Opening a page without checking its default does not enable this shortcut.

You can also include a check in a routine.
With Chrome and VS Code running, type **Check microphone permissions in
Chrome then open Search in VS Code** in Ask. Review the two steps and
choose **Run tools**. The panel keeps the reading alongside the verified
destinations. Save the completed sequence in **Routines** to check again
on each run. The routine stores the device check and the Search view.
Each replay reads the current default. Older routines saved as plain
navigation still only open the page. Save a new check to request a reading.

Windows 0.171.0 can check any two distinct defaults in one request.
Try **Check location and notification permissions in Chrome** or
**Check camera and location permissions in Chrome**. A saved check reads
both defaults again each time. Use **Open** instead of **Check** to visit
the pages without reporting their defaults.

For both devices, keep one regular English Chrome window open. In **Ask**, type or say "Check camera and microphone
permissions in Chrome". Choose **Open** to run the check. Automatic navigation
uses the same session permission as other browser tools. The check reserves
eight actions, including the route back through Site settings. Start Chrome
yourself before asking. A smaller action budget stops the request before
either page opens.

The panel reports **Ask** when sites can request access or **Block** when
the default denies access. Individual site exceptions and Windows privacy
settings can affect actual access. Chrome may show site names on screen.
The assistant does not use the camera or microphone to check permissions.
It reads only the selected default on each page and leaves both unchanged.
If it cannot verify both results, it stops without presenting a partial answer.

### Check Chrome content defaults

On the Windows development branch, try these questions in a running,
regular English-language Chrome window.

- “Is JavaScript enabled in Chrome?”
- “Are images allowed in Chrome?”
- “Are popups blocked in Chrome?”

Type or speak the question. Omit “in Chrome” if you picked the window.
The assistant opens the relevant Settings page, checks the selected
default twice and reports whether Chrome allows or blocks that content.
Pop-ups and redirects share a setting. Chrome may display site names.
The assistant leaves the controls untouched and does not read the
exceptions list. A particular website can have a different rule.

After a successful named Chrome check, try “What about images?” within
two minutes. Saved routines check the current default again on replay.
These checks cover one content type at a time and require a navigation
budget of seven actions. Opening the page alone requests no reading.

### Open one Chrome permission page

In Windows 0.166.0, try "Open JavaScript settings in Chrome",
"Open image settings in Chrome" or "Open pop-ups and redirects in Chrome".
The assistant can scroll the matching link into view once and verify the
destination. You decide whether to change any switches on that page.

You can also ask by voice or text with Chrome selected.

- "Which sites can run JavaScript?"
- "Which sites can show images?"
- "Which sites can show pop-ups?"

Add "in Chrome" when you have no window selected. These questions open
the relevant page directly. Chrome shows the exceptions and the agent
leaves the list unread.

Try “Open site settings in Chrome” or
“Where can I manage camera permissions in Chrome?” You can substitute
microphone, location or notification for camera. The app verifies the
internal Settings address and page heading before following each permission
link. It stops if the requested link remains hidden or is ambiguous. Chrome may
show previously visited sites on these pages. No permission, device
selection or per-site exception is changed.

For a connected Chrome window, ask “Which sites can use my camera?”,
“Which sites can use my microphone?”, “Which sites can see my location?”
or “Which sites can send me notifications?”. Without a selected window,
add “in Chrome”. These voice and text requests open the matching page
without inference. Review the list in Chrome. The cursor does not read
out the sites or inspect your devices.

For other typed descriptions, enable **Use local AI for unfamiliar
phrases**. Try “Show me website requests for geolocation” in a picked
Chrome window. Only a matching permission page can be proposed. A
conflicting request such as one asking for both camera and microphone
in a single description cannot authorize a partial move.

The switch starts off and resets when you reconnect. **Open** runs a single
matching request. **Preview** gives guidance. For a drawing, try “Underline
manage extensions.” Unsupported commands stay in the normal preview workflow.

Keep the browser visible. Moving the mouse or pressing a key cancels remaining
actions. On interruption a menu may remain open or an issued action may finish.
Check the window before retrying. Esc in the browser closes an open menu.

### Navigate within Settings

Type “Open appearance settings then languages”. The cursor follows the menus
and checks each destination before continuing. The last section stays open.
It will not change any preferences. Both browsers support Appearance, Languages,
Accessibility, Download settings, Default browser, Privacy, Startup and System.
Chrome also supports Performance and Search engine. Edge groups performance
under System. Type custom multi-step requests. A few built-in examples
also work [by voice](#describe-what-you-need).

One request may include up to four destinations in the same browser.
The default eight-action limit allows two Settings sections. The app reserves
four actions per section to cover collapsed navigation, three for Task Manager,
Bookmark Manager, Browsing history or Extensions, and two for other pages. Task Manager must come last.
Unknown steps and requests over budget are rejected before the first action.

For an unfamiliar phrase, enable **Use local AI for unfamiliar phrases**.
Try typing “Where can I choose where to save downloaded files in Chrome?”
and choose **Open with AI**. Automatic opening also applies to these questions
when enabled. The local model receives the task phrase and a list of supported
sections. It can select one section or decline. It may choose the wrong section.
Omit private information. Direct commands work without Ollama.

The helper checks the process, toolbar, owned menus and menu labels. It compares
the visible document address in memory with built-in browser addresses. URLs
and titles stay out of the model prompt and navigation log. Only a matching
Settings document permits a search for section controls. No keystrokes or
password-field actions are used. Customized layouts, private profiles or a
redirect to another window can prevent verification. Use ordinary profiles.

Try “Where is the back button?”, “Where is forward?” or “Where is refresh?”
The guide checks enabled browser toolbar buttons, ignoring page controls with
the same names. It uses the English button labels and falls back to shortcut
text if the browser uses another language or the button is unavailable.

### Change Chrome appearance

In **Ask → Pick window**, select the Chrome window for the profile you
want to change. Use an ordinary English Chrome window on Windows.
Check the proposed change, then click the button next to **Preview**.
For example, “Show bookmarks bar” offers **Always show**. The cursor
opens Settings → Appearance, reads the current preference, makes the
change if needed and checks the result. The tab stays open.

| Preference | Try saying or typing |
| --- | --- |
| Bookmarks bar | “Show bookmarks bar”, “Hide bookmarks bar” or “Show bookmarks bar on new tabs only” |
| Home button | “Show home button” or “Hide home button” |
| Tab groups | “Show tab groups in bookmarks bar” or “Hide tab groups in bookmarks bar” |
| Ctrl+Tab between the two most recent tabs | “Turn on recent tab switching” or “Turn off recent tab switching” |

In Windows 0.204.0, you can change several of these preferences with
one approval. Try **Show the bookmarks bar and the Home button**.
Check both values in the preview, then choose **Apply 2 settings**.
The assistant opens Appearance once, checks the requested controls
and skips settings that already match. The pointer counts only the
changes it needs to make.

For voice, join two of the phrases above with **and**. For longer
typed requests, try **Hide tab groups in the bookmarks bar then turn on
recent tab switching then show Home button**. Each preference can
appear only once. The default eight-action limit allows the bookmarks
dropdown and one switch, or up to three switches. Chrome can move
controls as the toolbar changes. The assistant can scroll a control into
view if the action limit allows it. It rechecks the page and the other
requested values before editing.

Enter and speech preview these requests even when automatic navigation
is enabled. Changes apply to the picked profile and can sync to other
devices. Keep the same window, connection and Appearance tab open.
To restore the last verified change, choose **Review undo** while the
request is still in the box or ask “Undo Chrome change”. Click **Undo
Chrome** to confirm. A request that already matches keeps the previous
undo. Reconnecting discards it.

Undo restores the verified changes in reverse order. The assistant
checks the original controls and their expected values before restoring
anything. Changes are separate operations. If you interrupt one, check
Appearance before retrying. A change already sent can finish after Stop.
Only verified changes are available for undo. Chrome versions and
managed settings can prevent a match.
Shortcut references are available for [Chrome](https://support.google.com/chrome/answer/157179?hl=en)
and [Edge](https://support.microsoft.com/en-us/edge/keyboard-shortcuts-in-microsoft-edge).

## Windows x64

Setup, the main panel and Settings use dark backgrounds by default.
Open Computer Use leaves your Windows theme alone. Windows controls the
appearance of system dialogs such as the microphone permission prompt.

In **Settings → Voice**, **Pause after speech** controls how much silence
ends a command. Start at 520 ms. Use 620 ms if the app stops while you are
thinking. Shorter pauses can cut off the last words. Save and restart to
apply the change. Editing this value leaves the microphone off.

### Optional offline English recognition

Windows speech is the default. To try more natural requests in **Ask**
on Windows x64, open **Settings → Voice → Download English · 55 MB**.
That button fetches the [Vosk runtime](https://pypi.org/project/vosk/0.3.45/#files)
and [small US English model](https://alphacephei.com/vosk/models) from
PyPI and Alpha Cephei. Allow about 220 MB of free space for setup.
The app verifies the files and enables **Use Vosk for English commands**.
Choose **Save settings**, then close and reopen the app.

Use **Voice → Listen once**, wait for **Listening** and say “Open downloads”
in a connected Chrome window. Check the draft in preview mode.
In that Chrome window, “Where do I choose the audio output?” requires
review. It can run as a known command in a picked desktop app with
supported settings navigation. Avoid speaking secrets. The optional pack does not require
Ollama, an administrator account, a Python installation or a GPU.
The wake phrase and optional second check use Windows US English speech.

Choose **Verify files** to recheck the installed pack offline. If it fails,
turn off **Use Vosk for English commands**, save and restart. Updates and
uninstall keep the files in the app's data folder under `models`.

## Debian and Ubuntu desktops

Open **open-computer-use_0.83.1_all.deb** with your graphical package installer.
Choose **Install**, review dependencies and authorize the system installation.
You need a distribution with Python 3.11+ and a graphical installer that handles
local packages. Missing dependencies including poppler-utils for PDF tables and FFmpeg for video
may require internet access.
Start **Open Computer Use** from Applications as your normal account.
Use a local X11 session and enable application accessibility for click-through
guidance. Wayland supports limited previews. Use your software manager for
updates from newer packages and removal. Your home profile stays in place.

### Convert a file by name or date in Ask

In Windows 0.230.0, leave the window picker empty. Type a
request and press **Enter** to prepare a preview. You can also speak the
first two examples and choose **Preview copy**. Automatic navigation
lets a recognized voice command prepare the preview immediately.

- Convert the latest PDF in Downloads to Excel
- Change the pie chart in my latest PowerPoint in Documents to bars
- Convert the table from Sales.pdf in Documents to Excel
- Convert the newest PDF matching "invoice" in Downloads to Excel

Use trusted local files up to 8 MiB. The newest file is determined by
modification time. Windows download warnings, tied dates and unsupported
files can prevent conversion. The PDF reader expects one page of aligned
text with headings. For PowerPoint, use a PPTX with one 2D pie chart
and a legend. The new horizontal bar chart has no legend.

Check the selected filename, data and output path, then tick the approval
box and choose **Create XLSX** or **Create copy**. The review expires
after 60 seconds. The app creates a new file beside the original and
never overwrites an existing output. Processing is local and requires
neither a language model nor a running Office app.

### PDF support for builders

The Windows EXE builder requires the
[pinned wheel](https://files.pythonhosted.org/packages/22/9e/d1dfa9f3fe72390050fff365c34137aab93f9d46771046fdd33ba0281ada/pypdf-7.4.2-py3-none-any.whl)
in `artifacts/runs/`. It verifies the SHA-256 digest in `tools/build_windows.py`
before packaging the reader and its license. Use the EXE on Windows for PDF
support. The isolated worker skips site packages, so the standalone Python
launcher with ordinary system Python may lack the reader. On Linux it calls
`/usr/bin/pdftotext`. Both workers have time and memory limits and run
with your account permissions. Only select PDFs from trusted sources.

## Set up local AI on Windows

The Windows installer includes Python. Ollama and model weights are optional,
separate downloads. The app does not bundle llama.cpp. Try a built-in task
such as opening Chrome Task Manager before installing anything else.

1. Open **Settings → Installation → Get Ollama** to visit the
   [Windows download page](https://ollama.com/download/windows).
   If you already use Ollama, wait until its model list is idle.
2. Choose **Set up models → Routing → Test installed**. This checks installed
   candidates in priority order, using a short synthetic JSON request.
   Vision uses a generated test image. Planning uses the CPU and can take
   several minutes. Each model must be released before the next can load.
3. If a role has no installed candidates, review the model and estimated size.
   Choose **Download** to have local Ollama fetch it over the internet and
   test it. Testing alone never starts a download. **Stop** cancels pending work.
   An active model load can take time to finish and release. Downloaded data
   may remain in the Ollama store. Uninstalling the app leaves that store alone.
4. **Load** is the first load time reported by Ollama. **Warm** times one
   follow-up request. The first passing model wins by default. **Prefer fastest**
   moves the quickest passing warm result to the front of the draft list.
   Save settings and restart to keep the new order. Then enable **Use local AI
   for unfamiliar phrases** in Ask. Each real session checks the model again.

![Local routing results in dark Windows Settings](settings-models.png)

**Find installed models** lists tags from an already running server without
loading weights. Selecting a tag moves it to the front for one role and
keeps the other choices as fallbacks. Use this for custom models or planners.
With **Start Ollama for diagnostics** enabled, the test can start and close
a private local server if port 11434 is offline.

Windows checks free GPU memory before offering a download and again before
the transfer and model load. The estimates come from Ollama's
[Qwen 3.5 4B](https://ollama.com/library/qwen3.5:4b),
[Qwen 3.5 2B](https://ollama.com/library/qwen3.5:2b) and
[Qwen 3 VL 4B](https://ollama.com/library/qwen3-vl:4b) pages.
Available space on the configured model drive must cover the estimate
plus a 2 GiB reserve. An existing server can use a different drive.
Check its model location before downloading. Tags and actual sizes can change.
The app skips planner downloads and candidates outside the configured GPU budget.

**Settings → Connection → Prepare AI when Quick bar opens** is optional
and starts off. With local AI enabled, the app can start a synthetic
check as you open Quick bar, before you type. This can use GPU memory
even for a direct command. Choosing a direct action cancels pending
preparation without waiting for it. A verified match for the current
window can skip preloading. The idle timer releases a ready model.

In Windows 0.171.0, if the app starts its own Ollama
server and recovers from a CPU-only router load, it tries the working
CUDA runtime first on the next load in that session. It checks driver
compatibility and available memory again. This preference stays in memory
and leaves existing servers and GPU environment settings alone.

## First session

1. Start in **Practice** and enter `next tab`. Preview the destination.
   Press Escape to discard it. No external app is connected.
2. On Windows try `circle tab 3`. Open **Draw on screen** to draw
   temporary arrows, doodles or captions. Escape cancels a stroke.
3. Open **Settings**. In **Connection**, choose the loopback address.
   Automatic preparation is off by default. **Prepare AI while I type**
   starts loading when you enable local AI. **Prepare AI again after idle**
   starts loading on the first insertion or paste in the request box after
   an automatic release. In Windows 0.230.0, a paste or
   insertion during automatic release also counts. The panel waits for
   release to succeed before starting the next load. Esc cancels pending
   preparation. In Quick bar, an unfamiliar description can also start
   this reload when an AI action appears. If the bar remembers a verified
   match for this window, it waits for you to choose an AI action instead.
   Preparation uses GPU memory
   and a synthetic check. Your words still wait for your selection.
   Windows 0.234.0 shows elapsed time for loading and checking the
   model separately from thinking. Direct commands remain available during
   background preparation. During an AI request the Thinking badge shows
   elapsed time after two seconds and can remain visible for up to two
   minutes. Moving the mouse or switching windows dismisses the badge.
   Windows 0.166.0 also offers **Prepare AI while I speak**.
   Save and reopen the app, enable local AI and choose Listen once or use
   your wake phrase. The router can start loading at **Listening** even
   if you later give a direct command. Waiting for the wake phrase and
   answering a folder follow-up do not start a load. Only synthetic
   checks run during preparation. Speech recognition stays on the CPU.
   Esc cancels an in-progress voice load. A model already admitted can
   stay resident until the idle timeout or manual release.

   **Faster follow-ups (Windows 0.234.0)**. In **Settings → Limits & safety**,
   choose **3m · Faster follow-ups**, save and restart. Once a request
   loads the routing model, another AI request within about three minutes
   can reuse it. The timer restarts after each successful inference. This
   keeps GPU memory occupied and can delay other Ollama workloads. Use
   **Release** in Ask before starting another GPU-intensive task.
   Choose **10s · Save VRAM** for quicker release, **30s · Default** to
   restore the usual behavior, or enter a duration from **1s** to **300s**.
   This setting does not start AI by itself or extend cropped vision turns.

   In **Models**, order tags by role. In Windows 0.189.0,
   the panel remembers recent loaded sizes for routing and cropped vision.
   When a model would exceed the current VRAM budget, it skips loading it
   and tries the next candidate. It checks the budget again on every load.
   Measurements apply to one model version, role, context size and runtime
   for up to ten minutes within this session. They cannot authorize a load
   or replace the live residency checks. The first load still relies on file
   size until Ollama reports the actual allocation.

   For a painted control, choose **Review crop** after an accessibility
   miss. Check the image for private information. **Check label** uses
   Windows OCR first. To allow a local model to help if OCR misses, select
   the separate Ollama checkbox for this crop. The app can reuse a model
   loaded through **Prepare AI** if it is the first installed vision choice
   with the same context size. Small grids may prefer a different model.
   A vision request still runs a blank-image check and releases the model
   before showing a hint. The app never clicks a model-estimated position.

   Under **Limits & safety**, set the router
   context, idle time, double-Escape interval and maximum steps.
   Under **Cursor & overlays**, choose Slow, Standard, Fast or Instant.
   **Preview** draws only inside Settings. Instant skips the motion entirely.
   In Windows 0.166.0, a small blue arc rotates in the
   cursor caption when a single navigation step takes longer than about
   half a second. It means the command is still running. Wait for the
   result in Ask to confirm success. Temporary captions between apps
   still disappear, and Instant keeps the dot stationary.
   Choose **Save settings**, close Open Computer Use and open it again.
4. Optional local AI needs a trusted Ollama installation. For the
   6 GB configuration, start with a single compact candidate. For
   example, `ollama pull qwen3.5:4b` uses the network and disk space.
   Skip this if you already have a compatible candidate. The application
   does not pull models at installation. Keep the GPU free of other
   inference jobs and configure a dedicated loopback server with
   `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1` and
   `OLLAMA_NO_CLOUD=1`. Choose **Prepare AI** in the panel. The panel
   still requires separate approval for sharing labels or an image
   with the local model. Choose **Release** when finished.
   In Windows 0.166.0 you can start **Prepare AI** in
   the panel or **Write** and submit a request during loading. For a
   preview using AI, enable **Use local AI for unfamiliar phrases**.
   For a draft, select **Draft with local AI**. The request waits for
   the synthetic checks. Press Esc or choose Stop while waiting to
   cancel before the prompt is sent. A draft still requires review
   before saving.

   In Windows 0.171.0, Stop also interrupts a pending transfer
   to a resident Ollama model. A partly sent request is discarded locally
   and never retried. Bytes already delivered may still reach the daemon.
   Loading and eviction keep their own cleanup steps. Wait for release
   to complete before requesting another model.
5. Connect only to a trusted window. Start with a read-only hint such
   as `circle the Print button`. A Possible match never activates it.

On Windows, use **Find controls** with a trusted app and ask `Where is the Zoom In menu item?`
Use the exact item name. For standard menus the panel shows the path and any recognized
shortcut. It does not open submenus, type the shortcut or activate the command.

In **Ask**, try `Where is Reset Zoom in VS Code?` with a connected VS Code
window. The pointer marks the last verified menu entry. The Guide line
shows the remaining steps. A Windows default shortcut may differ from
your custom binding. Press Esc with the panel focused to cancel a lookup.
If the accessibility reader stops responding, cancellation closes that
reader. Ask can start a new reader on the next request. In Find controls,
reconnect if the panel shows **No target**.

Open **App guide** and search for an app, website or command. The 120
reference profiles work offline. In Ask with no window picked, select Chrome
or Edge in **Shortcuts** or **Docs**. Choose **Review web search** to preview
the exact Google query in Ask. Confirm to open a tab and check its address.
Other modes use the default browser after a confirmation dialog. Check for
private details before approving. The browser may reuse a window or keep
the query in history. Cancel to keep the query local.

## Windows launch and maintenance

Press the Windows key and search for **Open Computer Use**. The graphical
EXE installer offers a shortcut on installation and update. Setup skips
redirected or unavailable Start menu folders and leaves conflicting files
untouched. Command-line installs do not create shortcuts.

You can also reopen Setup and choose **Launch**, or double-click
`%LOCALAPPDATA%\Open Computer Use\app\Open Computer Use.exe` in Explorer.
Existing SkyFall installations may retain the original profile folder.

For the latest download, use **Settings → Installation → Open GitHub Releases**.
The link opens the project in your browser. Nothing downloads automatically.
Close Open Computer Use. Open a newer verified Setup file and choose **Update**.
Use the EXE edition for Windows runtime updates. It can upgrade the
0.29.0 Python-based installation. The Python-only maintenance script
cannot replace a bundled Windows runtime.
Updates refuse equal or older releases. The installer checks the existing
application files, stages the new build and retains the previous build
in a recovery folder. If the switch fails, it attempts to restore the
previous app. If an installation is damaged or contains unexpected
files, inspect it before proceeding. Do not remove the whole profile.

To uninstall, open Setup, choose **Uninstall** and confirm. This moves
the managed app into a recovery folder. Setup moves an unchanged managed
Start menu shortcut to the local profile and leaves edited shortcuts alone.
It keeps the data folder, prior app copies, separately installed Python,
Ollama and model weights. It does not reclaim their disk space. Reinstall
to reuse the retained settings. Files saved elsewhere remain untouched.

The profile is `%LOCALAPPDATA%\Open Computer Use` on Windows and
`~/.open-computer-use` on Linux. Its `data` folder holds config.yaml,
config.local.yaml, previous settings copies and local artifacts.
If local settings are invalid, close Open Computer Use and rename config.local.yaml
to a unique backup name in the same folder to use defaults again.
Keep these files private.

## Type in the Quick bar

In **Ask**, leave the window picker empty and choose **Quick bar**.
If you already use the voice shortcut, turn it off in **Voice** first.
You can minimize Ask. Quick bar works with Chrome, Edge, VS Code,
Word, Excel, PowerPoint and the KiCad PCB and Schematic editors.

1. In the window to use, hold **Ctrl + left Alt + Space** until the
   bar appears. Release the keys. Check the app name at the top.
2. Type a tool name or a short request. Try **Where is Task Manager?**
   in Chrome, **extensions** in Edge or **git then errors** in VS Code.
3. Press **Enter** to open the highlighted result, or click a row.
   A partial search needs **↑** or **↓** to choose a result before Enter.
   You can browse the first five tools with the field empty.

### Compare tab usage from Quick bar or voice

Start in a regular Chrome or Edge window with its browser Task Manager
closed. In Quick bar, type **Which three tabs use the most memory?** and
press **Enter**. For a combined check, type **Compare tab CPU and memory**.
With the voice shortcut, say **Which tab is using the most CPU here?**
and choose **Open** unless automatic navigation is enabled.

The shortcut opens Task Manager from the original window. The browser
can list tabs from other windows too. Only visible tab rows with numeric
readings participate. Check the cursor badge for the leading result and
Ask for row numbers, values and process IDs. Rows can move as usage
changes. No tab is closed and no language model is needed.
**Open Task Manager here** just opens the window.

### Find a tab or phrase in the current window

Bring up Quick bar in a regular Chrome or Edge window with visible
horizontal tabs. Type one request and check the browser name and action
before pressing **Enter**. Searches use the tabs already open in that
window. You can leave another window of the same browser open.

![Quick bar showing a request to find action items in Meeting Notes](quick-bar-find.png)

| Try typing | What happens |
| --- | --- |
| `tab GitHub` | Switch to the one matching tab. If several match, give more title words. |
| `Switch to the second Project tab` | Select the second matching title in the strip. |
| `Find "delivery time"` | Underline the phrase on the current page. |
| `Find "delivery time" after "shipping"` | Look for the phrase after the specified text. |
| `Find "action items" in the Meeting Notes tab` | Verify the tab, switch to it, then find and underline the phrase. |
| `Go to the Installation section in the Documentation tab` | Find the named heading in the matching tab. |
| `Find next match` or `Find previous match` | Continue the most recent literal search within two minutes. |
| `Undo tab switch` | Click the result to restore the prior tab after the strip and selection are checked again. |

Tab titles need enough words to identify a match. A combined request
needs a two-step action budget. If the phrase is missing, the selected tab
can stay open. Undo restores tab selection only. It cannot reverse a page
load or restore its scroll position. Use Esc or move the mouse to stop.
Searches cover accessible, read-only page text. Forms, private windows,
some PDFs and content drawn on a canvas can be unavailable. Leave
sensitive details out of queries.

**Search within a section (Windows 0.230.0).** In Quick bar,
try **Find return window under Online orders**. To switch tabs first,
try **Find return window under the Online orders heading in the Help tab**.
The assistant searches read-only text below one matching heading, including
nested sections, and stops at the next heading of equal or higher level.
If several headings match, it leaves the selected page in place.

For two minutes, **Find next match** and **Find previous match** stay
inside that section. To skip directly to the end, try **Find the last
occurrence of "return window" under "Online orders"**. These searches
use browser accessibility data and work without a model. They need
accessible heading levels and cannot search text inside an image.

**Repeated headings (Windows 0.230.0).** If a guide lists
Installation for several platforms, type **Go to Installation under Windows**
in the Quick bar. For another open tab, try **Go to the Installation
heading under the Windows section in the Documentation tab**. The browser
must expose the parent and child as headings at different levels.

If Quick bar reports several matching headings, reopen it in the same
window within two minutes and type **Under Windows**. The assistant
checks the document again and looks only inside that section. A changed
document requires a new search. This follow-up also works after a topic
search and reuses the suggested headings without reloading the model.

**Find a section by meaning (Windows 0.230.0).** Enable **Use local
AI for unfamiliar phrases** in Ask. In Chrome or Edge, open the Quick bar
and try **Find the section about getting my money back in the Help tab**.
If you're already there, use **Find the section about getting my money
back on this page**. Press Enter on the local AI result. The local model
suggests possible headings such as “Refund policy” from your description.
The assistant checks the live page and scrolls only if one heading matches.
Check the underlined heading. The model can guess wrong. To narrow the
search in advance, try **Find the section about getting my money back
under the Online orders heading in the Help tab**.

**Go straight to a phrase by topic (Windows 0.230.0).** With
the same local AI option enabled, try one of these in Quick bar.

| Request | What the assistant does |
| --- | --- |
| Find return window in the section about getting my money back | Looks for “return window” inside a section such as Refund policy. |
| Find "return window" in the section about getting my money back under the Online orders heading in the Help tab | Switches to Help, checks for one matching section under Online orders, then goes to the phrase. |
| Find next match | Continues inside that section for up to two minutes. |

The model gets the topic description alone. Windows checks the tab,
heading and exact phrase through accessibility data. If more than one
section matches, include a parent heading. If the suggestion is wrong,
try an [exact section search](#find-a-tab-or-phrase-in-the-current-window).
Repeating the topic in the same window can reuse its last verified
suggestions for two minutes, even when the phrase changes. The assistant
checks the live page again each time.

With the optional Vosk pack and voice shortcut, try “Find the section
about shipping in the orders tab in Chrome”. Name the current browser.
Review the topic and click **Find**, even with automatic opening enabled.

For hands-free navigation, switch to the [voice shortcut](#ask-from-another-app).
In the target Chrome window, wait for **Listening** and say “Switch to
GitHub tab in Chrome” or “Find action items in the Meeting Notes tab in
Chrome”. Say “in Edge” in an Edge window. Review **Switch** or **Find**
in the prompt unless automatic navigation is on. To continue, say “Find
the next one”. Voice recognizes a fixed set of examples. For a custom
title or phrase, use the keyboard.

### Solve Sudoku in the current window

Try an offline puzzle first. In **Ask**, type **Open Sudoku in Chrome**
or **Open Sudoku in Edge** and approve **Open board**. Leave the whole
grid visible. Press **Ctrl + left Alt + Space** in the board window and
release the keys. Type one request at a time.

![Solve Sudoku in the Windows Quick bar](quick-bar-sudoku.png)

| Type | What happens |
| --- | --- |
| **Check Sudoku** | Press Enter to check the entries. The pointer marks a conflict or confirms a clean board. |
| **Sudoku hint** | Press Enter for a suggested move and its reason. The grid stays unchanged. |
| **Next Sudoku move** | Click the result to fill one blank. |
| **Solve Sudoku** | Click to fill the blanks and verify the solution. Existing guesses stay in place. |
| **Resume Sudoku** | Click to continue a stopped solve after the window, puzzle and all entries match again. |
| **Undo Sudoku** | Click to restore the entries from before the last fill. A resumed solve has one combined undo. |

**Solve Sudoku from images or fill boards on Enter or voice** lets Enter approve a fill. This permission
starts off and is separate from automatic navigation. Resume and Undo
always need a click in Quick bar. Move the mouse or press Esc to stop.
The current cell may finish. If a puzzle has an interrupted solve, use
**Resume Sudoku** or **Undo Sudoku** before starting another fill.

The bar stays with the original Chrome or Edge window even if a second
window has the same title. It supports the built-in offline sheet and
the experimental direct board at `east.websudoku.com`. A site may observe
edits immediately. Undo can restore matching cells but cannot reverse
site activity. Use Ask for a new board or to review corrections.

To start by voice on a visible board before Ask has selected a puzzle,
switch from Quick bar to the [voice shortcut](#ask-from-another-app).
Wait for **Listening** in Chrome or Edge. Say “Solve Sudoku here”,
“Next Sudoku move here”, “Sudoku hint here” or “Check my Sudoku here”.
Review the prompt within 30 seconds unless you enabled automatic filling.
Once Ask has verified a board, say “Solve Sudoku” or “Sudoku hint” to
continue on that board.

### Open an Office menu or KiCad tool

Start in the editor with any dialogs closed. Choose one destination
per request. The bar shows the menu path below the selected result.

| Window | Try typing | What opens |
| --- | --- | --- |
| Word | Where can I insert page numbers at the bottom of the page? | Insert → Page Number → Bottom of Page |
| Excel | How do I keep the first row visible when scrolling? | View → Freeze Panes |
| PowerPoint | How can I align two shapes on a slide? | Home → Arrange → Align |
| KiCad PCB Editor | Grid settings | Preferences → PCB Editor → Grids |
| KiCad Schematic Editor | Field name templates | Preferences → Schematic Editor → Field Name Templates |

These requests work without a model. The assistant stops at the requested
gallery, menu or settings page. You choose whether to insert a number,
freeze a row or apply a setting. Use the desktop Office apps with the
English ribbon and standalone KiCad 10 editors in their standard locations.
Custom ribbons, compact layouts and other versions can prevent verification.

### Combine tools in one window

In Chrome, Edge and VS Code, join up to three tools with **then**.
In Chrome, try **history then
downloads then extensions**. In VS Code, try **git then errors then
output**. Check the whole list before opening. An unsupported step,
duplicate tool or over-budget request stops the whole plan before it
starts. Task Manager must be last. Find on page needs its own request.

![Three steps in the VS Code Quick bar](quick-bar-three.png)

### Describe a tool with local AI

In Ask, select **Use local AI for unfamiliar phrases**, then bring
up Quick bar in VS Code. Try this request.

> Show me which files I changed then show me the files that have errors

By default, select **Find with local AI** with **Enter**. Keep the
prompt focused and your hands off the mouse and keyboard while it
works. The first request can take several seconds to load the model.
Review the proposed tools, then press **Enter** again to open them.
To change the request, just edit the text.

![Quick bar showing the two proposed VS Code views](quick-bar-plan.png)

For one-press navigation, also check **Open tools, tabs, folders or
Settings on Enter or voice** in Ask. Look for **Find and open with
local AI** in the bar. Selecting it lets the assistant open the matched
tools immediately, without a second review. Moving the mouse or pressing
a key during planning cancels the request. If you prefer to review new
suggestions, leave automatic opening off.

One local call can resolve several descriptions. The bar sends the
descriptions and a list of possible tools to the local model only
when you select one of these AI actions. It uses no window titles,
document content or images for this step. Common requests such as
**Which tab is taking all the memory?** in Chrome open the tool
without a model. The assistant opens the relevant views for inspection.
It does not edit your files or terminate processes.

After the steps succeed, try **Show me which files I changed then
output** in the same VS Code window. The bar can reuse the first match
and replace Problems with Output without asking the model. Check the
new list and press Enter. Windows preview 0.227.0 remembers the latest
successful AI plan. Turn off local AI or Quick bar to clear matches.

In Windows 0.230.0, try **Show me the files that have errors**
again after switching to Output. The bar remembers up to 12 verified
matches in one window, so it can reopen Problems even after the model
unloads. Combine descriptions from separate requests using **then**.
If the wording and available tools match, only unfamiliar steps go to
the model. The bar checks the full sequence before opening any tool.

### Stop a request

The selection itself approves the displayed navigation, even with
automatic opening in Ask off. The assistant checks each destination
before continuing. **Esc**, switching away while searching, or leaving
the bar open for a minute cancels the request. Move the mouse to stop
navigation once it starts. If the original window closes, ask again in
the window you want to use. The bar never starts a replacement app.

The bar searches built-in English tool names and phrases locally.
It keeps your Ask draft separate. Typing never starts the microphone.
Enter tool requests only. Never enter passwords or private data here.
Select **Quick bar · On** to release the shortcut. It also turns off
when you pick a window, leave Ask or quit. If AltGr+Space stops working
in another app, turn off the shortcut.

## Ask from another app

1. Open **Ask** and leave the window picker empty. To let the assistant
   open tools automatically, enable **Open tools, tabs, folders or Settings
   on Enter or voice**. **Start apps if needed** is a separate choice.
2. Turn off **Quick bar** if it is on. Choose **Voice → Enable
   Ctrl+Alt+Space for this session**. You can
   minimize Ask. The microphone stays off until you use the shortcut.
3. Hold **Ctrl + left Alt + Space** until the small prompt appears,
   then release the keys. Wait for **Listening** and say
   “Open Task Manager in Chrome”. You have up to seven seconds.
4. With automatic opening enabled and one supported Chrome window,
   the assistant opens Task Manager and checks the result. Otherwise
   review the request in Ask. A second request needs another press.

![Compact Windows prompt while listening for a request](voice-shortcut.png)

[See the Voice controls in Ask](voice-card.png)

**Esc** or **Cancel** stops the request. Switching away during speech
discards it. Moving the mouse during speech prevents automatic action.
The shortcut can take focus, so finish typing first. Speech uses the same
local engine and permissions as Ask. Keep it off around sensitive conversations.
The optional second question about folders only works from the panel.

To release the shortcut, open **Voice → Turn off Ctrl+Alt+Space**.
Changing mode, picking a window or closing Ask also releases it.
If another app owns the shortcut, use **Listen once**. On keyboards
that use AltGr for typing, Windows may reserve AltGr+Space too. Leave
the shortcut off if that interferes with typing. Right Alt cannot activate it.

### Open a tool in the window you are using

Use the [voice shortcut](#ask-from-another-app) in a supported window.
When you see the app name beside **Listening**, say one of these requests.

| Start in | What to say |
| --- | --- |
| Chrome | “Where are my downloads in this browser?” |
| Edge | “Open extensions here” |
| Chrome or Edge | “Open Task Manager in this window” |
| VS Code | “Open Source Control then open Problems here” |
| Word | “Open margins here” |
| Excel | “Open freeze panes here” |
| PowerPoint | “Open animations here” |
| KiCad PCB Editor | “Open board setup here” |
| KiCad Schematic Editor | “Open schematic setup here” |

In Windows 0.230.0, you can also describe what you need.

| Start in | Say | What opens |
| --- | --- | --- |
| Chrome or Edge | “Which tab is using the most memory here?” | Browser Task Manager. The shortcut also [compares visible tabs](#compare-tab-usage-from-quick-bar-or-voice). |
| Chrome or Edge | “Show me where my downloads go here” | Download settings |
| Chrome or Edge | “Show me where to make the text bigger in this browser” | Appearance |
| VS Code | “Show me my uncommitted changes then show me compiler warnings here” | Source Control, then Problems |

These examples support automatic opening. With the optional Vosk speech
pack, you can also combine other Quick bar descriptions. Try “Show me
my project files then open Output here”. When the shortcut recognizes
the full sequence outside its automatic vocabulary, it shows the tool
names for a click on **Open**, even with automatic opening enabled.
If the sequence cannot fit in the prompt, review the draft in Ask.

With automatic navigation off, check the app and destination in the
prompt. Click **Open** within 30 seconds. **Esc**, **Cancel** or
switching windows dismisses it. The microphone is off during review.

![The confirmation prompt for Downloads in the original Chrome window](voice-here.png)

With automatic navigation on, the assistant goes straight to the tool.
These requests use the window where you pressed the shortcut, even
with two windows of the same browser. A supported single tool request
that names the same app, such as “Open downloads in Chrome” while
using Chrome, also uses that window. If the window closes during
recognition, the assistant stops. **Start apps if needed** cannot
replace it. A request that names a different program uses the usual
Ask permissions.

The words “here” and “in this window” apply to this shortcut turn only.
Use the main Ask field or **Pick window** for a typed request.
Browser commands include Downloads, Extensions, History, Find on page,
Settings, Task Manager and either Bookmarks in Chrome or Favorites in
Edge. VS Code commands include Search, Source Control, Extensions,
Settings, Keyboard Shortcuts, Problems and Output. Supported pairs
include “Open Extensions then open Task Manager here” in a browser
and “Open Problems then open Output here” in VS Code.

In Windows 0.227.0, the Office and KiCad shortcut supports one destination
at a time. Say “Open” followed by an item in the table, then “here” or
“in this window.” You can also ask questions such as “Where are freeze
panes here?” The assistant checks the destination and stops at the menu,
tab or dialog. It cannot apply a format or start a design check through
these commands. Save changes yourself.

| Window | Voice destinations |
| --- | --- |
| Word | Margins, Page Number, Table of Contents, Insert, Review |
| Excel | Freeze Panes, Conditional Formatting, Data, Formulas, Insert |
| PowerPoint | Animations, Transitions, Slide Size, Layout, Arrange |
| KiCad PCB Editor | Board Setup, Board Statistics, Design Rules Checker, Footprint Library Browser, Hotkey List |
| KiCad Schematic Editor | Schematic Setup, Electrical Rules Checker, Symbol Library Browser, Simulator, Hotkey List |

For a tab, use “Open data here” or “Open data tab here.” The prompt
shows the app and destination. If its app name is missing, cancel and
retry from the intended window with any modal dialogs closed. A wrong
window, a different document inside the same window and background
speech can all cause surprises. Leave automatic navigation off until
you have tried the shortcut with a blank document or board.

## Optional Windows voice activation

Open Settings → Voice, choose a phrase such as “Hey cursor” or “Hello studio”,
save and restart. Enable desktop microphone access in Windows only if you
intend to use voice. The local US English recognizer needs to be installed.
Open Voice → Arm wake phrase and keep the panel focused. Say the phrase
within two minutes, wait for Listening, then say “circle tab three” in Tabs.
Review the draft. Esc or switching away cancels listening. Each request
requires a fresh activation. Linux users can type the same request.

Pressing Space or Enter on a voice button
starts listening when you release the key. Keep the mouse still for
hands-free actions. If Windows reports new input in the panel after you
activate voice, **Voice action paused** leaves the command in Ask for review.
This also applies to a routine you previously allowed by name. The next
voice request starts with a fresh check. No keys or pointer coordinates
are recorded for this check.

### Ask for a tool by describing the task

In the Windows preview, leave the window picker empty, open the
target app and choose **Voice → Listen once** in Ask. Try a question
from the table. The local English recognizer supports these forms
without a language model. Check the draft before enabling automatic
navigation. Office needs a visible English ribbon with a document open.

| Say | Destination |
| --- | --- |
| Show me my uncommitted changes in Visual Studio Code | Source Control |
| Show me extension logs in VS Code | Output |
| Where can I fix subtitle delay in VLC? | Synchronization |
| Where can I change page orientation in Word? | Orientation menu |
| Where can I freeze the top row in Excel? | Freeze Panes menu |
| Where can I change the slide size in PowerPoint? | Slide Size menu |

To open the tool automatically, enable **Open tools, tabs, folders or
Settings on Enter or voice**. With the wake phrase armed, wait for
**Listening** before speaking your request. The cursor stops at the
requested tool and leaves the final choice to you. When you have already
picked VLC, you can omit “in VLC”.

**Show microphone status by the cursor** is on by default on Windows.
The dark badge follows your pointer without moving it. Mint bars mean
the microphone is waiting for the wake phrase. Coral bars respond to
input volume during command capture. They do not measure recognition
confidence. Choose **Instant** under **Cursor & overlays** to keep the
bars still. To hide the badge, disable the switch under **Voice**, save
and restart. The panel still displays listening status. If the pointer
is outside the usable desktop or the overlay cannot draw, use the panel
to check the microphone.

To ask about a Windows menu, choose **Ask**, connect the window, and use
**Voice → Listen once**. Try “Where are the audio settings in the Options
menu?” Check the command and menu names in the draft before choosing
**Preview**. The path depends on what the app exposes. A mistaken draft
can be edited or dismissed without opening any menu.

## Text shortcuts

Select **Shortcuts** or enter “Create a shortcut named 'Mix' that shows
the text Check levels.” in the main panel. Review the name and message.
Choose **Save shortcut**. Select a saved name and choose **Show text** to
display the message locally. On Windows, **Use as caption** prepares the
drawing tool. Choose **Text only** and click to place it or press Esc to cancel.

Names are unique ignoring case. The library holds up to 1,024 plain text
records under `data/text-shortcuts` and survives uninstall. Avoid sensitive
details. There is no edit or removal control yet. These shortcuts have no
shell, global key binding or connection to the operating system shortcut store.

## Reminder history

The installed panel uses its standard local profile to store reminders.
A custom configuration or source checkout does not automatically get a
reminder store. History survives updates, reinstallations and uninstall.
Protect the data/reminders folder like other local documents. Each save
or status change adds one record, up to 1,024 records. Nothing is pruned
automatically. Use the panel for the due count. No startup task is added.

## Desktop appearance

For desktop appearance questions in **Ask**, leave the PID empty on
Windows to enable **Open Colors**. The optional Linux **Apply** action requires a local
GNOME X11 session, Python Xlib, PyGObject, the GNOME desktop schemas,
dconf and `/usr/bin/gsettings`. On other desktops use the system settings
directly. Open Computer Use does not request administrator access for this.


## Chrome search and font settings in Windows 0.186.0

With Chrome open, ask "Where can I manage search engines in Chrome?" or
"Where can I customize fonts in Chrome?" Review the proposed route and
approve navigation if prompted. Chrome may display your site search
shortcuts. The assistant opens the page and checks its address and title.
It leaves your search provider, shortcuts and fonts unchanged.

## Find a passage in Windows 0.187.0

In a regular Chrome or Edge window, open a page with text you trust.
Type **Find "shipping details" on this page in Edge** in the assistant.
Change the phrase and browser to match your page. Choose **Locate text**.
The assistant checks a limited portion of the accessibility tree locally.
It can scroll once and briefly underline a match. It skips editable fields.
Use 3 to 64 English letters, spaces or hyphens inside the quotes. A page
can observe scrolling. Do not include private information in commands.

**In Windows 0.193.0** Say **Find the last occurrence of action items in
the meeting notes tab in Chrome** or name Edge. For other phrases, type
**Find the last "delivery time" after "shipping details" on this page in Edge**.
The assistant searches accessible static text in reading order. It skips
forms and embedded pages. A last-match search stops if the scan exceeds
650 elements or 64 matches. It cannot see entries the site hasn't loaded.
For two minutes after a match, say **Find the previous one** or
**Find the next one**. The assistant rechecks the same window, document and
previous match before scrolling. Undo restores the previous tab. The scroll
position stays changed.

In Windows 0.188.0, try **Find the third "shipping details"
on this page in Chrome**. You can specify first, second, third, fourth or
fifth. The cursor counts accessible matches from the start of the document.
It checks the match again after scrolling and stops if the passage changed.
For a moving page, wait until the layout settles before trying again.

In Windows 0.189.0, you can start the search after another
phrase. Try **Find "delivery time" after "international shipping" on this page
in Chrome** or **Find the second "price" after "family plans" on this page
in Edge**. The first reference match sets the starting point in accessible
reading order. The search can continue into later sections. The cursor
scrolls only to the requested match and checks both phrases again. A missing
reference stops the search. Neither phrase goes to the language model.

In Windows 0.190.0, type **Find "lodging costs" after
"travel budget" in the Workshop Notes tab in Edge**. Choose **Find in tab**
or enable automatic navigation. If you picked the browser window in Ask,
you can omit the browser name. This requires a two-step allowance. The app
checks the native tab strip and the selected document before searching.
Try **Find the third "price" in the second Orders tab in Chrome** to choose
both matches explicitly. An ambiguous title stops before selection. A
missing passage leaves the selected tab open. **Review undo** restores the
prior tab if the strip still matches. It does not undo scrolling.

In Windows 0.191.0, open Ask and try saying **Find action
items in the meeting notes tab in Chrome** or **Find shipping details on
this page in Edge**. With a browser picked, leave off the browser name.
The built-in speech grammar uses fixed examples and never loads your
open tab names. Automatic navigation requires the existing opt-in.

With the optional offline English speech pack, other phrases can appear
as editable drafts. Try **Find delivery time after shipping details on
this page in Chrome**. Check the quoted words, tab and browser before
running the draft. If the recognizer hears "and Chrome" or "and Edge"
at the end of a page or tab request, the correction always needs review.
Low-confidence speech may be declined.

To open the browser's own search box, ask **Open the find bar in Chrome**.
The assistant leaves the box untouched.

If navigation stops repeatedly, open **Settings > Limits & safety > Check input**.
Leave the mouse and keyboard alone for two seconds. Windows may report
activity even when you are not typing. The check samples timestamp changes
without recording keys or pointer positions. It cannot identify the source.
Review the active window before starting a new request.
