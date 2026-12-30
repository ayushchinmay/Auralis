"""Inspect only the blank, disposable KiCad preferences dialog on an inactive desktop."""
import os
from contextlib import closing, nullcontext
from pathlib import Path
import subprocess
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall import named_window
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper


def inspect(desk, name, pid, hwnd):
    lab.isolated(desk, name)
    check((hwnd, "Preferences") in lab.windows(desk, pid), "wrong KiCad dialog")
    script = r"""
$ErrorActionPreference="Stop"
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
if ($root.Current.ProcessId -ne PID_VALUE -or $root.Current.Name -cne 'Preferences') {throw "dialog"}

Add-Type -AssemblyName Accessibility
Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using Accessibility;
public class ReadTree {
 [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint obj, ref Guid iid,[MarshalAs(UnmanagedType.Interface)] out IAccessible tree);
 [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h,uint msg,IntPtr w,IntPtr l,uint flags,uint limit,out IntPtr res);
 static IntPtr Read(IntPtr h,uint msg,IntPtr w,IntPtr l) {
  IntPtr result;
  if(SendMessageTimeout(h,msg,w,l,2,400,out result)==IntPtr.Zero) throw new Exception();
  return result;
 }
 public static void Inspect(IntPtr h) {
  Guid g=typeof(IAccessible).GUID;
  IAccessible tree;
  int hr=AccessibleObjectFromWindow(h,0xfffffffc,ref g,out tree);
  if(hr!=0 || (int)tree.get_accRole(0)!=35)throw new Exception();
  IntPtr selected=Read(h,0x110a,(IntPtr)9,IntPtr.Zero);
  for(int depth=0; selected!=IntPtr.Zero && depth<3; ++depth){
   int id=(int)Read(h,0x112b,selected,IntPtr.Zero);
   if((int)tree.get_accRole(id)!=36 || ((int)tree.get_accState(id)&0x20018001)!=0) throw new Exception();
   if(depth==0 && ((int)tree.get_accState(id)&2)==0) throw new Exception();
   var label=tree.get_accName(id);
   if(Array.IndexOf(new[]{"Schematic Editor","PCB Editor","Colors","Display Options","Hotkeys",
        "Common","Editing Options","Grids","Toolbars","Simulator","Field Name Templates"},label)<0) throw new Exception();
   Console.WriteLine(label);
   selected=Read(h,0x110a,(IntPtr)3,selected);
  }
 }
}
"@
$match = [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ClassNameProperty, 'SysTreeView32')
$t=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$match)
# Observe the left column independently of the helper's native parent checks.
$bounds=$root.Current.BoundingRectangle
$nav=@($t | Where-Object { -not $_.Current.IsOffscreen -and
 $_.Current.BoundingRectangle.Left -lt $bounds.Left + $bounds.Width * 0.15 })
if ($nav.Count -ne 1 -or $nav[0].Current.ProcessId -ne PID_VALUE -or $nav[0].Current.IsPassword) {throw "wrong tree"}
[ReadTree]::Inspect([IntPtr]$nav[0].Current.NativeWindowHandle)
"""
    path = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    response = subprocess.run([path, "-NoProfile", "-NonInteractive", "-Command",
                               script.replace("WINDOW",str(hwnd)).replace("PID_VALUE",str(pid))],
                              capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    check(response.returncode == 0, "preferences observer failed")
    return response.stdout.decode("ascii").splitlines()


def exercise_tools(desk, name, pid, editor, app, home, *, spoken=False):
    """Run one approved shortcut turn from kicad_lab.observe's blank editor."""
    import tkinter as tk
    from benchmarks.voice_shortcut_lab import Shortcut
    from skyfall import here_commands, interruption, launch, navigation, panel as ui, quick_voice, voice, voice_popup
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.session import Session
    from skyfall.tool_popup import ToolPopup

    lab.isolated(desk, name)
    program, label, action, leaf, parent = {
        "pcb": ("pcbnew", "Grid settings", "prefgrids", "Grids", "PCB Editor"),
        "schematic": ("eeschema", "Field name templates", "preffields", "Field Name Templates", "Schematic Editor"),
    }[app]
    dialog_title = "Hotkey List" if spoken else "Preferences"
    if spoken:
        label, action = "Hotkey list", "hotkeys"
    original = dict(lab.windows(desk, pid))
    check(home.name == name and home.parent.parent == Path("artifacts/runs").resolve()
          and set(original) == {editor} and parent in original[editor], "blank KiCad fixture required")
    config_dir = home / "KICAD_CONFIG_HOME" / "10.0"
    settings = {config_dir / file: (config_dir / file).read_bytes()
                for file in ("kicad.json", "kicad_common.json", program + ".json",
                             "fp-lib-table", "sym-lib-table", "design-block-lib-table")}
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False,
                            prepare_after_idle=False, prepare_on_voice=False, prepare_on_quick_bar=False)
    config["overlay"]["task_badge"] = False
    run = Run(home)
    desktop, key = named_window.Desktop(), Shortcut()
    tick, foreground = 100, editor
    transfers, errors, clicks = [], [], []

    def modal():
        lab.isolated(desk, name)
        dialogs = [h for h, title in lab.windows(desk, pid) if title == dialog_title]
        check(len(dialogs) <= 1, "extra editor dialog")
        return dialogs[0] if dialogs else None

    def sample():
        # An inactive desktop cannot be foreground. Once the controller gives
        # focus back to the editor, report its real modal to the input guard.
        dialog = modal() if transfers else None
        return tick, dialog if dialog and desktop.enabled(dialog) else foreground

    def prompt(hwnd):
        nonlocal foreground
        lab.isolated(desk, name)
        popup = panel.shortcut_popup
        check(isinstance(popup, voice_popup.VoicePopup if spoken else ToolPopup)
              and popup.visible() and popup.hwnd() == hwnd
              and hwnd in dict(lab.windows(desk, os.getpid())), "wrong command bar")
        popup.win.focus_force()
        foreground = hwnd
        return True

    def activate(hwnd):
        nonlocal foreground
        lab.isolated(desk, name)
        check(hwnd == editor and not transfers and dict(lab.windows(desk, pid)) == original, "wrong handoff")
        transfers.append(hwnd)
        foreground = hwnd
        return True

    def pump(until=lambda: True):
        deadline = monotonic() + 40
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, "Shortcut timeout " + panel.summary.cget("text"))
            sleep(.01)

    def actions():
        return [(e.get("editor"), e.get("action"), e["status"]) for e in run.events
                if e["event"] in ("application", "browser_navigation", "editor_navigation")]

    def heard(*args, **opts):
        # Only replace the recognizer. Keep the actual foreground lease,
        # prompt, approval boundary, editor helper and modal verification.
        lab.isolated(desk, name)
        check(spoken and opts["approved"] and opts["here_app"] == program
              and opts["browser"] == "named" and opts["origin"] == (tick, foreground)
              and not opts["stop"].is_set(), "wrong voice grant")
        words = voice.vocabulary(False, ask=True, browser="named", here_app=program)
        draft = words["open hotkey list here"]
        check(here_commands.for_window(program, draft) == ((program, action),), "wrong spoken route")
        opts["update"]("listening")
        return voice.Draft(draft, "draft", 700, 10, True)

    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=sample),
          patch.object(quick_voice, "VoiceShortcut", return_value=key),
          patch.object(quick_voice, "bring_forward", side_effect=prompt),
          patch.object(quick_voice, "ready_for_voice", return_value=True),
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(session, "model_call", side_effect=AssertionError("unexpected model")) as infer,
          patch.object(session, "prepare_model", side_effect=AssertionError("unexpected prewarm")) as prepare,
          patch.object(voice, "microphone", side_effect=AssertionError("unexpected audio")) as device,
          patch.object(ui, "listen", side_effect=heard if spoken else AssertionError("unexpected speech")) as listen,
          patch.object(launch, "start", side_effect=AssertionError("unexpected launch")) as start,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected process")) as spawn):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        panel = ui.Panel(root, session, start_in_ask=True)
        try:
            decoy = tk.Toplevel(root)
            decoy.title(parent)
            tk.Button(decoy, text=label, command=lambda: clicks.append(True)).pack()
            pump()
            if spoken:
                panel.offer_voice()
                panel.shortcut_toggle.invoke()
            else:
                panel.tool_toggle.invoke()
            check(key.active and panel.shortcut_kind == ("voice" if spoken else "type") and not panel.ai.get()
                  and not panel.auto_open.get() and not panel.allow_start.get(), "shortcut permissions")
            root.iconify()
            pump()
            decoy.focus_force()
            foreground, = [h for h, title in lab.windows(desk, os.getpid()) if title == parent]
            if not spoken:
                key.posted = foreground
                pump(lambda: key.posted is None)
                check(not panel.shortcut_popup and not panel.busy and not transfers, "accepted a lookalike")
            foreground = editor
            key.posted = editor
            pump(lambda: key.posted is None and panel.shortcut_release is None)
            popup, target = panel.shortcut_popup, panel.shortcut_target
            check(popup and foreground == popup.hwnd() and target
                  and (target.app, target.pid, target.handle) == (program, pid, editor), "wrong capture")
            if spoken:
                pump(lambda: popup._stage == "review" or not panel.busy)
                check(popup._stage == "review" and popup._open.winfo_viewable()
                      and popup._detail.cget("text") == navigation.LABELS[action]
                      and panel.shortcut_target is target, "wrong voice review")
                check(not transfers and not actions() and not modal(), "acted before approval")
                tick += 1
                popup._open.invoke()
            else:
                check(root.focus_get() == popup.entry, "wrong entry focus")
                popup.entry.insert(0, label)
                tick += 1
                pump()
                check(popup._selected == 0 and [r.cget("text") for r in popup.rows if r.winfo_ismapped()] == [label],
                      "wrong tool selection")
                popup.entry.event_generate("<KeyPress-Return>")
                pump()
                check(not transfers and not actions() and not modal(), "acted before release")
                tick += 1
                popup.entry.event_generate("<KeyRelease-Return>")
            pump(lambda: not panel.busy)
            dialog = modal()
            if actions() != [(program, action, "opened")]:
                selected = inspect(desk, name, pid, dialog) if dialog and not spoken else None
                raise RuntimeError(f"KiCad {actions()} selected {selected} " + panel.summary.cget("text"))
            check(transfers == [editor] and dialog and sample() == (tick, dialog)
                  and desktop.owner(dialog, 4) == editor and not desktop.enabled(editor)
                  and dict(lab.windows(desk, pid)) == {**original, dialog: dialog_title}, "wrong modal")
            if spoken:
                listen.assert_called_once()
            else:
                listen.assert_not_called()
                check(inspect(desk, name, pid, dialog) == [leaf, parent], "wrong preferences path")
            check(not clicks and not panel.shortcut_popup and not panel.shortcut_target and root.state() == "iconic"
                  and not panel.work.pid and not panel.work.ticket and not session.router, "unexpected authority")
            for blocked in (infer, prepare, device, start, spawn):
                blocked.assert_not_called()
            # KiCad 10 can rewrite the blank profile's float32 default as a
            # shorter decimal when opening Preferences, without pressing OK.
            # Require byte equality everywhere else, including library tables.
            normalized = False
            for path, data in settings.items():
                current = path.read_bytes()
                if current != data:
                    before = b'"hicontrast_dimming_factor": 0.800000011920929,'
                    after = b'"hicontrast_dimming_factor": 0.8,'
                    check(path.name == "kicad_common.json" and data.count(before) == 1
                          and current == data.replace(before, after), "KiCad settings changed")
                    normalized = True
            check(not any(home.rglob("*.kicad_*")), "unexpected project file")
        finally:
            panel.close()
    check(not key.active, "shortcut survived close")
    run.finish(False)
    result = dict(editor=program, verified=[action], path=["Help", "List Hotkeys"] if spoken else [parent, leaf],
                  typed=not spoken, modal=True, model_calls=0, microphone=False, launches=0, project_files=0,
                  libraries_unchanged=True, default_float_normalized=normalized)
    if spoken:
        result.update(synthetic_draft=True, same_window=True, explicit_approval=True, decoy_untouched=True)
    else:
        result.update(decoy_rejected=True)
    return result


def exercise_named(desk, name, pid, editor, panel, wait, app, run, *, ai=False):
    """Start at Ask with no connection. Check the real selection in a separate process."""
    lab.isolated(desk, name)
    parent = "PCB Editor" if app == "pcb" else "Schematic Editor"
    spoken = "key cad p c b editor" if app == "pcb" else "key cad schematic"
    desktop = named_window.Desktop()
    origin = panel.root.winfo_id()
    transfers, checks = [], []

    def modal():
        lab.isolated(desk, name)
        choices = [h for h, title in lab.windows(desk, pid) if title == "Preferences"]
        check(len(choices) <= 1, "extra dialog")
        return choices[0] if choices else None

    def activate(hwnd):
        check(not transfers and hwnd == (modal() or editor), "wrong focus")
        transfers.append(hwnd)
        return True

    def sample():
        if not transfers:
            return 120, origin
        hwnd = modal()
        return 120, hwnd if hwnd and desktop.enabled(hwnd) else editor

    def request(command, path, voice=None, *, status="opened", inferred=False):
        transfers.clear()
        previous = modal()
        start = len(run.events)
        panel.text.set(command)
        panel.preview()
        expected = "Open with AI" if inferred else "Open"
        check(panel.navigation_action() == expected and not panel.busy and not transfers, "preview failed")
        if voice:
            panel.voice_draft(voice)
        else:
            panel.open_button.invoke()
        wait()
        rows = [row["status"] for row in run.events[start:] if row["event"] == "editor_navigation"]
        dialog = modal()
        if rows != [status]:
            current = inspect(desk, name, pid, dialog) if dialog else []
            raise RuntimeError(f"{command}: {rows} {current} "+panel.summary.cget("text"))
        check(dialog and (not previous or previous == dialog) and transfers == [previous or editor], "focus changed")
        check(inspect(desk, name, pid, dialog) == path, "wrong branch "+command)
        check(not panel.work.pid and not panel.work.check and panel.work.app_replay, "connection or replay")
        checks.append(path[0])

    desktop.activate = activate
    with (patch.object(named_window,"Desktop",return_value=desktop),
          patch("skyfall.interruption.input_reader",return_value=sample),
          patch.object(panel.session, "model_call", wraps=panel.session.model_call) as calls):
        if ai:
            panel.checkbox.invoke()
            wait()
            request("In KiCad " + parent + ", show me where to adjust the spacing between grid lines",
                    ["Grids", parent], inferred=True)
            model = panel.session.router.row["selected_model"]
            replay = panel.work.app_replay
            panel.checkbox.invoke()
            wait()
            check(not panel.session.router and calls.call_count == 1, "model still in use")
            calls.side_effect = AssertionError("unexpected replay inference")
            request(replay, ["Grids", parent], status="present")
            check(calls.call_count == 1, "replay inference")
            panel.text.set("")
            return dict(editor=app, pages=checks, reused=True, model_calls=1, model=model)
        calls.side_effect = AssertionError("unexpected model")
        words = "where can i change colors in " + spoken
        with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
            speech_only(engine)
            audio = synthesize(speaker, words, "Zira")
            voice = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        suffix = " in KiCad " + parent
        check(voice.text == "Where can I change colors" + suffix + "?", "wrong speech")
        panel.voice_draft(voice)
        check(not panel.busy and not transfers and not modal(), "acted during preview")
        with patch.dict(panel.session.config["safety"], max_batch=3):
            panel.open_button.invoke()
            wait()
            check(not transfers and not modal() and not panel.work.app_replay, "over budget")
        panel.auto_toggle.invoke()
        request(voice.text, ["Colors", parent], voice)
        request(panel.work.app_replay, ["Colors", parent], status="present")
        request("Where can I customize the toolbar" + suffix + "?", ["Toolbars", parent])
        request("Where can I change the grid spacing" + suffix + "?", ["Grids", parent])
        request("Open editing options" + suffix, ["Editing Options", parent])
        request("Open display options" + suffix, ["Display Options", parent])
        if app == "schematic":
            request("Open field name templates" + suffix, ["Field Name Templates", parent])
            request("Open simulator settings" + suffix, ["Simulator", parent])
        request("Where can I change keyboard shortcuts" + suffix + "?", ["Hotkeys"])
        request("Open common preferences" + suffix, ["Common"])
        check(not calls.called and not panel.work.ticket and not panel.session.router, "unexpected authority")
        panel.text.set("")
    return dict(editor=app, pages=checks, reused=True, over_budget_blocked=True, speech=True, model_calls=0)


def exercise_preferences(desk, name, pid, editor, panel, wait, app, run, *, discover=False):
    lab.isolated(desk, name)
    parent = "PCB Editor" if app == "pcb" else "Schematic Editor"
    desktop = named_window.Desktop()
    timings = []

    def modal():
        lab.isolated(desk, name)
        windows = [h for h, title in lab.windows(desk, pid) if title == "Preferences"]
        check(len(windows) <= 1, "ambiguous preferences")
        return windows[0] if windows else None

    def sample():
        hwnd = modal()
        return (100, hwnd if hwnd and desktop.enabled(hwnd) else editor)

    def open_page(text, status, voice=None):
        panel.text.set(text)
        panel.preview()
        check(panel.navigation_action() == "Open page" and not panel.busy, "tree preview")
        start = len(run.events)
        start_time = monotonic()
        if voice:
            panel.voice_draft(voice)
        else:
            panel.open_button.invoke()
        wait()
        timings.append(round((monotonic() - start_time) * 1000))
        events = [e["status"] for e in run.events[start:] if e["event"] == "tree_navigation"]
        check(events == [status], f"expected {status}, got {events} {panel.summary.cget('text')}")
        check(modal() and panel.work.handle in (editor,modal()), "unexpected target")
        return inspect(desk, name, pid, modal())

    desktop.activate = lambda target: False
    with (patch.object(named_window, "Desktop", return_value=desktop),
          patch("skyfall.interruption.input_reader", return_value=sample)):
        check(panel.work.handle == editor and not modal(), "expected editor")
        phrase = "where can i change keyboard shortcuts" if discover else "where are the color settings"
        with compiled_helper(run, "SpeechSample") as speaker, compiled_helper(run, "SpeechBridge") as engine:
            speech_only(engine)
            audio = synthesize(speaker, phrase, "Zira")
            voice = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser=panel.target_image)
        check(voice.text and voice.text.lower().rstrip("?") == phrase, "voice did not match the command")
        panel.voice_draft(voice)
        check(not panel.busy and not modal(), "preview acted")
        panel.auto_toggle.invoke()
        if discover:
            with patch.object(panel.session, "model_call", side_effect=AssertionError("unexpected inference")) as calls:
                check(open_page(voice.text, "opened", voice) == ["Hotkeys"], "wrong shortcut page")
                dialog = modal()
                check(open_page(voice.text, "present") == ["Hotkeys"] and modal() == dialog,
                      "repeat changed the selected page or opened another dialog")
                panel.attach(pid, dialog)
                wait()
                check(open_page("Find the Colors page in settings", "ambiguous") == ["Hotkeys"]
                      and modal() == dialog, "ambiguous search changed the selection")
                check(not calls.called and not panel.work.ticket and not panel.session.router, "unexpected authority")
                check(not any(word in str(run.events).lower() for word in (phrase, "hotkeys", "colors")),
                      "page label in audit")
            return dict(editor=app, preferences=True, voice=True, ms=timings, model_calls=0,
                        verified=["hotkeys", "repeat", "ambiguous colors"], selection_preserved=True)
        check(open_page(voice.text, "opened", voice) == ["Colors", parent], "wrong color page")
        check(open_page("Open color settings", "present") == ["Colors", parent], "repeat selection")
        panel.attach(pid, modal())
        wait()
        check(open_page("Open display options", "opened") == ["Display Options", parent], "wrong display page")
        other = "Schematic Editor" if app == "pcb" else "PCB Editor"
        check(open_page("Open the Colors page under " + other, "opened") == ["Colors", other], "wrong branch")
        check(not panel.work.ticket and not panel.session.router, "unexpected authority")
    return dict(editor=app, preferences=True, voice=True, ms=timings,
                verified=["colors", "repeat", "display options", "other colors"])
