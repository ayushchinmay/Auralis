# Offline Git and fixture workflow

## Windows x64 installer

1. Run `python -B tools/build_wheel.py` with pip, setuptools and wheel
   available locally. This builds offline in an empty directory and checks
   the resulting package against the source tree. Run
   `python -B tools/build_setup.py` for the Python setup outputs before
   building the EXE. Put the official [Python x64 archive](https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.zip)
   under `artifacts/runs/python-3.14.11-amd64.zip`. Check the
   [Python.org runtime index](https://www.python.org/ftp/python/index-windows.json)
   when refreshing this dependency. The SHA-256 pin in
   `tools/build_windows.py` must match the reviewed release.
2. From a Windows checkout, run `python tools/build_windows.py`.
   The build uses the 64-bit Framework compiler. It includes the
   runtime license and omits third-party site packages, pip, docs,
   development headers, IDLE, venv and demos. Both hosts use the
   current user's privileges. No compiler or runtime is installed
   into the build machine's system directories. Run
   `python -B tools/build_installers.py --windows-only` to package the
   matching Windows ZIP. Record the wheel, Python setup, setup ZIP,
   Windows EXE and Windows ZIP hashes in that order in the versioned
   checksum file before running the installed checks.
3. On a `lab/*` checkout, retain the 0.29 Python installer for the
   upgrade fixture. Run `python -m benchmarks.windows_setup_lab DIGEST`,
   replacing DIGEST with the new EXE's lowercase SHA-256. This harness
   starts the two real GUI entry points on a fresh inactive desktop,
   limits PATH to System32 in the test profile and checks a locked
   upgrade, normal upgrade, changed module, uninstall and reinstall.
   It verifies the prior installer hash and never uses the live profile.
4. Once the prior and current installer hashes are recorded, run
   `python -B -m benchmarks.windows_upgrade_lab` to check the latest
   upgrade and recovery path. Use `python -B -m benchmarks.windows_milestone`
   to exercise the current EXE in a temporary profile. That suite uses
   private desktops for settings, VS Code and Chrome, with simulated
   focus and input, synthetic Windows English speech and a local model.
   It expects VS Code, Chrome, Zira and an installed router candidate.
   Inference trials run sequentially. Model downloads are off.
   For the Password Game opening in existing browser windows, run
   `python -B -m benchmarks.editor_navigation_lab rules/chrome-quick rules/msedge-quick rules/chrome-group rules/msedge-group`.
   The lab uses a helper compiled for one offline page. It simulates
   foreground ownership and shortcut delivery. The browser counts actual
   input events and checks the entry independently. No live site is used.
   The [Quick bar checks](benchmarks.md#windows-02230-quick-bar-in-more-editors)
   use an isolated Office ribbon fixture and two blank KiCad profiles.
   The two VS Code AI cases also require a local router. They check
   review, preparation, and reuse after unloading the model. The separate
   `tools/code-ai-auto` case checks one-press opening. To exercise the
   built-in browser and VS Code commands without inference, run
   `python -B -m benchmarks.editor_navigation_lab --installed tools/chrome-triple tools/msedge tools/code`.
   For the Settings and cursor checks, run
   `python -B -m benchmarks.editor_navigation_lab --installed setup/models setup/cursor`.
   Model results are synthetic. The Settings fixture rejects network and
   process launches, tests cancellation and stale offers, and saves the
   selected priority only in its temporary profile.
   To check the new spoken editor shortcuts, run
   `python -B -m benchmarks.editor_navigation_lab --installed office/voice-examples office/voice-here pcb/voice-here schematic/voice-here`.
   The examples use synthetic Zira speech without dispatching actions.
   Office uses a synthetic ribbon and the real review prompt. The KiCad
   checks use blank editors and check for the hotkey dialog. Those three
   inject recognized text and leave the microphone off.
   To test the [Sudoku shortcuts](setup.md#solve-sudoku-in-the-current-window)
   on two offline boards in one browser process, run
   `python -B -m benchmarks.editor_navigation_lab --installed tools/sudoku-chrome tools/sudoku-msedge tools/sudoku-voice-chrome tools/sudoku-voice-msedge`.
   The speech cases feed synthetic Zira audio into the local recognizer.
   An independent UI Automation reader checks both grids.
   For [tab and text shortcuts](setup.md#find-a-tab-or-phrase-in-the-current-window),
   run `python -B -m benchmarks.editor_navigation_lab --installed tools/browser-chrome tools/browser-msedge tools/browser-voice-chrome tools/browser-voice-msedge`.
   Both browser windows have the same destination titles. A separate
   reader checks tab selection and the visible paragraph in each window.
   For semantic heading search, run
   `python -B -m benchmarks.editor_navigation_lab tools/browser-topic-chrome tools/browser-topic-msedge`.
   Each case uses one local inference, unloads the model, then repeats
   the request from another tab in the original browser window.
   The unfamiliar-menu trials use a synthetic WPF app on an inactive
   desktop. To run the source checks separately on a Windows lab branch,
   run `python -B -m benchmarks.editor_navigation_lab tree/menu-uia-path-option-unknown-voice tree/menu-uia-path-option-unknown-back tree/menu-uia-path-option-unknown-renamed tree/menu-uia-path-find-unknown-budget`.
   The fixture checks its own open menus and counts decoy actions. The
   speech trial uses synthetic Zira audio. No microphone or model is needed.
   For the Win32 application preferences path, run
   `python -B -m benchmarks.editor_navigation_lab tree/menu-native-natural tree/menu-native-stale tree/menu-native-collision tree/menu-native-private tree/menu-native-wrong`.
   These trials use a disposable native menu, an owned dialog and a
   synthetic command handler that records unexpected invocations.
5. On a clean release checkout run `python -B tools/verify_windows.py`
   with the five build outputs and both pinned runtime archives present.
   It checks the committed digest list, compares the wheel with source,
   reads the installer's embedded ZIP in memory, verifies the runtime
   against the original archives and reconstructs the expected setup and
   launch manifest. Native helper checks cover the embedded pins. They
   do not independently establish how the binaries were compiled.
6. Publish the digest through a trusted channel with the exact file
   tested. Compiler timestamps can change the digest of a rebuild.
   Do not replace an existing binary of the same version or assume
   that an embedded integrity check authenticates the publisher.

## Python-based installer

After building the wheel, run `python tools/build_setup.py` to check
the wheel against the current package and produce the standalone
setup file and a ZIP with a guide and SHA-256 digest. Distribute the
digest through a trusted channel. The setup file is unsigned. Test
`python -m benchmarks.setup_lab` on a lab branch before distribution.
It redirects the profile into a temporary folder, disables inventory
in the test profile and drives Tk without using a personal app.
The update test changes only the simulated installed version number.

For the Linux command comparison, use `python -m benchmarks.command_lab`
inside the same unprivileged lab as the short-label comparison with
the pinned resolver and fixture files. Never install third-party
automation tools on the host for this check.

On Windows with a local router installed and a `lab/*` branch, run
`python -m benchmarks.prepare_ground_lab` for a comparison of model
preparation alone and model preparation with native helpers. Use a
trusted checkout with private temporary storage. Allow four model
loads. The harness launches offscreen apps, checks live control
identity and hidden-window refusal, opens and dismisses the ink
process without placing a stroke, and releases the model each time.

On a `lab/*` branch, use `python -m benchmarks.prepare_lab` for a
synthetic panel check with a stalled inventory. For the Windows
comparison, verify both configured router ranks are installed locally
with `python -m skyfall doctor`. Keep other GPU clients idle and run
`python -m benchmarks.router_pair_lab` for four synthetic language
passes followed by `python -m benchmarks.ask_lab --grounding` for
read-only fixture previews. Compare the same cases in the same order.
The pre-shortcut baseline uses the resolver from commit `38db0d6`.

For offline packaging, run `python tools/build_wheel.py` in a trusted
checkout with pip, setuptools and wheel already installed. It builds
from a fresh temporary tree, compares packaged code and schemas with
source bytes and refuses to replace a different existing wheel.
This avoids reusing stale copies when file timestamps change.

## GitHub checks

The original checkout now uses a private GitHub origin. Keep the
bootstrap commit on main and send topic branches for review. Server
protection was unavailable on this private plan. Enable local hooks
with `git config core.hooksPath .githooks` in a trusted clone.
Optionally pin the origin with `git config --local skyfall.expectedOrigin URL`.
The pre-push hook checks reachable SHA-1 objects for sensitive filenames,
links, large blobs, common token patterns and private keys. It reports
object IDs without printing matches. This is partial coverage.

For trusted development checkouts only, enable
`git config --local skyfall.checkLabPush true`. Before pushing a
`lab/*` branch this requires the same clean branch to be checked out
and runs synthetic unit tests, audit tests, preview timings and browser
evidence validation. It executes code from the checkout. Never enable
it for unreviewed branches. GitHub Actions uses a read-only hosted
workflow for pull requests targeting `main` and pushes to `main`.
Lab pushes rely on the local hook until a PR is open. This avoids two
hosted runs for each update to an open PR. Check job status separately,
as a startup failure runs no tests.

Run `python -I tools/audit_history.py`, `python tools/test_audit.py`,
`python -m unittest discover -s tests` and `python -m benchmarks.fast_path`.
The latency check times 300 synthetic in-process tab previews with AI
enabled and fails on inference, selection or p95 at or above 10 ms.
Rendering, UIA and model startup are outside this clock.

Run `python -m benchmarks.compare_pages` to rescore stored results.
Use `--reference /path/to/everyday.json` for the pinned data check.
For a fresh run follow the isolated test pipe setup below with signed
Firefox in the guest. Use `benchmarks.page_lab.serve(child)` on the
host and `python3 -m benchmarks.page_lab --pipe` in the guest three
times. Only loopback may be available. Run `python -m benchmarks.page_panel_lab`
for consent checks or add `--ai` in a Windows lab for one synthetic
sample in the ignored run directory. These checks never open host Edge.

## Startup and preparation lab

Run `python -m unittest tests.test_startup` for socket, GPU, ownership,
cancellation and evidence checks. To rescore offline, run
`python -m benchmarks.compare_startup`. It checks the prior package
against the [earlier letter record](letter-evidence.json), validates
the [startup traces](startup-evidence.json) and scores the Writer
observations independently of the Windows draft timings.

On a trusted `lab/*` branch, use an offscreen Windows test session
or an isolated Linux X11 guest for `python -m benchmarks.prepare_lab`.
The default is a simulated service. The test holds the first probe,
stops preparation, retries, previews a tab move while loading, opens
Write, drafts a synthetic letter, waits for expiry and checks a manual
release. It discards its own unsaved text.

The following two runs use real local inference. Use a dedicated Windows
lab with the per-user Ollama installation, a configured model already
on disk, no other model jobs and no listener on port 11434. Do not stop
a shared service to run these checks.

```powershell
python -m benchmarks.startup_lab --trials 3
python -m benchmarks.prepare_lab --ai
```

For the comparison, load each wheel's `skyfall` package first on the
Python import path, keep the same checkout's benchmark drivers and
`config.yaml` and verify the import location. Record the SHA-256 of each
wheel and the final JSON line of each command. Keep failed readiness
attempts. The draft timer starts before creating the model worker. The
panel timer includes Tk's readiness polling. The live preparation check
uses a five-second test TTL and skips the artificial delays. For the
independent Writer check use the primary `--pipe` group below.

## New document lab

Run these checks from the checkout. The scorer reads only stored
measurements. The optional reference check takes the exact unmodified
[public dataset](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json).
It verifies its Git blob ID, request, timing interval, stated Freefall
permission policy, input modes and outcomes.

```sh
python -m unittest tests.test_documents
python -m benchmarks.compare_letters
python -m benchmarks.compare_letters --reference /path/to/everyday.json
```

For desktop checks use a local `lab/*` branch. Run
`python -m benchmarks.document_panel_lab` in a Windows lab or an isolated
X11 guest. It creates its own folder. On Windows the test substitutes an
offscreen foreground token. To include the synthetic local AI request
on Windows with a dedicated idle Ollama installation, run
`python -c "from benchmarks.document_panel_lab import main; main(ai=True)"`.
It will never launch Word. The Windows test deliberately edits the
letter and invalidates approval three ways before checking the saved XML.

For the Writer test follow the [isolated test pipe setup](#informal-label-lab).
Add the signed `libreoffice-writer` and `libreoffice-gtk` packages to the
Alpine guest. Use `python3 -m benchmarks.letter_lab --pipe` there and
`benchmarks.letter_lab.serve(child)` on the host. A second independent run
adds `--transfer` and calls `serve(child, transfer=True)`. Allow up to
180 seconds for the group. For the last six cases, run separately with
`--fresh` and `serve(child, fresh=True)`. Supply the same verified wheel on both ends
and the current lab drivers. The host accepts only the next expected
index. Only fixed synthetic requests are eligible. The guest receives
plain JSON text or a refusal. No host desktop or personal files enter
the guest. Test approval, folder and file stem are provided by the lab.
Never point the readback at a personal bus, profile or display.

In [the evidence](letter-evidence.json) `brief_ms` measures the host
call, `draft_ms` the arrival of editable text, `panel_ms` the panel
acknowledgement and `observed_ms` the beginning of the passing AT-SPI
poll. `read_ms` includes the full readback. The synchronous lab observer
can delay processing a Tk notification, so panel acknowledgement may
follow the observation. The first row includes the cold server, model
and editor. Keep all three subsequent public repetitions, each with a
new filename. Report other requests separately.

The first wheel is recorded as `prior` (0.22.0). It preceded the
standalone number instruction and stricter duplicate checks. `release`
is 0.22.1. The plain `--pipe` run and `--transfer` used both versions.
The first transfer set informed the prompt change. Only `--fresh` was
written after the final build. `unavailable`, when present, lists polls
where the provider threw a bus error. The observer keeps the original
clock running and sends no second request.

## Interrupting inference

Run `python -m unittest tests.test_inference` for the transport,
handoff and cleanup checks. Run `python -m benchmarks.compare_inference`
to recompute [the comparison](benchmarks.md#interrupting-local-inference)
from the [stored trials](interruption-evidence.json). Neither command
needs Ollama or a display.

Run `python -m benchmarks.inference_lab --trials 5` on a Windows
`lab/*` branch to collect fresh data. Use a dedicated idle local
server or the private server launcher and an installed router that
passes the residency checks. Load only the runtime package from the
wheel under test. Keep the same current benchmark driver, config,
hardware and router for both versions. The harness starts a synthetic
offscreen window and uses the normal provider. Stop timing begins
when a test event is signalled about 60 ms into the HTTP response
wait. A stop before the first probe finishes must suppress both
the second probe and the user request in 0.21. The older wheel is
expected to send both. Each subsequent trial preloads the router.
Check every unload, the process lock, a direct query and a final
fresh model decision. Fail if a guide was requested after a stop,
a proposal remains armed or a control was activated.

Use `python -m benchmarks.panel_lab` for the independent offscreen
test of Esc handling while a synthetic model reply is held back.
Repeat the [fixed walkthrough pipe](#informal-label-lab) for Linux.
In that test, the guest measures motion to return with the overlay
gone. It then waits for the host reply outside that interval before
the next case. The test pipe has no model cancellation protocol.

## Phrase lookup lab

Run `python -m benchmarks.compare_audio_controls` to rescore the
0.70.0 and 0.71.1 wheels offline. Use `python -m unittest tests.test_audio_controls`
for matching and evidence checks. On Windows, run
`python -m benchmarks.audio_controls` on a lab branch with the offscreen
fixture. In the private Linux guest described below, stage the same
pinned reference files and run `python -m benchmarks.meaning_pairs --transport`
once per wheel without a model. Run the mixer pipe below in the order
0.70.0, 0.71.1, 0.71.1, 0.70.0 with one private server at a time.
Use the same verified wheel for the host and guest in each trial.

Use `python -m unittest tests.test_phrasing` and
`python -m benchmarks.compare_phrases` to verify the current rules
and rescore [0.20 evidence](phrasing-evidence.json) alongside the
[0.19 rows](meaning-evidence.json). These commands need no desktop
or model. The two recorded SHA-256 values identify the tested wheels.
Each Linux matcher row contains the Open Computer Use slot, Freefall slot, AI
call flag and Open Computer Use ms. Slots start at zero. The scorer verifies the
same control order and reference decision across versions.

For Windows run `python -m benchmarks.meaning_lab --phrases` on an
offline `lab/*` branch with a local router available. The `direct`
rows represent possible matches in a lab-only build. It restricts
those matches to synthetic controls entirely outside the desktop and
returns hidden before arming any hint. The harness disables the
answer-key slot, repeats the lookup and restores the slot. For a
visible production check, also run the [private desktop visibility
test](#walkthrough-lab). Use the run with `--phrases` for comparisons
that include the alternate titles. Older production offscreen tests
skip possible matches outside the desktop.

Follow the [fixed test pipe procedure](#informal-label-lab) with the
0.20 package to repeat the original, additional and walkthrough runs.
For the mixer, use `python3 -m benchmarks.meaning_pairs --pipe --mixer`
in the guest and `meaning_pairs.serve(child, mixer=True)` on the host.
Use the pinned reference files for this run as well. The mixer uses
the [same 36 requests](../benchmarks/mixer_cases.py) with both versions
and the same 0.20 benchmark drivers. Run once with 0.19 on both ends
and then with 0.20 on both ends. Verify that the selected wheel supplies
all runtime modules, without mixing in files from the working tree.
The host and guest send synthetic indices and model suggestions only.
Both runs should have the same accessible controls and order. Record
the earlier result as `mixer_prior` and the later as `mixer`.

## Informal label lab

Use `python -m unittest tests.test_meaning` and
`python -m benchmarks.compare_meaning` to test the guards and recompute
the [measurements](benchmarks.md#informal-control-names-and-local-ai)
from [retained rows](meaning-evidence.json). These commands use no
desktop or model. The bundle records the SHA-256 of the tested wheel.
Its `development` results precede the final label prompt and recheck.
The other runs used the packaged Python and native sources.

For fresh Windows data use a `lab/*` branch, an idle local Ollama
installation, the checked-in config and disposable fixtures. Run
`python -m benchmarks.meaning_lab`. The first output line identifies
the private run folder. The last is JSON. The standard rows follow
`SEMANTIC + FRESH` in [control_lab.py](../benchmarks/control_lab.py).
The studio rows and group order follow [meaning_cases.py](../benchmarks/meaning_cases.py).
Rows contain status, lookup ms and optional replay ms. Groups contain
three correctness flags and wall time for each strategy. The model
is released before replay. No labels or screenshots are needed in
the exported result.

The Linux trials require an unprivileged disposable guest on `lab/*`
with the [walkthrough setup](#walkthrough-lab). Keep host drives, GUI,
interop, GPU and networking disconnected. Stage the trusted test files
and package before starting. For the two matcher trials only, include
the [verified reference files](#positional-grounding-lab). Keep the
model on the host. Run each trial separately with a fresh guest process
whose binary stdin and stdout are pipes to the host. No port forwarding
is needed.

| Guest process | Host function from `benchmarks` |
| --- | --- |
| `python3 -m benchmarks.meaning_tour --pipe` | `meaning_tour.serve(child)` |
| `python3 -m benchmarks.meaning_pairs --pipe` | `meaning_pairs.serve(child)` |
| `python3 -m benchmarks.meaning_pairs --pipe --additional` | `meaning_pairs.serve(child, additional=True)` |

For example, given a trusted launcher argument list `argv` that starts
the first command in the prepared guest, run this on the host from the
lab checkout. Keep diagnostics on stderr and bound each child lifetime.

```python
import subprocess
import threading
from benchmarks import meaning_tour

with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
    timer = threading.Timer(105, child.kill)
    timer.start()
    try:
        meaning_tour.serve(child)
    finally:
        timer.cancel()
        if child.poll() is None:
            child.kill()
```

Each host function accepts only predeclared synthetic indices for model
calls. The guest checks the actual prompt against the expected phrase
or group and applies normal label validation to the reply. The tour
records mapping times from preview start and elapsed times from injected
motion through return and layer disappearance. Paired rows contain the
Open Computer Use control index, Freefall control index, whether a model call was
made and Open Computer Use ms. Indices use `LABELS` in [short_lab.py](../benchmarks/short_lab.py).
A null index represents a refusal. Keep the `additional` cases separate
from the original `pairs`. Retain failures and retire the disposable
guest after verification.

## Short name lab

Use `python -m unittest tests.test_short` for the offline matcher and
safety tests. Run `python -m benchmarks.compare_short` for scores and
timings from [retained rows](short-evidence.json). Both run without
display or model access and without the external matcher.

To repeat the live comparison, use the same private Linux guest and
two verified, temporary source slices described below. Run
`python3 -m benchmarks.grounding_lab` and `python3 -m benchmarks.short_lab`
as an unprivileged user on a `lab/*` branch. Each creates a dedicated
Xvfb display and session bus. The second runs a standard English GTK3
color chooser and an editing toolbar. Its palette check requires the
48 expected buttons and radio controls. A different GTK version or
locale can invalidate the comparison. Settings use a memory backend.
For Windows run the inactive desktop `visibility` check in the
[walkthrough lab](#walkthrough-lab).

The retained bundle identifies the tested wheel by SHA-256. It contains
the original development run before omission support (`development`),
the new short-name run (`release`) and the repeated 72 cases (`grids`).
Slots index each fixture's `LABELS` list in [short_lab.py](../benchmarks/short_lab.py).
Each `rows` entry holds the category, expected slot, Open Computer Use slot,
Freefall slot and Open Computer Use milliseconds. A null slot means no target.
Each `paired` entry starts with a zero-based prompt number and stores
the four times in one, two, two, one scan order. See the
[results and limitations](benchmarks.md#short-names-and-spelling-slips).

## Positional grounding lab

Run `python -m unittest tests.test_grounding` and
`python -m benchmarks.compare_grounding` to check the rules and
rescore [saved data](grounding-evidence.json) offline. The native Windows
test is part of `visibility` in the walkthrough lab below.

To collect new data, use a disposable Linux guest with the walkthrough
dependencies below and a `lab/*` branch. Isolate its network, host drives,
interop, GPU, session bus and display. Use an unprivileged account.
Supply only the inspected source from the pinned Freefall commit.
For the recorded comparison we used
[resolve.py](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/src/freefall/live/resolve.py)
and [test_live.py](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/tests/test_live.py).
Prepare these two temporary files at the guest checkout root, with
UTF-8 and LF endings. Each range includes the first marker and excludes
the last. Strip outer whitespace after joining and end with one LF.

| Temporary file | Source ranges |
| --- | --- |
| `resolver.txt` | From `TEXT_ROLES =` to `class ProviderGrounder:` |
| `fixture.txt` | From `FIXTURE =` to `def tone(`, immediately followed by `def test_match_ax_targets` to `def test_voiced_and_resample` |

Run `python3 -m benchmarks.grounding_lab` inside the guest. It checks
both SHA-256 digests before loading the reference definitions. Only
constant assignments and functions from the matching slice are loaded.
The external test supplies literal rows and assertions. It must pass
all six cases before the driver runs any grid. Keep the temporary files
out of the distribution. The command emits JSON on stdout. For a wheel
test use the verified wheel's Python modules in the guest checkout and
record its host SHA-256 as `wheel_sha256` alongside that output.
See [results and limitations](benchmarks.md#finding-controls-by-position).

## Walkthrough lab

`python -m benchmarks.compare_tours` scores the checked-in decision
and dismissal samples offline. No Rust compiler or display is needed.
Run native tests only on a `lab/*` branch. The Windows check uses the
isolated desktop harness shared with the display-preference tests.

```sh
python -m unittest tests.test_tours
python -c "from benchmarks.view_lab import visibility; from skyfall.audit import Run; visibility(Run())"
```

Run the following commands unprivileged inside a disposable Linux guest
with no personal files, host mounts, desktop access or network. Use the
GTK, Xvfb, AT-SPI and XInput dependencies of the Linux tab lab. The
renderer demo also requires Pillow. Its stdout is binary. Use binary
redirection in the guest only and a new filename.

```sh
python3 -m benchmarks.tour_lab --trials 12
python3 -m benchmarks.linux_tabs_lab --trials 3
python3 -m benchmarks.linux_lab --trials 5
python3 -m benchmarks.tour_demo > example-walkthrough.gif
```

To rerun the independent policy comparison, stage the exact
[pinned safety.rs](https://github.com/walidboulanouar/freefall/blob/855d3eeb535fd69f07bb223c2dac695e5e71addf/clients/core/src/safety.rs)
in the disposable guest's checkout root. This file is external to the
Open Computer Use archive. The driver checks SHA-256
`a61e392211c09142875e2e5a6e807a1ba0be5e3b0ec8b61bc8e1284a497b40ff`
before extracting the decision types and compiling with `rustc`.
Use Alpine 3.22 with Rust 1.87, GCC and musl development files or a
compatible environment. Run `python3 -m benchmarks.takeover_lab`.
The driver never invokes a full third-party client. Keep its test
inputs on the lab-owned Xvfb server. The [results and method](benchmarks.md#paired-stop-decisions)
explain the Escape timer compatibility edit, normalized event types and
different purposes of the two Freefall modes.

## Isolated photo tasks

Use a fresh `lab/*` checkout and a test account or disposable VM with
a private local temporary directory. Tests create their own files. No
command accepts the path of a personal album. On Windows use a standard
interactive desktop and Python 3.11+ with Tk. On Linux run as a non-root
user with the private Xvfb fixture dependencies below. Use ext, tmpfs,
Btrfs or XFS. Pillow is needed only for photo generation in the benchmark.

```sh
python -m unittest tests.test_photos
python -m benchmarks.photo_panel_lab
python -m benchmarks.photo_lab
python -m benchmarks.photo_lab --ai
python -m benchmarks.compare_photos
```

`--ai` runs both groups and needs a local Ollama daemon or the supported
private Windows installation with a fitting, already installed router.
No pulls. The driver sends three trials per group to stdout as JSON
and progress to stderr. Move the mouse or press a key during a Windows
run to stop the current action. Use the separate panel test to exercise
recovery after a partial batch. No live desktop input is sent.
The scorer reads the checked-in observations. For the published
reference check, supply `--reference PATH` pointing to the unmodified
[pinned JSON](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json).
It checks the Git blob ID before reading the task, permission settings
and timings. The [comparison notes](benchmarks.md#photo-renaming-comparison)
describe timing boundaries and differences between the tests.

## Initialize once

The supplied checkout already has a local repository. For a fresh source directory
without Git metadata, run these commands from the project root.

```sh
git init -b main
git config --local core.hooksPath .githooks
git add .gitattributes .gitignore .githooks README.md "Open Computer Use.pyw" config.yaml pyproject.toml docs skyfall benchmarks tests artifacts/critic_packet.md
git update-index --chmod=+x .githooks/commit-msg .githooks/pre-commit .githooks/pre-push
git diff --cached --check
git diff --cached --stat
git commit -m "feat: bootstrap Open Computer Use offline diagnostics and fixture safety"
```

Git preserves hook execute bits on checkout. If importing an archive into Linux,
also run `chmod +x .githooks/*` before committing. Existing clones need
`git config --local core.hooksPath .githooks` once. The local hooks enforce a
Conventional Commit subject, block ordinary direct commits on established
`main`, and reject direct updates and deletion of remote `main`. Initial creation
from local `main` is allowed. Hooks do not protect against all Git operations.

## Local development and lab

```sh
git switch -c feat/uia-observer
python -m unittest discover -s tests -v
git switch main
git switch -c lab/fixture-smoke
python -m skyfall lab --cycles 10
git switch main
```

Use `git switch lab/fixture-smoke` if that branch already exists. The runner rejects
other branches, detached HEAD, pulls and probes. Each of 1–100 cycles constructs
fresh in-memory controls, checks routing precedence, blocks a password control
and verifies physical interruption. Results persist under `artifacts/runs/`.
There is no model inference or live OS actuator in lab mode. The runner never
changes branches, installs a scheduler or promotes its own changes.

For later scheduled runs use only reviewed code on `lab/*` in a disposable
checkout with built-in fixtures or a dedicated VM. Restore the known VM snapshot
before each native test and after failure. Disable shared folders, credentials,
host input and unneeded network access. Stop on a failed invariant, failed
restore or cancellation. Require human review before promoting a skill or change.

## Linux integration tests

Use a disposable Linux guest with no shared directories, desktop sockets,
credentials or outside network. Prepare dependencies in the guest before
isolating the test. One tested combination is Alpine 3.22 with Python 3.12,
`py3-gobject3`, `py3-cairo`, `python3-tkinter`, `gtk+3.0`, `at-spi2-core`,
`dbus`, `dbus-x11`, `xvfb`, `xauth`, `py3-xlib`, `libxi`, `libx11`, `font-dejavu` and Git.
Use a fresh non-root user, a private writable home and runtime directory,
and a `lab/*` checkout of this revision.

```sh
python3 -m unittest discover -s tests
python3 -m benchmarks.linux_lab --trials 40 --evidence
python3 -m benchmarks.linux_tabs_lab --trials 20 --evidence
```

The harness starts its own Xvfb with a random Xauthority cookie and no
TCP listener, verifies its Unix socket peer, creates a session bus and
starts one GTK fixture. It accepts no target PID or display. The guidance
test uses XTEST for one click after rechecking the server, fixture,
window, visible ink and empty input region. The tab test simulates motion,
Escape and a transient change of focus on the private display after its
own ownership and focus checks. The GTK process reports the actual
selection history and click count. Production code never sends XTEST
events. Keep only the public measurements for comparisons.
The additional JSON line from `--evidence` contains timings and statuses.
Stop on any failure and restore the guest before the next run.

### Browser keyboard comparison

The [scenario](https://openskydive.bot/benchmarks-everyday-game-2048.html)
is a local HTML test. The benchmark page and third-party binaries are
excluded from the distribution. Use the [pinned page](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/352feb01e997fd24257c2d063b8236ec1bac2302/bench/compare-video/scenarios/fixtures/2048.html)
and retain its [MIT notice](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/352feb01e997fd24257c2d063b8236ec1bac2302/LICENSE).
Before isolating the test, provision the exact raw bytes as
`osd-compare/2048.html` in the disposable checkout. The lab verifies the
SHA-256 digest `71a4bcc8b9a0391c87344eecca7e26b0c4b121830d9d93edc1df45338fb555d9`.

Add the signed Alpine `chromium` and `chromium-chromedriver` packages to
the Linux prerequisites. Use a clean non-root `lab/*` checkout in a private
mount, PID, IPC and network namespace. Only loopback should be present
and up. Remove host integrations, mount temporary home, runtime, shared
memory and X socket directories, and retain Chromium sandboxing. Run
each invocation in a fresh guest session. The browser cannot target a
personal profile, an external URL or a user-selected window.

```sh
python3 -m benchmarks.direction_lab --preflight
python3 -m benchmarks.direction_lab --measure
python3 -m benchmarks.direction_lab --during-pause
```

Preflight checks target refusal, unsupported keys, a different arrow
sequence and cancellation after an input event on the private display.
Measurement runs exactly three trials, reporting JSON with every title
poll as `[milliseconds, key count, score]`. Preserve failed attempts too.
The pause sweep uses a separate connection to the verified private server.
Run the same lab script with each wheel, 0.82.4 and 0.82.5. Keep the
default 800 ms pause between cycles. The sweep rejects a late sender,
an extra key, or reuse of the consumed approval. The recorded package
comparison includes the three direct and three AI trials for 0.82.5.
Use `python -m benchmarks.direction_language` to run the language-only
cases on a host with an idle local Ollama installation. On a quiet Windows
lab desktop, add `--tabs` to check an approved six-step tab path, undo,
replay and a second undo on an owned WPF fixture. The model is unloaded
before the first application change.

For the optional AI run, use `python3 -u -m benchmarks.direction_lab --ai`
as the guest command. Keep the guest offline. Connect its binary standard
streams through the VM harness. The following host-side loop expects
`child` to be the isolated guest process with separate pipes and the
same source revision. Start the local advisor before the guest sends a
question. The host evaluates only the fixed public instruction. Guest
output cannot select an endpoint or construct a model prompt.

```python
from benchmarks.direction_lab import advisor

with advisor() as respond:
    for line in child.stdout:
        if line.strip() == b"skyfall-scope-v1":
            child.stdin.write(respond())
            child.stdin.flush()
        elif line.startswith(b'{"status":'):
            print(line.decode("ascii").strip())
    result = child.wait(timeout=10)
```

The [scorer](../benchmarks/compare_directions.py) works offline on any
platform. Pass the unmodified [reference JSON](https://github.com/Mars-CRM-Agent/OpenSkydive/blob/f281f6ed9b1ad51b9324eee81e774aa33a187a2f/bench/results/everyday.json)
to verify the Git blob ID, instruction, published times and final counters.

```sh
python -m benchmarks.compare_directions
python -m benchmarks.compare_directions --reference /path/to/everyday.json
python -m benchmarks.compare_directions --v078 --reference /path/to/everyday.json
python -m benchmarks.compare_directions --pauses --reference /path/to/everyday.json
```

For the 0.78.0 interruption measurements, run the isolated direction lab
with each of `--before-dispatch`, `--takeover` and `--final-stop` separately.
Keep all 20 pre-dispatch rows, 19 between-key rows and the final acknowledgement.
The first pre-dispatch trial must observe zero keys.

## Windows integration tests

### Unified requests

Use a `lab/*` checkout of this revision. The first four commands interpret
synthetic Windows requests without attaching to applications. The second
pair uses the separate 28-case set. Run model tests sequentially with an
idle local Ollama installation and one eligible router.

```sh
python -m benchmarks.ask_lab --evidence
python -m benchmarks.ask_lab --ai --evidence
python -m benchmarks.ask_lab --fresh --evidence
python -m benchmarks.ask_lab --ai --fresh --evidence
python -m benchmarks.ask_lab --grounding --evidence
python -m benchmarks.ask_lab --filters --evidence
python -m benchmarks.ask_lab --panel
python -m benchmarks.ask_lab --actions
```

The last four commands start only their own offscreen Windows test apps.
`--grounding` uses local AI for previews with the native adapters in
read-only mode. `--filters` compares repeated previews with and without
a live helper. `--panel` checks consent and revocation, including the CLI.
`--actions` is separate. It exercises tab batches, undo, replay, display
preferences and list filters, including stopping after the first step.
Run it in a quiet disposable session. Any change in input or foreground
can interrupt the run. Check the independent state and keep interrupted
runs separate from successful trials. Never disable the guard.

On Linux the tab lab also checks Ask with an opt-in, an actual GTK
selection, two independently verified restorations and a replay.

### Mixed requests

Use a Windows `lab/*` branch. The default checks eight direct previews.
The AI run adds six requests with one or two unfamiliar clauses. It uses
the installed local router. Both runs compare order, tab destinations,
setting keys, desired values and any trailing hint against fixed answers.
The fixture separately counts selections, setting changes and button
presses. The final hint remains conditional until execution.

```sh
python -m benchmarks.workflow_lab --evidence
python -m benchmarks.workflow_lab --ai --evidence
python -m benchmarks.workflow_lab --stale
python -m benchmarks.workflow_lab --actions --evidence
python -m benchmarks.workflow_lab --interrupt --evidence
```

The stale check moves a checkbox and separately changes the selected tab
inside the offscreen fixture. It verifies rejection without issuing a grant.
Use `--actions` and `--interrupt` only in a quiet disposable Windows session. A real input
change should cancel the sequence. The test verifies both changes and
restoration twice, including a replay. The interruption run sets the stop
event during pauses in both group orders and checks a separately reviewed
undo. No personal app or PID is accepted.

The Linux `benchmarks.linux_tabs_lab --trials 3 --evidence` run also
exercises a single-tab underline, a two-tab arrow in the panel, interrupted
sequences and a missing control. The GTK app records selections and any
button press. Motion and Escape come only from the private virtual display.
The `workflows` rows include interruptions and incomplete final lookups.

### Display preferences

For display preferences use a current `lab/*` checkout. The following
commands exercise an offscreen WPF application with independent counters.

```sh
python -m benchmarks.view_lab --trials 6
python -m benchmarks.view_lab --trials 20 --no-pause --panel
python -m benchmarks.view_lab --trials 2 --no-pause --panel --visibility
python -m benchmarks.view_lab --ai
python -m benchmarks.view_lab --ai --fresh
```

The direct run alternates new requests and replays. It restores the
fixture after every trial. `--no-pause` changes only this process's
fixture configuration. The optional visibility check uses a fresh
[Windows desktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-createdesktopw)
without switching the input desktop. Both child processes check their
desktop name and input status before creating UI. The helper uses the
production visibility code in read-only mode. It verifies the layer's
styles and removal, then rejects a checkbox covered by a sibling control.
The ordinary offscreen action tests cannot exercise that point check.

The separate AI runs select a local router from installed tags. Every
case has a fixed expected change or refusal. Only a correct proposal can
be applied to the fixture. Each failure remains in the score. Compare
the run's `view_lab` events with [the redacted results](view-evidence.json).
No branch switch, training, system input or outside target is part of the tests.

For Slice 1, use `lab/windows-uia` or create a lab branch from the current feature
commit. The older `lab/fixture-smoke` branch points to the Slice 0 baseline.
Run `python -m skyfall lab --native --cycles 25` to exercise the viewer without a
model. This compiles a bundled C# source file, so use a reviewed checkout only.
Each cycle checks next, previous, next and home. Each run also verifies that
double Esc and mouse input messages stop queued fixture actions.

For a one-off integrated diagnostic, start the [dedicated daemon](../README.md)
and run `python -m skyfall bench --native --packet` from the same lab branch.
The benchmark uses a fixed set of synthetic requests and an isolated viewer.
The model-free `lab` command never starts or contacts Ollama.

For process-scoped navigation use a lab branch based on the newer tab code,
such as `lab/process-navigation`. Run `python -m skyfall lab --tabs --cycles 10`
for 60 selections including undo. Run `python -m benchmarks.tab_lab` to test
preview, stale-state refusal, 20 tab requests and 10 negative cases. Both start
only the repository's own disposable window. The latter launches a second helper
to test concurrent changes. Neither accepts a user-supplied PID.

For the panel use `lab/panel` or a new lab branch based on the current feature.

```sh
python -m benchmarks.panel_lab
python -m benchmarks.ink_lab
python -m benchmarks.ink_lab --motion
python -m benchmarks.guide_lab
```

The first command runs the panel offscreen and checks preview, refusal, cancellation,
confirmation and undo. It substitutes a recorder for the manual drawing command.
The optional `--motion` run also renders a 6.3-second GIF on a synthetic canvas.
Its transitions and hold times illustrate three separate hints in sequence.
The ink lab compiles the real renderer, checks offscreen windows, exercises synthetic
strokes and saves a generated `guide.png` in that run. The reviewed synthetic illustrations in
`docs/guide-preview.png`, `docs/guide-motion.gif`, `docs/menu-motion.gif`
and `docs/menu-redirect.gif` can be refreshed from this renderer.
Keep browser captures and other test images private.
The last command requires an idle GPU and a local installed router. It uses the
panel's optional inference path against five in-memory tabs. It never sends a
selection or opens a drawing surface. Each command requires a lab branch.

The `lab/control-guidance` branch also includes a synthetic control window
with duplicate labels, text fields and independently mutable buttons.

```sh
python -m benchmarks.control_lab
python -m benchmarks.control_lab --ai
python -m benchmarks.control_lab --fresh
```

The first run uses no model. The second exercises the prompt development
cases and the third uses different wording. Both AI runs require an idle local
router. Each positive is verified outside the timed lookup by disabling the
expected fixture control and checking that a fresh lookup fails. The harness
approves only verified meanings, evicts the model, and times replay with
inference off. It checks the fixture button activation count is zero.

Run `python -m benchmarks.reaction_lab --trials 40` from the same branch for
the Windows reaction and interruption checks. The command takes 1 to 100 trials
and accepts no application or target arguments. It starts its own offscreen
grid, times moving targets, then exercises two cancellation paths in a separate
viewer. Changing physical input or foreground focus stops the grid run and
records the verified subset. A stopped run never retries or resumes automatically.

Run `python -m benchmarks.guard_lab --trials 40` on `lab/interruptible-navigation`
or a newer lab branch to test both interruptions against the offscreen WPF
tab window. Any unexpected physical input or focus change may also interrupt a
test. The harness accepts no external target and checks the independent action
counter in the test window after every attempted sequence.

### Speech and endpoint tests

Use `lab/voice-input` or a current lab branch. Run the first two commands
on Windows with the installed US English desktop recognizer and Zira and
David desktop voices. Add `--speaker Zira` or `--speaker David` to run a
single voice. The paced run feeds frames in real time and takes roughly a
minute. Playback and microphone access are excluded. The Zira run includes
the simulated input driver. The panel lab substitutes the whole listening
worker and checks cancellation and late replies.

```sh
python -m benchmarks.voice_lab --paced
python -m benchmarks.panel_lab
python -m benchmarks.endpoint_lab artifacts/runs/freefall-voice
```

For the third command use a little-endian system. Place the seven WAV files
from the pinned [voice benchmark folder](https://github.com/walidboulanouar/freefall/tree/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/tests/fixtures/voice-bench),
[cough.wav](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/tests/fixtures/voice/cough.wav)
and [endpoint-step4-endpointing.json](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/endpoint-step4-endpointing.json)
in that ignored directory. This checkout already has these inputs. The
runner also accepts one-line Base64 WAV files with an added `.b64` suffix.
Only the verified speech data is decoded. No third-party code is loaded.
The replay writes `endpoint.json` beside the private log. The default
520 ms case must finish without early stops or missed ends. The 440 ms
comparison deliberately shows the cost of cutting the pause too short.

### Filtering and opening a result

Use `lab/search-navigation` or a newer lab branch. The harness accepts no
application IDs or arbitrary requests. It starts a private WPF app in two
modes, each outside the desktop. Use an idle session. Any intervening
input can end the run. There is no automatic retry.

```sh
python -m benchmarks.search_lab --trials 20
python -m benchmarks.search_lab --trials 20 --ai
python -m benchmarks.search_lab --trials 3 --ai --paced
python -m benchmarks.search_lab --trials 2 --ai --variants
python -m benchmarks.search_lab --trials 2 --ai --fresh
python -m benchmarks.search_lab --trials 2 --ai --challenge
```

Every run checks the production filter bridge, including restoration and
refusals. The lab-only bridge can also invoke its own Search and result
buttons. The default runs use zero inter-step delay. `--paced` retains the
configured delay. `--trials` sets the repeat count for the list and the
standard search. Each variety flag replaces the standard search with one
pass over its set. Only `--ai` starts inference. A wrong selection or
abstention counts as a failure and sets exit code 1. An unexpected native
failure stops the run. Read the private `run.jsonl` and redacted packet
under the printed directory. See [timing and scoring](benchmarks.md#windows-search-and-selection).

### Label review tests

Run `python -m benchmarks.labels_lab` on `lab/label-review` or a current lab
branch. Add `--ai` to try the local router on synthetic control labels. The
harness first verifies the production build excludes offscreen controls. A
lab-only build reverses the viewport requirement for list membership and
requires the fixture controls to be offscreen. All name, role, identity,
geometry and drawing checks stay active. No button should be pressed.
The AI run exits nonzero if any expected answer differs.

### Cropped image tests

On `lab/roi-grounding` or a current lab branch, run these from the checkout.

```sh
python -m benchmarks.vision_lab
python -m benchmarks.vision_lab --fresh
python -m benchmarks.vision_lab --mixed
python -m benchmarks.vision_lab --ai
python -m benchmarks.vision_lab --ai --fresh
python -m benchmarks.vision_lab --ai --mixed
python -m benchmarks.vision_lab --all
python -m benchmarks.vision_lab --ai --compact --candidate qwen3.5:4b
python -m benchmarks.vision_lab --ai --compact
python -m benchmarks.vision_lab --ai --light
```

The helper opens a borderless, offscreen synthetic canvas and rejects external
PIDs. The first three commands test installed Windows OCR. The mixed suite
checks uneven rows and columns, similar labels, duplicates and a heading.
Its AI run also verifies every native grid center before inference. The AI runs use a
deliberately absent OCR query so the model must read the labels itself. Each
turn includes a residency check and confirmed unload. One daemon serves the
suite. No weights are pulled and no images enter the review packet.
Use `--compact` for dark mixer buttons and `--light` for light toolbar buttons.
`--all` combines all five sets. The optional `--candidate` flag restricts
the in-memory lab policy to one configured model. Its rank in that run is
one. Leave it out to test normal settings and candidate selection.

### First-step comparison

Use `lab/first-step` or a lab branch containing its changes. Save the upstream
[task file](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/latency/planner-cases.json)
and [published results](https://github.com/walidboulanouar/freefall/blob/97ea463fa60fb9d44dce1b1114b1c0ff58abacb9/benchmarks/latency/planner-prompt-ab.json)
as plain JSON under the two ignored paths below. This workspace has local
copies. Source archives exclude all raw third-party files. The comparison checks
the digest of each input and never executes third-party code.

```sh
python -m benchmarks.first_step artifacts/runs/freefall-planner-cases.json --reference artifacts/runs/freefall-planner-prompt-ab.json
python -m benchmarks.first_step artifacts/runs/freefall-planner-cases.json --reverse --reps 1
```

The first run uses two passes. The second is an independent order-sensitivity
check and refuses a reference file. Both need one idle local model and an
empty Ollama residency list. No command or screen capture is performed.

## Connect later

For a new, empty remote, replace the placeholder in your shell before running
these commands. No remote is configured by Slice 0.

```sh
git remote add origin <REMOTE_URL>
git remote -v
git fetch origin
git branch -r
git push -u origin main
```

If a remote already has history, stop before the initial push and reconcile
through a topic branch and review. Never force-push the bootstrap. On the host,
protect `main` with required review, passing Windows and Linux fixture checks,
and blocked force pushes and deletion. Keep credentials out of Git URLs.
Choose a source license and check dependency and model terms before publication.

## Mistake audits

Generate a fresh review copy on a topic branch with
`python -m skyfall doctor --probe --packet`. Use `python -m skyfall lab --cycles 3 --packet`
on a lab branch for a separate fixture packet. Each command preserves its private
run and overwrites only the requested review copy. Inspect the result with
`git diff -- artifacts/critic_packet.md`.

The packet includes a bounded slice of the log, a timing table, UI and ROI counts,
and anonymized added/deleted line counts for tracked changes. Stage new files
before generating a packet if their counts should appear. The initial index is
used before the first commit. Paths, patches, arbitrary error strings, prompts,
raw trees, credentials, images and custom model names are excluded. Candidate
numbers are one-based policy ranks. Review locally and share manually only when
appropriate. Do not attach raw run logs or captures.

Build both script bundles on Windows with `python tools/build_installers.py` after building the wheel, Python setup and Windows setup. Verify each ZIP separately before distribution.
Run `python -m benchmarks.install_lab DIGEST` on a lab branch with the matching platform ZIP digest and desktop dependencies already available. It uses temporary profiles and disables launch.
