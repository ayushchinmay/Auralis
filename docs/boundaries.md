# Open Computer Use operating boundaries

## Application identity

New profiles use Open Computer Use. If only a legacy profile is present,
upgrade it in place after ownership and integrity checks. Retain the
existing lock identifiers, Python imports and recovery receipt reader
so old and new installations cannot claim the GPU independently. Do
not rename personal folders, discard user preferences or publish the
repository. The private GitHub repository uses Open-Computer-Use.

## Explorer navigation

In Ask without a connected target, only six Windows known folders can
be requested. No path, URL, recursive search or shell command is accepted.
After a manual action or a session grant, resolve the known folder
without creating it. Require a fixed local drive and hold the directory
chain against renames. Reject redirects through reparse points. Check
eligibility again after ranking, including identity, size, modification
time and the best candidate. There is no atomic snapshot of all entries.
Another application can still add a file after the final scan.

The selected handle allows reads so Windows will enforce sharing
restrictions against competing writes and renames. The agent issues no
file data reads. Explorer itself may run installed shell extensions,
display previews or update folder history. File selection uses
[SHOpenFolderAndSelectItems](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shopenfolderandselectitems)
with a single item and no edit flag. Folder-only requests use
[LaunchFolderAsync](https://learn.microsoft.com/en-us/uwp/api/windows.system.launcher.launchfolderasync).
There is no file activation, retry, rename, deletion or automatic undo.

Paths go to the native helper over a private pipe. The helper needs a
separate approval with matching input time and foreground window.
Verification checks a unique visible Explorer window and two consistent
observations of its folder and, when requested, exactly one selected
path. Ambiguous tabs or input during verification prevent confirmation.
The audit records the event type and outcome. The public critic packet
reduces the outcome to verified or incomplete. Requests, names, paths
and file metadata stay out of both.

## Windows Settings navigation

Only unconnected **Ask** can request Windows Settings. An explicit
click authorizes one fixed page. Enter and voice also require both
automatic navigation and permission to start apps. Choosing a page
from the Apps picker only previews it. The desktop appearance dialog
uses the same checks when the user explicitly chooses **Open Colors**.

The helper accepts only [documented Settings destinations](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings)
from an embedded catalog. It refuses parameters, arbitrary commands and
other schemes. The Python controller checks its own unelevated foreground
window and watches for input before dispatch. The native helper checks
that window and input timestamp again. It inspects the registered handler,
system DLL path and Settings package identity, rejecting per-user scheme,
class or association overrides. Missing or different registrations may
disable the feature even on a legitimate installation.

The operating system performs the [URI launch](https://learn.microsoft.com/en-us/uwp/api/windows.system.launcher.launchuriasync).
Checking registration and launching are separate operations. A compromised
OS or a concurrent change to the handler is outside this protection.
The request cannot be withdrawn after dispatch. A page can show account
or device information or load content. The app never reads field values,
edits preferences or retries a dispatched step here.

Direct catalog requests with a batch limit of at least two allow one UI
Automation invocation from Display to Advanced display or Graphics, or from
Sound to Volume mixer or All sound devices. This excludes model selections
and their cached results. A single visible parent heading and a unique
enabled link or button must match in the pinned Settings process. The helper
rejects value, toggle, range, selection and expansion controls. It rechecks
identity, bounds, foreground, input and cancellation before invoking.
A change after the last check can still race the invocation.

Only the pinned foreground Settings process is eligible for a read-only
heading check. The same visible non-password top-level heading must
match twice. A missing heading, translated label or redirect can leave a
successful handoff unconfirmed. The audit records a result code only.
The shared packet reduces it to verified or incomplete.

For Settings and File Explorer, launching can change focus. While waiting
for confirmation and pipe closure, the controller checks Stop and the
original Windows input timestamp. New input or an unavailable timestamp
ends observation and retires only the owned helper. A dispatched request
can still open a window. Treat its result as uncertain and never retry
automatically. This observation cannot authorize another action.

## Windows application startup

An explicit application request with its Open button permits one start
per explicitly named program.
A named tool request uses an existing window by default. Enter and
speech require both automatic navigation and the startup permission to
start an app. Require one exact catalog name for each group of actions
and a complete route. An unsupported tail, a model abstention or insufficient budget
cannot authorize startup.

Only the absence of a matching window can trigger a start. Recheck
absence after verifying one standard installation. Require an unelevated
panel. For traditional desktop apps, lock the image and its ancestors against replacement, reject
reparse points and check the embedded signature, signer and signed
version resource. File Explorer also requires a matching desktop shell.
Use the fixed executable directly, with no user arguments, shell command,
document or URL. Normal profile loading can still run extensions,
restore previous work and start network activity. Users need to trust
their Windows installation, certificate store and application profiles.

Paint and Notepad have a separate package check. Require one current-user
x64 main registration for the fixed Microsoft package family, the
[Store origin](https://learn.microsoft.com/en-us/windows/win32/api/appmodel/nf-appmodel-getstagedpackageorigin)
and an exact versioned WindowsApps path. Recheck the registration before
[activation](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iapplicationactivationmanager-activateapplication).
Only the fixed family plus its App entry is passed, with no arguments.
Require the worker desktop to be receiving input before calling the
activation broker. Store launches in a VM require its interactive desktop.
Require the returned PID, expected window class, process image, package
full name and app user model ID. Never fall back to an executable alias.
Windows controls package updates. A replacement during activation may
open a new version and fail verification. No automatic retry follows.

The [Windows trust check](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust)
requires success and uses [cache-only retrieval](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/ns-wintrust-wintrust_data).
It does not obtain fresh revocation information. Identity checks cover
the executable at launch time. They do not certify its dependencies,
documents or behavior. Existing windows keep their separate user,
process, executable path and UI checks.

Require the same input timestamp through startup and allow foreground
transitions only to the launched process or the existing verified
Explorer shell. Reacquire the same unique window before navigation.
Refuse unexpected process handoffs, timeouts and extra windows. Never
retry a launch automatically. Stop leaves a started program running
to preserve work.

## Saved app routines

The installed Windows Ask panel offers a save only for a completed
named app or tool route that parses again with identical destinations
and startup scope. Local records contain the alias, save or archive
operation, application IDs, explicit-open flags and ordered tool IDs.
They never contain a process ID, window handle, screen contents,
recognized request, model response or permission. A label is public
to anyone with access to this Windows profile and is passed to the
local speech grammar. Keep secrets out of names.

Treat records as untrusted input. Reject unrecognized fields, route
changes, duplicates and broken history. An alias can only select the
entire fixed sequence. Explicit confirmation covers the displayed
sequence and the current startup setting. Enter or speech can skip
confirmation only for an identical in-memory approval and the
corresponding navigation and startup permissions. Recheck the record
and input boundary before dispatch. On replay, bypass model selection
and acquire fresh native leases using the normal named request path.
The app validates content and file identity but does not authenticate
the local history against an attacker with the same Windows account.

When checking an internal Chrome page, UI Automation may expose an
older document directly under the window alongside the active page.
Ignore that extra document only if its address is a recognized internal
page, there is exactly one document under the browser frame, and the
native selected tab agrees with it. The expected internal address is
still required. The check handles Chrome's trailing memory counter.
Two documents in the frame remain ambiguous. Web interactions and
preference changes retain the single-document requirement.

## Persistent Chrome appearance changes

Allow one explicit, confirmed preference in a picked Windows Chrome
window. The executable must match the verified Chrome installation.
Only the bookmarks bar, Home button, tab groups on that bar and recent
tab switching have write handlers. Never convert a guide, model result,
voice draft or automatic navigation permission into a settings change.

Require a matching internal Appearance document, process, view hierarchy,
control type, label and ID. Recheck its runtime identity and previous
value before dispatch. A dropdown must expose exactly the three known
choices under the same control and one owned popup. Reserve an extra
action to collapse that list if it stays open after selection. Recheck
the popup, control and new value before collapsing. Preserve a single
verified before and after value with the document and control fingerprint
in memory. Reject stale undo and avoid replay on uncertain completion.
The fingerprint cannot detect a value changed away and back between reads.
Chrome may sync a change or a restoration to other devices.

## Windows requests that name an app

With no selected window or PID, a named request can open existing
browser and editor tools. Preview resolves only the bundled menu paths.
Only Open or the session's explicit Enter and voice permission starts
discovery. Each group must identify one supported application.
The model cannot select the application. Reject multiple matches, hidden
or minimized targets, unverified processes and nonstandard paths.

The selector enumerates top-level windows on the calling desktop,
checks class and ownership and queries the executable paths of matching
classes. It does not read titles or documents to choose a target. It holds
a same-user, non-elevated process handle from selection through dispatch.
For a named request the optional model chooses its tool before selection.
Recheck the
window, process, thread and unique match around the focus transfer and
before each destination. The normal browser and editor helpers still
verify their own targets and results. Windows can deny foreground access.
Never simulate input to force a transfer or launch another process as
a replacement target.

Keep this permission separate from puzzle entry, file changes, editable
fields, keyboard input and arbitrary clicks. Do not keep a selected window
after a named request. When the user picks a window manually, clear
automatic permission and restore a matching draft for review only.
An optional foreground confirmation uses a fixed destination label.
Suppress it on changed input or a mismatched window. A drawing failure
must not trigger another action.

### Continuing a browser menu

A fresh browser navigation request can use the native app menu that
is already open. A cancelled input grant stays cancelled. The full
route must fit the action budget. Later steps of a batch and persistent
Chrome appearance edits cannot adopt an open menu.

Check the browser process, thread, owner, native menu hierarchy and
toolbar state. Require the four built-in menu commands and their
expected actions. For two popups, identify the expanded heading before
looking for a command in the child. Recheck the same toolbar, popup,
heading and target parent before dispatch. Leave unrelated submenus
alone. Restrict bookmark and history commands to the native command
group, even if a page title looks like a command. Use the original
destination checks to decide whether the operation succeeded.

### Requests across apps

Resolve the entire command and all optional model selections before
acting. Permit two to four distinct catalog apps in order. Verify and
hold the original panel, signed desktop images and existing processes.
For Store apps retain the verified versioned path and recheck before activation. Charge
the shared action budget for all required startups before the first
effect. Recheck missing windows before launching. Never replace a
vanished preselected window by starting the application.

Keep the original input timestamp across all groups. Verify the preceding
window before transferring focus or permitting the next startup. An
interruption, failed check or unexpected foreground change stops the
remaining actions. Do not close programs to undo navigation.

Only complete, verified sequences qualify for session replay. Regenerate
the request from known catalog and tool names. Parse it without inference
and require the same programs, routes and startup scope. Replay previews
that command and takes a fresh grant. Never cache process IDs, focus
permission, window handles or user text in the replay entry.

### Describing a navigation goal

For named navigation require an explicit app for each group or a previously picked window.
Match common English descriptions against whole phrases for the target
app. Convert each match to an existing catalog destination and validate
the complete route again. Reuse the same startup, voice and budget
permissions as literal view names. Ambiguous requests for File Explorer
within VS Code require disambiguation. Opening a menu gives no permission
to change a setting, execute a command or edit content.

For remaining descriptions require local AI opt-in. Split the request
into at most four steps before inference. Keep exact routes out
of the prompt. For each unresolved step, restrict candidates by program
and vocabulary in that step. Never include window data or material from
the accessibility tree. The model can select a view ID or decline.
Treat its answer as untrusted. Validate completion, keys, types and
membership for every step. Reject duplicate keys, extra steps, partial
answers and out-of-scope IDs. Replay the proposed names through the
fixed parser to check order and terminal views before dispatch.

Monitor the original input boundary through inference. Revalidate
the picked process afterward. Never acquire a new window, transfer
focus or launch a program on a partial plan. Navigation verification
confirms which destination opened. The model can still misinterpret a goal.

### Workspace plans

In unconnected Windows Ask, “Help me” and “Set me up to” can also
introduce a workspace plan. Resolve each clause independently. A
complete description must match one catalog tool, or use inspection
vocabulary with project or browser cues. The only implicit local AI
scope is VS Code. Require a named browser. Never pass app choice,
ordering, startup permission or arbitrary arguments to the model.
Unsupported clauses, repeated destinations and conflicting orders
stop the whole plan. For unordered goals, group views by app and
place any popup last. Preserve explicit “then” order or decline.

Previewing a plan requires no model call or app access. A local AI
choice always requires a manual Run plan action. Implicit plans can
run automatically only with navigation enabled and startup disabled.
For explicit “Open [app] to [goal]” plans, bind each group to its
named catalog app and preserve order. Reject repeated app groups,
additional app scopes, nonfinal dialogs and unsupported goals.
The Run plan button permits starting only those named apps. Automatic
launch requires exact destinations and both session permissions.
Validate the request again on the worker, use the named sequence
checks and verify each destination.
Save only verified fixed routes for replay. The selected app may be
different from the user's usual editor. An ordinary launch may restore
a private document or contact a service. Interrupted actions may leave
views or dialogs open. This feature grants no permission to edit them.

For AI-assisted workspace plans, keep up to 16 session-only entries
after complete verification and a successful round trip through the
fixed command grammar. Index destination IDs by a digest of the parsed
goals, candidate lists, app order and explicit launch flags. Someone
with memory access could guess inputs from the digest. Never persist this table,
window handles or permissions. Check automatic eligibility against the
original plan. Recheck each cached view against the current menu of
choices, fixed grammar, cost and live targets. Remove the match before
dispatch and restore it only on verified completion. User-enabled
background model preparation is independent of this lookup.

## Changing a VS Code display preference

Request a single explicit change in a picked, writable window. The menu
action needs a separate button press even with automatic navigation
enabled. No launch, model selection or arbitrary command is allowed.
Check the pinned VS Code installation, signature, process, window, input
boundary and workbench. Limit access to the built-in Minimap, Breadcrumbs
and Sticky Scroll checkboxes under View → Appearance.

For a short follow-up such as “Turn it off”, keep just one observation
in memory for up to two minutes. Bind it to the picked window, process,
active connection, app, setting and observed value. Chrome must still
expose the original Appearance document and control. VS Code can recreate
View on popup dismissal. After the read, require a single closed View
in the original workbench and menu bar before recording its identity.
The follow-up requires a separate review and manual confirmation.
Recheck identity and value before acknowledging any write. Consume the
review on use and keep native identities out of audit events.

VS Code exposes a writable value pattern on these checkboxes. The helper
never reads or sets that value. Require the exact checkbox role, path,
label, checked class, icon and toggle state to agree. Reject text patterns,
passwords and editable descendants. Keep the same menu identities while
waiting for the controller to recheck the grant. Only one toggle may
follow that acknowledgement. Never retry a dispatch with an uncertain
result.

VS Code may rebuild its menu bar after a change. Recheck the original
process and workbench, then bind one fresh bar for verification. Observe
the new setting twice. Keep only the setting, before and after states
and a fingerprint of the verified window and menu in memory. Require a
matching fingerprint and state before undo. A no-op preserves the previous
receipt. A stale undo, new connection or uncertain write invalidates it.
The editor controls persistence and synchronization. There is no direct
write to the user's settings file.

## Office ribbons on Windows

For both picked windows and named requests, verify the signed Office16
image and keep it locked during navigation. Match the process, window
class, visible ribbon and selected tab. Only routes embedded in the
helper may select a tab or expand a dropdown in its expected group.
For one further expansion, require a unique enabled menu item under the
expanded parent, directly or through one menu container. Reject detached
popups and leaf commands. Recheck the parent and child after expansion.
The model can choose a route ID but cannot supply a label or operation.

Recheck the selection, target identity and interruption signal after
pointing. Use UI Automation selection and expansion patterns only.
Never invoke a split button's default command, choose an item, inspect
document text or simulate mouse or keyboard input. Verify the resulting
state. A dropdown ends the request. Failed verification may leave a tab
selected or a menu open. Office add-ins can react to navigation, so use
trusted documents and installations.

## VLC tools on Windows

Require one verified VideoLAN installation in Program Files, a matching
process and a visible enabled Qt 5 player frame. Use Microsoft Active
Accessibility to read only the menu hierarchy needed for Tools.
Check the closed popup, exact English command with mnemonic, enabled
state, bounds and default action again after showing the pointer.
Cancel before invocation if the input guard trips. A conflicting visible
window on the UI thread blocks the action.

The six fixed commands open dialogs. Invoke the leaf once and end the
sequence. Verify a single dialog on the player thread by window class,
title, expected ownership, accessible role and selected tab or Simple
Preferences layout. Qt exposes the current page on its tab list. The
titles alone cannot distinguish paired pages. An unexpected layout
stops verification and leaves the window for manual review. Never retry,
click through a dialog or inspect media fields. The lab's separate
portable player host is excluded from the application.

## Windows editor tools

Only the verified, non-elevated editor window can receive a request. Preview
has no authority to navigate. A one-time Open or the current window's
Enter and voice switch authorizes opening fixed views and dialogs. Picking a
different window clears that switch. A local model may select one listed
destination per requested view. It cannot supply a menu string,
keystroke, command ID or path. The helper receives fixed action names.

VS Code requires the Windows workbench and its live view or menu structure.
Check the selected view between steps. A missing sidebar tab can use
the View menu only before dispatch and only if spare actions remain
after reserving all later steps and startups. Do not retry an uncertain
action. When a sidebar lacks a selected tab, require a matching workbench
title and adjacent action strip. If its accessible name is stale, require
aligned bounds and another view-specific control. Never use the title of
an open file to infer sidebar state.

When a requested top-level menu is absent, resolve a single **More**
or compact **Application Menu** button in the workbench menu bar.
Require one additional action before opening it, including when the
sidebar fallback already costs an extra action. Validate the bar,
button, intervening items and popups against their live accessibility
identities at each level. Stop if another branch appears, the source
view changes or any identity becomes ambiguous. Never resize a user
window or change visibility settings to expose a control.

When there is no named Problems or Output tab, a narrow panel must
have an **Additional Views** switcher beside the expected action bar
and panel controls. Check their alignment and require either the
Problems filter or the Output document container directly under the
workbench. Do not read filter values, log lines or diagnostics. A
missing, differently arranged or stale control can prevent verification.
These routes do not extend the permission for appearance changes.

Check fixed menu labels separately from the optional keyboard shortcut.
Only a restricted key or chord suffix is recognized. Never interpret
it as input. Require the exact built-in View → Run label and Ctrl+Shift+D
suffix to open the Run and Debug sidebar. Never select a debugger action.
Electron can mark a newly opened
menu item offscreen. Require its exact branch, label and class and bounds
inside the window before invoking it. Never type into the palette or run a
command. KiCad resolves one enabled menu command in the current editor and
rechecks the live menu ID before dispatch. Verify the owned dialog or a
new viewer on the same editor thread. Never press OK, run a simulation or
apply settings. No automated retry after uncertain dispatch.

Stop cancels remaining actions. It cannot undo a menu command already
delivered. Standard install paths and live UI checks do not establish
that a workspace or extension is safe. Use trusted editors and projects.

## Windows game opening

The experimental game commands require the expected signed Chrome or
Edge executable. Only a click authorizes a new game window, opening,
continuation or undo. The native helper checks the top-level
document address against `https://neal.fun/password-game/`, with no query
or fragment. It checks the tab strip, process lifetime, window, document,
editor identity and expected value again before writing. It rejects
visible popups, exposed nested documents, password controls and extra
editors. UI Automation can only report what the browser
exposes. The site controls its own markup and can read the synthetic text.

The local solver extends its own bounded text using a fixed interpretation
of the [early rules](https://gigazine.net/gsc_news/en/20230629-the-password-game/).
Only fixed numeric labels outside the editor inform progress. No page
instructions, clipboard, global input injection, submission, OCR, model
prompt or arbitrary user text participate. The initial entry must be empty,
allowing an empty paragraph break.

The native helper accepts only exact incremental opening prefixes and
fixed complete entries. The compact opening and the final incremental move
can carry a phase index from 0 through 7. No partial compact entry is a
valid command. The helper expands the index to a moon and an egg before
the last Roman numeral. The incremental variant requires the existing
tab's verified Rule 8 prefix, a visible Rule 9 and a single writable edit
box. Undo checks the exact symbols from the original turn.
The estimate uses UTC and a short lunar longitude approximation. It does
not rely on an external service. The opening plans for later rules without
reading any human response. A visible Rule 11 through 35 label blocks
editing even if the field is empty.

**Existing tab.** Pick a writable window. In a single accessible edit
box, Solve attempts the whole opening in one edit. Play
performs up to eight incremental edits, limited by `safety.max_batch`.
A continuation or undo needs the last verified entry in memory.
The Quick bar offers only a one-shot solve on a click, retaining no
permission to edit again. The browser must already be on the exact
game page. The shortcut does not launch or switch tabs.

**New game.** A separate request opens the fixed URL in a new browser
process with a unique local profile, requesting private browsing with
extensions and sync disabled. Profile contents can persist in Windows
Temp. This is a real website visit. Browser policies can affect private
mode. There is no browser debugging endpoint. Before editing, require
the launched PID, a new window, one tab, two stable observations, the
current foreground, the original input tick and the exact generated
opening. There is no subsequent edit grant or undo receipt.

One-shot solves can use a keyboard-focusable ProseMirror group
with a uniformly editable text range in a single-tab window. This
includes a picked regular window and the Quick bar's original window.
No incremental play, continuation or undo is available for a group.
Compare range endpoints against
the expected prefix. Send one Unicode character at a time directly
to the bound browser window with synchronous, time-limited
[Windows character messages](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-char).
Between the two UTF-16 units of a symbol, recheck the window, input
history, focus, document, editor and rule. Verify the exact prefix after
the full character and wait for authorization to continue. Interruption
can leave a partial character. The controller cannot supply other text.
The click-through progress caption uses verified character counts only.
No editor text enters the caption.
The check and the window message are separate operations. A page can
change focus in between. Treat the website as an external recipient of
the entire synthetic entry.

Physical input, focus loss, a provider
failure or missing progress stops further moves. An in-flight write
can still finish. An uncertain write is never retried automatically.

Seeing Rule 10 ends the opening. It does not establish a win. Logs record
the outcome only. A separate helper compiled in the isolated test harness
accepts one pinned, offline form and rejects the public site. The test
desktop simulates foreground and input timing. The packaged helper has
no option to select a test address.

## Windows Sudoku

The browser menu permission does not grant puzzle edits. Require a specific
action or a separate, per-connection opt-in for Enter and voice. Undo always
requires its button. Use a picked window, one matching named browser
window, or a verified board from this session. Named requests require
an unelevated caller and a signed browser in a standard location.
The board reference grants no general desktop connection.

Automatic practice startup needs both puzzle and startup permissions.
An explicit open button permits one new window. Request private browsing
with the inert offline board. The browser can still load its profile,
start network activity or apply administrator policies. Compare window
handles from before and after launch. Require one new ready window
belonging to the verified browser, even if a running browser received
the launch. Require the exact requested page digest and the expected
starting digits before writing. Never adopt an existing window for a new
board. A stop leaves any newly opened window in place.

To resume, verify the same process, start time, window, document, table,
cell identities and clue layout. Reject a different board even if it
uses the same template. Named existing-board requests require a unique
window unless resuming the previous board or reviewing its undo.

Accept only the pinned script-free data page or the direct HTTPS Web Sudoku
board on the east host. The user must trust that website and the browser
profile. Websites and extensions can observe edits and change the page.
An address match cannot prove the behavior of page scripts. Do not use this
with confidential data. The practice board appears in the browser launch
argument. No cell values, page address or undo data belong in run logs.

Require one visible 9×9 board, consistent field identities and a unique
solution. The private pipe sends a digit grid and ordered cell indices
with fixed reason codes. The native helper verifies the indices are an
exact permutation of the changes. Retain the same order for partial
undo. Only a new solve request matching the interrupted board identity
and every recorded digit can extend the original undo. A single move
starts a new undo record. Recheck the UI Automation target immediately before writing a
digit through the matching accessibility object. Check each result and
verify the entire grid between batches. Stop on mismatches without retry.
While stopping, observe an already-issued write briefly to record a possible
undo. A stalled accessibility call may prevent that final check. After
a short grace period, stop only the owned helper. Do not clear an
entry unless the prior connection, board identity
and complete post-action grid still match. An interrupted provider,
navigation or process exit can leave changes that require manual review.

## Automatic setup and configuration

Assume the user trusts the extracted release, the operating system and
the Python launchers on their PATH. On Windows, verify the two packaged
setup files before use. Test Python 3.11 or newer with Tk in isolation.
If unavailable, install only the private Windows runtime with the app.
Preserve the bundled edition on update. No global Python, PATH or power
policy changes. An external Python can disappear after installation.
On Linux, distribution packages may require network access and elevated
package-manager rights. Request permission for that step, never run the
application installer as root, and exercise the package step with test
doubles only. No model downloads or automatic app actions during setup.
Test UI rendering against synthetic settings in an offscreen window.

## Windows offline bundle

Assume a trusted 64-bit Windows account with .NET Framework 4.8, a
private local temp folder, a private local app folder and enough space
for unpacking and retaining prior releases. Only the build needs the
pinned CPython archive. The installer runs as the current user and
must never request elevation. Leave system Python, registry, PATH and
other applications alone. Never copy the interpreter from a developer
environment. Preserve the upstream license. Validate the runtime before
loading and refuse unexpected files or links during maintenance.

Test setup only in synthetic profiles. Verify replacement of the actual
prior build, interrupted upgrades, profile locks and data retention.
Keep the setup digest separate from the downloaded binary. Embedded
hashes do not establish publisher identity. The executable is unsigned.
Interrupted extraction may leave temporary files. The private runtime
must receive fixes via a newer Open Computer Use package. No kernel or service
installation, automatic download or permanent startup task is needed.

## Per-user setup and preferences

Use a trusted Python 3.11+ interpreter with Tk, a verified offline setup
file, and a private home or local application directory. No administrator
rights, service, PATH changes, startup task, telemetry or package download
are required. Windows automation uses the installed .NET Framework. Linux
desktop features need the distribution's GTK, AT-SPI and X11 support.
Ollama and model storage are separately managed. Never accept an update
from an unverified source. Embedded hashes detect corruption only.

Installation creates an owned application tree and separate user data.
An exclusive process lock prevents maintenance during a managed session.
Updates retain the previous build for recovery. Uninstall deactivates
the application by moving only the verified build to recovery. It retains
user data, logs, saved work and models. Recovery folders use disk space.
An interrupted rename may require reinstalling. Refuse unexpected files,
links and unrecognized installations. A same-user attacker can still
modify local files. Settings take effect after restart and cannot disable
dry run or password protection. Exercise maintenance only inside temporary
test profiles. Do not install into the developer's actual profile.

## Command descriptions in visual hints

Assume conventional English command names. Only a complete supported
description may suggest one exact button or menu item. Prefer the
original label, refuse duplicates and preserve quoted names. Never
activate a suggested control. A unique label can still have an
unexpected meaning, so mark it Possible. No new permission, model
download or screen capture is required. Exercise synthetic controls
only. The existing language sets inform development. A comparison
against a pinned matching function cannot establish product parity.

## Preparing Windows helpers

Assume the installed package, framework compiler, Windows directory,
temporary directories and current user account are trusted. The main
panel's Prepare AI button may compile the four desktop bridges and ink
helper in parallel with model loading. This needs local process creation
and temporary file access. No administrator rights, network access,
desktop inspection or control permission is needed for compilation.
Document-only preparation skips this work. Keep executable bytes only
in the current run's memory until release. Use a fresh private directory
per invocation. Never cache PIDs, controls, permissions, fixture builds
or overlay content. Compilation can compete for CPU and trigger antivirus
scans. A running compiler may finish after cancellation. Never wait on it
for a direct lookup or defer model eviction behind it. A compromised
same-user process or writable installation remains outside this boundary.

## Local interpretation shortcuts

Assume one-tab relative directions describe navigation. A request to
shift a tab can also mean reordering, so preview the proposed selection
and never reorder. Restrict display synonyms to Windows requests and
leave control names and approval checks unchanged. No new privileges
are required. Both historical language sets now inform development,
so improvements on them cannot establish performance on unseen tasks.

## Startup inventory and local diagnostics

- The panel may read the configured loopback daemon's tag list once
  after rendering. Run in a separate worker, never on the desktop
  dispatcher. Do not start a daemon, download or load a model, collect
  desktop content or enable routing for that check. Only report counts
  of local policy matches. An inventory can be stale or spoofed. Repeat
  discovery and require model admission before inference.
- Explicit startup and doctor commands may use a trusted per-user Windows
  Ollama installation on refusal of the default port if enabled. Acquire
  the model slot first. Shut down only our own child. Plain doctor reads
  inventory only. A full sweep spends time and VRAM on synthetic probes,
  follows explicit pull policy and never authorizes desktop actions.
  Validate the installed inventory before a live lab sweep. No model
  downloads or system service changes are needed for these tests.
- Refuse duplicate inventory names and ambiguous JSON. After a failed
  cold check release immediately and omit warm timings. Missing warm
  data must not be presented as zero latency. Third-party daemons
  remain a trust boundary. An interrupted or stalled service can
  delay cleanup. Keep role limits and explicit eviction checks active.

## Model ownership across installations

Assume a shared GPU within one Windows host or Linux network namespace.
Acquire a nonblocking OS resource before starting a private daemon,
inventory for inference, model loads and swaps. Hold it through normal
unload and private child cleanup. Retain the checkout lock for older
copies using the same runs folder. No elevation, network listener,
system changes, background service or persistent credential is needed.
Use a named Windows event or an abstract Linux Unix-domain socket.
Only handle lifetime matters. No data crosses it. Deny admission when
unavailable. Another process can reserve the name and deny service.
Older builds in different folders, separate Linux network namespaces,
other applications and orphaned model servers do not honor this lock.
An owner crash releases the OS resource but cannot prove GPU cleanup.
Require idle Ollama, retain the residency checks and keep the service
dedicated. Test owner exit with synthetic workers only. Never kill
another application or unload an unrelated model.

On a single NVIDIA board, a per-candidate NVML handle samples free memory
without creating a CUDA compute context. Windows loads the driver library
from System32. Linux checks fixed absolute system library paths. On Windows,
a missing library, ambiguous device or missing reading blocks GPU loading,
including the first probe. The CPU planner has its own RAM checks. On Linux
an initially unavailable sensor leaves the configured cap and service
residency checks in effect. A failed read or loss
of a previously established monitor on the same client stops GPU probing.
The planner uses CPU placement and skips this monitor. Preflight subtracts
the reserve from free bytes. Once loaded, the model is already included
in used memory, so the live reading is compared directly to the reserve.
This detects pressure at sampling time. It cannot prevent transient
oversubscription during loading, or allocations by other processes.

Windows Settings requires an explicit **Download** for one absent compact
model. Changing the role, endpoint or model list invalidates the offer.
The local pull uses a bounded streaming response, reports layer byte
counts and rejects redirects. The diagnostic CLI also requires an explicit
pull flag or policy. Use a trusted idle server with the same model store.
Disk preflight and progress checks use the local account's store location
and cannot reserve space or control an independent daemon. Stopping closes
the request. Ollama may retain partial files. If a second client replaces
a running model with the same tag, digest and context, the service cannot
distinguish those owners. Keep other clients disconnected while testing.

## Reviewed tab replay

Only an explicitly requested, previously verified tab route from the
same connection and starting state may use the separate replay pace.
Retain fresh approval, all native identity and focus checks, per-step
verification, the normal first-run pace and a separately reviewed undo.
Use only a disposable synthetic tab fixture on a lab branch. Observe
input timestamps and focus without recording key identities or injecting
host input. A stop can prevent subsequent actions but cannot retract an
in-flight provider call. A shorter pause leaves less reaction time.
Measure stop signals and independent selection counts during replay.
Synthetic stop timing cannot establish physical device latency.

## GitHub and recurring checks

The requested GitHub version control uses the authenticated personal
account and a private repository. Preserve Git authorship, including
commit email addresses. Send only the main bootstrap and reviewed
topic history. Check reachable history for sensitive paths and common
credentials before push. Keep model data, captures and raw runs local.
GitHub-hosted checks may read the private checkout and run synthetic
unit tests without secrets, real desktop access, model downloads or
write permissions. Hooks are local safeguards and can be bypassed.
Pattern matching misses some secrets and can flag benign examples.
Branch protection depends on the account plan. Neither passing tests
nor static checks establish the absence of vulnerabilities.

## Static HTML in Write

- **Assumptions** • A small local page has one heading and a short
  unordered list. Windows and Linux users choose the format and a
  trusted local folder. The installed browser, local account, filesystem
  and the folder's other writers must be trusted. The user checks
  factual accuracy. The model may supply plain text only. Open Computer Use owns
  the template. This does not implement a general website builder.
- **Permissions** • No AI until requested. Only the typed brief goes
  to the local router under the existing model admission and idle policy.
  No voice, shell, network lookup, screen capture or arbitrary code.
  A filename in the request can suggest a simple basename. It cannot
  grant directory access, file creation or browser launch. The user
  chooses the folder and explicitly opts into opening the result.
  Require fresh single-use approval of the exact content, name, format,
  folder identity and launch choice. Honor input and cancellation at
  dispatch. Create one new file exclusively and verify its bytes. Never
  replace or remove an existing file. Use fixed browser executables,
  separate arguments and an escaped local file URI after verification.
  Never invoke a user-supplied command, link, default file association
  or profile manager.
- **Risks** • Escaping and a restrictive content policy limit active
  markup. Text can still mislead, contain private data, or be incorrect.
  Sensitive-word checks are incomplete. Exclude credentials. A private
  window can involve an existing browser process, extensions, its own
  network activity or local policy. Private browsing is not isolation.
  Browser startup may fail after creation. There is a race between
  verification and browser readback. A failed save can leave an incomplete
  new file. Do not retry or delete it automatically. An input event after
  exclusive creation can prevent launch but cannot undo that write.
- **Test limits** • Local `lab/*` only. Use synthetic requests and
  disposable private folders. Windows tests use an offscreen panel
  and either a simulated viewer or an isolated profile. Linux uses a
  disposable guest provisioned from the verified base image with signed
  distribution packages, no drive mounts or Windows interop. Run the
  browser unprivileged with an ephemeral profile, private X11 and D-Bus,
  no external network and no host GPU access. Never disable its sandbox.
  Relay only the fixed synthetic drafts by index. Verify the saved
  structure and the open browser page independently. Report different
  editors, browsers, platforms, automated review, cold and warm timing
  and any incomplete trials. Retire only the verified test guest.

## Local startup and cold latency

- **Assumptions** • On a single-user laptop the default Windows
  loopback port may be closed. An installed, trusted Ollama executable
  may serve a private session only after an explicit refusal. A reachable
  configured server remains authoritative. Port activity alone does
  not imply that a server is ready to process a model request.
- **Permissions** • Time only this application's connections to the
  configured loopback endpoint and its own child. Any Windows socket
  options apply to that socket only. No firewall, registry, service,
  boot or global network changes. No listening on external interfaces.
  Use the existing per-user installation with cloud access disabled
  for private service launches. Use the installed, dynamically selected
  model, explicit context, keep-alive and unload. No pulls or training.
  The optional Windows fast path may query NVIDIA's system management
  library for a single device, driver version, capability and free
  memory. It may select an installed CUDA backend only for its own
  child. Keep existing GPU overrides and fall back to ordinary discovery
  when the installed combination cannot be identified. No driver or
  binary changes. A free-memory sample is a conservative preflight
  estimate and can become stale. Keep the post-load checks.
  **Prepare AI** is opt-in for one bounded session. Its only prompts are
  synthetic smoke checks. Preparation grants no access to the current
  brief, app, screen, files, microphone or other controls and does not
  enable AI routing. Retain the configured TTL, manual release, Esc
  cancellation and the admission lock. Do not queue a user request
  behind this work. The user must be able to keep typing or use direct
  commands. Stop or expiry can precede actual server cleanup. Closing
  waits for release. Never register a background Windows service.
  Use synthetic prompts on a local lab branch and temporary folders.
  For end-to-end comparisons use the isolated Writer guest described
  below, then retire only that verified lab instance.
- **Unresolved risks** • OS scheduling and retries, GPU discovery,
  antivirus and disk caching can affect startup. An existing or
  concurrently started service may be busy. A timeout cannot prove
  that the daemon is absent. A listener is not an identity guarantee.
  Loopback services and the local account must be trusted. Restrict
  private-process cleanup to the exact child launched here. Keep the
  model slot exclusive and avoid introducing concurrent loads, including
  while a cancelled request drains.
- **Verification** • Compare the same cold tasks with both packages.
  Separate service startup, load, generation, warm throughput and
  release. Verify real responses, admission, cancellation and cleanup.
  Report the cold intervals even if they remain slower than the
  published comparison. Verify degraded paths with synthetic tests.

## Creating a new document

- **Assumptions** • The user wants one new editable DOCX in a trusted,
  private local folder. Only the user chooses the destination. Input is
  typed in a separate drafting window. Text can be composed manually
  or generated by the installed local router. Only the request is sent
  to the model. No file contents, folder names, other windows or
  clipboard data are needed. A word processor is optional for saving.
- **Permissions** • Local drafting is explicit. Never submit credentials
  or secrets. Show the whole draft for editing, the exact destination
  and whether a program will open. Saving is a `file_write` requiring
  fresh review. Start from verified absence and create exclusively.
  Do not change or remove existing files, including failed output.
  Never send a message, launch a shell or execute model output.
  On Linux only, an additional opt-in can open the verified new file
  in system LibreOffice Writer. No host Office automation in tests.
  Keep raw input, draft, file names and paths out of telemetry and Git.
- **Unresolved risks** • Models can fabricate facts, omit constraints or
  expose text provided by the user. Keyword checks cannot detect every
  sensitive request. The draft check compares counts of numeric strings,
  clock times, selected English calendar words and relative days. It can
  reject equivalent wording. It cannot prove that a name, meaning or the
  association of numbers with events is correct. It does not constrain
  manual edits. Review all details. Choose a folder without sync,
  untrusted writers or links. A local process with equivalent privileges
  can still race a check. Partial output may remain after a storage or
  verification failure. Once creation starts, finish verifying the new
  file. A stop can block opening, but cannot retract an issued launch.
  Trust the local editor, its profile, extensions and recent-file lists.
  Keep a created file for manual recovery. Automatic undo never removes
  a document. Linux opening requires an eligible guarded desktop.
- **Verification** • Use a `lab/*` branch and synthetic data in temporary
  private folders. Test collisions, links, tampering, expiry, cancellation,
  malformed replies, saving and independent document readback. Use the
  signed local Ollama installation with one installed model at a time.
  Provision signed packages only in a verified disposable Linux guest.
  Run Writer as an unprivileged user with isolated home, display, bus,
  mounts and network. Remove only this test guest after verification.
  Compare the public letter task with the app substitution disclosed.
  Avoid inferring full product rankings from one benchmark.

## Interrupting local inference

- **Assumptions** • Each session has a single desktop dispatcher. Its
  UI and accessibility objects stay on the owning thread. Only model
  startup, selection, calls with already approved inputs, response
  parsing and cleanup can move to a background worker. Existing input
  events, focus checks and review rules still govern desktop interaction.
  The panel can discard an unfinished AI preview. A walkthrough must
  poll for physical input while it waits for a model.
- **Permissions** • Use an already authorized local AI request or a
  synthetic lab request. A stop may interrupt the current request's
  own loopback connection. Do not signal a shared server process, stop
  another client's request or adopt a resident model. Keep the model
  lock during cleanup, retain the residency checks and explicit unload.
  Tests can use temporary loopback responders, the signed per-user
  Ollama with existing weights, an inactive Windows desktop and the
  disposable Linux fixture guest with signed dependencies. Only the
  guest's private display may receive synthetic global input. Avoid
  personal data, external prompts, downloads of weights or training.
- **Unresolved risks** • Network libraries, the local server, model
  loading and providers may take longer to stop than the UI. A request
  may already have reached the server. Closing a connection cannot
  prove exactly when GPU work stops. Direct commands must stay available
  while a cancelled turn drains. A second model request must wait for
  a fresh user request after cleanup. A failed unload must be surfaced.
  Shutting down must wait for cleanup. Polling latency varies with OS
  scheduling. A stop cannot undo an OS operation already sent.
- **Verification** • Time return and cleanup separately. Exercise cold
  and warm calls, a stalled response, takeover during guidance, repeated
  cancellation, late replies and release failure. Check that no hint
  or action slips through and that the next model admission remains safe.

## Resolving phrases before inference

- **Assumptions** • A user asks for a temporary visual guide in a trusted
  app. Short English phrases can express an existing control title using
  a property, a color swatch or an alternate spelling. An explicit role
  may help resolve a one-word spelling slip within a longer name. The
  literal name takes priority. Quoted lookups stay exact. A transformed
  name has to match a unique eligible control and remains a possible
  match even when it seems obvious.
- **Permissions** • Use the same per-process read-only accessibility
  connection and temporary click-through overlay. The new rules run on
  CPU and need no model, screen capture, microphone or file permissions.
  User opt-in still governs local AI after eligible misses. No new
  actions, persistent aliases or additional app data in prompts.
  Test only on lab branches, with synthetic controls on an inactive
  Windows desktop and in a disposable Linux guest. The guest may
  install signed Alpine test packages before isolation. Use the
  existing private X server, test pipe, single-model limits, eviction
  and removal of the verified temporary guest after testing.
- **Unresolved risks** • An apparently unique completion can still
  describe the wrong thing. Words can denote roles or literal text.
  British and American spellings can coexist. A changed label, duplicate,
  hidden control or delayed accessibility update can invalidate a match.
  Avoid sensitive apps and requests. A supported phrase may be declined.
  The known misses influence development. Report those separately from
  new cases and keep the latency and scope of each comparator explicit.

## Local AI and informal control names

- **Assumptions** • The user wants visual guidance in one trusted app.
  English labels, short requests, a stable accessibility tree and time
  for a cold local model to load are needed. The automatic path may
  transform a user's words into a plausible toolbar label. The app
  must independently expose one exact matching control of the requested
  role. A familiar command such as Print can also come from the fixed
  command dictionary. Only an explicit, separate user review can store
  a single suggested meaning for that connection.
- **Permissions** • Use the existing process grant and the optional
  local AI switch. Only the user's unresolved phrases, a static prompt
  and a JSON schema go to the loopback router. No screenshots, values,
  app labels or identifiers enter that prompt. No automatic downloads,
  external requests, additional UI permissions, microphone, clipboard
  or key injection. Preflight all steps and use the existing stop
  monitor. Generated words are only search terms, never click targets,
  keys, paths, shell commands or approval. A walkthrough cannot arm an
  action, request a crop, remember guesses or change the selected app.
  Tests can use an idle verified local Ollama installation with one
  resident model, the configured context, TTL and eviction safeguards,
  synthetic offscreen Windows apps and the private Linux fixture guest
  with its existing isolation and cleanup rules. The guest receives
  only synthetic test data and code. No personal documents or prompts.
- **Unresolved risks** • Local inference can misinterpret shorthand,
  omit modifiers or put steps in the wrong order. Word overlap and
  exact lookup reduce these errors without proving intent. The user
  can type private words. Keep sensitive windows and phrases out of
  guidance. Input during a blocking local model or provider call may
  leave it running until it returns. Any latched stop must prevent
  further drawing. Layout changes after a check and failures of the
  underlying desktop provider remain possible.
- **Measurement plan** • Recheck the four informal misses in the
  earlier lab, preserve the standard command cases, and add unrelated
  wording, distractors and negative requests. Compare grouped and
  separate generations on the same tasks. Verify timing, residency,
  exact identity, dismissal, interruption and model-free replay
  separately. Development examples and synthetic control names do
  not establish general product performance.

## Shortened names and spelling slips

- **Assumptions** • The connected app is trusted. The user requests a
  visual hint for a button, checkbox, menu item, radio button, tab or link
  and provides its role. A plain exact label always takes precedence.
  Only after a miss may a short English name identify one control.
  Test word prefixes, phrases, initials, neighboring transposed letters
  and one omitted internal letter. Quoted labels, hotkeys, positional requests, reviewed meanings,
  AI proposals and action targets retain their existing matching rules.
- **Permissions** • Compare eligible accessible names inside the chosen
  process adapter, using no additional app or model grant. No editing,
  activation, new input listeners, label logging or image capture for
  partial hints. A walkthrough may include a clearly marked possible
  match. Revalidate all candidates during display. Tests may create
  synthetic applications on a private Windows desktop and in a disposable
  Linux guest. Use the same isolated, unprivileged harness, reviewed
  local dependencies and pinned Freefall source as the position tests.
  Disable guest networking, drive mounts, interop and GPU access for
  those tests. Retire only this run's checked and stopped guest.
- **Unresolved risks** • A unique partial label can still mean the wrong
  thing. An initialism can have unrelated expansions. Providers can
  omit alternatives, misreport roles, recycle identities or update
  between checks. English filtering can miss localized or stylized
  labels. A blocklist cannot detect every sensitive or consequential
  command. A hint is never authorization to use a control.
- **Evidence plan** • Preserve the prior 72 decisions and rerun those
  prompts and the six upstream cases. Separately test other applications'
  vocabulary, collisions, misleading substrings, wrong roles, short
  words, sensitive names and near misses. Report refusals and wrong
  targets separately. Observe matched hint placement, changes while
  displayed, focus and the fixture activation count. These are authored
  development tests, with no claim of independent generalization.

## Position and repeated control labels

- **Assumptions** • The user names an accessible, enabled control in one
  trusted process. Numbered matches use screen order, top to bottom and
  left to right. A relative request assumes a unique reference and a
  target in the same visual row or column. App layout, reading direction,
  accessibility names and zoom can change this interpretation. If a
  label, reference, role or order is ambiguous, withhold the hint.
- **Permissions** • The existing process grant allows local comparison
  of eligible accessibility names, roles, identities and rectangles.
  Position lookups are visual guidance only. They cannot select anything,
  grant write access, request a crop, send keys, read field values or
  pass app text to a model. Normal password and editable exclusions
  remain in force. Real-world use assumes a trusted local desktop.
  Tests require a lab branch, synthetic applications on an inactive
  Windows desktop and an unprivileged Linux guest with a private display
  and bus. Only the guest receives the pinned Freefall decision source
  for execution, with no network, GPU, interop or personal files. No
  external agent, cloud access, weights, training or uploads. Only that
  verified, stopped guest can be retired.
- **Unresolved risks** • Providers can mislabel or omit controls, recycle
  identities or report stale visibility. A covered or changing reference
  can invalidate a placement. Similar labels and partial words can be
  misleading. Never rely on an overlay as permission to act. A transient
  annotation can remain visible between validation checks. Scope,
  language and layout biases affect comparisons. A refusal on an editable
  field counts as a miss when the published fixture expects a field.
  Isolated matching omits capture, provider, retry and model costs.
- **Comparison design** • Retain all six public resolver cases. In a
  separate GTK test, give both matchers identical synthetic role, title
  and rectangle data in the order exposed by the provider. Vary button
  names and order. Include ordinary names, numbered duplicates, relative
  positions, abbreviated or partial wording and requests that should
  be refused. Report correct targets, misses and wrong targets apart
  from correct refusals. Define expected IDs from the fixture layout
  before running either matcher. Verify the real accessibility path
  separately. These tasks exercise features known during development.

## Numbered control walkthroughs and interruption trials

- **Assumptions** • A walkthrough describes two to six visible controls
  in one trusted, stable application. The user specifies each annotation
  and a label or [role with a partial name](#shortened-names-and-spelling-slips).
  English action words and unambiguous accessible labels
  are required. A supported Windows desktop or local X11 display with
  XInput2 can supply input and focus change signals. The comparison
  criterion is cancellation on the first ordinary user input during a
  pending batch. An application that deliberately tolerates incidental
  motion or lets the user work during a guide has a different preference.
- **Permissions** • Use the existing selected process and read-only
  accessibility grant. Read eligible labels and element geometry to
  locate and recheck each target. Allow transient, click-through numbered
  annotations. Monitor input presence and foreground identity during a
  walkthrough without retaining keys, positions, window titles or labels.
  No app actions, key injection, image capture or image transfer in
  this path. Only [opt-in interpretation](#local-ai-and-informal-control-names)
  can load a model during preflight. The offline lab needs synthetic fixture windows,
  an inactive Windows desktop, a temporary Alpine guest with signed test
  packages and compiler, a private Xvfb server and isolated session bus.
  Only the lab's own X server may receive synthetic interference.
  Compare the inspected, pinned Freefall input decision code only in
  the unprivileged, disconnected guest. Do not run another desktop agent
  on the laptop. Only this run's stopped guest under the project may be
  retired. No user files, accounts, downloads of weights or training.
- **Unresolved risks** • An app can provide stale or misleading information,
  change layout or hang during inspection. A forwarded input can arrive
  during a provider call or paint. A scheduled annotation can be hidden
  or briefly outlive cancellation. Timing resolution and coalescing can
  hide input changes. Tiny involuntary motions can cause early stops.
  Missing permissions or unsupported desktops may prevent tours.
  Lab event replays compare interruption policies only. They cannot
  establish end-to-end speed of other clients, model quality, physical
  monitor latency, comparative overlay accuracy or general superiority.

## Numbered photo renames

- **Assumptions** • A user picks one trusted local folder containing only
  ordinary, singly linked photos and can write alongside it. The parent is
  private. No other writer, sync client, mount change or untrusted process
  can modify that tree during the operation. Use a standard desktop account,
  a fixed Windows disk or a supported local Linux filesystem. Order is by
  original name, case insensitive. Only a bounded, explicit, ascending
  range is supported. Keep the exact extension of every file. Filenames
  are restricted for legibility. File type is inferred from the suffix.
- **Permissions** • Preview can list the selected folder and read each
  photo to compute its digest. Only the human-approved file_write mapping
  may create one new recovery JSON beside the folder and change names
  inside it. Recovery requires choosing the same folder, a trusted
  receipt and reviewing the inverse mapping. No image decoding, shell,
  overwrite, file deletion, recursion, clipboard, screen capture, raw path
  from a model or automatic retries. The optional local router gets a
  masked numbering request only. Approval needs a readable foreground and
  input boundary on Windows or local X11 with XI2 on Linux. Lab work
  uses fresh synthetic files in a private temporary directory on lab/*.
  The benchmark can preapprove that fixture only. It needs an image
  encoder, optional installed loopback Ollama model, offline packaging,
  a private test window and temporary Alpine guest with signed packages.
  Guest tests run unprivileged without network, GPU or host drives. Only
  that verified temporary guest may be unregistered. No personal files,
  model pulls, training, competitor installation or uploads are needed.
- **Unresolved risks** • File operations are individually atomic. A stop,
  crash, locked file, changed input, power loss, storage failure or expired
  review can leave a partial batch. Never auto-undo after interruption.
  A receipt records names, identities and digests in plaintext, inherits
  local protection on Windows and is retained after undo. Keep it private.
  It is an inverse mapping, not a backup of image bytes or proof of origin.
  Changed or missing files can block recovery. Local malicious writers can
  race checks, particularly between the last Linux name lookup and rename.
  OS input timestamps and checks have finite resolution. A dispatched
  move cannot be recalled. An AI veto can decline a valid request. Tests
  use synthetic photos, typed input and preauthorization. Different OS,
  storage, encoders, input method and permission prompts limit comparisons.

## Repeated directions and browser measurement

- **Assumptions** • A repeated list of directions describes a cycle. The
  approved list shows the entire path before any real app selection.
  Only explicit tab-strip requests can map horizontal directions to live
  navigation. This assumes logical tab order. Right-to-left and vertical
  layouts may differ. The browser experiment assumes a reviewed, pinned
  offline benchmark document and a fresh empty profile in a disposable
  Linux guest. Each test starts from a freshly loaded document.
- **Permissions** • Live tab changes retain the existing process grant,
  native accessibility checks and single approval. The test alone may use
  directional key events on a private Xvfb server after checking its socket
  owner and its child browser. No user-supplied PID, personal profile,
  system-wide key injection or clipboard is needed. A local lab branch,
  hashed public test fixture, signed Alpine packages, temporary writable
  storage and a disposable guest with host mounts, interop and GPU disabled
  are required. The unprivileged test runs in a private network namespace.
  An optional host-side loopback model check may receive synthetic test
  text only. No third-party agent, public game server, paid API, remote
  inference, credential, new weights, model training or upload is needed.
  Only the temporary guest belonging to this run may be unregistered.
- **Risks** • Synthetic key events can reach a wrong window on a shared
  desktop. Never run browser trials there. A focus change, unexpected
  acknowledgement, missing target, input or cancellation must stop the
  remaining path. A delivered key cannot be recalled. Reset the private
  test page between trials. An app can reorder tabs or interpret selection
  as an action. The browser and package supply chain carry residual risk
  even with isolation. The public results use other hardware, a different
  OS, potentially different agent settings and different input routes.
  The key counter alone cannot establish direction or solve a puzzle.
  A local result on one explicit request cannot determine general ability.

## Mixed requests in Ask Open Computer Use

- **Assumptions** • One grant covers one trusted, same-user process for the
  session. On Windows its main window must remain the same across helpers.
  One stable tab strip and independent, already visible Windows display
  preferences can be reviewed together. A final label hint can depend on the
  result. Linux assumes an X11 session with AT-SPI and one intended app window.
  Clauses are ordered by “then”. Each type of change forms one contiguous group.
- **Permissions** • A preview can read the requested accessibility structures,
  start local helper processes and draw temporary marks. Optional local AI sees
  individual unfamiliar navigation or preference phrases before review.
  The existing app grant, opt-in for changes and a fresh, single-use review
  are required for application changes, undo and replay. The final hint can
  only point. No click, generic key, filter, screen capture, new model, host
  configuration change, training or external transfer is needed for this feature.
  Lab work uses a branch, synthetic offscreen WPF windows and a temporary
  Linux test guest with signed dependencies, no mounted host drives and an
  offline virtual display. Only the verified temporary guest can be retired.
- **Unresolved risks** • A provider can change, hang or misrepresent an action.
  A setting can have side effects or persist after exit. A tab switch can replace
  elements or change another setting. A final hint may be missing, hidden or
  ambiguous. Linux apps may expose controls in another window of the same
  process. Inference can misinterpret a clause. Review every destination and
  setting. Input or expiry can stop the sequence partway through. Issued calls
  cannot be recalled. Only verified, still recognizable states can be restored
  through another approval. Undo history lives in memory and can be lost on
  disconnect, failure or a new task. A scheduled overlay may never be painted
  if the window changes. Lab results alone cannot establish product superiority.

## Assumptions

- The target is a single-user Windows or Linux workstation with a 6 GiB GPU, 32 GiB
  of RAM and an idle, trusted, loopback-only Ollama service. A dedicated daemon
  limits loaded models and parallel requests to one each. Multi-host inference,
  multiple GPUs and shared inference services are outside this test.
- Python 3.11+, Git and a writable checkout suffice for local tests. Setup uses the
  JSON subset of YAML 1.2. Candidate tags, context settings, reserves, batch limit
  and cancellation interval are adjustable within validated bounds.
- Rank reflects preference. The default context windows are 2,048 tokens for
  navigation and ROI and 4,096 for planning. The 512 MiB GPU and 8 GiB RAM reserves
  are provisional. Candidates are screened against reported sizes and a static
  budget. Active memory availability is not reserved.
- Startup, diagnostics and optional CLI or panel AI suggestions can load models. A smoke test can call the
  image path without a UI miss because it uses a generated blank image. Action
  execution in the Python sandbox and skill replay are in-memory, deterministic and model-free.
- A human reviews critic packets. There is no outbound critic client, remote URL,
  chosen source license, persistent scheduler or provisioned VM in this slice.

## Permissions

| Capability | Boundary |
| --- | --- |
| Checkout and Git | Write source, ignored logs and local Git metadata. Enable hooks for this checkout. No global Git changes. |
| Local diagnostics | Permit loopback HTTP, hardware queries, use of compute and RAM, and loading and unloading the diagnostic's own models. A dedicated temporary service may be started for verification. |
| Pulls and packaging | Check model terms, network access, available disk space and download cost before opting in. Package installation needs a writable environment with build tools. |
| Fixture actions | Preview by default. Applying `ui_nav` or `file_write` requires per-batch grants. A simulated save only toggles fixture state. Privilege requests are always denied. |
| Native fixture | Explicit `--native` on a lab branch allows a temporary build and a Windows process with its own offscreen viewer and overlay. The checked-in C# source must be trusted. The helper may invoke only its own three buttons. |
| Other applications | An explicit PID or the timed Windows picker selects a trusted app. `tabs --apply` grants explicit tab requests on Windows and eligible local X11. The panel requires separate approval per move or batch. Linux also requires opt-in before connecting. No global hooks or elevation are installed. |
| Control finder | Explicit finder mode or the `find` command permits eligible accessibility labels and filtered shortcut metadata for one chosen application. Results are hints only. The finder exposes no click, key injection or focus operation. |
| View settings | The separate Windows mode reads eligible display checkboxes. Each approval permits up to four reviewed `ui_nav` changes in a trusted main window. The CLI defaults to preview and `--apply` requires interactive confirmation. |
| Label review | **Review labels** brings a filtered set of control names into the panel. The separate approval button sends the displayed list, roles and request to local Ollama. A hint may show the chosen name on screen. |
| Visual fallback | In the Windows panel, **Review crop** grants an app render. **Check label** grants local OCR and a fresh render for comparison. Only the separate checkbox allows a single image request to the local vision model after an OCR miss. |
| Unnamed Windows tabs | **Open with OCR** allows the picked app to render unnamed tab headers locally for a named selection or two-tab comparison, verification and reviewed undo. This permission cannot start a model, replay a selection or click coordinates. |
| Annotation | The Windows palette starts one local process. Selecting a drawing tool grants it one stroke on the current monitor. The panel can grant its child foreground activation for that stroke. No screen reading, global input capture or permanent cursor change is needed. |
| Optional panel inference | On Windows a refused connection to the default port allows an on-demand, private Ollama process from the standard per-user installation. Only known installed candidates are eligible. No private service is started on custom ports. |
| Voice | Each microphone turn requires explicit activation, a focused app-owned window and Windows desktop microphone permission. Recognition, voice activity detection and endpointing use local CPU and RAM. |
| Remote services | Require endpoint authorization, transport and credentials, a data policy and human review before sending anything. Git pushes need a chosen remote and write access. Server rules need repository administration. |
| Recurring tests | Require an explicit schedule and a trusted fixture branch or a resettable VM with no host profile, real credentials or host input. No background job is created. |

## Ask Open Computer Use assumptions and permissions

- A user explicitly selects Ask and a trusted app. The PID, and the
  window handle for a picked Windows window, come only from the user.
  The OS must allow a process liveness check. Switching target requires
  a new connection. Selecting Ask grants preview access to the app's
  eligible tab, control and preference metadata. On Windows an explicit
  quoted filter request also permits reading the local WPF list and
  checking the current filter. App providers can lie or change.
- A request may combine tab moves, display preferences and a final hint.
  Those changes or a separate filter and selection require approval of the actual
  changes. Hints and shortcut lookups have no activation permission.
  A control label is data. It cannot supply a command. No screen capture,
  shell, system key injection, clipboard, file operation, network search,
  registry change, elevation or password access is part of Ask.
- Local AI is optional. Only eligible user requests and static instructions
  can reach the router in Ask. Filter text must be a quoted
  literal supplied by the user. No app content goes to the router.
  Sensitive-word screening is incomplete. Never type secrets or target
  sensitive apps. Model mistakes and language ambiguity can still produce
  valid but unintended previews. Check the PID, action and direction.
- Choosing another adapter, disconnecting or closing can lose the current
  undo history. Undo is a new review and can fail if the app changed.
  A stopped operation may already have changed a setting, selected an
  item or left a filter in place. Even a local change can trigger
  application-specific actions. Use only trusted, reversible controls.
- Validation uses synthetic requests, offscreen child windows and lab
  branches. Physical input must still stop queued changes. An interrupted
  lab run is not positive evidence for a successful change.

Ask holds a limited-query Windows process handle or a Linux process
descriptor. It checks process liveness around interpretation, before
showing the review and again before dispatch. Windows checks both process
tokens for elevation and equal owner SIDs. A picked Windows handle must
belong to that PID and match the main window used by the native helper.
The Linux process must have the same non-root user ID. Selecting by PID
alone allows the current main window of that process at attachment.
Always review the destination even after a previously successful turn.

For consecutive list previews the native process can stay open for that
app. It clears the old observation, checks ownership and rereads the
field, selection and ordered rows before issuing a new review. It
refuses to reset with an outstanding restoration. When a user stops
between the verified filter and the selection, the panel can review
clearing the filter and reselecting the original row. A fresh, matching
snapshot and approval are required. A stale or closed provider, or a
stop during an unverified write, may prevent restoration.

## Windows view settings

- Assume a trusted, non-elevated, same-session application with a single
  visible main window. The user must know its checkboxes change display
  preferences only. An app can attach arbitrary effects to a checkbox,
  misreport its state, or persist a preference on disk. A label and UIA
  role cannot prove an app is safe. Avoid security settings, private data,
  account dialogs, installers, sync and privileged windows.
- Connecting in view settings mode permits reading UIA roles, protection,
  names of eligible checkboxes, geometry and toggle states in one chosen
  window. No edit content, key injection, screenshots or mouse input are
  needed. An explicit user request for local inference can send the task
  and known display concepts to the selected local router. Never include
  secrets. The request and app text stay out of diagnostics.
- Preview is read-only. Each approval grants only the shown changes to
  a bounded set of recognized display checkboxes. A fresh review is
  needed to restore the verified starting choices. Interruption prevents
  queued changes. The last in-flight change may have taken effect. The
  app may move elements, rebuild its tree or delay state reporting and
  make verification or restoration impossible. Inspect the app after
  any uncertain result. Closing the session loses the undo record.
- The bridge checks the account and elevation through Windows
  [token information](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-gettokeninformation).
  The reviewed settings must agree on runtime IDs, labels, order, bounds,
  enabled status and values. A point check rejects a different accessible
  control covering the center. The [UIA toggle pattern](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-implementingtoggle)
  cycles a checkbox. It cannot directly set a desired state. Open Computer Use
  skips a mixed state, issues at most one toggle per change and reads the
  whole eligible set back. A binary-looking control may still cycle into
  a third state. Such a failure requires inspection, with no automatic retry.
- Native testing needs only a synthetic fixture on a lab branch,
  launched without activation. Only that fixture may receive test actions.
  The ordinary tests position the fixture outside all monitor bounds.
  A separate visibility test may create a uniquely named Windows desktop
  with no input, start the fixture and read-only production helper there
  and inspect their own windows. Never switch to that desktop, attach to
  a pre-existing desktop, pass the helper a personal PID, copy desktop
  pixels or send system input. If isolation or placement fails, stop the
  test. This tests UI separation only. A Windows desktop shares the host
  user and filesystem. It cannot serve as a sandbox for untrusted code.
  Use synthetic prompts and one local model at a time. No outside account,
  personal window, network service or training job is required.

## Keyboard and voice shortcut assumptions

- Quick bar and the voice shortcut share a single registration. Neither
  can enable the other. Choosing a mode is session-only. During handoff,
  observing Escape, Shift, a Windows key or Right Alt cancels the press.
  Only the activating keys can delay it. A brief key press entirely
  between samples can be missed before the prompt gets focus.
- Quick bar searches a fixed list for the original Chrome, Edge, VS Code,
  Word, Excel, PowerPoint, KiCad PCB or KiCad Schematic Editor window.
  Prefixes can show suggestions. Only a complete unambiguous match
  is preselected. The entry accepts up to 120 printable ASCII characters.
  The popup searches the local tool catalog. Only approved requests can
  reach a worker.
  The popup closes after 60 seconds or on observed loss of foreground.
- For tool navigation, clicking a visible row or releasing Enter on a selected row approves
  that row once, even if automatic navigation in Ask is disabled. The
  command, app and action IDs must match the fixed catalog and current
  navigation parser again in the worker. Each step uses the existing
  window identity, signature, input and batch checks. It cannot change a
  setting, run a terminal command, start an app or grant microphone access.
  Opening a tool such as History may reveal private information on screen.
- A tab or page request uses the original regular Chrome or Edge window.
  Title and phrase matching run locally through a private helper pipe.
  The helper receives the necessary search terms as data. The command
  line and audit events receive no search terms or page text. Literal
  searches use no model. For a section described by topic, local AI
  receives only the description. The model never receives the tab
  selector or live page content. Its proposed labels can match one
  accessible heading. A verified set of labels can be reused for two
  minutes for the same request and window, with a fresh page check.
  A parent heading stays local. The Windows helper checks up to 128
  heading levels in document order. The section ends at the next
  same-level or higher heading. It checks the identity of both elements
  again before scrolling. For two minutes after an ambiguous result,
  Quick bar can reuse the requested heading or topic and suggested
  labels with a new parent name. This requires the same window and
  a matching fingerprint of the mounted document, title and address.
  A combined request checks the tab before finding static text.
  It can leave the tab selected even if the text is missing. A literal
  match keeps the phrase and a document fingerprint in memory for up to
  two minutes for next and previous requests. The Quick bar leaves the
  Ask draft alone. A spoken draft can remain visible in Ask.
  Undo requires a click, the same window, and a matching tab strip.
  Selecting a tab can expose content, run site scripts or load a
  suspended page. Undo restores only the selection.
- Sudoku has a separate approval. The shortcut holds the original Chrome
  or Edge process and window and checks the visible supported grid before
  any action. A previous board or undo must still match. Hints and checks
  are read-only. Filling blanks needs a click unless **Fill Sudoku on
  Enter or voice** is on. A Quick bar resume or undo always requires a
  click. The bar cannot request corrections, open a new puzzle or submit
  a form. Site scripts may see edits and keep their own progress.
  Undo is limited to the latest verified changes on a matching grid.
  A voice shortcut can request a fill, hint or check in the captured
  browser. Uncertain speech stays in review. Existing puzzle sessions
  keep their own board binding.
- Office and KiCad accept one destination at a time. Ribbon tabs can
  be selected and menus expanded. A gallery choice that edits a document
  is outside this grant. KiCad can open a modal that disables the editor.
  Entering Preferences requires the helper's dispatch event and exact
  dialog handle, as well as independent title, owner and thread checks.
  KiCad can resave its own defaults while opening a dialog.
- For up to three Chrome, Edge or VS Code destinations, a complete match must round-trip through
  the navigation parser in order and fit the current action budget. The
  assistant checks every result before proceeding. It does not undo a
  navigation already completed if a later step fails.
- With local AI enabled, selecting either of the two AI actions
  submits only eligible descriptions plus fixed app and tool information
  to the local router. Tool IDs are restricted per step. Screen text,
  frames and audio are excluded. Unknown or ambiguous answers may be
  rejected. A valid suggestion can still be wrong.
- **Find with local AI** waits for you to review the destinations and
  approve them with another Enter or click. If you also enable automatic
  opening in Ask, **Find and open with local AI** approves one plan on
  selection. The assistant rechecks the permissions, window and original
  input timestamp after inference. New input or a focus change can stop
  the handoff. Typing alone never submits user text. With **Prepare AI
  again after idle** enabled, an eligible edit can start a synthetic local
  probe after a completed automatic release. If this window has a verified
  match, the bar defers any reload until an explicit AI selection. Escape cancels an
  in-progress reload. An admitted model keeps the normal idle timer.
- Up to 12 verified tool matches may be reused in memory. This stores the
  process and window identifiers, app, tool IDs, and fingerprints of the
  individual clauses and candidate menus. An exact match may be reused
  alone, reordered or combined with other matches and fully specified
  steps. All clauses must resolve. There is no saved permission.
  Matching a fingerprint still requires checking the grammar, cost,
  window identity and a fresh selection. Turning off Quick bar or local
  AI clears the matches. A failed replay drops the participating matches.

## Voice assumptions and permissions

- Ask can reserve Ctrl+Alt+Space through Windows RegisterHotKey after a
  session-only opt-in with no window picked. This reserves a key combination
  system-wide. No key history or keyboard hook is needed. A conflict
  leaves the shortcut off. The worker checks the expected modifiers,
  rejects Right Alt and drops stale or repeated notifications. A quick
  tap may be missed. A shortcut cannot establish speaker identity.
  Other software can simulate input.
- A press opens an independent prompt. The previous foreground window
  is checked before the prompt opens and grants no app permissions. The
  visible prompt must gain focus and the keys must come up within 1.5
  seconds. Only then can the ordinary single-turn helper open the microphone.
  The original input timestamp and prompt handle guard automatic dispatch.
  Moving the pointer during speech leaves a draft. Focus loss cancels
  capture. The prompt never grants a second microphone turn, background
  wake listening, website access or app launch permission on its own.
- For a shortcut in Chrome, Edge, VS Code, Word, Excel, PowerPoint or a
  KiCad PCB or Schematic Editor, “here” means the foreground window
  observed at shortcut delivery. Capture checks the handle twice,
  retains the non-elevated same-user process and checks its window class,
  thread, visibility, owner and expected executable location. It does
  not read page text, titles, URLs or document names. The prompt displays
  only a fixed app name and fixed tool labels. During a manual review the
  prompt must keep focus. The Open click supplies the new input timestamp.
- Spoken Office and KiCad shortcuts allow only one of five navigation
  destinations per app. The app rechecks the action against the Quick bar
  catalog and navigation parser. Windows speech gets extra rejection
  entries for the corresponding phrases without “here.” These entries
  cannot dispatch a command. A recognizer can still mishear speech.
  While listening, do not change documents within the original window.
- The worker checks the locked executable's publisher and product offline
  and verifies the original window again before handoff. Only enumerated
  navigation routes can run. A direct tool request naming the same app
  can use this path too. No app search, restart, inference or replay
  substitutes for a lost target. A tab or document can change within
  that window. Reuse of an identical handle by the same live process,
  class and thread between observations can go undetected.
- Default voice assumes a trusted, installed US English Windows desktop recognizer, the
  64-bit .NET Framework and a default input device supporting mono 16 kHz
  PCM. Do not install voices, start an always-on listener or change system
  audio and privacy settings. No model pulls or network services are needed.
- The user can arm a foreground wake phrase for up to two minutes before
  one seven-second command. This requires microphone access throughout the
  wait. A recording or another speaker could trigger a draft. The panel
  must retain focus. The microphone stays closed on startup. Give a visible listening
  indication, allow cancellation and drop late results. A command becomes
  an editable draft. Existing session permissions can authorize automatic
  actions for known commands. New phrasing always requires review.
- The optional Windows cursor badge runs inside the existing wake and
  capture processes. It uses the pointer location only for placement.
  A background thread draws a passive window with fixed messages. The
  microphone thread reduces each existing 20 ms input frame to one of
  five volume levels for the live meter. No audio buffers, wake phrase
  or draft go to the rendering thread. Instant motion skips metering.
  Closing the helper removes its badge. The panel remains the primary
  indicator if rendering fails.
- The user controls the room, recording consent and the default device.
  Background speech, noise and playback can trigger or confuse recognition.
  Avoid secrets. A constrained grammar can mistake unrelated speech for a
  valid command. No recognition result grants a desktop action. If AI is on,
  a later manual preview of the request could send the text to local Ollama.
- Keep live audio in memory and omit text, levels and audio from audit logs.
  Device drivers, OS speech services, paging, crash dumps and people viewing
  the screen are outside the application retention policy. An unresponsive
  driver or application can delay a stop. A quiet voice, pause, steady noise
  or clipping may cause an early stop or timeout.
- Development uses synthetic speech and pinned public speech benchmark
  fixtures only. Microphone access and desktop input injection are excluded
  from the test harness. A hardware recording requires separate user action.

The panel arms one attempt with the current foreground window and process
ID. It prepares the [local recognizer](https://learn.microsoft.com/en-us/dotnet/api/system.speech.recognition.speechrecognitionengine.recognizeasync?view=netframework-4.8.1)
before granting a capture helper access to the Windows default device via
[waveInOpen](https://learn.microsoft.com/en-us/windows/win32/api/mmeapi/nf-mmeapi-waveinopen).
The helper checks the foreground owner before opening, while copying frames
and on a watchdog thread. It closes on parent pipe loss, cancellation or its
time limit. It can capture up to eight additional buffered frames. The
recognizer takes PCM through [a private input stream](https://learn.microsoft.com/en-us/dotnet/api/system.speech.recognition.speechrecognitionengine.setinputtoaudiostream?view=netframework-4.8.1).
The Windows recognizer returns a built-in command index and confidence. Multiple
finals, a rejection or low confidence withhold it. The default confidence
threshold is 65 out of 100. The optional `voice` section of `config.yaml`
permits a silence interval of 320–1,200 ms in steps of 20, and a confidence
threshold from 50 through 100. Waiting over 520 ms disables the early
steady-noise cutoff. CPU execution and one-shot activation are fixed.

### Optional Vosk pack

The download button contacts two fixed HTTPS destinations directly.
It rejects redirects and checks archive length and SHA-256 for the
[Windows wheel](https://pypi.org/project/vosk/0.3.45/#files) and
[model archive](https://huggingface.co/localstack/vosk-models/blob/main/vosk-model-small-en-us-0.15.zip).
Only pinned model files and four DLLs are extracted. A complete new pack
is published together. The installer never replaces an existing pack.
Data survives removal of the app. Treat the Windows account, installation,
upstream binaries and local storage as trusted. Hashes detect changes
relative to this build and cannot prove upstream code safe.

Each turn starts a separate CPU worker. It checks file hashes and rejects
links or unexpected files before signaling readiness. The worker holds
read locks on Windows and uses the [native recognizer](https://github.com/alphacep/vosk-api/blob/master/src/vosk_api.h).
The process runs with the user's privileges. The pipe accepts up to 350
frames. A single segment can produce up to 24 English words and 140
characters. Unknown navigation questions in Ask must pass the confidence
and text filters and go to the review field. The filter can miss private
information and the recognizer can mishear unrelated speech.

Known commands need a minimum word score of 90 and the configured
threshold for automatic handling by Vosk alone. For uncertain exact
matches scoring at least 50 in Ask, the Windows engine can independently
recognize the same buffered frames against the full current grammar.
It must meet the configured threshold and return the same command.
Disagreement never substitutes a different action. The app discards the
buffer at the end of the turn. The optional check adds latency, uses no
second microphone turn and leaves all action permissions in place.

## Filter and search assumptions

- A human has identified a trusted local WPF app by PID and knows its filter
  and list are for navigation only. Preview permits inspecting a dedicated
  empty Filter edit and up to 64 plain list labels, and displaying the chosen
  label and optional restore target in the terminal. This adapter assumes English labels and literal
  case-insensitive substring matching in the existing order. It rejects
  ambiguous controls, password fields, editable rows and duplicate names.
- `--ai` permits sending the position request to the local router. No
  list content or separate filter term is needed for inference. Avoid private
  information in command lines, terminal history or any on-screen label.
  `--apply` enables a separate interactive review of the exact destination.
  Each change still needs a current input boundary. Only the lab build can
  press buttons, exclusively in its own offscreen executable.
- The test assumes an idle Windows desktop, local compiler, audited checkout
  and synthetic inputs. No foreground application is a test target. UIA
  providers may omit information, race a check or trigger application logic
  on edit or selection. An interruption can leave a filter applied. Restoring
  a selection cannot undo app side effects. Discard any unexpected review.
  No input is injected and no production file write is part of this operation.

The CLI adapter pins the main window, PID, start time and session. It accepts
one enabled WPF TextBox with a negative password flag and a name of `Filter`,
`Filter items`, `Filter list`, `Filter results` or `Filter by name`. The field
must start empty. A single-select WPF list must have a selected item. Every
row must report a complete set size, consecutive position, distinct runtime
ID, unique simple label and the expected selection container. Virtualized
or older providers can fail this check. UIA's offscreen flag does not prove
a control is visible to a person. No pixels or visual occlusion tests are used.

The bridge keeps its own snapshot in memory. It computes the expected subset
from the original ordering and returns a single label for review. Relative
positions can also return a count to Python. The CLI does not send this count,
filter text or list labels to AI. The local model sees only the position
request, which can itself contain private text. Model output may be wrong.
In the live command, a model cannot supply a filter term or grant approval.

The bridge accepts a single-use confirmation and then a second guarded step.
It rechecks process identity, field state, list membership and input before
each dispatch. Filtering can recreate the row objects. After the edit the
complete set of names must match the expected subset, then the new row IDs
must stay stable through selection. A new approval can reverse the two
changes only from the verified final state. Clearing the filter can recreate
the original rows too. A same-name replacement is indistinguishable after
a rebuild. Neither selection nor edit can guarantee freedom from app-specific
side effects. Use only an app you know performs a purely local filter.

The separate `SEARCH_LAB` build checks the temporary executable path, window
ownership and placement outside the desktop before invoking any button. The
production executable omits the invocation code. The test bridge receives
only its own offscreen process ID. One model decision in that isolated test
can select both a token from the synthetic request and a result position.
The fixture controls contain no commands, personal data or external actions.

## Action and adapter contracts

The [action schema](../skyfall/action.schema.json) describes a single closed action.
The executor checks each action again, including the fixed operation-to-risk map.
For example, the following batch operates on a fixture named `editor`.

```json
[
  {"op":"activate","risk":"ui_nav","target":"palette","window":"editor","revision":0},
  {"op":"save_fixture","risk":"file_write","target":"document","window":"editor","revision":1}
]
```

1. Require a unique opaque control and an exact window and revision match.
   A protected or unknown password flag blocks even inspection. Prefer a
   Windows UIA or Linux AT-SPI observation, then a verified hotkey or command
   palette. Only a specifically cleared crop of up to 512 × 512 may yield an
   ROI route. The panel requires manual review of neighboring content.
2. For non-preview execution, snapshot immutable fixture state before each
   change. A stale invariant, cancellation or exception reverts the batch in
   reverse order. Macros enter the in-memory cache only after successful applied
   execution. Replay requires the original state and rechecks permissions and
   every step. No model call is possible in this path.
3. Wire distinct physical Esc key-down edges to `BargeIn.escape`. Two within
   350 ms latch cancellation. Other physical input calls `physical_input`
   immediately. Filter repeat and self-injected events at the adapter. The
   latch invalidates the remaining batch and future work in the same session.
   Check it before dispatch and after each step. Only a fresh session rearms.
4. The overlay protocol expects a non-activating, click-through surface that can
   be hidden on cancellation or failure. The Windows panel and the fixture use
   separate layered windows. Compositor negotiation, global hooks, audio, system-wide keyboard
   and pointer injection, general file editing and privileged operations remain unimplemented.
   The separate Photos dialog supports only the reviewed numbered renames above.
5. A future planner worker may consume a reviewed packet through llama.cpp,
   llama-server or human ChatGPT review. Keep the live cursor path independent.
   Coordinate GPU ownership with the same exclusive lifecycle or use another
   host. Do not accept planner text as an action grant.

## Windows fixture and warm router

`bench` holds the model lock for one bounded session. It checks the installed
router candidates in order until one passes the startup probe. If the model
expires or its reported residency changes, the session fails. In the standalone
benchmark a pending response can block until the HTTP call returns. There is no
background keep-alive timer or automatic reload. The regular startup command
still probes all roles and exits.

The viewer adapter never accepts a process ID, window handle, path or raw UI
command from a model. In `bench --native`, Python validates the proposal against
the view revision, checks the fixed expected answer and sends only a button index
through a private pipe. The helper accepts up to 20 indices. Its own controls are
the only possible targets. It runs UIA on a [separate worker thread](https://learn.microsoft.com/en-us/dotnet/framework/ui-automation/ui-automation-threading-issues).
An initial tree walk binds direct children of the fixture window by process and
handle. Only references survive between steps. The helper checks current
process, handles, control type, enabled state, window revision and cancellation
before invocation, then checks the updated page label through UIA.

The test edit must report `IsPassword=true`. It is never read or targeted.
WinForms can omit this flag on ordinary buttons. The helper explicitly requests
[unsupported-property detection](https://learn.microsoft.com/en-us/dotnet/api/system.windows.automation.automationelement.getcurrentpropertyvalue).
An omitted flag requires a second positive identification as the fixture's
original, concrete, non-editable Button instance. An explicit protected flag
always blocks. No exception applies to unknown controls in other applications.

The fixture checks non-activation and transparent hit testing on its layered
outline. A thread-local message filter latches cancellation. The test posts two
distinct Esc downs with an intervening release, tests [repeat suppression](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-keydown)
and tests a mouse-down event in a fresh gate. Each sequence queues an action
and verifies the revision did not advance. These are synthetic events scoped to
one process. They cannot certify system-wide physical input detection, visual
alignment or actual cross-application click-through.

## Windows browser tab titles

Only an explicit title request with a named Chrome or Edge window or
an existing picked window can use this path. Switch tab or the current
Enter and voice opt-in grants one selection. Preview reads no tabs.
Require a single signed installation, the matching process path and a
same-user unelevated window. Never start a browser or open a URL.

Only the explicit “across Chrome windows” or “across Edge windows”
suffix permits a multi-window search. Reject it with a picked target.
Allow at most four ready windows from the same trusted installation,
including different profiles. Hold their process leases and recheck the
window set. Read-only probes return match status without tab text.
Recheck the other windows before focusing the unique match. Checks
are sequential, so another window could change after its final check.
Undo targets the recorded window and validates its strip again.

The native helper receives the phrase over a private pipe, follows the
known browser frame to one horizontal strip and reads its tab labels.
Do not traverse documents, address fields or ARIA tabs. Compare whole
words locally across at most 100 visible tabs. Match exactly one tab
before requesting a focus transfer. Recheck the order, identities,
selection, titles and interruption signal before selection. Verify again
afterwards. Stop never retries a selection. A switch can expose a page
or resume activity such as network requests or media playback. A title
can be spoofed and grants no authority to act inside a page.

The one-turn undo record contains the window identity, two indices and
a fingerprint covering tab identities, order and the two titles. It
stays in memory. Ignore Edge's changing memory-usage suffix. Always
require manual approval for undo. Reloading a page without changing its
title or tab identity may go undetected. Never send a title list to
speech recognition, a model, an overlay, a command line or a run log.

## Windows website visits

Keep website authority separate from switching tabs, opening tools,
looking up guide entries and running sequences. Require an explicit
site and browser or a picked browser. Match only fixed HTTPS origins
and product paths. A missing tab can offer a separate visit button
based on the user's request. Never accept a destination URL from page
content, a model, a live tab label or an arbitrary URL field. A guide
may supply a constrained relative path as described below.

Website visits on Enter or speech need their own temporary opt-in.
The combined “Switch to … tab or open it” command requires both
navigation and site permission for hands-free use. Require a single
window. On a unique title match select at most once, then verify the
selected document against the catalog address twice. Never submit an
address after a match, ambiguity, cancellation or failed check. Only
explicit absence before and after the focus transfer permits a new
visit. Title matching can miss an open site. The strip can still change
between the final check and submission. No page content grants permission.

Starting a closed browser automatically also needs startup permission.
Search terms require manual review every time. Exclude common sensitive
patterns, show the provider and exact normalized terms, and encode one
query parameter. Pattern filters cannot identify every secret.

Lock the signed browser image and require one matching same-user
window. A cold start uses the regular argument-free launch and costs
one extra step. Verify the window, tab strip, selection and physical
input before handing one constructed URL to the same executable.
Never type into a field. The browser selects the actual profile. The
address can be exposed in process arguments, browser history, sync,
extensions and network traffic. This visit cannot be undone.

Verify a new selected tab with the original tabs intact. Compare the
document's native address on two observations. Require matching scheme,
host, port and product path, or the exact search path and a single
matching query value. A site may add account paths or tracking parameters.
An address match cannot prove page contents or server success. Redirects
and profile changes can result in an unverified visit. Never retry after
handoff. Keep query and site names out of audit events and model input.

### Following a search result

Only a reviewed two-step search can authorize opening a result. Reserve
both steps before startup. Require a verified search tab, the same
document and matching search term throughout selection. Inspect visible
read-only hyperlinks in the top-level document. Exclude password controls
and nested documents. Limit the list to 160 matching link controls.

For an explicit position, count distinct content IDs in accessibility
order. For title words, require one distinct ID and keep the label in
the helper. Compare identities and order or label fingerprint across
two observations, then recheck before the second handoff. The helper
only returns a short content ID over the pipe. Validate it again and
construct a new canonical HTTPS address for that provider. Never click
the page link, forward its parameters, follow an arbitrary redirect URL
or let the page choose a command. The browser may redirect on its own.

Require a second new tab and matching document address before reporting
success. Ranking and titles are controlled by the site. A visible link
can be misleading or obscured. A matching address does not establish
content quality, playback or the absence of ads. Stop can prevent the
next handoff but cannot revoke one already issued.

### Documentation topics and companion tools

The Docs catalog filters locally. Preview uses a built-in chapter name
and the selected browser. It never forwards the filter to a search
provider. A named request can authorize a browser and an explicitly
named editor together. A picked browser cannot authorize another app.
Automatic paired requests require both website and tool permissions,
plus startup permission for absent windows. The manual **Open both**
button grants the displayed pair for this request.

Resolve an exact topic without inference. For unfamiliar phrases, require
the AI switch and eligible words in that guide. Only the phrase and
bounded catalog descriptions enter the local model. Select a single
candidate ID or abstain. The model cannot supply an address, app,
command, path, or dialog name. A wrong selection is still possible.
KiCad dialogs require an explicit editor and exact route. Reparse the
editor route and reserve both startup costs, the browser handoff and
the tool cost before starting anything. Hold both signed images.

Check the selected tab, document identity, exact address and matching
title twice. A different title at the target address stops the turn.
On a different page, allow a single new tab and verify it with the same
checks. Keep titles and addresses inside the observer. Recheck input,
foreground ownership and process identities before switching to the
editor. Stop on a missing or unverified page. A delayed site redirect
can still change the page after verification. Replay keeps a reconstructed
catalog request in memory after success. It carries no cached permissions,
live browser data, model output text, focus handles or original query.

### Following documentation links

The user names a catalog guide and up to three link titles. Only the
catalog supplies an HTTPS origin and guide root. Reserve one action per
new tab plus any startup. Continuing from a current page requires a
matching root before focus and the same tab, document and exact address
after focus. Never start a browser for a continuation.

Use the same visible, read-only hyperlink checks as search results.
Match whole title words locally. Collapse duplicate destinations and
stop on distinct matches. Recheck tab, document, address, link identity,
title digest and path before each handoff. Reject repeated addresses.
The native observer and Python separately constrain relative paths to
short documentation slugs, numeric version directories, HTML pages
and simple fragments. Reject queries, escapes, dot steps, unsupported
extensions and common account or action paths. No page click or script
execution is requested. Each handoff requires an exact new tab address
on two observations to continue. The browser can still load scripts,
redirect or initiate a download. Sites control link titles and server
responses. The app cannot undo network requests.

## Windows settings trees

Use only a trusted application. The picked process must belong to
the same user, remain alive and run without elevation. A PID alone
cannot authorize navigation. Browser, shell, credential and security
application name filters are additional exclusions. A name filter cannot
prove that an application is safe or that a tree is a settings tree.

A known settings topic or an explicit “Open preferences and find …”
request can start from a picked main window. A literal path or exact
page name alone stays in the picked window. The preview explains the
scope. Only settings topics enter optional model selection. The model
cannot specify a menu heading, control name or native command.

An explicit display change in a picked WPF window uses a separate
checkmark review. Discovery may open branches and read a leaf. The
user must confirm the requested state in Ask. A display request can
match one of two predefined labels. Two matches in one popup stop
the review. Only the single, verified label goes to the change helper.

The local model can interpret an earlier read-only question. A subsequent
“Turn it on” or “Turn it off” must stay on the last verified path in the
same picked window. The helper issues a scoped reference for a supported
row, separate from its approval digest. The controller checks the route
before each expansion and compares the reference before reading again.
It refuses a new row, even one with the same name. A follow-up needs a
fresh review. Speech, Enter and inference cannot authorize a toggle.
In-memory review and undo
records contain the original state, window lease, route and a scoped
digest of process start, window, thread, headings and row identities.
They expire after two minutes. Unfamiliar menu names stay inside the
Windows helper. Neither setting names nor values enter the audit.

The change helper follows only that reviewed path. It must find one
enabled non-password WPF menu row with the exact allowed name in the
same popup hierarchy. A changed identity, checkmark, role or input
boundary stops dispatch. Only one UI Automation Toggle is permitted
after the controller rechecks the lease and input guard. No click or
Invoke fallback is allowed. Verify the resulting checkmark repeatedly.
If every popup disappears, the controller can grant one readback of
the original route within the remaining action limit. Each expansion
requires its own input check. The readback has no toggle grant.
If confirmation fails after dispatch, report uncertainty and withhold
undo. A trusted app can persist settings or implement additional side
effects. The checkmark alone cannot prove the resulting document layout
or reverse those other effects.

For a standard Windows menu, read the live Edit, Tools and Settings
headings and their direct commands. Accept one plain enabled Preferences,
Settings or Options command. Reject a duplicate identifier anywhere in
the inspected menu tree, checked entries, owner-drawn items and menus
that dispatch by position. Stop on a size or depth limit. Check the
menu handles, positions, identifier, names and visible heading again
after each approval. Send one WM_COMMAND to the picked main window.
In a window without a native menu, UI Automation can instead invoke one
direct, visible, non-toggle toolbar button. A similarly named button in
the document body is ineligible. No keys or coordinates are sent.

The three command names may have an exact Application or Program prefix
and an optional trailing ellipsis. These aliases apply to leaf commands
only. Submenu names remain unqualified. The full label remains part of
the identity across approvals. For standard WPF toolbar buttons the
controller requires the existing Invoke pattern and resolves the same
peer by runtime ID, verifies its push-button role and rechecks the
toolbar before issuing one default action. No retry follows a failure.

For a supported WPF menu, the only exploratory actions are expanding
Tools, Edit, Settings or File and collapsing a heading the cursor just
opened. Each action requires fresh approval from the controller. A
heading is visited at most once. The first branch with an eligible
command must have exactly one match. Unopened branches can contain
other commands. Each invocation requires a WPF menu item with the right
parent, stable runtime identity, label and visible popup geometry on
the same process and thread. Exclude disabled items, submenus, edits
and items exposing a toggle pattern. Refuse Windows Forms MenuStrip
items because an unchecked toggle can present as a plain command.

Only a successful page verification can record a WPF heading hint.
The hint changes search order for this connection only. It cannot
skip any checks and never enters the audit log. For topic requests,
the helper can switch to searching the picked window directly when
it finds a labeled settings surface or no menu route before any action.
After expansion or dispatch it cannot fall back to a different surface.

A verified tab or sidebar match can similarly prioritize a category
and a related tab in the public topic vocabulary. Only the vocabulary
indices cross the helper boundary. The tab priority applies only inside
the matching category. Neither priority can supply a new label, select an
arbitrary row or change the move budget. By default hints stay in memory
for the current connection, independent of the optional model. Each attempt
consumes the previous hint and only verified success can refresh it.

An exact setting request can also reuse a verified category and tab.
Keep at most 32 combined hints for the connection. Use a process-local
hash of the requested label for exact settings, separate from public
topics. A collision can affect search order only. The live control must
still match the complete requested label. Replay separately retains the
last verified command for display. Disconnect clears both.

A separate explicit save can retain the priority for a catalog page,
known control group or approved pair. Exclude arbitrary labels and
audio value reads. The append-only category_hints directory stores a
combined path and topic fingerprint, category and tab ranks, and the
save or archive operation. Fingerprints can be guessed from known paths
and topics. Recheck the current executable and record snapshot before
reuse. Try a stored order at most once per connection. Only subsequent
live verification can repopulate the session hint. Records grant no
permission, never supply a control identity and do not select an app.

Before any page selection, require a matching caption and an enabled
modal owned by the disabled main window, on its original thread and in
the same process. Recheck these conditions for each move. A different
foreground window or new physical input cancels the remaining steps.
The app may supply misleading labels or change a command after the last
check. An already dispatched command can finish after cancellation. Do
not retry automatically, dismiss an unexpected window or confirm changes.

For generic picked apps the menu and page search share one short-lived
Windows helper. The helper counts acknowledged menu steps and retains
the process start time, UI thread, cancellation event and 25-second
deadline. The controller validates the foreground dialog, then sends
its window handle. The helper checks the owner and popup relationship
independently and accepts only one discovery request for the exact
remaining budget. If discovery found no menu route before any step,
the search may continue only on the original handle. A second menu
request or a switch to an explicit tree path ends the turn. KiCad and
Audacity retain their separate app-specific dialog checks.

An exact path checks only the requested levels. Each step must match
a unique label and stable ancestor identities. The helper refuses
password, editable and document branches. UI Automation can expand
ancestors and select the final item. The app can select a category
during expansion, remember that choice or run its own handlers. A
selection check proves the tree state only. It cannot prove that every
control on the destination page finished loading.

A page search instead asks UI Automation for tree items with a matching
name. It may expand a bounded set of relevant categories. It stops on
multiple exposed matches and checks the actual ancestor chain before
selection. A collapsed, virtualized or delayed branch can hide a second
match. Use an explicit path when the distinction matters. A failed
search can leave categories expanded and selected.

When discovery finds no tree in an eligible picked app, it can navigate
one visible tab strip and one nested strip. Require an exact supported
settings label on the outer strip or window, a single selection, a
stable raw ancestry and a matching selection container. Only a tab's
selection pattern can act. Navigation can load content or persist the
last visited tab. It cannot authorize another kind of UI action.

For a settings sidebar, require a single-selection list explicitly
labeled Settings, Preferences or Options followed by Categories or Pages.
The window title alone is insufficient. Check row identities, labels and
selection containers. Exclude rows exposing invoke, toggle, expand or
value patterns and rows with interactive child controls. The selected
row must match a visible sibling group or pane by name. Its content can
contain a nested tab strip. Wait briefly for the pane to appear after a
selection. Stop if it never matches. Selection can trigger app-defined
handlers, so only pick trusted apps. The helper cannot prove that a
misleadingly labeled list is safe.

A recognized topic or an explicit request for an exact setting can
match a selector's accessible name. For an exact setting require one
validated label and never use it as a tab name, menu command, overlay
caption or model prompt. Use only fixed public categories and tabs for
exploration. Require an explicit app menu request to open preferences
for such a search. Skip tree navigation and dedicated editor adapters.
Compare slider, combo box, checkbox and radio button labels locally.
Label searches do not inspect values, edits, documents or protected controls.
Only the explicit paired audio read permits a numeric RangeValue read.
It requires one verified slider per category on the same page, explicit
Hz or kHz and sample units, and repeated matching layout and value checks.
Accept whole rates of 8,000 to 768,000 Hz and 1 to 65,536 whole samples.
Only the normalized numbers cross the helper boundary. Never use text
values, set a slider, or send these readings to a model or audit log.
A literal
page request cannot resolve to a control. A match proves only the
exposed UI state. Other tabs may contain similar controls. The agent
does not search every tab or inspect inactive page contents.

Exploration can visit reviewed categories and related tabs. Only topic
and exact setting searches may inspect a different tab this way. Require
an eligible category, a unique return tab with a recognized name and
a unique matching tab before entering. A selector must have an exact
approved name and a stable visible location on the active page. A
missing selector can require two return moves, first the previous
inner tab and then the starting category. The helper and controller
both reserve those moves. Require fresh approval for
each move, including a return. Recheck the tab identities and names
before selecting and verify the result twice. Do not attempt a return
after interruption or a stale layout. An app can rebuild its pages,
which can prevent the return from being verified.

For unfamiliar questions the optional local model receives the user's
filtered phrase and fixed topic choices. It can abstain. No live window
data goes to the model. Its choice may be wrong, even if the page exists.
The helper gets only validated candidate labels. A successful request
arms one in-memory replay command for the connection. It stores the
topic or explicit path and never stores a handle, coordinates or a
permission to act again.

Separately, up to eight successful topic choices can be reused while
local AI stays enabled. A lookup requires the same connection, PID,
window handle, menu scope, matching digest of the parsed question and
a topic still allowed for that question. No wording, page text or
coordinates are retained by this cache. A hit skips only model inference.
It is removed before navigation and restored only on success. Turning
off AI or disconnecting clears the cache. An incorrect interpretation
can recur until cleared.

Named requests for a KiCad page identify a single standalone editor.
The request grants no continuing attachment. Automatic opening is
off by default. With local AI enabled, the editor name must still
resolve before inference. Only matching catalog views and abstention
are offered. A resolved page ends the request. Replay stores the
fixed destination and verifies the window and page again.

KiCad uses a signed, standard installation and the existing fixed
Preferences menu command. The focus handoff is limited to the English
Preferences dialog owned by that editor, on its thread and in its
process. Only a page request can reuse the disabled editor's active
Preferences popup during named window selection. Another modal stops
the request. The helper requires one navigation tree at the expected
depth, with Common, Mouse and Touchpad, and Hotkeys as its first roots.
Additional trees must be deeper inside the same page container, as in
Toolbars. The cursor never selects their entries.
For discovery it checks up to 256 existing nodes, including materialized
children of collapsed parents, and refuses editable tree labels.
It verifies item roles, names,
accessibility IDs, parent handles and selection using Microsoft Active
Accessibility and the native tree control. It never invokes a tree
item's default command or confirms the dialog.

The cap is eight moves or the configured batch limit, whichever is
lower. Opening Preferences costs two moves. Each expansion and final
selection requires a fresh acknowledgement. A changed input timestamp,
unexpected focus, stale path or unverified step stops the sequence.
Previous expansions can remain visible. There is no automatic rollback
of tree navigation. Only the navigation outcome goes to the run log.
No page label, control value or screenshot goes to a critic packet.

## Audacity preferences on Windows

This route requires one named or explicitly picked editor. The process
image must match a locked install path with the expected signed product
and publisher. Only the checked native **Edit → Preferences** command
can receive both approvals. Opening the dialog costs two steps. A page
request reserves a third, even when Preferences is already open.

The editor must own the active dialog on the same process and thread.
The dialog must disable its editor, have a known English page caption
and expose one noneditable navigation tree at the expected depth.
The first three category labels must be Audio Settings, Playback and
Recording. A dialog-only request checks the tree without selecting a row.
For a page, the overlay maps the accessibility bounds to the tree's
physical client area and checks the center is unobstructed. Selection
uses the accessibility item ID. Both the native selection and caption
must confirm the page. A stop can leave the dialog or a page open.

The explicit Audacity audio timing request also requires the Audio Settings
page and two matching observations of the same controls. Check the full
group layouts and static captions before reading the two sample rate
selectors and the buffer length field. Require a plain edit style, no
password character and a negative UI Automation password flag. The
controller accepts only bounded numeric rates and milliseconds. It leaves
device names, custom rate edits and the compensation field unread. Values
stay out of model prompts and navigation logs.

Voice and typed requests share these checks. The optional local model
can choose a relevant catalog destination or abstain. It cannot supply a
menu ID, selector, device name or setting value. Replay resolves the
destination again. No settings are applied and no project is opened by
the navigation command. Starting Audacity separately may restore a session.

## Desktop tab discovery

This Windows Ask action requires a writable connection to an explicitly
picked, trusted main window. A PID alone cannot authorize it. Browser
and editor routes remain separate. The process-name exclusions are
incomplete. Use this only with a trusted provider and public labels.
Enter and speech preview until the user enables automation for the
connection. Opening a page can itself trigger side effects in the target.

The bridge checks the main window, process start, one strip, ordered UIA
identities, header fingerprints and selection around each move. A direct
header must be unique. Control discovery inspects the selected page first,
then each other page in strip order. On each page the bridge checks the
role, normalized label and runtime ID twice. It stops at the first page
with a match. It makes no uniqueness claim across pages. It skips
editable controls, password fields, menus and document subtrees. A provider
that loads controls late or exposes them as siblings of the tab can miss.
Only tab selection is allowed. Each step requires an acknowledgement and
a fresh input check. The budget must cover an exhaustive search and return.
After a stop or stale observation the cursor issues no further selections.
A reviewed undo rechecks all header fingerprints as well as identities.

Tab and control names are compared inside the helper. It returns numbered
positions and status codes only. The optional model sees a short user
description. It cannot propose a selection index or receive page data.
The resolved command stays in memory for replay in this connection.
Replay searches the current UI again. Raw labels are absent from run logs.

### Owner-drawn Windows tab labels

The ordinary named-tab request can offer **Open with OCR** after verifying
the strip geometry without requesting pixels. The button requires a fresh
manual choice even with automatic navigation enabled. The selection and
its reviewed undo may render unnamed headers. This route has no replay.
The helper examines the raw UIA tree, including items missing from the
control view. A selectable item and an exact, unique header are required.

The render path accepts a single top row of 2–8 owner-drawn native tab
items in a trusted, picked window. Each header is at most 280 × 64 physical
pixels. A visible child window over a crop blocks rendering. The helper
uses client-only PrintWindow into a header-sized bitmap and Windows OCR.
Images and recognized words stay inside the helper. In-memory fingerprints
bind the visible labels and rendered pixels to the ordered tab identities.
Changed pixels invalidate a pending move. After selection, only the old
and new active headers may repaint differently, and their labels must
still match. UIA performs the selection. There is no coordinate fallback.

For a named control or comparison, only the tab labels use OCR. The
helper requires one visible native page directly beneath the strip,
checks its geometry against the headers and binds the page handle to
the selected index. Two different tabs cannot share a visible page
handle. Each traversed UIA group and control must also have the expected
native parent in the picked process. Only accessible checkboxes and radio
buttons supply state. The helper checks the evidence again before leaving
a page. It cannot activate controls, search unnamed pages by purpose or
change a setting through this route. A stop or identity mismatch cancels
outstanding selections, including any return to the origin.

An app can misrepresent its drawing, a custom provider may omit tab roles,
and OCR may consistently misread a name. Use only public labels in trusted
apps. A stop after dispatch cannot retract a selection already sent.

## Cross-process tab selection by position

Windows resolves the PID to a same-session main window and checks its process
start time and handle. It requires exactly one UIA tab strip, one selected
item and at most 64 tabs. It excludes protected, editable, disabled or ambiguous
items. An omitted protection flag is accepted only for a typed tab item with
the selection pattern and no text or value pattern. Neither titles nor text
values are requested. Every selection requires a new observation of the tab
identities and selection and uses [SelectionItemPattern.Select](https://learn.microsoft.com/en-us/dotnet/api/system.windows.automation.selectionitempattern.select).
Only a matching subsequent observation is counted as success.

[GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo)
checks the session input timestamp without recording keystrokes. A changed
timestamp or changed foreground window cancels the pending action. This is a
pre-dispatch check with finite resolution. It cannot retract a call already sent
or distinguish injected activity from human input. UIA runtime IDs are short-lived,
and a misbehaving provider could report inconsistent identities. A tab change
can activate application-specific behavior such as a network request. Use only
trusted targets. No shell, desktop keyboard input, button invocation or file
writer is exposed through this command.

The panel holds one immutable proposal for review. Editing the request or PID,
switching tools and Esc discard it. Applying the move supplies the input timestamp
and foreground handle observed at approval. The native selector checks those
values before and after re-reading the original strip. There is no automatic
retry. In the panel, cancelling an AI preview discards its result and
frees the desktop dispatcher while model cleanup continues. An already
issued OS action cannot be recalled.

Both Windows front ends use one stop event per approval, shared with the local
helper through a random session-local name. The helper has wait permission only.
During dispatch a worker requests a session timestamp and foreground handle
every 5 ms. This is a polling target. Scheduling and timestamp resolution affect
actual detection. The first observed change latches cancellation, including a
single observable Esc press. No keyboard or mouse hook is installed. A focus
change caused by an app itself can also stop the sequence. Windows may coalesce
input or report the same timestamp for separate events. The guard cannot prove
that an event came from hardware.

The native helper accepts one destination per request. For a sequence it binds
the original reviewed list, input boundary, event and next index, retains each
verified snapshot for comparison and checks the event immediately before the
selection call. A stalled preflight or a broken pipe aborts further work. A
selection already issued cannot be retracted. The restore point is the initial
selection for the verified prefix. Restoration needs separate approval and
fresh checks. A change in tab identities or selection blocks replay and undo.
Replay stores one sequence per connection in memory. A normal client can never
promote a model-generated direction into a multi-step command.

## Windows guidance and ink

The native renderer draws its own vectors into transparent surfaces using
[UpdateLayeredWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-updatelayeredwindow).
The automatic guide accepts a tab number and a closed set of shapes. It derives
coordinates from a verified UIA element or a practice label belonging to the panel.
External targets must fit on one monitor. Visibility checks sample ownership at
the center and corners of the original bounds. A layout change inside the same
app can leave a hint displaced until it fades. No input action uses those coordinates.

Only an explicit palette gesture opens a tinted drawing surface. It closes after
one stroke, 15 seconds, loss of activation, Esc or a right-click. It accepts no
text input. The caption comes from the panel through a private pipe and stays
out of audit logs and model prompts. Finished layers are disabled for input,
use transparent hit testing, and expire after 90 seconds or when their process
exits. The renderer limits each surface to 11 million pixels and keeps up to 12
manual marks totaling at most 12 million pixels. It never saves the underlying
desktop. A screen recorder or someone nearby can still see the overlays.

Each interruptible AI request runs on its own worker. The desktop
dispatcher checks the stop condition about every 5 ms while waiting
and once more before accepting the result. On cancellation the worker
owns cleanup. It checks during reads of the current user generation
with a 10 ms socket polling target. A load probe or unload already
sent to the server is allowed to finish. The next AI request is
refused while cleanup runs. A failed unload disables further model
use for the session. Closing the session waits for the worker.

An idle HTTP connection can close while the model remains loaded.
A clean close detected before sending the next local model list request
allows a fresh connection. The router still checks the tag, resident model,
context and VRAM before sending a prompt. Unsolicited idle data, a closed
connection before generation, or a failed send stops the request. The
transport never resends a prompt.

After normal use the panel schedules release shortly before the
configured keep-alive expires. With preparation after idle enabled, an
insertion during release can arm one synthetic preparation for that
specific release. It retains no copy of the inserted text. Cancellation
or a failed release prevents the pending load. A suspended computer or external
daemon can still change residency. If a check fails, discard the proposal and
preview again. An existing service must be trusted and dedicated to the session.

## Named controls

Switching modes detaches the previous provider and discards any move awaiting
confirmation. The Windows finder pins PID, process start, session and main HWND.
It traverses up to 1,200 descendants with a 3.5 second budget per search, checked
between provider calls. WinForms can omit false flags. Eligible typed buttons,
checkboxes, radio buttons, menu items, links and tabs must have no positive
password flag and no text or value pattern before a name is requested. Name
comparison folds case and whitespace and tolerates terminal ellipses.
An ordinary name without a role requires a unique exact label. With a
role, the [short name rules](#shortened-names-and-spelling-slips)
can return a possible match. A single scan considers all controls,
including exact labels later in the tree. A partial match exposes no
shortcut and cannot be remembered as a verified meaning. A quoted
name in Find controls bypasses this fallback, AI and crop review.
[Position requests](#position-and-repeated-control-labels)
allow up to 32 relevant controls including the reference. They prefer
exact names and allow whole-word phrases only for numbered requests
including `last`. Geometric order must identify a single target.
An unknown or unresponsive provider can still
block native calls, and a large collection can cost time before the next check.

The finder resolves the same query twice and compares runtime identity, role,
shortcut, bounds and offscreen flags. A visible match requires five ownership
samples and a single display. A background watcher rechecks the control while
the layer is active. A stale check or stalled watcher ends the hint. The
`scheduled` result means rendering was requested. Display lag, occlusion and
provider races can still prevent a visible hint. Only exact, filtered modifier
shortcuts are shared in ordinary finder replies. The ordinary phrase classifier
receives only the user's unmatched words. It receives no control names or values.
The phrase itself may contain private information. The model may guess wrong.
Remembered meanings require explicit review and are scoped to the same
connection. Each replay repeats the lookup and ambiguity checks. No control
handles, paths or actions are stored as part of an approved hint.

With explicit label review, the native helper can return up to 24 non-offscreen
button, radio, checkbox and menu item names. The panel filters out repeated
names within each role, long numbers, common credential phrases and unsupported
characters. These filters do not guarantee privacy. Labels can contain names,
filenames, confidential text or malicious instructions. Scroll through the whole
list before sharing it with a trusted local service. The prompt includes all
displayed entries. Open Computer Use does not put them in run logs or critic packets.
The router follows its ordinary idle TTL. Memory in a model server and system
crash reports is outside this retention policy.

Approval expires after 30 seconds. The helper keeps the original runtime IDs and
geometry and rejects an answer after 90 seconds or a subsequent command. The
model can only select an offered entry or abstain. A returned index must still
match a unique live control by role, label, ID, geometry, shortcut and visibility
before a hint is requested. Switching windows, changing controls or cancelling
can invalidate results. The code-checking and suggestion path is independent
of the synthetic macOS first-step benchmark. The latter has no actuator.

## Search box guidance

For explicit requests for a search box, field or bar, permit a read-only
hint on one visible, enabled search entry in the connected application.
All other finder requests still skip editable text. Never read a field's
value, name, text, selection or clipboard, or use a search lookup failure
to enable image capture, model inference, typing or a browser search.

Windows requires an Edit with an explicit false IsPassword property and
an allowlisted automation ID. Missing protection metadata blocks the hint.
Linux checks the accessibility role and state before requesting the
attribute map for editable single-line text or entry controls. It rejects
password roles, non-search input types other than ordinary text, and
placeholders that do not normalize to Search. The AT-SPI attribute map
can contain additional app metadata. The finder does not log that map.
A provider could mislabel a control or omit a password flag. Use trusted
apps. If a second match appears, the helper drops the hint on recheck.

## Windows visual fallback

An eligible missed label grants one chance to **request** a crop. A direct
match, ambiguous answer, shortcut query, cancellation or provider error cannot
authorize one. The native helper checks the miss again. It requests a client
render with [PrintWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow)
into a bounded, offset bitmap. It never reads the desktop framebuffer. A small
client can fill the preview. For a large client the pointer must be over the
chosen app. The selected surface must be owned by that process, visible,
enabled, free of child windows, and report an eligible non-editable UIA role.
Only non-overlapping title chrome is tolerated among UIA children. A protected
flag, text or value pattern, invalid bounds, flat render or changed identity
stops the request. Some providers omit false flags and some paint private data
without any associated controls. Never request a preview from an untrusted app.

The bridge retains a digest and identity. The panel holds the PNG in memory.
An approval applies once to that exact preview and expires after 30 seconds.
The helper re-renders and compares it before [Windows OCR](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine)
and again before drawing. OCR output stays inside the helper. OCR availability
depends on WinRT metadata and installed language support. An OCR duplicate
blocks further processing. With separate consent, a miss or unavailable OCR
can trigger a blank-image probe, then one submission of the reviewed PNG
via [Ollama vision](https://docs.ollama.com/capabilities/vision).
When the first installed vision choice matches this session's unexpired
router and context size, the app can use the existing model slot. It
checks the digest, vision capability, memory reserve and JSON response
before the reviewed image goes to Ollama. It uses the vision role's
keep-alive and checks residency before and after inference. The app
never adopts a model left running by another client. When switching
models it must verify eviction before a new load.
No image retry is permitted. The panel waits for verified unload before using
any point. Esc suppresses pending output. It cannot recall a request in flight.

A complete grid transcription with a unique match can also supply hints
for the same connection for 30 seconds. One in-memory entry holds keyed
fingerprints of the image, layout and normalized labels. It retains no raw
pixels, coordinates or text. Reuse never extends the deadline. Each lookup
still requires a fresh approved crop, the separate vision checkbox, and a
new OCR miss or unavailable OCR. Different pixels or button geometry
invalidate the entry. Reuse cannot correct an earlier transcription error.
Use **Forget hints** or disconnect to discard the entry immediately.

For a grid of 2–16 flat buttons, including wrapped rows, the helper estimates cell centers. The
model transcribes labels in reading order and Python accepts only a unique exact
match in a complete list. For other images, the model receives the label and
returns a match count and a normalized point. Only a unique, bounded answer can
request a hint. Neither path validates the actual function of a painted area.
Rendering offsets, animation, missing text, prompt injection, partial occlusion
and model errors can all produce wrong or stale hints. A native review expires
after 120 seconds even if the service is slow. A hung provider can force helper
termination. The program never kills the observed app. Local services, OS memory
management, screen recorders and crash dumps are outside Open Computer Use's log policy.

## Linux display assumptions and permissions

- Use a trusted local X11 session, GTK 3, PyGObject, Cairo, Python Xlib
  and AT-SPI. A selected process may provide labels, roles, state and
  screen rectangles for a temporary hint. A lookup never authorizes
  simulated input, screen capture or invoking an accessible object.
- Wayland, forwarded displays, ambiguous ownership and unsupported scaling
  can prevent a correct hint. X11 properties can be spoofed and other clients
  on the same display can observe a hint. This feature assumes trusted apps
  and a private desktop. Do not use it over sensitive content.
- Native tests require a separate, disposable Xvfb display, fresh session
  bus, non-root account and a lab branch. No desktop display or existing bus
  is a test target. Only the synthetic test app can receive a click in a
  click-through test. Tests may inspect the generated overlay and fixture
  but must never capture an existing display. No personal app, shared
  drive, credential store or external service is needed.

## Linux preview

Linux resolves the explicit PID by inspecting application IDs on the AT-SPI
desktop. It explores only the matching application's roles and states, skips
password and text subtrees and enforces a traversal budget. The default
preview adapter cannot select tabs. The ordinary control finder checks enabled, showing, non-editable roles,
rejects defunct elements, and resolves identity twice. When the X11 guide
is enabled, a local helper receives the target query and accessibility
identity through a private pipe and rechecks the match. A numbered tab
request supplies only the ordinal and strip metadata. No screenshot,
control label or coordinate is saved by the guide.

For a named group, toolbar or selected tab, the finder also reads matching
container roles' accessible names. It matches a group against a panel or
grouping role. Duplicate visible, enabled parents cause an ambiguous result.
Buttons, links, checkboxes and radio buttons must be descendants of the
requested parent. The guide resolves the full query again and compares the
parent's AT-SPI object path digest, target path, role and bounds. The path
digest is an identity check within the provider, not authentication. A
provider can reuse paths or report incorrect labels. A provider that omits
the hierarchy can cause a miss. No AI or global retry follows a scoped miss.

The helper verifies the screen bounds, owner PID property, visible
rectangle, scale and X input region. GTK [pass-through](https://docs.gtk.org/gdk3/method.Window.set_pass_through.html)
and an [empty input shape](https://docs.gtk.org/gdk3/method.Window.input_shape_combine_region.html)
are set before mapping. The temporary drawing uses a role, tab
ordinal or a fixed name for a familiar exact match, and can show the current
checked or selected state. Partial matches and inferred suggestions omit
the state. The renderer gets no arbitrary text to display from the provider.
While visible it rechecks the node, geometry and window ownership about
every 100 ms. Changes can occur between checks. The hint normally expires
after 3.55 seconds, with a five-second process alarm for stalled native
calls. Exit and disconnect stop only the guide process. An unsupported
desktop or missing drawing dependency leaves the read-only preview available.

## Linux tab selection assumptions and permissions

- Tab changes need a trusted local X11 session, a non-root same-user
  process, AT-SPI selection support and a visible, unambiguous strip.
  A user explicitly opts in on connection in the panel, then reviews each
  change or batch. The CLI requires `--apply`. Guidance and control
  finder requests remain read-only. No direct keyboard or pointer
  commands are needed for tab changes.
- Open Computer Use needs permission to check process ownership and liveness, tab
  order, state, screen geometry and window ownership. No tab names or page
  text are required. The X server and app can misreport their state. Only
  use navigation in apps where changing tabs has no unwanted effects.
- During an approval, a separate X11 connection may listen for physical
  activity and focus changes. The guard needs only the existence of an
  event. It must never inspect, report or persist keystrokes or device
  details. The connection ends with the approval. A display without a
  working guard cannot be used for selection.
- A selection can finish after an interruption. Undo applies only after
  checking the last verified state and receiving another approval. It
  cannot reverse application side effects. Reordered tabs, a transient
  provider failure, focus changes or a model mistake can interrupt a batch.
  The app and control identities could change between a check and a call.
- Tests use the same private GTK fixture and disposable guest as the
  Linux hint lab. Only a private Xvfb server verified by its process ID
  and Unix socket credentials can receive synthetic interference. No
  outside desktop, shared drives, live input or network is used during tests.

The opt-in adapter holds a process descriptor, checks the real, effective,
saved and filesystem UIDs, and requires one unambiguous selection. Each
review binds the app, strip, ordered accessibility objects, window,
tab rectangles, active index and proposed path. A single-use guard
subscribes to [XInput 2.2](https://xorg.freedesktop.org/archive/current/doc/inputproto/XI2proto.txt)
activity and checks the event count, original focus and stop flag between
steps and before [AT-SPI selection](https://gnome.pages.gitlab.gnome.org/at-spi2-core/libatspi/method.Selection.select_child.html).
The code checks the tab's center against the accessibility tree and asks
only the strip to select its child by index. The full state must match
the expected new selection before a further step can start. The deadline
is 30 seconds. It limits starting another step, and cannot interrupt a
blocked native call. Never retry an uncertain selection automatically.

Local display checks rely on environment flags, a Unix socket, X server
extensions and app-supplied window properties. They cannot authenticate
a hostile server, compositor, remote desktop proxy or app. Event payloads
can be buffered by the X client library until the connection closes.
Open Computer Use checks only that the queue stays empty. A spurious event or even
the release of the key used to approve a move may end a batch early.

## Reaction fixture

Only the lab build compiles `ReactionLab.cs` together with the control finder.
The lab entry point creates a separate copy of its own executable on an
offscreen rectangle. It takes no target PID, coordinates or external executable.
The shared finder must identify a unique enabled button. The lab additionally
checks the child process start time, window ownership, runtime ID, button HWND,
live name and current input boundary. The discovered handle goes to the
fixture through its private pipe. The receiver accepts only one of its own
nine registered buttons and verifies the clicked index inside the handler.

An early experiment using cross-process UIA Invoke stopped on a foreground
change after one trial. The current grid uses the fixture's own PerformClick
method and retains foreground and input checks. It never injects a mouse or
keyboard event into the desktop. The separate interruption benchmark posts
synthetic messages to a private form only. Time from a hardware interrupt or
global keyboard hook is outside this measurement.

## Unresolved risks

- External clients and other checkouts can race the local lock. The Ollama API
  cannot attest to exclusive GPU use, driver allocations, all KV overhead or
  peak memory. A crash may leave a runner alive until its TTL. Check residency
  before retrying. Never evict another client's existing model to free space.
- Tag availability, mutable weights, model terms, CPU placement, RAM pressure,
  GPU spill, backend-specific reporting, long cold loads and timeouts vary.
  A single repeated JSON response can be cached. Measure p50 and p95 cold,
  warm, swap and end-to-end timings and grounding accuracy on matched fixtures
  before making a comparison with Freefall.
- Real focus can move between checks. Password metadata may be wrong or missing,
  neighboring pixels may expose secrets, and application text can be hostile.
  Native adapters must fail closed. Barge-in cannot retract issued OS events.
  Real files, registry changes, network sends and other external effects cannot
  inherit the fixture's rollback guarantee.
- Secure desktops, elevated windows, mixed DPI, Linux compositor restrictions,
  injected-input classification and scheduling delays require native testing.
  AT-SPI and Linux overlays have only been verified on a GTK fixture in Xvfb.
  Real application providers and OCR quality can differ from lab measurements.
- Private logs may contain local tag names. Git ignores and a field allowlist
  reduce accidental exposure but cannot guarantee privacy or prevent forced
  staging. Review timing metadata and diffs before sharing. Set retention
  limits before recurring runs. Branch hooks are bypassable. Sandbox escape,
  VM snapshot correctness and CI trust require separate validation.

## Standard Windows menu paths

The desktop user selects a trusted app by PID. Menu lookup reads the attached
window's native menu metadata, including entries in closed submenus. It uses
the session's normal desktop access. No input, admin rights, model context,
new network access or screenshots are involved. It examines up to six levels
and 512 items per pass. Only an exact route and recognized shortcut leave
the helper. They appear in local UI or command output and are excluded from
run events. Menu paths are advisory and untrusted. Applications can supply
misleading text, expose private content under an unexpected label, change
items after verification, or create entries only when a menu opens. The
helper skips unsupported labels and common sensitive branches. It cannot
guarantee the route is unique among unexposed or unsupported controls.
Do not use this feature on sensitive windows. A label or displayed shortcut
never grants permission to invoke anything.

## Offline app guide and reviewed search

The Windows helper may read only the selected process's image basename for
guide selection using its existing same-user, unelevated handle. A name
can be spoofed, so this never grants authority or dispatches a shortcut.
A named app or site can be looked up offline without reading a process.
Local reference entries describe documented defaults and may be stale.

A browser search is a separate external disclosure. It requires an explicit
review and confirmation of the exact terms. No browsing occurs for a local
miss alone. The fixed Google search URL contains only the approved query.
The default browser, operating system and search provider may retain
history, identify the user, open a window instead of a tab, or apply their
own settings. Simple filters catch some sensitive terms and paths but cannot
detect every secret. Never approve a private query. No browser content is
read back, installed, trusted as instructions, or used to authorize actions.

## Local reminders

Only the installed profile with its default configuration gets a reminder
store. The launcher holds its ordinary profile lock. The parser accepts
a single local wall time and title, with no model access, file choice,
app lookup, messaging, calendar sync or OS scheduling. A user must review
and save each change. Editing the request invalidates review. The save
reparses relative dates and checks the displayed history against disk.
Each record is created exclusively and read back. Existing history stays
in place when completing or reopening an item. The panel refuses linked
or malformed history, unexpected files and writes beyond 1,024 records.

Titles remain in local plain text under data/reminders after uninstall.
Keep the user profile private. The sensitive-word filter is incomplete.
A damaged or interrupted write may prevent reopening the list. Another
process running as the user can modify local data. A local time has no
fixed UTC offset. Travel, daylight saving changes, sleep and clock changes
can advance or delay the count. Only the running panel signals due items.
This feature is unsuitable for critical alerts.
