"""Drive the actual offline setup file and installed settings in a disposable profile."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks.linux_lab import private_x11, check
from skyfall.audit import branch

DRIVER = """
import json, runpy, sys, tkinter as tk
from pathlib import Path
from unittest.mock import patch
script, mode, profile = sys.argv[1:]
profile = Path(profile)
sys.argv = [script]
def drive(root):
    root.geometry('+-8000+20')
    def settle():
        import time
        deadline = time.monotonic() + 25
        root.update()
        while getattr(root, "working", False):
            assert time.monotonic() < deadline
            time.sleep(.01)
            root.update()
    settle()
    def children(w):
        for c in w.winfo_children():
            yield c
            yield from children(c)
    def press(label):
        button, = [b for b in children(root) if b.winfo_class() in ('Button', 'TButton')
                   and b.cget('text') == label and (label != 'Voice' or b.winfo_toplevel() != root)]
        assert str(button.cget('state')) != 'disabled'
        if hasattr(root, "working"):
            assert button.winfo_ismapped()
        button.invoke()
        settle()
    def tours():
        return [w for w in children(root) if w.winfo_class() == 'Toplevel' and 'Quick tour' in w.title()]
    if sys.platform == 'win32' and mode in ('settings', 'restart', 'seed-reminder'):
        if mode == 'settings':
            tour, = tours()
            assert tour.winfo_ismapped() and root.grab_current() == tour
            def tour_press(text):
                control, = [w for w in children(tour) if isinstance(w, tk.Button) and w.cget('text') == text]
                assert control.winfo_ismapped() and control.winfo_width() >= control.winfo_reqwidth()
                control.invoke()
                settle()
            tour_press('Preview example')
            tour_press('Back')
            tour_press('Preview example')
            tour_press('Start sample')
            tour.event_generate('<Escape>')
            settle()
            if any(isinstance(w, tk.Button) and w.cget('text') == 'Stop sample' for w in children(tour)):
                tour_press('Stop sample')
            tour_press('Next')
            tour_press('Preview in Ask')
            assert not tours() and root.grab_current() is None
            entry, = [w for w in children(root) if isinstance(w, tk.Entry) and w.get() == 'Where is the Task Manager in Chrome?']
            press('Tour')
            tour, = tours()
            tour_press('Skip tour')
            assert not tours() and entry.get() == 'Where is the Task Manager in Chrome?'
            entry.delete(0, 'end')
        elif tours():
            assert mode == 'seed-reminder' or not (profile/'data/.welcome-v1').exists()
            press('Skip tour')
        assert not tours() and (profile/'data/.welcome-v1').is_file()
        ask, = [b for b in children(root) if b.winfo_class() == 'Checkbutton' and b.cget('text') == 'Ask']
        automatic, = [b for b in children(root) if b.winfo_class() == 'Checkbutton'
                      and b.cget('text') == 'Open tools, tabs, folders or Settings on Enter or voice']
        startup, = [b for b in children(root) if b.winfo_class() == 'Checkbutton'
                    and b.cget('text') == 'Start apps if needed']
        sites, = [b for b in children(root) if b.winfo_class() == 'Checkbutton'
                  and b.cget('text') == 'Visit known sites or follow docs links on Enter or voice']
        puzzles, = [b for b in children(root) if b.winfo_class() == 'Checkbutton'
                    and b.cget('text') == 'Solve Sudoku from images or fill boards on Enter or voice']
        assert ask.winfo_ismapped() and root.getboolean(root.getvar(ask.cget('variable')))
        assert automatic.winfo_ismapped() and not root.getboolean(root.getvar(automatic.cget('variable')))
        assert startup.winfo_ismapped() and not root.getboolean(root.getvar(startup.cget('variable')))
        assert sites.winfo_ismapped() and not root.getboolean(root.getvar(sites.cget('variable')))
        assert puzzles.winfo_ismapped() and not root.getboolean(root.getvar(puzzles.cget('variable')))
        if (profile/'data/routines/0001.json').exists():
            press('Routines')
            library, = [w for w in children(root) if w.winfo_class() == 'Toplevel' and 'Routines' in w.title()]
            saved, = [w for w in children(library) if w.winfo_class() == 'Listbox']
            assert saved.size() == 1 and saved.get(0) == 'Morning setup'
            voice, = [w for w in children(library) if w.winfo_class() == 'Checkbutton']
            assert voice.winfo_ismapped() and not root.getboolean(root.getvar(voice.cget('variable')))
            voice.invoke()
            assert root.getboolean(root.getvar(voice.cget('variable')))
            press('Close')
        automatic.invoke()  # No command. Next launch must require a new opt-in.
        startup.invoke()
        sites.invoke()
        puzzles.invoke()
    if mode == 'install':
        press('Install')
        assert (profile/'app/Open Computer Use.pyw').exists()
        with patch('subprocess.Popen') as launch:
            press('Launch')
            launch.assert_called_once()
            assert launch.call_args.args[0][-1] == str(profile/'app/Open Computer Use.pyw')
        return
    elif mode == 'update':
        press('Update')
        assert len(list(profile.glob('recovery-0.28.0-*'))) == 1
    elif mode == 'uninstall':
        with patch('tkinter.messagebox.askyesno', return_value=False):
            press('Uninstall')
        assert (profile/'app/Open Computer Use.pyw').exists()
        with patch('tkinter.messagebox.askyesno', return_value=True):
            press('Uninstall')
        assert not (profile/'app').exists()
    elif mode in ('settings', 'seed-reminder'):
        press('Shortcuts')
        shortcuts, = [w for w in children(root) if w.winfo_class() == 'Toplevel' and 'Text shortcuts' in w.title()]
        editor, = [w for w in children(shortcuts) if w.winfo_class() == 'Entry']
        editor.insert(0, "Create a shortcut named 'Mix' that shows the text Check levels.")
        press('Review')
        assert not (profile/'data/text-shortcuts').exists()
        press('Save shortcut')
        press('Show text')
        assert any(w.winfo_class() == 'Label' and w.cget('text') == 'Check levels' for w in children(shortcuts))
        press('Close')
        press('Reminders')
        dialog, = [w for w in children(root) if w.winfo_class() == 'Toplevel' and 'Reminders' in w.title()]
        task, = [w for w in children(dialog) if w.winfo_class() == 'Entry']
        task.insert(0, 'Remind me to check the test mix tomorrow at 9 AM')
        press('Review')
        assert not (profile/'data/reminders').exists()
        press('Save reminder')
        assert (profile/'data/reminders/0001.json').is_file()
        press('Close')
        if mode == 'seed-reminder':
            root.tk.call(root.protocol('WM_DELETE_WINDOW'))
            return
        press('App guide')
        guide, = [w for w in children(root) if w.winfo_class() == 'Toplevel' and 'App guide' in w.title()]
        search, = [w for w in children(guide) if w.winfo_class() == 'Entry']
        apps, = [w for w in children(guide) if w.winfo_class() == 'Listbox']
        assert apps.size() == 120
        search.insert(0, 'Chromium address bar')
        root.update()
        assert apps.size() == 1 and any(w.winfo_class() == "Label" and w.cget("text") == "Alt+D"
                                       for w in children(guide))
        search.delete(0, 'end')
        search.insert(0, 'KiCad schematic wire tool')
        root.update()
        assert apps.size() == 1 and any(w.winfo_class() == "Label" and w.cget("text") == "Place → Draw Wires"
                                       for w in children(guide))
        search.delete(0, 'end')
        search.insert(0, 'FL Studio mixer')
        root.update()
        assert apps.size() == 1 and any(w.winfo_class() == "Label" and w.cget("text") == "F9"
                                       for w in children(guide))
        search.delete(0, 'end')
        search.insert(0, 'Unknown synthetic app')
        root.update()
        assert apps.size() == 0
        with patch('webbrowser.open_new_tab', return_value=True) as browser:
            with patch('tkinter.messagebox.askyesno', return_value=False):
                press('Review web search')
            browser.assert_not_called()
            if sys.platform == 'win32':
                assert not guide.winfo_exists()
                assert any(isinstance(w, tk.Entry) and w.get() ==
                           'Search Google for Unknown synthetic app Windows help in Chrome' for w in children(root))
            else:
                with patch('tkinter.messagebox.askyesno', return_value=True):
                    press('Review web search')
                browser.assert_called_once_with('https://www.google.com/search?q=Unknown+synthetic+app+Windows+help')
                press('Close')
        press('Settings')
        from tkinter import ttk
        from skyfall import theme
        assert root.cget('background') == theme.BASE
        style = ttk.Style(root)
        assert style.lookup('OCU.TEntry', 'fieldbackground') == theme.FIELD
        assert style.lookup('OCU.TCombobox', 'fieldbackground', ('readonly',)) == theme.FIELD
        assert style.lookup('OCU.TCombobox', 'fieldbackground', ('disabled',)) == theme.SURFACE
        entries = [w for w in children(root) if w.winfo_class() == 'TEntry']
        assert len(entries)==10
        phrase, = [w for w in entries if w.get() == 'Hey cursor']
        phrase.delete(0, 'end')
        phrase.insert(0, 'Hello studio')
        for tab in ('Models', 'Voice', 'Limits & safety', 'Installation', 'Connection', 'Cursor & overlays'):
            press(tab)
            for widget in children(root):
                if widget.winfo_ismapped() and widget.winfo_class() in ('Canvas', 'Toplevel', 'Frame', 'Label'):
                    assert max(widget.winfo_rgb(widget.cget('background'))) < 32768
            assert any(w.winfo_class()=='Label' and w.cget('text')==tab and w.winfo_ismapped() for w in children(root))
            if tab == 'Installation' and sys.platform == 'win32':
                with patch('os.startfile') as visit:
                    press('Open GitHub Releases ↗')
                    visit.assert_called_once_with('https://github.com/ayushchinmay/Open-Computer-Use/releases/latest')
            if tab == 'Voice' and sys.platform == 'win32':
                badge, = [w for w in children(root) if w.winfo_class() == 'Checkbutton'
                          and w.cget('text') == 'Show microphone status by the cursor']
                assert badge.winfo_ismapped() and root.getboolean(root.getvar(badge.cget('variable')))
                badge.invoke()
                assert not root.getboolean(root.getvar(badge.cget('variable')))
            if tab == 'Cursor & overlays' and sys.platform == 'win32':
                task, = [w for w in children(root) if w.winfo_class() == 'Checkbutton'
                         and w.cget('text') == 'Show task progress by the cursor']
                assert task.winfo_ismapped() and root.getboolean(root.getvar(task.cget('variable')))
                task.invoke()
                assert not root.getboolean(root.getvar(task.cget('variable')))
            if tab == 'Models':
                import time
                with patch('skyfall.preferences.installed_tags', return_value=['fixture:2b']):
                    press('Find installed models')
                    options = [w for w in children(root) if w.winfo_class() == 'TCombobox']
                    assert len(options) == 3
                    deadline = time.monotonic()+3
                    while not options[0].cget('values'):
                        assert time.monotonic() < deadline
                        root.update()
                        time.sleep(.015)
                    options[0].current(0)
                    options[0].event_generate('<<ComboboxSelected>>')
                    root.update()
                    assert sum(w.get().startswith('fixture:2b, ') for w in entries) == 1
        choices = [w for w in children(root) if w.winfo_class() == 'Radiobutton' and w.winfo_ismapped()]
        assert [w.cget('text') for w in choices] == ['Slow', 'Standard', 'Fast', 'Instant']
        for choice in choices:
            choice.invoke()
            press('Preview glide')
            press('Preview drawing')
        press('Connection')
        def saved_settings():
            path = profile/'data/config.local.yaml'
            return path.read_bytes() if path.exists() else None
        original = saved_settings()
        pause, = [w for w in entries if w.get() == '520']
        pause.delete(0, 'end')
        pause.insert(0, '330')
        press('Save settings')
        assert pause.winfo_ismapped() and saved_settings() == original
        pause.delete(0, 'end')
        pause.insert(0, '620')
        batch, = [w for w in entries if w.get() == '8']
        batch.delete(0, 'end')
        batch.insert(0, '17')
        press('Save settings')
        assert batch.winfo_ismapped() and saved_settings() == original
        batch.delete(0, 'end')
        batch.insert(0, '4')
        press('Connection')
        title, = [w for w in children(root) if w.winfo_class() == 'Label'
                  and w.cget('text') == 'Prepare AI while I type']
        toggle, = [w for w in title.master.winfo_children() if w.winfo_class() == 'Checkbutton']
        assert not root.getboolean(root.getvar(toggle.cget('variable')))
        toggle.invoke()
        idle, = [w for w in children(root) if w.winfo_class() == 'Label'
                 and w.cget('text') == 'Prepare AI again after idle']
        reload_ai, = [w for w in idle.master.winfo_children() if w.winfo_class() == 'Checkbutton']
        assert not root.getboolean(root.getvar(reload_ai.cget('variable')))
        reload_ai.invoke()
        if sys.platform == 'win32':
            speech, = [w for w in children(root) if w.winfo_class() == 'Checkbutton'
                       and w.cget('text') == 'Prepare AI while I speak']
            assert not root.getboolean(root.getvar(speech.cget('variable')))
            speech.invoke()
        port, = [w for w in entries if w.get() == 'http://127.0.0.1:11434']
        port.delete(0, 'end')
        port.insert(0, 'https://external.invalid')
        press('Save settings')
        assert saved_settings() == original
        port.delete(0, 'end')
        port.insert(0, 'http://127.0.0.1:11555')
        press('Save settings')
        assert (profile/'data/config.local.yaml').is_file()
        press('Close')
    else:
        press('Shortcuts')
        saved, = [w for w in children(root) if w.winfo_class() == 'Listbox']
        assert saved.size() == 1 and saved.get(0) == 'Mix'
        press('Close')
        press('Reminders')
        items, = [w for w in children(root) if w.winfo_class() == 'Listbox']
        assert items.size() == 1 and items.get(0).endswith('check the test mix')
        press('Close')
        press('Settings')
        assert any(w.winfo_class() == 'TEntry' and w.get() == 'http://127.0.0.1:11555' for w in children(root))
        if sys.platform == 'win32':
            speech, = [w for w in children(root) if w.winfo_class() == 'Checkbutton'
                       and w.cget('text') == 'Prepare AI while I speak']
            expected = json.loads((profile/'data/config.local.yaml').read_bytes())['ollama'].get('prepare_on_voice', False)
            assert root.getboolean(root.getvar(speech.cget('variable'))) == expected
            press('Cursor & overlays')
            task, = [w for w in children(root) if w.winfo_class() == 'Checkbutton'
                     and w.cget('text') == 'Show task progress by the cursor']
            overlay = json.loads((profile/'data/config.local.yaml').read_bytes()).get('overlay', {})
            assert root.getboolean(root.getvar(task.cget('variable'))) == overlay.get('task_badge', True)
        press('Voice')
        saved_pause = json.loads((profile/'data/config.local.yaml').read_bytes()).get('voice', {}).get('silence_ms', 520)
        if sys.platform == 'win32':
            badge, = [w for w in children(root) if w.winfo_class() == 'Checkbutton'
                      and w.cget('text') == 'Show microphone status by the cursor']
            saved = json.loads((profile/'data/config.local.yaml').read_bytes()).get('voice', {})
            assert root.getboolean(root.getvar(badge.cget('variable'))) == saved.get('cursor_badge', True)
        assert any(w.winfo_class() == 'TEntry' and w.winfo_ismapped() and w.get() == str(saved_pause)
                   for w in children(root))
        press('Close')
    if mode in ('settings', 'restart'):
        root.tk.call(root.protocol('WM_DELETE_WINDOW'))
    else:
        root.destroy()
with patch.object(tk.Tk,'mainloop',drive), patch('tkinter.messagebox.showerror', side_effect=AssertionError):
    runpy.run_path(script,run_name='__main__')
"""


def main():
    if not branch().startswith("lab/"):
        raise SystemExit("Use a lab branch.")
    setup = Path("artifacts/distributions/Open-Computer-Use-0.231.0-Setup.pyw").resolve(strict=True)
    with (nullcontext() if os.name == "nt" else private_x11()), TemporaryDirectory() as temp:
        home = Path(temp).resolve()
        env = dict(os.environ, LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
        root = home / ("Open Computer Use" if os.name == "nt" else ".open-computer-use")
        launcher = root/"app/Open Computer Use.pyw"

        def invoke(*args, expected=0):
            result = subprocess.run([sys.executable, "-I", "-B", *args], env=env, cwd=home,
                                    timeout=35, capture_output=True, text=True)
            if result.returncode != expected:
                raise RuntimeError(result.stderr[-1100:])
            return result.stdout.strip()

        check(invoke(setup, "status") == "Not installed" and not root.exists(), "profile")
        invoke("-c", DRIVER, setup, "install", root)
        check(invoke(setup, "status") == "Installed 0.231.0", "version")
        config = root/"data/config.yaml"
        data = json.loads(config.read_bytes())
        data["ollama"]["panel_inventory"] = False
        config.write_text(json.dumps(data), encoding="utf8")
        invoke("-c", DRIVER, launcher, "settings", root)
        check(json.loads((root/"data/config.local.yaml").read_bytes())["ollama"]["prepare_on_enable"] is True,
              "opt-in preparation")
        check(json.loads((root/"data/config.local.yaml").read_bytes())["ollama"]["prepare_after_idle"] is True,
              "opt-in preparation after idle")
        check(json.loads((root/"data/config.local.yaml").read_bytes())["safety"]["max_batch"] == 4, "settings")
        check(json.loads((root/"data/config.local.yaml").read_bytes())["overlay"]["motion"] == "instant", "motion")
        check(json.loads((root/"data/config.local.yaml").read_bytes())["voice"]["wake_phrase"] == "Hello studio", "wake")
        check(json.loads((root/"data/config.local.yaml").read_bytes())["voice"]["silence_ms"] == 620, "voice pause")
        invoke("-c", DRIVER, launcher, "restart", root)
        invoke(setup, "update", expected=2)
        note = root/"data/personal note.txt"
        note.write_bytes(b"untouched")
        record = root/"app/release.json"
        prior = json.loads(record.read_bytes())
        prior["version"] = "0.28.0"
        record.write_text(json.dumps(prior), encoding="utf8")
        invoke("-c", DRIVER, setup, "update", root)
        check(invoke(setup, "status") == "Installed 0.231.0", "update")
        invoke("-c", DRIVER, launcher, "restart", root)
        invoke("-c", DRIVER, setup, "uninstall", root)
        check(invoke(setup, "status") == "Not installed", "uninstall")
        invoke(setup, "install")
        invoke("-c", DRIVER, launcher, "restart", root)
        check(note.read_bytes() == b"untouched", "retention")
        invoke(setup, "uninstall")
        print("Verified setup, settings, restart, simulated upgrade, same-version refusal, uninstall cancellation, uninstall and reinstall.")


if __name__ == "__main__":
    main()
