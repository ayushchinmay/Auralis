# Open Computer Use

**Windows development preview.** The download below is 0.238.0. In hands-on
testing, that version cancelled a spoken Paint launch and its Quick bar
required a supported foreground window. It is not a general desktop agent.

The 0.243.0 development build opens a floating text and microphone bar.
Click the mic and say **Open Paint**, then **Draw a house**. Or say **Hey cursor,
open Paint** to start hands-free. Speech stays local while the bar is visible,
including when another app has focus. After 90 seconds idle, the wake phrase
is required again. Click the lit mic, say **Stop listening** during a conversation,
or press Esc in the idle bar to mute. The left gear opens settings and exit.
On a clean development checkout the
speech pack must be prepared separately. The Windows EXE build includes it.
The bar uses a local Ollama model to plan against running app names. Try
**Bring my browser back**, **Switch to Paint**, or **Close Paint**. Close
requests leave save prompts for you. Paint uses the model's geometric plan
and the real Pencil tool. Expect rough monochrome sketches. The model can
misinterpret instructions. Free-form Notepad dictation is still unsupported.
See the
[hands-on review and test coverage](docs/windows-product-audit.md).

## Previous Windows build

[![Download Open Computer Use for Windows x64](docs/download-windows.svg)](https://github.com/ayushchinmay/Open-Computer-Use/releases/download/v0.238.0/Open-Computer-Use-0.238.0-Windows-x64-Setup.exe)

[Release notes and checksum](https://github.com/ayushchinmay/Open-Computer-Use/releases/tag/v0.238.0) ·
Unsigned Windows preview. Keep Windows protections enabled.

Double-click the installer, choose **Install**, then **Launch**. Python is included.
Leave **Add a Start menu shortcut for this account** checked to reopen it from
Windows Search. For updates, go to **Settings → Installation → Open GitHub Releases**.
Close the panel and choose **Update** in the new installer.
The first-run tour lets you practice stopping a simulated task. On its last
page, choose **Check local AI** to test installed Ollama models, then
**Enable local AI in Ask**. Model downloads are optional and show their
estimated size first. Select **Tour** to replay the lesson anytime.

Open Computer Use is a local desktop assistant for **Windows x64**. Type or say
“Where is the Task Manager in Chrome?” and it can open the menu, select
Task Manager and check that the window appeared. Built-in tasks like this
work without a language model.

**Find a GitHub repository.** In Ask, type “Search GitHub for drawing tools
then open the repository containing canvas in Edge”. Review the query and
choose **Search and open**. The assistant checks visible repository links
and opens one matching repository in a new tab. This workflow was tested
on local replicas of search pages. Live GitHub layouts may differ.

**Change a display setting.** Pick a window with a standard Windows WPF
menu and try “Wrap long lines” or “Hide Sidebar in this window”.
Ask shows the actual menu label and current value before you apply the
change. Use **Review undo** to restore the previous value.

**Open tools in a specific window.** In Ask, type “Switch to Chrome window
titled Project Atlas then open Downloads”. Use words from the active tab
title. With one VS Code window, try “Switch to VS Code then open Explorer
then open Source Control”. Type window titles and multi-tool requests.
For a single tool, try saying “Switch to Chrome then open Extensions”.

**Let the assistant find the app.** With Chrome and VS Code running, type
“Open Extensions in my browser then open Problems”. If both browsers are
open, name your preference with “Open Downloads in Edge or Chrome”.
The assistant checks running windows before moving the cursor.

**Describe the result you want.** With local AI enabled and Chrome and
VS Code running, try “Where can I change the folder for downloads in a
running app then show me files with pending Git edits?” The assistant
opens Chrome’s download settings and VS Code’s Source Control view.
If several apps offer the same tool, choose one in Ask to continue.
This preview supports [specific Windows workflows](docs/setup.md).
It cannot operate every application or solve arbitrary browser games.

**Keep local AI ready between requests.** In **Settings → Limits & safety**,
choose **3m · Faster follow-ups**, save and restart. This keeps the routing
model in GPU memory longer. The default remains 30 seconds. Choose
**Release** in Ask to free it sooner.

[Install on Windows](#install-configure-and-maintain-open-computer-use) ·
[Features](#features) · [Screenshots](#screenshots) · [Settings](#settings) ·
[Run from source](#run-from-the-repository-root)

## Features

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

**Describe what you need.** Turn on the voice shortcut in Ask. In VS Code,
hold **Ctrl + left Alt + Space**, release, and wait for **Listening**.
Say “Show me my uncommitted changes then show me compiler warnings here”.
Choose **Open** or enable automatic navigation. The assistant opens Source
Control and Problems in that window. In Chrome or Edge, try “Which tab is
using the most memory here?” to open the browser's Task Manager.

**Reuse earlier requests.** Quick bar remembers up to 12 verified matches
in the same window. Combine descriptions with **then** and only new steps
need local AI. [Try it in VS Code](docs/setup.md#type-in-the-quick-bar).

**Open tools by voice in the current window.** In the
[0.238.0 Windows preview](https://github.com/ayushchinmay/Open-Computer-Use/releases/download/v0.238.0/Open-Computer-Use-0.238.0-Windows-x64-Setup.exe),
turn on the voice shortcut in Ask. Start in Excel,
hold **Ctrl + left Alt + Space**, release the keys and wait for
**Listening · Excel**. Say “Open freeze panes here.” The assistant opens
the menu and leaves the choice of rows or columns to you. Choose **Open**
in the prompt, or enable automatic navigation in Ask. Try the same
shortcut in Word, PowerPoint or KiCad.
[See supported commands](docs/setup.md#open-a-tool-in-the-window-you-are-using).

**Choose a local model.** Available in the 0.238.0 preview.
Open **Settings → Models → Test installed**. See which models fit,
how long they take to load, and how fast they answer a small sample.
If none are installed, review the suggested download before starting it.
You can keep the recommended order or put the fastest passing model first.
[Set up local AI](docs/setup.md#set-up-local-ai-on-windows).

![Windows Settings after testing the installed models on a 6 GiB GPU](docs/settings-models.png)

**Quick bar** · In Ask, leave the window
picker empty and choose **Quick bar**. In the app you want to use,
hold **Ctrl + left Alt + Space** until the bar appears. Release the keys,
type a request and press **Enter** on the highlighted destination.

**Find a passage in another tab.** In Chrome or Edge, try
`Find "action items" in the Meeting Notes tab`. The assistant switches
tabs in the same window, scrolls to the passage if needed and underlines
the match. Press the shortcut again and type **Find next match**.
To switch back, type **Undo tab switch** and click the result.

![Windows Quick bar offering to switch tabs and find a phrase](docs/quick-bar-find.png)

[More tab and page examples](docs/setup.md#find-a-tab-or-phrase-in-the-current-window)

![Quick bar showing the path to the Freeze Panes menu in Excel](docs/quick-bar-excel.png)

In Word, Excel, PowerPoint and the KiCad PCB and Schematic editors,
choose a single menu or tool. You can open a gallery and decide what
to apply yourself. In Chrome, Edge and VS Code, combine up to three
destinations. Try **history then downloads then extensions** in Chrome
or **git then errors** in VS Code. These work without a microphone or model.

If you don't know the tool names, enable **Use local AI for unfamiliar
phrases** in Ask. Describe what you need in the Quick bar. By default
you can review the destinations before opening them. Turn on automatic
opening in Ask for **Find and open with local AI**. The assistant checks
each view in the original window before moving on.

![Quick bar proposing Source Control and Problems in VS Code](docs/quick-bar-plan.png)

**Solve a puzzle in the current window.** Try **Open Sudoku in Chrome**
in Ask to start an offline board. In that window, bring up Quick bar,
type **Solve Sudoku** and click the result. The assistant fills the
blanks and checks the solution. Type **Undo Sudoku** and click to restore
the original entries. **Sudoku hint** explains one move without editing.

![The Windows Quick bar awaiting approval to fill empty Sudoku cells](docs/quick-bar-sudoku.png)

[Download the unsigned 0.238.0 Windows preview](https://github.com/ayushchinmay/Open-Computer-Use/releases/download/v0.238.0/Open-Computer-Use-0.238.0-Windows-x64-Setup.exe) ·
[Quick bar instructions](docs/setup.md#type-in-the-quick-bar) ·
[Sudoku controls](docs/setup.md#solve-sudoku-in-the-current-window) ·
[See a three-step request](docs/quick-bar-three.png)

**Voice shortcut** · Turn off Quick bar first. In Ask, leave the window
picker empty and choose **Voice → Enable Ctrl+Alt+Space for this session**.
In Chrome, hold **Ctrl + left Alt + Space** until the prompt appears.
Release the keys, wait for **Listening** and say “Where are my downloads
in this browser?” It stays with that window even when you have two open.
Try “Open Source Control then open Problems here” in VS Code.

Choose **Open** in the prompt, or enable automatic navigation in Ask.
Press **Esc** to cancel. Live key delivery and microphone capture still
need testing on an interactive desktop.
[See the controls](docs/voice-card.png) · [Setup and limitations](docs/setup.md#ask-from-another-app)

![Confirm opening Downloads in the original Chrome window](docs/voice-here.png)

**Windows 0.218.0 preview** · If you stop a browser action with the menu
still open, you can [ask again from that menu](docs/setup.md#continue-from-an-open-browser-menu).
Chrome and Edge can continue from **More tools** to Task Manager.
An unrelated submenu stays untouched. You can also ask **Is my minimap
enabled?** in a picked VS Code window and follow up with **Switch it off**.
Review the setting before applying the change.

**Cursor and overlays** · The assistant pointer has
a rounded white edge, a faint steady mint backlight and two small sparkles.
Try **Settings → Cursor & overlays → Preview glide**. The sample stays inside
Settings. [Watch a menu at normal speed](docs/cursor-live.gif) or
[compare light and dark backgrounds](docs/mint-halo.png).

![Close-up of the Windows pointer moving between three sample drawing tools](docs/cursor-detail.gif)

Choose **Apply change** to confirm a preference change. The assistant
rechecks the control and verifies the change. [Try all seven Chrome and
VS Code settings](docs/setup.md#ask-about-a-display-setting).

<details>
<summary>Earlier previews and more examples</summary>

**Windows 0.216.0 development preview** · In a trusted WPF editor,
say **Wrap long lines**. Ask checks for Word Wrap or Soft Wrap and
shows the exact option for approval. You can also ask **Is Word Wrap
on?** and follow up with **Turn it on**. The assistant rechecks the
same row, even if the menu closed. [Try the voice commands and Undo](docs/setup.md#change-a-display-option-in-a-menu).

**Windows 0.215.0 development preview** · Captions fade in as the
pointer lands after a long glide. Try **Settings → Cursor & overlays →
Preview glide** to see the updated pacing. When a trusted WPF editor
closes its menus after you apply Word Wrap, the assistant can now
[reopen the same path to verify the change](docs/setup.md#change-a-display-option-in-a-menu).
It never repeats the toggle.

**Windows 0.214.0 development preview** · Try **Open Python docs then
follow Tutorial then find Control flow in Chrome**. If a matching link
is below the fold, the assistant can scroll to it and verify its position
before continuing. [See the limits](docs/setup.md#follow-documentation-links).

**Windows 0.213.0 preview** · Two small sparkles and a soft mint light
mark the assistant pointer. If the target changes during the first glide,
the pointer carries its speed into the turn. Try **Settings → Cursor &
overlays → Preview glide** or **Preview drawing**. Both stay inside Settings.
[See a close-up](docs/cursor-detail.gif) or [compare light and dark backgrounds](docs/mint-halo.png).

**Windows 0.212.0 preview** · Pick a trusted WPF app and say **Turn
on Word Wrap in the menu**. The assistant finds the option and reads
its checkmark. If it’s off, choose **Apply change**. The assistant
reopens the same menu, changes the checkmark once and verifies it.
[See all nine display options and how to undo](docs/setup.md#change-a-display-option-in-a-menu).

**Windows 0.211.0 preview** · Enable **Use local AI for unfamiliar phrases**
and try **Find the section about getting my money back on this page in
Chrome**. The assistant can scroll to **Refund policy** and underline
the heading. Only your description goes to the model. If two headings
match, it stops. [Try a topic in an open tab](docs/setup.md#find-a-section-by-topic).

The mint sparkles stay beside the pointer. When a target changes
mid-drawing, the cursor now turns from the moving pen tip. Page underlines
take the time spent checking and drawing the last frame into account.

**Windows 0.210.0 preview** · Say or type **Go to the installation section
on this page in Chrome**. Open Computer Use checks for an exact heading,
scrolls to it and verifies that it stayed in view. A link with the same
text in the table of contents won’t stop the search. You can also
[choose a section in another open tab](docs/setup.md#go-to-a-section-in-chrome-or-edge).

**Windows 0.209.0 preview** · Two small mint sparkles identify the
assistant’s pointer. It glides between controls, then draws a circle,
arrow or underline. Your Windows pointer stays unchanged. Open **Settings →
Cursor & overlays** to try **Preview glide** or **Preview drawing**.

![The assistant moves from Output to Buffer size, draws a circle, then underlines the sample rate](docs/guide-travel.gif)

This animation uses the Windows renderer at Standard speed on a simulated
audio panel. [See a close-up of the sparkles](docs/cursor-detail.gif)
or [watch a menu change mid-glide](docs/menu-redirect.gif).

**Windows 0.208.0 preview** · In a picked app, try **Compare the Mute
checkbox on the Playback and Recording tabs**. If Windows can’t read
the tab labels, choose **Open with OCR** when offered. The assistant
reads the headings locally, checks both settings through accessibility
and returns to the starting tab. [See supported tab layouts and examples](docs/setup.md#when-an-app-draws-its-own-tab-labels).

**Windows 0.206.0 preview** · [Find a painted button](#find-a-painted-label-on-windows)
without reloading a compatible model. After you approve a crop and Windows
OCR misses, the app can check the model already prepared for routing,
read the labels and unload it before pointing out the match.

**Windows 0.205.0 preview** · With local AI enabled, pick a trusted WPF window in **Ask** and try
**Which menu keeps long lines inside the editor?** Open Computer Use
can find **Soft Wrap** even if you don't know the label.
It can also [read the checkmark](docs/setup.md#read-a-menu-checkmark)
without changing the option.

**Windows 0.204.0 preview** · In **Ask → Pick window**, choose Chrome.
Try **Show the bookmarks bar and the Home button**. Review the two
settings and click **Apply 2 settings**. The assistant opens Appearance
once, changes only what needs changing and verifies the result. Keep
the tab open to [undo the changes together](docs/setup.md#change-chrome-appearance).

**Windows 0.202.0 preview** · Pick a trusted WPF app in **Ask** and try
**Open preferences and find the buffer size**. The assistant can
[search unfamiliar menus](docs/setup.md#find-preferences-under-unfamiliar-headings),
back out of a dead end and verify the settings page. It can also reuse
the open Task Manager in Chrome and Edge for faster tab reports.

**Windows 0.201.0 preview** · The assistant has a rounded dark pointer
with two mint sparkles and a soft shadow. It glides through menu changes
and slows down as it lands. [Watch the normal-speed demo](docs/cursor-live.gif)
or try **Settings → Cursor & overlays → Preview glide**.

Ask “Does Chrome pause unused tabs to free up
RAM and use my GPU?” with local AI enabled. The assistant opens Performance
and System, then reports the live Memory Saver and Graphics acceleration
settings. It leaves both switches unchanged.
[Try a question in Ask](docs/setup.md#describe-what-chrome-does).

Try **If Memory Saver is off in Chrome, show the top three Chrome tabs by
memory.** The assistant checks the switch first. When it’s off, it opens
Chrome’s Task Manager and reads the visible rows. [Replaying the request
checks the switch again](docs/setup.md#act-on-a-chrome-switch).

**New in Windows 0.200.0** · With PowerToys running in the tray, ask
“Where can I remap a key in PowerToys?” to open Keyboard Manager.
The cursor keeps its position as the check mark appears, then fades out.
[Setup and limits](docs/setup.md#open-a-powertoys-page) ·
[Watch the native overlay on a simulated task](docs/task-motion.gif).

Try **Is Memory Saver on in Chrome?** followed by **What about Energy Saver?**
The assistant opens the page and checks the switches without changing them.
[Read one or two Chrome settings](docs/setup.md#read-chrome-switches).

**In Windows 0.199.0** · Ask “Open the Playback tab” in a picked
app. If the app draws its own tab labels, **Open with OCR** can read
unnamed headers locally and select the matching Windows tab.
[Supported controls and permissions](docs/setup.md#find-a-tab-by-its-controls)

Try **Open preferences and find the buffer size** in a picked app.
On supported WPF toolbars the assistant can use a gear button when its
accessibility ID and help text agree. The pointer now keeps its direction
as it draws near a screen edge and glides through quick changes of target.

**In 0.198.0** A single mint sparkle marks the assistant cursor.
It glides between menu items, carries its speed through turns and settles
on the target. [Watch a sample menu](docs/cursor-live.gif) or try
**Settings → Cursor & overlays → Preview glide**. Your own mouse stays unchanged.

**In 0.197.0** Pick a trusted Windows app in **Ask** and try
**Where is the Dark Mode option?** The assistant can follow unfamiliar
WPF submenus and leave the option unchanged. In classic Windows apps,
**Open app preferences** can find an application-wide command under
app-specific headings. [Try the new menu requests](docs/setup.md#open-a-menu-in-a-picked-windows-app).

**In 0.196.0** Pick a supported Windows app in **Ask** and try
**Where can I make the text bigger?** The assistant opens Preferences
and finds the size control without changing it. With automatic navigation
enabled, it can prepare while you speak. Common WPF submenus open faster,
and the pointer’s faint mint glow and two sparkles ease into motion
after a pause. [Try a settings request](docs/setup.md#find-a-setting-by-describing-it).

**In 0.195.0** Ask **Which menu has Dark Mode?** in a picked WPF
app. The assistant opens the menu and checks the option without selecting
it. The cursor keeps moving through rapid changes of direction. During a
Sudoku solve, a progress ring stays beside the board.

**In 0.194.0** Try **Where are the footprint libraries in KiCad?**
to open the library manager in PCB Editor. In a trusted WPF app,
ask **Where is the Color Themes menu?** to find and open that menu
without giving its path. Neither request needs a language model.

**In 0.193.0** Two small sparkles and a faint mint glow identify the assistant as it glides between targets. Try **Open the Appearance submenu of View** in a picked WPF app, or **Find the last occurrence of action items in the meeting notes tab in Chrome**.

**In 0.192.0** The mint and blue cursor stays in place as the label changes from listening to checking speech, thinking and showing task progress. Choose **Instant** in Settings for a still pointer.

**In 0.191.0** Say **Find action items in the meeting notes tab in Chrome** or **Find my latest FL Studio project across Documents and Downloads**. With automatic navigation enabled, you can repeat verified view requests in the same window for two minutes without another model call.

**In 0.190.0** Try **Find "shipping details" in the Orders tab in Chrome** or name Edge. The Windows pointer now keeps its shape through each press, with a soft mint glow.

**In 0.189.0** · Try **Find "delivery time" after "international shipping" on this page in Chrome** or name Edge. For a Sudoku snip, choose **Convert > Paste and solve Sudoku** in Ask. Related settings searches reuse verified categories, and the app checks recent model memory use before reloading.

**Cursor and models** · The mint sparkles respond to your voice and the arrow compresses on contact. Try **Find the second occurrence of "shipping details" on this page in Chrome** or name Edge. You can also solve a Sudoku image inside the app with **Solve here** and check model sizes in **Settings**.

**Browser search** · Type **Find "shipping details" on this page in Chrome**
or name Edge. The cursor can scroll to the first matching passage and
underline it. During menu navigation the arrow stays visible as it lands.
If navigation keeps stopping, try **Settings → Limits & safety → Check input**.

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

The Windows cursor has a rounded shape, a white outline and mint sparkles.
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

**Cursor motion** · A rounded black pointer with a white edge glides
between controls. Its two mint sparkles brighten in motion and soften on
arrival. Choose **Instant** in Settings for a steady cursor.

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

![Assistant cursor at normal speed with pauses between steps](docs/cursor-live.gif)

This sample menu uses the Windows 0.207.0 preview. The tip and both
sparkles stay in place as the arrow presses down and releases. On
wide menu commands the pointer leaves room for the keyboard shortcut.
The sample pauses on each row. A live command can close a menu in a
few frames. [See the Chrome check](docs/benchmarks.md#assistant-cursor-on-windows).
Try **Tour → Preview example → Start sample** to practice
stopping it with Esc. **Settings → Cursor & overlays** previews the
same pointer drawing a ring. [Compare the resting and moving pointer on light and dark backgrounds](docs/mint-halo.png).

In Windows 0.199.0, the arrow keeps its direction while drawing
near a screen edge. [Watch it circle a control on a sample audio panel](docs/edge-motion.gif).

![Listening, thinking and running in the Windows overlay](docs/cursor-activity.gif)

The sparkles respond to your voice above the **Listening** label.
Press **Esc** to cancel. If recognition takes a moment,
**Checking speech** confirms that the microphone is off. The sparkles pulse while
the agent thinks, then a step counter shows progress. Choose **Instant**
in Settings to turn off the motion. This preview uses simulated microphone
levels and task states.

Say **If free RAM exceeds eight gigabytes, run
routine Morning setup** after [saving a routine](docs/setup.md#save-and-run-a-routine).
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

**Windows 0.166.0** · Say “How much video memory is free?” to see
the answer beside the cursor. Ask can also select your second newest
screenshot and open ten more Windows Settings pages. Sudoku now checks
whether the original clues have a unique solution before filling cells.

**Windows shortcuts** · Cursor captions move beside wide menu rows.
Ask **Where can I reduce audio latency?** in a supported settings window
to find the buffer controls without loading a model. For other requests,
try **Settings → Connection → Prepare AI while I speak**.

Say **Now open the previous view** to go
back to a verified tool. Try **Where is my browsing history in Edge?**
to open the full page. A rotating blue arc in the cursor caption shows
when navigation is still in progress.

Open Search in VS Code, then say
**Now show me compiler warnings** to open Problems. For less familiar
requests, review the local AI suggestion in Ask. You can reuse verified
views in the same window with AI turned off. In Windows 0.191.0,
you can repeat the app name too. Try **In VS Code, show me files
with pending edits**, then repeat it with **then open Output** and choose
**Reuse views**. With automatic navigation enabled, a verified repeat
can run on Enter or voice in the same window for two minutes. [Try a
spoken follow-up](docs/setup.md#describe-the-next-view-in-the-same-app).

After opening Search in VS Code, say
**Now open Extensions**. After checking Chrome tab CPU usage, ask
**What about memory?** The assistant rechecks the same window for up
to two minutes. The cursor briefly compresses as it lands.
A green check confirms a verified result.
Choose **Settings > Cursor & overlays > Instant** to skip animation.

</details>


| Try this in Ask | What happens |
| --- | --- |
| “Which Chrome tab uses the most memory?” | Compares visible tabs in Chrome’s English Task Manager and reports the row, memory use and process ID. Edge also works. |
| “Open VS Code to prepare for code review then open Chrome to check tab RAM usage” | Opens Source Control and Problems, then checks tab memory in Chrome. |
| “Start VS Code then open Search then Problems” | Opens the editor and visits both views in order. |
| “Select the newest PDF in Downloads” | Selects the file in Explorer and leaves it unopened. |
| “Where can I choose my speakers in Windows?” | Opens Sound settings and leaves the current device unchanged. |
| “Where can I reduce audio latency in Audacity?” | Opens **Edit → Preferences → Audio Settings** in a running English Audacity 3 window. |
| “Open and solve Sudoku in Chrome” | Opens the built-in offline board, fills the blanks and checks every digit. |

For visual help, use **Find controls** to point out a button or **Draw on screen**
to add text, arrows and circles. Save frequently used text in **Shortcuts**.

In the Windows preview, try [voice requests](docs/setup.md#ask-for-a-tool-by-describing-the-task)
such as “Show me my uncommitted changes in Visual Studio Code” or
“Where can I fix subtitle delay in VLC?” Both work without a language model.

## Screenshots

![Chrome in 0.177.0 with More tools open and the pointer beside Task manager](docs/chrome-task-menu.png)

The Windows assistant heard a synthetic voice request, opened **More tools**
and selected **Task manager**. The test verified that the Task Manager window
opened. This frame combines the real Chrome menu and assistant overlay from
a blank test profile. The banner is from the test's network restriction.

**Windows 0.166.0** · A separate pointer glides
between menu items and follows supported steps across apps within
one approved request. Try “Open VS Code to prepare for code review
then open Chrome to check tab RAM usage”. The pointer can change
direction mid-flight. The previous caption clears while the next app
starts.
Choose **Settings → Cursor & overlays → Instant** to skip the glide.
The assistant leaves the physical mouse where you put it.

![The pointer glides from the menu button to More tools and Task manager](docs/menu-motion.gif)

This synthetic preview shows the Windows development build at one quarter
speed with pauses at each destination. Watch how **More tools** appears
beside the menu while the pointer is still moving. The caption aligns
with the row and switches sides if it would run off the screen. The tip stays fixed as the
pointer presses down and releases. Live commands can finish before you see every label.

The pointer turns only when its body would cross the screen edge.
If a submenu opens early, the [mid-flight turn](docs/menu-redirect.gif)
continues from the current position, angle and speed. Standard and
Fast shorten the glide when another menu item arrives mid-flight.
Slow keeps the longer glide for following along. Instant mode
keeps the pointer still. Menu commands never wait for the animation.

In Windows 0.166.0, the app prepares a hidden overlay
while looking for the first menu item. If several targets arrive before
the first frame, the pointer starts at the first position and glides to
the latest one on the same screen. Instant mode skips the glide.


These screenshots come from two Windows runs with disposable Chrome profiles.
Select either image to see the full-size panel.

| Open a browser tool | Solve an offline puzzle |
| --- | --- |
| [![Ask reports that Chrome’s Browser Task Manager is verified open](docs/ask-chrome.png)](docs/ask-chrome.png) | [![Ask reports 51 cells filled and all 81 verified, with Review undo available](docs/ask-sudoku.png)](docs/ask-sudoku.png) |
| Open Computer Use followed Chrome’s menu and verified the Task Manager window. | It filled 51 cells and checked all 81. **Review undo** lets you restore the starting board. |

**Try it yourself.** In **Ask**, enter “Open Chrome then open Task Manager”.
Choose **Preview** to check the steps, then use the action button to run them.
To run supported requests on Enter or voice, check **Open tools, tabs, folders
or Settings on Enter or voice**. Allow **Start apps if needed** if Chrome is
closed. Automatic Sudoku entry has its own checkbox. Move the mouse or press
a key to interrupt navigation.

## Settings

Open **Settings** in the top bar. Choose **Save settings**, then restart
Open Computer Use to apply your changes.

![Cursor and overlays settings with Standard selected and both preview buttons](docs/settings-overlays.png)

| Settings page | What you can change |
| --- | --- |
| **Cursor & overlays** | Try **Preview glide** and **Preview drawing** at Slow, Standard or Fast speed. Choose Instant to skip animation. |
| **Voice** | Customize “Hey cursor”, adjust the pause after speech and choose between Windows speech and Vosk. The microphone starts off. Use **Voice → Arm wake phrase** in the main panel to listen. |
| **Connection** | Configure the local Ollama connection for optional AI features. |
| **Models** | Put your preferred model first for each role. The Windows development build also shows installed sizes and memory warnings. |
| **Limits & safety** | Adjust memory limits, response timeouts and interruption controls. |
| **Installation** | Find local AI setup and options for managing your installation. |

If navigation repeatedly stops on Windows, open **Settings → Limits & safety → Check input**
in Windows 0.187.0. Leave the mouse and keyboard alone for two seconds.
The check samples changes to the Windows input timestamp. It cannot identify
the device or software responsible. It records no keys or pointer positions,
changes no permissions and never retries a stopped action.

For more detail, see the [first-run guide](docs/setup.md),
[menu and interruption tests](docs/benchmarks.md) and
[ten everyday tasks on 0.68.0](docs/everyday.md). Linux development is on hold.

## Install, configure and maintain Open Computer Use

**Windows x64** — Double-click `Open-Computer-Use-0.238.0-Windows-x64-Setup.exe`,
choose **Install**, then **Launch**. This single file includes Python and Tk.
No terminal, downloads during installation or administrator rights are needed.
Use a trusted copy. This preview is unsigned. Keep Windows protections enabled.

See the [first-run guide](docs/setup.md) and [release checksums](docs/SHA256SUMS-0.238.0.txt).
Practice works offline without a model.

**Windows opens in Ask.** Choose **Apps ▾** to preview a program, then
use the Open button to start it or switch to its existing window. Try
“Open Chrome then open Task Manager” or “Start VS Code then open Search
then Problems”. App launches accept no filename or custom command line.

**Switch back after opening apps.** In the Windows app, try
“Open Chrome and Visual Studio Code then switch back to Chrome”.
The final step returns to the same Chrome window. It never launches
a replacement if that window closes. In Windows 0.166.0,
add **and open Downloads** to finish on Chrome's Downloads page.

**Open an Audacity settings page.** With one English Audacity 3 window
open, ask “Where can I reduce audio latency in Audacity?” Choose **Open**
or enable automatic navigation for the session. The cursor opens
**Edit → Preferences → Audio Settings** and checks the selection.
Try “Open keyboard shortcuts in Audacity” to switch pages. Both requests
work offline without a model. In Windows 0.166.0, ask **What is my
buffer length in Audacity?** to read the buffer duration and both sample
rates without applying preferences. See [Audacity preferences](docs/setup.md#open-audacity-preferences).

**Open a VLC tool.** With English VLC 3 running, try “Where can I fix
subtitle delay in VLC?” Choose **Open** or enable automatic navigation
for the session. The cursor opens Track Synchronization and checks the
selected tab. It leaves timing unchanged. In the Windows preview,
say “Open video effects in VLC” to open the Video Effects tab in that
same dialog. See [VLC tools](docs/setup.md#open-a-vlc-tool).

In Windows 0.191.0, say **Find my latest FL Studio project
across Documents and Downloads**. If you leave out the folders, choose
**Documents and Downloads** to compare both in one search.

**Find a file in Explorer.** Try “Select the newest PDF in Downloads”
or “Select Report.pdf in Documents”. Choose **Show file**. For hands-free
navigation, enable automatic navigation and **Start apps if needed**.
The cursor asks Windows to select a single file, leaving it unopened.

On Windows, say “Show me my latest screenshot” or type
`Find the newest PDF matching "invoice" in Downloads`. For several matches
without an order, choose **Newest**, **Oldest**, **Largest** or **Smallest**.
See [Explorer requests and limits](docs/setup.md#find-a-file-in-explorer).

**Find a project by app.** Say “Find my latest
FL Studio project” and choose a folder, or add “in Documents” to the request.
The search considers only FLP files. A newer Ableton project won't take
its place. The same pattern works for Excel, Word and PowerPoint.
For a spoken reply, check **Listen again once if a file request needs a
folder** in **Voice**. Wait for **Which folder?** and the listening indicator,
then say “in Documents”. This permission lasts for one request.

**Jump to Windows Settings.** Ask “Where can I choose my speakers in
Windows?” or “Open Bluetooth settings in Windows”. Choose **Open Settings**
to open the page. For hands-free use, turn on automatic navigation and
**Start apps if needed** for this session. Settings stay unchanged.
On Windows, say “Where can I make one app quieter in
Windows?” to reach Volume mixer offline. With local AI enabled, type
“How do I make my screen warmer at night in Windows?” to find Night light.
See [Windows page requests](docs/setup.md#open-a-windows-settings-page).

**Find two settings on one page.** Pick a trusted desktop
app and ask “Open preferences and find both sample rate and buffer size
settings”. The cursor navigates to the page, checks for both controls
and leaves their values unchanged. In the Windows preview it also
recognizes equivalent labels such as “sampling frequency” and “audio
buffer length”. See [supported phrases and limits](docs/setup.md#find-two-settings-together).

**Find the right tab in a desktop app.** In Ask, choose **Pick window**
for a trusted program with a single accessible tab strip. Try “Open the
Playback tab” or “Open the tab with the Monitor button”. The cursor
selects the page and leaves the control untouched. Repeat a control
search in the same session and the cursor can jump back to the last
verified tab after checking the current one. It checks the control again
on arrival. **Forget hints** clears these shortcuts. Try “Find out if the
Mute checkbox is checked” or “Find out whether the Landscape radio
button is selected”. The cursor reports the state on the first matching
tab, starting with the current tab. Repeating the question reads the
state again. For an exact page, try “Find out if the Mute checkbox is
checked on the Playback tab”. The cursor goes straight to Playback and
ignores matching controls on other tabs. To change a display preference on another tab, try
“Find and turn on gridlines”. If you don't know its name, describe
the result with “Find a setting to make long lines fit in the editor”.
Check the marked control and choose
**Apply** to confirm. You can opt into
automatic navigation for this connection. See
[finding a tab by its controls](docs/setup.md#find-a-tab-by-its-controls).

**Find a settings page without knowing the path.** In Ask, leave the
window blank and try “Where can I change colors in KiCad PCB Editor?”
Choose **Open** or enable opening on Enter or voice. The cursor opens
Preferences and verifies Colors under PCB Editor. Try “Open grid settings
in KiCad PCB Editor” to switch pages within that same dialog.
For another trusted app, pick its main window. Try “Where is the buffer
size?” or “Where can I reduce audio latency?” Both questions find buffer settings
without loading a model.
The cursor can open settings through native Windows menus, WPF menus
or an accessible toolbar. The Windows preview can also follow
**Tools → Options → Preferences** in a WPF app. It checks the app owns
the dialog and follows trees, tabs or labeled settings sidebars. Try “Where do I choose the
audio output?” The cursor can visit Audio, open Playback and find the
output selector without changing your device. On repeat requests it
tries the last verified WPF menu heading, category and related tab
first. Choose **Remember Edit menu on this PC** when offered to keep
the verified heading for future connections. Other headings work the
same way. With local AI enabled, repeating
a verified question can reuse its topic without reloading the model.
**Replay** checks the current layout again
without another model call. See [settings navigation](docs/setup.md#open-a-nested-settings-page).

**Continue in the same dialog.** After “Open preferences and find the
buffer size”, try “Now find audio devices” or “Now open the Fonts page”.
The cursor checks the same app and dialog before moving. If you closed
Preferences, the follow-up stops without opening another window.

**Open a menu by name.** In Ask, pick a trusted Windows app with a
standard WPF menu bar. Try **Open menu View > Appearance > Color Themes**.
The assistant checks each submenu as it opens and leaves commands untouched.
For two minutes, **Open that menu again** can retrace the path in that window.

**In Windows 0.194.0**, try **Where is the Color Themes
menu?** without giving the path. The assistant checks common headings in
the selected app, backs out of dead ends, opens the first verified match
and shows the path in Ask. You can type other exact menu names.

**Find a menu by its contents.** In Windows 0.195.0,
ask **Which menu has Dark Mode?** or **Open the menu containing Grid Lines**.
The cursor opens the menu and points to the verified option. It leaves the
setting unchanged. Choose **Open that menu again** to return to the menu.

**Try an unfamiliar menu in Windows 0.197.0.** Pick a
trusted WPF app in **Ask** and say or type **Where is the Dark Mode option?**
The assistant can follow app-specific headings even when none are in its
guide. It rechecks each submenu before opening it and leaves the theme
unchanged. [Menu search and privacy](docs/setup.md#open-a-menu-in-a-picked-windows-app).

**Find a setting by describing it.** In Windows 0.196.0,
pick a supported app and ask “Where can I make the text bigger?” The cursor
opens Preferences if needed, follows the sidebar and tabs, and checks for a
Font Size or Text Size control. It leaves the value unchanged. This works
by voice or keyboard with local AI off. [More examples](docs/setup.md#find-a-setting-by-describing-it).

**Find an unfamiliar setting.** Pick a trusted app and try “Open
preferences and find the playback offset setting”. Substitute the exact
control label. The cursor can follow a settings sidebar and nested tabs
to the matching control without changing its value or calling a model.
On Windows, labels without a clear category
also work. Try **Open preferences and find Lookahead**. The search can
check Audio and its Playback tab even when the request gives no path.
While connected it tries the last verified category and tab first
when searching again, even for a label outside its built-in guide.

**Read audio settings.** In Windows 0.166.0, pick a trusted
app and ask **Open preferences and read sample rate and buffer size**.
With two accessible, unit-labeled sliders, the cursor reports how long
one buffer lasts. [Requirements and example](docs/setup.md#read-an-audio-buffer-duration).

**Run a sequence across apps.** Try “Open Chrome then open Downloads
then start VS Code then open Search then Problems”. Check the preview
and choose **Open apps**. For existing windows, try “Open Explorer in
VS Code then open Task Manager in Chrome” and choose **Run tools**.
**Replay apps** previews the last verified sequence without another
model call. See [multi-app requests and permissions](docs/setup.md#use-several-apps-in-one-request).

**Follow a multi-app request.** A click-through
badge beside the cursor shows the app and step number. Move the mouse or
press a key to interrupt. If you see **Check the result**, look in **Ask**
before trying again. Toggle this under **Settings → Cursor & overlays**.

![Four native cursor messages showing progress, verified completion, an uncertain result and a stopped sequence](docs/task-progress.png)

Finish with “Which Chrome tab uses the most
memory?” and the badge shows the row and memory use. Check **Ask** for
the process ID if the rows move.

![Windows cursor badges for a memory comparison and a tie](docs/task-memory.png)

In Windows 0.166.0, ask "Which Chrome tab uses the most CPU?"
or "Which Edge tab uses the most CPU?" The cursor compares numeric
readings for visible tabs and flags unavailable counters. CPU usage
can change between refreshes.

In the Windows 0.202.0 preview, **Reading tab CPU** appears beside the
cursor while the browser fills in its counters. Leave Task Manager
open for a faster follow-up, such as **What about memory?**

![CPU readings beside the cursor, including a missing counter](docs/task-cpu.png)

In Windows 0.166.0, ask **Which Chrome tabs
use the most CPU and memory?** Edge works too. The two rows can differ.
A partial CPU result means some visible tabs had no CPU reading.

![The cursor reports separate CPU and memory leaders, including a partial CPU tie](docs/task-both.png)

These examples come from the Windows renderer on a synthetic background.

**Finish in File Explorer.** Try “Open Chrome
then open Downloads then select the newest PDF in Downloads”. Chrome shows
its download history first. Explorer selects the PDF without opening it.
The app checks the file before starting Chrome and again before selection.
File sequences are excluded from replay.

In Windows 0.166.0, try "Open Chrome to investigate missing
downloads then select the newest PDF in Downloads". This visits download
history and download settings before selecting the file in the Windows
Downloads folder. A custom Chrome download location may differ.

You can also type "Open VS Code to inspect files with pending Git edits
then select BoardRev.pdf in Documents". With local AI enabled, choose
**Run plan**. The model picks an editor view. Explorer uses your literal
file request, which stays out of the prompt.

**Open Windows apps together.** Try “Open Paint and Notepad” with no
window picked. These two preview entries require the Microsoft Store
x64 versions in the default location. The agent can start or switch to
them. It leaves their documents untouched. Windows may restore a previous
session. See [app scope](docs/setup.md#open-an-application).

**Ask for an outcome.** Try “Help me review my Git changes and see
which tabs use the most memory in Chrome”. **Run plan** opens VS Code
Source Control and Chrome Task Manager, checking each destination. You
can also speak this request with both windows open.

To start the apps too, try “Open Chrome to see where downloads go then
open VS Code to review Git changes”. **Run plan** starts missing apps
and reuses open ones. Enable both automatic navigation and **Start apps
if needed** for hands-free use with recognized commands. See
[workspace plans](docs/setup.md#open-tools-for-a-workspace).

**Prepare for a code review (Windows 0.154.0).** Say “Open
VS Code to prepare for code review then open Chrome to check tab RAM
usage”. The agent opens Source Control and Problems, then brings up
Chrome’s Browser Task Manager. Each destination is verified before the
next one runs. The agent does not edit files or change settings.
With Chrome or Edge already running, ask “Which Chrome tab uses the
most memory?” or “Which Edge tab uses the most memory?” Ask reports
the highest visible tab row, its memory use and process ID. Tab names
stay out of the result and run log.
See [inspection requests](docs/setup.md#open-several-views-for-one-goal).

**Review code and hardware together.** In the Windows preview,
try “Help me review Git changes and check the number of pads”.
**Run plan** opens Source Control in VS Code and Board Statistics in
KiCad PCB Editor. For [other ways to describe the task](docs/setup.md#open-tools-for-a-workspace),
local AI can choose from the tools shown in the preview.

**Reuse verified views.** Repeat a workspace request, swap the order of
the tasks or combine parts of earlier plans. Ask remembers which views
opened in this session. Check the preview and choose **Run plan**. Only
unfamiliar steps need local AI. **Forget plan** clears the remembered
choices in this request, including those shared with other plans.

**Repeat by voice.** After verifying a workspace plan, enable automatic
navigation and choose **Enable “Run my plan” for this session**. Say
“Run my plan” to revisit those exact views without calling a model.
[Check startup permissions](docs/setup.md#repeat-a-workspace-plan-by-voice)
before enabling the shortcut.

**Save a routine.** After opening the tools you want, choose **Routines**
in Ask, check the steps and save them as “Morning setup”. Next time, type
or say “Run routine Morning setup”. The app checks the windows and opens
the same tools without asking a model to plan them again. See
[review and hands-free controls](docs/setup.md#save-and-run-a-routine).

**Describe what you need.** Try “Show me where downloads go in Chrome then show me compiler
warnings in VS Code”. Choose **Run tools**. The cursor opens Chrome's
Downloads settings and the VS Code Problems panel. For a single app,
try “Show me which tabs are using the most memory in Chrome” and choose
**Open in Chrome**. This opens the browser's Task Manager. These examples
work with local AI off. For other wording, enable **Use local AI for
unfamiliar phrases**. See
[planning by voice or text](docs/setup.md#describe-what-you-need).

**Use VS Code in a narrow window.** Try “Open Problems in VS Code” or
“Open Keyboard Shortcuts in VS Code”. The cursor can follow **More**
or **Application Menu** when the normal menu is folded. It prefers
visible tabs, verifies the result and leaves your window size and
layout settings alone.

**Change a VS Code display setting.** Use **Ask → Pick window**, then try
“Hide the minimap in VS Code”, “Show breadcrumbs” or “Hide sticky scroll”.
Review the request and choose **Change VS Code**. The cursor uses the
View menu and verifies the new setting. **Review undo** offers the previous
value. VS Code can save or sync these settings. See the
[display setting instructions](docs/setup.md#change-the-vs-code-display).

With one normal Chrome window running, type
“Where is the task manager in Chrome?” and choose **Open in Chrome**.
To act on Enter or speech, enable **Open tools, tabs, folders or Settings on Enter or voice**. Choose **Voice → Arm wake phrase**, say “Hey cursor”, wait for
Listening, then ask the question. Ask again to bring the existing browser
Task Manager forward. You can leave it open and say “Open extensions in
Chrome” to return to the browser. This also works in Edge. Try “Open Search then Problems in VS Code”
by typing, or “Open board statistics in KiCad” by voice.

To let a tool request start a closed app, also enable **Start apps if
needed**. Both switches start off. Starting an app can restore work or
use the network. See [app support and startup limits](docs/setup.md#open-an-application).

The app finds one matching window for that request, brings it forward,
opens the tool and checks the result. A temporary caption can confirm the
result over the app. If multiple windows match, use **Pick window**.
See [how named requests work](docs/setup.md#name-a-running-app).

**Return to an open tab by name.** Try “Switch to GitHub tab in Chrome”
or “Find the tab titled Project Atlas in Edge”. Choose **Switch tab**.
The browser helper matches title words locally. If several match,
try “Switch to the second Project tab in Edge” or “Switch to the next
GitHub tab in Chrome”. To search up to four windows, including other profiles, ask
“Switch to GitHub tab across Chrome windows”. **Review undo** can
take you back. Titles are page-controlled.
Always check the address before trusting a page. See
[switching by title](docs/setup.md#switch-to-an-open-browser-tab).

**Reuse a tab or open the site.** Try “Switch to GitHub tab or open it
in Chrome”. Choose **Switch or open**. With one browser window, the
agent checks an existing match against the site address. Only a missing
title allows a new visit. For hands-free use, enable both tab switching
and website visits.

**Open a website or search.** Type “Open GitHub in Chrome” and choose
**Open site**. For hands-free visits to 48 known sites, enable **Visit
known sites or follow docs links on Enter or voice**. To search, type “Search YouTube for
KiCad tutorials in Edge”, check the query and click **Search YouTube**.
These requests can contact external sites through your browser profile.
See [web permissions and verification](docs/setup.md#open-a-website-or-search).

**Follow documentation links.** Try “Open Python docs then follow
Tutorial in Chrome” and choose **Open guide**. To keep going from that
tab, try “In the Python docs, follow Control Flow Tools in Chrome”.
The cursor checks the link and its page before opening a new tab. It
verifies the destination address before continuing. On Windows, try “Open Python docs
and find Control flow in Chrome” and click **Find page**. The cursor
can choose up to three links and verify the final title. It also works
within supported documentation sections outside the catalog.
To start the search from a specific chapter, try “Open Python docs
then follow Tutorial then find Control flow in Chrome”.
With local AI enabled, try “Open Python docs and find how to repeat
a block of code in Chrome”. The model chooses a topic and the cursor
checks each page. See [finding a page by purpose](docs/setup.md#find-a-page-without-naming-the-links).
See [supported guides and limits](docs/setup.md#follow-documentation-links).

**Open a guide and the tool it explains.** In **Ask**, try “Show me how
to debug Python in VS Code with docs in Chrome” and choose **Open both**.
The cursor verifies the Python debugging article, then brings up Run and
Debug without running a program. To explore the 68 chapters without typing
a request, choose **App guide → Docs**. See [finding a topic and tool](docs/setup.md#find-a-topic-and-open-its-tool).

**Search and open a result.** Try “Search YouTube for board design and
open the second video in Chrome” or “Search Stack Overflow for Python
lists and open the question about slice notation in Edge”. Check both
steps and choose **Search and open**. The browser helper looks for a
visible result by position or title words and verifies both tabs. See
[supported result types and limits](docs/setup.md#search-and-open-a-result).

**Office ribbon preview.** Try “Where are the margins in Word?”,
“Open Highlight Cells Rules in Excel” or “Open Align in PowerPoint”.
The cursor can select a tab and expand a dropdown and its submenu without
applying a command. The [54 Office destinations](docs/setup.md#open-an-office-ribbon-menu)
target English Windows desktop apps. Testing so far uses an isolated
ribbon fixture. Compatibility with live Office builds is unverified.

In **Ask → Pick window**, select VS Code or a standalone KiCad editor.
Try “Open Search then Problems” in VS Code, “Open the 3D viewer” in
KiCad PCB Editor or “Open the simulator” in KiCad Schematic Editor.
Choose **Open** once, or enable automatic editor navigation
for this connection. The cursor checks the result and leaves the tool
open. [See supported views and dialogs](docs/setup.md#open-editor-tools).

**Paste and solve a Sudoku.** In Windows 0.189.0, use
**Win + Shift + S** to snip one printed puzzle. With no window picked in Ask,
choose **Convert > Paste and solve Sudoku**. Clear clues go straight to a
local solution with move replay. Uncertain clues pause for your review.
Check the result against the snip. No browser or model is needed.

**Solve from an image without a browser.** In Windows 0.188.0,
choose **Ask → Convert → Sudoku from PNG**, review the clues, then select
**Solve here**. The solver checks for a unique solution locally. Choose
**Start** and **Next** to follow the reasoning, **Solution** to jump ahead,
or **Edit clues** to return to your reviewed puzzle. The PNG stays unchanged.

**Import a printed Sudoku.** In Ask
with no window selected, choose **Convert > Sudoku from PNG**. Select a
local PNG of one square 9 by 9 board with visible grid lines. The Windows
installer can find the grid inside a screenshot.
[Image requirements](docs/setup.md#read-a-printed-board-from-a-screenshot)
apply. The CPU reader can miss or misread clues. Compare
all cells with the preview, correct any question marks, then choose **Solve
in Chrome** or **Solve in Edge**. The app checks for a unique solution
before opening a separate offline board. The clues appear in the browser
launch arguments. The image stays local and unchanged. **Review undo**
can restore the original clues on the unchanged board.

**Solve a puzzle in one request.** In **Ask**, try “Open and solve Sudoku
in Chrome” and choose **Open and solve**. The cursor opens an offline
board, checks every digit and leaves the solution visible. For a different
puzzle each time, try “Open a new Sudoku in Chrome” or “Open and solve
a hard Sudoku in Edge”. Each generated puzzle has one verified solution.
In Windows 0.195.0, a mint progress ring stays beside
the board as the cursor moves between cells. **Review undo** lets you
restore the starting entries, even after stopping and resuming
on an unchanged board. Try “Next Sudoku move” for a single explained
move. “Sudoku hint” points to a cell for about two seconds and shows the digit
and reason beside the cursor (for example, **Try 5 · Only digit**). It leaves
the board unchanged. “Check my Sudoku”
points out the first wrong entry without changing it. On the development
branch, ask **Fix Sudoku mistakes** and click **Fix mistakes** to correct
wrong digits while keeping all empty cells blank. To correct mistakes
and finish the board, ask “Fix and solve Sudoku” and click **Fix and solve**.
Undo brings back the original entries, including mistakes.
The cursor prioritizes cells with only one possible digit, then
digits with only one possible location. For an existing supported board,
try “Solve this Sudoku in Edge”. See [voice, custom puzzles and
permissions](docs/setup.md#solve-a-sudoku).

**Solve a printed Sudoku.** Choose **Convert → Sudoku from PNG** and
select a cropped board. The Windows app checks lookalike digits
against the puzzle rules and highlights inferred clues for review.
Check them against the image, then choose **Solve in Chrome** or
**Solve in Edge**. [See image requirements](docs/setup.md#read-a-printed-board-from-a-screenshot).

**Try a changing rule set.** Say “Open and solve the Password Game in
Chrome” or name Edge. Review the website and choose **Open & solve**.
The experimental [Password Game opening](docs/setup.md#try-the-password-game-opening)
starts a separate window and attempts the first nine rules on its own.
It plans ahead for element totals, a leap year, the moon phase and an egg.
In a rich text editor the cursor shows how many characters it verified.
It stops at Rule 10 or sooner. Only an offline form has been verified.
The live site's editor may be unsupported.

To stay with one window, use **Ask → Pick window** and select Chrome or Edge.
Turn on **Open browser tools or switch tabs by title on Enter or voice**
for this window. Type “Where is the task manager in
Chrome?” and press Enter, or use **Voice → Arm wake phrase**. Say “Hey cursor”,
wait for Listening and ask the question. A click-through cursor follows the
menu actions. The app checks for the browser's Task Manager before reporting
success. It never ends a process.

Try “Open privacy settings then languages” or “Open download settings”.
The cursor follows the browser menu and Settings navigation, checks the
destination and leaves the section open. Navigation leaves preferences unchanged.
It also opens Extensions and Settings in both browsers and Downloads in Chrome.
In Windows 0.166.0, ask "Where are my favorites in Edge?"
or "Open downloads in Edge". The cursor uses the full-page button in
the flyout header, verifies the internal page and leaves saved links
and files unopened. To visit both, try "Open favorites in Edge then
downloads".
In Windows 0.187.0, try **Where is Find on page in Chrome?**
or **Open the find bar in Edge**. The cursor opens the browser menu and
verifies the native Find bar. Your browser may show a previous search
or selected text. The assistant leaves the search field untouched.
Use this as a standalone request.

To reach a specific heading, try **Go to the installation section in
the documentation tab in Edge**. If multiple headings match, the agent
stops before scrolling. Choose **Review undo** to return to the previous
tab. [See how to name the section](docs/setup.md#go-to-a-section-in-chrome-or-edge).

In Windows 0.191.0, try saying **Find action items in the
meeting notes tab in Chrome** or **Find shipping details on this page in
Edge**. The optional offline English speech pack can draft other passage
searches for review.

In Windows 0.190.0, type **Find "shipping details" in the
Orders tab in Chrome**. Choose **Find in tab** to switch to an existing tab
and jump to the passage. If two titles match, specify **the second Orders
tab**. **Review undo** can restore your prior tab selection.

To jump directly to a passage in Windows 0.187.0, type
**Find "shipping details" on this page in Chrome**. You can also name Edge
or omit the browser if you already picked its window. Choose **Locate text**
or enable automatic navigation. The cursor scrolls once if needed and
briefly underlines the first accessible match. Moving the mouse or pressing
Esc interrupts the search. A scroll that already happened stays in place.

**In Windows 0.193.0** Say **Find the last occurrence of action items in
the meeting notes tab in Chrome** or name Edge. For other phrases, type
**Find the last "delivery time" after "shipping details" on this page in Edge**.
The assistant searches accessible static text in reading order. It skips
forms and embedded pages. A last-match search stops if the scan exceeds
650 elements or 64 matches. It cannot see entries the site hasn't loaded.
For two minutes after a match, say **Find the previous one** or
**Find the next one**. The assistant checks the same window, document and
prior match before scrolling. Undo restores the previous tab. The scroll
position stays changed.

In Windows 0.188.0, try **Find the second occurrence of
"shipping details" on this page in Edge**. You can request the first
through fifth match. The assistant counts non-overlapping matches in
accessible reading order, including repeats in the same paragraph.

In Windows 0.189.0, try **Find "delivery time" after
"international shipping" on this page in Chrome**. The cursor skips earlier
matches and goes directly to the first one after the reference phrase.

Use double quotes around 3 to 64 English letters, spaces or hyphens.
The search runs locally through Windows accessibility, without typing the
phrase into the page or sending it to a model. It skips editable fields
and searches a limited part of the page. Images, embedded documents,
and phrases split across text elements can be missed. The page can
observe scrolling. Keep sensitive information out of commands.

Ask “Where are my bookmarks in Chrome?” to open Bookmark Manager.
Saved links stay unopened.

In Windows 0.166.0, ask "Where is my browsing history
in Edge?" or select **App guide > Tools > Edge > Browsing history**.
The cursor opens the full History page. Anyone looking at your screen
can see the entries. The agent leaves them unopened.

In Windows 0.166.0, ask "Where is my browsing history in
Chrome?" or choose **App guide > Tools > Chrome > Browsing history**.
Chrome displays your history, which may be private. The agent checks
the internal page address and leaves the entries unopened.

In Windows 0.186.0, ask **“Where can I manage search engines
in Chrome?”** or **“Where can I customize fonts in Chrome?”** The cursor
opens the matching Settings subpage and verifies its address and title.
Chrome may display site search shortcuts on screen. The agent leaves
the entries, default provider and font choices unchanged.

Try “Where can I manage camera permissions in
Chrome?” The cursor opens **Privacy and security → Site settings → Camera**
and verifies the page. You can also ask for microphone, location or
notification settings. No permission or device selection changes.

In Windows 0.166.0, say **Check camera and microphone permissions
in Chrome**. With one regular English Chrome window running, the agent
opens both permission pages and reports each default as **Ask** or **Block**.
Site exceptions may differ. This check leaves the permissions unchanged.

Ask “Which sites can use my camera in Chrome?” by voice or text to open
the permission page without a model. The browser displays the details.
Open Computer Use leaves the site list unread. With local AI enabled,
you can also ask “Where can I review webcam access for websites in Chrome?”

In Windows 0.166.0, try **Which sites can run JavaScript
in Chrome?** You can also ask which sites can show images or pop-ups.
The cursor opens the matching page and leaves the switches unchanged.

These routes use English controls and work offline without a model.
For one request, leave the switch off and choose **Open**.
With **Use local AI for unfamiliar phrases** enabled, type “Where can I
choose where to save downloaded files in Chrome?” and choose **Open with AI**.
For settings questions the model can choose only a listed section.
**Preview** still shows guidance. Switching targets clears the permission.
Moving the mouse or pressing a key interrupts remaining steps. A menu can
stay open after interruption. See [scope and limitations](docs/setup.md).

**Change a Chrome preference.** Pick an English Chrome window, type
“Show the bookmarks bar” and choose **Always show**. The cursor opens
Appearance, selects the requested value and checks it. Keep that tab open
and ask “Undo Chrome change” to restore the previous value. These profile
changes can sync. Each request needs confirmation, even with automatic
navigation enabled. See [all four preferences](docs/setup.md#change-chrome-appearance).

Setup, the main panel and all six **Settings** pages open in dark mode.
Use **Settings** to change model priorities, context and interruption limits.
Save and restart. On Windows, **Settings → Installation → Open GitHub Releases** opens the latest
installer page. Close the panel and reopen Setup to **Update** or **Uninstall**.
Setup retains your data and a recovery copy of the previous application.

Open **Shortcuts** to save reusable text. Try “Create a shortcut named
'Mix' that shows the text Check levels.” Review it and choose **Save shortcut**.
Use **Show text** to replay it offline. Windows also supports placing the
message on screen through the drawing tools.

[See the six Settings pages](#settings).

### Local reminders

In the installed panel choose **Reminders**, or enter
`Remind me to review the mix tomorrow at 9 AM` in **Ask** and choose
**Preview**. You do not need a connected window or local model. Review the
exact date, local time and title, then choose **Save reminder**. You can
also specify today or a date such as 2030-04-18 and a time such as 16:30.

The panel shows a due count while open and reloads overdue items on
restart. Select an item to mark it done or reopen it. The list uses the
computer's local clock. It does not schedule background alarms or sync
with a calendar. Keep sensitive details out of titles. Reminder history
stays as plain text in the installed profile's data/reminders folder,
including after uninstall.

### App guide

In Windows 0.166.0, choose **Ask** without a selected window,
then **App guide → Tools**. Search for `Chrome task manager` or `VS Code git`.
**Preview** shows the route and **Open** runs it. The 205 destinations in 0.166.0 include
Windows Settings pages. Other apps must be running unless you enable app startup
in Ask.

In Windows 0.166.0, say **Show me my second newest screenshot**
or **Select the second largest video in Videos**. Explorer selects one file
without opening it. If the requested position is tied, Ask stops for clarification.

In Windows 0.166.0, ask **How much RAM do I have?**, **How much video memory is free?** or
**How much free disk space do I have?** with no window selected. Ask shows
a fresh reading without opening Settings or running a model. Disk space
covers only the Windows drive. With one supported NVIDIA GPU, Ask also shows the
estimated model memory budget after the configured reserve.

Windows 0.166.0 adds ten Settings pages for a total of
205 destinations. Try **Open installed apps** or **Where are my network
adapters?** In **App guide** search for **PC specs** or **refresh rate**.
Device identifiers, network details and app names may appear on screen.

Search the [120 offline profiles](docs/app-guide.md) for 70 desktop apps and editors
and 50 websites. These are curated defaults. Use **App guide** beside the
request field, or choose **Ask** and try `Where is the mixer in FL Studio?`,
`Guide for tool finder in Google Sheets` or `Shortcut for commands in VSCode`.
The panel can answer named guide requests before you connect. It does not
read the active browser tab. Specify the website in the request.

With a trusted desktop app connected in **Ask**, try `Where is the mixer?`
or `In FL Studio, where can I find the piano roll?` Open Computer Use checks the
current menu under View and can point to a matching control. If it cannot
find one, it labels the Windows shortcut as a default. To request only the
reference, use `Shortcut for mixer`. Naming a different app or a website
keeps the answer in the guide. No keys are sent.

With Chrome or Edge connected on Windows, try **Where is the address bar?**
or **Where is the URL bar?** The cursor circles the browser toolbar group
without reading the address. If the toolbar is missing, the guide shows
the default shortcut **Alt+D** and leaves the page alone.

On Linux X11, connect to the Chromium browser process in **Ask** and try
**Where is the address bar?**, **Where is refresh?** or **Where are downloads?**
The guide checks the native toolbar without searching web content. It can
also point to Back, Forward and the menu for History. A visible browser
toolbar and a matching AT-SPI layout are required for a visual hint.
With multiple matching browser windows, use the shortcut shown in the panel.

In **Ask**, try **Circle Back**, **Point to Forward**, **Draw an arrow to
Reload** or **Underline the URL bar**. On Windows Chrome and Edge and
Linux X11 Chromium, these requests check the native browser toolbar.
**Highlight Downloads** and **Underline History** mark the browser menu
and show the shortcut. If the toolbar is unavailable you get text only.

For a walkthrough, try **Underline the URL bar then circle Back then
point to Forward** in **Ask**. Use two to six hints for the same browser,
within your configured batch limit. The app checks every target before
drawing, then checks each control again at its turn. If a button is
unavailable, ask for it separately to see the shortcut. Stop, new input
or a change in focus cancels the rest. No button is pressed. Keep actions
and page controls separate from browser walkthroughs. For page controls,
use **Find controls** or specify a containing group or toolbar.

In the Windows installer build, **Ask → Pick window** starts a read-only
helper after verifying the selected process and window. It can start while
you type or speak. It checks window ownership and waits for a request.
No control tree, menu or screen pixels are requested during preparation.
The helper closes when you disconnect, switch targets or start another
kind of task. Connecting by PID keeps guide startup on demand.

The [17 FL Studio paths](docs/app-guide.md#fl-studio) include audio and MIDI
settings, plugin management, and three export formats. Try `Where is the
plugin manager in FL Studio?` or `Where is WAV export in FL Studio?`.
These questions never start a scan or export.

With KiCad PCB Editor connected, try **Where are the footprint libraries?**
to open the library manager. **Open the footprint browser** opens the
part viewer. See [KiCad tools](docs/setup.md#open-a-kicad-tool) for more
examples. For `Where can I route a differential pair?` the guide checks the
menu path and its current shortcut. If you ask `Where is routing?`, it asks
which tool you mean. To browse all 24 PCB entries offline,
search **App guide** for KiCad and scroll the right pane.

Connect the standalone KiCad Schematic Editor and try `Where can I draw a wire?`,
`Where is ERC in KiCad?` or `Where is the hierarchy navigator?`.
For `Where are the labels?`, choose a specific label type in your next question.
Search **App guide** for **Eeschema** to see all 32 schematic paths offline.

On Windows, a numbered menu hint can follow you into a standard native
submenu. Open the highlighted menu while the hint is visible. If Windows
exposes the next row, the cursor points to it and shows the remaining path.
The last hint includes the shortcut when available. You decide whether
to select the command. Close the menu to dismiss the hint.

For a custom Windows menu without a native menu handle, name a branch
such as `Where is the Minimap menu item under View > Appearance?`.
The panel separates visible steps from those still to verify. Open
each menu yourself. For up to 8.5 seconds, the pointer can advance
along the same visible UI Automation hierarchy. It stops when a tracked
row disappears, becomes ambiguous or is covered. Detached popup windows
and menus inside documents are unsupported. On Windows, the VS Code
adapter checks the outer workbench for a visible menu bar without
reading the editor. For example, ask `Where is the minimap in VS Code?`
to locate **View**. A menu hidden in an overflow list may have only
the offline instructions available.
An offline guide entry does not guarantee live tracking in that app.

If two menus have an item with the same name, include the menu in your
question. In **Ask**, connect to a window and try these examples.

- In Geany, ask `Where is Open in the Project menu?` or
  `Where is Open in the File menu?`
- In Mousepad, ask `Where is Solarized Dark in the Color Scheme submenu of View?`

On supported Windows and Linux apps the assistant checks the named branch
and shows the path. You select the item yourself. No model is required.

In Geany, try `Where is Programming Languages?` or `Where is Project Properties in Geany?`.
In Mousepad, try `Where is Find Next?` or `In Mousepad, where is Solarized Dark?` These
English menu hints use AT-SPI to check the path before showing it.

When a guide request has no local match, the panel offers **Review web search**.
In Ask with no window picked, choose Chrome or Edge. Check the exact terms
and remove private details. Confirm to open Google in a new tab. No search
results are executed and no shortcuts are pressed.

![Searching the offline app guide](docs/app-guide-preview.png)

### Desktop appearance

In **Ask**, type `Turn on Dark Mode.` or `Switch to light mode` and
choose **Preview**. No app connection or local model is needed.

* On Windows, **Open Colors** takes you to Personalization → Colors.
  Make the choice yourself in Windows Settings.
* On a local GNOME X11 desktop, check the current and proposed preference.
  Choose **Apply** within 30 seconds. Open Computer Use checks the result.
  **Undo** restores the previous preference while the dialog is open.
  Closing the dialog keeps the change. Other desktops show manual guidance.

See the [isolated preference test](docs/benchmarks.md#desktop-appearance-in-0630)
for the timing, interruption and rollback checks.

### Find a control in a group, toolbar or tab

On Windows, connect Word, Excel or PowerPoint in **Ask**, select Home and
try “Where is Format Painter?” or “Where is the Copy button?” The cursor
checks **Home → Clipboard → button**. If the ribbon is collapsed or
unavailable, the panel can show the default path. To specify your own
location, try “Circle the Copy button in the Clipboard group on the Home tab.”
A matching button outside the requested tab or group is ineligible.

On Windows and Linux, you can combine both names with an explicit
button, checkbox, radio button or link. For example, try “Circle the
Mute checkbox in the Drums group on the Playback tab.” You can also
chain hints with “then”. The named tab must already be selected.
Duplicate groups, unselected tabs and changed controls stop the hint.

On Windows, try “Circle the Docs link in the Resources group on the
Build tab” on a page that exposes those names. For browser tabs within
a page, the cursor checks which panel the selected tab controls. A
matching panel title alone cannot establish this relationship. Use the
word **link** and include the group when Chrome exposes a read-only
link destination through its accessibility API. The helper checks the
read-only flag and accessible name. It never requests the destination
value or follows the link. This can highlight a link, but cannot verify
where it leads or whether it is safe to open.

While the hint is visible, a quick check can dismiss it if the tab loses
selection or points to another panel. Only a full accessibility check
can extend the hint's validity. Closing the hint stops the monitor.

In **Ask** or **Find controls**, specify both the control and its location.
Try “Where is the Copy button in the Clipboard group?” or “Circle the
Align button on the Formatting toolbar.” A tab request such as “Where is
the Paste button on the Home tab?” requires that tab to be selected.
For a group or toolbar, you can leave out the control type. Try “Where
is Solo in the Vocals group?” If a nearby control can't be checked
safely, specify the type, as in “Solo button in the Vocals group.”
Windows uses UI Automation and Linux uses AT-SPI. Both recheck the named
container and control. Linux recognizes named grouping and panel roles,
toolbars and selected page tabs. The target must be a descendant in the
accessibility tree. On Linux, drawing requires a supported local X11 display.
It will not switch tabs, read clipboard contents, or click the target.
Apps that flatten the ribbon hierarchy may require a standalone control lookup.

### Find a command inside a menu

In **Ask** or **Find controls**, try `Where is the Zoom In menu item?` in
a trusted app. The **menu item** suffix requests a menu lookup. Open Computer Use
can read the path inside a standard Windows menu, even with the menu closed.
For example, it can show **View → Zoom → Zoom In** and the shortcut listed by
the app. If possible it points to the first menu. It leaves the command to you.

If a command appears more than once, name its branch. Try
`Where is the Reset menu item under Tools?` or
`Circle the Zoom In menu item under View > Zoom`. Start with the top menu
and separate consecutive levels with `>`. Open Computer Use searches only
below the specified branch. An unavailable, disabled or ambiguous branch
stops the lookup without an AI request, a screenshot or a click.

The Linux build also reads menu entries that GTK exposes through
AT-SPI while closed. For example, in Geany, ask “Where is the Programming
Languages menu item?” to see **Document → Set Filetype → Programming Languages**.
On supported local X11 desktops the hint points at **Document**. Moving
the mouse dismisses it. The path stays in the panel. The Linux version
does not infer keyboard shortcuts from the menu.

For a numbered pointer that moves as you open each submenu, type
`Follow menu for Join Lines` in Ask with Geany connected, or
`Follow menu for Solarized Dark` with Mousepad connected. You can also
name the exact branch, for example `Follow menu for Join Lines in the
Format submenu of Edit`. The named path must match the built-in editor
guide and the live menu. An incorrect branch stops the lookup. The pointer
stays for up to eight seconds on a single unscaled local X11 display.
You control the mouse and choose whether to activate the command.
Press Escape to dismiss the hint.

The path comes from the current window and is checked again before drawing.
No model, screenshot or stored copy of your menu tree is needed. Repeated
names and disabled branches can prevent a match. Menus populated only after
opening, custom ribbons and web apps may need a visible control lookup instead.

### Cursor and overlays

Select **Settings → Cursor & overlays** to preview the guide on a sample button.
Choose Slow to follow the stroke, Fast to halve the standard animation time,
or Instant to draw the whole hint in one frame. Save and restart. The setting
only affects visual hints. It leaves your physical cursor, action speed,
review periods and cancellation controls unchanged.

In Windows 0.166.0, the same speed setting controls the
purple dots during local inference, the blue orbit during a sequence and
the green check after verification. Instant shows the final icon immediately.
The text appears on the first frame in every mode.

[See the cursor preview in Settings](#settings).

**Windows 0.166.0** - Say **Now open the previous view**
after opening two tools in the same window. [Try switching between
Search and Extensions](docs/setup.md#return-to-the-previous-tool-windows-01640).

Building from this repository? Run `python tools/build_wheel.py` then
`python tools/build_setup.py` from a trusted checkout with the offline
build dependencies described in [the workflow](docs/workflow.md).
Use `python tools/build_windows.py` for the standalone Windows edition.
Setup appears in `artifacts/distributions/`.

![A dark pointer traces a circle, a coral arrow and a blue underline. Each mark has a short caption.](docs/guide-motion.gif)

This animated illustration uses Open Computer Use's renderer on synthetic notes. It combines
three marks in one sequence. The demo instructions are scripted. Live Windows
walkthroughs show a step number and a control label. A native menu hint can
show the first menu, the remaining path and a reported keyboard shortcut.
The card moves to avoid the target or stays hidden if it cannot fit. Other
nearby text may be covered and long labels can be shortened. The pointer
and caption let clicks through. On Windows and Linux X11, exact matches for familiar controls such as Print
and Grid get a name from a fixed list. Other automatic control hints use a
role. Checkboxes, radio buttons and tabs can also show their current state.
If a displayed state changes the hint disappears on recheck. Possible matches
and AI suggestions omit the state. No control is activated by a hint.

Choose **Prepare AI** in the panel or in **Write**
to load a local model while you type. Direct commands still work.
The Windows x64 installer includes helpers for finding controls,
tabs, display settings, filtered lists and drawing. They work without
preparing a model. Each request still checks the live app. Windows
source and Python-only installs use the local .NET compiler. In these
editions **Prepare AI** also builds temporary helper copies in memory
and **Release** drops those copies.
Use **Write** to prepare just the model.

To start preparation automatically when you enable local AI, open
**Settings → Connection → Prepare AI while I type**, save and restart.
This option defaults to off. In the panel, check **Use local AI for
unfamiliar phrases** to begin loading one installed router. Preparation
uses synthetic prompts only. It never monitors typing or downloads weights.
You can submit an unfamiliar phrase while the model loads. The panel
waits for the checks to pass before sending the request to local AI.
Press Esc to cancel a waiting preview. Direct requests can still run
during preparation. Turning local AI off stops preparation or releases
the ready model. The idle timer still applies.

**Settings → Connection → Prepare AI again after idle** is a separate
option, also off by default. With local AI on, after an automatic idle
release the first insertion or paste in the panel request box starts a
fresh model check. The callback receives only the edit type. It sends
no request text to Ollama until you choose Preview. Deleting text,
voice input and shortcuts do not trigger this option. Esc cancels the
pending restart or stops preparation. A manual release leaves AI
unloaded until you ask for it. Early loading can use GPU memory even
if you end up using a direct command.

In Windows 0.166.0, **Settings → Connection → Prepare AI
while I speak** can load the router during a voice command. Save, reopen
the panel and enable local AI. Preparation starts at **Listening**, never
while waiting for the wake phrase. It uses synthetic checks only. Speech
recognition stays on the CPU. Leave this off to avoid GPU use for direct
commands or speech that the app cannot recognize.

To interrupt preparation, choose **Loading · Stop**. While the private Windows
server is starting, [the model slot became available](docs/benchmarks.md#stopping-private-ollama-startup)
in a median 13 ms after cancellation in the lab. Once model loading begins,
cleanup can take longer. Wait for **Prepare AI** before requesting another load.

The [median cold draft](docs/benchmarks.md#local-ai-startup) took
6.76 s on the test laptop, down from 11.28 s across three runs per build.

Choose [**Write**](#create-a-document) to draft a note with
the local model or write it yourself. Edit the text and review where
to save a new Word document. Existing files are never replaced.
See the [live Writer comparison](docs/benchmarks.md#creating-an-editable-document).

Press **Esc** in the panel to cancel an AI preview.
You can try a direct command such as `next tab` while the previous
model unloads. Wait for cleanup to finish before requesting AI again.
See the [interruption tests](docs/benchmarks.md#interrupting-local-inference).

Open Computer Use recognizes phrases such as `volume of this track`, `a very
dark red swatch` and `custom colour` directly in the accessibility
tree. It also handles a single spelling slip within a longer name.
These hints work with **AI off** and are marked **Possible**.
See the [mixer and toolbar tests](docs/benchmarks.md#phrase-lookup-before-inference).

Open Computer Use can use **local AI** to find a control when your wording
differs from its label. Try `Circle the audio normalization button` in
an app with a Normalize Audio button. Open Computer Use checks the suggested
name against the accessibility tree and marks the hint **AI**.
It can interpret several missing names together before a walkthrough.
On [two earlier Linux checks](docs/benchmarks.md#informal-control-names-and-local-ai)
version 0.19 scored 53/53 on familiar requests and 16/24 on new ones. The second
check exposed eight missed targets. AI is optional and off by default.

Open Computer Use can also draw a hint from a partial name. Try `Circle the Pref
button` or `Underline the HSL button` for Hue Saturation Lightness.
It marks these as **Possible** and stops if two names fit. In a
[53-request check](docs/benchmarks.md#short-names-and-spelling-slips)
Open Computer Use found 29 of 33 targets and declined all 20 negative cases. It also
recovered all nine abbreviated names missed by 0.17 on the original grids.

Open Computer Use can point to a control by position. Try `Circle the second
Export button` or `Underline the Export button to the right of Print`.
See the [paired position tests](docs/benchmarks.md#finding-controls-by-position).

Open Computer Use can also give a [numbered walkthrough](#numbered-walkthroughs)
of visible controls on Windows and local Linux X11. Moving the mouse or
pressing a key ends the sequence. See the [interruption tests](docs/benchmarks.md#numbered-overlays-and-interruption).

On a [five-photo rename task](docs/benchmarks.md#photo-renaming-comparison),
Open Computer Use 0.15 verified all five originals and restored their names in nine
packaged trials. The median time to a passing observation was **3.35 s**
on Windows, **3.85 s** with a warm local AI count check, and **3.26 s**
on Linux. These times exclude human review, model loading and undo.

On a [public browser keyboard task](docs/benchmarks.md#browser-keyboard-comparison-in-0830),
Open Computer Use 0.83.0 completed three runs per mode in **4.25 seconds median**
with direct parsing and **4.75 seconds** with an additional warm local model check.
The published Skydive and Freefall runs took 9.77 and 31.43 seconds.
These results cover one explicit instruction on different platforms.
The warm AI result cleared the benchmark's win threshold against Skydive
by only 16 ms, less than one polling interval.

On a public 31-case **text-only first-step** test, a local router matched 28/31
expected proposals on two passes. The [paired comparison with published Freefall
results](docs/benchmarks.md#paired-first-step-comparison) includes the misses,
timings and development history. This measures a decision in a lab, with no desktop execution.

## Create a local HTML page

Choose **Write**, then **HTML page**. Enter a heading on the first line
and one item per line after it, or ask the local model to draft a page.
For example, try `Make a page titled "Night sky" with two facts about stars. Save as stars.html.`
Check every fact, edit the text and choose a private folder. The suggested
filename is editable. Review the result and destination before selecting
**Create HTML**. Opening the verified file in Edge on Windows or Firefox
on Linux requires a separate opt-in. Browser policies can affect private
windows. The page uses a fixed template with escaped text and no scripts.

The [Windows Edge lab](docs/benchmarks.md#windows-edge-page-verification)
checked the saved file and visible browser text on 21 generated pages.
See also the [Firefox comparison](docs/benchmarks.md#static-html-page)
and [GitHub checks](docs/workflow.md#github-checks).

## Try the panel

Double-click [Open Computer Use.pyw](Open%20Computer%20Use.pyw) on Windows or run `python -m skyfall panel`
from this checkout. Use Python 3.11+ with Tk. On Windows, the native tools compile
on first use with the installed 64-bit .NET Framework. Open a trusted checkout.

1. **Practice** starts with five local tabs. On Windows, enter `circle tab 3`, `point to the last tab`,
   `draw an arrow to tab 2` or `underline the first tab` and press Enter. These
   requests can show a visual hint only. Open Computer Use's pointer glides in and traces
   the requested shape. Your mouse stays under your control.
2. **Draw on screen** opens the Windows palette. Choose blue, coral or mint.
   Enter an optional caption of up to 60 characters. Click **Point + text** or
   **Text only** and click once to place it. Choose **Circle**, **Arrow** or
   **Freehand** and drag once. Wait for the tinted surface before drawing.
   Esc or right-click cancels the stroke. The palette can undo the latest mark
   or clear them all. Completed marks let input pass through and fade after 90 seconds.
3. **Preview** a move with `next tab` or `tab 3`. **Apply move** confirms that one
   selection. Esc drops the preview. **Review undo** previews restoring the previous
   selection. In practice, all selections are confined to the panel.
4. To navigate tabs in a trusted window, enter its PID and choose **Connect**. On Windows
   you can also choose **Pick window** and switch to the app within three seconds.
   On [Linux](#linux-guidance), enable **Allow tab moves** before connecting if
   you want to change tabs. Keep the entire strip visible beside Open Computer Use.
   A successful connection requires a single eligible tab strip. Choose **Practice**
   to detach.

### Prepare local AI

**Prepare AI** is optional. It runs two small synthetic checks on a
candidate before admitting it. You can type a draft request or preview
`next tab` while it loads. Preparation leaves **Use local AI for
unfamiliar phrases** off unless you already enabled it. It does not
submit your request or grant access to the screen or app labels.

- Press **Loading · Stop** or Esc in the idle panel to cancel. Cleanup
  can take longer than cancellation. In 0.166.0, wait for the **Release**
  countdown after a manual **Prepare AI**. On the Windows development
  branch you can submit a preview or draft while loading. It waits for
  admission and runs once. Stop cancels the wait without submitting the
  prompt. Direct commands still work during preparation.
- Click **Release** to free the model or let the timer run out. The
  default router stays ready for about 29 seconds after the last AI
  request. The model and private server take additional time to exit.
- Use an idle, trusted [local Ollama installation](#dedicated-ollama-process).
  On Windows the shipped `ollama.windows_auto_cuda` setting lets Open Computer Use
  select a compatible installed CUDA runtime for its own private process.
  Set it to `false` or omit it for Ollama's normal discovery. This does
  not change an existing server, driver or system settings.
- **Windows 0.166.0** · If the private server loads a
  router entirely on the CPU despite CUDA selection, the app verifies
  eviction and restarts its own server once. It prefers another installed
  CUDA runtime if compatible and checks the same model again before
  sending a user request. This can add a cold start.
  The recovery path never repeats a desktop action.

### Find a video frame

Choose **Convert → Find a video frame** or enter `Find the frame where the screen turns red.`
Choose red, green or blue, then select a trusted local MP4 in a private folder.
The viewer pauses on the first match. Use **Previous** and **Next** or the arrow
keys to inspect nearby frames. **First match** returns instantly. Esc clears
the preview. To try another color, select it and choose **Find first match**.

Time starts at the first displayed frame. Frame numbers start at 1. At least
80% of a 24 × 16 sample grid must show the chosen color strongly. Small objects,
muted colors and letterboxing can prevent a match. The search covers up to
60 seconds or 1,800 frames, with a 12-second processing deadline. Use a
self-contained H.264 MP4 up to 8 MiB and 1920 × 1080 or portrait equivalent.
Windows needs Media Foundation and Linux needs FFmpeg. Use trusted clips only.
The decoder runs in a separate process under your account. The viewer does
not play audio, edit the clip, control QuickTime or send frames to a model.

### Copy a PDF table into Excel

Choose **Convert → PDF table to Excel** or enter `Convert a PDF table to Excel`.
Pick a trusted local PDF in a private folder. Compare the scrollable preview
with the source, tick the approval box and choose **Create XLSX** within 60
seconds. The app creates `sales-table.xlsx` next to `sales.pdf`. It leaves
the PDF in place and refuses to replace an existing file. Escape discards
the preview. The app never opens Excel, sends the file to AI or runs formulas.

Use one text-only page up to 8 MiB with 2–12 clearly separated columns,
unique text headings, and at most 100 rows including headings. Avoid scans,
merged or empty cells, hidden layers and wrapped text. Layout extraction
can omit or misplace values. Only approve a complete match. Plain numbers
become numeric cells. Leading zeros, formatted amounts such as 4.50 and
formula-like text stay literal. This produces an editable XLSX, including
when the request names Numbers. It does not control Apple Numbers.

### Change a PowerPoint chart

Choose **Convert → Pie chart to bars**, or enter `Turn this pie chart into a bar chart and hide its legend.`
in **Ask**. Close the presentation and choose a trusted local PPTX in a private
folder. Review the slide number, cached categories and values, and destination.
Tick the approval box and choose **Create copy** within 60 seconds. Keep the
pointer still while saving. Esc discards a preview. Saving requires a supported
Windows or X11 input guard.

The result is a new editable horizontal bar chart without a legend. A deck
named `Sales.pptx` produces `Sales-bars.pptx` in the same folder. The app
never overwrites or removes either file and does not launch a presentation
app. Reopen the original to return to the previous chart. Pie-specific data
labels and slice offsets are removed. Check formatting and values before use.

Use a simple filename of up to 48 letters, digits, spaces, hyphens or
underscores before the extension. Supported decks are at most 8 MiB, with up
to 100 slides and one editable 2D pie with a legend, one series, and up to
64 nonnegative cached values. Pictures of charts, macros, external links,
complex workbooks, marked Windows downloads and some custom formatting are
unsupported. The validation checks are not a file sanitizer. Only use trusted
files. The conversion stays local and needs no model or Office installation.

### Create a document

Choose **Write** in the header. This works without connecting to an app.

For a short invitation, reminder or thank-you note, enter a request and
choose **Quick draft**. Try `Invite Mia to lunch on Friday at 12:30`,
`Remind Leo about rehearsal on Monday` or `Thank Jo for packing 28 boxes`.
Use one capitalized first name. The template runs offline without loading
a model. If it cannot match your request, you can edit the request, type
your own text or choose **Draft with local AI**. Quick draft creates text
only. It never sends a message, sets a reminder or creates a calendar event.

1. Type in the large editor, or describe the document in the smaller
   request field and choose **Draft with local AI**. Try `Write a note
   to Hana confirming the rehearsal on Tuesday at 4 PM.` Local AI is
   optional. It sees only your request. Keep private data and secrets out.
2. Check the draft for errors and edit the text. A nonempty editor
   disables generation to protect your edits. Each line becomes a
   paragraph. Esc cancels a pending request or review and keeps your text.
3. Choose a private local folder and a new name. Open Computer Use adds `.docx`.
   On local Linux X11, you can also request opening the verified file in
   an installed LibreOffice Writer. This is off by default. On Windows,
   open the saved document yourself in your preferred word processor.
4. Select **Review**, check the exact path, tick the review box and
   choose **Create DOCX** within 60 seconds. Edits revoke approval.
   Any input during dispatch can stop the next action. If an error
   follows creation, inspect the folder. A partial file may remain.

Use a local folder outside sync services and keep it free of untrusted
writers. Windows requires a fixed local drive. On Linux the folder and its
parent must be owned by you without group or public write access on a
supported filesystem. Saving requires local X11 input checks on Linux.
The editor accepts up to 4,000 printable characters and 48 lines. The AI
request limit is 480 characters and 1,024 UTF-8 bytes. The generated
DOCX contains plain text paragraphs. No messages are sent.
See [permissions and limitations](docs/boundaries.md#creating-a-new-document).

### Rename photos and review undo

Choose **Photos** in the header. Use a private, local folder with only the
photos you want to rename. Keep its parent private and writable too. Try
this first on a few disposable copies. Leave the folder alone during the run.

1. Choose the folder and enter a request such as `Rename three photos to
   lake-01 through lake-03, keep extensions`. Use a prefix starting with a
   letter and ending in `-` or `_`. The count and range must agree. The
   optional local AI check sees only the count and numeric range.
2. **Preview** reads the photos to verify their contents. Check every name
   in the scrollable list and the recovery file location. Sorting is by
   original name, ignoring case. No rename happens during preview.
3. Tick the review box and approve within 60 seconds. Open Computer Use first saves a
   unique `Open-Computer-Use-undo-….json` **beside** the folder. It contains private
   filenames, identifiers and hashes. Keep this record private. It has
   no image bytes, so keep your own backups.
4. Any input or focus change stops further moves. If interrupted, inspect
   the folder. To restore an entire or partial batch, select the same folder,
   choose **Review undo**, open its trusted record, then review and approve
   the restoration. This works after restarting Open Computer Use. The record stays
   on disk. Changed files or an inconsistent record block recovery.

The default batch limit is eight. Each photo must be a nonempty JPG, JPEG,
PNG, WebP or HEIC file up to 32 MiB. Use simple names with ASCII letters,
digits, spaces, underscores and hyphens. No subfolders, hidden entries,
links, duplicate names or collisions. Windows requires a fixed local disk.
Linux needs a user-owned folder and parent with no group or public write
access on ext, XFS, Btrfs or tmpfs. Applying on Linux requires the same
local X11 input checks as navigation. See [risks and permissions](docs/boundaries.md#numbered-photo-renames).

### Ask Open Computer Use

Select **Ask** before connecting. Pick a trusted Windows app or
enter its process ID. On Linux, enable **Allow tab moves** before connecting
if you want to approve tab changes on local X11. Try one of these requests
and choose **Preview**. The example buttons fill in the request for you.

| Example | What Open Computer Use checks |
| --- | --- |
| `Next tab then last tab` | The starting tab and each destination in the selected app. |
| `Press right twice on the tab strip` | Two selections in tab order, wrapping at the end. |
| `On tabs, press right, right, left twice` | The entire three-move sequence repeats twice. |
| `Next tab then circle the Print button` | The tab first, then a fresh control lookup after the move. No button press. |
| `Show gridlines then last tab then underline the Ruler checkbox` | The Windows settings and tab strip before approval, then the control after both changes. |
| `Circle the Print button` | A unique control and a visible location for a click-through hint. |
| `Underline Alt+P` | A matching label or, on Windows, an app-reported shortcut. |
| `Show gridlines and hide the ruler` | The relevant display checkboxes and current values on Windows. |
| `Filter for "Lake" then select the second match` | A supported Windows list, an empty local filter and the exact row to select. |

Join steps with `then` in one trusted app. Keep tab moves together and
Windows display changes together, in either order. You can finish with
one hint, such as `draw an arrow to the Print button`. The default limit
is eight steps including the hint, with up to four settings. Use filters
in a separate request. All changes must be reviewable in the starting
window. The final hint can refer to a control that appears later.

Check every change and choose **Apply** within 30 seconds. Esc discards
the preview. New input during execution can stop the remaining steps.
If the final control is missing or hidden, Open Computer Use reports the changes
already verified. Hints never activate controls. After interruption check
the app, then use **Review undo** if available. It offers to restore
verified changes in reverse group order. **Replay** checks the original
state and requires another approval. Replay uses no model. Changing
tasks or targets can clear this in-memory history.

The optional **Use local AI** checkbox helps with indirect phrases like
`Move ahead by a single tab`. For a repeated list of directions it also
checks the order and count independently. A disagreement prevents approval.
Explicit tab directions use accessibility selections. Open Computer Use sends no
system keystrokes to your other windows. The model never receives the list or the
quoted filter term. Keep private information out of requests. A local
filter must use straight double quotes, and selecting the result must
be safe in that app. No external search, opening a result, sending a
message or file operation is supported by Ask.

From a terminal, replace 1234 with a trusted app's PID.

```sh
python -m skyfall ask --pid 1234 --task "Circle the Print button"
python -m skyfall ask --pid 1234 --task "Press right twice on the tab strip"
python -m skyfall ask --pid 1234 --task "Next tab then circle the Print button"
python -m skyfall ask --pid 1234 --task "Move ahead by a single tab" --ai
python -m skyfall ask --pid 1234 --task "Next tab then last tab" --apply
```

The CLI previews by default. In `ask`, `--apply` requires a terminal and
an explicit `APPLY` after review. A second confirmation can undo a
verified change. See [test coverage](docs/benchmarks.md#ask-open-computer-use)
and [permissions and risks](docs/boundaries.md#ask-open-computer-use-assumptions-and-permissions).

### Change display preferences on Windows

Choose **View settings** and connect by PID or **Pick window**. Use a trusted
app with ordinary two-state checkboxes visible in its main window. Leave the
panel beside those checkboxes. **Settings** lists recognized controls and
their last observed values. Pick one to preview the opposite state, or type
a request.

| Request | Effect after approval |
| --- | --- |
| `Show gridlines and hide the ruler` | Change only the preferences that differ. |
| `Turn on line numbers, word wrap and syntax highlighting` | Review all three in one batch. |
| `Make long lines fit inside the editor window` | With local AI enabled, suggest word wrap if supported. |
| `Undo` | Review restoring the last verified changes in reverse order. |
| `Replay` | Review the last completed request if the original layout and values match. |

Open Computer Use marks the first target and lists every change. Check the direction
of each arrow before choosing **Apply changes** within 30 seconds. Esc,
typing, mouse movement or a focus change during execution stops queued
steps. Verify the app if interrupted. **Review undo** can restore confirmed
changes while the connection and layout remain valid. Changing modes clears
this history. A checkbox can have side effects or save preferences in its
app. Use only controls you know are safe.

Direct requests and replay use zero model tokens. Up to four independent
preferences can change per review, subject to `safety.max_batch`. Local AI
can propose one unfamiliar change using the typed request and a fixed
vocabulary. The app's labels, checkbox states and coordinates stay out of
the prompt. This mode uses typed input. Voice drafting remains available
for tabs and the control finder.

```sh
python -m skyfall views --pid 1234 --task "Show gridlines and hide the ruler"
python -m skyfall views --pid 1234 --task "Show line numbers" --apply
```

Replace 1234 with the trusted app's PID. The first command previews.
The second asks for `APPLY` in a terminal and offers a separately reviewed
undo. Add `--ai` for indirect wording. See the [measured scope and limitations](docs/benchmarks.md#windows-display-preferences).

### Speak a command on Windows

Choose **Voice** above the request field. The microphone stays off until
you choose **Listen once** or **Arm wake phrase**. With the latter, keep the
Windows panel focused and say “Hey cursor” within two minutes. Wait for **Listening**, say one short command
and pause. The microphone closes automatically. Press Esc, choose **Cancel**
or leave the panel to discard the turn.

On Windows, moving the mouse or pressing a key after
activating voice pauses automatic execution for that request. If you stay
in the panel, you can review the transcript and run it manually. A new
voice request uses your existing automation preferences.

On Windows, a dark badge follows your pointer while the mic is active.
**Mic armed** means the app is waiting for the wake phrase. **Listening**
means you can speak your command. The bars respond to sound, and clicks
pass through the badge. Turn it off in **Settings → Voice**. Choose
**Instant** under **Cursor & overlays** for a static meter.

![Windows cursor prompts for the wake phrase, a spoken command and a folder answer](docs/voice-prompts.png)

The Windows renderer produced these examples with simulated audio levels.
The **Which folder?** prompt is available in Windows 0.153.0.
It appears when the microphone is ready for an optional folder answer.
Say “in Documents” or another supported location. Press Esc to stop.

**After you speak** (Windows 0.166.0), the cursor can show a
short prompt when Ask needs your attention. The panel holds the request
and the buttons. The bubble is click-through and uses fixed text.

![Native voice prompts for review, local AI approval, saved views and unclear speech](docs/voice-review.png)

Change the phrase under **Settings → Voice**, save and restart. Use two to four
English words of 2–16 letters each, up to 36 characters including spaces.
Each activation is good for one draft.

| Mode | Examples |
| --- | --- |
| Ask | “Where is the preview pane in File Explorer?”, “Where is the mixer in FL Studio?”, “Where are downloads in Chrome?” |
| Tabs or Practice | “Next tab”, “tab four”, “which tab”, “circle tab three”, “underline the last tab” |
| Find controls | “Point to print”, “circle settings”, “show me the save button” |

In **Ask**, Windows voice includes the 306 command entries in the 120 built-in
app and website guides and their catalog aliases. Try “Where is the sample
browser in F L Studio?” or “Where is the location bar in File Explorer?”
The draft can show the command's full name. Use **App guide** to see a spoken example for the
current filter on Windows. For VS Code, try “Where is the minimap in
Visual Studio Code?” or “Where are the keyboard shortcuts in Visual Studio
Code?” The guide shows the English menu path even if the menu bar is
hidden. Name the app in each question. Without a
connection, Preview shows the local default. A matching connected desktop
app can also supply a verified path. Recognition depends on pronunciation
and the microphone. Only a sample has been tested with synthesized speech.

For a menu in the connected window, you can name the branch instead of
the app. Try “Where is the mixer in the View menu?” or “Where is the
wave file in the Export submenu of File?” Windows Ask includes 326
spoken menu phrases from a fixed list. The recognizer uses local labels
bundled with the app. It never builds its vocabulary from your documents.

By default, check the editable draft and choose **Preview**. A tab selection
still needs **Apply move**. When you enable automatic browser opening for
the selected window, a recognized browser tool opens immediately. Speech
can be misheard. Keep the switch off if you want to review the transcript.
Voice cannot enable the switch or approve other desktop actions.

Windows US English desktop speech is the default. It supports a fixed
command vocabulary, including tab numbers one through ten. For more
natural navigation questions in Ask, choose **Settings → Voice → Download
English · 55 MB**. Save settings and restart. This optional Vosk pack
runs locally on the CPU. Switch it off to return to Windows speech.
The wake phrase still uses Windows speech.

“Where do I choose the audio output?” is a known command with a supported
desktop app picked. In a connected Chrome window the same phrase stays
in the review field. New wording requires review, even when automatic
navigation is enabled. Check the draft
before proceeding. A recognized question can still be outside the
app's navigation capabilities. Known commands can use existing
permissions. For uncertain matches in Ask, the app can check the
same audio with Windows speech without reopening the microphone.

The default input device must support 16 kHz mono
PCM, and Windows must allow microphone access for desktop apps. There is
no continuous listener. The command window ends after three seconds without speech or
seven seconds total. Open Computer Use stores no microphone recording or transcript in
its logs. Leave local AI off if you do not want a later manual preview to
send unrecognized request text to Ollama.

See the [voice tests and limitations](docs/benchmarks.md#offline-voice).
The device interface has been tested with a simulated microphone. Live
microphone quality and driver behavior have yet to be measured.

### Numbered walkthroughs

Select **Ask** or **Find controls**. Connect to a trusted app by
PID or use **Pick window** on Windows. Keep the controls visible beside
the panel. Enter a request such as `Circle the Print button, then draw an
arrow to the Grid checkbox then underline the Preview tab`. Choose
**Preview** and leave the mouse still. Move it or press Esc to stop.

On Windows and Linux X11, distinguish repeated controls by naming their group, toolbar
or selected tab in each step. Try `Circle Solo in the Vocals group then
point to Solo in the Drums group then underline Align button in the
Formatting toolbar`. Each named location requires an exact accessibility
match. If one is missing or ambiguous, the walkthrough stops before
drawing. A later change to a target or its location can stop a running
walkthrough. These steps never use AI to guess a different location.

![The Linux renderer circles Print, points an arrow at Grid and underlines Preview. Each step has a numbered badge.](docs/tour-motion.gif)

This illustration uses the Linux renderer on synthetic controls. In a
live app, each step looks up a visible control by its accessibility label.
Use two to six hints joined with `then` and stay within `safety.max_batch`.
Choose `point to`, `circle`, `draw an arrow to` or `underline` for each one.
Open Computer Use checks every target before drawing the first hint. It checks
each one again when its turn arrives. A missing, ambiguous, covered or
changed control can stop the sequence. The badge shows the step and role.
Direct walkthroughs run without AI. Normal input still reaches the
underlying application. The guide never clicks, selects or captures the screen.

For informal names, enable **Use local AI** or add `--ai` to the CLI.
For example, try `Circle audio normalization button then underline the
speed of playback then draw an arrow to image resizing`. An editor would
need to expose Normalize Audio, Playback Speed and Resize Image. Only
eligible missing phrases go to the local model, in one request before
the first hint. A bad guess can stop the whole sequence. If the model is
still starting or responding when you cancel, Open Computer Use discards the result
when it returns. Use exact names in quotes to skip the AI fallback.

```sh
python -m skyfall find --pid 1234 --task "Circle Print then underline Settings"
```

Use the PID of the app you intend to inspect. Walkthroughs require a
working input and focus monitor. On Linux use a single local X11 screen
with XInput 2.2, the [guide dependencies](#linux-guidance) and normal
desktop permissions.

### Find controls in a trusted app

Check **Find controls** and then choose a window by PID or **Pick window**.
This mode also works in applications without tabs. Selecting it grants access to
eligible control labels in the chosen app. It has no activation command.

| Try | What happens |
| --- | --- |
| `Circle the Print button` | Find one enabled button by accessible name and request a temporary ring. |
| `Point to the Grid checkbox` | Check the role as well as the name. |
| `Circle the Pref button` | Mark Preferences as a possible match. Withhold the hint if Preferred tools also matches. |
| `Underline the STG checkbox` | Check the initials of a name such as Snap to Grid. |
| `Underline Alt+P` | On Windows, look for a matching label, then an app-reported accelerator or access key. No keys are sent. |
| `Draw an arrow to Export` | Stop on multiple matches. A more specific role can narrow the search. |
| `Circle the second Export button` | Count matching buttons in reading order, starting at one. |
| `Point to the Copy button below Paste` | Find the nearest aligned Copy button below one Paste control. |
| `Underline the rightmost Help link` | Stop if two Help links overlap at that edge. |
| `Circle the top-right Export button` | Find a grid corner among buttons named Export. |
| `Point to the Export button lower left of Grid` | Require a single Grid reference and one Export button wholly below and left of it. |
| `Where can I magnify this page?` | With local AI enabled, suggest a standard command after a miss and verify it against the same app. |

In Windows 0.166.0, a corner request needs an exact
label and role, with another match in both the same row and the same
column. For a diagonal request, include the reference label. The cursor
stops if two matches occupy that quadrant.

On Windows and local X11, the cursor and ink appear only when visibility checks pass. An
offscreen or covered control can be found without drawing anything. A shortcut
shown by the app is informational. Without an eligible display, Linux still reports the role.
The finder never activates the matched control.

**Search boxes.** In Ask or Find controls, try `Where is the search box?`
or `Circle the search field`. An explicit search box, field or bar request
checks a fixed Windows automation ID or a Linux single-line entry's Search
placeholder. This read-only hint never requests the field value or name.
It skips password controls and stops on duplicates. An unsupported app can
return no match. The lookup does not use a model, screenshot or web search.

**Short names.** Include the role and normally at least three letters. For
example, `Circle the Pref button then underline the STG checkbox` works
in **Ask** or **Find controls**. The app's exact label always
wins. If there is no exact match, Open Computer Use can use a word prefix, a
contiguous phrase, initials or a spelling slip. Single-word requests
of five or more letters can swap two neighbors or omit one internal
letter. In a longer name, one word of at least four letters can have
one of those slips when another word of at least three letters stays
unchanged. These rules cover simple English labels, with common action
words and sensitive labels restricted. A possible match never clicks
the control or authorizes a change. A new competing label dismisses the
hint. For exact-only lookup use `"Pref" button` in **Find controls**.
Full names are best when the screen contains similar controls.

To shorten several words together, keep at least three letters from the
start of each word in order. Try `Circle the fav plu button` for Favorite
Plugins. For a two-word button title you can also type two capital
initials, such as `Point to the AS button` for Audio Settings. Both
words must have at least three letters. If Audio Settings and Automation
Setup are both available, spell out the intended name. Two-letter
initials never match a prefix such as Assign.

**Mixer hints.** Try `Circle audio preferences`, `Underline freeze this track`
or `Point to snap to the beat`. The guide looks for Audio Settings, Freeze
Track or Snap to Beat in the connected accessibility tree. These are
read-only hints. They neither play audio nor modify a project. See the
[mixer and toolbar checks](docs/benchmarks.md#mixer-and-toolbar-lookup-in-0711).

**Alternate phrasing.** Open Computer Use can check one alternate title in the
same scan. Try `Circle the gain of the bass track` for Bass Track Gain,
`Point to the dark blue swatch` for Dark Blue or `Underline favourite
plugins` for Favorite Plugins. Without a stated role, only the exact
original or exact alternate can match. An explicit role also enables
the short-name rules above. When a recognized property, color or preview
is missing, the automatic search ends. For instance, `preview before
printing` can find Print Preview but cannot fall back to Print.

Position works in **Ask**, **Find controls** and numbered
walkthroughs. Use first through tenth, 1st through 10th, last, leftmost,
rightmost, topmost or bottommost with a name. Numbered requests use
top-to-bottom, left-to-right order. Exact names take priority. If there
are no exact matches, a numbered request can match whole words within
longer names. For `left of`, `right of`, `above` and `below` use the full
names of both controls. A missing reference, overlapping candidates or
an uncertain reading order can prevent a hint. Open Computer Use checks the group
again while drawing. These lookups use no model or screenshot. To look
up a literal label like `First Aid`, enter `"First Aid" button` in **Find controls**.

The optional local model can suggest a standard command or a short
English label based on your words. Open Computer Use checks for one exact match
of the requested role. A real match can still be the wrong interpretation.
Check the indicated control. Use **Remember hint** after reviewing
a single suggested meaning. Up to 24 approved
phrases stay in memory for that connection. Repeating one checks the controls
again without inference, even if you turn AI off. **Forget hints**, disconnecting
or switching modes clears those phrases. A command-line lookup is also available.

```sh
python -m skyfall find --pid 1234 --task "Circle the Print button"
python -m skyfall find --pid 1234 --task "Where can I magnify this page?" --ai
```

Replace 1234 with the app's process ID. Command-line text may appear in shell
history. Avoid entering secrets.

### Ask about a control by function

After a missed label in the Windows finder, choose **Review labels** to list
eligible buttons, checkboxes, radio buttons and menu items. For example, try
`circle the paper output` in a trusted window that has a Print button.
Read the whole list, scrolling if needed. Choose **Discard** if any label
contains sensitive information. No model is called to assemble the list.

Choosing **Use labels** lets the local router see the displayed request,
roles and labels one time, even when ordinary phrase routing is off. It can
choose one suggestion or abstain. Open Computer Use checks the original control again
before displaying a temporary caption and hint. The choice never clicks,
becomes a tab move or enters remembered hints. This option uses no images.

### Find a painted label on Windows

Use the panel in a trusted, non-sensitive app. If a short label has no accessible
match, **Review crop** requests an image from the selected app. For a large
window, hover over the canvas during the three-second countdown. A small window
can provide its entire client area. The limit is 512 × 512 pixels. Open Computer Use
rejects editable controls, child controls, blank responses and unsupported surfaces.

Inspect the picture and label before pressing **Check label**. Esc, **Discard**
or 30 seconds of inactivity closes the review. Windows OCR runs first. To allow
one additional lookup if OCR misses or is unavailable, check the separate
Ollama option **in that preview**. A duplicate OCR result stops the search.
The Windows app also recognizes painted toolbars whose rows
have different numbers of buttons. It matches whole labels, so **Print**
and **Print Preview** can sit on separate rows. When the detector finds
these button boundaries, an approved vision model transcribes labels and
the Windows helper supplies the target position.
For small lettering in a button grid, Windows OCR reads a doubled copy in
memory. The preview and the pixels sent to an approved model stay the same.
In the Windows app, checking the Ollama option also allows
reuse of one button grid reading for 30 seconds. Review each crop again.
If OCR still misses and the image and layout match exactly, another label
can be located without reloading the model. **Forget hints** clears this
reading. If the first reading was wrong, clear it before trying again.

Under **Settings → Models**, **Prefer smaller vision models** tries installed
candidates by file size when the native detector finds two to six buttons
in a grid. Turn it off to use your exact list order. Existing configurations
without this option retain list order.

If you use **Prepare AI**, the same model can handle a crop when it is
the first installed vision choice and both roles use the same context size.
The app checks vision support with a blank image and verifies the memory
budget before sharing the approved crop. It unloads the model before
showing a result. A cold load can take several seconds.
A visual match can only request a temporary hint. Check its position yourself.

The model can see everything in an approved image. Apps can misreport sensitive
content. Discard the preview if it includes anything private. Open Computer Use keeps
the image out of run logs, critic packets, hint memory and files. Use only a
trusted local service. See [permission and privacy details](docs/boundaries.md).

### Optional local language routing

**Use local AI for unfamiliar phrases** is off by default. When enabled, an
unrecognized request such as `circle the tab just ahead of this one` can ask a
local router to infer a direction. The first request includes model startup.
Direct commands and freehand drawing need no inference. Ask and Quick bar
never pull models. Windows Settings can download a missing compact model
when you explicitly choose **Download**.
If the default local port refuses a connection on Windows, the panel can start
the standard per-user Ollama installation on a temporary loopback port with cloud
access disabled. Turning off AI, going idle or exiting releases that session.
Do not enter secrets. A label is visible to people or applications viewing the display.

**Use the selected window as context.** Pick a VS Code
window in Ask and enable **Use local AI for unfamiliar phrases**. Try
“Show me files with pending edits then show me unresolved compiler warnings”.
Preview checks the request without inference. **Open with AI** can open
Source Control and Problems in sequence. Repeating the identical request
on the same connection can reuse the verified destinations without another
model call. The app checks the window and both destinations again.

## Run from the repository root

Use Python 3.11+ and Git. Core tests have no third-party Python dependencies.
The optional native fixture uses the 64-bit .NET Framework C# compiler and desktop
assemblies installed with Windows.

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

### Navigate a tabbed app

Use the process ID of a **trusted** application with a single accessible tab
strip. On Windows, Task Manager lists PIDs under Details. Replace 1234 below.
Testing an unfamiliar app in a disposable profile first is recommended.

```sh
python -m skyfall tabs --pid 1234 --task "next tab"
python -m skyfall tabs --pid 1234 --apply
```

The first command previews the destination. The second opens an interactive
session on Windows or eligible local X11 that allows explicit navigation. Try `status`, `next tab`,
`previous tab`, `first tab`, `last tab`, `tab 3`, `undo` or `exit`. Next and previous
wrap. Undo restores only the last verified selection in the same session, provided
the original strip and selected tab still match. It cannot undo app side effects.
Ctrl+C exits. A detected change of window, tab layout, focus or user input
stops queued moves. A provider error after dispatch can
leave the outcome uncertain. Inspect the app before retrying.

Exact tab requests use zero model tokens. Add `--ai` to request a local direction
suggestion for unmatched text. A suggestion **never** selects a tab, even in
apply mode. Enter the suggested `tab N` command to act. Only the request text
goes to the local model. Do not enter secrets. Private logs omit the PID,
request, positions, window names and page content.

### Linux guidance

Use Python 3.11+ with PyGObject and the AT-SPI 2.0 bindings. The optional
X11 layer also uses GTK 3, GdkX11, Pycairo, the GI Cairo bridge, Python
Xlib, and the X Shape extension. Use a trusted local session with one
monitor at 100% scaling. Connect by PID in the panel, then try `circle tab 2`.
Switch to **Find controls** for buttons, checkboxes and links.

```sh
python -m skyfall tabs --pid 1234 --task "circle tab 2"
python -m skyfall find --pid 1234 --task "underline the Print button"
```

The pointer, caption and marks let clicks through and disappear after
about 3.5 seconds. Esc in the panel dismisses the hint. Wayland and SSH
sessions use text previews. Freehand drawing and custom captions are Windows features.
The [native Linux test](docs/benchmarks.md#linux-guidance) uses a virtual X11
display and GTK. Composited desktops and other toolkits need more testing.

### Move tabs on local X11

Navigation starts in preview. Select **Allow tab moves**, then enter the
PID of a trusted, same-user application. Changing modes disconnects the
previous app. Try `next tab then last tab` and review the numbered path.
Keep the panel focused and choose **Apply** within 30 seconds. Any new
keyboard, mouse or touch input detected during the operation, or a change
of focus, stops queued selections. An in-flight selection can still finish.
**Review undo** offers to return to the starting tab after a verified
change. **Replay** requires the original strip and starting tab.

The CLI grants explicit requests with `tabs --apply`. Keep the terminal
focused. A key release after submission can cancel the move. The panel's
Apply button is useful if that happens. No desktop keyboard or mouse
commands are sent. Use only apps where selecting a tab is safe.

Moves require one visible strip of ordinary selectable tabs, Linux
`pidfd_open` support, a private local X11 desktop, Python Xlib with
XInput 2.2 and RandR monitor support. A separate X connection checks for
input events during approval. Open Computer Use never reads keys from that queue.
If the guard or visibility checks fail, return to preview. See
[safety limits](docs/boundaries.md#linux-tab-selection-assumptions-and-permissions)
and [results](docs/benchmarks.md#linux-tab-navigation).

### Filter a list on Windows

Use a trusted WPF application with a local list and an empty **Filter**
field. Replace 1234 with its process ID. The first command previews a match.
The second enables interactive confirmation.

```sh
python -m skyfall filter --pid 1234 --query Lake --task "second result"
python -m skyfall filter --pid 1234 --query Lake --task "second from the end" --apply
```

Open Computer Use predicts the matches from the current list. Review the actual label
and process ID before typing `APPLY`. Enter by itself declines. After applying
the literal filter, Open Computer Use checks that the entire list matches the prediction
in order before selecting the reviewed row. A separate `APPLY` clears the
filter and restores the original selection. Each approval expires in 30 seconds.
Input or focus changes during a batch can stop it midway. Check the field and
selection yourself if that happens.

Try `last`, `middle` or `one above the center`. An even number of matches has
no unique middle. `--ai` enables local suggestions for unfamiliar position
phrases. Only the `--task` wording goes to the router. Keep private data out
of terminal arguments and use this mode only for non-sensitive labels.

This first adapter supports one list of at most 64 items, one initial selection
and one dedicated, accessible Filter edit. It requires complete row positions
and a filter that narrows the list by literal substring without reordering.
It cannot press buttons or open results in another app. The separate
[search benchmark](docs/benchmarks.md#windows-search-and-selection) tests opening
one result in a disposable fixture.

### Reviewed sequences

Try `tab 2 then last tab then previous tab` in practice or in a trusted
Windows app. The panel shows every destination before **Apply 3 moves**.
Every part must resolve to a distinct move from the preceding position.
The default is at most eight moves with 800 ms between them. Change
`safety.max_batch` and `safety.step_pause_ms` in a private config to adjust
these values. Sequences use no model and reject mixed instructions.

During a Windows sequence, move the mouse, press Esc, give another app
focus or close the panel to cancel remaining work. The panel also accepts
Esc during practice. A dispatched selection might still finish. Review the
last verified tab and use **Review undo** to restore the starting selection
if it is still safe. The panel never automatically overrides your input.
**Replay** previews the last completed sequence for this connection. It
requires the original tab identities and starting position, then a new approval.
The supplied config pauses **400 ms between replayed tab moves**.
The preview shows this interval. A shorter pause leaves less time to
intervene. Set `safety.replay_pause_ms` to 800 for the original pace
or omit it to inherit `step_pause_ms`. An interrupted tab replay
discards its cached route. [Windows replay measurements](docs/benchmarks.md#reviewed-tab-replay)

The `tabs` CLI accepts the same syntax. Omit `--apply` to preview.
`--apply` authorizes every explicit destination in the request. Interactive
sessions retain replay and undo while the connection remains open.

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

See the [Ollama service settings](https://docs.ollama.com/faq). Open Computer Use cannot
enforce these settings on a separately managed daemon. Keep other inference processes
off the GPU. Use Ctrl+C in the dedicated terminal when finished.

Open Computer Use 0.26 reserves one local model slot across copies of the app.
If **Prepare AI** reports that the slot is busy, select **Release**
in the other window or wait for cleanup. Direct commands remain
available. The reservation covers cooperating Windows processes on the
same host or Linux processes sharing one network namespace. It cannot
coordinate other applications, separate containers or a Windows and
WSL pair. After a crash, check that the dedicated daemon is idle
and GPU memory is free. [Ownership tests](docs/benchmarks.md#model-ownership)

### Selection and artifacts

With the supplied 0.27 config, the panel checks for installed models
in the background after opening. The count reflects local matches at
launch. It does not enable AI, load weights or start a server. Set
`ollama.panel_inventory` to false to disable this check.

On Windows, if the default loopback port refuses connections, `start`,
`doctor` and `bench` can launch the per-user Ollama installation for the command
and close it afterward. Only enable `ollama.windows_private_diagnostics`
with a trusted installation. Both new settings default to false when
omitted. Plain `doctor` lists matches. Use `doctor --probe` to test fit
and latency. Missing planner weights can produce a degraded report even
when routing and cropped vision pass.

1. Read [installed tags](https://docs.ollama.com/api/tags). Match exact configured
   tags by rank, skip absent ones and reject cloud, non-completion or unsuitable vision
   models. The same tag may qualify separately for two roles.
2. Unless explicitly enabled, nothing is downloaded. `skyfall doctor --probe --pull`
   or `ollama.auto_pull=true` permits a [pull](https://docs.ollama.com/api/pull)
   of just the first candidate of each empty, allowed role. Refresh inventory after
   success. A shared tag is attempted once per sweep. On Windows the same
   compact tag list and capacity checks as Settings apply. Windows skips
   planner downloads. A slow or unsuitable installed tag does not authorize a download.
3. Hold the shared OS reservation and the checkout lock. Require an empty [running model list](https://docs.ollama.com/api/ps)
   before each load. Send up to two [structured requests](https://docs.ollama.com/api/generate)
   with explicit `options.num_ctx`, bounded `keep_alive`, no streaming, and a 32-token cap.
   Both replies must be exactly the JSON object `{"ok":true}` after decoding.
   A failed cold check skips the warm request and leaves `probe_ms` null.
   The vision test adds a synthetic 64 × 64 PNG. It never captures a screen.
4. Verify requested context and residency after each response. The first passing
   rank wins, even if a lower rank is faster. Check the local manifest digest
   before loading. Both the inventory and the running model must match that
   digest after each probe and before and after user inference. A missing
   digest, replacement or cloud alias blocks the turn. The digest is kept
   in memory and excluded from the run log and critic packet.
   During one model turn, the app can reuse the loopback connection for
   successive requests. Each call gets a fresh response parser and deadline.
   Unexpected bytes or a disconnect on the idle connection stop the turn.
   The app never retries an interrupted prompt or image on a new connection.
   Cleanup closes the turn connection and checks residency independently.
   Cleanup requests `keep_alive=0` only for a matching resident, including
   on failures. An empty server needs no unload. An unverifiable replacement
   is left alone and cleanup reports failure. Require empty residency before
   proceeding. The reservation coordinates Open Computer Use instances.
   Other clients can change Ollama between calls. Avoid sharing the daemon
   or editing tags during a turn. A digest match cannot authenticate the
   server or distinguish another client using the identical model.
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

In Windows 0.188.0, **Settings → Models → Find installed models**
compares local disk sizes against current memory after reserves. A model
marked **Needs probe** still has to pass runtime checks. No model loads
during this scan. Close memory-heavy applications and repeat the scan if
the budget changes.

The Windows planner probe checks available physical RAM immediately before
each CPU load and after each smoke sample. With the default policy, a machine
with 18 GiB available has a 10 GiB planner budget after the 8 GiB reserve.
A missing reading blocks the load. A drop below the reserve during a probe
triggers cleanup. Other programs can still consume memory between checks.

On a supported single NVIDIA GPU, the app checks free memory again before
each load, after each smoke sample and around user inference. Windows
requires a fresh reading before any GPU load. Losing a working sensor
stops the turn. These checks cannot reserve physical
memory against other programs. During a full sweep, `evicted` and
`eviction_ms` record whether and how quickly Ollama confirmed empty
residency. See the [6 GiB laptop measurements](docs/benchmarks.md#gpu-memory-and-router-selection-in-0450).

Exit code 0 means a successful run. Code 1 indicates missing roles in a sweep or a
routing mismatch in a benchmark. Code 2 indicates a blocked operation, failed diagnostic or invalid
arguments. A missing role stays unset. There is no implicit cloud fallback.

## Slice 1 benchmarks

With the dedicated Ollama process above, `python -m skyfall bench` probes installed
router tags in order until one passes. It retains that model for 20 distinct page
viewer requests and checks residency around each inference. The model can propose
only a known, unprotected button or abstain. The caller supplies the window, revision,
operation and risk tier. The session releases the model on success, error or cancellation.
This command never pulls models or contacts the planner or vision role.

The Windows benchmarks require a trusted `lab/*` branch containing this code.
From the Slice 1 feature branch, create a local test branch once.

```sh
git switch -c lab/my-viewer
python -m skyfall lab --native --cycles 25
python -m skyfall bench --native --packet
```

The first command after the switch runs 100 UIA actions without inference. The second
uses the local router and permits only decisions matching a fixed answer key to reach
the offscreen test viewer. A mismatched answer fails the benchmark even if all other
actions succeed. Neither command enumerates desktop windows, captures pixels, moves
the system pointer or installs global hooks. See [the fixture contract](docs/boundaries.md).

| Run metric | Timed work |
| --- | --- |
| `generate_ms` | Warm structured generation round trip |
| `decision_ms` | Generation plus residency checks, decoding and proposal validation |
| `tree_ms` | UIA grounding, current safety checks, bounds and invoke-pattern retrieval |
| `action_ms` | Grounding, overlay, invocation, page verification and overlay dismissal |
| `end_to_end_ms` | Warm request through verified native action and reply, including local pipe overhead |

The packet reports the first sample and nearest-rank p50 and p95 for each stage.
The first native action includes the initial tree walk. Later actions reuse references
to the viewer's fixed controls and revalidate their identity and state. Startup, model
loading, helper compilation and window creation precede the end-to-end timer. Only
verified actions enter that distribution. Review decision accuracy alongside it.
See the [measured results and limitations](docs/benchmarks.md).

## Repository map

```text
.
├── .gitattributes, .gitignore
├── .githooks/
│   ├── commit-msg
│   ├── pre-commit
│   └── pre-push
├── README.md, Open Computer Use.pyw
├── config.yaml
├── pyproject.toml
├── skyfall/
│   ├── __init__.py, __main__.py, cli.py
│   ├── config.py, ollama.py, probe.py, router.py, inference.py
│   ├── action.schema.json, safety.py, lab.py
│   ├── windows.py, ViewerFixture.cs, TabBridge.cs
│   ├── finder.py, grounding.py, phrasing.py, meaning.py, ControlBridge.cs, ControlFixture.cs
│   ├── filtering.py, FilterBridge.cs, SearchFixture.cs
│   ├── voice.py, endpoint.py, VoiceInput.cs, SpeechBridge.cs, WakeBridge.cs
│   ├── speech_pack.py, speech_worker.py
│   ├── SpeechSample.cs, VoiceFixture.cs
│   ├── ReactionLab.cs, InkDemo.cs
│   ├── advice.py, interruption.py, vision.py, CanvasCrop.cs, VisionFixture.cs
│   ├── panel.py, session.py, local.py, startup.py
│   ├── photos.py, photo_dialog.py, photo_store.py
│   ├── documents.py, document_dialog.py
│   ├── tours.py, linux_ink.py, linux_paint.py
│   ├── annotations.py, Annotations.cs, Guide.cs
│   ├── tabs.py, atspi.py
│   └── audit.py
├── benchmarks/
│   ├── compare_tabs.py, first_step.py, search_lab.py
│   ├── photo_lab.py, photo_panel_lab.py, compare_photos.py
│   ├── letter_lab.py, document_panel_lab.py, compare_letters.py
│   ├── startup_lab.py, prepare_lab.py, compare_startup.py
│   ├── tour_lab.py, tour_demo.py, takeover_lab.py, compare_tours.py
│   ├── grounding_lab.py, compare_grounding.py
│   ├── short_lab.py, compare_short.py
│   ├── meaning_cases.py, meaning_lab.py, meaning_tour.py
│   ├── meaning_pairs.py, compare_meaning.py
│   ├── mixer_cases.py, compare_phrases.py
│   ├── inference_lab.py, compare_inference.py
│   ├── guard_lab.py, vision_lab.py, labels_lab.py
│   ├── voice_lab.py, endpoint_lab.py
│   ├── tab_lab.py, guide_lab.py, control_lab.py
│   └── ink_lab.py, panel_lab.py, reaction_lab.py
├── docs/
│   ├── benchmarks.md
│   ├── guide-preview.png, cursor-captions.gif
│   ├── first-step-evidence.json, search-evidence.json, voice-evidence.json
│   ├── photo-evidence.json, direction-evidence.json, letter-evidence.json
│   ├── startup-evidence.json
│   ├── tour-evidence.json, takeover-evidence.json, tour-motion.gif
│   ├── grounding-evidence.json, short-evidence.json, meaning-evidence.json
│   ├── phrasing-evidence.json, interruption-evidence.json
│   ├── boundaries.md
│   └── workflow.md
├── tests/
│   ├── __init__.py, test_cli.py, test_panel.py, test_finder.py
│   ├── test_reaction.py, test_advice.py, test_batches.py
│   ├── test_labels.py, test_vision.py, test_filtering.py, test_voice.py
│   ├── test_probes.py, test_router.py
│   ├── test_photos.py, test_documents.py, test_inference.py
│   ├── test_tours.py, test_grounding.py, test_short.py, test_meaning.py, test_phrasing.py
│   └── test_safety.py, test_windows.py, test_tabs.py
└── artifacts/
    ├── critic_packet.md
    └── runs/                 (private, ignored)
```

Read [assumptions, permissions and open risks](docs/boundaries.md) before enabling
any new adapter. See [offline initialization, lab and remote workflow](docs/workflow.md)
for branch rules and repeatable tests. A project license remains to be chosen
before open-source publication.
