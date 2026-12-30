"""Check Quick bar tab and text actions on two offline windows in a single browser process."""
from contextlib import closing, nullcontext
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from benchmarks.voice_here_lab import CASES, browser_pair, private_run
from benchmarks.voice_lab import chunks, synthesize
from benchmarks.voice_shortcut_lab import Shortcut
from skyfall import interruption, launch, named_window, panel as ui, quick_voice, voice, voice_popup
from skyfall.config import load_config
from skyfall.session import Session
from skyfall.windows import compiled_helper


def pages(home):
    # Both windows have the very same destinations. The in-page GitHub tab is a decoy.
    for index, (title, body) in enumerate((
            ("Project Atlas - GitHub", '<div role="tablist"><span role="tab">GitHub</span></div>'),
            ("Workshop Notes - Meeting Notes", '<p>Earlier action items</p><div style="height:2400px"></div>'
             '<p>Later action items</p><div style="height:2400px"></div>'
             '<h2>Retail</h2><h3>Refund policy</h3><p>Retail return window</p><div style="height:1800px"></div>'
             '<h2>Online orders</h2><h3>Returns</h3><h4>Refund policy</h4>'
             '<p>Online terms</p><p>Online return window</p><div style="height:1800px"></div>'
             '<p>Extended return window</p><div style="height:1800px"></div>'
             '<h2>Subscriptions</h2><h3>Refund policy</h3><p>Subscription return window</p>'
             '<div style="height:1800px"></div>'))):
        page = home / f"fixture{index}.html"
        with page.open("x", encoding="utf-8") as file:
            file.write('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
                       'content="default-src \'none\'; style-src \'unsafe-inline\'">'
                       f"<title>{title}</title><main>{body}</main>")
        yield page


def observe(first, sibling):
    """Read native selections and visible paragraphs. No titles or text leave the observer."""
    script = r"""
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient
function Read-TestWindow([long]$handle, [string]$start) {
    $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$handle)
    $scope = [System.Windows.Automation.TreeScope]::Descendants
    $expected = @($start, "Project Atlas - GitHub", "Workshop Notes - Meeting Notes")
    $control = [System.Windows.Automation.AutomationElement]::ControlTypeProperty
    $tab = New-Object System.Windows.Automation.PropertyCondition($control,[System.Windows.Automation.ControlType]::TabItem)
    $document = New-Object System.Windows.Automation.PropertyCondition($control,[System.Windows.Automation.ControlType]::Document)
    for($attempt=0;$attempt -lt 40;$attempt++) {
        $doc = $root.FindFirst($scope,$document)
        $tabs = @($root.FindAll($scope,$tab) | Where-Object { $_.Current.ClassName -in "Tab","EdgeTab" })
        if($doc -and $tabs.Count -eq 3) {
            $selected = -1
            $valid = $true
            for($i=0;$i -lt 3;$i++) {
                if(-not $tabs[$i].Current.Name.StartsWith($expected[$i])) { $valid = $false }
                if($tabs[$i].GetCurrentPropertyValue([System.Windows.Automation.SelectionItemPattern]::IsSelectedProperty) -eq $true) {
                    if($selected -ge 0) { throw "multiple" }
                    $selected = $i
                }
            }
            if($valid -and $selected -ge 0 -and $doc.Current.Name -eq $expected[$selected]) { break }
        }
        Start-Sleep -Milliseconds 75
    }
    if($attempt -eq 40) { throw "missing document or native tabs" }
    $visible = 0
    if($selected -eq 2) {
        $bounds = $doc.Current.BoundingRectangle
        $phrases = @("Earlier action items","Later action items","Online terms","Extended return window","Subscription return window")
        for($i=0;$i -lt $phrases.Count;$i++) {
            $label = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty,$phrases[$i])
            $item = $doc.FindFirst($scope,$label)
            if(-not $item) { throw "missing paragraph" }
            if(-not $item.Current.IsOffscreen -and $bounds.IntersectsWith($item.Current.BoundingRectangle)) {
                $visible += $i + 1
            }
        }
    }
    "$selected,$visible"
}
Read-TestWindow FIRST "OCU Origin"
Read-TestWindow SECOND "OCU Sibling"
"""
    path = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([path, "-NoProfile", "-NonInteractive", "-Command",
                             script.replace("FIRST", str(first)).replace("SECOND", str(sibling))],
                            timeout=15, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    check(result.returncode == 0, "private browser observer failed")
    return result.stdout.decode("ascii").split()


def exercise(name, home, job, task):
    app = task.rsplit("-", 1)[-1]
    desk, run = private_run(name, home, app)
    speech = {}
    if task.startswith("browser-voice-"):
        browser = CASES[app][0]
        with compiled_helper(run, "SpeechSample") as sample:
            for action, words, transcript in (
                    ("switch", "switch to git hub tab in " + browser.lower(), "Switch to GitHub tab in " + browser),
                    ("find_tab", "find action items in the meeting notes tab in " + browser.lower(),
                     'Find "action items" in the meeting notes tab in ' + browser),
                    ("next", "find the next one", "Find the next one"),
                    ("measure", "which tab is using the most memory here", "Which tab is using the most memory here")):
                speech[action] = synthesize(sample, words, "Zira"), transcript
    topic = task.startswith("browser-topic-")
    with browser_pair(desk, name, home, job, app, extra_tabs=tuple(pages(home))) as pair:
        first, sibling, original, windows, _ = pair
        _turns(desk, name, app, run, first, sibling, original, windows, speech, topic)
    run.finish(False)
    if topic:
        return dict(app=app, topic_in_tab=True, scoped_retry=True, topic_passage=True, sibling_unchanged=True, escape=True,
                    model_calls=1, reused_after_unload=True)
    verified = (dict(synthetic_speech=True, microphone=False, reviewed=True) if speech else
                dict(click_only_undo=True, previous_match=True, find_on_page=True, draft_preserved=True))
    return dict(app=app, same_process=True, sibling_unchanged=True, escape=True, switch=True,
                find_in_tab=True, next_match=True, tab_memory=True, model_calls=0, **verified)


def _turns(desk, name, app, run, first, sibling, original, windows, speech, topic):
    config = load_config(Path("config.yaml"))
    config["ollama"].update(auto_pull=False, panel_inventory=False, prepare_on_enable=False,
                            prepare_after_idle=False, prepare_on_voice=False)
    config["overlay"]["task_badge"] = False
    config["voice"]["vosk"] = False
    desktop, key = named_window.Desktop(), Shortcut()
    tick, foreground = 70, first
    activations, errors = [], []
    draft = "Preserve my unsent draft"
    clip = None
    current = "0,0"

    def private_pair():
        now = windows()
        check(set(now) == set(original) and now[sibling] == original[sibling]
              and now[first][0] == original[first][0], "browser pair or sibling changed")

    def verify(expected):
        private_pair()
        check(observe(first, sibling) == [expected, "0,0"], "wrong native tab or visible paragraph")

    def activate(hwnd):
        nonlocal foreground
        private_pair()
        activations.append(hwnd)
        check(hwnd == first, "activated sibling")
        # The private desktop does not update z-order when we emulate focus.
        lab.user.SetWindowPos.argtypes = [lab.w.HWND, lab.w.HWND, *([lab.c.c_int]*4), lab.w.UINT]
        check(lab.user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0013), "private z-order")
        foreground = hwnd
        return True

    def prompt_focus(hwnd):
        nonlocal foreground
        lab.isolated(desk, name)
        popup = panel.shortcut_popup
        check(popup.visible() and hwnd == popup.hwnd() and hwnd in dict(lab.windows(desk, os.getpid())),
              "unknown Quick bar")
        popup.win.focus_force()
        foreground = hwnd
        return True

    def pump(until=lambda: True):
        deadline = monotonic() + (75 if topic else 25)
        while True:
            lab.isolated(desk, name)
            root.update()
            check(not errors, "Tk callback " + str(errors))
            if until():
                return
            check(monotonic() < deadline, "Quick bar timeout")
            sleep(.01)

    def actions():
        return [(event.get("action"), event["status"]) for event in run.events
                if event["event"] in ("browser_navigation", "editor_navigation", "application")]

    def synthetic(device, hwnd, stop, update, badge=None):
        nonlocal clip
        lab.isolated(desk, name)
        check(clip and hwnd == foreground and hwnd in dict(lab.windows(desk, os.getpid())) and not stop.is_set(),
              "invalid speech grant")
        audio, clip = clip, None
        update("listening")
        return nullcontext(chunks(audio, False))

    def spoken(popup, task, escape):
        nonlocal tick
        pump(lambda: not panel.busy or popup._stage == "review" and popup._open.winfo_viewable())
        check(panel.busy and clip is None and panel.text.get() == speech[task][1], "speech review " + task)
        header = {"switch": "Switch tabs", "find_tab": "Switch and find", "next": "Find on page", "measure": "Open"}[task]
        check(foreground == popup.hwnd() and popup._title.cget("text") == f"{header} in {CASES[app][0]}?"
              and popup._open.cget("text") == {"switch": "Switch", "measure": "Open"}.get(task, "Find"),
              "wrong approval " + task)
        verify(current)
        tick += 1
        if escape:
            popup.win.event_generate("<KeyPress-Escape>")
        else:
            popup._open.invoke()

    def typed(popup, task, query, escape):
        nonlocal tick
        before, prior = len(activations), actions()
        check(root.focus_get() == popup.entry, "entry focus")
        popup.entry.insert(0, query)
        tick += 1
        pump()
        row = popup.rows[0]
        choice = popup.browser_choice(query)
        check(choice and choice[0] == task and choice[2] is (task == "undo_tab")
              and row.winfo_viewable() and row.cget("text") == choice[1], "wrong row " + task)

        def pending():
            pump()
            check(panel.shortcut_popup is popup and popup.visible() and popup._stage == "ready"
                  and len(activations) == before and actions() == prior, "early dispatch " + task)

        popup.entry.event_generate("<KeyPress-Return>")
        pending()
        tick += 1
        if escape:
            popup.entry.event_generate("<KeyPress-Escape>")
        else:
            popup.entry.event_generate("<KeyRelease-Return>")
            if task == "undo_tab":
                pending()
                verify("1,0")
                row.event_generate("<ButtonPress-1>", x=10, y=10)
                pending()
                tick += 1
                row.event_generate("<ButtonRelease-1>", x=10, y=10)

    def turn(task, query, expected, events, *, escape=False):
        nonlocal foreground, tick, clip, current
        private_pair()
        before, prior = len(activations), actions()
        check(key.active and not panel.work.pid and not panel.busy, "wrong shortcut scope")
        if speech:
            panel.text.set("")
            clip = speech[task][0]
        foreground = key.posted = first
        tick += 1
        pump(lambda: key.posted is None and panel.shortcut_release is None)
        popup, target = panel.shortcut_popup, panel.shortcut_target
        check(popup and foreground == popup.hwnd(), "prompt focus")
        check(target and (target.app, target.pid, target.handle) == (app, original[first][0], first),
              "wrong originating window")
        if speech:
            spoken(popup, task, escape)
        else:
            typed(popup, task, query, escape)
        pump(lambda: not panel.busy)
        check(not panel.shortcut_target and not panel.shortcut_popup and not panel.work.pid
              and (speech or panel.text.get() == draft), "lingering prompt or edited Ask draft")
        check(activations[before:] == ([] if escape else [first]) and actions() == prior + events,
              "wrong dispatch " + task + " " + str(actions()[len(prior):]) + " "
              + str(len(activations)-before) + " " + panel.detail.cget("text"))
        if task == "measure" and not escape:
            check("MiB" in panel.detail.cget("text") and "PID" in panel.detail.cget("text")
                  and windows().get(sibling) == original[sibling], "missing tab reading " + panel.detail.cget("text"))
        else:
            verify(expected)
        current = expected

    # Simulate shortcut delivery and focus changes. Real Tk events reach the controller
    # and real native tab switches and scrolls are checked by a separate UIA process.
    desktop.activate = activate
    with (closing(Session(config, run)) as session,
          patch.object(session, "model_call", wraps=session.model_call,
                       side_effect=None if topic else AssertionError("inference")) as infer,
          patch.object(named_window, "Desktop", return_value=desktop),
          patch.object(interruption, "input_reader", return_value=lambda: (tick, foreground)),
          patch.object(quick_voice, "VoiceShortcut", return_value=key),
          patch.object(quick_voice, "bring_forward", side_effect=prompt_focus),
          patch.object(quick_voice, "ready_for_voice", return_value=True),
          patch.object(voice_popup, "_work_area", return_value=(0, 0, 1920, 1040)),
          patch.object(launch, "start", side_effect=AssertionError("unexpected launch")) as start,
          patch.object(launch, "_spawn", side_effect=AssertionError("unexpected spawn")) as spawn,
          patch.object(voice, "microphone", side_effect=synthetic) as device,
          patch.object(ui, "listen", wraps=ui.listen) as listen):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        panel = ui.Panel(root, session, start_in_ask=True)
        try:
            pump()
            if speech:
                panel.offer_voice()
                panel.shortcut_toggle.invoke()
            else:
                panel.text.set(draft)
                if topic:
                    panel.ai.set(True)
                panel.tool_toggle.invoke()
            check(panel.shortcut_kind == ("voice" if speech else "type")
                  and not panel.auto_open.get() and not panel.allow_start.get(), "unexpected permissions")
            root.iconify()
            pump()
            verify("0,0")
            switch = "Switch to the GitHub tab"
            selected = [("tabtitle", "opened")]
            scroll = [("pagetext", "opened")]
            if topic:
                query = "Find the section about getting my money back under the Online orders heading in the Meeting Notes tab"
                turn("topic_tab", query, "0,0", [], escape=True)
                infer.assert_not_called()
                turn("topic_tab", query, "2,3", selected + scroll)
                session.release_model()
                infer.side_effect = AssertionError("unnecessary reload")
                turn("switch", switch, "1,0", selected)
                turn("topic_tab", query, "2,3", selected + [("pagetext", "present")])
                turn("find", 'Find "Earlier action items"', "2,1", scroll)
                turn("switch", switch, "1,0", selected)
                passage = 'Find "return window" in the section about getting my money back under the Online orders heading in the Meeting Notes tab'
                turn("topic_tab", passage, "2,3", selected + scroll)
                turn("next", "Find next match", "2,4", scroll)
                turn("next", "Find next match", "2,4", [("pagetext", "missing")])
                turn("previous", "Find previous match", "2,3", scroll)
                turn("find", 'Find "Earlier action items"', "2,1", scroll)
                turn("find", "Go to the Refund policy heading on this page", "2,1", [("pagetext", "ambiguous")])
                turn("find", "Under Online orders", "2,3", scroll)
                turn("switch", switch, "1,0", selected)
                turn("find_tab", 'Find "return window" under the Online orders heading in the Meeting Notes tab',
                     "2,3", selected + [("pagetext", "present")])
                turn("next", "Find next match", "2,4", scroll)
                turn("next", "Find next match", "2,4", [("pagetext", "missing")])
                turn("previous", "Find previous match", "2,3", scroll)
                turn("find", 'Find "return window" under Refund policy', "2,3", [("pagetext", "ambiguous")])
                infer.assert_called_once()
                for blocked in (device, listen, start, spawn):
                    blocked.assert_not_called()
                check(not session.router and not any(word in str(run.events).lower() for word in
                      ("refund", "money back", "meeting notes", "workshop notes")), "private data in audit")
                return
            turn("switch", switch, "0,0", [], escape=True)
            turn("switch", switch, "1,0", selected)
            if not speech:
                turn("undo_tab", "Undo tab switch", "0,0", selected)
            turn("find_tab", 'Find "action items" in the Meeting Notes tab', "2,1",
                 selected + [("pagetext", "present")])
            turn("next", "Find next match", "2,2", scroll)
            if not speech:
                turn("previous", "Find previous match", "2,1", scroll)
                turn("find", 'Find "Later action items"', "2,2", scroll)
            turn("measure", "Which three tabs use the most memory?", current, [("tasks", "opened")])
            check(device.call_count == listen.call_count == (5 if speech else 0), "unexpected speech count")
            for blocked in (infer, start, spawn):
                blocked.assert_not_called()
            markers = ("github", "project atlas", "workshop notes", "meeting notes", "action items",
                       "ocu origin", "ocu sibling", draft.lower())
            check(not session.router and all(word not in str(run.events).lower() for word in markers),
                  "unexpected inference or private data in audit log")
        finally:
            panel.close()
        check(not key.active, "shortcut survived close")
