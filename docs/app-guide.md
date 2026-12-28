# App guide for Windows, Linux and the web

The guide covers 70 desktop profiles and 50 websites with 306 commands or paths.
It includes the requested creative and engineering tools alongside common
apps and sites. It is a curated selection without a measured usage ranking.
See the [Microsoft Store popular apps](https://www.microsoft.com/en-us/store/most-popular/apps/pc)
and [web traffic overview](https://www.hostinger.com/tutorials/most-visited-websites-in-the-world/)
for broader popularity context.

In the desktop panel choose **Ask** and enter `Guide for tool finder in Google Sheets`
or `Where is the mixer in FL Studio?`. Name a website explicitly. Guide lookups
stay offline. A separate [website request](setup.md#open-a-website-or-search)
can open one of 48 known destinations in Chrome or Edge. The guide does not
read page URLs or browser history. For an unknown topic, **Review web search**
offers a Google query. Google and the browser may keep approved searches.

### Opening a tool by name on Windows

With no connected window, **Ask** can [open supported tools](setup.md#name-a-running-app)
in a single running Chrome, Edge, VS Code, [VLC](setup.md#open-a-vlc-tool) or standalone KiCad editor
window. The [Office preview](setup.md#open-an-office-ribbon-menu) also
targets Word, Excel and PowerPoint ribbon tabs and dropdowns.
**Open** authorizes that request. The Enter and voice option is
off by default. The separate [Apps picker](setup.md#open-an-application)
supports starting or focusing 12 Windows applications. A guide entry
alone does not authorize automation.

To move between programs, [name each app in order](setup.md#use-several-apps-in-one-request).
For example, “Open Search in VS Code then open Task Manager in Chrome”
finishes in the task list. Only the supported tools in each program
are available in a sequence.

### Existing browser tabs

In **Ask**, try “Switch to GitHub tab in Chrome”. This separate
[title switch](setup.md#switch-to-an-open-browser-tab) checks the browser's
native tab strip for a unique match. The guide's website addresses
remain offline. A matching title cannot authenticate a website.

### Windows browser menus

In **Ask → Pick window**, choose Chrome or Edge. “Where is the task manager?”
supports **Open** and optional [automatic navigation](setup.md#open-a-browser-tool).
Extensions and Settings also support opening, as does Downloads in Chrome.
Try “Open appearance settings then languages” to navigate through two
[Settings sections](setup.md#navigate-within-settings). Opening a section
checks the browser's internal document address locally and leaves settings
unchanged. The offline guide itself needs no access to the open document.
Choose **Preview** or ask “Point to print page” for a hint beside the
verified three-dot button. The English defaults below come from
private Windows browser profiles. A customized menu can differ. When the
button is missing, the guide keeps the path in Ask and skips drawing.

For a profile change, use a [specific Chrome appearance request](setup.md#change-chrome-appearance)
such as “Show home button”. This requires a picked window and a separate
confirmation. The guide and automatic opening options grant no write access.

| Request | Chrome menu | Edge menu |
| --- | --- | --- |
| Task manager | More tools → Task manager | More tools → Browser task manager |
| Extensions | Extensions → Manage extensions | Extensions → Manage extensions |
| Find on page | Find and edit → Find | Find on page |
| Browser settings | Settings | Settings |
| Print page | Print | Print |
| Favorites | Use the separate Bookmark manager guide | Favorites |

The [Chrome shortcut guide](https://support.google.com/chrome/answer/157179?hl=en)
and [Edge shortcut guide](https://support.microsoft.com/en-us/edge/keyboard-shortcuts-in-microsoft-edge)
cover the keyboard alternatives. None of these hints sends a shortcut.
No result is treated as a command. Do not include personal or confidential data.

### Visual Studio Code

For direct operation in Windows Ask, use **Pick window** and try
“Open Search then Problems” or “Where are keyboard shortcuts in VS Code?”.
See [editor tools](setup.md#open-editor-tools) for the separate permission
and complete set of supported actions. The shortcut catalog below also
includes actions available only as guidance.

Type `Where is Zen Mode in VS Code?` in Ask or filter the guide with
`vscode appearance`. For voice, say “Visual Studio Code” in full.
The catalog includes 20 English menu paths and one shortcut-only entry.
For example, Minimap is under **View → Appearance** and Keyboard Shortcuts
is under **File → Preferences**. To read a chord like `Ctrl+K Ctrl+S`,
press the first combination, then the second.

The paths come from the Windows 1.143.1 workbench menu registrations and
English strings (build e646868227). See Microsoft's [Windows shortcut
reference](https://code.visualstudio.com/shortcuts/keyboard-shortcuts-windows.pdf)
for common bindings. Visibility can depend on editor focus, menu style and
extensions. The connected lookup requires the matching VS Code executable
and the named menu branch. If the provider cannot verify it, Ask reports
a default. It never opens a terminal, changes settings or sends the shortcut.

When only the first part of a route is visible, Ask also shows the
Windows default shortcut if the guide has one. For example, the blank
Windows profile reported **Ctrl+Alt+B** for Secondary Side Bar,
**Ctrl+NumPad0** for Reset Zoom and **Ctrl+Shift+5** for Split Terminal.
Custom bindings can differ. See the [menu audit](benchmarks.md#vs-code-menu-audit).

On Windows, a custom title bar can expose the menu under VS Code's
outer workbench. A native title bar can expose the same entries as
buttons. Both lookups require a visible menu bar in the connected window.
In the blank 1.143.1 test profile, **View** and **File** were available
in both modes. **Terminal** was available only with the native title bar.
In the maximized test profile **Terminal** also appeared on the custom
bar. Available space can change what the menu exposes.

In Windows version 0.81.0 the first line of a menu hint
shows the last verified step, for example **1 / 3 · VIEW**. The second
line shows the requested route, for example **Guide  APPEARANCE → MINIMAP**.
During hint previews, open menus yourself. If the next item cannot be verified, the pointer
stays on the last confirmed item or disappears when its check fails.
In VS Code 1.143.1 Windows reported both submenu items as offscreen in
our isolated desktop test, even after the test opened the menus.

### Spoken questions on Windows

Select **Ask → Voice → Listen once** and wait for **Listening**. For
wake activation, choose **Arm wake phrase**, say “Hey cursor” or your
configured phrase, then wait for **Listening**. Keep the panel focused.
Try “Where is the mixer in FL Studio?” or “Where are downloads in Chrome?”
The recognizer accepts the app name and command together. The guide
shows a spoken example at the bottom of the filtered list. For KiCad,
say “key cad” for PCB Editor or “key cad schematic” for Schematic Editor.
Say the letters F and L separately for FL Studio.

Check the draft for both the command and the app. Select **Preview**
to look up the answer. **Esc** cancels. A wake phrase alone never runs
a command. For unsupported wording, type the question instead.

Ask also accepts spoken aliases from the offline guide. For example,
“Where is the sheet tree in key cad schematic?” can produce a draft
for Hierarchy Navigator. “Where are bookmarks in Chrome?” can produce
a draft for Bookmark manager. The recognizer uses a fixed vocabulary
and may mishear similar phrases. Review the app and the command even
when you recognize the name in the draft.

### Looking up shortcuts

Open **App guide** in the panel to search these defaults offline. With a
trusted app connected in **Ask**, enter `Shortcut for mixer` or
`What's the shortcut for layers?` to look up a command by its exact
name or alias. The answer comes from the selected executable's profile.
A basename match can be spoofed and never authorizes dispatch. No keys
are sent. Use **Find controls** with a **menu item** request to check a
standard native menu against the running app instead.

### Connected location questions

On Windows a standard menu can show a numbered, click-through hint.
For example, ask “Where is the Zoom In menu item under View > Zoom?”
in a window with that menu path. Open **View** while the first hint is
visible, then expand **Zoom**. When the native popup matches the verified
path, the guide moves to **Zoom In**. You operate the menus yourself.

The first hint lasts about 3.6 seconds. An open path can extend the total
to 8.5 seconds. Closing the popup or changing the branch can end the
hint. Custom menus, occlusion, moving between displays and applications
that rebuild menus may prevent following. Check the text path in the
panel if the cursor stops. The [Windows test](benchmarks.md#windows-menu-following-in-0640)
uses synthetic native menus. KiCad's closed paths have been verified
separately.

Name the connected desktop app before or after the question. For example,
`In Excel, where can I find Format Painter?` and `Where is Format Painter in Excel?`
check the same ribbon path. The app name must match the connected executable's
profile. A named Windows default remains available without a connection or
when a different app is connected. Website guidance stays offline. Use
`Guide for mixer in FL Studio` to request the default even while connected.
For a supported Geany or Mousepad location, connect to that editor first.

For a standard Windows menu, the helper verifies the command hierarchy
and shortcut before looking for a drawing target. It checks only top-level
items on menu bars directly under the window. A matching name elsewhere in
the document cannot anchor the hint. If accessibility does not expose the
bar there, the verified menu path can still appear in the panel.

Word, Excel and PowerPoint include English Home ribbon paths for
[Cut, Copy and Paste](https://support.microsoft.com/en-us/excel/move-or-copy-cells-rows-and-columns)
and [Format Painter](https://support.microsoft.com/en-gb/word/use-the-format-painter).
Connect the app, select Home, then ask “Where is Copy?” or
“Where is copy formatting?” The Windows helper checks for a button inside
the Clipboard group on the selected Home tab. It never reads the clipboard.
Only a unique live result can draw a hint. A miss may show the default
path, while duplicates or changes require a fresh lookup. Customized or
simplified ribbons and split buttons can expose different UI Automation roles.

In **Ask**, “Where is the mixer?” checks the profile of the selected app.
An exact command or alias can supply a branch to check in a live native menu.
For Mixer, Piano roll, Playlist and Channel rack, Open Computer Use can
also check the exact control label if the Windows menu is absent.
A remaining miss can show a clearly marked profile default. An
ambiguous or stale live result stops the search. A custom interface may
expose neither a standard menu nor a usable accessibility label.

### FL Studio

Try `Where are the audio settings in FL Studio?` or `In FL Studio, where
can I find export WAV?`. For voice, try “Where is the plugin manager in
F L Studio?” The app can show the route without pressing any shortcut,
changing settings, scanning plugins or writing a file.

| Menu | Commands in the guide |
| --- | --- |
| [View](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/menu_view.htm) | Mixer, Piano roll, Playlist, Channel rack, Browser, Plugin picker, Tempo tapper, Plugin performance monitor |
| [Options](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/menu_options.htm) | MIDI settings, Audio settings, File settings, Manage plugins, Metronome, Recording precount |
| [File → Export](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/menu_file.htm) | Wave, MP3 and MIDI files |

For the 13 additional paths the live lookup requires the specified menu
branch. A similarly named control elsewhere cannot substitute for it.
If the interface does not expose a usable menu, check the displayed
default against your installed version. To see only the offline reference,
ask `Guide for MP3 export in FL Studio`.

### Linux editor menus

On Linux, the connected guide also recognizes 15 Geany paths and 17 Mousepad
paths observed in blank test profiles. They are separate from the Windows
and website catalog. The app checks the selected process before and after
reading its executable name. A guide entry can narrow an accessibility
search but cannot grant permissions, send keys or activate a command.
For example, ask for “File Properties” or “Project Properties” in Geany.
The bare label “Properties” checks all branches and requests clarification
when both entries are available. Localized or customized menus can differ.

On a single local X11 display at 100% scale, type **Follow menu for Join Lines**
in Ask with Geany connected. Open **Edit** and hover over **Format**. The
numbered pointer advances to **Join Lines** without moving your mouse or
invoking the command. In Mousepad try **Follow menu for Solarized Dark**
and open **View → Color Scheme**. The guide expires after eight seconds.
Any key press dismisses it. A closed branch, lost editor focus or an
unverifiable target also ends tracking. Ordinary menu hints still dismiss
on mouse movement. This exception for pointer movement is limited to an
explicit, read-only guide and cannot authorize a queued action.

### Desktop reference

These are reference entries. They do not establish live application
compatibility. Focus, platform, app version, language and custom shortcuts
can change the result. The Paint entry uses a Microsoft community reference.

| Application | Commands | Scope | References |
| --- | --- | --- | --- |
| Google Chrome | Downloads `Ctrl+J`<br>History `Ctrl+H`<br>Bookmark manager `Ctrl+Shift+O`<br>Bookmarks bar `Ctrl+Shift+B`<br>Address bar `Alt+D`<br>Reload `Ctrl+R`<br>Back `Alt+Left`<br>Forward `Alt+Right` | Windows defaults | [Guide](https://support.google.com/chrome/answer/157179) |
| Chromium | Downloads `Ctrl+J`<br>History `Ctrl+H`<br>Address bar `Alt+D`<br>Reload `Ctrl+R`<br>Back `Alt+Left`<br>Forward `Alt+Right` | Linux, Chromium executable named `chromium`. Shortcut suggestions follow Chrome defaults. | [Chrome Linux shortcuts](https://support.google.com/chrome/answer/157179?hl=en) |
| Microsoft Word | Ribbon search `Alt+Q`<br>Home tab `Alt+H` | Windows defaults | [Guide](https://support.microsoft.com/en-us/accessibility/word/keyboard-shortcuts-in-word) |
| Microsoft Excel | Ribbon search `Alt+Q`<br>Home tab `Alt+H` | Windows defaults | [Guide](https://support.microsoft.com/en-us/accessibility/excel/keyboard-shortcuts-in-excel) |
| Microsoft PowerPoint | Ribbon search `Alt+Q`<br>Home tab `Alt+H` | Windows defaults | [Guide](https://support.microsoft.com/en-us/accessibility/powerpoint/use-keyboard-shortcuts-to-create-powerpoint-presentations) |
| Microsoft Outlook | Search mail `Ctrl+E`<br>Calendar `Ctrl+2` | Classic Outlook for Windows | [Guide](https://support.microsoft.com/en-us/accessibility/outlook/keyboard-shortcuts-for-outlook) |
| Microsoft OneNote | Search all notebooks `Ctrl+E`<br>Find on page `Ctrl+F` | Windows defaults | [Guide](https://support.microsoft.com/en-us/onenote/onenote-help-and-learning/search-notes-in-onenote) |
| Microsoft Teams | Search `Ctrl+E` | Desktop app, personal account | [Guide](https://support.microsoft.com/en-us/teams/personal/get-started/use-keyboard-shortcuts-in-microsoft-teams-personal) |
| Paint | Gridlines `Ctrl+G`<br>Resize and skew `Ctrl+W` | Classic Paint. Check the current version. | [Guide](https://learn.microsoft.com/en-us/answers/questions/2327211/where-is-the-instruction-manual) |
| File Explorer | Address bar `Alt+D`<br>Preview pane `Alt+P`<br>Search `Ctrl+E`<br>Parent folder `Alt+Up` | In a File Explorer window | [Guide](https://support.microsoft.com/en-us/accessibility/windows/keyboard-shortcuts-in-windows) |
| Adobe Photoshop | Layers panel `F7`<br>Color panel `F6`<br>Info panel `F8` | Windows defaults | [Guide](https://helpx.adobe.com/content/dam/help/en/photoshop/using/default-keyboard-shortcuts/photoshop-keyboard-shortcuts.pdf) |
| Adobe Illustrator | Layers panel `F7`<br>Color settings `Ctrl+Shift+K` | Windows defaults | [Guide](https://helpx.adobe.com/fi/illustrator/using/default-keyboard-shortcuts.html) |
| Adobe Premiere Pro | Effect controls `Shift+5`<br>Audio clip mixer `Shift+6`<br>Keyboard shortcuts `Ctrl+Alt+K` | Windows defaults | [Guide](https://helpx.adobe.com/premiere/desktop/get-started/set-up-accessibility-features/navigate-premiere-using-the-keyboard.html) |
| Adobe After Effects | Project panel `Ctrl+0`<br>Effects and presets `Ctrl+5`<br>Effect controls `F3` | Effect controls requires a selected layer. | [Guide](https://helpx.adobe.com/ca/after-effects/desktop/get-started/keyboard-shortcuts/keyboard-shortcuts-reference.html) |
| Adobe Acrobat | Find in PDF `Ctrl+F` | Windows defaults | [Guide](https://helpx.adobe.com/acrobat/desktop/view-and-navigate-pdfs/search-pdfs/searching-pdfs.html) |
| FL Studio | Mixer `F9`<br>Piano roll `F7`<br>Playlist `F5`<br>Channel rack `F6`<br>[All 17 menu paths](#fl-studio) | Windows defaults | [Guide](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/main_windows.htm) |
| Windows Settings | Open Settings `Win+I`<br>Search settings `Ctrl+E` | Focus Settings before using search. | [Guide](https://support.microsoft.com/en-us/accessibility/windows/keyboard-shortcuts-in-windows) [Guide 2](https://support.microsoft.com/en-us/accessibility/windows/understand-and-explore-windows-settings) |
| Autodesk Fusion | Model toolbox `S`<br>Browser `Ctrl+Alt+B`<br>Cycle documents `Ctrl+Tab` | Model workspace | [Guide](https://help.autodesk.com/view/fusion360/ENU/?contextId=GS-KEYBOARD-SHORTCUTS) |
| KiCad PCB Editor | [24 verified menu paths](#kicad-pcb-editor) including List Hotkeys `Ctrl+F1` and Search `Ctrl+G` | Standalone Windows PCB Editor 10.0.3 | [Manual](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html) |
| KiCad Schematic Editor | [32 menu paths](#kicad-schematic-editor) including Hierarchy Navigator `Ctrl+H` and Draw Wires `W` | Standalone Windows Schematic Editor 10.0.3 | [Local verification](benchmarks.md#schematic-menu-guidance-in-0700) |
| LTspice | SPICE log `Ctrl+L`<br>Zoom area `Z` | LTspice 26 schematic editor | [Guide](https://www.analog.com/media/en/news-marketing-collateral/solutions-bulletins-brochures/ltspice-keyboard-shortcuts.pdf#page=1) |
| Visual Studio Code | [20 menu paths](#visual-studio-code) including Settings, Appearance and Terminal<br>Recent editors `Ctrl+Tab` | Windows defaults | [Guide](https://code.visualstudio.com/docs/editing/getting-started/userinterface) |
| PowerToys | PowerToys Run `Alt+Space`<br>Command palette `Win+Alt+Space` | The utility must be enabled and running. | [Guide](https://learn.microsoft.com/en-us/windows/powertoys/run) [Guide 2](https://learn.microsoft.com/en-ie/windows/powertoys/command-palette/overview) |
| Steam | In-game overlay `Shift+Tab`<br>Overlay settings `Steam → Settings → In Game` | The overlay shortcut requires a supported game. | [Guide](https://help.steampowered.com/en/faqs/view/3978-072C-18DF-FBF9) |
| Microsoft Edge | History `Ctrl+H`<br>Downloads `Ctrl+J`<br>Address bar `Alt+D`<br>Reload `Ctrl+R`<br>Back `Alt+Left`<br>Forward `Alt+Right` | Windows defaults | [Guide](https://support.microsoft.com/en-us/edge/keyboard-shortcuts-in-microsoft-edge) |
| Mozilla Firefox | Address bar `Alt+D`<br>Bookmark page `Ctrl+D` | Windows defaults | [Guide](https://support.mozilla.org/en-US/kb/keyboard-shortcuts-perform-firefox-tasks-quickly) |
| Brave | Keyboard shortcuts `Settings → System → Shortcuts`<br>Previous tab `Ctrl+Shift+Tab` | Windows defaults | [Guide](https://support.brave.app/hc/en-us/articles/360032272171-What-keyboard-shortcuts-can-I-use-in-Brave) |
| Opera | Downloads `Ctrl+J` | Windows defaults | [Guide](https://help.opera.com/en/latest/shortcuts/) |
| Windows Terminal | Command palette `Ctrl+Shift+P` | Windows defaults | [Guide](https://learn.microsoft.com/en-us/windows/terminal/command-palette) |
| Notepad | Page setup `File → Page Setup` | Classic Notepad menus | [Guide](https://support.microsoft.com/en-us/windows/apps/help-in-notepad) |
| Snipping Tool | Screenshot tool `Win+Shift+S`<br>Recording tool `Win+Shift+R` | Windows defaults | [Guide](https://support.microsoft.com/en-us/windows/apps/use-snipping-tool-to-capture-screenshots) |
| Task Manager | Open Task Manager `Ctrl+Shift+Esc` | Windows defaults | [Guide](https://support.microsoft.com/en-us/windows/experience/system-configuration-tools-in-windows) |
| Windows Calculator | Scientific mode `Menu → Scientific`<br>Programmer mode `Menu → Programmer` | Windows defaults | [Guide](https://support.microsoft.com/en-us/windows/apps/use-the-calculator-in-windows) |
| Microsoft Photos | Next picture `Right arrow`<br>Previous picture `Left arrow`<br>Thumbnails `Filmstrip` | Photo viewing mode | [Guide](https://support.microsoft.com/en-au/windows/apps/photos/view-photos-with-photo-viewer) |
| OneDrive | Sync folders `Settings → Account → Choose folders` | Use the OneDrive cloud icon first. | [Guide](https://support.microsoft.com/en-us/onedrive/choose-which-onedrive-folders-you-want-to-sync-on-windows-or-macos) |
| Microsoft Store | App library `Library` | Windows defaults | [Guide](https://support.microsoft.com/en-us/accounts-billing/get-trusted-apps-and-games-from-microsoft-store) |
| Spotify | Search `Ctrl+L`<br>Help `Ctrl+/` | Windows defaults | [Guide](https://support.spotify.com/uk/article/keyboard-shortcuts/) |
| WhatsApp Desktop | Chat search `Ctrl+Shift+F` | Windows defaults | [Guide](https://faq.whatsapp.com/6204576529560565/?cms_platform=windows-desktop) |
| Discord | Quick switcher `Ctrl+K` | Windows defaults | [Guide](https://support.discord.com/hc/en-us/articles/115000070311-Quick-Switcher) |
| Zoom Workplace | Keyboard shortcuts `Settings → Keyboard shortcuts` | Windows defaults | [Guide](https://support.zoom.com/hc/id/article?id=zm_kb&sysparm_article=KB0067050) |
| Slack Desktop | Keyboard shortcuts `Ctrl+/` | Windows defaults | [Guide](https://slack.com/help/articles/115003340723-Navigate-Slack-with-your-keyboard) |
| VLC media player | Tools → Preferences, Effects and Filters → Video Effects, Track Synchronization, Media Information, Codec Information, Customize Interface<br>Preferences shortcut `Ctrl+P` | English Windows VLC 3 | [Tools](setup.md#open-a-vlc-tool) |
| OBS Studio | Setup wizard `Tools → Auto-Configuration Wizard`<br>Audio meters `Audio Mixer` | Windows defaults | [Guide](https://obsproject.com/kb/Quick-Start-Guide) |
| Blender | Menu search `F3` | Default Blender keymap | [Guide](https://docs.blender.org/manual/en/4.1/interface/controls/templates/operator_search.html) |
| GIMP | Keyboard shortcuts `Edit → Keyboard Shortcuts` | Windows defaults | [Guide](https://docs.gimp.org/en_GB/gimp-help-keyboard-shortcuts.html) |
| Inkscape | Keyboard shortcuts `Edit → Preferences → Interface → Keyboard Shortcuts`<br>Icon theme `Edit → Preferences → Interface → Icon theme` | Windows defaults | [Guide](https://wiki.inkscape.org/wiki/Customizing_Inkscape) |
| Notepad++ | Find in files `Ctrl+Shift+F` | Windows defaults | [Guide](https://github.com/notepad-plus-plus/npp-usermanual/blob/master/content/docs/searching.md) |
| Visual Studio | Go to all `Edit → Go To → Go To All`<br>Code search `Ctrl+T` | Windows defaults | [Guide](https://learn.microsoft.com/en-us/visualstudio/ide/go-to) |
| PyCharm | Search everywhere `Shift twice`<br>Find action `Ctrl+Shift+A`<br>Go to file `Ctrl+Shift+N` | Windows defaults | [Guide](https://www.jetbrains.com/help/pycharm/searching-everywhere.html) |
| IntelliJ IDEA | Search everywhere `Shift twice`<br>Keymap `Settings → Keymap` | Windows defaults | [Guide](https://www.jetbrains.com/help/idea/reference-keymap-win-default.html) |
| Docker Desktop | Quick search `Dashboard → Search`<br>Volumes `Dashboard → Volumes` | Windows defaults | [Guide](https://docs.docker.com/desktop/use-desktop/) |
| GitHub Desktop | Options `Ctrl+,` | Windows defaults | [Guide](https://docs.github.com/en/desktop/overview/github-desktop-keyboard-shortcuts?platform=windows) |
| Audacity | Preferences `Ctrl+P` | Windows defaults | [Guide](https://manual.audacityteam.org/man/preferences.html) |
| Krita | Freehand brush `B` | Windows defaults | [Guide](https://docs.krita.org/en/reference_manual/tools/freehand_brush.html) |
| Adobe Lightroom Classic | Grid view `G` | Windows defaults | [Guide](https://helpx.adobe.com/lightroom-classic/desktop/introduction-to-lightroom-classic/keyboard-shortcuts.html) |
| Adobe InDesign | Links panel `Window → Links` | Windows defaults | [Guide](https://helpx.adobe.com/indesign/desktop/add-graphics-and-media/manage-links/links-panel-overview.html) |
| Figma Desktop | Actions menu `Ctrl+K` | In a design file | [Guide](https://help.figma.com/hc/en-us/articles/23570416033943-Use-the-actions-menu-in-Figma-Design) |
| Notion Desktop | Search `Ctrl+P` | Windows defaults | [Guide](https://www.notion.com/help/keyboard-shortcuts) |
| Obsidian | Command palette `Ctrl+P` | Windows defaults | [Guide](https://obsidian.md/help/plugins/command-palette) |
| LibreOffice Writer | Navigator `F5`<br>Formula bar `F2` | In a Writer document | [Guide](https://help.libreoffice.org/latest/en-US/text/swriter/04/01020000.html) |
| Mozilla Thunderbird | Quick filter `Ctrl+Shift+K` | Windows defaults | [Guide](https://support.mozilla.org/en-US/kb/keyboard-shortcuts-thunderbird) |
| Microsoft Power BI Desktop | Visual menu `Alt+Shift+F10` | Focus a report visual first | [Guide](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-accessibility-keyboard-shortcuts) |
| Vivaldi | Quick commands `F2` | Windows defaults | [Guide](https://help.vivaldi.com/desktop/shortcuts/quick-commands/) |
| WebStorm | Search everywhere `Shift twice` | Windows defaults | [Guide](https://www.jetbrains.com/help/webstorm/searching-everywhere.html) |
| Sublime Text | Command palette `Ctrl+Shift+P` | Windows defaults | [Guide](https://packages.sublimetext.com/packages/Package%20Control) |
| Postman | Command palette `Ctrl+Shift+P`<br>Search `Ctrl+K` | Windows defaults | [Guide](https://learning.postman.com/docs/getting-started/basics/navigating-postman) |
| 7-Zip | Options `Tools → Options` | Windows defaults | [Guide](https://documentation.help/7-Zip/options.htm) |
| WinRAR | Settings `Options → Settings` | Windows defaults | [Guide](https://documentation.help/WinRAR/HELPOptionsMenu.htm) |
| Windows Magnifier | Settings `Win+Ctrl+M` | Windows defaults | [Guide](https://support.microsoft.com/en-gb/accessibility/windows/magnifier/keyboard-shortcuts-for-magnifier) |
| Windows Narrator | Settings `Win+Ctrl+N` | Windows defaults | [Guide](https://support.microsoft.com/en-us/accessibility/windows/narrator/chapter-1-introducing-narrator) |
| Google Search | Advanced search `Results → Tools → Advanced Search` | google.com | [Guide](https://support.google.com/websearch/answer/2466433?hl=en) |
| YouTube | Keyboard shortcuts `Profile → Keyboard shortcuts` | youtube.com | [Guide](https://support.google.com/youtube/answer/7631406?hl=en-386) |
| Gmail | All settings `Settings → See all settings`<br>Keyboard shortcuts `Settings → See all settings → General` | mail.google.com | [Guide](https://support.google.com/mail/answer/6594?hl=en) |
| Google Drive | Search `/` | drive.google.com | [Guide](https://support.google.com/drive/answer/12169158) |
| Google Docs | Tool finder `Alt+/`<br>Keyboard shortcuts `Ctrl+/` | docs.google.com/document | [Guide](https://support.google.com/a/users/answer/9298571?hl=en) |
| Google Sheets | Tool finder `Alt+/`<br>Keyboard shortcuts `Ctrl+/` | docs.google.com/spreadsheets | [Guide](https://support.google.com/docs/answer/181110?hl=en-en) |
| Google Slides | Tool finder `Alt+/`<br>Keyboard shortcuts `Ctrl+/` | docs.google.com/presentation | [Guide](https://support.google.com/docs/answer/1696717/keyboard-shortcuts-for-google-slides-computer) |
| Google Calendar | Search `/` | Enable Calendar keyboard shortcuts first. | [Guide](https://support.google.com/calendar/answer/37034?hl=en-ZW) |
| Google Maps | Satellite view `Layers → Satellite` | maps.google.com | [Guide](https://support.google.com/maps/answer/3031966) |
| Google Meet | Keyboard shortcuts `Shift+?` | During a video meeting | [Guide](https://support.google.com/a/users/answer/9896256?co=GENIE.Platform%3DDesktop&hl=en) |
| Google Photos | Photo search `Search → people, places or things` | photos.google.com | [Guide](https://support.google.com/photos/answer/15235862?co=GENIE.Platform%3DDesktop&hl=en-CA) |
| Google Translate | Document translation `Documents → Browse`<br>Website translation `Websites` | translate.google.com | [Guide](https://support.google.com/translate/answer/2534559?co=GENIE.Platform%3DDesktop&hl=en) |
| Microsoft 365 | Office apps `App launcher` | microsoft365.com | [Guide](https://support.microsoft.com/en-us/accessibility/sharepoint/lists/use-a-screen-reader-to-create-a-list-from-the-microsoft-lists-app) |
| Outlook on the web | Mail search `Search at top of page` | outlook.live.com | [Guide](https://support.microsoft.com/en-us/outlook/search-mail-and-people-in-outlook-on-the-web) |
| OneDrive web | File permissions `Select file → Share → Manage access` | onedrive.live.com | [Guide](https://support.microsoft.com/en-us/onedrive/sharepoint/manage-sharing-and-permissions-in-onedrive-and-sharepoint) |
| Teams web | Search `Ctrl+Alt+E` | Personal Teams web app | [Guide](https://support.microsoft.com/en-us/teams/personal/get-started/use-keyboard-shortcuts-in-microsoft-teams-personal) |
| Bing | File type `Search with filetype:pdf`<br>Site search `Search with site:example.com` | bing.com | [Guide](https://support.microsoft.com/en-us/bing/advanced-search-keywords) |
| Microsoft Copilot | Conversation history `Upper-left sidebar → History` | copilot.microsoft.com | [Guide](https://support.microsoft.com/en-us/microsoft-copilot/conversation-history-in-microsoft-copilot) |
| ChatGPT | Chat search `Ctrl+K` | chatgpt.com | [Guide](https://help.openai.com/en/articles/10056348-finding-your-chats-projects-and-files-in-chatgpt) |
| Claude | Projects `Library → Projects`<br>New project `Create → Project` | claude.ai | [Guide](https://support.claude.com/en/articles/18694317-get-started-with-the-new-look-in-claude) |
| Gemini | Recent chats `Menu → Recent` | gemini.google.com | [Guide](https://support.google.com/gemini/answer/13666746?co=GENIE.Platform%253DDesktop&hl=en) |
| Perplexity | History search `Ctrl+K` | perplexity.ai | [Guide](https://www.perplexity.ai/changelog/effort-mode-gpt-6-astra-and-skills-marketplace) |
| GitHub | Find file `T in a repository` | When viewing repository files | [Guide](https://docs.github.com/en/search-github/searching-on-github/finding-files-on-github) |
| GitLab | Keyboard shortcuts `Help → Keyboard shortcuts` | gitlab.com | [Guide](https://docs.gitlab.com/user/shortcuts/) |
| Stack Overflow | Tag search `Search using [tag]` | stackoverflow.com | [Guide](https://stackoverflow.com/help/interesting-topics) |
| Wikipedia | Article search `Search box → article title` | wikipedia.org | [Guide](https://www.mediawiki.org/wiki/Help%3ASearching) |
| Reddit | Find a community `Sidebar → Explore Communities`<br>Search `Top search bar` | reddit.com | [Guide](https://support.reddithelp.com/hc/en-us/articles/28621027395220-How-to-join-or-leave-a-community/) |
| Facebook | Activity log `Settings and privacy → Activity log` | facebook.com | [Guide](https://privacy.kaspersky.com/articles/facebook-windows-medium/) |
| Instagram | Find accounts `Search → account or hashtag` | instagram.com | [Guide](https://srt.facebook.com/help/instagram/1482378711987121/) |
| X | Advanced search `Results → Search filters → Advanced search` | x.com | [Guide](https://help.x.com/en/using-x/x-advanced-search) |
| LinkedIn | Saved jobs `Jobs → Job tracker → Saved` | linkedin.com | [Guide](https://www.linkedin.com/help/linkedin/answer/a513247/managing-jobs-you-saved-on-linkedin?lang=en) |
| WhatsApp Web | Search messages `Chats → Search` | web.whatsapp.com | [Guide](https://faq.whatsapp.com/1131773267485499/?cms_platform=web) |
| Discord web | Author search `Search with from:`<br>Channel search `Search with in:` | discord.com | [Guide](https://support.discord.com/hc/en-us/articles/115000468588-How-to-Use-Search-on-Discord) |
| Slack web | Channel search `Search with in:`<br>Author search `Search with from:` | app.slack.com | [Guide](https://slack.com/help/articles/202528808-Search-in-Slack-Search-in-Slack-) |
| Zoom web | Upcoming meetings `Meetings → Upcoming` | zoom.us | [Guide](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060655) |
| Netflix | Play or pause `Space`<br>Exit full screen `Esc` | While playing a video | [Guide](https://help.netflix.com/en/node/24855) |
| Prime Video | Subtitles `Playback controls → Subtitles` | For titles with subtitles | [Guide](https://www.primevideo.com/region/na/help?nodeId=GSCKYCF4RT6KFYXJ) |
| Spotify web | Artist search `Search with artist:`<br>Album search `Search with album:` | open.spotify.com | [Guide](https://support.spotify.com/us/article/search/) |
| Twitch | Theater mode `Player → icon beside Settings` | twitch.tv | [Guide](https://help.twitch.tv/s/article/a-tour-of-your-channel-page?language=en_US) |
| Amazon | Package tracking `Your Orders → Track package` | amazon.com | [Guide](https://digprjsurvey.amazon.co.uk/csad/help/node/GENAFPTNLHV7ZACW) |
| eBay | Advanced search `Advanced beside search` | ebay.com | [Guide](https://www.ebay.com/help/buying/search-tips/advanced-search?id=4049) |
| Canva | Select all `Ctrl+A` | Focus the editor first. | [Guide](https://www.canva.com/help/canva-keyboard-shortcuts/) |
| Figma | Actions menu `Ctrl+K` | figma.com | [Guide](https://help.figma.com/hc/en-us/articles/35063862380311-Accessibility-at-Figma) |
| Notion | Workspace search `Ctrl+P` | Outside a text block | [Guide](https://www.notion.com/help/search) |
| Trello | Board search `B` | While viewing a board | [Guide](https://support.atlassian.com/trello/docs/keyboard-shortcuts-in-trello/) |
| Jira | Quick search `/` | atlassian.net | [Guide](https://support.atlassian.com/jira-software-cloud/docs/navigate-to-your-work/) |
| Confluence | Advanced search `Search → Enter` | atlassian.net/wiki | [Guide](https://support.atlassian.com/confluence-cloud/docs/search-for-pages-and-posts) |
| Dropbox | Search by folder `Search → Folder` | dropbox.com | [Guide](https://help.dropbox.com/view-edit/search) |
| Adobe Acrobat web | Export PDF `Export a PDF → format` | acrobat.adobe.com | [Guide](https://helpx.adobe.com/acrobat/web/get-set-up/learn-the-basics/overview.html) |
| Pinterest | Find boards `Search → Boards` | pinterest.com | [Guide](https://help.pinterest.com/en/article/find-and-follow-boards) |

To extend the catalog, add a profile to `skyfall/app_guide.py`, document the
source here and run `python -m unittest discover -s tests`. Use distinct
executable basenames and unique aliases per app. Keep the entries read-only.

### KiCad Schematic Editor

For direct navigation try “Open the simulator” or “Open symbol fields”.
The [editor tools](setup.md#open-editor-tools) permission covers specific
dialogs and views. Drawing and placement commands remain hints.

Search for **Eeschema** in **App guide** to browse the English menus offline.
For a live hint, connect the standalone Schematic Editor in **Ask**.
The guide checks the exact branch and the current binding before it draws.
You open the menu and decide whether to use the command.

| Example question | Menu | Default |
|---|---|---|
| Where is the sheet tree? | View → Panels → Hierarchy Navigator | Ctrl+H |
| Where can I draw a wire? | Place → Draw Wires | W |
| Where are global labels? | Place → Place Global Labels | Ctrl+L |
| Where is ERC in KiCad? | Inspect → Electrical Rules Checker | |
| Where is the simulator? | Inspect → Simulator | |
| Where can I assign footprints? | Tools → Assign Footprints | |
| Where is the BOM? | Tools → Generate Bill of Materials | |
| Where are my symbol libraries? | Preferences → Manage Symbol Libraries | |

If you ask about “labels”, “symbols”, “sheets” or “buses”, the connected
guide offers choices. Ask again with the specific tool name. A named
question for the other editor can show a labeled default without a pointer.
Live menu verification is limited to the standalone Windows editor.

### KiCad PCB Editor

**Open** can take you to Board Statistics, Board Setup and the 3D Viewer.
See [editor tools](setup.md#open-editor-tools) for other supported destinations.

The paths below came from the English menus of a blank Windows PCB Editor
10.0.3 window. Use **Ask** with the standalone editor connected to check
your own bindings. For example, ask “Where is the ruler in KiCad?”
A missing branch can return a labeled default. A changed or ambiguous
result stops the lookup. The app never opens a PCB tool on your behalf.
Schematic Editor, project-manager windows and translated interfaces may differ.

You can also describe a task using one of the supported phrases. For
example, “Where can I edit a footprint?” points to Tools → Footprint
Editor. “Where are the footprint libraries?” points to Preferences →
Manage Footprint Libraries. “Where is the differential pair router?”
points to Route → Route Differential Pair. For a broad question about
routing, libraries, design rules or the footprint tool, Ask lists choices.
Repeat the question with the specific tool name. These matches use
local rules and require no model or web request.

| Command | Menu path | Default key |
| --- | --- | --- |
| Hotkey list | Help → List Hotkeys | `Ctrl+F1` |
| Search panel | View → Panels → Search | `Ctrl+G` |
| Properties panel | View → Panels → Properties | — |
| Appearance panel | View → Panels → Appearance | — |
| Net Inspector | View → Panels → Net Inspector | — |
| Design Blocks | View → Panels → Design Blocks | — |
| 3D Viewer | View → 3D Viewer | `Alt+3` |
| Footprint Library Browser | View → Footprint Library Browser | — |
| Zoom to Fit | View → Zoom to Fit | `Home` |
| Flip Board View | View → Flip Board View | — |
| Design Rules Checker | Inspect → Design Rules Checker | — |
| Board statistics | Inspect → Show Board Statistics | — |
| Measure Tool | Inspect → Measure Tool | `Ctrl+Shift+M` |
| Clearance Resolution | Inspect → Clearance Resolution | — |
| Route Single Track | Route → Route Single Track | `X` |
| Route Differential Pair | Route → Route Differential Pair | `6` |
| Interactive Router Settings | Route → Interactive Router Settings | `Ctrl+<` |
| Calculator Tools | Tools → Calculator Tools | — |
| DRC Rule Editor | Tools → DRC Rule Editor | — |
| Footprint Editor | Tools → Footprint Editor | — |
| Zone Manager | Tools → Zone Manager | — |
| Configure Paths | Preferences → Configure Paths | — |
| Manage Footprint Libraries | Preferences → Manage Footprint Libraries | — |
| Manage Design Block Libraries | Preferences → Manage Design Block Libraries | — |
