"""Run the Windows Sudoku loop on private desktops with disposable browser profiles."""
from base64 import b64decode, b64encode
from contextlib import closing, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.installed_voice_lab import speech_only
from benchmarks.linux_lab import check
from benchmarks.voice_lab import chunks, synthesize
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop
from skyfall.panel import Panel
from skyfall.session import Session
from skyfall.sudoku import PRACTICE, sheet
from skyfall.voice import DEFAULTS, transcribe
from skyfall.windows import compiled_helper

SOLUTION = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"
SHUFFLE = str.maketrans("123456789", "567891234")
SECOND = PRACTICE.translate(SHUFFLE)
FIRST_BATCH = (40, 37, 43, 38, 42, 48, 30, 58, 22, 23, 3, 5, 18, 21, 24, 26)


# Removing the given 8 at r3c3 leaves several solutions. Entering the same
# digit as a player makes the displayed grid identical to PRACTICE.
AMBIGUOUS = PRACTICE[:20] + "0" + PRACTICE[21:]


def address(compact):
    if os.environ.get("OCU_AMBIGUOUS_SUDOKU") == "1":
        return sheet(AMBIGUOUS)
    if compact:
        prefix, data = sheet().split(",")
        tampered = b64decode(data).replace(b"<input id=f20", b"<input type=password id=f20")
        return prefix + "," + b64encode(tampered).decode()
    return sheet()


def observe(hwnd):
    # Independent observer only for this lab's known synthetic, script-free sheet.
    script = r"""
$ErrorActionPreference="Stop"
Add-Type -AssemblyName UIAutomationClient
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]WINDOW)
# The Quick bar lab reads the initial sheet before BrowserNav has awakened accessibility.
$condition=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Document)
for($i=0;$i -lt 30;$i++) {
    $doc=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$condition)
    if($doc){break}
    Start-Sleep -Milliseconds 80
}
if(-not $doc){throw "missing sheet"}
$addr=$doc.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
if(-not $addr.StartsWith('data:text/html;base64,')){throw "origin"}
$all=$doc.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Automation]::ControlViewCondition)
$digits=''
foreach($node in $all) {
    $c=$node.Current
    if($c.ControlType -ne [System.Windows.Automation.ControlType]::Edit){continue}
    if($c.IsPassword -or $c.AutomationId -notmatch '^f[0-8][0-8]$'){throw 'unexpected field'}
    $v=$node.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
    if(!$v){$digits+='0'}elseif($v -match '^[1-9]$'){$digits+=$v}else{throw 'unexpected value'}
}
$digits
"""
    path = Path(os.environ["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.check_output([path, "-NoProfile", "-NonInteractive", "-Command",
                                    script.replace("WINDOW", str(hwnd))], timeout=15,
                                   creationflags=subprocess.CREATE_NO_WINDOW).decode("ascii").strip()


def fresh_puzzle(panel, app, children, requested, run, wait, generated, *, patterns=False, chain=False, proof=False):
    from skyfall import sudoku
    make = sudoku.generate

    def track(check, *, hard):
        from random import Random
        if proof:
            generated.append("030462000786315942412978365001739000000841700070526003100687500000190080000250001")
            return generated[-1]
        if chain:
            generated.append("162857493534129678009643521005300980013080702608004135306000010041030007007000300")
            return generated[-1]
        # Seed 15 requires a triple and X-Wing in the planned sequence.
        generated.append(make(check, hard=hard, rng=Random(15 if patterns else 0) if hard else None))
        return generated[-1]

    wait()
    browser = "Chrome" if app == "chrome" else "Edge"
    hard = app == "msedge"
    command = "Open and solve a " + ("hard" if hard else "new") + " Sudoku in " + browser
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, command.lower(), "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                           ask=True, browser="named", routine_names=tuple("A"*31+c for c in "abcdefghijkl"))
    check(draft.text == command, "wrong generated board command")
    with patch.object(sudoku, "generate", track):
        panel.voice_draft(draft)
        check(not panel.busy and panel.navigation_action() == "Open and solve", "automatic launch")
        panel.preview()
        wait()
        check(not children and not generated and panel.summary.cget("text") == ("Hard Sudoku" if hard else "New Sudoku"), "preview acted")
        panel.open_button.invoke()
        wait()
    target = panel.work.sudoku_target
    check(target and len(children) == len(generated) == 1 and requested == [target.handle] and
          panel.summary.cget("text") == "Sudoku solved", "new puzzle " + panel.summary.cget("text") +
          str([r["status"] for r in run.events if r["event"] == "sudoku"]))
    original, = generated
    actual = observe(target.handle)
    check(len(actual) == 81 and original != PRACTICE and
          all(x in ("0", y) for x, y in zip(original, actual, strict=True)), "changed fixed clue")
    if hard:
        reasons = {k for _, k in sudoku.move_plan(original, actual)}
        required = {"T", "W"} if patterns else {"P", "L"}
        check(original.count("0") >= 52 and required <= reasons, "missing advanced deductions")
    for i in range(9):
        start = 27*(i//3) + 3*(i%3)
        box = {actual[start+9*r+c] for r in range(3) for c in range(3)}
        check(set(actual[i::9]) == set(actual[9*i:9*i+9]) == box == set("123456789"), "invalid solution")
    requested.clear()
    panel.undo.invoke()
    wait()
    check(not requested and panel.summary.cget("text") == "Undo available", "unapproved undo")
    panel.open_button.invoke()
    wait()
    check(observe(target.handle) == original and not panel.work.sudoku_receipt, "generated board not restored")
    if chain or proof:
        requested.clear()  # Simulate returning focus to Ask after undo.
        panel.text.set("Sudoku hint in " + browser)
        panel.open_button.invoke()
        wait()
        markers = ("r9c7=4", "r8c9 has no legal digit") if proof else ("r4c9=4", "r5c6=6")
        check(panel.summary.cget("text") == "Sudoku hint" and
              all(mark in panel.detail.cget("text") for mark in markers) and observe(target.handle) == original,
              "chain walkthrough changed the board or failed: " + panel.summary.cget("text") +
              " " + panel.detail.cget("text"))
    check(not panel.session.router and all(grid not in str(run.events) for grid in (original, actual)), "grid log")
    return dict(browser=browser, speech=True, hard=hard, filled=original.count("0"), restored=True, model_calls=0)


def image_puzzle(panel, app, children, requested, wait, generated, home, *, mixed=False, screen=False):
    from skyfall import sudoku_image
    browser = "Chrome" if app == "chrome" else "Edge"
    path = home/"fixture.png"
    check(not path.exists(), "fixture collision")
    script = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$b = [Drawing.Bitmap]::new(486,486)
$g = [Drawing.Graphics]::FromImage($b)
$g.Clear([Drawing.Color]::White)
$brush = [Drawing.Brushes]::Black
if($env:DARK_GRID -eq '1') { $g.Clear([Drawing.Color]::Black); $brush = [Drawing.Brushes]::White }
$f = [Drawing.Font]::new('Arial',31,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
$alt = [Drawing.Font]::new('Georgia',25,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
$g.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$align = [Drawing.StringFormat]::new()
$align.Alignment = $align.LineAlignment = [Drawing.StringAlignment]::Center
for($i=0; $i -le 9; $i++) {
    $p = [Drawing.Pen]::new($brush,2)
    if($i%3 -eq 0) { $p.Width=4 }
    $g.DrawLine($p,54*$i,0,54*$i,486)
    $g.DrawLine($p,0,54*$i,486,54*$i)
}
for($i=0; $i -lt 81; $i++) {
    $d = $env:TEST_BOARD.Substring($i,1)
    if($d -ne '0') {
        $font = $f
        if($env:MIXED_GRID -eq '1' -and $i -in 20,27,39,76) { $font = $alt }
        $g.DrawString($d,$font,$brush,[single](27+54*($i%9)),[single](27+54*[Math]::Floor($i/9)),$align)
    }
}
if ($env:SCREEN_GRID -eq '1') {
    $portrait = $env:DARK_GRID -eq '1'
    $screen = if ($portrait) { [Drawing.Bitmap]::new(2160,3840) } else { [Drawing.Bitmap]::new(3840,2160) }
    $desktop = [Drawing.Graphics]::FromImage($screen)
    $desktop.Clear([Drawing.Color]::FromArgb(29,34,45))
    $desktop.FillRectangle([Drawing.Brushes]::Gray,0,0,1920,72)
    $desktop.DrawString('Practice board',$f,[Drawing.Brushes]::White,340,120)
    $x = if ($portrait) { 339 } else { 2880 }
    $y = if ($portrait) { 2840 } else { 186 }
    $desktop.DrawImageUnscaled($b,$x,$y)
    # Unrelated dividers in a sidebar and a lower pane interrupt both
    # projected grid axes without touching the puzzle.
    $chrome = [Drawing.Pen]::new([Drawing.Color]::LightGray,2)
    $desktop.DrawLine($chrome,$x+133,760,$x+133,1950)
    $desktop.DrawLine($chrome,1600,$y+248,2100,$y+248)
    $screen.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'fixture.png'),[Drawing.Imaging.ImageFormat]::Png)
    $screen.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'fixture.bmp'),[Drawing.Imaging.ImageFormat]::Bmp)
    $desktop.FillRectangle([Drawing.Brushes]::Gray,$x,$y+114,486,220)
    $screen.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'obscured.png'),[Drawing.Imaging.ImageFormat]::Png)
    $desktop.DrawImageUnscaled($b,$x,$y)
    $desktop.DrawImageUnscaled($b,1050,$y)
    $screen.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'two.png'),[Drawing.Imaging.ImageFormat]::Png)
    $small = [Drawing.Bitmap]::new(1920,1080)
    $hd = [Drawing.Graphics]::FromImage($small)
    $hd.Clear([Drawing.Color]::FromArgb(29,34,45))
    $hd.DrawImageUnscaled($b,339,186)
    $small.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'hd.png'),[Drawing.Imaging.ImageFormat]::Png)
} else {
    $b.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'fixture.png'),[Drawing.Imaging.ImageFormat]::Png)
    $b.Save([IO.Path]::Combine([Environment]::CurrentDirectory,'fixture.bmp'),[Drawing.Imaging.ImageFormat]::Bmp)
}
"""
    powershell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", script], cwd=home,
                   env=dict(os.environ, DARK_GRID=str(int(app != "chrome")), MIXED_GRID=str(int(mixed)),
                            SCREEN_GRID=str(int(screen)), TEST_BOARD=SECOND),
                   check=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    wait()
    if screen:
        hd = sudoku_image.read(home/"hd.png", panel.session.run, Event())
        check(hd and hd.grid == SECOND and hd.bounds is None, "HD crop")
        for bad in ("two.png", "obscured.png"):
            check(sudoku_image.read(home/bad, panel.session.run, Event()) is None, "accepted "+bad)
    reviews = []
    original = sudoku_image.Review

    def capture(*args):
        reviews.append(original(*args))

    if os.environ.get("OCU_PASTE_GRID_LAB") == "1":
        # Never open or replace the system clipboard, even on a private desktop.
        import ctypes
        dib = (home / "fixture.bmp").read_bytes()[14:]
        if screen and app == "chrome":
            with sudoku_image.compiled_helper(panel.session.run, "SudokuImage") as exe:
                for invalid in (dib[:64], dib[:4] + bytes(4) + dib[8:],
                                dib[:16] + bytes([1]) + dib[17:], dib[:14] + bytes(2) + dib[16:]):
                    reply = subprocess.run([exe, "dib"], input=invalid, capture_output=True,
                                           timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
                    check(reply.stdout.strip() == b"unreadable", "malformed bitmap accepted")

        # Replace only the four clipboard imports. Windows still supplies
        # the real station identity and movable global memory operations.
        station = sudoku_image.station_name(ctypes.WinDLL("user32", winmode=0x800))
        check(station, "station identity unavailable")
        framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
        program = home / "PasteFixture.exe"
        subprocess.run([framework / "csc.exe", "/nologo", "/target:exe", "/define:PASTE_LAB",
                        "/r:System.Drawing.dll", "/out:" + str(program),
                        Path(__file__).resolve().parents[1] / "skyfall" / "SudokuImage.cs",
                        Path(__file__).with_name("PasteFixture.cs")],
                       check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        (home / "sample.dib").write_bytes(dib)

        def capture_paste(*args):
            review = original(*args)
            reviews.append(review)
            return review

        with patch.object(sudoku_image, "clipboard_identity", return_value=(station, 12345)), \
                patch.object(sudoku_image, "compiled_helper", side_effect=lambda *_: nullcontext(program)), \
                patch.object(sudoku_image, "Review", capture_paste):
            for version, scope in ((12346, station), (12345, "other-station")):
                check(sudoku_image.read_paste(panel.session.run, version, Event(), scope) is None,
                      "incorrect clipboard identity accepted")
            with patch.dict(os.environ, OCU_LAB_BITMAP_CHANGE="1"):
                check(sudoku_image.read_paste(panel.session.run, 12345, Event(), station) is None,
                      "changed bitmap accepted")
            panel.text.set("Solve Sudoku from the clipboard")
            panel.preview()
            check(panel.navigation_action() == "Solve clipboard" and not reviews, "clipboard preview")
            panel.open_button.invoke()
            wait()
        check(len(reviews) == 1, "paste failed "+panel.summary.cget("text"))
        review = reviews[0]
        check(240 <= review.preview.width() <= 245 and 240 <= review.preview.height() <= 245, "uncropped")
        if mixed:
            check(not review.pending and not review.steps and "inferred" in review.note.cget("text"),
                  "uncertain clues solved without review")
            review.actions[0].invoke()
        deadline = time.monotonic() + 8
        while review.pending:
            check(time.monotonic() < deadline, "paste solve timeout")
            wait()
            time.sleep(.01)
        check("".join(c.get() for c in review.cells) == SOLUTION.translate(SHUFFLE), "paste answer")
        review.restore()
        check("".join(c.get() or "0" for c in review.cells) == SECOND, "lost original clues")
        review.close()
        wait()
        check(not children and not requested and not panel.session.router, "external action")
        return dict(paste=True, manual_review=mixed, solved=SECOND.count("0"), browser_launches=0)
    if os.environ.get("OCU_SCREENSHOT_GRID_LAB") == "1":
        from skyfall import explorer
        folder = home / "Screenshots"
        folder.mkdir()
        older = folder / "Screenshot 20261229 103000.png"
        older.write_bytes(b"unreadable")
        os.utime(older, (1000000000, 1000000000))
        latest = folder / "Screenshot 20261230 103000.png"
        latest.write_bytes(path.read_bytes())

        def review_screen(*args):
            capture(*args)
            return reviews[-1]

        phrase = "solve sudoku from my latest screenshot"
        with compiled_helper(panel.session.run, "SpeechSample") as sample:
            audio = synthesize(sample, phrase, "Zira")
        with compiled_helper(panel.session.run, "SpeechBridge") as engine:
            draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                               Event(), ask=True, browser="named")
        check(draft.text and draft.text.lower() == phrase, "screenshot speech")
        with (patch.object(explorer, "_folder", return_value=folder) as lookup,
              patch.object(sudoku_image, "Review", review_screen)):
            panel.voice_draft(draft)
            wait()
            check(not reviews and panel.navigation_action() == "Solve screenshot", "voice preview")
            lookup.assert_not_called()
            panel.auto_sudoku.set(True)
            panel.voice_draft(draft)
            wait()
            check(len(reviews) == 1, "screenshot review " + panel.summary.cget("text") + " " + panel.detail.cget("text"))
            check(all(call.args == ("screenshots",) for call in lookup.call_args_list), "wrong folder")
        review = reviews[0]
        if mixed:
            check(not review.pending and not review.steps and "inferred" in review.note.cget("text"),
                  "inferred clues skipped review")
            review.actions[0].invoke()
        deadline = time.monotonic() + 8
        while review.pending:
            check(time.monotonic() < deadline, "screenshot solve timeout")
            wait()
            time.sleep(.01)
        check("".join(cell.get() for cell in review.cells) == SOLUTION.translate(SHUFFLE), "wrong solution")
        review.restore()
        check("".join(cell.get() or "0" for cell in review.cells) == SECOND, "wrong screenshot clues")
        review.close()
        wait()
        check(latest.read_bytes() == path.read_bytes() and not children and not requested and not panel.session.router,
              "file changed or external action")
        return dict(screenshot=True, synthetic_speech=True, reviewed=mixed, solved=SECOND.count("0"), browser_launches=0)
    with patch.object(sudoku_image.filedialog, "askopenfilename", return_value=str(path)), \
            patch.object(sudoku_image, "Review", capture):
        for attempt in range(2):
            sudoku_image.choose(panel)
            wait()
            check(len(reviews) == attempt+1 and not children, "image review "+panel.summary.cget("text"))
            review = reviews[-1]
            if screen:
                check(242 <= review.preview.width() <= 244 and 242 <= review.preview.height() <= 244,
                      "review should show just the board")
            grid = "".join(cell.get() or "0" for cell in review.cells)
            check(grid == SECOND, "fixture clue mismatch")
            if mixed:
                from skyfall import theme
                highlighted = [i for i, cell in enumerate(review.cells) if cell.cget("bg") == theme.SELECTED]
                check(highlighted == [20, 27, 39, 76], f"missing inferred clue highlights {highlighted}")
            if not attempt:
                review.cells[0].insert(0, "?")
                if hasattr(review, "solve_here"):
                    review.actions[0].invoke()
                    check(not review.pending and not review.steps, "unclear grid solved")
                review.submit(browser)
                check(review.window.winfo_exists() and not children, "invalid clue accepted")
                review.close()
                wait()
                check(not children, "cancel launched")
    # Older installed releases only offer browser solving.
    if hasattr(review, "solve_here") or os.environ.get("OCU_LOCAL_GRID_LAB") == "1":
        review.actions[0].invoke()
        deadline = time.monotonic() + 8
        while review.pending:
            check(time.monotonic() < deadline, "local solution timeout")
            wait()
            time.sleep(.01)
        def visible():
            return "".join(cell.get() or "0" for cell in review.cells)
        check(visible() == SOLUTION.translate(SHUFFLE) and review.position == SECOND.count("0"), "local solution")
        check(not children and not requested and not panel.session.router, "external action")
        buttons = {w.cget("text"): w for w in review.replay.winfo_children()}
        buttons["Previous"].invoke()
        check(visible().count("0") == 1 and "Row" in review.note.cget("text"), "previous step")
        buttons["Next"].invoke()
        check(visible() == SOLUTION.translate(SHUFFLE), "next step")
        buttons["Start"].invoke()
        check(visible() == SECOND, "initial clues")
        buttons["Next"].invoke()
        check(visible().count("0") == SECOND.count("0")-1 and "Step 1 of" in review.note.cget("text"), "first step")
        buttons["Solution"].invoke()
        check(visible() == SOLUTION.translate(SHUFFLE), "show final solution")
        buttons["Edit clues"].invoke()
        check(visible() == SECOND and not review.steps and not children, "edited clues lost")
        if os.environ.get("OCU_LOCAL_GRID_LAB") == "1":
            review.actions[0].invoke()
            review.close()
            wait()
            check(review.cancelled.is_set() and review.timer is None and not children and not requested, "late solve")
            return dict(scanned=True, solved=SECOND.count("0"), restored=True, replay=True, browser_launches=0)
    generated.append(SECOND)
    review.submit(browser)
    wait()
    target = panel.work.sudoku_target
    check(target and len(children) == 1 and requested == [target.handle] and
          observe(target.handle) == SOLUTION.translate(SHUFFLE), "solve "+panel.summary.cget("text")+" "+panel.detail.cget("text"))
    requested.clear()
    panel.undo.invoke()
    wait()
    check(not requested and panel.summary.cget("text") == "Undo available", "undo review "+panel.summary.cget("text"))
    panel.open_button.invoke()
    wait()
    check(observe(target.handle) == SECOND and not panel.work.sudoku_receipt, "image undo "+panel.summary.cget("text"))
    return dict(browser=browser, scanned=True, restored=True, inferred=len(highlighted) if mixed else 0)


def named_puzzle(panel, app, children, requested, run, wait, windows):
    browser = "Chrome" if app == "chrome" else "Edge"
    wait()
    check(panel.sudoku_toggle.winfo_ismapped() and not panel.auto_sudoku.get(), "initial puzzle permission")
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        audio = synthesize(sample, "open and solve sudoku in " + browser.lower(), "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                           ask=True, browser="named")
    check(draft.text == "Open and solve Sudoku in " + browser, "spoken intent")
    panel.auto_toggle.invoke()
    panel.launch_toggle.invoke()
    panel.voice_draft(draft)
    check(not panel.busy and panel.navigation_action() == "Open and solve", "unexpected start")
    panel.preview()
    wait()
    check(not children and panel.summary.cget("text") == "One solution", "preview launched")
    panel.launch_toggle.invoke()
    panel.sudoku_toggle.invoke()
    panel.voice_draft(draft)
    check(not panel.busy and not children, "automatic startup")
    panel.launch_toggle.invoke()
    start = time.monotonic()
    panel.voice_draft(draft)
    wait()
    elapsed = round(1000 * (time.monotonic()-start))
    target = panel.work.sudoku_target
    check(target and panel.summary.cget("text") == "Sudoku solved", "cold "+panel.summary.cget("text")+
          " "+panel.detail.cget("text"))
    check(len(children) == 1 and requested == [target.handle] and observe(target.handle) == SOLUTION,
          "wrong initial board")
    check(not panel.work.pid and not panel.work.writable and not panel.work.check, "general grant")
    requested.clear()
    panel.undo.invoke()
    wait()
    check(not requested and panel.summary.cget("text") == "Undo available" and not panel.automatic_action(),
          "undo must require explicit click")
    panel.open_button.invoke()
    wait()
    check(observe(target.handle) == PRACTICE, "wrong undo")
    requested.clear()
    panel.text.set("Next Sudoku move in " + browser)
    panel.open_button.invoke()
    wait()
    one = PRACTICE[:40] + "5" + PRACTICE[41:]
    check("Row 5, column 5" in panel.detail.cget("text") and "No other digit" in panel.detail.cget("text"),
          "missing deduction")
    check(observe(target.handle) == one and len(children) == 1 and requested == [target.handle], "named step")
    requested.clear()
    panel.text.set("Open Sudoku " + SECOND + " in " + browser)
    panel.open_button.invoke()
    wait()
    other = panel.work.sudoku_target
    check(len(children) == 2 and other and other.handle != target.handle and observe(other.handle) == SECOND
          and panel.summary.cget("text") == "Sudoku ready", "second board "+panel.summary.cget("text")+
          " "+panel.detail.cget("text"))
    requested.clear()
    panel.text.set("Solve Sudoku in " + browser)
    panel.open_button.invoke()
    wait()
    check(not requested and "More than one" in panel.detail.cget("text"), "ambiguous board")
    panel.text.set("Solve Sudoku")
    panel.open_button.invoke()
    wait()
    check(requested == [other.handle] and observe(other.handle) == SOLUTION.translate(SHUFFLE)
          and observe(target.handle) == one, "wrong board resumed")
    requested.clear()
    panel.undo.invoke()
    wait()
    panel.open_button.invoke()
    wait()
    check(observe(other.handle) == SECOND, "multi-window undo")
    requested.clear()
    stop = ApprovalStop()
    result = panel.work.sudoku("Solve Sudoku", boundary=(70, panel.root.winfo_id()), stop=stop,
                               progress=lambda count, total: stop.set())
    batch = panel.session.config["safety"]["max_batch"]
    edited = FIRST_BATCH[:batch]
    partial = "".join(value if i not in edited else SOLUTION[i].translate(SHUFFLE) for i, value in enumerate(SECOND))
    check(result.outcome == "interrupted" and requested == [other.handle] and observe(other.handle) == partial,
          "named stop prefix")
    requested.clear()
    panel.text.set("Resume Sudoku")
    check(panel.navigation_action() == "Resume Sudoku" and not panel.automatic_action(), "resume approval")
    panel.open_button.invoke()
    wait()
    check(observe(other.handle) == SOLUTION.translate(SHUFFLE), "resume after stop")
    check(panel.work.sudoku_receipt.before == SECOND, "original grid lost")
    requested.clear()
    panel.undo.invoke()
    wait()
    check("51 entries" in panel.detail.cget("text"), "resume undo preview " + panel.summary.cget("text"))
    panel.open_button.invoke()
    wait()
    check(observe(other.handle) == SECOND and observe(target.handle) == one, "named stop undo")
    requested.clear()
    panel.text.set("Open and solve Sudoku in " + browser)
    panel.open_button.invoke()
    wait()
    fresh = [handle for handle, _, _ in windows() if handle not in (other.handle, target.handle)]
    check(len(children) == 3 and len(fresh) == 1 and not requested and
          panel.summary.cget("text") == "Board not verified" and panel.work.sudoku_target == other and
          observe(fresh[0]) == SECOND, "substitute board accepted")
    check(not panel.session.router and all(grid not in str(run.events) for grid in
          (SOLUTION, PRACTICE, SECOND, SOLUTION.translate(SHUFFLE))), "puzzle privacy")
    panel.attach(None)
    wait()
    check(not panel.work.sudoku_target and not panel.work.sudoku_receipt and not panel.auto_sudoku.get(),
          "stale puzzle")
    return dict(browser=browser, cold_solve_ms=elapsed, speech=True, undo=True, step=True, resumed=True,
                ambiguous_refused=True, substitute_refused=True, stopped_at=batch, restored=True,
                resumed_undo=SECOND.count("0"), complete_solves=3)


def exercise(desk, name, pid, hwnd, app, compact):
    run = Run()
    boundary = (100, hwnd)
    with closing(Session(load_config(Path("config.yaml")), run)) as session:
        root = tk.Tk()
        panel = Panel(root, session)

        def wait():
            deadline = time.monotonic()+25
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                root.update()
                time.sleep(.01)
            root.update()

        try:
            panel.ask_button.invoke()
            wait()
            panel.text.set("Open Sudoku")
            check(panel.navigation_action() == "Open board", "practice command")
            panel.attach(pid, hwnd)
            wait()
            panel.text.set("Solve this Sudoku")
            check(panel.navigation_action() == "Solve" and panel.open_button.winfo_manager(), "missing action")
            # The hidden desktop cannot be foreground. Keep all native verification live.
            with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
                panel.preview()
                wait()
                if os.environ.get("OCU_AMBIGUOUS_SUDOKU") == "1":
                    check(run.events[-1]["status"] == "ambiguous" and observe(hwnd) == AMBIGUOUS, "fixed clues")
                    lab.isolated(desk, name)

                    def player(task, identity, grid, receipt, guard, *, clues):
                        check(task == "step" and grid == clues == AMBIGUOUS and not receipt, "unexpected board")
                        return "unique", PRACTICE

                    # Only seed the synthetic player entry. All tested requests use the real planner.
                    with patch("skyfall.sudoku.proposal", player), patch("skyfall.sudoku.move_plan", return_value=[(20, "U")]):
                        panel.work.sudoku("Next Sudoku move", boundary=boundary, stop=ApprovalStop())
                    check(observe(hwnd) == PRACTICE, "player entry")
                    saved = panel.work.sudoku_receipt
                    check(saved and saved.after == PRACTICE, "seed receipt")
                    for command in ("Solve this Sudoku", "Next Sudoku move"):
                        for preview in (True, False):
                            result = panel.work.sudoku(command, boundary=boundary, stop=ApprovalStop(), preview=preview)
                            check(result.outcome == "ambiguous" and "Row 2, column 2 can be 7 or 8" in result.detail and
                                  observe(hwnd) == PRACTICE and
                                  panel.work.sudoku_receipt == saved, "player entry treated as a clue")
                    panel.work.sudoku("Undo Sudoku", boundary=boundary, stop=ApprovalStop())
                    check(observe(hwnd) == AMBIGUOUS and not panel.work.sudoku_receipt, "lost undo")
                    return dict(app=app, refused=4, undo=True)
                if compact:
                    check(run.events[-1]["status"] == "page", "accepted modified markup")
                    panel.open_button.invoke()
                    wait()
                    check(run.events[-1]["status"] == "page" and not panel.work.sudoku_receipt, "unsafe write")
                    return dict(app=app, altered_sheet="rejected")
                check(run.events[-1]["status"] == "unique", "preview")
                for command, status in (("Sudoku hint", "hint"), ("Check my Sudoku", "checked")):
                    panel.text.set(command)
                    panel.open_button.invoke()
                    wait()
                    check(run.events[-1]["status"] == status and observe(hwnd) == PRACTICE, status)
                    if status == "hint":
                        check("Row 5, column 5" in panel.detail.cget("text"), "hint location")
                panel.text.set("Solve this Sudoku")
                with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                    speech_only(engine)
                    audio = synthesize(sample, "solve this sudoku", "Zira")
                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS, Event(),
                                       ask=True, browser=panel.target_image)
                    check(draft.text in ("Solve Sudoku", "Solve this Sudoku"), "speech recognition")
                    audio = synthesize(sample, "fix sudoku mistakes", "Zira")
                    correction = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                            Event(), ask=True, browser=panel.target_image)
                    check(correction.text == "Fix Sudoku mistakes", "correction speech")
                panel.auto_toggle.invoke()
                panel.voice_draft(draft)
                check(not panel.busy and not panel.auto_sudoku.get() and observe(hwnd) == PRACTICE, "dry run")
                panel.sudoku_toggle.invoke()
                start = time.monotonic()
                panel.voice_draft(draft)
                wait()
                elapsed = round((time.monotonic()-start)*1000)
                check(run.events[-1]["status"] == "solved", "solve " + run.events[-1]["status"])
                check(observe(hwnd) == SOLUTION, "wrong digits")
                panel.text.set("Undo Sudoku")
                check(not panel.automatic_action(), "undo must be explicit")
                panel.open_button.invoke()
                wait()
                check(run.events[-1]["status"] == "undone" and observe(hwnd) == PRACTICE, "undo")

                stop = ApprovalStop()
                result = panel.work.sudoku("Solve Sudoku", boundary=boundary, stop=stop,
                                           progress=lambda count, total: stop.set())
                check(result.outcome == "interrupted", "late cancellation")
                count = session.config["safety"]["max_batch"]
                places = FIRST_BATCH[:count]
                expected = "".join(SOLUTION[i] if i in places else c for i, c in enumerate(PRACTICE))
                check(observe(hwnd) == expected, "incorrect interrupted state")
                panel.open_button.invoke()
                wait()
                check(observe(hwnd) == PRACTICE and panel.work.sudoku_receipt is None, "interrupted undo")
                # Simulate a mistaken player move in this disposable practice board only.
                lab.isolated(desk, name)
                wrong = PRACTICE[:40] + "1" + PRACTICE[41:]

                def seed(task, identity, grid, receipt, guard, *, clues):
                    check(task == "step" and grid == clues == PRACTICE and receipt is None, "unexpected fixture")
                    return "unique", wrong

                with patch("skyfall.sudoku.proposal", seed):
                    panel.work.sudoku("Next Sudoku move", boundary=boundary, stop=ApprovalStop())
                check(observe(hwnd) == wrong, "seed fixture")
                for command in ("Check my Sudoku", "Solve this Sudoku"):
                    panel.text.set(command)
                    panel.open_button.invoke()
                    wait()
                    check(run.events[-1]["status"] == "mistake" and observe(hwnd) == wrong and
                          "Row 5, column 5" in panel.detail.cget("text"), "wrong entry changed or missed")
                panel.voice_draft(correction)
                check(panel.navigation_action() == "Fix mistakes" and not panel.automatic_action() and
                      not panel.busy and observe(hwnd) == wrong, "voice correction needs a click")
                panel.preview()
                wait()
                check("replace: 1" in panel.detail.cget("text") and observe(hwnd) == wrong, "fix preview")
                panel.open_button.invoke()
                wait()
                corrected = wrong[:40] + SOLUTION[40] + wrong[41:]
                check(run.events[-1]["status"] == "corrected" and observe(hwnd) == corrected, "filled a blank")
                panel.open_button.invoke()
                wait()
                check(run.events[-1]["status"] == "checked" and observe(hwnd) == corrected, "no-op correction")
                panel.text.set("Undo Sudoku")
                panel.open_button.invoke()
                wait()
                check(run.events[-1]["status"] == "undone" and observe(hwnd) == wrong, "correction undo")
                panel.text.set("Fix and solve Sudoku")
                check(panel.navigation_action() == "Fix and solve" and not panel.automatic_action(),
                      "correction must be explicit even with voice fill enabled")
                panel.preview()
                wait()
                check("replace: 1" in panel.detail.cget("text") and observe(hwnd) == wrong, "repair preview")
                panel.open_button.invoke()
                wait()
                check(run.events[-1]["status"] == "repaired" and observe(hwnd) == SOLUTION, "repair failed")
                panel.text.set("Undo Sudoku")
                panel.open_button.invoke()
                wait()
                check(run.events[-1]["status"] == "undone" and observe(hwnd) == wrong, "original entry lost")
                check(not session.router and not panel.work.ticket, "unexpected inference")
                panel.attach(None)
                wait()
                check(not panel.auto_sudoku.get() and not panel.auto_open.get(), "stale grant")
        finally:
            panel.close()
    check(PRACTICE not in json.dumps(run.events) and SOLUTION not in json.dumps(run.events), "logged grid")
    run.finish(False)
    return dict(app=app, cells=51, solve_ms=elapsed, speech=True, undo=True, stopped_at=count, restored=True,
                hint=True, mistake_preserved=True, correct_only=True, repair_and_restore=True)


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.237.0") if "--installed" in sys.argv else None
        if "--ambiguous" in sys.argv:
            os.environ["OCU_AMBIGUOUS_SUDOKU"] = "1"
            print(json.dumps(trial("Chrome", package, paths=4)), flush=True)
            raise SystemExit(0)
        for app in ("Chrome", "Edge"):
            for tampered in (False, True):
                print(json.dumps(trial(app, package, tampered, paths=4)), flush=True)
