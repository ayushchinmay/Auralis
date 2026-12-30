"""Run navigation only on marked, disposable Windows fixtures and profiles."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from uuid import uuid4

from benchmarks import chrome_lab as lab, code_menu_lab, kicad_lab
from benchmarks.linux_lab import check
from benchmarks.named_window_lab import foreground
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.ollama import ProbeError
from skyfall.session import Session

SPEECH = {"named-reuse": "now show me the files changed with git then open output",
          "stats": "open board statistics", "palette": "open command palette",
          "player-voice": "where are preferences in v l c",
          "equalizer-voice": "open equalizer in v l c",
          "video-voice": "open video effects in v l c",
          "delay-voice": "where can i fix subtitle delay in v l c",
          "named-scm": "show me my uncommitted changes in visual studio code",
          "audio-read": "what is my buffer length in audacity",
          "audacity-pages": "where can i reduce audio latency in audacity",
          "audacity-latency": "where can i reduce latency for audio recordings in audacity",
          "erc": "open electrical rules checker", "named-palette": "open command palette in vs code",
          "named-stats": "open board statistics in key cad",
          "named-footprints": "where are the footprint libraries in key cad",
          "named-symbollibs": "open symbol libraries in key cad schematic",
          "named-erc": "open electrical rules checker in key cad schematic"}


def trial(app, task, package):
    from benchmarks.browser_guide_lab import profile_directory
    name = "OCU-"+uuid4().hex
    desk = lab.user.CreateDesktopW(name, None, None, 0, 0x00c7, None)
    check(desk, "desktop unavailable")
    try:
        with profile_directory() as directory:
            home = Path(directory)/name
            home.mkdir()
            source = package[0] if package else Path.cwd()
            python = source/"runtime/python.exe" if package else sys.executable
            command = ("import sys,runpy,pathlib;sys.path.insert(0,str(pathlib.Path.cwd()));"
                       "sys.path.insert(0,sys.argv.pop(1));import skyfall;"
                       "assert pathlib.Path(skyfall.__file__).resolve().parent==pathlib.Path(sys.path[0])/'skyfall';"
                       "runpy.run_module('benchmarks.editor_navigation_lab',run_name='__main__')")
            args = [python, "-I", "-B", "-S", "-c", command, source, name, home, app, task]
            with lab.launch(desk, name, args, Path.cwd()) as child:
                check(lab.kernel.WaitForSingleObject(child.process, 140000) == 0, "lab timeout")
                report = json.loads((home/"report.json").read_bytes())
                check("error" not in report, str(report))
                if (app, task) == ("launch", "chrome-motion"):
                    from benchmarks.chrome_motion import encode
                    check(report["verified"] == ["tasks"] and report["speech"], "unverified recording")
                    report.update(encode(report["folder"]))
                return report
    finally:
        lab.user.CloseDesktop(desk)


def main():
    check(sys.platform == "win32" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    if len(sys.argv) == 5 and sys.argv[1].startswith("OCU-"):
        _, name, path, app, task = sys.argv
        home = Path(path)
        lab.isolated(lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId()), name)
        check(lab.uuid_valid(name[4:]) and home.name == name and home.resolve() == home and
              home.parent.parent == Path("artifacts/runs").resolve(), "private lab profile required")
        try:
            from benchmarks.edge_page_lab import contain
            job = contain()  # Close the observer and its descendants as one lab job.
            audio = None
            if task in SPEECH:
                from benchmarks.voice_lab import synthesize
                from skyfall.windows import compiled_helper
                with compiled_helper(Run(), "SpeechSample") as sample:
                    audio = synthesize(sample, SPEECH[task], "Zira")
            elif app == "code" and task in ("options-layout", "options-pair", "options-toolbar", "options-remap"):
                from benchmarks.code_appearance_lab import display_speech
                audio = display_speech(Run(), "code.exe", ("Show the side bar and panel", "Show only the panel")
                                       if task == "options-pair" else ("Show primary side bar", "Show panel"))
            elif app == "code" and task == "options-follow":
                from benchmarks.code_appearance_lab import QUESTIONS, display_speech
                audio = display_speech(Run(), "code.exe", (*QUESTIONS, "Turn it off"))

            def run(*args):
                return exercise(app, task, *args, audio=audio, home=home)
            if (app, task) == ("prepare", "presets"):
                from benchmarks.prepare_lab import presets
                result = presets(home)
            elif app == "web":
                from benchmarks.website_lab import exercise_sites
                result = exercise_sites(name, home, job, task)
            elif app == "grid" and task == "interrupt":
                from benchmarks.handoff_stop_lab import trial as stall
                result = [stall(target, phase, cause) for target in ("settings", "explorer")
                          for phase in ("result", "eof", "exit") for cause in ("stop", "input")]
            elif app == "grid" and task in ("grounding", "corners"):
                from benchmarks.windows_grounding import exercise as exercise_grid
                result = exercise_grid(name, home, corners=task == "corners")
            elif app == "tree":
                from benchmarks.tree_lab import exercise_tree
                result = exercise_tree(name, home, job, task)
            elif (app, task) == ("explorer", "convert"):
                from benchmarks.conversion_lab import exercise as exercise_conversion
                result = exercise_conversion(home)
            elif app == "explorer":
                from benchmarks.explorer_lab import exercise_explorer
                result = exercise_explorer(name, home, job, task)
            elif (app, task) == ("setup", "cursor"):
                from benchmarks.cursor_preview_lab import exercise as practice
                result = practice(home)
            elif (app, task) == ("setup", "models"):
                from benchmarks.model_setup_lab import exercise as model_setup
                result = model_setup(name, home)
            elif app == "vision" and task in ("ready", "cold", "missing", "mixed"):
                from benchmarks.vision_lab import handoff
                result = handoff(task)
            elif (app, task) == ("tabs", "painted"):
                from benchmarks.tab_explore_lab import painted
                result = painted(name)
            elif (app, task) == ("tabs", "wpf"):
                from benchmarks.tab_explore_lab import exercise as wpf
                from skyfall.windows import bundled_helpers
                result = wpf(installed=bundled_helpers(), desktop=name)
            elif app == "setup":
                from benchmarks.start_menu_lab import exercise_menu
                result = exercise_menu(name, home, task)
            elif app == "settings":
                from benchmarks.settings_pages_lab import exercise_settings
                result = exercise_settings(name, home, job, task)
            elif app == "game":
                from benchmarks.game_window_lab import exercise_game
                result = exercise_game(name, home, job, task)
            elif app == "rules":
                from benchmarks.rule_editor_lab import exercise_rules
                result = exercise_rules(name, home, job, task)
            elif app == "office":
                from benchmarks.office_lab import exercise_ribbon
                result = exercise_ribbon(name, home, task)
            elif app == "launch":
                from benchmarks.launch_lab import exercise_start
                result = exercise_start(name, home, job, task)
            elif ((app, task) == ("here", "code") or app == "tools" and
                  task in ("code", "code-ai", "code-ai-auto", "code-ai-ready")):
                from benchmarks.voice_code_here_lab import exercise as exercise_code_here
                result = exercise_code_here(name, home, job, task, typed=app == "tools")
            elif app == "switch":
                from benchmarks.voice_here_lab import exercise_switch
                result = exercise_switch(name, home, job, task)
            elif app == "here":
                from benchmarks.voice_here_lab import exercise as exercise_here
                result = exercise_here(name, home, job, task)
            elif app == "tools" and task in ("browser-chrome", "browser-msedge", "browser-voice-chrome",
                                             "browser-voice-msedge", "browser-topic-chrome", "browser-topic-msedge"):
                from benchmarks.browser_shortcut_lab import exercise as exercise_browser
                result = exercise_browser(name, home, job, task)
            elif app == "tools" and task in ("sudoku-chrome", "sudoku-msedge", "sudoku-voice-chrome",
                                             "sudoku-voice-msedge"):
                from benchmarks.sudoku_shortcut_lab import exercise as exercise_sudoku
                result = exercise_sudoku(name, home, job, task)
            elif app == "tools" and task in ("chrome", "msedge", "chrome-triple"):
                from benchmarks.tool_popup_lab import exercise as exercise_tools
                result = exercise_tools(name, home, job, task)
            elif app == "vlc":
                from benchmarks.vlc_lab import exercise_vlc
                result = exercise_vlc(name, home, job, task, audio)
            elif app == "audacity":
                from benchmarks.audacity_lab import exercise as exercise_audacity
                result = exercise_audacity(name, home, job, task, audio)
            elif app in ("code", "native", "custom"):
                layout = task.removeprefix("layout-") if task.startswith("layout-") else None
                if task.startswith("layout-categories-"):
                    layout = task.removeprefix("layout-categories-")
                if task.startswith("layout-fields-"):
                    layout = task.removeprefix("layout-fields-")
                if task.startswith("layout-chain-"):
                    layout = task.removeprefix("layout-chain-")
                if task == "layout-stop":
                    layout = "compact"
                if app == "code" and (task == "options" or task.startswith("options-")):
                    layout = task if task in ("options-baseline", "options-toolbar", "options-remap") else "options"
                result = code_menu_lab.measure(name, home, "nested" if app == "code" else app, exercise=run, layout=layout)
            else:
                check(app in ("pcb", "schematic"), "unknown app")
                result = kicad_lab.observe(name, home, False, schematic=app == "schematic", exercise=run)
        except Exception as exc:
            result = dict(error=type(exc).__name__, detail=str(exc)[:150] if isinstance(exc, (RuntimeError, ProbeError)) else "")
        with (home/"report.json").open("x") as out:
            json.dump(result, out)
        return
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.237.0") if "--installed" in sys.argv else None
        for arg in sys.argv[1:]:
            if arg != "--installed":
                app, _, task = arg.partition("/")
                print(json.dumps([arg, trial(app, task, package)]), flush=True)


DIALOGS = {"board": "Board Setup", "stats": "Board Statistics", "hotkeys": "Hotkey List",
           "preferences": "Preferences", "page": "Page Settings", "drc": "Design Rules Checker",
           "footprints": "Footprint Libraries", "symbollibs": "Symbol Libraries",
           "kicadpaths": "Configure Paths", "blocklibs": "Design Block Libraries",
           "footbrowser": "Footprint Library Browser", "symbolbrowser": "Symbol Library Browser",
           "schematicsetup": "Schematic Setup", "routersettings": "Interactive Router Settings",
           "ruleeditor": "Design Rule Editor", "zones": "Zone Manager",
           "erc": "Electrical Rules Checker", "bus": "Syntax Help", "fields": "Symbol Fields Table",
           "viewer": "3D Viewer", "simulator": "SPICE Simulator"}


def check_code(hwnd, pid, key, *, hidden=False, absent=()):
    # Separate observer with fixed labels on the blank, marked workbench.
    script = r"""
$ErrorActionPreference="Stop"
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
$settings=$false
$search=$false
$titles=@()
$debug=$false
$find=$false
$source=$false
$additional=$false
$problemActions=$false
$filter=$false
$outputActions=$false
$outputView=$false
foreach($node in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Automation]::ControlViewCondition)){
    $c=$node.Current
    if($c.ProcessId -ne PID_VALUE -or $c.IsPassword -or $c.IsOffscreen){continue}
    $type=$c.ControlType.ProgrammaticName.Split('.')[-1]
    if($type -eq 'TabItem' -and $c.Name -ceq 'Keyboard Shortcuts'){"bindings-tab"}
    if($type -eq 'Window' -and $c.Name -ceq 'Keyboard Shortcuts'){"bindings-modal"}
    if($type -eq 'TabItem' -and $c.Name -match '^Source Control \('){"scm-tab"}
    if($type -eq 'Pane' -and $c.ClassName.Split(' ') -contains 'monaco-workbench' -and
       $c.ClassName.Split(' ') -contains 'nopanel'){"nopanel"}
    if($type -eq 'TabItem' -and $c.Name -ceq 'Additional Views'){$additional=$true}
    if($type -eq 'ToolBar' -and $c.Name -ceq 'Problems actions'){$problemActions=$true}
    if($type -eq 'Edit' -and $c.Name -ceq 'Filter Problems'){$filter=$true}
    if($type -eq 'ToolBar' -and $c.Name -ceq 'Output actions'){$outputActions=$true}
    if($type -eq 'Document' -and $c.ClassName.Split(' ') -contains 'output-view'){$outputView=$true}
    if($type -eq 'Text' -and !$c.ClassName){$titles+=$c.Name}
    if($type -eq 'Button' -and $c.Name -ceq 'Run and Debug'){$debug=$true}
    if($type -eq 'Edit' -and $c.Name.StartsWith('Search: Type Search Term')){$find=$true}
    if($type -in 'List','ToolBar' -and $c.Name -ceq 'Source Control actions'){$source=$true}
    if($type -eq 'TreeItem' -and $c.ClassName.Split(' ') -contains 'selected' -and $c.Name.EndsWith(', group')){
        $category=$c.Name.Split(',')[0]
    }
    if($type -eq 'TreeItem' -and $category -and $c.Name -ceq $category){
        $parent=[System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($node)
        if($parent.Current.ClassName.Split(' ') -contains 'settings-editor-tree'){
            $seen=@{'Font'='codefont';'Text Editor'='codetext';'Window'='codewindow';'Workbench'='codebench';
                    'Minimap'='codeminimap';'Files'='codefiles';'Formatting'='codeformat';'Cursor'='codecursor'}[$category]
        }
    }
    if($type -eq 'Tree' -and $c.ClassName.Split(' ') -contains 'settings-editor-tree'){
        $viewport=$c.BoundingRectangle
    }
    if($viewport -and $c.ClassName.Split(' ') -contains 'setting-control-focus-target' -and
       !$c.BoundingRectangle.IsEmpty -and $viewport.Contains($c.BoundingRectangle)){
        if($category -ceq 'Font' -and $type -eq 'Spinner' -and $c.Name -ceq 'editor.fontSize'){"codefontsize"}
        if($category -ceq 'Font' -and $type -eq 'Edit' -and $c.Name -ceq 'editor.fontFamily'){"codefamily"}
        if($category -ceq 'Formatting' -and $type -eq 'CheckBox' -and $c.Name -ceq 'editor.formatOnSave'){"codefmtsave"}
        if($category -ceq 'Formatting' -and $type -eq 'CheckBox' -and $c.Name -ceq 'editor.formatOnPaste'){"codefmtpaste"}
        if($category -ceq 'Formatting' -and $type -eq 'CheckBox' -and $c.Name -ceq 'editor.formatOnType'){"codefmttype"}
        if($category -ceq 'Formatting' -and $type -eq 'ComboBox' -and $c.Name -ceq 'editor.formatOnSaveMode'){"codefmtmode"}
        if($category -ceq 'Files' -and $type -eq 'ComboBox' -and $c.Name -ceq 'files.autoSave'){"codeautosave"}
        if($category -ceq 'Files' -and $type -eq 'Spinner' -and $c.Name -ceq 'files.autoSaveDelay'){"codedelay"}
    }
    # VS Code exposes the search placeholder as Text in a fresh profile.
    if($type -eq 'Window' -and $c.Name -eq 'Settings'){$settings=$true}
    if($type -eq 'Group' -and $c.Name -ceq 'Settings' -and
       $c.ClassName.Split(' ') -contains 'settings-toc-wrapper'){$settings=$true}
    if($type -eq 'TabItem' -and $c.Name -ceq 'Settings' -and $c.ClassName.Split(' ') -contains 'active'){
        $settings=$node.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected
    }
    if($type -in 'Text','Edit' -and $c.Name -eq 'Search settings'){$search=$true}
    if($type -eq 'TabItem' -and $c.ClassName.Split(' ') -contains 'checked'){
        $selected=$node.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected
        if($selected){
            if($c.Name -match '^Explorer \('){"explorer"}
            if($c.Name -match '^Search \('){"find"}
            if($c.Name -match '^Extensions \('){"addons"}
            if($c.Name -match '^Source Control \('){"scm"}
            if($c.Name -match '^Run and Debug \('){"debug"}
            if($c.Name -match '^Output \('){"output"}
            if($c.Name -match '^Problems \('){"problems"}
        }
    }
    if($type -eq 'Edit'){
        if($c.Name -eq 'Type the name of a command to run.'){"palette"}
        if($c.Name.StartsWith('Search files by name')){"quick"}
        if($c.Name -match '^Showing [0-9]+ Keybindings'){"bindings"}
    }
}
if($settings -and $search){"codeprefs";$seen}
if($additional -and $problemActions -and $filter){"problems"}
if($additional -and $outputActions -and $outputView){"output"}
if(HIDDEN_VALUE){
    if($debug -and 'Run And Debug: Run' -cin $titles){"header-debug"}
    if($find -and 'Search' -cin $titles){"header-find"}
    if($source -and 'Source Control' -cin $titles){"header-scm"}
}
"""
    script = script.replace("HIDDEN_VALUE", "$true" if hidden else "$false")
    path = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    if hidden:
        key = "header-"+key
    # A cold Code process may expose the activity bar only after the first UIA
    # observer connects. Require a visible control before asserting absence.
    for _ in range(3 if absent else 1):
        response = subprocess.run([path,"-NoProfile","-NonInteractive","-Command",
                                   script.replace("WINDOW",str(hwnd)).replace("PID_VALUE",str(pid))],
                                  capture_output=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
        check(not response.returncode, "observer "+key)
        labels = response.stdout.decode("ascii").splitlines()
        check(set(absent).isdisjoint(labels), "unexpected active view")
        if key in labels:
            return
    raise RuntimeError("observer "+key)


def exercise(app, task, desk, name, pid, hwnd, *, audio, home):
    if app in ("pcb", "schematic") and task in ("tools", "voice-here"):
        from benchmarks.kicad_tree_lab import exercise_tools
        return exercise_tools(desk, name, pid, hwnd, app, home, spoken=task == "voice-here")
    import tkinter as tk
    from contextlib import nullcontext
    from threading import Event
    from benchmarks.installed_voice_lab import speech_only
    from benchmarks.voice_lab import chunks
    from skyfall.editors import DESTINATIONS
    from skyfall.interruption import ApprovalStop
    from skyfall.ollama import ProbeError
    from skyfall.panel import Panel
    from skyfall.voice import DEFAULTS, transcribe
    from skyfall.windows import compiled_helper

    program = "code" if app in ("code", "custom", "native") else "pcbnew" if app == "pcb" else "eeschema"
    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    if task in ("picked-reuse", "named-reuse", "field-ai", "chain-ai"):
        from skyfall.local import offline
        check(config["ollama"]["url"] == "http://127.0.0.1:11434" and offline(11434), "private daemon required")
    if task in ("named-page-ai", "picked-ai", "picked-reuse", "named-reuse", "field-ai", "chain-ai"):
        config["ollama"].update(panel_inventory=False, prepare_on_enable=False)
    boundary = (100, hwnd)
    popups = set()
    tables = {}
    if app in ("pcb", "schematic") and task.removeprefix("named-") in DIALOGS:
        folder = home / "KICAD_CONFIG_HOME" / "10.0"
        tables = {folder / name: (folder / name).read_bytes()
                  for name in ("fp-lib-table", "sym-lib-table", "design-block-lib-table")}

    def picked_input():
        # A non-input desktop cannot take foreground. Feed the actual new
        # popup handle to the production focus guard, keeping the tick fixed.
        if app in ("pcb", "schematic") and task in DIALOGS:
            lab.isolated(desk, name)
            candidates = [h for h, _ in lab.windows(desk, pid) if h != hwnd]
            if len(candidates) == 1:
                popups.add(candidates[0])
                return 100, candidates[0]
        return boundary
    rows = []
    model = None
    options = None
    with closing(Session(config, run)) as session:
        root = tk.Tk()
        panel = Panel(root, session)

        def wait():
            deadline = time.monotonic()+60
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.015)
            root.update()

        def result(expected):
            wait()
            actions = [row for row in run.events if row["event"] == "editor_navigation"]
            check(len(actions) == len(rows)+len(expected), "dispatch count "+task+" "+
                  str([(r["action"], r["status"]) for r in actions])+" "+panel.detail.cget("text"))
            for row, key in zip(actions[len(rows):], expected, strict=True):
                check(row["editor"] == program and row["action"] == key and row["status"] in ("opened","present"),
                      "wrong destination "+key+" "+row["status"])
                rows.append(key)
            lab.isolated(desk, name)
            if program == "code":
                from skyfall.editors import SIDEBAR
                check_code(hwnd, pid, rows[-1], hidden=task in ("layout-hidden", "layout-narrow")
                           and rows[-1] in SIDEBAR)
            else:
                others = [(h, t) for h, t in lab.windows(desk, pid) if h != hwnd]
                titles = [t for _, t in others]
                check(len(titles) == 1 and titles[0].endswith(DIALOGS[rows[-1]]), "wrong dialog")
                if task in DIALOGS:
                    check(popups == {others[0][0]}, "dialog focus was not observed")
                check(all(p.read_bytes() == data for p, data in tables.items()), "library table changed")
            check(not panel.work.pending and not panel.work.ticket, "unexpected authority")

        try:
            panel.ask_button.invoke()
            wait()
            named = task.startswith("named-")
            if not named:
                panel.attach(pid, hwnd)
                wait()
                check(panel.target_image == program+".exe", "unverified window")
            check(not panel.auto_open.get() and not panel.auto_sudoku.get() and not panel.allow_start.get()
                  and (named or not panel.sudoku_toggle.winfo_manager()), "unexpected grant")
            panel.text.set("Open settings then run a terminal")
            check(not panel.navigation_action(), "accepted unsafe sequence")
            # A hidden desktop cannot be foreground. Substitute only its input clock.
            with patch("skyfall.interruption.input_reader", return_value=picked_input):
                if app == "code" and (task == "options" or task.startswith("options-")):
                    from benchmarks.code_appearance_lab import exercise_options
                    options = exercise_options(task, home, desk, name, panel, wait, speech=audio)
                elif task in ("named-pages", "named-page-ai") and app in ("pcb", "schematic"):
                    from benchmarks.kicad_tree_lab import exercise_named
                    options = exercise_named(desk, name, pid, hwnd, panel, wait, app, run, ai=task == "named-page-ai")
                elif task in ("tree", "discover") and app in ("pcb", "schematic"):
                    from benchmarks.kicad_tree_lab import exercise_preferences
                    options = exercise_preferences(desk, name, pid, hwnd, panel, wait, app, run,
                                                   discover=task == "discover")
                elif task == "named-reuse":
                    from skyfall import goal_views
                    with compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        spoken_repeat = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                                    Event(), ask=True, browser="named")
                        check(spoken_repeat.text == "Now show me the files changed with Git then open Output",
                              "voice repeat mismatch")
                    panel.checkbox.invoke()
                    wait()
                    panel.text.set("In VS Code, show me the files changed with Git then show me unresolved compiler warnings")
                    check(panel.navigation_action() == "Open with AI", "initial request")
                    with foreground(desk, name, hwnd, root.winfo_id()):
                        panel.open_button.invoke()
                        result(["scm", "problems"])
                    model = session.router.row["selected_model"]
                    panel.checkbox.invoke()
                    wait()
                    check(not panel.ai.get(), "AI still enabled")
                    panel.text.set(spoken_repeat.text)
                    check(panel.navigation_action() == "Reuse views", "missing initial choices")
                    with (patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")),
                          foreground(desk, name, hwnd, root.winfo_id())):
                        panel.preview()
                        wait()
                        check(not panel.automatic_action(), "unexpected automatic grant")
                        panel.auto_toggle.invoke()
                        check(panel.automatic_action(), "speech repeat not armed")
                        panel.voice_draft(spoken_repeat, origin=(100, root.winfo_id()))
                        result(["scm", "output"])
                        panel.text.set("In VS Code, show me unresolved compiler warnings then open Search")
                        check(panel.navigation_action() == "Reuse views", "explicit name lost the verified choice")
                        panel.preview()
                        wait()
                        check(panel.automatic_action(), "explicit repeat lost opt-in")
                        panel.open_destination(automatic=True)
                        result(["problems", "find"])
                    panel.checkbox.invoke()
                    wait()
                    panel.text.set("In VS Code, show me the files changed with Git then show me the shortcut keys for commands")
                    check(not panel.automatic_action(), "unseen goal ran without review")
                    with (patch.object(goal_views, "_choose", wraps=goal_views._choose) as choose,
                          foreground(desk, name, hwnd, root.winfo_id())):
                        panel.open_button.invoke()
                        result(["scm", "bindings"])
                        check(choose.call_count == 1 and [p.phrase for p in choose.call_args.args[1]]
                              == ["the shortcut keys for commands"], "repeated inference")
                    check(not panel.work.pid and not panel.work.writable and not panel.work.check, "leaked target")
                    panel.text.set("In VS Code, show me the files changed with Git")
                    wait()
                    check(panel.navigation_action() == "Reuse views", "repeat not offered")
                    with (patch("skyfall.navigation.monotonic", return_value=panel.work.tool_context.created+121),
                          patch.object(session, "model_call", side_effect=AssertionError("expired inference")),
                          patch.object(panel.work, "navigate_named", side_effect=AssertionError("expired navigation"))):
                        panel.open_button.invoke()
                        wait()
                        check(panel.summary.cget("text") == "Follow-up expired", "stale repeat button")
                    options = dict(verified=rows, model=model, reused_with_ai_off=True, new_questions=1,
                                   expired_repeat_blocked=True, hands_free_voice=True)
                elif named:
                    from skyfall.voice import named_commands
                    panel.text.set("Open settings")
                    check(not panel.navigation_action(), "missing app")
                    with foreground(desk, name, hwnd, root.winfo_id()):
                        if task in SPEECH:
                            with compiled_helper(run, "SpeechBridge") as engine:
                                speech_only(engine)
                                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                                   Event(), ask=True, browser="named")
                            expected = ("Where are the footprint libraries in KiCad PCB Editor?" if task == "named-footprints"
                                        else "Show me my uncommitted changes in VS Code" if task == "named-scm"
                                        else named_commands()[SPEECH[task]])
                            check(draft.text == expected, "speech "+task)
                            panel.auto_toggle.invoke()
                            panel.voice_draft(draft)
                            result([task.removeprefix("named-")])
                        elif task == "named-views":
                            panel.text.set("Open Search in VS Code then Problems")
                            panel.preview()
                            check(not panel.busy and not panel.work.pid, "preview attached")
                            panel.open_button.invoke()
                            result(["find","problems"])
                        elif task == "named-ai":
                            panel.checkbox.invoke()
                            wait()
                            panel.text.set("Where can I change the keys for commands in VS Code?")
                            check(panel.navigation_action() == "Open with AI", "no AI route")
                            panel.open_button.invoke()
                            result(["bindings"])
                            model = session.router.row["selected_model"]
                        else:
                            raise RuntimeError("unknown named trial")
                    check(not panel.work.pid and not panel.work.writable and not panel.work.check, "leaked target")
                elif task.startswith("layout-"):
                    def request(text):
                        panel.text.set(text)
                        check(panel.navigation_action() == "Open", "unknown command")
                        panel.open_button.invoke()
                        wait()

                    def events():
                        return [r for r in run.events if r["event"] == "editor_navigation"]

                    if task.startswith("layout-chain-"):
                        settings = home/"profile/User/settings.json"
                        before = json.loads(settings.read_text(encoding="utf-8-sig"))
                        request("Open Editor Font Size then Editor Font Family")
                        result(["codefontsize", "codefamily"])
                        request("Open Editor Font Size then Auto Save Delay")
                        result(["codefontsize", "codedelay"])
                        request("Open Format On Save then Format On Paste then Format On Type")
                        result(["codefmtsave", "codefmtpaste", "codefmttype"])
                        # Inject an obsolete predecessor into the actual helper request.
                        # The only active section is Font. No Files selection is allowed.
                        from skyfall import nav_process
                        dispatch = nav_process.run

                        def stale(args, **kwargs):
                            if args[4] == "codedelay":
                                check(args[6] == "codefontsize", "missing predecessor")
                                args = [*args[:6], "codefmtsave", *args[7:]]
                            return dispatch(args, **kwargs)

                        with patch.object(nav_process, "run", side_effect=stale):
                            request("Open Editor Font Size then Auto Save Delay")
                        check([r["status"] for r in events()[-2:]] == ["opened", "changed"], "stale route")
                        check_code(hwnd, pid, "codefontsize")
                        after = json.loads(settings.read_text(encoding="utf-8-sig"))
                        check(after == before or (before.get("extensions.autoUpdate") is False and
                              after == dict(before, **{"extensions.autoUpdate": "off"})), "settings changed")
                        check(not session.router, "unexpected inference")
                        return dict(verified=rows, unchanged=True, stale="changed")
                    if task.startswith("layout-fields-"):
                        settings = home/"profile/User/settings.json"
                        baseline = json.loads(settings.read_text(encoding="utf-8-sig"))
                        for title, key in (
                                ("Editor Font Size", "codefontsize"),
                                ("Editor Font Family", "codefamily"),
                                ("Format On Save", "codefmtsave"),
                                ("Format On Paste", "codefmtpaste"),
                                ("Format On Type", "codefmttype"),
                                ("Format On Save Mode", "codefmtmode"),
                                ("Auto Save", "codeautosave"),
                                ("Auto Save Delay", "codedelay"),
                        ):
                            request("Where can I change the "+title+" in VS Code?")
                            result([key])
                            if key == "codedelay":
                                request("Open Auto Save Delay")
                                check(events()[-1]["status"] == "present", "repeat moved the page")
                                result([key])
                            after = json.loads(settings.read_text(encoding="utf-8-sig"))
                            check(after == baseline or (baseline.get("extensions.autoUpdate") is False and
                                  after == dict(baseline, **{"extensions.autoUpdate": "off"})), "settings changed")
                        check(not session.router, "unexpected inference")
                        return dict(verified=rows, unchanged=True)
                    if task.startswith("layout-categories-"):
                        for title, key in (("Font", "codefont"), ("Formatting", "codeformat"),
                                           ("Minimap", "codeminimap"), ("Cursor", "codecursor"),
                                           ("Files", "codefiles"), ("Text Editor", "codetext"),
                                           ("Workbench", "codebench"), ("Window", "codewindow")):
                            for status in ("opened", "present"):
                                request("Open "+title+" Settings")
                                result([key])
                                check(events()[-1]["status"] == status, "wrong category "+key)
                        check(not session.router, "unexpected inference")
                        return dict(verified=rows, no_toggle=True)
                    if task in ("layout-tabs", "layout-single", "layout-none"):
                        for title, key in (("Settings", "codeprefs"), ("Keyboard Shortcuts", "bindings"),
                                           ("Settings", "codeprefs")):
                            for status in ("opened", "present"):
                                request("Open "+title)
                                result([key])
                                check(events()[-1]["status"] == status, "wrong active editor")
                        check(not session.router, "unexpected inference")
                        return dict(verified=rows, no_toggle=True)
                    if task == "layout-minimal":
                        request("Open Search then Problems")
                        check([r["status"] for r in events()] == ["layout"], "unverified alternative")
                        return dict(stopped="layout")
                    if task == "layout-stop":
                        # Simulate physical input at the second click-through
                        # pointer (View) on this inactive desktop. Do not change
                        # OS input or substitute the native cancellation event.
                        seen = set()
                        flags = 0x80000 | 0x08000000 | 0x20

                        @lab.visit
                        def observe(window, _):
                            if (lab.user.IsWindowVisible(window)
                                    and lab.user.GetWindowLongW(window, -20) & flags == flags):
                                seen.add(window)
                            return True

                        def sample():
                            lab.isolated(desk, name)
                            check(lab.user.EnumDesktopWindows(desk, observe, 0), "layer check")
                            return (101, hwnd) if len(seen) >= 2 else boundary

                        config["safety"]["max_batch"] = 2
                        request("Open Problems")
                        check([r["status"] for r in events()] == ["budget"], "missing preflight")
                        config["safety"]["max_batch"] = 8
                        check_code(hwnd, pid, "nopanel")
                        check(sample() == boundary and not seen, "other overlays")
                        with patch("skyfall.interruption.input_reader", return_value=sample):
                            request("Open Problems then Output")
                        check(panel.stop.is_set() and len(seen) == 2 and len(events()) == 2 and
                              events()[1]["action"] == "problems" and events()[1]["status"] == "submenu",
                              "missed stop "+str((len(seen),events())))
                        check_code(hwnd, pid, "nopanel")
                        check(not panel.work.app_replay and not session.router, "unverified replay")
                        return dict(stopped="submenu", layers=len(seen), panel_opened=False)
                    if task in ("layout-narrow", "layout-compact"):
                        narrow = task.startswith("layout-narrow")
                        config["safety"]["max_batch"] = 2
                        request("Open Search" if narrow else "Open Problems")
                        check([r["status"] for r in events()] == ["budget"], "unexpected actions "+str(events()))
                        rows.append("budget")
                        config["safety"]["max_batch"] = 8
                        request("Open Search")
                        result(["find"])
                        request("Open Problems")
                        result(["problems"])
                        request("Open Problems")
                        result(["problems"])
                        check(events()[-1]["status"] == "present", "reopened panel")
                        request("Open Output")
                        result(["output"])
                        request("Open Output then Keyboard Shortcuts")
                        result(["output","bindings"])
                        check(events()[-2]["status"] == "present", "output toggled")
                        via = [r["action"] for r in events() if r.get("via") == "overflow"]
                        expected = ["find","problems","output","bindings"] if narrow else ["problems","bindings"]
                        check(via == expected, "overflow "+str(via))
                        check(not session.router, "model call")
                        return dict(verified=rows[1:], via_overflow=via, budget_checked=True, no_toggle=True)
                    if task == "layout-remap":
                        request("Open Problems then Output then Keyboard Shortcuts")
                        result(["problems", "output", "bindings"])
                    else:
                        config["safety"]["max_batch"] = 1
                        request("Open Search")
                        check([r["status"] for r in events()] == ["budget"], "missing menu budget")
                        rows.append("budget")
                        config["safety"]["max_batch"] = 8
                        request("Open Search then Explorer then Source Control then Run and Debug")
                        result(["find", "explorer", "scm", "debug"])
                        request("Open Run and Debug")
                        result(["debug"])
                        check(events()[-1]["status"] == "present", "view toggled")
                        request("Open Extensions then Problems then Output then Search")
                        result(["addons", "problems", "output", "find"])
                        via = [r["action"] for r in events() if r.get("via") == "view"]
                        expected = ["find","explorer","scm","debug","addons","find"] if task == "layout-hidden" else ["find"]
                        check(via == expected, "wrong recovery "+str(via))
                        check(not session.router, "model call")
                        return dict(verified=rows[1:], via_view=via, budget_checked=True, no_toggle=True)
                elif task == "views":
                    stop = ApprovalStop()
                    original = run.emit

                    def interrupt(row):
                        original(row)
                        if row["event"] == "editor_navigation":
                            stop.set()

                    with patch.object(run, "emit", side_effect=interrupt):
                        try:
                            panel.work.navigate("Open Explorer then Search", boundary=boundary, stop=stop)
                        except ProbeError as exc:
                            check(str(exc) == "tabs_cancelled", "wrong stop")
                        else:
                            raise RuntimeError("continued through cancellation")
                    result(["explorer"])
                    panel.text.set("Open Explorer then Search then Source Control then Run and Debug")
                    panel.preview()
                    wait()
                    check(not panel.auto_open.get() and len([e for e in run.events if e["event"] == "editor_navigation"]) == 1,
                          "preview changed the workbench")
                    panel.open_button.invoke()
                    result(["explorer", "find", "scm", "debug"])
                    panel.text.set("Open Extensions then Output")
                    panel.open_button.invoke()
                    result(["addons", "output"])
                elif task in ("field-ai", "chain-ai"):
                    settings = home/"profile/User/settings.json"
                    before = json.loads(settings.read_text(encoding="utf-8-sig"))
                    panel.checkbox.invoke()
                    wait()
                    with patch.object(session, "model_call", wraps=session.model_call) as infer:
                        cases = [
                            ("Where can I make the editor text easier to read in VS Code?", ["codefontsize"]),
                            ("Show me the delay for automatically saving edits", ["codedelay"])]
                        if task == "chain-ai":
                            cases = [("In VS Code, show me larger editor text then show me the delay for automatically saving edits",
                                      ["codefontsize", "codedelay"])]
                        for text, keys in cases:
                            panel.text.set(text)
                            check(panel.navigation_action() == "Open with AI", "no field route "+str(keys))
                            panel.open_button.invoke()
                            result(keys)
                            with patch.object(session, "model_call", side_effect=AssertionError("repeat inference")):
                                panel.open_button.invoke()
                                result(keys)
                            check("Reused the verified route" in panel.detail.cget("text"), "missing replay")
                        check(infer.call_count == len(cases), "unexpected inference count")
                    after = json.loads(settings.read_text(encoding="utf-8-sig"))
                    check(after == before or (before.get("extensions.autoUpdate") is False and
                          after == dict(before, **{"extensions.autoUpdate": "off"})), "settings changed")
                    return dict(verified=rows, model=session.router.row["selected_model"], inferences=infer.call_count)
                elif task in ("picked-ai", "picked-reuse"):
                    panel.text.set("Show me files with pending edits then show me unresolved compiler warnings")
                    check(not panel.navigation_action(), "implicit AI")
                    panel.checkbox.invoke()
                    wait()
                    check(panel.navigation_action() == "Open with AI", "picked scope unavailable")
                    panel.preview()
                    wait()
                    check(not session.router and not rows and not panel.auto_open.get() and
                          panel.summary.cget("text") == "Navigation preview", "preview acted")
                    panel.open_button.invoke()
                    result(["scm", "problems"])
                    model = session.router.row["selected_model"]
                    with patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")):
                        panel.open_button.invoke()
                        result(["scm", "problems"])
                    check("Reused the verified route" in panel.detail.cget("text"), "missing replay")
                    if task == "picked-reuse":
                        from skyfall import goal_views
                        with patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")):
                            panel.text.set("Show me files with pending edits then open Output")
                            panel.open_button.invoke()
                            result(["scm", "output"])
                        with patch.object(goal_views, "_choose", wraps=goal_views._choose) as choose:
                            panel.text.set("Show me files with pending edits then show me the shortcut keys for commands")
                            panel.open_button.invoke()
                            result(["scm", "bindings"])
                            check(choose.call_count == 1 and [p.phrase for p in choose.call_args.args[1]]
                                  == ["the shortcut keys for commands"], "repeated inference")
                        options = dict(verified=rows, model=model, reused_with_fixed=True, new_questions=1)
                    panel.checkbox.invoke()
                    check(not panel.work.view_meanings and not panel.navigation_action(), "stale AI scope")
                elif task == "dock":
                    panel.text.set("Open Keyboard Shortcuts")
                    panel.open_button.invoke()
                    result(["bindings"])
                    check_code(hwnd, pid, "bindings-modal")
                    panel.text.set("Open Source Control")
                    panel.open_button.invoke()
                    result(["scm"])
                    check_code(hwnd, pid, "bindings-tab", absent=("bindings-modal",))
                    check(any(row.get("via") == "dock" for row in run.events), "missing recovery")
                elif task == "ai":
                    panel.checkbox.invoke()
                    wait()
                    panel.text.set("Where can I change the keys for commands in VS Code?")
                    check(panel.navigation_action() == "Open with AI", "no AI route")
                    panel.open_button.invoke()
                    result(["bindings"])
                    model = session.router.row["selected_model"]
                elif task in SPEECH:
                    with compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                           ask=True, browser=panel.target_image)
                        check(draft.text and draft.text.casefold() == SPEECH[task], "speech "+task)
                    panel.voice_draft(draft)
                    check(not panel.busy and not panel.auto_open.get() and panel.open_button.winfo_manager(), "auto grant")
                    panel.auto_toggle.invoke()
                    panel.voice_draft(draft)
                    result([task])
                else:
                    panel.text.set("Open "+DESTINATIONS[program][task].title)
                    check(panel.navigation_action() == "Open", "request unavailable")
                    panel.open_button.invoke()
                    result([task])
            check(task in ("ai", "named-ai", "picked-ai", "picked-reuse", "named-reuse") or not session.router, "unexpected inference")
            panel.attach(None)
            wait()
            check(not panel.auto_open.get() and not panel.open_button.winfo_manager(), "stale permission")
        finally:
            panel.close()
    run.finish(False)
    return options if options is not None else dict(verified=rows, model=model)


if __name__ == "__main__":
    main()
