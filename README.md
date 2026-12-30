# Open Computer Use

[![Download Open Computer Use for Windows x64](docs/download-windows.svg)](https://github.com/ayushchinmay/Open-Computer-Use/releases/download/v0.235.0/Open-Computer-Use-0.235.0-Windows-x64-Setup.exe)

[Release notes and checksum](https://github.com/ayushchinmay/Open-Computer-Use/releases/tag/v0.235.0) ·
Unsigned Windows preview. Keep Windows protections enabled.

Double-click the installer, choose **Install**, then **Launch**. Python is included.
Leave **Add a Start menu shortcut for this account** checked to reopen it from
Windows Search. For updates, go to **Settings → Installation → Open GitHub Releases**.
Close the app, run the new installer and choose **Update**.

The first-run tour lets you practice stopping a simulated task before trying a
real request. Select **Tour** to replay it anytime.

Open Computer Use is a local desktop assistant for **Windows x64**. Type or say
“Where is the Task Manager in Chrome?” and it can follow Chrome’s menus, open
Task Manager and check that the window appeared. Built-in tasks like this work
without a language model.

**[Get started with the Windows preview](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md)** ·
[Features](#features) · [Screenshots](#screenshots) · [Settings](#settings)

The desktop app shown here lives on the [Windows development branch](https://github.com/ayushchinmay/Open-Computer-Use/tree/lab/windows-autonomy).
The code on `main` runs the [original SkyFall diagnostics](#skyfall-diagnostics-on-main).

## Features

**Windows 0.235.0 prerelease** ·
[Download for Windows x64](https://github.com/ayushchinmay/Open-Computer-Use/releases/download/v0.235.0/Open-Computer-Use-0.235.0-Windows-x64-Setup.exe) ·
[Release notes and checksum](https://github.com/ayushchinmay/Open-Computer-Use/releases/tag/v0.235.0)

**Open tools in a specific window.** In Ask, type “Switch to Chrome window
titled Project Atlas then open Downloads”. Use words from the active tab
title. With one VS Code window, try “Switch to VS Code then open Explorer
then open Source Control”. Type window titles and multi-tool requests.
For a single tool, try saying “Switch to Chrome then open Extensions”.

**Let the assistant find the app.** With Chrome and VS Code running, type
“Open Extensions in my browser then open Problems”. If both browsers are
open, name your preference with “Open Downloads in Edge or Chrome”.
The assistant checks running windows before moving the cursor.

**Keep local AI ready between requests.** In **Settings → Limits & safety**,
choose **3m · Faster follow-ups**, save and restart. This keeps the routing
model in GPU memory longer. The default remains 30 seconds. Choose
**Release** in Ask to free it sooner.

**Switch windows by name.** Choose **Ask → Apps → Switch to** or say
“Switch to Chrome”. The picker lists 70 desktop app names. Switching
requires a running app and can restore a minimized window. If several
windows match, type “Switch to Chrome window titled Project Atlas” using
words from the window you want.

**Solve a Sudoku from a 4K screenshot.** Ask “Solve Sudoku from my latest
screenshot” or “Solve Sudoku from the clipboard”. The CPU reader can find
a grid beside other panes in landscape or portrait. Review uncertain
clues before solving.

**Repeat a menu question.** With local AI enabled, Ask remembers up to
eight verified questions for two minutes in the same window. It reads
the current checkmark each time.

**Control VS Code by voice.** In **Ask → Pick window**, select VS Code.
Enable automatic navigation and **Also show or hide tool panels on Enter
or voice**. Say “Show panel” or “Hide primary side bar”. The assistant
checks the layout before and after each change. Choose **Review undo**
to restore the previous layout. The assistant can use the toolbar
when the menu is hidden or follow the English menu after shortcuts change.
“Show only the panel” hides the primary sidebar. “Give me more room to
code” hides both.

In Windows apps with standard WPF menus, try “Open the Layers panel”.
You can also type a custom name such as “Open the Spectrum Analyzer panel”.
The assistant can find a checkable row labeled “Show Spectrum Analyzer Pane”
or “Spectrum Analyzer” inside a Panels menu. With the optional Vosk speech
pack, you can teach Voice the name after verifying the control.

**Find a documentation page.** Ask Chrome or Edge to find a topic in a
supported guide. The assistant can use section headings to interpret short
links. If the first article has the wrong title, it can return to the guide
and try one other verified link.

**Prepare a spreadsheet or presentation.** In Ask, type “Convert the latest
PDF in Downloads to Excel” or “Change the pie chart in my latest PowerPoint
in Documents to bars”. Press Enter to preview the result. Review the data
and approve a new file beside the original. Use a trusted one-page text
table or a PPTX with a single 2D pie chart and legend.

**Solve a Sudoku from a snip.** Press **Win + Shift + S** and snip the
board. In Ask, try “Solve Sudoku from the clipboard”. For saved PNG files,
try “Solve Sudoku from my latest screenshot”. The solver runs locally and
pauses for review when it detects uncertain clues.

**Find a passage or compare tabs.** In Chrome or Edge, open Quick bar and
try “Find return window under Online orders” or “Which three tabs use the
most memory?” The comparison uses visible Task Manager readings. With
local AI enabled, you can also search by topic with “Find return window
in the section about getting my money back”.

**Open tools across apps in one request.** With Chrome and VS Code running,
type “Open Chrome downloads and VS Code problems” in Ask. The cursor
opens both views and checks each one without calling a language model.

**Jump to the right section.** In Chrome or Edge, try “Go to Installation
under Windows” in Quick bar. If the page has several Installation headings,
you can also follow up with “Under Windows”. With local AI enabled, try
“Find the section about getting my money back on this page”.

**Play the Password Game opening.** With the game as the only tab in Chrome
or Edge and its editor blank, type “Solve the Password Game” in Quick bar.
Click **Solve opening**. The site sees the entry. Take over at Rule 10
for human verification. This shortcut has no undo.

**Describe what you need.** Enable the voice shortcut in Ask. In VS Code,
hold **Ctrl + left Alt + Space**, release, and wait for **Listening**.
Say “Show me my uncommitted changes then show me compiler warnings here”.
Choose **Open** or enable automatic navigation. Source Control and Problems
open in the same window. In Chrome or Edge, try “Which tab is using the
most memory here?” to open the browser's Task Manager.

**Reuse verified requests.** The Quick bar remembers up to 12 matches
in one window. Combine earlier descriptions with **then**. Only new steps
need local AI. [Try it in VS Code](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md#type-in-the-quick-bar).

**Ask from the window you're using.** Enable the voice shortcut in
Ask. In Excel, hold **Ctrl + left Alt + Space**, release the keys and
wait for **Listening**. Say **Open freeze panes here**. Choose **Open**
or enable automatic navigation in Ask. The assistant opens the menu
in the same window and leaves the formatting to you.

Try **Open margins here** in Word, **Open animations here** in PowerPoint
or **Open board setup here** in KiCad. [See all 25 destinations](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md#open-a-tool-in-the-window-you-are-using)
and [what we tested](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/benchmarks.md#windows-02270-voice-shortcuts-for-editors).

**Choose a local model.** In **Settings**, open **Models** and select
**Test installed**. Compare load time and warm response time for each
model that passed. Keep the recommended order or choose **Prefer fastest**,
save and restart. If you need a model, review the download size before
choosing **Download**. [Set up local AI](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md#set-up-local-ai-on-windows).

![Windows Settings after testing two local models and skipping one over budget](docs/settings-models.png)

**Use the keyboard instead.** Turn off the voice shortcut first.
In **Ask**, leave the window picker empty and select **Quick bar**.
In the app you want to use, hold **Ctrl + left Alt + Space** until the
bar appears. Release the keys, type your request and press **Enter** to
open the highlighted tool. Press **Esc** to cancel.

**Find a passage in another tab.** In Chrome or Edge, try
`Find "action items" in the Meeting Notes tab`. The assistant switches
tabs in that window and underlines the match. Press the shortcut again
and type **Find next match**. To go back, type **Undo tab switch** and
click the result. This works without a language model.

![Windows Quick bar offering to switch tabs and find a phrase](docs/quick-bar-find.png)

[Tab and page shortcuts](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md#find-a-tab-or-phrase-in-the-current-window) |
[See the Chrome and Edge tests](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/benchmarks.md#windows-02250-tab-and-page-shortcuts)

![Quick bar showing the path to Freeze Panes in Excel](docs/quick-bar-excel.png)

In Word, Excel, PowerPoint or the KiCad PCB and Schematic editors,
request one tool or menu at a time. You choose what to apply in the
menu. In Chrome, Edge or VS Code, combine up to three destinations.
Try **history then downloads then extensions** in Chrome or
**git then errors** in VS Code. Built-in requests need no model.

[Set up optional local AI and automatic opening](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md#type-in-the-quick-bar) ·
[See which paths were tested](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/benchmarks.md#windows-02230-quick-bar-in-more-editors)

**Solve a Sudoku in the current window.** Ask to **Open Sudoku in
Chrome** or **Open Sudoku in Edge** for an offline board. Bring up
Quick bar in that window, type **Solve Sudoku** and click the result.
The assistant fills the blanks and verifies the solution. Try **Sudoku
hint** for one suggestion or **Undo Sudoku** to restore the original
entries. Undo always needs a click.

![Windows Quick bar asking for approval to fill Sudoku cells in Chrome](docs/quick-bar-sudoku.png)

[Try the keyboard and voice controls](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/setup.md#solve-sudoku-in-the-current-window) |
[See the two-window tests](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.235.0/docs/benchmarks.md#windows-02240-sudoku-shortcuts)

**Windows 0.218.0 preview** · A gentle, steady mint light behind the
arrow and two small sparkles ✨ identify the assistant. Your Windows
pointer stays unchanged. Try **Settings → Cursor & overlays → Preview
glide** or **Preview drawing**. Choose **Instant** to skip motion.

![Close-up of the assistant pointer gliding between three sample controls](docs/cursor-detail.gif)

[Watch the pointer draw on a sample audio panel](docs/guide-travel.gif) or
[compare light and dark backgrounds](docs/mint-halo.png).

**Continue from an open menu.** Moving the mouse or pressing **Esc**
stops navigation. If **More tools** is still open in Chrome or Edge,
make a fresh request in **Ask** for Task Manager. The assistant checks
the open menu and selects the matching command. It leaves an unrelated
submenu alone. [How menu checks work](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#continue-from-an-open-browser-menu).

**Check a setting by voice.** In **Ask → Pick window**, select Chrome
or VS Code. Choose **Voice → Listen once** for each turn.

| App | Ask | Follow up within two minutes |
| --- | --- | --- |
| Chrome | Is the Home button on? | Turn it on |
| VS Code | Is the minimap on? | Turn it off |

Keep the same window selected. Review the proposed setting and click
**Apply change** to save it. Voice alone cannot approve a change.
[See all seven settings and how to undo a change](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#ask-about-a-display-setting).

| Try asking | What to expect |
| --- | --- |
| Turn on Word Wrap in the menu | Pick a trusted Windows app with standard WPF menus. Check the current value before choosing **Apply change**. [Review undo](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#change-a-display-option-in-a-menu) is available for two minutes after a verified change. |
| Find the section about getting my money back on this page in Chrome | With local AI enabled, the assistant can match [a topic to a heading](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#find-a-section-by-topic) such as **Refund policy**. Check the suggested match. |
| Show the bookmarks bar and the Home button | Pick a Chrome window and review [both preferences](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#change-chrome-appearance) together. Keep the settings tab open for undo. |

**Read a setting** · Ask **Is Memory Saver on in Chrome?** and follow up
with **What about Energy Saver?** The assistant opens the settings page
and checks the switches without changing them. You can also use
**App guide → Tools → Read** to [check a Chrome setting](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#read-chrome-switches).

With PowerToys running in the tray, try **Where can I remap a key in
PowerToys?** This experimental feature targets Keyboard Manager.
[Requirements and test limits](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#open-a-powertoys-page).

The cursor keeps its position as the check mark appears, then fades away.
[Watch a simulated task in the Windows renderer](docs/task-motion.gif).

<details>
<summary>More supported requests and cursor examples</summary>

**In 0.199.0** The pointer keeps a steady angle when it draws near the
edge of your screen. [Watch it circle a control](docs/edge-motion.gif).
It also carries its speed through quick menu turns.

**In 0.197.0** The assistant can find a menu even when it has never
seen the app’s layout. In **Ask → Pick window**, select a trusted Windows
app. Use **Preview** to check a request, or turn on automatic navigation
for that connection. Move your mouse or press **Esc** to interrupt.

| Try asking | What the assistant does |
| --- | --- |
| Where is the Dark Mode option? | Opens the matching [WPF submenu](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#open-a-menu-in-a-picked-windows-app) and verifies the option without changing your theme. |
| Open app preferences | Finds the [settings command](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#open-a-nested-settings-page) in supported apps, including classic Windows apps with app-specific menu headings. |
| Open preferences and find the buffer size | Opens the page without editing the value. On supported WPF toolbars, a gear button needs a matching accessibility ID and help text. |
| Open the Playback tab | If a Windows app draws its own tabs, choose **Open with OCR** to read unnamed tab headers locally and verify the selected tab. |
| Where can I make the text bigger? | Opens Preferences and locates the size control in supported dialogs. |
| Open that menu again | Rechecks the last verified WPF path in the same window for up to two minutes. |

These requests work without a language model. Unfamiliar menu labels
stay inside the Windows helper. You can also draw arrows, circles and
text with **Draw on screen**.

![Assistant cursor at normal speed with pauses between steps](docs/cursor-live.gif)

The Windows renderer draws this sample menu at normal speed.
Watch how the arrow leaves the menu button, turns and settles on
**Task manager**. Your own Windows pointer stays unchanged.

**In 0.196.0** In **Ask**, pick a supported Windows app and try
**Where can I make the text bigger?** The assistant opens Preferences
and finds the size control without changing it. With automatic navigation
enabled, the assistant can prepare while you speak. Common WPF submenus
open faster. [Try a settings request](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#find-a-setting-by-describing-it).

**In 0.195.0** Pick a trusted Windows app with a standard WPF menu
bar and ask **Which menu has Dark Mode?** Choose **Open menu**. The
assistant opens the menu and points to the option without changing
your theme. [See the menu guide](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#open-a-menu-in-a-picked-windows-app)
for voice commands and other labels.

Try **Open and solve Sudoku in Chrome** or name Edge. During rapid
moves the cursor glides between cells while a mint progress ring
stays beside the board. Use **Next Sudoku move** for one explanation
at a time.

**In 0.194.0** The assistant can find a menu without a complete path
and open more tools in the standalone KiCad 10 editors. Try these requests
in **Ask**. Choose **Open** or enable automatic navigation for this connection.

| Ask | What opens |
| --- | --- |
| Where are the footprint libraries in KiCad? | The Footprint Libraries manager in PCB Editor |
| Open the symbol browser in KiCad Schematic Editor | The Symbol Library Browser |
| Where is the Color Themes menu? | The matching submenu in a picked Windows app with a standard WPF menu bar |

The [KiCad commands](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#open-a-kicad-tool)
stop at the requested tool and leave your library tables alone.
Menu search checks common headings, closes dead ends and verifies the
open submenu. Say **Open that menu again** within two minutes to retrace
the path in the same window. These requests work without a language model.

**Assistant cursor** Two mint sparkles mark the pointer.
[Watch it turn as a submenu opens](docs/menu-redirect.gif). Choose **Instant** in Settings to skip animation.

**Find a passage.** Try **Find the last occurrence of action items in the meeting notes
tab in Chrome**, then **Find the previous one**. You can also use Edge.

**In 0.192.0** The mint and blue cursor stays in place as the label changes from listening to checking speech, thinking and showing task progress. Choose **Instant** in Settings for a still pointer.

**In 0.191.0** Say **Find action items in the meeting notes tab in Chrome** or **Find my latest FL Studio project across Documents and Downloads**. With automatic navigation enabled, you can repeat verified view requests in the same window for two minutes without another model call.

**In 0.190.0** Try **Find "shipping details" in the Orders tab in Chrome** or name Edge. If several tabs match, specify **the second Orders tab**. **Review undo** restores the previous tab when it still matches. The page keeps its scroll position.

The Windows pointer stays visible through each press. Its mint glow brightens in motion and settles as the pointer arrives. [Watch the animation](docs/cursor-live.gif).

**Cursor and models** · The mint sparkles respond to your voice and the arrow compresses on contact. Try **Find the second occurrence of "shipping details" on this page in Chrome** or name Edge. You can also solve a Sudoku image inside the app with **Solve here** and check model sizes in **Settings**.

**Browser search** · Type **Find "shipping details" on this page in Chrome**
or name Edge. The assistant searches accessible text locally and can scroll
to underline a match. Use **Open the find bar in Chrome** for the browser's
own search box. If actions keep stopping, try **Settings → Limits & safety →
Check input**. The check samples Windows input timestamps without recording
keys or pointer positions.

**Chrome shortcuts** · The mint cursor glides between verified menu targets.
A dot leads each caption, then pulses while the assistant waits.
Try **Where can I manage search engines in Chrome?** or **Where can I
customize fonts in Chrome?** The assistant opens the page and leaves
your settings unchanged.

**Settings memory** · Choose **Remember page order on this PC** after
finding a supported setting. The assistant can try the same tab first
after the app restarts and checks the control again before reporting success.
It also recognizes more application preferences menus. With Chrome and
VS Code running, try **Check popups in Chrome then if blocked open Search
in VS Code**. Stop now interrupts more Windows launch checks.

**App inspections** · Try **Open Chrome and show the top three tabs by memory**.
For a cross-app request, type **Open Chrome and show me where my downloaded
items land then start VS Code and inspect files with pending Git edits**.
Choose **Run plan** with local AI enabled. After both views are verified,
you can replay the plan in the same session without another model call.

The rounded black pointer keeps a thin white outline as it glides between controls.
A dot pulses beside the caption while the assistant waits.

**Tab rankings** · Try **Which three Chrome tabs use the most memory?**
or **Which three Edge tabs use the most CPU?** Ask shows up to three
readings with row numbers and process IDs. The cursor shows the first
result. No tabs are closed.

**VLC navigation** · Try **Where can I find the equalizer in VLC?**
With automatic navigation on, the assistant opens the dialog, selects
Audio Effects and verifies Equalizer. It can reach 11 effects pages
without a model and leaves the controls unchanged.

**Pick up after an interruption** · If you stop between supported apps,
choose **Review remaining steps** to see what hasn't started. Review
the destinations and choose **Open** to continue. Verified steps stay
out of the new request.

**Cursor motion** · A compact black pointer with a white edge glides
between controls. The mint glow brightens in motion and softens on
arrival. Standard and Fast adapt to quick submenu changes. Choose
**Slow** to follow the longer glide or **Instant** for a steady cursor.

**Conditional navigation** · With Chrome and VS Code running, try **Check
microphone permissions in Chrome then if blocked open Search in VS Code**.
The assistant reads the browser default and only switches apps if it matches.
Replay checks Chrome again. No permission is changed.

The cursor can also follow two nested settings submenus in supported
Windows apps and verify Settings or Keyboard Shortcuts in VS Code with
single or hidden tabs.

**Saved routines** · Choose between two saved routines based on free RAM, VRAM
or disk space. Try **If free RAM exceeds 8 GB, run routine Morning setup,
otherwise run routine Sound setup**. Review both paths before running.
Replay checks the available capacity again.

**Find a tab by its controls** · Pick a supported Windows desktop app and say
**Open the tab where Mute is checked**. The cursor checks the current tab
first, then looks through the others in order. It leaves the first match
open without changing any checkbox. Replay checks the live states again.

Try **How do I cap my frame rate?** or **Where can I adjust the audio
buffer length?** to find those settings with local AI off.

To check two named pages, ask **Compare the Mute
checkbox on the Playback and Recording tabs**. The cursor checks both
states and returns to the starting tab. Try **Where is hardware acceleration?**
to navigate graphics preferences without changing them. After a verified
AI lookup, choose **Remember** to reuse the topic on this PC.

Follow the rounded cursor and dark captions during menu
navigation. In a supported Preferences dialog opened by the assistant, try
**Now where is the sample rate?** The assistant checks the same dialog
before navigating and leaves the setting unchanged.

Ask **Check location and notification permissions in Chrome**.
The cursor reports both defaults without changing them. Saved checks read
the current values each time. Individual websites can have exceptions.

Try **Show me my latest screenshot from yesterday** to select it in File
Explorer. After stopping a Sudoku solve, ask **Resume Sudoku** and click
to continue. The assistant checks the window and all 81 cells first.

After interrupting a step-by-step Password Game opening in a picked window,
say or type **Finish puzzle opening**, then click **Finish opening**.
The agent replaces the verified partial entry in one edit and stops at
Rule 10 for human verification. Tested with offline puzzle fixtures.

![Listening, thinking and running in the Windows overlay](docs/cursor-activity.gif)

While you speak, the sparkles respond to your voice above
the **Listening** label. Press **Esc** to cancel. If recognition takes a moment,
**Checking speech** confirms that the microphone is off. The sparkles pulse while
the agent thinks, then a step counter shows progress. Choose **Instant**
in Settings to turn off the motion. This preview uses simulated microphone
levels and task states.

The mint sparkles gently pulse during longer waits. Try **Tour → Preview example → Start sample** to practice
stopping it with Esc. **Settings → Cursor & overlays** previews the
same pointer drawing a ring. [Compare the resting and moving pointer on light and dark backgrounds](docs/mint-halo.png).

Say **If free RAM exceeds eight gigabytes, run
routine Morning setup** after [saving a routine](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#save-and-run-a-routine).
Replay checks free memory again. You can also type a threshold for
free video memory (VRAM) or Windows drive space.

The cursor waits for slow desktop tabs and recognizes recording and
playback latency questions offline. After a verified app workflow ending
in File Explorer, you can change the filename and run the same app steps
with AI off. File selection still requires a manual review.

**Windows 0.167.0** · Ask **Which Chrome tabs are hogging RAM?** to
compare visible tabs in Chrome’s English Task Manager. Edge works too.
After a multi-app task, **Replay apps** previews the same comparison.
Choose **Run plan** to collect a fresh reading.

On the offline practice board, **Fix Sudoku mistakes** shows how many
entries need correcting. Click **Fix mistakes** to keep playing with
the blanks untouched. **Undo Sudoku** restores your original entries.

The cursor also waits for slow settings pages and looks for dedicated
playback and recording sections when finding audio controls.

**Windows 0.166.0** · Ask **How much video memory is free?** on a PC
with one supported NVIDIA GPU. Free and total VRAM appear beside the
cursor, and Ask estimates how much is available for local AI. RAM and
Windows drive space also work without a model.

Say **Show me my second newest screenshot** to select it in Explorer.
If two files tie for that spot, the assistant stops. Try **Open installed
apps** to visit one of ten new Settings pages. In Sudoku, the assistant
checks whether the original clues have a unique solution before filling cells.

**Chrome permissions** · Ask **Which sites can run JavaScript in Chrome?**
The cursor opens the matching page and leaves the settings unchanged.
You can also ask which sites can show images or pop-ups. Chrome may
show site names on screen. The assistant leaves the site list unread.

Cursor captions now appear earlier on short menu moves. On the offline
Sudoku board, **Sudoku hint** can trace an XY-chain to explain why a
digit can be ruled out.

**Audio settings** · In **Ask**, pick a supported audio settings window
and ask **Where can I reduce audio latency?** The cursor finds buffer
settings without loading a model. Try **Where are my sample rate and
buffer size?** to locate both controls without changing their values.

Cursor captions now move beside wide menu rows when space allows.
For unfamiliar voice commands, turn on **Prepare AI while I speak**
in **Settings → Connection**. Restart the app and enable local AI.
The model can load during speech recognition. This uses GPU memory
even for direct commands, so the option starts off.

**Return to a previous tool** · In **Ask**, leave the window unselected. Try
**Open Search in VS Code**, **Now open Extensions**, then **Now open
the previous view**. The assistant reopens Search in the same window.
Enable automatic navigation for hands-free follow-ups.

Ask **Where is my browsing history in Edge?** to open the full page.
History may be private, so check who can see your screen. The cursor
shows a rotating blue arc while a navigation step is taking time.
[See the Windows guide](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#return-to-the-previous-tool-windows-01660).

**Voice follow-ups** - In **Ask**, leave the window unselected and say
**Open Search in VS Code**, then **Now show me compiler warnings**.
Enable automatic navigation to open Problems hands-free.

For a description like **Now show me the files changed with Git**,
review the choices and choose **Open with AI**. Once the assistant
verifies the view, **Reuse views** can open it again in that window
with AI turned off. Enable automatic navigation to repeat the request
by voice or Enter for two minutes. Try **Now show me the files changed
with Git then open Output**. [Follow the Windows guide](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md#describe-the-next-view-in-the-same-app).

**More offline commands** - Start in **Ask** without a picked window. Say
**Open Search in VS Code**, then **Now open Extensions**. Or ask
**Which Chrome tab uses the most CPU?** and follow up with **What about
memory?** Keep the browser Task Manager open. Follow-ups recheck the
same window and expire after two minutes. No language model is needed.

The arrow presses down and releases with its tip fixed on the target. A green
check confirms a verified result. VS Code Settings and Keyboard Shortcuts
now work in a single visible editor tab strip as well as the default dialog.

**Cursor feedback** - The thinking indicator, progress and the verification
checkmark follow your animation speed. Voice prompts tell you when to
review a request in Ask without displaying the transcript by the cursor.

**Cursor activity** · Follow voice input, local AI activity and app
navigation beside your cursor. The mint sparkles respond to your voice while
listening. A progress ring shows which app is active during a sequence. Choose
**Instant** in **Cursor & overlays** for still indicators.

**On-screen drawing** · Watch the pointer circle a tab, draw an arrow
and underline a date. These sample notes use the Windows renderer.

![The assistant marks three items on a sample project page](docs/cursor-captions.gif)

**Check Chrome defaults** · With one English Chrome window open, ask
**Check camera and microphone permissions in Chrome**. The assistant
opens both pages and reports the defaults without changing them.
Individual sites may have exceptions.

**Find a tool** · In **Ask**, leave the window unselected and open
**App guide → Tools**. Search 205 destinations by app or task. Try
`VS Code git`, then choose **Preview** to review the command or **Open**
to jump to Source Control. Windows Settings opens directly. Other apps
must be running unless you allow startup in Ask.

| Try this in Ask | What the assistant does |
| --- | --- |
| "Which Chrome tabs use the most CPU and memory?" | Compares both columns in a single view of the English browser Task Manager. Edge also works. |
| "What is my buffer length in Audacity?" | Checks buffer length and both sample rates in Audio Settings without editing them. |
| "Where is my browsing history in Chrome?" | Opens Chrome History without opening any entries. Your history will be visible on screen. |
| "Open favorites in Edge" | Opens the full Favorites page and checks the destination. |
| "Open Chrome to investigate missing downloads then select the newest PDF in Downloads" | Checks history and download settings, then selects the PDF in File Explorer. |
| “Which Chrome tab uses the most CPU?” | Compares visible tab readings in Chrome or Edge and shows the result beside the cursor. |
| “Which Chrome tab uses the most memory?” | Compares visible tabs in Chrome’s English Task Manager and reports the row, memory use and process ID. Edge also works. |
| “Open VS Code to prepare for code review then open Chrome to check tab RAM usage” | Opens Source Control and Problems, then checks tab memory in Chrome. |
| “Start VS Code then open Search then Problems” | Opens the editor and visits both views in order. |
| “Open Downloads in Chrome then select the newest PDF in Downloads” | Opens Chrome’s history, then selects the PDF in File Explorer without opening it. |
| “Find my latest FL Studio project” | Asks which folder to search, then selects the most recently modified FLP file. |
| “Show me my latest screenshot” | Selects the newest eligible image in your Windows Screenshots folder. |
| `Find the newest PDF matching "invoice" in Downloads` | Filters by filename and modification time without reading file contents. |
| “Where can I choose my speakers in Windows?” | Opens Sound settings and leaves the current device unchanged. |
| “Open and solve Sudoku in Chrome” | Opens the built-in offline puzzle, fills the blanks and checks every digit. |

For a single Sudoku clue, ask for a **Sudoku hint** on the practice board.
The cursor shows a digit and a reason without filling the cell.

For a visual hint, choose **Find controls** to point out a button. Use
**Draw on screen** to add arrows, circles or text and **Clear marks** to remove them.

## Follow a task from the cursor

Try “Open VS Code to prepare for code review then open Chrome to check
tab RAM usage”. The same pointer moves from the editor into the browser
as each tool opens. The pointer leaves your mouse in place. For instant
transitions, choose **Settings → Cursor & overlays → Instant**, save and restart.

![The pointer moves from the browser menu to More tools and Task manager](docs/menu-motion.gif)

The pointer turns smoothly near the screen edge and its mint halo softens
on arrival. A dot reveals each label as the pointer approaches.
This synthetic menu uses the Windows renderer. Movement is slowed four
times and captions pause for readability. In the app, a fast action
can finish before its caption appears. Watch the pointer [turn as a
submenu opens](docs/menu-redirect.gif).

When the second app covers the panel, the cursor shows the current step.
Move the mouse or press a key to interrupt. If you see **Check the result**,
return to **Ask** to see what the assistant could confirm.

![Windows progress badge showing Chrome, verified completion, an uncertain result and an interrupted sequence](docs/task-progress.png)

Ask “Which Chrome tab uses the most memory?” to see the result beside
the cursor. The badge shows a row in the browser’s Task Manager. If
the rows move, check the process ID in **Ask**. These examples use
synthetic values rendered by the Windows app.

![Cursor showing the highest visible tab memory and a tie](docs/task-memory.png)

You can follow up with "Which Chrome tab uses the most CPU?" while the
same Task Manager is open. The reading is a snapshot. The cursor flags
missing counters when a comparison is incomplete.

![Windows CPU result and unavailable reading on a synthetic background](docs/task-cpu.png)

To answer a folder question by voice, open **Ask → Voice** and check
**Listen again once if a file request needs a folder**. Say “Find my latest
FL Studio project”. When the cursor asks **Which folder?**, say “in Documents”.
Without this option you can choose a folder on screen. The extra listening
window is off by default and applies to one request.

![The cursor waits for a wake phrase, listens for a command and prompts for a folder](docs/voice-prompts.png)

Both previews use the Windows renderer with simulated input.

</details>

## Screenshots

![Chrome in 0.177.0 with More tools open and the pointer beside Task manager](docs/chrome-task-menu.png)

The Windows assistant heard a synthetic voice request, opened **More tools**
and selected **Task manager**. The test verified that the Task Manager window
opened. This frame combines the real Chrome menu and assistant overlay from
a blank test profile. The banner is from the test's network restriction.

These two captures show the **Ask** panel after real Windows runs with
disposable Chrome profiles. Select either screenshot to enlarge it.

| Opening Chrome’s Task Manager | Solving the offline Sudoku board |
| --- | --- |
| [![Ask shows the Chrome request and the result “Browser Task Manager — Verified open.”](docs/ask-chrome.png)](docs/ask-chrome.png) | [![Ask reports 51 cells filled and all 81 verified, with Review undo available](docs/ask-sudoku.png)](docs/ask-sudoku.png) |
| The assistant followed Chrome’s menu and verified the window opened. | It filled 51 blanks and checked all 81 cells. **Review undo** lets you restore the starting board. |

**Try it yourself** in the Windows preview

1. Open Chrome. In **Ask**, type “Where is the Browser task manager in Google Chrome?”
2. Choose **Preview** to review the steps, then **Open in Chrome** to run them.
3. Look for **Verified open** in the result. To interrupt navigation, move the mouse or press a key.

## Settings

Open **Settings** in the top bar. Under **Cursor & overlays**, choose a speed
and select **Preview drawing** to see the guide circle a sample button. Choose
**Instant** to skip the animation. The same page lets you turn off
**Show task progress by the cursor**. Select **Save settings** and restart the app
to apply changes.

![Dark settings panel showing the four cursor speeds and a blue circle around the sample Print button](docs/settings-overlays.png)

| Settings page | What you can change |
| --- | --- |
| **Voice** | Change “Hey cursor”, adjust the pause after speech and choose Windows speech or Vosk. The microphone starts off. Use **Voice → Arm wake phrase** in the main panel to listen. Moving the mouse pauses automatic execution so you can review the request. |
| **Connection** | Configure the local Ollama connection for optional AI features. |
| **Models** | Set your preferred models for routing, visual recognition and planning. |
| **Limits & safety** | Adjust memory limits, timeouts and interruption controls. |
| **Installation** | Find local AI setup and installation management options. |

For hands-free navigation, enable **Open tools, tabs, folders or Settings on
Enter or voice** in **Ask**. Starting apps, visiting sites and filling Sudoku
each have a separate checkbox. See the [Windows setup guide](https://github.com/ayushchinmay/Open-Computer-Use/blob/v0.218.0/docs/setup.md) for details.

## SkyFall diagnostics on main

Slice 0 discovers and tests local inference roles and exercises desktop action safeguards
against immutable fixtures. It issues no desktop input. A successful model probe gives
evidence for one small structured request. It does not establish grounding accuracy,
end-to-end cursor latency or a performance lead over Freefall.

## Run from the repository root

Use Python 3.11+ and Git. Source execution has no third-party dependencies.

```sh
python -m unittest discover -s tests -v
python -m skyfall doctor
python -m skyfall doctor --probe
python -m skyfall
```

The last two commands run the same full startup sweep. Run either one. The bare
`doctor` command only lists installed policy matches. For the `skyfall` executable,
install into a development environment with setuptools 68+ and wheel already available.

```sh
python -m pip install --no-index --no-build-isolation --no-deps -e .
skyfall doctor --probe --packet
```

Run from the checkout so `config.yaml` and the output location are unambiguous.
Use `--config config.local.yaml` for private overrides. The parser accepts JSON syntax
within YAML 1.2. Use double quotes and omit YAML comments and anchors.

### Dedicated Ollama process

Use an idle local daemon with no other clients. For an isolated session start Ollama
in a separate terminal with the following process settings. Leave an existing shared
service alone. If the port is occupied, choose an unused loopback port in both the
environment and a private config copy.

PowerShell

```powershell
$env:OLLAMA_HOST = "127.0.0.1:11434"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
$env:OLLAMA_NO_CLOUD = "1"
ollama serve
```

Linux

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_NO_CLOUD=1 ollama serve
```

See the [Ollama service settings](https://docs.ollama.com/faq). SkyFall cannot
enforce these settings on a separately managed daemon. Keep other inference processes
off the GPU. Use Ctrl+C in the dedicated terminal when finished.

### Selection and artifacts

1. Read [installed tags](https://docs.ollama.com/api/tags). Match exact configured
   tags by rank, skip absent ones and reject cloud, non-completion or unsuitable vision
   models. The same tag may qualify separately for two roles.
2. Unless explicitly enabled, nothing is downloaded. `skyfall doctor --probe --pull`
   or `ollama.auto_pull=true` permits a [pull](https://docs.ollama.com/api/pull)
   of just the first candidate of each empty, allowed role. Refresh inventory after
   success. A shared tag is attempted once per sweep. The planner disallows pulls
   by default. A slow or unsuitable installed tag does not authorize a download.
3. Hold a checkout-wide process lock. Require an empty [running model list](https://docs.ollama.com/api/ps)
   before each load. Send two [structured requests](https://docs.ollama.com/api/generate)
   with explicit `options.num_ctx`, bounded `keep_alive`, no streaming, and a 32-token cap.
   Both replies must be exactly the JSON object `{"ok":true}` after decoding.
   The vision test adds a synthetic 64 × 64 PNG. It never captures a screen.
4. Verify requested context and residency after each response. The first passing
   rank wins, even if a lower rank is faster. Unload with an empty prompt and
   `keep_alive=0` in a cleanup handler, including on failures. Wait for empty
   residency before proceeding. Abort on a busy daemon or uncertain eviction.
5. Write `artifacts/runs/<UTC>-<id>/run.jsonl` and a per-run packet. Only `--packet`
   also updates [the review copy](artifacts/critic_packet.md). Review it before
   committing or sharing. There is no automatic ChatGPT submission.

| Role | Eligibility and intended use |
| --- | --- |
| `reflex_router` | Under 1,000 ms warm, full reported GPU residency and 512 MiB nominal reserve. Future work will route UIA, AT-SPI, shortcuts and allowlisted CLI intents. |
| `roi_grounder` | Vision capability, full reported GPU residency and the same reserve. Real use requires a missed accessibility and shortcut lookup and an approved crop. Evict at turn end. |
| `planner_critic` | Offline planning, verification and failure review only. Request CPU placement with `num_gpu=0`, verify zero reported GPU bytes and cap planned residency at 24 GiB. No live cursor or remote invocation. |

Each probe logs `candidate`, `rank`, `selected_model`, `schema_ok`, `num_ctx` and timing.
`cold_ms` measures the first generation round trip from empty residency.
`load_ms` converts that reply's server-reported nanoseconds to milliseconds.
`probe_ms` measures a repeated warm round trip, which may benefit from prompt caching.
`vram_spill` compares reported GPU bytes with total resident bytes. It is expected
to be true for CPU-only planning. A null measurement means unavailable.
Model size on disk and reported residency can differ substantially. This is a
screening test, with no percentile or real-action latency claim.

Exit code 0 means a completed sweep, inventory or lab run. Code 1 means some roles
are unavailable. Code 2 indicates a blocked operation, failed diagnostic or invalid
arguments. A missing role stays unset. There is no implicit cloud fallback.

## Repository map

```text
.
├── .gitattributes, .gitignore
├── .githooks/
│   ├── commit-msg
│   ├── pre-commit
│   └── pre-push
├── README.md
├── config.yaml
├── pyproject.toml
├── skyfall/
│   ├── __init__.py, __main__.py, cli.py
│   ├── config.py, ollama.py, probe.py
│   ├── action.schema.json, safety.py, lab.py
│   └── audit.py
├── docs/
│   ├── boundaries.md
│   └── workflow.md
├── tests/
│   ├── test_cli.py
│   ├── test_probes.py
│   └── test_safety.py
└── artifacts/
    ├── critic_packet.md
    └── runs/                 (private, ignored)
```

Read [assumptions, permissions and open risks](docs/boundaries.md) before enabling
any new adapter. See [offline initialization, lab and remote workflow](docs/workflow.md)
for branch rules and repeatable tests. A project license remains to be chosen
before open-source publication.
