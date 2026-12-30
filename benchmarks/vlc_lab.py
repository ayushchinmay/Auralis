"""VLC 3 on a disposable, non-input desktop with a separate portable configuration."""
from contextlib import closing, ExitStack, nullcontext
import os
from pathlib import Path
import subprocess
import time
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall import launch, named_window, win_trust
from skyfall.audit import branch


def copy_player(home, desktop, stack):
    # VLC 3 checks for a portable directory beside its executable before
    # selecting the user's profile. Only the UI plugin is needed here.
    # https://github.com/videolan/vlc/blob/3.0.20/src/win32/dirs.c
    source = stack.enter_context(launch.executable("vlc", desktop))
    (home/"portable").mkdir()
    (home/"plugins/gui").mkdir(parents=True)
    for rel in ("vlc.exe", "libvlc.dll", "libvlccore.dll", "plugins/gui/libqt_plugin.dll"):
        original = source.parent/rel
        with win_trust.locked_image(original), (home/rel).open("xb") as dst:
            check(original.stat().st_size <= 64*1024*1024, "oversize component")
            dst.write(original.read_bytes())
        handle = stack.enter_context(win_trust.locked_image(home/rel))
        if rel == "vlc.exe":
            check(launch.verified("vlc", home/rel, handle), "untrusted lab copy")
    return home/"vlc.exe"


def close_player(desk, name, child, hwnd):
    # Job teardown alone can race deletion of a still-mapped Qt DLL.
    # Close only this blank player on the non-input desktop, dialogs first.
    for main in (False, True):
        lab.isolated(desk, name)
        if lab.kernel.WaitForSingleObject(child.process, 0) == 0:
            return
        for handle, _ in lab.windows(desk, child.pid):
            if (handle == hwnd) == main:
                lab.user.PostMessageW(handle, 0x10, 0, 0)  # WM_CLOSE
    check(lab.kernel.WaitForSingleObject(child.process, 8000) == 0, "player did not exit")


def exercise_vlc(name, home, job, task, audio):
    check(job and branch().startswith("lab/") and home.name == name and not any(home.iterdir())
          and home.resolve() == home and home.parent.parent == Path("artifacts/runs").resolve(), "lab only")
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    desktop = named_window.Desktop()
    with ExitStack() as stack:
        exe = copy_player(home, desktop, stack)
        args = [exe, "--ignore-config", "--no-plugins-cache", "--no-qt-privacy-ask", "--no-qt-updates-notif",
                "--no-qt-recentplay", "--no-one-instance", "--no-media-library", "--no-video", "--no-audio",
                "--intf", "qt"]
        env = {k: v for k,v in os.environ.items() if k.upper() in
               ("SYSTEMROOT", "WINDIR", "COMSPEC", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS")}
        env.update(PATH=str(Path(env["SYSTEMROOT"])/"System32"), TEMP=str(home), TMP=str(home), HOME=str(home),
                   USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home),
                   HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")
        with patch.dict(os.environ, env, clear=True):
            child = stack.enter_context(lab.launch(desk, name, args, home))
        limit = time.monotonic()+10
        while True:
            lab.isolated(desk, name)
            check(lab.kernel.WaitForSingleObject(child.process, 0) == 258, "VLC exited")
            windows = lab.windows(desk, child.pid)
            matches = [h for h, title in windows if title == "VLC media player"]
            if len(matches) == 1:
                break
            check(time.monotonic() < limit, "no blank VLC frame "+str(len(windows)))
            time.sleep(.05)
        hwnd, = matches
        stack.callback(close_player, desk, name, child, hwnd)
        time.sleep(.45)
        import tkinter as tk
        from skyfall.audit import Run
        from skyfall.config import load_config
        from skyfall.panel import Panel
        from skyfall.session import Session
        from skyfall import navigation
        from skyfall.interruption import StopSignal
        from skyfall.windows import compiled_helper

        choices = {
            "nested": ("Open video geometry in VLC", "vlcgeometry", "Adjustments and Effects", "Geometry"),
            "equalizer-voice": ("Open Equalizer in VLC", "vlcequalizer", "Adjustments and Effects", "Equalizer"),
            "audio-tabs": ("Where can I find the equalizer in VLC?", "vlcequalizer", "Adjustments and Effects", "Equalizer"),
            "prefs": ("Open preferences in VLC", "vlcprefs", "Simple Preferences", None),
            "workspace": ("Help me inspect audio timing for subtitles in VLC", "vlcsync",
                          "Adjustments and Effects", "Synchronization"),
            "delay-voice": ("Where can I fix subtitle delay in VLC", "vlcsync",
                            "Adjustments and Effects", "Synchronization"),
            "sync": ("Where can I fix subtitle delay in VLC?", "vlcsync", "Adjustments and Effects", "Synchronization"),
            "player-voice": ("Where are Preferences in VLC?", "vlcprefs", "Simple Preferences", None),
            "video-voice": ("Open Video Effects in VLC", "vlcvideo", "Adjustments and Effects", "Video Effects"),
            "video": ("Open Video Effects in VLC", "vlcvideo", "Adjustments and Effects", "Video Effects"),
            "effects": ("Open Effects and Filters in VLC", "vlceffects", "Adjustments and Effects", "Audio Effects"),
            "codec": ("Open Codec Information in VLC", "vlccodec", "Current Media Information", "Codec Alt+d"),
            "media": ("Open Media Information in VLC", "vlcinfo", "Current Media Information", "General Alt+G"),
            "custom": ("Open toolbar editor in VLC", "vlctoolbars", "Toolbars Editor", "Main Toolbar"),
        }
        choice = {"stop": "sync", "nested-stop": "nested", "video-stop": "video", "video-existing": "sync"}.get(task, task)
        command, key, title, page = choices[choice]
        run = Run()
        with compiled_helper(run, "EditorNav") as program:
            image = home/"EditorNav.exe"
            with image.open("xb") as output:
                output.write(Path(program).read_bytes())
            signal = StopSignal()
            try:
                refusal = subprocess.run([program, str(child.pid), str(hwnd), "vlc", key, signal.key],
                                         capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
                check(refusal.returncode != 0 and refusal.stdout.strip() == b"window", "accepted portable player")
            finally:
                signal.close()
        framework = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319"
        host = home/"VlcFixture.exe"
        built = subprocess.run([framework/"csc.exe", "/nologo", "/target:exe", "/out:"+str(host),
                                "/r:System.Drawing.dll", "/r:"+str(image), Path("benchmarks/VlcFixture.cs").resolve()],
                               capture_output=True, timeout=24, creationflags=subprocess.CREATE_NO_WINDOW)
        check(not built.returncode, "fixture "+built.stdout.decode("ascii","replace")[:115])
        config = load_config(Path("config.yaml"))
        config["ollama"]["auto_pull"] = False
        config["ollama"]["panel_inventory"] = False
        session = stack.enter_context(closing(Session(config, run)))
        root = tk.Tk()
        stack.callback(root.destroy)
        panel = Panel(root, session, start_in_ask=True)
        stack.callback(panel.executor.shutdown)
        root.update()
        origin = root.winfo_id()
        requested = []
        def activate(window):
            lab.isolated(desk, name)
            check(window == hwnd and not requested, "unexpected focus")
            requested.append(window)
            return True
        def wait():
            until = time.monotonic()+32
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < until, "player timeout")
                root.update()
                time.sleep(.015)
            root.update()
        def helper(log, name):
            check(name == "EditorNav" and log is run, "unexpected helper")
            return nullcontext(str(host))
        desktop.activate = activate
        stack.enter_context(patch.object(named_window,"Desktop",return_value=desktop))
        stack.enter_context(patch.object(named_window,"_paths",side_effect=lambda app, folder:
                                        (str(exe).lower(),) if app=="vlc" else ()))
        stack.enter_context(patch.object(navigation,"compiled_helper",side_effect=helper))
        stack.enter_context(patch("skyfall.interruption.input_reader",return_value=lambda:
                                  (65, requested[-1] if requested else origin)))
        if task == "stop":
            (home/"stop-before-action").touch(exist_ok=False)
        if task == "nested-stop":
            (home/"stop-before-page").touch(exist_ok=False)
        if task == "video-stop":
            (home/"stop-before-tab").touch(exist_ok=False)
        wait()
        model = None
        if task == "workspace":
            panel.checkbox.invoke()
            wait()
            panel.auto_toggle.invoke()
            panel.text.set(command)
            panel.preview()
            check(panel.navigation_action() == "Run plan" and not requested and
                  not panel.automatic_action() and "Track Synchronization" in panel.detail.cget("text"),
                  "unexpected workspace preview")
            with patch.object(session, "model_call", wraps=session.model_call) as calls:
                panel.open_button.invoke()
                wait()
                check(calls.call_count == 1 and session.router, "model selection " + panel.detail.cget("text"))
                model = session.router.row["selected_model"]
            panel.checkbox.invoke()
        elif task in ("player-voice", "video-voice", "equalizer-voice", "delay-voice"):
            from threading import Event
            from benchmarks.installed_voice_lab import speech_only
            from benchmarks.voice_lab import chunks
            from skyfall.voice import DEFAULTS, transcribe
            with compiled_helper(run, "SpeechBridge") as engine:
                speech_only(engine)
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True, browser="named",
                                   routine_names=tuple("a"*31+c for c in "abcdefghijkl") if task == "delay-voice" else
                                   tuple("a"*13+c for c in "abcdefghijkl") if task == "equalizer-voice" else ())
            check(draft.text == command, "speech mismatch")
            panel.auto_toggle.invoke()
            panel.voice_draft(draft)
        else:
            panel.text.set(command)
            panel.preview()
            check(panel.navigation_action()=="Open" and "Tools" in panel.detail.cget("text")
                  and not requested and not panel.busy, "player preview")
            panel.open_button.invoke()
        wait()
        rows = [row for row in run.events if row["event"]=="editor_navigation"]
        check(len(rows)==1 and rows[0]["action"]==key and requested==[hwnd],
              "missing dispatch "+panel.detail.cget("text"))
        check(not session.router and not panel.work.pid and not panel.work.check, "leaked connection")
        lab.isolated(desk, name)
        windows = [(h,t) for h,t in lab.windows(desk,child.pid) if h != hwnd]
        if task == "nested-stop":
            check(rows[0]["status"] == "changed" and not panel.work.app_replay and len(windows) == 1
                  and set(inspect_tabs(windows[0][0], child.pid)) == {"Video Effects", "Essential"},
                  "nested interruption " + str(rows))
            return dict(stopped=True, page="Essential")
        if task == "video-stop":
            check(rows[0]["status"] == "changed" and not panel.work.app_replay and len(windows) == 1
                  and "Audio Effects" in inspect_tabs(windows[0][0], child.pid), "tab interruption " + str(rows))
            return dict(stopped=True, page="Audio Effects")
        if task=="stop":
            check(not windows and rows[0]["status"]=="changed" and not panel.work.app_replay, "stop")
            return dict(stopped=True, dialogs=0)
        check(rows[0]["status"]=="opened" and panel.work.app_replay, "status "+str(rows))
        check(len(windows)==1 and windows[0][1]==title, "wrong dialog")
        if task in ("nested", "audio-tabs"):
            from skyfall.editors import VLC_EFFECT_PAGES
            group = VLC_EFFECT_PAGES[key][1]
            check(set(inspect_tabs(windows[0][0], child.pid)) == {group, page}, "initial page")
            (home/"existing-dialog").touch(exist_ok=False)
            tested = [key]
            for other, (label, parent, leaf, _) in VLC_EFFECT_PAGES.items():
                if task == "audio-tabs" and parent != group:
                    continue
                requested.clear()
                panel.text.set("Open " + label + " in VLC")
                panel.open_button.invoke()
                wait()
                result = [e for e in run.events if e["event"] == "editor_navigation"][-1]
                check(result["action"] == other and result["status"] in ("opened", "present")
                      and requested == [hwnd] and panel.work.app_replay and not session.router
                      and windows == [(h,t) for h,t in lab.windows(desk,child.pid) if h != hwnd]
                      and set(inspect_tabs(windows[0][0], child.pid)) == {parent, leaf},
                      "incorrect effects tab " + other + " " + str(result))
                if other == tested[-1]:
                    check(result["status"] == "present", "repeated tab action")
                tested.append(other)
            return dict(verified=tested, model=None)
        if task == "video-existing":
            check("Synchronization" in inspect_tabs(windows[0][0], child.pid), "missing initial tab")
            (home/"existing-dialog").touch(exist_ok=False)
            requested.clear()
            panel.text.set("Open video filters in VLC")
            panel.open_button.invoke()
            wait()
            actions = [(r["action"], r["status"]) for r in run.events if r["event"] == "editor_navigation"]
            check(actions == [("vlcsync", "opened"), ("vlcvideo", "opened")] and requested == [hwnd]
                  and windows == [(h,t) for h,t in lab.windows(desk,child.pid) if h != hwnd]
                  and "Video Effects" in inspect_tabs(windows[0][0], child.pid), "reused dialog " + str(actions))
            return dict(reused=True, verified=actions, model=None)
        if task in ("video", "video-voice"):
            guard = navigation._VlcVideoGuard((65, hwnd), None, hwnd, child.pid)
            guard.target_focus = None
            check(not guard._allows_focus(windows[0][0]), "early dialog focus")
            guard.opening = True
            check(guard._allows_focus(windows[0][0]) and not guard._allows_focus(origin),
                  "unexpected dialog focus")
            requested.clear()
            panel.text.set(command)
            panel.open_button.invoke()
            wait()
            states = [e["status"] for e in run.events if e["event"] == "editor_navigation"]
            check(states == ["opened", "present"] and requested == [hwnd] and
                  windows == [(h,t) for h,t in lab.windows(desk,child.pid) if h != hwnd],
                  "repeat toggled the dialog " + str(states))
        if task == "sync":
            # With a nonmodal page visible, the adapter may confirm that
            # page but must not toggle it or switch to another tool.
            signal = StopSignal()
            try:
                for action, expected in ((key, b"present"), ("vlcprefs", b"window")):
                    lab.isolated(desk, name)
                    result = subprocess.run([host, str(child.pid), str(hwnd), "vlc", action, signal.key],
                                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
                    check(result.returncode == 0 and result.stdout.strip() == expected, "existing dialog")
            finally:
                signal.close()
            check(windows == [(h,t) for h,t in lab.windows(desk,child.pid) if h != hwnd], "changed dialog")
        if page:
            check(page in inspect_tabs(windows[0][0],child.pid), "wrong page")
        return dict(verified=key, page=page, model=model, portable_blocked=True)


def inspect_tabs(hwnd, pid):
    script = r"""
$ErrorActionPreference='Stop'
Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using Accessibility;
public static class DialogDetails {
 [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr hwnd,uint id,ref Guid iid,[MarshalAs(UnmanagedType.Interface)] out object obj);
 [DllImport("oleacc.dll")] static extern int AccessibleChildren(IAccessible obj,int start,int count,[Out,MarshalAs(UnmanagedType.LPArray,SizeParamIndex=2)] object[] dst,out int fill);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out int pid);
 public static void Read(IntPtr h,int pid){
    Guid iid=typeof(IAccessible).GUID;
    object obj;int owner;
    if(GetWindowThreadProcessId(h,out owner)==0||owner!=pid)throw new Exception();
    int hr=AccessibleObjectFromWindow(h,0xfffffffc,ref iid,out obj);
    if(hr==0) Walk((IAccessible)obj,"");
 }
 static int budget=460;
 static void Walk(IAccessible obj,string prefix) {
    if(--budget<0 ||prefix.Length>16)return;
    int count=obj.accChildCount;
    int role=(int)obj.get_accRole(0);
    int state=(int)obj.get_accState(0);
    if((state&0x20000000)!=0)return;
    if(role==60 && (state&0x8000)==0)Console.WriteLine(obj.get_accName(0));
    if(count<=0 || count>74 || role==42 || role==37)return;
    object[] dest=new object[count];int n;
    if(AccessibleChildren(obj,0,count,dest,out n)!=0)return;
    foreach(var o in dest)if(o is IAccessible)Walk((IAccessible)o,prefix+role+"/");
 }
}
'@
[DialogDetails]::Read([IntPtr]WINDOW,PID_VALUE)
"""
    exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("WINDOW",str(hwnd)).replace("PID_VALUE",str(pid))],
                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    check(not result.returncode, "observer "+result.stderr[:92].decode("ascii","replace"))
    return result.stdout.decode("ascii","replace").splitlines()[:32]
