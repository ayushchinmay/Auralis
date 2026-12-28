"""Inspect only the blank, disposable KiCad preferences dialog on an inactive desktop."""
import os
from contextlib import nullcontext
from pathlib import Path
import subprocess
from threading import Event
from time import monotonic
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
