"""Verify desktop settings navigation against independent WPF events on a disposable desktop."""

from contextlib import ExitStack, closing, contextmanager, nullcontext
import ctypes
import os
from pathlib import Path
import re
import subprocess
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.edge_page_lab import owned
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import named_window
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.voice import DEFAULTS, Draft, transcribe
from skyfall.windows import compiled_helper


COLORS = "Open the Colors page under Display"
UNITS = "Open settings tree Preferences > Display > Units"
CHANNELS = "Open settings tree Audio > Channels"
QUALITY = "Open settings tree Advanced > Quality"
MISSING = "Open settings tree Advanced > Missing"
FONTS = "Open settings tree Tools > Fonts"
TITLE = re.compile(r"OCU tree ((?:[0-9]+ ){6}[0-9]+)")


@contextmanager
def fixture(desk, name, home, job, *, mode):
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir())
          and home.parent.parent == Path("artifacts/runs").resolve(), "blank lab folder required")
    framework = Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319"
    libraries = ("WindowsBase", "PresentationCore", "PresentationFramework", "UIAutomationClient", "UIAutomationTypes")
    program = home/"TreeFixture.exe"
    source = Path(__file__).resolve().with_name("TreeFixture.cs")
    args = [framework/"csc.exe", "/nologo", "/target:winexe", "/out:"+str(program), "/r:System.Xaml.dll",
            "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll", "/r:"+str(framework/"WPF/WindowsFormsIntegration.dll"),
            *("/r:"+str(framework/"WPF"/(ref+".dll")) for ref in libraries), source,
            source.with_name("SettingsTabsFixture.cs")]
    build = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
                           cwd=home, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not build.returncode, "fixture compiler "+build.stdout.decode("ascii", "replace")[-116:])
    args = [program, name] if mode == "navigation" else [program, name, mode]
    image = program.read_bytes()
    with ExitStack() as running:
        def start():
            running.close()
            lab.isolated(desk, name)
            check(program.read_bytes() == image, "changed fixture executable")
            return running.enter_context(_instance(desk, name, home, job, program, args))
        yield start(), start


@contextmanager
def _instance(desk, name, home, job, program, args):
    with lab.launch(desk, name, args, home) as child:
        def windows():
            lab.isolated(desk, name)
            return [(h, t) for h, p, t in owned(desk, job, program) if p == child.pid]

        try:
            deadline = time.monotonic() + 15
            while True:
                ready = [h for h, t in windows() if TITLE.fullmatch(t)]
                if ready:
                    break
                check(lab.kernel.WaitForSingleObject(child.process, 0) == 258, "tree fixture exited")
                check(time.monotonic() < deadline, "tree fixture not ready")
                time.sleep(.04)
            check(len(ready) == 1, "ambiguous tree window")
            hwnd, = ready

            def state():
                title = dict(windows()).get(hwnd, "")
                match = TITLE.fullmatch(title)
                check(match, "fixture window changed")
                return tuple(map(int, match[1].split()))

            yield child.pid, hwnd, state
        finally:
            for handle, _ in windows():
                lab.user.PostMessageW(handle, 0x10, 0, 0)
            check(lab.kernel.WaitForSingleObject(child.process, 5000) == 0, "tree fixture still running")
            code = lab.w.DWORD()
            check(lab.kernel.GetExitCodeProcess(child.process, ctypes.byref(code)) and code.value == 0,
                  f"fixture exit {code.value}")


def exercise_tree(name, home, job, task):
    natural_pair = task in ("menu-uia-sidebar-routing-control-pair-question", "sidebar-routing-control-pair-question")
    if natural_pair:
        task = task.removesuffix("-question") + ("" if task.startswith("menu-") else "-aliases")
    check(os.name == "nt" and branch().startswith("lab/") and
          task in ("navigation", "discover", "stalled", "intent", "sheets", "documents", "sheet-intent", "ring", "standalone", "standalone-preview",
                   "menu-nested-deep", "menu-nested-deep-disabled", "menu-nested-deep-duplicate",
                   "menu-native-page", "menu-native-dialog", "menu-native-natural", "menu-native-wrong",
                   "menu-native-stop", "menu-native-stale", "menu-native-disabled", "menu-native-checked",
                   "menu-native-generic", "menu-native-private", "menu-native-duplicate", "menu-native-collision",
                   "menu-nested-deep-stale", "menu-nested-deep-stop", "menu-nested-deep-repeat",
                   "menu-nested", "menu-nested-disabled", "menu-nested-duplicate", "menu-nested-stale",
                   "menu-bar-qualified-stale", "menu-bar-stop",
                   "menu-bar-gear", "menu-bar-gear-natural", "menu-bar-gear-duplicate", "menu-bar-gear-toggle",
                   "menu-bar-gear-id", "menu-bar-gear-label", "menu-bar-gear-conflict", "menu-bar-gear-extra",
                   "menu-bar-gear-stale", "menu-bar-gear-stop", "menu-bar-gear-blank", "menu-bar-gear-nested",
                   "menu-qualified", "menu-uia-qualified", "menu-bar-qualified", "menu-uia-qualified-duplicate",
                   "menu-dialog", "menu-dialog-ai", "menu-uia-dialog", "menu-dialog-wrong",
                   "menu-pages", "menu-path", "menu-ai", "menu-wrong", "menu-stop", "menu-toggle", "menu-duplicate", "menu-collision",
                   "menu-bar", "menu-bar-duplicate", "menu-stale", "menu-uia", "menu-uia-stop",
                   "menu-uia-deep", "menu-uia-deep-stop", "menu-uia-deep-stale", "menu-uia-deep-duplicate",
                   "menu-uia-deep-budget", "menu-uia-busy",
                   "menu-uia-scan", "menu-uia-scan-known", "menu-uia-scan-back",
                   "menu-uia-scan-generic", "menu-uia-scan-duplicate", "menu-uia-scan-budget",
                   "menu-uia-scan-stale", "menu-uia-scan-toggle", "menu-uia-scan-stop",
                   "menu-uia-scan-return-command", "menu-uia-scan-return-toggle", "menu-uia-scan-return-stop",
                   "menu-uia-path", "menu-uia-path-stop", "menu-uia-path-duplicate", "menu-uia-path-stale",
                   "menu-uia-path-toggle", "menu-uia-path-leaf", "menu-uia-path-voice",
                   "menu-uia-path-find", "menu-uia-path-find-moved", "menu-uia-path-find-back",
                   "menu-uia-path-find-voice", "menu-uia-path-find-duplicate", "menu-uia-path-find-stop",
                   "menu-uia-path-find-stale", "menu-uia-path-find-budget", "menu-uia-path-find-leaf",
                   "menu-uia-path-find-custom", "menu-uia-path-find-miss",
                   "menu-uia-path-find-unknown", "menu-uia-path-find-unknown-stop",
                   "menu-uia-path-find-unknown-budget", "menu-uia-path-option-unknown-renamed",
                   "menu-uia-path-find-unknown-crowded", "menu-uia-path-option-unknown-crowded",
                   "menu-uia-path-option-unknown", "menu-uia-path-option-unknown-voice",
                   "menu-uia-path-option-mark-voice", "menu-uia-path-option-mark-unknown",
                   "menu-uia-path-option-mark-unknown-alias-change",
                   "menu-uia-path-option-mark-unknown-alias-duplicate",
                   "menu-uia-path-option-mark-unknown-wording-change",
                   "menu-uia-path-option-mark-unknown-wording-duplicate",
                   "menu-uia-path-option-mark-edit-unknown", "menu-uia-path-option-mark-edit-voice",
                   "menu-uia-path-option-mark-edit-plain", "menu-uia-path-option-mark-edit-duplicate",
                   "menu-uia-path-option-mark-edit-replace", "menu-uia-path-option-mark-edit-drift",
                   "menu-uia-path-option-mark-edit-stop", "menu-uia-path-option-mark-edit-stale",
                   "menu-uia-path-option-mark-edit-late", "menu-uia-path-option-mark-edit-wrap",
                   "menu-uia-path-option-mark-edit-dismiss-wrap", "menu-uia-path-option-mark-edit-dismiss-unknown",
                   "menu-uia-path-option-mark-edit-dismiss-rebuilt", "menu-uia-path-option-mark-edit-dismiss-limit",
                   "menu-uia-path-option-mark-edit-dismiss-cancel",
                   "menu-uia-path-option-mark-edit-follow-wrap", "menu-uia-path-option-mark-edit-follow-voice",
                   "menu-uia-path-option-mark-edit-follow-intent-unknown", "menu-uia-path-option-mark-edit-follow-replace",
                   "menu-uia-path-option-mark-edit-follow-intent-unknown-voice",
                   "menu-uia-path-option-mark-edit-follow-unknown",
                   "menu-uia-path-option-mark-edit-natural-wrap", "menu-uia-path-option-mark-edit-natural-voice",
                   "menu-uia-path-option-mark-edit-natural-renamed-wrap", "menu-uia-path-option-mark-edit-natural-sidebar",
                   "menu-uia-path-option-mark-edit-natural-duplicate",
                   "menu-uia-path-option-mark-edit-panel",
                   "menu-uia-path-option-mark-edit-panel-voice",
                   "menu-uia-path-option-mark-edit-panel-bare",
                   "menu-uia-path-option-mark-edit-panel-renamed-panel",
                   "menu-uia-path-option-mark-edit-panel-custom-unknown",
                   "menu-uia-path-option-mark-edit-panel-custom-voice",
                   "menu-uia-path-option-mark-edit-panel-custom-duplicate",
                   "menu-uia-path-option-mark-edit-panel-custom-group",
                   "menu-uia-path-option-mark-edit-panel-custom-group-show",
                   "menu-uia-path-option-mark-edit-panel-custom-group-duplicate",
                   "menu-uia-path-option-mark-edit-panel-custom-outside",
                   "menu-uia-path-option-mark-intent-unknown", "menu-uia-path-option-intent-duplicate",
                   "menu-uia-path-option-mark-intent-unknown-uncatalogued",
                   "menu-uia-path-option-intent-voice",
                   "menu-uia-path-option-mark-plain", "menu-uia-path-option-mark-stop", "menu-uia-path-option-mark-drift",
                   "menu-uia-path-option-unknown-back", "menu-uia-path-option-unknown-stale",
                   "menu-uia-path-option-unknown-becomes-command", "menu-uia-path-option-unknown-becomes-toggle",
                   "menu-uia-path-option", "menu-uia-path-option-voice", "menu-uia-path-option-duplicate",
                   "menu-uia-path-option-spoken", "sidebar-lettering-spoken",
                   "menu-uia-path-option-cold-spoken", "sidebar-lettering-cold-spoken",
                   "menu-uia-path-option-toggle", "menu-uia-path-option-stop", "menu-uia-path-option-stale",
                   "menu-uia-path-option-becomes-command", "menu-uia-path-option-becomes-toggle",
                   "menu-uia-path-option-back", "menu-uia-path-option-replace", "menu-uia-path-option-disabled",
                   "menu-uia-deeper", "menu-uia-deeper-stop", "menu-uia-deeper-stale", "menu-uia-deeper-toggle",
                   "menu-uia-stale", "menu-uia-toggle", "menu-uia-disabled", "menu-uia-duplicate",
                   "menu-uia-missing", "menu-uia-forms", "menu-uia-late", "menu-uia-voice",
                   "menu-natural", "menu-bar-natural", "menu-uia-sidebar", "sidebar", "sidebar-values",
                   "sidebar-toggle", "sidebar-multiple", "sidebar-wrong", "sidebar-stalled", "menu-sidebar-ai",
                   "sidebar-graphics", "sidebar-graphics-ai", "sidebar-graphics-duplicate",
                   "sidebar-lettering", "sidebar-lettering-ai", "sidebar-lettering-duplicate",
                   "sidebar-lettering-missing", "menu-uia-sidebar-lettering", "sidebar-lettering-voice",
                   "sidebar-stale", "sidebar-stop", "menu-uia-sidebar-routing", "sidebar-routing-missing",
                   "sidebar-routing-duplicate", "sidebar-routing-budget", "sidebar-routing-stop", "sidebar-routing-stale",
                   "sidebar-routing-topic-ai", "sidebar-routing-topic-direct", "sidebar-routing-topic-duplicate",
                   "sidebar-routing-topic-voice", "sidebar-routing-selector-offline",
                   "sidebar-routing-replay", "sidebar-routing-control-replay", "sidebar-routing-control-aliases-replay",
                   "menu-uia-sidebar-routing-control-neutral", "sidebar-routing-control-neutral", "sidebar-routing-control-neutral-budget",
                   "sidebar-routing-control-neutral-missing", "sidebar-routing-control-neutral-tree",
                   "menu-uia-sidebar-routing-control-neutral-duo", "sidebar-routing-control-neutral-duo",
                   "sidebar-routing-control-neutral-duo-split", "sidebar-routing-control-neutral-duo-duplicate",
                   "sidebar-routing-control-neutral-duo-follow", "sidebar-routing-control-neutral-duo-follow-split",
                   "sidebar-routing-control", "sidebar-routing-control-duplicate",
                   "sidebar-routing-control-tree", "sidebar-routing-control-tree-duplicate",
                   "sidebar-routing-dedicated-input", "sidebar-routing-dedicated-output",
                   "sidebar-routing-dedicated-miss", "sidebar-routing-control-dedicated-output",
                   "sidebar-routing-control-loading", "sidebar-routing-control-loading-stuck",
                   "sidebar-routing-control-tree-late", "sidebar-routing-control-caption",
                   "sidebar-routing-control-selector", "sidebar-routing-control-selector-toggle",
                   "sidebar-routing-control-selector-radio",
                   "sidebar-routing-control-pair-rows", "sidebar-routing-control-pair-rows-duplicate",
                   "sidebar-routing-control-pair-rows-edit-split", "sidebar-routing-control-pair-rows-overlap-split",
                   "sidebar-routing-control-pair-rows-aliases-read",
                   "sidebar-routing-control-selector-editable", "sidebar-routing-control-selector-crowded",
                   "sidebar-routing-control-selector-conflict", "sidebar-routing-selector-ai",
                   "sidebar-routing-control-caption-unit", "sidebar-routing-control-caption-crowded",
                   "menu-uia-sidebar-routing-control-pair", "sidebar-routing-control-pair-stop",
                   "sidebar-routing-control-pair-aliases", "sidebar-routing-control-pair-aliases-duplicate",
                   "menu-uia-sidebar-routing-control-pair-aliases-read", "sidebar-routing-control-pair-aliases-read",
                   "sidebar-routing-control-pair-aliases-unreadable",
                   "sidebar-routing-control-pair", "sidebar-routing-control-pair-direct", "sidebar-routing-control-pair-partial",
                   "sidebar-routing-control-pair-split", "sidebar-routing-control-pair-duplicate",
                   "sidebar-routing-control-caption-duplicate", "sidebar-routing-control-caption-extra",
                   "sidebar-routing-control-tree-values", "sidebar-routing-control-tree-toggle",
                   "sidebar-routing-control-tree-wrong", "sidebar-routing-tree", "sidebar-routing-tree-stop",
                   "menu-uia-sidebar-routing-control", "sidebar-routing-control-missing", "handoff"),
          "Windows tree lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    run, config = Run(), load_config(Path("config.yaml"))
    voice_load = task == "sidebar-routing-topic-voice"
    menu_purpose = task.startswith("menu-uia-path-option-") and "-intent-" in task
    ai = menu_purpose or voice_load or task in ("sidebar-graphics-ai", "intent", "sheet-intent", "menu-ai", "menu-dialog-ai", "menu-sidebar-ai", "sidebar-routing-topic-ai",
                               "sidebar-routing-selector-ai", "sidebar-lettering-ai")
    menu = task.startswith("menu-")
    mode = {"menu-dialog-ai": "menu-pages", "menu-dialog": "menu-pages", "menu-uia-dialog": "menu-uia", "menu-dialog-wrong": "menu-wrong",
            "intent": "discover", "sheet-intent": "sheets", "ring": "sheets",
            "sidebar-routing-selector-ai": "sidebar-routing-control-pair-aliases-selector",
            "sidebar-routing-selector-offline": "sidebar-routing-control-pair-aliases-selector",
            "sidebar-routing-topic-direct": "sidebar-routing-control-pair-aliases-read",
            "sidebar-routing-topic-voice": "sidebar-routing-control-pair-aliases-read",
            "sidebar-routing-topic-ai": "sidebar-routing-control-pair-aliases-read",
            "sidebar-routing-topic-duplicate": "sidebar-routing-control-pair-aliases-duplicate",
            "menu-sidebar-ai": "menu-uia-sidebar", "handoff": "standalone", "standalone-preview": "standalone"}.get(task, task)
    if natural_pair and menu:
        mode += "-aliases-read"
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False,
                            prepare_after_idle=False, prepare_on_voice=voice_load)
    focus, results, layers = [], [], set()
    durations = []
    traces = []
    started = 0
    pointer_positions = set()
    transitions = {}
    observe_pair = task.endswith(("routing-control-pair", "-pair-direct", "-pair-partial"))
    spoken = task.endswith("-spoken")
    observer = None
    from skyfall import tree_navigation
    original_helper = tree_navigation.helper_process
    original_take = tree_navigation._take_standby

    def observed_take(*args, **kwargs):
        channel = original_take(*args, **kwargs)
        if channel is None or not started or not task.startswith("menu-uia-scan"):
            return channel
        child, receive = channel
        trace = traces[-1]
        trace.append(("standby", round(1000 * (time.perf_counter() - started))))
        def observed(**options):
            reply = receive(**options)
            stage = reply.partition(" ")[0] if reply else "eof"
            if stage in ("scan", "return", "invoke", "dispatched", "uncertain", "changed", "visit", "opened"):
                trace.append((stage, round(1000 * (time.perf_counter() - started))))
            return reply
        return child, observed

    @contextmanager
    def timed_helper(*args, **kwargs):
        nonlocal observer
        if not started and not spoken:
            with original_helper(*args, **kwargs) as channel:
                yield channel
            return
        trace = traces[-1]

        def stamp(name):
            if started:
                trace.append((name, round(1000 * (time.perf_counter() - started))))

        stamp("launch")
        with original_helper(*args, **kwargs) as (child, receive):
            stamp("pipe")
            observer = child

            def timed_receive(**options):
                stamp("read")
                reply = receive(**options)
                kind = reply.partition(" ")[0] if reply else "eof"
                stamp(kind if kind in {"expand", "scan", "return", "invoke", "dispatched", "inspect", "visit", "seek", "explore", "row", "located",
                                       "reached", "present", "opened", "eof"} else "reply")
                return reply

            try:
                yield child, timed_receive
            finally:
                observer = None
        stamp("closed")

    stop_metrics = {}
    desktop = named_window.Desktop()
    with (patch.object(tree_navigation, "helper_process", timed_helper),
          patch.object(tree_navigation, "_take_standby", observed_take),
          fixture(desk, name, home, job, mode=mode) as ((pid, hwnd, state), restart_fixture),
          closing(Session(config, run)) as session, closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        root = panel.root
        if task in ("ring", "standalone", "standalone-preview") or menu or task.startswith("sidebar"):
            root.geometry("+740+12")
        root.update()
        origin = root.winfo_id()

        def target_window():
            if menu and not desktop.enabled(hwnd):
                popup = desktop.owner(hwnd, 6)
                if popup and popup != hwnd and desktop.visible(popup) and desktop.enabled(popup):
                    return popup
            return hwnd

        def activate(target):
            check(target == target_window() and not focus and state(), "unexpected foreground transfer")
            focus.append(target)
            return True

        def wait():
            deadline = time.monotonic() + (95 if ai else 25)
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                process = observer
                if process is not None and spoken and started and process.poll() is None:
                    if "pointer_ms" not in stop_metrics and lab.layers(desk, process.pid):
                        stop_metrics["pointer_ms"] = round(1000 * (time.perf_counter() - started))
                    match = TITLE.fullmatch(dict(lab.windows(desk, pid)).get(hwnd, ""))
                    if match:
                        count = int(match[1].split()[3 if menu else 1])
                        if count and count not in transitions:
                            transitions[count] = round(1000 * (time.perf_counter() - started))
                if process is not None and process.poll() is None and observe_pair:
                    pointer_positions.update(lab.layers(desk, process.pid))
                    if len(traces) == 1:
                        match = TITLE.fullmatch(dict(lab.windows(desk, pid)).get(hwnd, ""))
                        if match:
                            count = int(match[1].split()[1])
                            if count and count not in transitions:
                                transitions[count] = round(1000 * (time.perf_counter() - started))
                time.sleep(.015)
            root.update()

        def verify(page, selections, mask):
            # A bit per expanded branch. No collapse, repeat expansion or decoy action is allowed.
            expected = (page, selections, mask, mask.bit_count(), 0, int(bool(mask & 4)), 0)
            got = state()
            check(got == expected, f"settings state {got}, expected {expected}")

        def enter():
            with patch.object(root, "focus_get", return_value=panel.entry):
                panel.enter(None)

        def navigate(text, status, *, mode="click", draft=None):
            nonlocal started
            focus.clear()
            panel.text.set(text)
            check(panel.navigation_action() == "Open page" and panel.open_button.winfo_manager()
                  and panel.open_button.cget("text") == "Open page", "missing tree action")
            start = len(run.events)
            started = time.perf_counter()
            traces.append([])
            if mode == "recorded":
                panel.offer_voice()
                panel.start_voice()
            elif draft is not None:
                panel.voice_draft(draft)
            elif mode == "voice":
                panel.voice_draft(Draft(text, "draft", 800, 20, True))
            elif mode == "enter":
                enter()
            else:
                panel.open_button.invoke()
            wait()
            durations.append(round((time.perf_counter() - started) * 1000))
            started = 0
            rows = [e["status"] for e in run.events[start:] if e["event"] == "tree_navigation"]
            check(rows == [status], f"expected {status}, received {rows}, state {state()}, "
                  f"{[(s,t) for s,t in traces[-1] if s not in ('pipe','read')]}, {panel.summary.cget('text')}")
            results.append(status)

        def relocate():
            lab.isolated(desk, name)
            (home/"move.flag").touch(exist_ok=False)
            until = time.monotonic()+4
            while not (home/"moved.flag").is_file():
                check(time.monotonic() < until, "fixture layout did not change")
                time.sleep(.03)

        def audio_routing():
            nonlocal pid, hwnd, state
            if "-dedicated-" in task:
                text = ("Find the output device setting in preferences" if "-control-" in task else
                        "Where is the input device?" if task.endswith("-input") else "Where is the output device?")
                miss = task.endswith("-miss")
                with patch.dict(config["safety"], max_batch=5 if miss else 2):
                    navigate(text, "opened")
                expected = (34,3,2,1,0,1,0) if miss else (6,1,1,0,0,0,0)
                check(state() == expected, "wrong device section or unnecessary detour")
                navigate(panel.work.tree_replay, "present")
                check(state() == expected, "repeated device selection")
                return
            if task == "sidebar-routing-topic-duplicate":
                navigate("Where is the buffer size?", "returned_ambiguous")
                check(state() == (1,4,2,2,0,1,0) and not panel.work.tree_replay and
                      not panel.work.page_categories, "ambiguous alias matched")
                return
            if voice_load or task in ("sidebar-routing-topic-ai", "sidebar-routing-topic-direct", "sidebar-routing-selector-ai", "sidebar-routing-selector-offline"):
                spoken_latency()
                replay = panel.work.tree_replay
                check("buffer size" in replay.lower(), "latency did not resolve to buffer size")
                check(state() == (34,2,1,1,0,1,0), "wrong page or changed value")
                check(calls.call_count == int(ai), "unexpected inference count")
                if ai:
                    panel.ai.set(False)
                    panel.change_ai()
                    wait()
                check(session.router is None and not session.models.failed.is_set(), "release failed")
                verify_rings(replay, 1)
                navigate("Where is the sample rate?", "present")
                if task == "sidebar-routing-selector-ai":
                    navigate("Where are my sample rate and buffer size?", "present")
                    verify_rings(panel.work.tree_replay, 2)
                    navigate("Read sample rate and buffer size in preferences", "unreadable")
                    check(not panel.work.tree_replay, "saved an unverified dropdown reading")
                check(state() == (34,2,1,1,0,1,0), "unnecessary move on the verified page")
                return
            text = "Where do I choose the audio output"
            if task.endswith(("-tree-toggle", "-tree-wrong", "-tree-values")):
                navigate("Find the playback offset setting in preferences",
                         "changed" if task.endswith("-values") else "unavailable")
                check(state() == (1,0,0,0,0,0,0) and not panel.work.tree_replay, "unsafe tree selection")
                return
            if task == "sidebar-routing-tree":
                navigate(text, "opened")
                check(state() == (34,2,1,1,0,1,0), "wrong tree topic")
                navigate(panel.work.tree_replay, "present")
                check(state() == (34,2,1,1,0,1,0), "topic replay changed tree")
                return
            if task.endswith(("-aliases-read", "-aliases-unreadable")):
                text = ("Open preferences and read sample rate and buffer size" if menu else
                        "Read sample rate and buffer size in preferences")
                panel.text.set(text)
                panel.preview()
                wait()
                check(not focus and state() == (1,0,0,0,0,0,0) and
                      panel.summary.cget("text") == "Read audio settings", "audio preview")
                panel.auto_toggle.invoke()
                if task.endswith("-unreadable"):
                    navigate(text, "unreadable", mode="enter")
                    check(not panel.work.tree_replay and not panel.work.page_categories, "unverified values cached")
                    return
                draft = None
                if menu:
                    with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        pcm = synthesize(speaker, text.lower(), "Zira")
                        draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="desktop-tabs")
                    check(draft.text == text and not draft.review_only, "read audio speech")
                navigate(text, "opened", mode="enter", draft=draft)
                for repeat in (False, True):
                    if repeat:
                        navigate(panel.work.tree_replay, "present")
                    check("256 samples at 48,000 Hz = 5.33 ms" in panel.detail.cget("text")
                          and state() == (34,2,1,1,0,1,0), "wrong audio reading or changed values")
                relocate()
                navigate(panel.work.tree_replay, "present")
                check("512 samples at 48,000 Hz = 10.67 ms" in panel.detail.cget("text") and
                      state() == (34,2,1,1,0,1,0), "stale audio values on replay")
                check("48000" not in str(run.events) and "5.33 ms" not in str(run.events), "logged audio values")
                if not menu:
                    verify_rings(panel.work.tree_replay, 2, interrupt=True)
                    check(not panel.work.tree_replay and "10.67 ms" not in panel.detail.cget("text"), "stale result")
                return
            if "control-pair" in task:
                text = ("Find both sample rate and buffer size settings in preferences" if "-aliases" in task
                        else "Find both playback offset and playback volume settings in preferences")
                draft = None
                if task.endswith("-stop"):
                    stop, moves = ApprovalStop(), []
                    def interrupt_pair(index, total, label):
                        moves.append(index)
                        if index == 2:
                            stop.set()
                    review = panel.work.navigate_tree(text, boundary=(70,origin), stop=stop, progress=interrupt_pair)
                    check(moves == [1,2] and review.outcome == "interrupted" and state() == (31,1,1,0,0,1,0)
                          and not panel.work.tree_replay and not panel.work.page_categories, "pair stop")
                    results.append(review.outcome)
                    return
                if natural_pair:
                    text = "Where are my sample rate and buffer size"
                if menu:
                    if not natural_pair:
                        text = "Open preferences and find both playback offset and playback volume settings"
                    with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        pcm = synthesize(speaker, text.lower(), "Zira")
                        draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="desktop-tabs")
                    check(draft.text == text and not draft.review_only, "pair speech recognition")
                    panel.voice_draft(draft)
                else:
                    panel.text.set(text)
                    panel.preview()
                wait()
                check(not focus and state() == (1,0,0,0,0,0,0), "pair preview moved")
                if natural_pair:
                    check("open app preferences" in panel.detail.cget("text"), "missing menu disclosure")
                panel.auto_toggle.invoke()
                if task.endswith(("-split", "-duplicate")):
                    navigate(text, "returned_missing" if task.endswith("-split") else "returned_ambiguous", mode="enter")
                    check(state() == (1,4,2,2,0,1,0) and not panel.work.tree_replay and
                          not panel.work.page_categories, "failed pair left an action or route")
                    return
                navigate(text, "opened", mode="enter", draft=draft)
                if task.endswith("-pair-partial"):
                    check(state() == (34,3,2,1,0,1,0), "accepted partial pair or missed verified fallback")
                    navigate(panel.work.tree_replay, "present")
                    check(state() == (34,3,2,1,0,1,0), "unexpected fallback replay selection")
                    return
                if task.endswith("-pair-direct"):
                    check(state() == (6,1,1,0,0,0,0), "detour or wrong playback page")
                    navigate(panel.work.tree_replay, "present")
                    check(state() == (6,1,1,0,0,0,0), "repeat selection on the playback page")
                    return
                if task.endswith("routing-control-pair"):
                    stop_metrics["pointer_positions"] = len(pointer_positions)
                check(not menu or target_window() != hwnd, "missed preferences")
                check(panel.summary.cget("text") == "Both settings found" and
                      state() == (34,2,1,1,0,1,0), "partial page accepted")
                if menu:
                    navigate(panel.work.tree_replay, "present")
                else:
                    verify_rings(panel.work.tree_replay, 2)
                    if "-aliases" in task:
                        navigate("Find the buffer size setting in preferences", "present")
                        navigate("Find the sample rate setting in preferences", "present")
                        navigate(text, "present")
                    from skyfall.tree_navigation import _hint_key
                    from skyfall.tree_goals import request
                    remaining_hints = dict(panel.work.page_categories)
                    key = _hint_key(request(panel.work.tree_replay))
                    check(key in remaining_hints, "missing verified route")
                    remaining_hints.pop(key)
                    verify_rings(panel.work.tree_replay, 2, interrupt=True)
                    check(not panel.work.tree_replay and panel.work.page_categories == remaining_hints,
                          "interruption must only discard the interrupted route")
                check(state() == (34,2,1,1,0,1,0), "pair replay moved")
                return
            if "control-neutral" in task:
                target = "Lookahead and Threshold" if "-duo" in task else "Lookahead"
                question = "Where are " if "-duo" in task else "Where is "
                text = "Open preferences and find " + target if menu else question + target + " in preferences?"
                if "-duo-follow" in task:
                    navigate("Where is Lookahead in preferences?", "opened")
                    single = dict(panel.work.page_categories)
                    check(len(single) == 1 and (7,1) in single.values(), "missing first route")
                    navigate("Find the Appearance page in settings", "opened")
                    check(state() == (6,5,4,1,0,1,0), "wrong detour")
                    with patch.dict(config["safety"], max_batch=2):
                        if task.endswith("-split"):
                            navigate(text, "returned_limit")
                            check(state() == (6,7,6,1,0,1,0) and panel.work.page_categories == single
                                  and not panel.work.tree_replay, "single mistaken for pair "+str(state()))
                        else:
                            navigate(text, "opened")
                            check(state() == (34,6,5,1,0,1,0) and len(panel.work.page_categories) == 2
                                  and panel.summary.cget("text") == "Both settings found", "uncached pair")
                    return
                if task.endswith(("-duo-split", "-duo-duplicate")):
                    duplicate = task.endswith("-duplicate")
                    navigate(text, "returned_ambiguous" if duplicate else "returned_missing")
                    check(state() == (1,6 if duplicate else 7,4,2 if duplicate else 3,0,1,0)
                          and not panel.work.page_categories and not panel.work.tree_replay,
                          "partial or ambiguous pair "+str(state()))
                    return
                if task.endswith("-budget"):
                    with patch.dict(config["safety"], max_batch=5):
                        navigate(text, "returned_limit")
                    check(state() == (1,4,4,0,0,1,0) and not panel.work.page_categories, "budget rollback")
                    return
                if task.endswith("-missing"):
                    navigate("Find the oversampling setting in preferences", "returned_missing")
                    check(state() == (1,7,4,3,0,1,0) and not panel.work.page_categories, "missing rollback")
                    return
                if not menu and task.endswith("-duo"):
                    panel.text.set(text)
                    panel.preview()
                    idle = panel.work.tree_standby
                    check(idle and idle.ready.wait(6) and idle.slot and state() == (1,0,0,0,0,0,0),
                          "pair preview touched the target or did not prepare")
                navigate(text, "opened")
                if not menu and task.endswith("-duo"):
                    check(not traces[-1], "unexpected cold pair launch")
                check(state() == (34,4,3,1,0,1,0), "wrong lookahead route "+str(state()))
                check((7,1) in panel.work.page_categories.values(), "uncached lookahead")
                if "-duo" in task:
                    check(panel.summary.cget("text") == "Both settings found", "missed second control")
                navigate(panel.work.tree_replay, "present")
                check(state() == (34,4,3,1,0,1,0), "repeat moved")
                if not menu:
                    navigate("Find the Appearance page in settings", "opened")
                    check(state() == (6,5,4,1,0,1,0), "wrong detour")
                    # Only the cached outer rank can skip General and Display
                    # with just one visit and the reserved return available.
                    with patch.dict(config["safety"], max_batch=2):
                        navigate(text, "opened")
                    check(state() == (34,6,5,1,0,1,0), "cached category not verified")
                    if task.endswith("-duo"):
                        navigate("Find the Appearance page in settings", "opened")
                        pair = dict(panel.work.page_categories)
                        panel.text.set("Where is Threshold in preferences?")
                        panel.preview()
                        idle = panel.work.tree_standby
                        check(idle and idle.ready.wait(6) and idle.slot, "no passive search helper")
                        prepared = idle.slot[1][0]
                        with patch.dict(config["safety"], max_batch=2):
                            navigate("Where is Threshold in preferences?", "opened")
                        check(prepared.poll() == 0 and idle.slot is None and not traces[-1],
                              "prepared channel not consumed")
                        check(state() == (34,8,7,1,0,1,0) and len(panel.work.page_categories) == 2
                              and pair.items() <= panel.work.page_categories.items(),
                              "pair hint did not guide independent search "+str(state()))
                return
            if "routing-control" in task and not task.endswith("-replay"):
                text = "Find the playback offset setting in preferences"
                if task.endswith("-loading-stuck"):
                    navigate(text, "uncertain")
                    check(state() == (34,2,1,1,0,1,0) and not panel.work.tree_replay and
                          not panel.work.page_categories, "accepted unfinished content or retried")
                    return
                if "-selector" in task and task.endswith(("-editable", "-conflict", "-crowded")):
                    navigate(text, "returned_missing")
                    check(state() == (1,4,2,2,0,1,0) and not panel.work.tree_replay and
                          not panel.work.page_categories, "unsafe selector or failed restoration")
                    return
                if "-caption" in task:
                    text = "Where can I adjust the playback offset setting?"
                    if task.endswith(("-crowded", "-extra")):
                        navigate(text, "returned_missing")
                        check(state() == (1,4,2,2,0,1,0) and not panel.work.tree_replay, "invalid caption accepted")
                        return
                if task.endswith(("-duplicate", "-missing")):
                    if task.endswith("-missing"):
                        navigate("Find the playback delay setting in preferences", "returned_missing")
                    else:
                        navigate(text, "returned_ambiguous")
                    check(state() == (1,4,2,2,0,1,0) and not panel.work.tree_replay, "failed restoration")
                    return
                if menu:
                    words = "open preferences and find the playback offset setting"
                    with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        pcm = synthesize(speaker, words, "Zira")
                        draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="desktop-tabs")
                    check(draft.text and draft.text.lower() == words, "wrong setting speech")
                    panel.voice_draft(draft)
                    check(not panel.busy and not focus and not calls.called, "preview moved")
                    panel.auto_toggle.invoke()
                    navigate(draft.text, "opened", draft=draft)
                    check(target_window() != hwnd, "missed dialog")
                else:
                    navigate(text, "opened")
                check(state() == (34,2,1,1,0,1,0), "wrong exact control")
                check(panel.summary.cget("text") == "Setting found", "control confirmation")
                navigate(panel.work.tree_replay, "present")
                check(state() == (34,2,1,1,0,1,0), "replayed control changed")
                return
            if task in ("sidebar-routing-replay", "sidebar-routing-control-replay",
                        "sidebar-routing-control-aliases-replay"):
                aliases = "-aliases" in task
                key = "audio output"
                outer = 4
                if "control" in task:
                    from skyfall.tree_goals import request
                    text = "Find the buffer size setting in preferences" if aliases else (
                        "Find the playback offset setting in preferences")
                    key, outer = tree_navigation._hint_key(request(text)), 1
                navigate(text, "opened")
                check(state() == (35,3,1,2,0,1,0), "did not find output in Devices")
                replay = panel.work.tree_replay
                check(panel.work.page_categories.get(key) == (outer,3), "missing tab priority")
                if aliases:
                    check(panel.category_button.winfo_ismapped() and panel.category_review
                          and not panel.category_review[-1], "no page order offer")
                    panel.category_button.invoke()
                    wait()
                    check(panel.category_review and panel.category_review[-1], "order not saved")
                    panel.attach(None)
                    wait()
                    prior = pid
                    pid, hwnd, state = restart_fixture()
                    check(pid != prior and state() == (1,0,0,0,0,0,0), "fixture did not restart")
                    panel.attach(pid, hwnd)
                    wait()
                    check(not panel.work.page_categories and not panel.work.tree_replay
                          and not panel.auto_open.get(), "restored stale controls or authority")
                navigate("Where is the input device?", "opened")
                before = state()
                check(before == ((32,2,1,1,0,1,0) if aliases else (32,4,1,3,0,1,0)), "wrong input destination")
                if aliases:
                    replay = "Find the buffer length setting in preferences"
                # Playback comes first without a hint. Only enough budget for
                # one exploratory tab and a return means Devices must win.
                with patch.dict(config["safety"], max_batch=2):
                    navigate(replay, "opened")
                check(state() == (35,before[1]+1,1,before[3]+1,0,1,0), "tab priority not used")
                navigate("Where is the input device?", "opened")
                relocate()
                navigate(replay, "opened")
                check(state() == (34,before[1]+4,1,before[3]+4,0,1,0) and panel.work.page_categories.get(key) == (outer,1),
                      "stale tab priority trusted")
                if aliases:
                    check(panel.category_review and panel.category_review[-1], "saved order changed silently")
                    panel.category_button.invoke()
                    wait()
                    check(panel.category_review and not panel.category_review[-1], "order not archived")
                return
            if task == "menu-uia-sidebar-routing":
                from benchmarks.vosk_lab import cached
                from skyfall import speech_pack
                base = home / "data"
                base.mkdir()
                with patch.object(speech_pack, "_download", cached):
                    speech_pack.install(base, Event(), lambda _: None)
                with compiled_helper(run, "SpeechSample") as speaker:
                    pcm = synthesize(speaker, text.lower(), "Zira")
                draft = transcribe(None, lambda: nullcontext(chunks(pcm, True)), False, dict(DEFAULTS, vosk=True),
                                   Event(), ask=True, browser="desktop-tabs", pack_base=base, run=run)
                check(draft.text == text and not draft.review_only, "unexpected output device speech draft")
                panel.voice_draft(draft)
                check(not panel.busy and not focus and not calls.called, "preview moved")
                verify(1, 0, 0)
                panel.auto_toggle.invoke()
                from skyfall import menu_preferences
                with (patch.object(tree_navigation, "helper_process", wraps=tree_navigation.helper_process) as launch,
                      patch.object(menu_preferences, "helper_process", wraps=menu_preferences.helper_process) as separate):
                    navigate(text, "opened", draft=draft)
                    check(launch.call_count == 1 and launch.call_args.args[-1] == "settings"
                          and not separate.called, "expected one helper for menu and dialog")
                check(target_window() != hwnd and state() == (34,2,1,1,0,1,0), "wrong playback selector")
                replay = panel.work.tree_replay
                navigate(replay, "present")
                check(state() == (34,2,1,1,0,1,0), "output replay moved")
                with patch.dict(config["safety"], max_batch=2):
                    navigate("Where do I choose the audio input?", "opened", mode="enter")
                    check(state() == (32,3,1,2,0,1,0), "wrong recording selector")
                    navigate(replay, "opened")
                    check(state() == (34,4,1,3,0,1,0), "output replay did not return")
                return
            if task.endswith(("-stop", "-stale")):
                stop, moves = ApprovalStop(), []

                def interrupt(index, total, label):
                    moves.append(index)
                    if index == 2:
                        if task.endswith("-stop"):
                            stop.set()
                        else:
                            relocate()

                review = panel.work.navigate_tree(text, boundary=(70,origin), stop=stop, progress=interrupt)
                expected = "interrupted" if task.endswith("-stop") else "changed"
                check(moves == [1,2] and review.outcome == expected and state() == (31,1,1,0,0,1,0),
                      f"unexpected inner movement {moves} {review.outcome} {state()}")
                results.append(review.outcome)
            elif task.endswith("-budget"):
                with patch.dict(config["safety"], max_batch=3):
                    navigate(text, "returned_limit")
                check(state() == (1,2,2,0,0,1,0), "used reserved moves")
            else:
                with patch.dict(config["safety"], max_batch=4):
                    navigate(text, "returned_ambiguous" if task.endswith("-duplicate") else "returned_missing")
                check(state() == (1,4,2,2,0,1,0), "missing two-level restoration")
            check(not panel.work.tree_replay and not panel.work.page_categories, "failed route saved")

        def spoken_navigation():
            # Exercise the whole panel handoff with paced synthesized speech.
            # No prior typed request, preview, microphone or forced readiness.
            nonlocal started
            text = "Which menu has Dark Mode" if menu else "Where can I make the text bigger"
            cold = task.endswith("-cold-spoken")
            traces.append([])
            check(panel.work.tree_standby is None and not panel.ai.get(), "unexpected preparation")
            with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                pcm = synthesize(speaker, text.lower(), "Zira")

                def recorded(*args, update, stop, browser, **kwargs):
                    nonlocal started
                    check(browser == "desktop-tabs", "unexpected speech scope")
                    @contextmanager
                    def stream():
                        update("listening")
                        yield chunks(pcm, True)
                        update("processing")
                    draft = transcribe(engine, stream, False, DEFAULTS, stop, ask=True, browser=browser)
                    check(draft.text == text and not draft.review_only, "wrong command")
                    idle = panel.work.tree_standby
                    check(not focus and state() == (1,0,0,0,0,0,0), "acted before speech end")
                    if cold:
                        check(idle is None and observer is None, "unexpected preparation")
                    else:
                        check(idle and idle.slot and idle.slot[1][0] is observer, "helper not ready by speech end")
                        check(observer.poll() is None and not lab.layers(desk, observer.pid), "early pointer")
                    started = time.perf_counter()
                    return draft

                panel.auto_toggle.invoke()
                disable = patch.object(panel, "prepare_voice_navigation", return_value=None) if cold else nullcontext()
                with (patch("skyfall.panel.listen", recorded), disable,
                      patch("skyfall.tree_standby.helper_process", timed_helper),
                      patch("skyfall.menu_path.helper_process", timed_helper)):
                    panel.offer_voice()
                    panel.start_voice()
                    wait()
                rows = [r["status"] for r in run.events if r["event"] == "tree_navigation"]
                check(rows == ["located" if menu else "opened"] and traces[-1][-1][0] == "closed"
                      and sum(stage == "launch" for stage, _ in traces[-1]) == int(cold),
                      f"speech handoff failed {rows}, {panel.summary.cget('text')}")
                durations.append(round(1000 * (time.perf_counter() - started)))
                check("pointer_ms" in stop_metrics and focus == [hwnd], "prepared helper never drew the cursor")
                check(state() == ((1,0,7,3,0,0,0) if menu else (22,2,1,1,0,0,0)), "incorrect speech target")
                results.extend(rows)
                started = 0

        def spoken_latency():
            words = ("where can i adjust buffering for audio recordings" if ai else
                     "where can i reduce latency for audio recordings" if task == "sidebar-routing-selector-offline" else
                     "where can i reduce audio latency")
            with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                pcm = synthesize(speaker, words, "Zira")
                if voice_load:
                    panel.ai.set(True)
                    panel.change_ai()
                    panel.auto_toggle.invoke()

                    def recorded(*args, update, stop, browser, **kwargs):
                        check(browser == "desktop-tabs", "unexpected voice scope")
                        @contextmanager
                        def stream():
                            update("listening")
                            yield chunks(pcm, True)
                            check(session.models.preparation is not None and not calls.called and not focus,
                                  "no preparation overlap or early dispatch")
                            update("processing")
                        draft = transcribe(engine, stream, False, DEFAULTS, stop, ask=True, browser=browser)
                        check(draft.text and draft.text.lower() == words, "latency speech mismatch")
                        stop_metrics["draft_ms"] = round(1000 * (time.perf_counter() - started))
                        return draft

                    with patch("skyfall.panel.listen", recorded), patch.object(
                            session, "prepare_model", wraps=session.prepare_model) as prepare:
                        navigate(words, "opened", mode="recorded")
                        prepare.assert_called_once_with(allow_wait=True)
                    check(sum("selected_model" in row and bool(row["selected_model"])
                              for row in run.events) == 1, "expected one admission")
                    return
                voice = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="desktop-tabs")
            check(voice.text and voice.text.lower() == words, "latency speech mismatch")
            panel.auto_toggle.invoke()
            if not ai:
                check(not panel.ai.get(), "unexpected AI permission")
                navigate(voice.text, "opened", draft=voice)
                return
            panel.voice_draft(voice)
            check(not panel.busy and not focus and not calls.called and not panel.automatic_action(), "AI off")
            panel.ai.set(True)
            panel.change_ai()
            badge = session.task_badge
            check(badge and badge.prepared, "no progress renderer")
            send = badge.ink._send

            def timed_status(command):
                # The inactive desktop supplies a simulated input boundary. Measure
                # delivery separately from native acceptance, without saving handles.
                if " thinking " in command:
                    stop_metrics["thinking_sent_ms"] = round(1000 * (time.perf_counter() - started))
                    accepted = send(command)
                    stop_metrics["thinking_accepted"] = accepted
                    return accepted
                return send(command)

            with patch.object(badge.ink, "_send", timed_status):
                navigate(voice.text, "opened", draft=voice)
            check("thinking_accepted" in stop_metrics and
                  stop_metrics["thinking_sent_ms"] < traces[0][0][1], "late or missing AI feedback")

        def sheet_intent():
            spoken_latency()
            check(state() == (32, 2, 1, 1, 0, 1, 0) and calls.call_count == 1, "incorrect audio page")
            panel.ai.set(False)
            panel.change_ai()
            wait()
            check(session.router is None and not session.models.failed.is_set(), "release failed")
            relocate()
            panel.replay.invoke()
            check(panel.text.get() == panel.work.tree_replay and not panel.busy, "missing structured replay")
            navigate(panel.text.get(), "opened")
            check(state() == (6, 3, 2, 1, 0, 1, 0) and calls.call_count == 1, "moved control not found")

        def sheets():
            buffer = "Where can I adjust the buffer size?"
            devices = "Where can I change the audio device?"
            if task == "documents":
                navigate(buffer, "unavailable")
                navigate("Find the Fonts page in settings", "unavailable")
                verify(1, 0, 0)
                return
            panel.text.set(buffer)
            panel.preview()
            enter()
            check(not focus and not panel.busy, "unexpected focus")
            verify(1, 0, 0)
            with patch.dict(config["safety"], max_batch=1):
                navigate(buffer, "limit")
            verify(1, 0, 0)
            navigate("Where can I change the colors?", "returned_ambiguous")
            check(state() == (1, 2, 2, 0, 0, 0, 0), "duplicate aliases were selected")
            midi = "Where can I change the midi settings?"
            with patch.dict(config["safety"], max_batch=2):
                navigate(midi, "returned_limit")
            check(state() == (1, 4, 4, 0, 0, 1, 0), "did not reserve the return trip")
            navigate(midi, "returned_missing")
            check(state() == (1, 7, 7, 0, 0, 1, 0) and not panel.work.tree_replay, "missed return")
            focus.clear()
            stop, steps = ApprovalStop(), []

            def interrupt(index, total, label):
                steps.append(label)
                if index == 2:
                    stop.set()

            result = panel.work.navigate_tree(buffer, boundary=(70, origin), stop=stop, progress=interrupt)
            check(result.outcome == "interrupted" and steps == ["Checking settings category", "Selecting page"]
                  and state() == (31, 8, 8, 0, 0, 1, 0), "late action after interruption")
            results.append(result.outcome)
            navigate("Find the General page in settings", "opened")
            navigate(buffer, "opened")
            check(state() == (32, 11, 10, 1, 0, 1, 0), "wrong nested page")
            panel.auto_toggle.invoke()
            with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                pcm = synthesize(speaker, devices[:-1].lower(), "Zira")
                voice = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="desktop-tabs")
            check(voice.text and voice.text.lower() == devices[:-1].lower(), "device speech mismatch")
            navigate(voice.text, "opened", draft=voice)
            navigate(devices, "present", mode="enter")
            check(state() == (31, 12, 10, 2, 0, 1, 0), "unexpected repeated selection")
            navigate("Where do I change the sample rate?", "opened", mode="enter")
            check(state() == (6, 13, 11, 2, 0, 1, 0), "wrong slider page")
            panel.replay.invoke()
            check(panel.text.get() == panel.work.tree_replay and not panel.busy, "replay failed")
            navigate(panel.text.get(), "present")
            navigate("Find the Sample Rate page in settings", "returned_missing")
            check(state() == (6, 15, 13, 2, 0, 1, 0), "literal page matched control")
            navigate(devices, "opened")
            check(state() == (31, 16, 14, 2, 0, 1, 0), "ignored already selected child page")
            focus.clear()
            result = panel.work.navigate_tree(buffer, boundary=(70, origin), stop=ApprovalStop(),
                                              progress=lambda *_: relocate())
            check(result.outcome == "changed" and state() == (31, 16, 14, 2, 0, 1, 0)
                  and not panel.work.tree_replay, "selected renamed tab")
            results.append(result.outcome)

        def ring():
            navigate("Find the Hardware page in settings", "opened")
            check(state() == (6, 1, 1, 0, 0, 0, 0), "hardware not selected")
            verify_rings("Where is the sample rate in settings?", 1)

        def verify_rings(text, count, *, interrupt=False):
            # Start with the destination selected, so navigation pointers
            # cannot be mistaken for a control ring.
            before = state()
            helper = []
            concurrent = set()

            @contextmanager
            def record(*args, **kwargs):
                with timed_helper(*args, **kwargs) as (process, receive):
                    helper.append(process.pid)
                    yield process, receive

            def sample():
                lab.isolated(desk, name)
                if helper:
                    positions = lab.layers(desk, helper[0])
                    concurrent.add(len(set(positions)))
                    layers.update(positions)
                    if interrupt and count in concurrent:
                        return 71, focus[-1] if focus else origin
                return 70, focus[-1] if focus else origin

            with (patch.object(tree_navigation, "helper_process", record),
                  patch("skyfall.interruption.input_reader", return_value=sample)):
                navigate(text, "interrupted" if interrupt else "present")
            check(count in concurrent, "expected simultaneous rings "+str(concurrent))
            check(len(helper) == 1 and len(layers) == count and not lab.layers(desk, helper[0]) and state() == before,
                  "missing or stale passive layer " + str((len(helper), len(layers), state())))

        def known_path():
            panel.text.set(COLORS)
            panel.preview()
            enter()
            panel.voice_draft(Draft(COLORS, "draft", 800, 20, True))
            check(not panel.busy and not panel.automatic_action() and not focus, "implicit navigation")
            verify(1, 0, 0)
            navigate(COLORS, "opened")
            verify(3, 2, 1)
            panel.auto_toggle.invoke()
            check(panel.auto_open.get() and panel.automatic_action(), "automatic navigation unavailable")
            navigate(COLORS, "present", mode="voice")
            verify(3, 2, 1)
            navigate(UNITS, "opened", mode="enter")
            verify(6, 5, 7)
            navigate(CHANNELS, "ambiguous")
            verify(7, 6, 15)
            with patch.dict(config["safety"], max_batch=1):
                navigate(QUALITY, "limit")
            verify(10, 7, 31)
            navigate(MISSING, "missing")
            verify(10, 7, 31)

            focus.clear()
            stop, progress = ApprovalStop(), []

            def interrupt(index, total, label):
                progress.append((index, total))
                if index == 2:
                    stop.set()

            result = panel.work.navigate_tree(FONTS, boundary=(70, origin), stop=stop, progress=interrupt)
            check(result.outcome == "interrupted" and progress == [(1, 2), (2, 2)], "late cancellation")
            results.append(result.outcome)
            verify(12, 8, 63)

        def discovery():
            # The bit order follows TreeFixture.branches. WPF selects each
            # newly expanded category before the final page is selected.
            display, preferences, nested, audio, tools = (1, 2, 4, 8, 32)
            words = "find the units page in settings"
            with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                pcm = synthesize(speaker, words, "Zira")
                voice = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="desktop-tabs")
            check(voice.text and voice.text.lower() == words, "units speech mismatch")
            panel.voice_draft(voice)
            check(not panel.busy and not panel.automatic_action() and not focus
                  and "Units" in panel.detail.cget("text"), "speech skipped review")
            verify(1, 0, 0)
            panel.auto_toggle.invoke()
            check(panel.automatic_action(), "speech permission unavailable")
            navigate(voice.text, "opened", draft=voice)
            mask = state()[2]
            check(mask == preferences | nested, "expanded another branch while Display was loading")
            verify(6, mask.bit_count() + 1, mask)
            previous = state()
            navigate("Find the Units page in settings", "present", mode="enter")
            check(state() == previous, "repeat changed tree")

            # Make both Colors leaves visible even if discovery prioritized
            # Preferences over the root Display branch.
            if not mask & display:
                navigate(COLORS, "opened")
                mask |= display
                verify(3, previous[1] + 2, mask)
                navigate(voice.text, "opened")
                verify(6, previous[1] + 3, mask)
            previous = state()
            navigate("Find the Colors page in settings", "ambiguous")
            check(state() == previous, "duplicate Colors changed the selection")
            navigate("Find the Channels page in settings", "opened")
            verify(8, previous[1] + 2, mask | audio)
            previous = state()
            navigate("Find the Missing page in settings", "missing")
            check(state() == previous, "unknown page touched a branch or decoy")

            focus.clear()
            stop, steps = ApprovalStop(), []
            fonts = "Find the Fonts page in settings"

            def interrupt(index, total, label):
                steps.append(label)
                if label == "Selecting page":
                    stop.set()

            result = panel.work.navigate_tree(fonts, boundary=(70, origin), stop=stop, progress=interrupt)
            check(result.outcome == "interrupted" and steps == ["Expanding category", "Selecting page"],
                  "discovery ignored cancellation")
            results.append(result.outcome)
            verify(12, previous[1] + 1, mask | audio | tools)
            navigate(fonts, "opened")
            verify(13, previous[1] + 2, mask | audio | tools)

        def inferred_page():
            words = "where do i switch from inches to millimeters"
            with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                pcm = synthesize(speaker, words, "Zira")
                voice = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="desktop-tabs")
            check(voice.text and voice.text.lower() == words, "spoken intent mismatch")
            panel.text.set(voice.text)
            panel.auto_toggle.invoke()
            panel.voice_draft(voice)
            check(not panel.automatic_action() and not calls.called and not panel.busy and not focus
                  and panel.open_button.cget("state") == "disabled", "unapproved inference")
            panel.ai.set(True)
            panel.change_ai()
            check(panel.automatic_action() and not calls.called, "AI permission")
            navigate(voice.text, "opened", draft=voice)
            mask = state()[2]
            check(mask == 6 and calls.call_count == 1, "unrelated expansion or model retry")
            verify(6, mask.bit_count() + 1, mask)
            previous = state()
            panel.ai.set(False)
            panel.change_ai()
            wait()
            check(session.router is None and not session.models.failed.is_set(), "release failed")
            panel.replay.invoke()
            check(panel.work.tree_replay and panel.text.get() == panel.work.tree_replay
                  and not panel.busy and panel.text.get() != words, "missing deterministic replay")
            navigate(panel.text.get(), "present")
            check(state() == previous and calls.call_count == 1, "replay requested inference or repeated a move")
            lab.isolated(desk, name)
            with (home/"relocate.flag").open("xb"):
                pass
            deadline = time.monotonic() + 4
            while state()[0] != 1:
                check(time.monotonic() < deadline, "fixture did not relocate Units")
                time.sleep(.04)
            panel.replay.invoke()
            navigate(panel.text.get(), "opened")
            verify(16, previous[1] + 3, mask | 1)
            check(calls.call_count == 1, "layout change reran inference")

        def menu_edit():
            from skyfall import menu_path as paths
            events = home / "mark-events.txt"

            def observed():
                return events.read_text() if events.exists() else ""

            def await_event(test):
                deadline = time.monotonic() + 3
                while not test():
                    lab.isolated(desk, name)
                    check(time.monotonic() < deadline, "missing test event")
                    root.update()
                    time.sleep(.01)

            def status():
                return [r["status"] for r in run.events if r["event"] == "menu_appearance"]

            def speak(words):
                with compiled_helper(run, "SpeechSample") as synth, compiled_helper(run, "SpeechBridge") as engine:
                    audio = synthesize(synth, words.lower(), "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="desktop-tabs", panel_names=panel.work.panel_names)
                    check(draft.text == words and not draft.review_only, "menu speech mismatch")
                panel.voice_draft(draft)

            if "-edit-panel" in task:
                spoken_panel = task.endswith("-voice")
                if task.endswith("-custom-voice"):
                    from benchmarks.vosk_lab import cached
                    from skyfall import speech_pack
                    base = home / "speech-data"
                    base.mkdir()
                    with patch.object(speech_pack, "_download", cached):
                        speech_pack.install(base, Event(), lambda _: None)
                    with compiled_helper(run, "SpeechSample") as synth:
                        audio = synthesize(synth, "open the spectrum analyzer panel", "Zira")
                        draft = transcribe(None, lambda: nullcontext(chunks(audio, False)), False,
                                           dict(DEFAULTS, vosk=True), Event(), ask=True, browser="desktop-tabs",
                                           pack_base=base)
                    check(draft.review_only and draft.text == "Open the Spectrum Analyzer panel",
                          f"first draft {draft.outcome} {draft.text}")
                    panel.auto_toggle.invoke()
                    panel.panel_toggle.invoke()
                    panel.voice_draft(draft)
                    check(not panel.busy and not observed() and not panel.work.panel_names, "early panel grant")
                    panel.open_button.invoke()
                    wait()
                    check(observed() == "1" and panel.work.panel_names == ("spectrum analyzer",), "panel learning")
                    # Run the second request through the panel's normal
                    # voice button so the grammar must come from its session.
                    from skyfall import voice as speech
                    with compiled_helper(run, "SpeechSample") as synth:
                        audio = synthesize(synth, "hide the spectrum analyzer panel", "Zira")
                    panel.offer_voice()
                    check("Spectrum Analyzer" in panel.voice_detail.cget("text"), "missing learned example")
                    with patch.object(speech, "microphone", return_value=nullcontext(chunks(audio, False))):
                        panel.voice_start.invoke()
                        wait()
                    check(status() == ["preview", "changed"] * 2 and observed() == "10"
                          and (home/"panel.txt").read_text() == "10" and not state()[-1] and not calls.called,
                          f"spoken panel hide {status()} {panel.summary.cget('text')}")
                    check("spectrum" not in str(run.events).lower(), "panel name leaked")
                    results.extend(status())
                    return
                panel.text.set("Open the Spectrum Analyzer panel" if "-custom-" in task else "Open the Layers panel")
                panel.preview()
                check(panel.open_button.cget("text") == "Open panel" and not observed(), "panel preview")
                if spoken_panel:
                    panel.auto_toggle.invoke()
                    check(panel.panel_toggle.winfo_manager() and not panel.auto_panels.get(), "panel opt-in")
                    panel.panel_toggle.invoke()
                for expected in (["preview", "changed"], ["preview", "changed", "present"]):
                    if spoken_panel and len(expected) == 2:
                        speak("Open the Layers panel")
                    elif spoken_panel:
                        panel.entry.focus_force()
                        root.update()
                        panel.enter(None)
                    else:
                        panel.open_button.invoke()
                    wait()
                    if task.endswith(("-duplicate", "-custom-outside")):
                        check(status() == ["unavailable"] and not observed() and not panel.work.menu_receipt
                              and not (home/"panel.txt").exists(), "ambiguous panels")
                        results.extend(status())
                        return
                    check(status() == expected and observed() == "1" and (home/"panel.txt").read_text() == "1",
                          f"panel visibility {status()} {panel.summary.cget('text')}")
                if spoken_panel:
                    panel.auto_toggle.invoke()
                    check(not panel.auto_panels.get() and not panel.panel_toggle.winfo_manager(), "panel opt-out")
                panel.undo.invoke()
                panel.open_button.invoke()
                wait()
                check(status()[-1] == "undone" and observed() == "10" and (home/"panel.txt").read_text() == "10"
                      and not calls.called and not state()[-1], "panel restore")
                results.extend(status())
                return
            wrap = task.endswith("-wrap")
            follow = "-follow-" in task
            natural = "-natural-" in task
            option = "Soft Wrap" if menu_purpose else "Word Wrap" if wrap else "Dark Mode"
            value = "on" if wrap else "off"
            explicit = f"Turn {value} {option} in the menu"
            command = f"Turn it {value}" if follow else explicit
            if natural:
                command = "Wrap long lines" if wrap else "Hide Line Numbers in this window"
                option = "Soft Wrap" if wrap else "Show Line Numbers"
                if task.endswith("-renamed-wrap"):
                    option = "Wrap Lines"
                if task.endswith("-sidebar"):
                    command, option = "Hide Sidebar in this window", "Show Side Bar"
            changed = "1" if wrap else "0"
            if follow:
                if menu_purpose:
                    panel.ai.set(True)
                    panel.change_ai()
                request = ("Is the menu option to wrap long lines checked" if menu_purpose else
                           f"Which menu has {option}" if task.endswith("-unknown") else f"Is {option} on")
                if task.endswith("-voice"):
                    panel.auto_toggle.invoke()
                    speak(request)
                else:
                    panel.text.set(request)
                    panel.open_button.invoke()
                wait()
                prior = paths.follow_option(panel.work)
                check(prior and prior.item == option.lower() and not panel.work.menu_offer and not observed()
                      and "Turn it on" in panel.detail.cget("text"), f"missing reference {panel.summary.cget('text')}")
                check(calls.call_count == int(menu_purpose), "unexpected inference")
                if menu_purpose:
                    panel.ai.set(False)
                    panel.change_ai()
                    wait()
                    check(session.router is None and not session.models.failed.is_set(), "menu inference not released")
                focus.clear()
                if task.endswith("-replace"):
                    (home/"swap.flag").touch()
                    await_event(lambda: (home/"swapped.flag").exists())
                else:
                    (home/"dismiss-path.flag").touch()
                    await_event(lambda: state()[2] == 0)
            panel.text.set(command)
            panel.preview()
            check(panel.navigation_action() == "Review menu" and panel.open_button.cget("text") == "Find setting"
                  and not focus and not observed(), "preview changed a menu")
            if not panel.auto_open.get():
                panel.auto_toggle.invoke()
            if task.endswith("-voice"):
                speak(command)
            else:
                panel.open_destination(automatic=True)
            wait()
            check(not observed() and not state()[-1], "discovery changed a menu")
            if follow:
                check(calls.call_count == int(menu_purpose), "follow-up used inference")
                if task.endswith("-replace"):
                    check(status() == ["unavailable"] and not panel.reviewed_menu and not panel.work.menu_offer
                          and not panel.work.last_menu and panel.summary.cget("text") == "Menu changed",
                          "offered a change to a different row")
                    results.extend(status())
                    return
                check(panel.reviewed_menu and panel.reviewed_menu.requested == paths.Edit(None, wrap)
                      and panel.reviewed_menu.trail.reference == prior.reference
                      and panel.summary.cget("text") == f"Turn {option} {value}?", "unbound review")
            if task.endswith(("-plain", "-duplicate")):
                check(not panel.work.menu_offer and not panel.reviewed_menu and status() == ["unavailable"],
                      f"unsafe offer {status()}")
                results.extend(status())
                return
            snap = panel.reviewed_menu
            if natural:
                check(snap and snap.trail.item == option.lower() and option in panel.detail.cget("text")
                      and not calls.called, f"incorrect option {panel.summary.cget('text')}")
            check(snap and snap.before == (not wrap) and status() == ["preview"] and not panel.automatic_action()
                  and panel.open_button.cget("text") == "Apply change", f"missing review {status()} {panel.summary.cget('text')}")
            panel.open_destination(automatic=True)
            check(not panel.busy and not observed() and panel.reviewed_menu is snap, "automatic approval")
            if "-unknown" in task:
                check(all(paths._TAG.fullmatch(s) for s in snap.trail.labels), "unexpected disclosure")
            focus.clear()
            if task.endswith("-replace"):
                (home/"swap.flag").touch()
                await_event(lambda: (home/"swapped.flag").exists())
            elif task.endswith("-drift"):
                (home/"flip-check.flag").touch()
                await_event(lambda: (home/"flipped.flag").exists())
            elif not follow:
                (home/"dismiss-path.flag").touch()
                await_event(lambda: state()[2] == 0)
            if task.endswith(("-stop", "-dismiss-cancel")):
                recheck = task.endswith("-dismiss-cancel")
                launch = paths.helper_process
                @contextmanager
                def interrupt(*args, **kwargs):
                    with launch(*args, **kwargs) as (child, receive):
                        def intercept(**opts):
                            reply = receive(**opts)
                            if reply and (reply == "recheck 1" if recheck else reply.startswith("ready ")):
                                panel.stop.set()
                            return reply
                        yield child, intercept
                with patch.object(paths, "helper_process", interrupt):
                    panel.open_button.invoke()
                    wait()
                check(panel.stop.is_set() and not panel.work.menu_receipt, "missed stop")
                if recheck:
                    check(status()[-1] == "uncertain" and observed() == changed and state()[2] == 0, "reopened after stop")
                else:
                    check(not observed(), "change after stop")
                results.append("cancelled")
                return
            if task.endswith("-late"):
                def after_toggle():
                    if observed() == "0":
                        panel.cancel()
                    elif panel.busy:
                        root.after(10, after_toggle)
                root.after(10, after_toggle)
            if task.endswith("-dismiss-limit"):
                with patch.dict(config["safety"], max_batch=6):
                    panel.open_button.invoke()
                    wait()
            else:
                panel.open_button.invoke()
                wait()
            if task.endswith(("-dismiss-limit", "-dismiss-rebuilt")):
                check(status()[-1] == "uncertain" and observed() == changed and not panel.work.menu_receipt
                      and not state()[-1], f"unverified checkmark {observed()} {status()}")
                check(state()[2] == (0 if task.endswith("-limit") else 7), "unexpected readback")
                results.extend(status())
                return
            if task.endswith("-late"):
                check(observed() == "0" and panel.stop.is_set() and not panel.work.menu_receipt
                      and status()[-1] == "uncertain" and panel.summary.cget("text") == "Check the menu",
                      f"late stop {status()} {observed()} {panel.summary.cget('text')}")
                results.extend(status())
                return
            if task.endswith(("-replace", "-drift")):
                check(status()[-1] == "stale" and observed() == ("0" if task.endswith("-drift") else "")
                      and not state()[-1] and not panel.work.menu_receipt, "stale change")
                results.extend(status())
                return
            check(status() == ["preview", "changed"] and observed() == changed and panel.work.menu_receipt,
                  f"change failed {status()} {observed()} {state()} {panel.summary.cget('text')}")
            focus.clear()
            if follow:
                check(not panel.automatic_action() and not paths.follow_option(panel.work), "reused pronoun")
                panel.text.set(explicit)
            panel.open_button.invoke()
            wait()
            check(status()[-1] == "present" and observed() == changed and not panel.reviewed_menu, "already set")
            focus.clear()
            panel.undo.invoke()
            check(panel.text.get() == "Undo menu change" and not panel.busy and not panel.automatic_action()
                  and observed() == changed, "unreviewed restore")
            if task.endswith("-stale"):
                (home/"rename.flag").touch()
                await_event(lambda: (home/"renamed.flag").exists())
            panel.open_button.invoke()
            wait()
            if task.endswith("-stale"):
                check(status()[-1] == "stale" and observed() == "0" and panel.work.menu_receipt is None, "undo after path drift")
            else:
                check(status()[-1] == "undone" and observed() == ("10" if wrap else "01") and not panel.work.menu_receipt,
                      f"undo failed {status()} {observed()}")
            if wrap:
                lines = list(map(int, (home/"lines.txt").read_text().splitlines()))
                check(len(lines) == 3 and lines[0] == lines[-1] == 1 and lines[1] > 1, f"wrong layout {lines}")
                stop_metrics["line_counts"] = lines
            if follow:
                check(calls.call_count == int(menu_purpose), "replay used inference")
            check(not state()[-1] and not any(s in str(run.events).lower() for s in
                  ("dark mode", "word wrap", "soft wrap", "line numbers", "long lines", "pigment library", "long sentence")),
                  "command or leaked label")
            results.extend(status())

        def menu_path():
            from skyfall import menu_path as paths
            unknown = "-unknown" in task
            phrase = "Open menu View > Appearance > Color Themes"
            search = task.startswith("menu-uia-path-find")
            option = task.startswith("menu-uia-path-option")
            reading = "-mark-" in task
            if search:
                phrase = "Where is the Color Themes menu?"
                if task.endswith("-custom"):
                    phrase = "Open the Wave Palette menu"
                if task.endswith("-budget"):
                    panel.work.session.config["safety"]["max_batch"] = 3 if unknown else 2
            role_change = task.endswith(("-becomes-command", "-becomes-toggle"))
            if task.endswith("-toggle") and not role_change:
                phrase = "Open menu View > Grid Lines"
            if option:
                phrase = "Open the menu containing " + ("Grid Lines" if task.endswith("-toggle") and not role_change else "Dark Mode")
            if reading:
                phrase = "Is Word Wrap on" if "-alias-" in task else "Is Dark Mode on"
                if "-wording-" in task:
                    phrase = "Is the Phase Correlation Meter menu option checked?"
            if menu_purpose:
                phrase = ("Is the menu option to wrap long lines checked" if reading
                          else "Which menu keeps long lines inside the editor")
                if task.endswith("-uncatalogued"):
                    phrase = "Is the menu option for adjusting line spacing in the editor checked"
            if task.endswith("-leaf"):
                phrase = "Find the Full Screen menu" if search else phrase + " > Night Sky"
            draft = None
            if task.endswith("-voice"):
                if not option:
                    phrase = "Where is the Color Themes menu" if search else "Open the Appearance submenu of View"
                with compiled_helper(run, "SpeechSample") as synth, compiled_helper(run, "SpeechBridge") as engine:
                    def hear(command):
                        pcm = synthesize(synth, command.lower(), "Zira")
                        heard = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="desktop-tabs")
                        check(heard.text == command and not heard.review_only, "speech mismatch for " + command)
                        return heard
                    draft = hear(phrase)
                    if option and not reading and not menu_purpose:
                        draft = hear("Where is the Dark Mode option" if unknown else "Which menu has Dark Mode")
                    if not search and not option:
                        child = hear("Open the Color Themes submenu")
                    reopen = hear("Open that menu again")
            panel.text.set(phrase)
            check(panel.navigation_action() == "Open menu" and panel.open_button.winfo_manager(), "missing menu action")
            if menu_purpose:
                panel.preview()
                panel.open_button.invoke()
                check(not calls.called and not panel.busy and not focus and "Enable local AI" in panel.detail.cget("text"),
                      "menu description bypassed AI permission")
                panel.ai.set(True)
                panel.change_ai()
            panel.preview()
            if reading:
                check("read the checkmark" in panel.detail.cget("text"), "missing checkmark preview")
            if draft and not menu_purpose:
                panel.voice_draft(draft)
                idle = panel.work.tree_standby
                check(idle and idle.ready.wait(5) and idle.slot, "menu preview did not prepare")
                prepared = idle.slot[1][0]
                check(prepared.poll() is None and not lab.layers(desk, prepared.pid), "preview drew a pointer")
            check(not panel.busy and not focus and state() == (1,0,0,0,0,0,0), "preview opened a menu")
            transitions = []
            if role_change or task.endswith(("-stop", "-stale", "-replace", "-drift")):
                stop = ApprovalStop()
                def interrupt(index, total, label):
                    transitions.append((index, state()[2:4]))
                    if reading:
                        if label == "Reading checkmark":
                            if task.endswith("-drift"):
                                (home/"flip-check.flag").touch(exist_ok=False)
                            else:
                                stop.set()
                        return
                    if task.endswith("-replace"):
                        if label == "Checking option":
                            (home/"swap.flag").touch()
                            until = time.monotonic()+2
                            while not (home/"swapped.flag").exists():
                                check(time.monotonic() < until, "replacement failed")
                                time.sleep(.01)
                        return
                    if index != 3:
                        return
                    if task.endswith("-stop"):
                        stop.set()
                    else:
                        (home/"rename.flag").touch()
                        until = time.monotonic()+2
                        while not (home/"renamed.flag").exists():
                            check(time.monotonic() < until, "rename failed")
                            time.sleep(.01)
                from skyfall.ollama import ProbeError
                try:
                    outcome = panel.work.open_menu(phrase, boundary=(70,origin), stop=stop, progress=interrupt).outcome
                except ProbeError as error:
                    check(task.endswith("-stop") and str(error) == "tabs_cancelled", str(error))
                    outcome = "cancelled"
                allowed = ("changed", "not_branch") if role_change else ("cancelled" if task.endswith("-stop") else "changed",)
                check(outcome in allowed and len(transitions) == (4 if reading or task.endswith("-replace") else 3),
                      f"stale dispatch {outcome} at {transitions}")
                results.append(outcome)
                mask = 7 if reading or task.endswith("-replace") else 3
                if task.endswith("-replace"):
                    check((home/"swapped.flag").exists(), "replacement missed the check")
                if task.endswith("-drift"):
                    check((home/"flipped.flag").exists(), "checkmark did not change while reading")
            else:
                if menu_purpose:
                    check(not calls.called, "menu preview ran inference")
                    if draft:
                        panel.auto_toggle.invoke()
                        panel.voice_draft(draft)
                    else:
                        panel.open_button.invoke()
                elif draft:
                    panel.auto_toggle.invoke()
                    with patch("skyfall.menu_path.helper_process", side_effect=AssertionError("unused preview")):
                        panel.voice_draft(draft)
                        wait()
                    check(prepared.poll() == 0, "menu preview process survived dispatch")
                else:
                    panel.open_button.invoke()
                wait()
                rows = [r["status"] for r in run.events if r["event"] == "tree_navigation"]
                outcome, mask = {"duplicate": ("ambiguous", 1), "leaf": ("not_branch", 7),
                                 "toggle": ("changed", 1), "voice": ("opened", 3)}.get(task.split("-")[-1], ("opened", 7))
                if search:
                    outcome, mask = {"duplicate": ("ambiguous", 1), "budget": ("budget", 0), "miss": ("missing", 0),
                                     "leaf": ("not_branch", 1)}.get(task.split("-")[-1], ("opened", 7))
                if option:
                    outcome, mask = {"duplicate": ("ambiguous", 7), "disabled": ("changed", 7),
                                     "toggle": ("located", 1), "plain": ("unavailable", 7)}.get(
                                         task.split("-")[-1], ("located", 7))
                check(rows == [outcome], f"menu outcome {rows}, {state()}, {panel.summary.cget('text')}")
                results.extend(rows)
                if menu_purpose:
                    check(calls.call_count == 1, "unexpected model call count")
                    check(not any(value in str(run.events).lower() for value in
                                  ("soft wrap", "wrap lines", "long lines", "word wrap", "pigment library",
                                   "line spacing", "line_spacing")),
                          "question or control logged")
            expansions = mask.bit_count() + int(task.endswith(("-back", "-budget", "-miss")))
            if task.endswith("-crowded"):
                expansions += 1 if option else 2
            observed = state()
            check(observed == (1,0,mask,expansions,0,0,0),
                  f"unexpected menu events {observed}, {results}, {transitions}")
            if option:
                if results[-1] == "located":
                    trail = panel.work.last_menu
                    item = "soft wrap" if menu_purpose else "grid lines" if mask == 1 else "dark mode"
                    if task.endswith("-alias-change"):
                        item = "word wrap"
                    if "-wording-" in task:
                        item = "phase correlation meter"
                        check(not trail.reference, "wording variant granted an edit reference")
                    if task.endswith("-uncatalogued"):
                        item = "line spacing"
                        stop_metrics["uncatalogued"] = True
                    labels = ("window", "layout", "color themes") if task.endswith("-back") else (
                        ("view",) if mask == 1 else ("view", "appearance", "color themes"))
                    if unknown:
                        check(trail.scope and len(trail.labels) == 3 and all(paths._TAG.fullmatch(s) for s in trail.labels),
                              "custom path not private")
                        labels = trail.labels
                    check(trail.labels == labels and trail.item == item, "incorrect option path")
                    route = paths.display_path((*labels, item))
                    check(panel.detail.cget("text").startswith(route), "missing verified option")
                else:
                    check(panel.work.last_menu is None, "unverified option remembered")
                check("dark mode" not in str(run.events).lower(), "option name in audit")
            if reading and results[-1] == "located":
                check(panel.summary.cget("text") == item.title() + " is checked", "missing checked state")
                if menu_purpose:
                    panel.text.set("Which menu has " + item.title() + "?")
                    panel.open_button.invoke()
                    wait()
                    check(panel.work.last_menu and not panel.work.last_menu.meaning and
                          panel.work.last_menu.item == item, "intervening search failed")
                    panel.text.set(phrase)
                    panel.preview()
                    check("Reuse the verified meaning" in panel.detail.cget("text"), "lost question")
                    panel.open_button.invoke()
                    wait()
                    check(calls.call_count == 1 and state() == observed and
                          panel.summary.cget("text") == item.title() + " is checked", "history replay")
                    results.extend(["located", "located"])
                    stop_metrics["interleaved_reuse"] = True
            if menu_purpose:
                panel.ai.set(False)
                panel.change_ai()
                wait()
                check(session.router is None and not session.models.failed.is_set(), "menu inference not released")
            if reading and results[-1] == "located":
                # Simulate an external preference change. The next question must
                # read the current value without re-opening or clicking the row.
                lab.isolated(desk, name)
                (home/"flip-check.flag").touch(exist_ok=False)
                until = time.monotonic()+3
                while not (home/"flipped.flag").exists():
                    check(time.monotonic() < until, "fixture state did not change")
                    time.sleep(.015)
                focus.clear()
                panel.text.set(phrase)
                panel.open_button.invoke()
                wait()
                rows = [r["status"] for r in run.events if r["event"] == "tree_navigation"]
                if task.endswith("-alias-change"):
                    item = "soft wrap"
                    check(panel.work.last_menu and panel.work.last_menu.item == item and not session.router,
                          "renamed row was not rediscovered locally")
                    stop_metrics["alias_changed"] = True
                if task.endswith("-wording-change"):
                    check(panel.work.last_menu and not panel.work.last_menu.reference and not session.router
                          and "correlation" not in str(run.events).lower(), "wording leaked or granted an edit")
                    stop_metrics["wording_changed"] = True
                check(rows == results + ["located"] and panel.summary.cget("text") == item.title() + " is unchecked"
                      and state() == observed, "stale menu state or extra action")
                check("checked" not in str(run.events).lower() and "dark mode" not in str(run.events).lower(),
                      "checkmark leaked into audit")
                results.append("located")
                stop_metrics["resampled"] = True
            elif reading and results[-1] == "unavailable":
                check(panel.summary.cget("text") == "Checkmark unavailable", "reported a command as unchecked")
            if search and results[-1] == "opened":
                prefix = ("window", "layout") if task.endswith(("-moved", "-back")) else ("view", "appearance")
                labels = prefix + ("wave palette" if task.endswith("-custom") else "color themes",)
                if unknown:
                    trail = panel.work.last_menu
                    check(trail.scope and len(trail.labels) == 3 and all(paths._TAG.fullmatch(s) for s in trail.labels[:2]),
                          "custom path not private")
                    labels = trail.labels[:2] + labels[2:]
                check(panel.work.last_menu.labels == labels, "wrong discovered path")
                check(panel.detail.cget("text").startswith(paths.display_path(labels)), "missing verified path")
            if task.endswith("-renamed"):
                (home/"dismiss-path.flag").touch()
                until = time.monotonic() + 3
                while state()[2] != 0:
                    check(time.monotonic() < until, "fixture menu did not close")
                    time.sleep(.025)
                focus.clear()
                panel.text.set("Open that menu again")
                panel.open_button.invoke()
                wait()
                rows = [r["status"] for r in run.events if r["event"] == "tree_navigation"]
                check(rows == results + ["changed"] and panel.work.last_menu is None
                      and state() == (1,0,0,3,0,0,0), f"changed route replayed {rows} {state()}")
                results.append("changed")
            if task.endswith(("-back", "-crowded")):
                # Repeating a question on an open path must leave the popups alone.
                # Once closed, prefer the same path without visiting View again.
                for closed in (False, True):
                    if closed:
                        (home/"dismiss-path.flag").touch()
                        until = time.monotonic() + 3
                        while state()[2] != 0:
                            check(time.monotonic() < until, "menu did not close")
                            time.sleep(.025)
                    focus.clear()
                    panel.open_button.invoke()
                    wait()
                    rows = [r["status"] for r in run.events if r["event"] == "tree_navigation"]
                    expected = "located" if option else "opened" if closed else "present"
                    check(rows == results + [expected] and
                          state() == (1,0,7,expansions + (3 if closed else 0),0,0,0), f"menu repeat {rows} {state()}")
                    results.append(rows[-1])
            if draft:
                followups = ((reopen, 6),) if search or option else ((child, 3), (reopen, 6))
                for follow, expansions in followups:
                    if follow is reopen:
                        (home/"dismiss-path.flag").touch()
                        until = time.monotonic() + 3
                        while state()[2] != 0:
                            check(time.monotonic() < until, "fixture menu did not close")
                            time.sleep(.025)
                    focus.clear()
                    panel.voice_draft(follow)
                    wait()
                    rows = [r["status"] for r in run.events if r["event"] == "tree_navigation"]
                    check(rows == results + ["opened"] and state() == (1,0,7,expansions,0,0,0),
                          f"menu follow-up failed {rows}, {state()}, {panel.summary.cget('text')}")
                    results.append("opened")
            check("appearance" not in str(run.events).lower(), "menu text in audit")
            if unknown:
                exposed = (str(run.events) + panel.detail.cget("text")).lower()
                check(not any(name in exposed for name in ("studio", "canvas styling", "pigment library", "~")),
                      "custom menu text or route in panel or audit")

        def menu_pages():
            if task in ("menu-dialog", "menu-dialog-ai", "menu-uia-dialog", "menu-dialog-wrong", "menu-native-dialog"):
                text = "Where are the app settings?"
                panel.text.set(text)
                panel.preview()
                wait()
                check(not focus and target_window() == hwnd, "preview opened settings")
                panel.auto_toggle.invoke()
                if task == "menu-dialog-wrong":
                    navigate(text, "interrupted")
                    check(not panel.work.tree_replay and not panel.work.settings_dialog, "wrong dialog retained")
                    return
                navigate(text, "opened", mode="enter")
                popup = target_window()
                initial = state()
                check(popup != hwnd and initial[0] == 1 and not any(initial[2:]), f"page changed {initial}")
                check(panel.work.tree_replay == "Open app preferences", "dialog replay lost")
                navigate(panel.work.tree_replay, "present")
                check(target_window() == popup and state() == initial, "dialog reopened")
                navigate("Now find audio devices", "opened")
                check(target_window() == popup and state()[0] == 31, "follow-up left dialog")
                if task == "menu-dialog-ai":
                    words = "now where can i adjust buffering for audio recordings"
                    with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        pcm = synthesize(speaker, words, "Zira")
                        follow = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                            Event(), ask=True, browser="desktop-tabs")
                    check(follow.text.lower() == words and not follow.review_only, "dialog follow-up speech")
                    panel.ai.set(True)
                    panel.change_ai()
                    panel.text.set(follow.text)
                    panel.preview()
                    wait()
                    check(not calls.called and state()[0] == 31, "preview acted")
                    navigate(follow.text, "opened", draft=follow)
                    check(target_window() == popup and state()[0] == 32 and focus == [popup], "wrong AI destination")
                    replay = panel.work.tree_replay
                    check(replay == "Now find buffer size", "lost dialog scope")
                    session.release_model()
                    navigate(follow.text, "present")
                    panel.ai.set(False)
                    panel.change_ai()
                    wait()
                    navigate("Now where are the audio devices?", "opened", mode="enter")
                    check(target_window() == popup and state()[0] == 31, "offline follow-up failed")
                    navigate(replay, "opened")
                    check(target_window() == popup and state()[0] == 32, "offline replay failed")
                return
            natural = task.endswith("-natural") or task in ("menu-uia-voice", "menu-uia-sidebar")
            text = "Where is the buffer size" if natural else "Open preferences and find the buffer size"
            panel.text.set(text)
            panel.preview()
            enter()
            check(not focus and not panel.busy, "preview acted")
            verify(1, 0, 0)
            with patch.dict(config["safety"], max_batch=2):
                navigate(text, "budget")
                check((natural or not focus) and target_window() == hwnd and state() == (1,0,0,0,0,0,0),
                      "insufficient budget dispatched an action")
            if task in ("menu-native-checked", "menu-native-disabled", "menu-native-duplicate", "menu-native-collision",
                        "menu-native-generic", "menu-native-private"):
                expected = {"generic": "menu_missing", "private": "menu_missing", "collision": "ambiguous",
                            "duplicate": "ambiguous"}.get(task.split("-")[-1], "changed")
                navigate(text, expected)
                check(target_window() == hwnd and state() == (1,0,0,0,0,0,0)
                      and not panel.work.tree_replay and not panel.work.settings_dialog, "unsafe native command")
                return
            if task in ("menu-nested-disabled", "menu-nested-duplicate", "menu-nested-deep-disabled",
                        "menu-nested-deep-repeat", "menu-nested-deep-duplicate"):
                navigate(text, "ambiguous" if task.endswith("duplicate") else "changed")
                check(state() == (1,0,0,0,0,0,0) and not panel.work.tree_replay, "unsafe nested command")
                return
            if task == "menu-uia-busy":
                # Change only the simulated last-input clock after WPF confirms
                # it is inside the first expansion. No live input is sent.
                focus.clear()
                stop, steps, fired = ApprovalStop(), [], []

                def sample_busy():
                    if not fired and (home/"busy.flag").exists():
                        fired.append(time.perf_counter())
                    return (71 if fired else 70, target_window() if focus else origin)

                with patch("skyfall.interruption.input_reader", return_value=sample_busy):
                    review = panel.work.navigate_tree(text, boundary=(70,origin), stop=stop,
                                                      progress=lambda i, n, label: steps.append(label))
                check(fired and stop.is_set() and review.outcome == "interrupted", "input not latched")
                elapsed = round(1000*(time.perf_counter()-fired[0]))
                check(not (home/"released.flag").exists(), f"waited for stalled provider {elapsed} ms")
                check(steps == ["Opening Tools"] and not panel.work.tree_replay, "continued after stop")
                until = time.monotonic()+4
                while not (home/"released.flag").exists():
                    check(time.monotonic() < until, "fixture did not recover")
                    time.sleep(.02)
                verify(1, 0, 0)
                results.append(review.outcome)
                stop_metrics['stop_ms'] = elapsed
                return
            if task in ("menu-uia-deep-budget", "menu-uia-scan-budget"):
                with patch.dict(config["safety"], max_batch=3):
                    navigate(text, "menu_limit")
                check(state() == (1,0,0,0,0,0,0) and not panel.work.tree_replay, "nested menu overspent")
                return
            if task in ("menu-bar-qualified-stale", "menu-bar-stop", "menu-bar-gear-stale", "menu-bar-gear-stop",
                        "menu-uia-scan-stop", "menu-uia-scan-stale", "menu-uia-scan-toggle",
                        "menu-uia-scan-return-command", "menu-uia-scan-return-toggle", "menu-uia-scan-return-stop",
                        "menu-native-stale", "menu-native-stop",
                        "menu-uia-deeper-stop", "menu-uia-deeper-stale", "menu-uia-deeper-toggle",
                        "menu-uia-deep-stop", "menu-uia-deep-stale", "menu-stop", "menu-stale",
                        "menu-nested-stale", "menu-nested-deep-stop", "menu-nested-deep-stale", "menu-uia-stop", "menu-uia-stale"):
                focus.clear()
                stop, steps = ApprovalStop(), []
                closing = task.startswith("menu-uia-scan-return-")
                target = ("Closing app menu" if closing else
                          "Opening Settings" if task.startswith("menu-nested") else "Opening Preferences")
                def interrupt(index, total, label):
                    steps.append(label)
                    if label != target:
                        return
                    if task.endswith("-stop"):
                        stop.set()
                        return
                    lab.isolated(desk, name)
                    (home/"rename.flag").touch(exist_ok=False)
                    until = time.monotonic()+3
                    while not (home/"renamed.flag").is_file():
                        check(time.monotonic() < until, "fixture menu unchanged")
                        time.sleep(.02)
                review = panel.work.navigate_tree(text, boundary=(70,origin), stop=stop, progress=interrupt)
                expected = "interrupted" if task.endswith("-stop") else "changed"
                if task.startswith("menu-native-"):
                    check(steps == ["Checking app preferences", "Opening Preferences"], "unexpected app heading")
                elif closing:
                    check(steps == ["Checking app menu", "Closing app menu"] and (home/"visited.flag").exists(),
                          "missed or continued a cancelled return")
                    if task.endswith("-stop"):
                        check(not (home/"returned.flag").exists(), "closed a menu after Stop")
                elif task.startswith("menu-uia-scan"):
                    check(steps == ["Checking app menu", "Checking submenu", "Opening Preferences"],
                          "missed discovery or leaked a heading")
                elif task.startswith("menu-nested-deep"):
                    check(steps == ["Checking File → Preferences → Options", "Opening Settings"], f"wrong route {steps}")
                elif task.startswith("menu-uia-deeper"):
                    check(steps == ["Opening Tools", "Opening Tools → Options",
                                    "Opening Tools → Options → Settings", "Opening Preferences"],
                          f"wrong submenu path {steps}")
                elif task.startswith("menu-uia-deep"):
                    check(steps == ["Opening Tools", "Opening Tools → Options", "Opening Preferences"],
                          f"wrong submenu path {steps}")
                else:
                    check(len(steps) == 2, f"wrong menu path {steps}")
                check(review.outcome == expected and state() == (1,0,0,0,0,0,0),
                      f"stop failed {review.outcome} {steps} {state()}")
                results.append(review.outcome)
                return
            if task in ("menu-uia-scan-generic", "menu-uia-scan-duplicate",
                        "menu-uia-qualified-duplicate", "menu-uia-deep-duplicate", "menu-uia-toggle", "menu-uia-disabled",
                        "menu-uia-duplicate", "menu-uia-missing", "menu-uia-forms"):
                expected = {"menu-uia-qualified-duplicate": "ambiguous", "menu-uia-deep-duplicate": "ambiguous", "menu-uia-duplicate": "ambiguous",
                            "menu-uia-missing": "menu_exhausted",
                            "menu-uia-scan-generic": "menu_exhausted", "menu-uia-scan-duplicate": "ambiguous",
                            "menu-uia-forms": "unavailable"}.get(task, "changed")
                navigate(text, expected)
                check(state() == (1,0,0,0,0,0,0) and target_window() == hwnd and not panel.work.tree_replay,
                      "unsafe menu invocation")
                return
            if task.startswith("menu-bar-gear-") and not natural:
                expected = {"duplicate": "ambiguous", "id": "menu_missing", "label": "menu_missing"}
                navigate(text, expected.get(task.removeprefix("menu-bar-gear-"), "changed"))
                check(target_window() == hwnd and state() == (1,0,0,0,0,0,0)
                      and not panel.work.tree_replay and not panel.work.settings_dialog, "unsafe icon activation")
                return
            if task in ("menu-duplicate", "menu-toggle", "menu-collision", "menu-bar-duplicate"):
                navigate(text, "changed" if task == "menu-toggle" else "ambiguous")
                check(state() == (1,0,0,0,0,0,0) and not panel.work.tree_replay, "unsafe command")
                return
            if task in ("menu-wrong", "menu-native-wrong"):
                navigate(text, "interrupted")
                check(state() == (1,0,0,0,0,0,0) and not panel.work.tree_replay, "wrong modal accepted")
                return
            if task == "menu-nested-deep":
                panel.preview()
                idle = panel.work.tree_standby
                check(idle is not None and idle.ready.wait(6) and idle.slot, "no prepared helper")
                prepared_child = idle.slot[1][0]
                panel.preview()
                check(panel.work.tree_standby is idle and state() == (1,0,0,0,0,0,0), "preview acted")
            panel.auto_toggle.invoke()
            if ai:
                words = "open preferences to adjust buffering for audio recordings"
                with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                    speech_only(engine)
                    pcm = synthesize(speaker, words, "Zira")
                    voice = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="desktop-tabs")
                check(voice.text and voice.text.lower() == words, "menu speech mismatch")
                panel.voice_draft(voice)
                check(not panel.busy and not focus and not calls.called, "unapproved inference")
                panel.ai.set(True)
                panel.change_ai()
                navigate(voice.text, "opened", draft=voice)
                if task == "menu-sidebar-ai":
                    session.release_model()
                    check(session.router is None and len(panel.work.page_meanings) == 1, "missing reusable topic")
                    navigate(voice.text, "present", draft=voice)
                    check(calls.call_count == 1 and session.router is None, "reloaded on same question")
                else:
                    panel.ai.set(False)
                    panel.change_ai()
                    wait()
            elif task == "menu-uia-voice":
                with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                    speech_only(engine)
                    pcm = synthesize(speaker, text.lower(), "Zira")
                    voice = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                       Event(), ask=True, browser="desktop-tabs")
                check(voice.text and voice.text.lower() == text.lower(), "natural menu speech mismatch")
                navigate(voice.text, "opened", draft=voice)
            else:
                navigate(text, "opened", mode="enter")
            popup = target_window()
            if task == "menu-nested-deep":
                check(prepared_child.poll() == 0 and not traces[-1], "did not consume prepared helper")
            check(popup != hwnd and state() == (32,2,1,1,0,1,0), "wrong modal page")
            if task == "menu-uia-scan-back":
                check((home/"visited.flag").is_file() and (home/"returned.flag").is_file(),
                      "skipped the empty branch or failed to close it")
            if task.startswith("menu-uia-scan"):
                check(not any(word in (panel.detail.cget("text") + str(run.events)).lower()
                              for word in ("workbench", "studio", "palette")), "disclosed private heading")
                check(panel.work.preference_heading == ("tools" if task.endswith("-known") else None),
                      "remembered an unfamiliar menu")
            replay = panel.work.tree_replay
            check(replay and replay.lower() == ("where can i change buffer size in preferences?" if natural
                  else "open preferences and find buffer size"), "wrong replay")
            navigate(replay, "present")
            check(focus == [popup] and state() == (32,2,1,1,0,1,0), "repeated action")
            navigate("Where can I change the audio device?" if natural else "Open settings and find audio devices", "opened")
            check(target_window() == popup and state() == (31,3,1,2,0,1,0), "owned window changed")
            if task == "menu-pages":
                # Simulate the user pausing between requests. Exclude this wait
                # from the panel timer and prove the helper does nothing alone.
                def prepared():
                    idle = panel.work.tree_standby
                    before = state()
                    check(idle is not None and idle.ready.wait(5) and idle.slot is not None, "missing idle helper")
                    check(target_window() == popup and state() == before, "idle helper acted")
                    return idle.slot[1][0]

                idle_child = prepared()
                navigate("Now open the Fonts page", "opened", mode="enter")
                check(idle_child.poll() == 0 and not traces[-1], "follow-up did not use one prepared helper")
                check(target_window() == popup and state() == (4,4,2,2,0,1,0), "wrong follow-up tab")
                check(panel.work.tree_replay == "Now open the Fonts page", "lost follow-up scope")
                next_child = prepared()
                check(next_child is not idle_child, "reused a prior action process")
                navigate(panel.work.tree_replay, "present")
                check(next_child.poll() == 0 and not traces[-1], "repeat did not consume its own helper")
                with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                    speech_only(engine)
                    pcm = synthesize(speaker, "now find audio devices", "Zira")
                    follow = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                        Event(), ask=True, browser="desktop-tabs")
                check(follow.text == "Now find audio devices", "follow-up voice recognition")
                navigate(follow.text, "opened", draft=follow)
                check(target_window() == popup and state()[0] == 31, "wrong follow-up category")
            if task == "menu-uia-scan-back":
                trail = panel.work.preference_trail
                check(trail and len(trail.tags) == 2 and not (home/"menu_hints").exists(), "missing local trail")
                for attempt in (1, 2):
                    lab.isolated(desk, name)
                    flag = home/f"dismiss{attempt}.flag"
                    flag.touch(exist_ok=False)
                    until = time.monotonic()+4
                    while not Path(str(flag)+".done").exists() or target_window() != hwnd:
                        check(time.monotonic() < until, "fixture did not close the discovered dialog")
                        time.sleep(.02)
                    if attempt == 1:
                        # Four moves only fit if the failed branch is skipped.
                        with patch.dict(config["safety"], max_batch=4):
                            navigate(replay, "opened")
                        check(state() == (32,4,1,3,0,1,0) and panel.work.preference_trail.tags == trail.tags,
                              "verified discovery order was not reused")
                    else:
                        navigate("Where are the audio devices?", "opened")
                        fresh = panel.work.preference_trail
                        check(state() == (31,5,1,4,0,1,0) and fresh and len(fresh.tags) == 1
                              and fresh.tags[0] not in trail.tags, "moved command was not rediscovered")
                    check(not any(token in str(run.events) for token in (*trail.tags, trail.scope)),
                          "discovery hint in audit")
            if task == "menu-uia-late":
                check(panel.work.preference_heading == "edit", "missing verified heading")
                check(not (home/"menu_hints").exists() and panel.menu_hint_button.winfo_ismapped(),
                      "menu hint unavailable or saved without review")
                panel.menu_hint_button.invoke()
                wait()
                check(panel.work.menu_hints.saved == "edit", "menu hint not saved")
                for attempt in (1, 2):
                    lab.isolated(desk, name)
                    flag = home/f"dismiss{attempt}.flag"
                    flag.touch(exist_ok=False)
                    until = time.monotonic()+4
                    while not Path(str(flag)+".done").exists() or target_window() != hwnd:
                        check(time.monotonic() < until, "fixture did not close the dialog")
                        time.sleep(.02)
                    navigate("Now find audio devices", "dialog_missing")
                    check(not focus and target_window() == hwnd and panel.work.settings_dialog is None,
                          "follow-up reopened preferences")
                    if attempt == 1:
                        panel.attach(None)
                        wait()
                        check(panel.work.menu_hints is None and not panel.work.preference_heading, "live hint retained")
                        panel.attach(pid, hwnd)
                        wait()
                        check(panel.work.preference_heading == "edit" and not panel.auto_open.get()
                              and panel.work.settings_dialog is None and not panel.work.tree_replay,
                              "reconnected with stale authority or lost heading")
                        # Three moves fit only if the verified Edit heading comes first.
                        with patch.dict(config["safety"], max_batch=3):
                            navigate(replay, "opened")
                        check(state() == (32,4,1,3,0,1,0) and panel.work.preference_heading == "edit",
                              "verified heading not reused")
                    else:
                        # The fixture moved the item into Tools. Never reuse a stale item or ID.
                        navigate("Where are the audio devices?", "opened")
                        check(state() == (31,5,1,4,0,1,0) and panel.work.preference_heading == "tools",
                              "moved menu not rediscovered")
                        check(panel.work.menu_hints.saved == "edit", "silently changed persisted order")
                        panel.menu_hint_button.invoke()
                        wait()
                        check(panel.work.menu_hints.saved is None and panel.work.preference_heading == "tools",
                              "archive changed the new verified heading")
            if ai:
                relocate()
                if task == "menu-sidebar-ai":
                    navigate(voice.text, "opened", draft=voice)
                    panel.ai.set(False)
                    panel.change_ai()
                    wait()
                    check(not panel.work.page_meanings, "retained meaning after disabling AI")
                    navigate(replay, "present")
                else:
                    navigate(replay, "opened")
                check(target_window() == popup and state() == (6,4,2,2,0,1,0)
                      and calls.call_count == 1 and session.router is None, "moved setting not found offline")
                if task == "menu-sidebar-ai":
                    navigate("Open preferences and find the General page", "opened")
                    check(state() == (1,5,3,2,0,1,0), "did not leave the hardware category")
                    # Audio comes first by default. With a two-move budget,
                    # visiting Audio would require an immediate return.
                    with patch.dict(config["safety"], max_batch=2):
                        navigate(replay, "opened")
                    check(state() == (6,6,4,2,0,1,0), "did not reuse verified hardware category")

        desktop.activate = activate
        with (patch.object(named_window, "Desktop", return_value=desktop),
              patch("skyfall.interruption.input_reader", return_value=lambda: (70, target_window() if focus else origin)),
              patch.object(session, "model_call", wraps=session.model_call) as calls):
            if not ai:
                calls.side_effect = AssertionError("unexpected model")
            verify(1, 0, 0)
            if task in ("menu-uia-late", "sidebar-graphics-ai", "sidebar-routing-control-aliases-replay"):
                panel.menu_data = home
            panel.attach(pid, hwnd)
            wait()
            check(panel.target_image == "treefixture.exe" and not panel.auto_open.get(), "unexpected pick")
            if spoken:
                spoken_navigation()
            elif task == "handoff":
                from skyfall.interruption import StopSignal
                from skyfall.windows import helper_process
                # An already visible settings window may only continue on
                # that same handle for one search with the original budget.
                with compiled_helper(run, "TreeNav") as program:
                    # A plain grant is restricted to owned dialogs. A discovery
                    # grant for this top-level fixture cannot skip the locate step.
                    from skyfall.tree_standby import TreeStandby
                    idle = TreeStandby(run)
                    idle.idle_seconds = .3
                    idle.start()
                    try:
                        check(idle.ready.wait(5) and idle.slot, "standby not ready")
                        unused = idle.slot[1][0]
                        idle.worker.join(5)
                        check(not idle.worker.is_alive() and unused.poll() == 0 and idle.slot is None,
                              "idle helper failed to expire")
                        verify(1,0,0)
                    finally:
                        idle.close()
                    signal = StopSignal()
                    try:
                        locate = f"locate {pid} {hwnd} {signal.key}\n"
                        menu = f"menu {pid} {hwnd} {signal.key}\n"
                        for grant in (f"branches {pid} {hwnd} {signal.key}\nmenu 2",
                                      f"seek {pid} {hwnd} {signal.key}\nbranches dmlldw==",
                                      f"containing {pid} {hwnd} {signal.key}\nseek 2 dmlldw== dG9vbHM=",
                                      f"checkmenu {pid} {hwnd} {signal.key}\ncontaining 2 @{'0'*32} 1 dmlldw== dG9vbHM=",
                                      f"containing {pid} {hwnd} {signal.key}\ncheckmenu 2 @{'0'*32} 1 dmlldw== dG9vbHM=",
                                      menu + "locate 2", menu + "dialog", menu + "tree 2 Zm9udHM=", "menu 2", f"{pid} {hwnd} {signal.key} settings", f"{pid} {hwnd} {signal.key}",
                                      locate + "menu 2", locate + "dialog", locate + "discover 2 Zm9udHM=",
                                      locate + "tree 2 Zm9udHM=", f"control {pid} {hwnd} {signal.key}\nmenu 2",
                                      f"pair {pid} {hwnd} {signal.key}\naudio-0 2 Zm9udHM= Zm9udHM="):
                            with helper_process(program, "standby", run=run) as (child, receive):
                                check(receive() == "ready", "unexpected standby output")
                                child.stdin.write((grant + "\n").encode("ascii"))
                                child.stdin.flush()
                                check(receive() == "unavailable", "invalid grant accepted")
                                receive(eof=True)
                                verify(1,0,0)
                    finally:
                        signal.close()
                    for target, command in ((origin, None), (hwnd, "discover 3 Zm9udHM="),
                                            (hwnd, "menu 2"), (hwnd, "tree 2 Zm9udHM=")):
                        signal = StopSignal()
                        try:
                            with helper_process(program, str(pid), str(hwnd), signal.key, "settings",
                                                run=run) as (child, receive):
                                child.stdin.write(b"locate 2\n")
                                child.stdin.flush()
                                check(receive() == "missing", "not on the local surface")
                                child.stdin.write(f"bind {target}\n".encode("ascii"))
                                if command:
                                    child.stdin.write((command+"\n").encode("ascii"))
                                child.stdin.flush()
                                reply = receive()
                                check(reply == "changed", "invalid continuation status " + str(reply))
                                receive(eof=True)
                                verify(1,0,0)
                                results.append("rejected")
                        finally:
                            signal.close()
            elif "sidebar-lettering" in task:
                if ai:
                    panel.ai.set(True)
                    panel.change_ai()
                text = ("Find the control to make the lettering easier to read" if ai else
                        "Where can I make the text bigger")
                draft = None
                if task.endswith("-voice"):
                    with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        pcm = synthesize(speaker, text.lower(), "Zira")
                        draft = transcribe(engine, lambda: nullcontext(chunks(pcm, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="desktop-tabs")
                    check(draft.text == text and not draft.review_only, "lettering speech mismatch")
                    panel.voice_draft(draft)
                else:
                    panel.text.set(text)
                    panel.preview()
                wait()
                check(not focus and not calls.call_count and target_window() == hwnd and state()[1:] == (0,)*6,
                      "preview dispatched a search")
                if task.endswith(("-duplicate", "-missing")):
                    navigate(text, "returned_missing" if task.endswith("-missing") else "returned_ambiguous")
                    check(state() == (1,4,2,2,0,0,0) and not panel.work.tree_replay, "unsafe match or failed return")
                else:
                    if draft:
                        panel.auto_toggle.invoke()
                    navigate(text, "opened", draft=draft)
                    check(state() == (22,2,1,1,0,0,0) and panel.summary.cget("text") == "Setting found",
                          "wrong selector or unexpected edit")
                    replay = panel.work.tree_replay
                    check("font size control" in replay.lower(), "replay lost the control requirement")
                    navigate("Now find the font size control" if menu else text, "present")
                    if ai:
                        panel.ai.set(False)
                        panel.change_ai()
                        wait()
                        navigate(replay, "present")
                    check(state() == (22,2,1,1,0,0,0), "replay selected or changed a value")
            elif task.startswith("sidebar-graphics"):
                text = "Where can I use my graphics card to speed up rendering?"
                if task.endswith("-duplicate"):
                    navigate(text, "returned_ambiguous")
                    check(state() == (1,4,2,2,0,1,0) and not panel.work.tree_replay, "ambiguous graphics target")
                else:
                    panel.ai.set(True)
                    panel.change_ai()
                    text = ("Where can I make rendering use more GPU power?" if ai else
                            "Where can I use my graphics processor to speed up rendering?")
                    navigate(text, "opened")
                    check(state() == (33,2,1,1,0,1,0) and "hardware acceleration" in panel.work.tree_replay.lower(),
                          "wrong graphics control or unexpected edit")
                    idle = panel.work.tree_standby
                    check(idle and idle.ready.wait(5) and idle.slot, "no prepared settings search")
                    child = idle.slot[1][0]
                    check(state() == (33,2,1,1,0,1,0) and panel.work.settings_dialog is None,
                          "idle helper acted or claimed a dialog")
                    navigate(text, "present")
                    check(child.poll() == 0 and not traces[-1], "did not consume prepared settings search")
                    if ai:
                        check(not (home/"page_hints").exists() and panel.topic_save.winfo_ismapped(),
                              "missing shortcut offer or unrequested save")
                        panel.topic_save.invoke()
                        wait()
                        check(panel.topic_use.winfo_ismapped(), "shortcut not saved")
                        panel.ai.set(False)
                        panel.change_ai()
                        wait()
                        panel.attach(None)
                        wait()
                        check(panel.work.page_hints is None and not panel.work.page_meanings, "live topic retained")
                        panel.attach(pid, hwnd)
                        wait()
                        panel.text.set(text)
                        root.update()
                        check(not panel.auto_open.get() and panel.topic_use.winfo_ismapped(), "missing saved shortcut")
                        panel.topic_use.invoke()
                        root.update()
                        check(not panel.busy and "hardware acceleration" in panel.text.get().lower(),
                              "shortcut preview ran or wrong topic")
                        navigate(panel.text.get(), "present")
                        navigate("Find the Display page in settings", "opened")
                        check(state() == (21,3,2,1,0,1,0), "did not leave the graphics page")
                        panel.ai.set(True)
                        panel.change_ai()
                        navigate(text, "opened")
                        check(calls.call_count == 1 and session.router is None, "saved topic reloaded model")
                        panel.topic_save.invoke()
                        wait()
                        check(not panel.topic_use.winfo_ismapped() and not panel.work.page_meanings, "archive failed")
                        panel.ai.set(False)
                        panel.change_ai()
                        wait()
                    navigate(panel.work.tree_replay, "present")
                    navigate("How do I cap my frame rate?", "present")
                    navigate("Where is the frame rate?", "present")
                    navigate("Where is vertical sync?", "present")
                    expected = (33,4,3,1,0,1,0) if ai else (33,2,1,1,0,1,0)
                    check(state() == expected, "replay moved or modified a value")
            elif "sidebar-routing" in task:
                audio_routing()
            elif task == "menu-path":
                navigate("Now find the Colors page under Display", "dialog_missing")
                check(not focus and target_window() == hwnd, "follow-up without prior dialog")
                text = "Open preferences and find the Colors page under Display"
                panel.text.set(text)
                panel.preview()
                wait()
                check("Display" in panel.detail.cget("text") and target_window() == hwnd and not focus,
                      "missing preview or early dispatch")
                with patch.dict(config["safety"], max_batch=3):
                    navigate(text, "path_budget")
                    check(not focus and target_window() == hwnd, "path exceeded budget")
                panel.auto_toggle.invoke()
                with patch.dict(config["safety"], max_batch=4):
                    navigate(text, "opened", mode="enter")
                popup = target_window()
                check(popup != hwnd and state() == (1,2,1,1,0,0,0), "wrong Colors branch")
                check(panel.work.tree_replay == text, "lost exact route")
                navigate(panel.work.tree_replay, "present")
                navigate("Now find the Colors page under Display", "present")
                check(focus == [popup] and state() == (1,2,1,1,0,0,0), "repeated selection")
            elif task.startswith("menu-uia-path-option-mark-edit-"):
                menu_edit()
            elif task.startswith("menu-uia-path"):
                menu_path()
            elif menu:
                menu_pages()
                if task.startswith("menu-native-"):
                    check(not any(label in str(run.events).lower() for label in ("studio", "workbench", "tuning")),
                          "native application headings in audit")
            elif task in ("sidebar-stale", "sidebar-stop"):
                stop, moves = ApprovalStop(), []
                def before_selection(index, total, label):
                    moves.append(index)
                    if task == "sidebar-stop":
                        stop.set()
                    else:
                        relocate()
                review = panel.work.navigate_tree("Where is the buffer size?", boundary=(70,origin),
                                                  stop=stop, progress=before_selection)
                expected = "changed" if task == "sidebar-stale" else "interrupted"
                check(review.outcome == expected and moves == [1] and not panel.work.tree_replay,
                      f"sidebar {review.outcome} {moves}")
                verify(1,0,0)
                results.append(review.outcome)
            elif task.startswith("sidebar-"):
                stalled = task == "sidebar-stalled"
                navigate("Where is the buffer size?", "uncertain" if stalled else "unavailable")
                expected = (3,1,1,0,0,0,0) if stalled else (1,0,0,0,0,0,0)
                check(state() == expected and not panel.work.tree_replay, "unsafe sidebar action")
            elif task == "sidebar":
                with patch.dict(config["safety"], max_batch=2):
                    navigate("Where is the buffer size?", "opened")
                check(state() == (32,2,1,1,0,1,0), "wrong sidebar page")
                navigate(panel.work.tree_replay, "present")
                check(state() == (32,2,1,1,0,1,0), "repeated sidebar selection")
                idle = panel.work.tree_standby
                check(idle and idle.ready.wait(5) and idle.slot, "missing prepared stop fixture")
                prepared = idle.slot[1][0]
                focus.clear()
                stop, moves = ApprovalStop(), []

                def interrupt_prepared(index, total, label):
                    moves.append(index)
                    stop.set()

                review = panel.work.navigate_tree("Where is the sample rate?", boundary=(70,origin),
                                                  stop=stop, progress=interrupt_prepared)
                check(review.outcome == "interrupted" and moves == [1] and prepared.poll() is not None
                      and not panel.work.tree_replay and panel.work.tree_standby is None
                      and state() == (32,2,1,1,0,1,0), "prepared search moved after interruption")
                stop_metrics["prepared_interrupted"] = True
                navigate("Where is the sample rate?", "opened")
                check(state() == (6,3,2,1,0,1,0), "wrong sidebar slider")
                navigate("Where can I change the colors?", "returned_ambiguous")
                check(state() == (6,5,4,1,0,1,0), "ambiguous page not restored")
                navigate("Where are the MIDI settings?", "returned_missing")
                check(state() == (6,7,6,1,0,1,0), "missing setting not restored")
            elif task in ("standalone", "standalone-preview"):
                check(not desktop.owner(hwnd, 4), "fixture is owned")
                question = "Where is the buffer size?"
                if task == "standalone-preview":
                    before = state()
                    began = time.perf_counter()
                    panel.text.set(question)
                    panel.preview()
                    idle = panel.work.tree_standby
                    check(idle and idle.ready.wait(6) and idle.slot, "missing question preparation")
                    stop_metrics["prepare_ms"] = round(1000 * (time.perf_counter() - began))
                    child = idle.slot[1][0]
                    check(state() == before and not focus and not calls.called, "preview acted")
                with patch.dict(config["safety"], max_batch=2):
                    navigate(question, "opened")
                if task == "standalone-preview":
                    check(child.poll() == 0 and not traces[-1], "started a second helper")
                check(state() == (32,2,1,1,0,1,0) and panel.work.preference_heading is None, "left settings window")
                navigate(panel.work.tree_replay, "present")
                check(state() == (32,2,1,1,0,1,0), "replayed a selection")
            elif task == "ring":
                ring()
            elif task == "sheet-intent":
                sheet_intent()
            elif task in ("sheets", "documents"):
                sheets()
            elif task == "stalled":
                navigate("Find the Units page in settings", "uncertain")
                check(state() == (5, 2, 6, 2, 0, 0, 0) and not panel.work.tree_replay,
                      "stalled branch caused an unrelated expansion or replay")
                # Retry by explicit path. The branch is already expanded.
                # Simulate physical input while the helper awaits its children.
                before = state()
                armed, fired = [], []

                def loading_input():
                    if observer is not None and not armed:
                        armed.append(time.perf_counter())
                    if armed and not fired and time.perf_counter() - armed[0] > .65:
                        fired.append(time.perf_counter())
                    return (71 if fired else 70, hwnd if focus else origin)

                with patch("skyfall.interruption.input_reader", return_value=loading_input):
                    navigate(UNITS, "interrupted")
                check(fired and state() == before and not panel.work.tree_replay, "continued after input")
                stop_metrics["stop_ms"] = round(1000 * (time.perf_counter() - fired[0]))
            elif task == "discover":
                discovery()
            elif ai:
                inferred_page()
            else:
                known_path()
            _, selections, _, expansions, _, loaded, actions = state()
            check(calls.call_count == int(ai) and session.router is None and not panel.work.ticket, "unexpected authority")
            check(not any(s in str(run.events).lower() for s in (
                "colors", "preferences", "channels", "advanced", "fonts", "units", "fixture text", "millimeters",
                "font size", "text size", "lettering", "text bigger",
                "buffer size", "audio device", "sample rate", "midi", "synthetic value", "lookahead", "oversampling",
                "audio output", "output device", "recording device", "playback offset", "playback volume",
                "hardware acceleration", "graphics processor", "gpu power", "sampling frequency", "audio buffer length",
                "preferencesbutton", "open application preferences", "open preferences and reset")),
                  "fixture data in audit")
            if task == "menu-pages":
                unused = panel.work.tree_standby
                check(unused and unused.ready.wait(5) and unused.slot, "missing cleanup fixture")
                unused_child = unused.slot[1][0]
            panel.attach(None)
            wait()
            if task == "menu-pages":
                check(unused_child.poll() is not None and not unused.worker.is_alive(), "idle process survived detach")
            check(not panel.auto_open.get() and not panel.work.tree_replay and not panel.work.preference_heading
                  and not getattr(panel.work, "preference_trail", None)
                  and not panel.work.page_categories and not panel.work.page_meanings and panel.work.settings_dialog is None
                  and getattr(panel.work, "last_menu", None) is None,
                  "navigation state survived detach")
    run.finish(False)
    if menu:
        return dict(statuses=results, selections=selections, decoy_actions=actions, model_calls=calls.call_count,
                    panel_ms=durations, helper_ms=traces, selection_ms=transitions, **stop_metrics,
                    speech=(ai and not menu_purpose) or spoken or (task.startswith("menu-uia-path") and task.endswith("-voice")) or task in (
                        "menu-uia-sidebar-routing-control-pair-aliases-read", "menu-uia-sidebar-routing-control-pair",
                        "menu-pages", "menu-uia-voice", "menu-uia-sidebar-routing", "menu-uia-sidebar-routing-control"),
                    relocated=ai and not menu_purpose and task != "menu-dialog-ai", reused="present" in results,
                    probes=[{k: row.get(k) for k in ("selected_model", "probe_ms", "load_ms", "vram_spill")}
                            for row in run.events if row.get("selected_model") and "probe_ms" in row])
    if mode in ("sheets", "documents", "standalone") or mode.startswith("sidebar"):
        return dict(statuses=results, selections=selections, lazy_loads=loaded, decoy_actions=actions, panel_ms=durations,
                    helper_ms=traces, selection_ms=transitions, **stop_metrics, speech=voice_load or spoken or task in ("sidebar-lettering-voice", "sheet-intent", "sheets", "sidebar-routing-topic-ai",
                        "sidebar-routing-topic-direct", "sidebar-routing-selector-ai", "sidebar-routing-selector-offline"),
                    model_calls=calls.call_count, ring_positions=len(layers),
                    probes=[{k: row.get(k) for k in ("selected_model", "probe_ms", "load_ms", "vram_spill")}
                            for row in run.events if row.get("selected_model") and "probe_ms" in row])
    return dict(statuses=results, selections=selections, expansions=expansions, lazy_loads=loaded,
                decoy_actions=actions, model_calls=calls.call_count, speech=task in ("discover", "intent"), **stop_metrics)
