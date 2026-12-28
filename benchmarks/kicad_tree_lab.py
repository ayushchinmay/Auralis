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
   if(Array.IndexOf(new[]{"Schematic Editor","PCB Editor","Colors","Display Options","Hotkeys"},label)<0) throw new Exception();
   Console.WriteLine(label);
   selected=Read(h,0x110a,(IntPtr)3,selected);
  }
 }
}
"@
$match = [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ClassNameProperty, 'SysTreeView32')
$t=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$match)
if ($t.Count -ne 1 -or $t[0].Current.ProcessId -ne PID_VALUE -or $t[0].Current.IsPassword) {throw "wrong tree"}
[ReadTree]::Inspect([IntPtr]$t[0].Current.NativeWindowHandle)
"""
    path = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    response = subprocess.run([path, "-NoProfile", "-NonInteractive", "-Command",
                               script.replace("WINDOW",str(hwnd)).replace("PID_VALUE",str(pid))],
                              capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    check(response.returncode == 0, "preferences observer failed")
    return response.stdout.decode("ascii").splitlines()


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
