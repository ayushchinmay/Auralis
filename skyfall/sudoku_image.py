"""Read a printed Sudoku from a selected PNG, latest screenshot or clipboard bitmap."""
from dataclasses import dataclass, replace
from pathlib import Path
import ctypes
import os
import re
import struct
import subprocess
from threading import Event
import tkinter as tk
from tkinter import filedialog
import zlib

from . import theme
from .maintenance import safe
from .windows import compiled_helper, ProbeError

LIMIT = 8 << 20
PNG = b"\x89PNG\r\n\x1a\n"

SOURCES = {
    "Solve Sudoku from my latest screenshot": "Solve screenshot",
    "Solve Sudoku from my last screenshot": "Solve screenshot",
    "Solve the Sudoku in my latest screenshot": "Solve screenshot",
    "Solve Sudoku from the clipboard": "Solve clipboard",
    "Paste and solve Sudoku": "Solve clipboard",
}
_REQUESTS = {phrase.lower(): action for phrase, action in SOURCES.items()}


def request(text):
    if type(text) is str and len(text) <= 80 and text.isascii() and text.isprintable():
        return _REQUESTS.get(" ".join(text.lower().split()).removeprefix("please ").removesuffix("."))


def preview(panel, action):
    source = "the newest eligible image in Screenshots (PNG only)" if action == "Solve screenshot" else "the clipboard image"
    how = "Enter or voice can continue." if panel.auto_sudoku.get() else f"Choose {action}."
    panel.message(action, f"Read {source} locally. Solve clear clues or review uncertain ones. {how}")


@dataclass(frozen=True, repr=False)
class Board:
    png: bytes
    grid: str
    inferred: tuple[int, ...] = ()
    bounds: tuple[int, int, int, int] | None = None


def resolve(png, reply, stop):
    """Suggest only visually supported clues from a unique completion."""
    from .sudoku import _search
    # At most two digits per square, 80 separators and a Windows newline.
    if stop.is_set() or len(reply) > 2*81 + 80 + 2:
        return None
    tokens = reply.strip().split(b" ")
    if len(tokens) != 81 or any(
            not re.fullmatch(rb"[0-9?]|[1-9][1-9]", t) or (len(t) == 2 and t[0] == t[1])
            for t in tokens):
        return None
    grid = "".join(t.decode("ascii") if len(t) == 1 else "?" for t in tokens)
    if grid == "0"*81:
        return None
    readings = {i: t.decode("ascii") for i, t in enumerate(tokens) if len(t) == 2}
    if not readings:
        return Board(png, grid)

    def check():
        if stop.is_set():
            raise InterruptedError

    try:
        answers, exhausted = _search(grid.replace("?", "0"), check, 20000, readings=readings)
    except InterruptedError:
        return None
    if stop.is_set():
        return None
    if exhausted or len(answers) != 1:
        return Board(png, grid)
    clues = list(grid)
    for i in readings:
        clues[i] = answers[0][i]
    return Board(png, "".join(clues), tuple(readings))


def unpack(data):
    """Bound inflation and pass only verified essential chunks to Tk."""
    if len(data) > LIMIT or not data.startswith(PNG):
        raise ValueError
    pos = 8
    clean = bytearray(PNG)
    compressed = bytearray()
    for index in range(256):
        if pos + 12 > len(data):
            raise ValueError
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + length + 8
        if end+4 > len(data) or zlib.crc32(data[pos+4:end]) != int.from_bytes(data[end:end+4], "big"):
            raise ValueError
        body = data[pos+8:end]
        if not index:
            if kind != b"IHDR" or length != 13:
                raise ValueError
            w, h, depth, color, method, predictor, interlace = struct.unpack(">IIBBBBB", body)
            channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
            if (not channels or depth != 8 or method or predictor or interlace
                    or min(w, h) < 225 or max(w, h) > 3840 or w*h > 3840*2160):
                raise ValueError
        elif kind == b"IDAT":
            compressed.extend(body)
        elif kind == b"IEND":
            if length or end+4 != len(data):
                raise ValueError
            clean.extend(data[pos:end+4])
            break
        elif not kind[0] & 32 or kind in (b"acTL", b"tRNS", b"fcTL", b"fdAT"):
            raise ValueError
        else:
            pos = end+4
            continue
        clean.extend(data[pos:end+4])
        pos = end+4
    else:
        raise ValueError
    stride = 1 + w*channels
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(compressed, stride*h+1)
    if (len(pixels) != stride*h or not decoder.eof or decoder.unused_data
            or decoder.unconsumed_tail or max(pixels[::stride]) > 4):
        raise ValueError
    return bytes(clean), struct.pack("<HHB", w, h, channels) + pixels


def located(png, raster, reply, stop):
    if stop.is_set() or len(reply) > 266:
        return None
    header, sep, clues = reply.partition(b"\n")
    if not sep or not re.fullmatch(rb"[0-9]{1,4}(?: [0-9]{1,4}){3}\r?", header):
        return None
    width, height = struct.unpack_from("<HH", raster)
    left, top, right, bottom = map(int, header.split())
    w, h = right-left, bottom-top
    if (right > width or bottom > height or min(w, h) < 200 or max(w, h) > 1800
            or min(w, h) < .75*max(w, h)):
        return None
    board = resolve(png, clues, stop)
    return replace(board, bounds=(left, top, right, bottom)) if board else None


def read(path, run, stop):
    try:
        if (os.name != "nt" or stop.is_set() or not path.is_absolute()
                or not re.fullmatch("[a-zA-Z]:", path.drive) or path.suffix.lower() != ".png"
                or ":" in str(path)[2:] or ".." in path.parts or path.is_reserved()
                or ctypes.WinDLL("kernel32", winmode=0x800).GetDriveTypeW(path.anchor) not in (2, 3)):
            return
        for parent in reversed(path.parents):
            safe(parent, directory=True)
        with safe(path).open("rb") as f:
            png, raster = unpack(f.read(LIMIT+1))
        with compiled_helper(run, "SudokuImage") as exe:
            if stop.is_set():
                return
            # Keep large screenshots out of Tk. Only decode the board crop for review.
            crop = max(struct.unpack_from("<HH", raster)) > 1800
            result = subprocess.run([exe, "crop"] if crop else [exe], input=raster, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode == 0:
            return pasted_board(result.stdout, stop) if crop else located(png, raster, result.stdout, stop)
    except (OSError, ValueError, subprocess.TimeoutExpired, ProbeError, zlib.error):
        return None


def pasted_board(reply, stop):
    """Build a minimal grayscale preview from a validated grid crop."""
    if stop.is_set() or not 5 <= len(reply) <= 4 + 243 + 1800*1801:
        return None
    w, h = struct.unpack_from("<HH", reply)
    if not 225 <= min(w, h) <= max(w, h) <= 1800 or min(w, h) < .75 * max(w, h):
        return None
    clues, sep, pixels = reply[4:].partition(b"\n")
    if not sep or len(pixels) != (w+1)*h or any(pixels[::w+1]):
        return None

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    png = PNG + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels, 1)) + chunk(b"IEND", b"")
    return resolve(png, clues, stop)


def station_name(api):
    api.GetProcessWindowStation.restype = ctypes.c_void_p
    name = ctypes.create_unicode_buffer(128)
    needed = ctypes.c_uint()
    station = ctypes.c_void_p(api.GetProcessWindowStation())
    if not api.GetUserObjectInformationW(station, 2, name, ctypes.sizeof(name), ctypes.byref(needed)):
        return ""
    return name.value


def clipboard_identity():
    api = ctypes.WinDLL("user32", winmode=0x800)
    return station_name(api), api.GetClipboardSequenceNumber() & 0xffffffff


def read_paste(run, sequence, stop, station):
    if (os.name != "nt" or type(sequence) is not int or not 0 < sequence <= 0xffffffff or stop.is_set()
            or type(station) is not str or not re.fullmatch(r"[a-zA-Z0-9_.$-]{1,127}", station)):
        return None
    try:
        with compiled_helper(run, "SudokuImage") as exe:
            if stop.is_set():
                return None
            result = subprocess.run([exe, "paste", str(sequence), station], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode == 0:
            return pasted_board(result.stdout, stop)
    except (OSError, subprocess.TimeoutExpired, ProbeError):
        return None


def ready(panel):
    return (not (panel.busy or panel.closing or panel.applying or panel.drawing or panel.target_image)
            and panel.countdown is None and panel.ask_mode.get() and panel.work.pid is None
            and not panel.pid_text.get().strip())


def _solve_image(panel, board, missing):
    if not ready(panel) or panel.stop.is_set():
        return
    if not board:
        return panel.message("No readable board", missing)
    review = Review(panel, board)
    if not board.inferred and "?" not in board.grid:
        review.solve_here()


def latest(panel):
    from .explorer import latest_screenshot
    if os.name != "nt" or not ready(panel):
        return panel.message("Start in Ask", "Disconnect the selected window before solving a screenshot.")
    panel.reset()
    panel.stop.clear()
    panel.message("Reading latest screenshot locally", "Press Esc to cancel.")

    def load():
        try:
            with latest_screenshot(panel.stop) as path:
                board = read(path, panel.session.run, panel.stop)
            return board, "The newest screenshot needs one clear square Sudoku grid."
        except (ProbeError, OSError) as exc:
            return None, {
                "missing": "No eligible image in Screenshots. Try Convert → Sudoku from PNG.",
                "format": "The latest screenshot isn’t a PNG. Try Paste and solve Sudoku.",
                "ambiguous": "Several screenshots have the same time. Choose one with Convert → Sudoku from PNG.",
                "changed": "Screenshots changed while reading. Try again.",
            }.get(str(exc), "Couldn’t read Screenshots. Try Convert → Sudoku from PNG.")

    panel.dispatch(load, lambda result: _solve_image(panel, *result), cancellable=True)


def paste(panel):
    if os.name != "nt" or not ready(panel):
        return panel.message("Start in Ask", "Disconnect the selected window before pasting a Sudoku.")
    # Pin the clipboard version on the UI thread, before queuing any work.
    try:
        station, sequence = clipboard_identity()
    except OSError:
        sequence = 0
    if not sequence or not station:
        return panel.message("No image available", "Copy a Sudoku snip and try again.")
    panel.reset()
    panel.stop.clear()
    panel.message("Reading pasted Sudoku locally", "Press Esc to cancel.")

    def show(board):
        _solve_image(panel, board, "Copy one square Sudoku snip and try again, or import a PNG.")

    panel.dispatch(lambda: read_paste(panel.session.run, sequence, panel.stop, station), show, cancellable=True)


def choose(panel):
    if not ready(panel):
        return panel.message("Start in Ask", "Disconnect the selected window before importing a puzzle.")
    path = filedialog.askopenfilename(parent=panel.root, title="Choose a Sudoku screenshot",
                                      filetypes=[("PNG image", "*.png")])
    if not path or not ready(panel):
        return
    panel.reset()
    panel.stop.clear()
    panel.message("Reading clues locally", "Press Esc to cancel.")

    def show(board):
        if ready(panel) and not panel.stop.is_set():
            if board:
                Review(panel, board)
            else:
                panel.message("Could not read the grid", "Try cropping the PNG to one straight 9 × 9 grid "
                              "with visible dividers, 225–1800 pixels per side, up to 8 MB.")

    panel.dispatch(lambda: read(Path(path), panel.session.run, panel.stop), show, cancellable=True)


class Review:
    def __init__(self, panel, board):
        self.panel = panel
        self.cancelled = Event()
        self.timer = None
        self.pending = None
        self.steps = ()
        self.position = 0
        window = self.window = tk.Toplevel(panel.root)
        window.title("Review Sudoku")
        window.transient(panel.root)
        window.configure(bg=theme.BASE, padx=18, pady=16)
        window.bind("<Escape>", lambda _: self.close())
        window.bind("<Destroy>", self.destroyed)
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.title = tk.Label(window, text="Check every clue against the image", font=("Segoe UI", 14, "bold"),
                              bg=theme.BASE, fg=theme.TEXT)
        self.title.grid(row=0, columnspan=2, sticky="w")
        self.hint = tk.Label(window, text="Correct any ? marks. Clear a cell with Backspace or 0.",
                             bg=theme.BASE, fg=theme.MUTED)
        self.hint.grid(row=1, columnspan=2, sticky="w", pady=(2, 12))
        photo = tk.PhotoImage(master=window, data=board.png, format="png")
        left, top, right, bottom = board.bounds or (0, 0, photo.width(), photo.height())
        step = (max(right-left, bottom-top)+359)//360
        self.preview = tk.PhotoImage(master=window)
        window.tk.call(str(self.preview), "copy", str(photo), "-from", left, top, right, bottom,
                       "-subsample", step, step)
        tk.Label(window, image=self.preview, bg=theme.BASE).grid(row=2, column=0, padx=(0, 16))
        frame = tk.Frame(window, bg=theme.LINE)
        frame.grid(row=2, column=1)
        self.cells = []
        for i, ch in enumerate(board.grid):
            r, c = divmod(i, 9)
            cell = tk.Entry(frame, width=2, justify="center", font=("Segoe UI", 14),
                            bg=theme.FIELD, fg=theme.ERROR if ch == "?" else theme.TEXT,
                            insertbackground=theme.ACCENT, relief="flat", exportselection=False)
            if i in board.inferred:
                cell.configure(bg=theme.SELECTED, fg=theme.ACCENT)
            cell.grid(row=r, column=c, padx=(3 if c%3 == 0 else 1, 1),
                      pady=(3 if r%3 == 0 else 1, 1), ipady=2)
            cell.insert(0, "" if ch == "0" else ch)
            cell.bind("<Key>", lambda e, n=i: self.key(n, e))
            cell.bind("<<Paste>>", lambda _: "break")
            self.cells.append(cell)
        self.note = tk.Label(window, bg=theme.BASE, fg=theme.MUTED, wraplength=520, height=3,
                             text="Solve here keeps the puzzle in this window. Browser options send the clues to an offline board.")
        if board.inferred:
            self.note.configure(text=f"Check the highlighted clues inferred from Sudoku rules ({len(board.inferred)}).",
                                fg=theme.ACCENT)
        self.note.grid(row=3, columnspan=2, pady=12)
        self.review_note = self.note.cget("text")
        bar = self.bar = tk.Frame(window, bg=theme.BASE)
        bar.grid(row=4, columnspan=2, sticky="ew")
        tk.Button(bar, text="Cancel", command=self.close, relief="flat", bg=theme.SURFACE,
                  fg=theme.TEXT, padx=12).pack(side="left")
        self.actions = []
        for name, command in (("Solve here", self.solve_here), ("Solve in Edge", lambda: self.submit("Edge")),
                              ("Solve in Chrome", lambda: self.submit("Chrome"))):
            button = tk.Button(bar, text=name, command=command, relief="flat", padx=12,
                               bg=theme.PRIMARY if not self.actions else theme.SURFACE,
                               fg=theme.ON_PRIMARY if not self.actions else theme.TEXT)
            self.actions.append(button)
            button.pack(side="right", padx=4)
        self.replay = tk.Frame(window, bg=theme.BASE)
        for text, command in (("Edit clues", self.restore), ("Start", lambda: self.show(0)),
                              ("Previous", lambda: self.show(self.position-1)),
                              ("Next", lambda: self.show(self.position+1)), ("Solution", lambda: self.show(len(self.steps)))):
            tk.Button(self.replay, text=text, command=command, bg=theme.SURFACE, fg=theme.TEXT,
                      relief="flat", padx=12).pack(side="left", padx=4)
        self.replay.grid(row=4, columnspan=2, sticky="ew")
        self.replay.grid_remove()
        window.update_idletasks()
        theme.titlebar(window)
        window.grab_set()
        first = board.inferred[0] if board.inferred else 0
        self.cells[board.grid.index("?") if "?" in board.grid else first].focus_set()

    def solve_here(self):
        from .sudoku import walkthrough
        if self.pending or self.steps or not ready(self.panel) or self.panel.stop.is_set():
            return
        grid = "".join(cell.get() or "0" for cell in self.cells)
        if not re.fullmatch("[0-9]{81}", grid):
            return self.note.configure(text="Correct all unclear digits first.", fg=theme.ERROR)
        stop, cancelled = self.panel.stop, self.cancelled

        def check():
            if stop.is_set() or cancelled.is_set():
                raise InterruptedError

        self.note.configure(text="Checking for a unique solution… Esc to stop.", fg=theme.ACCENT)
        for cell in self.cells:
            cell.configure(state="readonly", readonlybackground=cell.cget("bg"))
        for button in self.actions:
            button.configure(state="disabled")
        self.pending = self.panel.executor.submit(walkthrough, grid, check)
        self.timer = self.window.after(16, self.poll)

    def destroyed(self, event):
        if event.widget == self.window:
            self.cancelled.set()
            if self.timer is not None:
                self.window.after_cancel(self.timer)
                self.timer = None

    def poll(self):
        self.timer = None
        if self.cancelled.is_set():
            return
        if not self.pending.done():
            self.timer = self.window.after(16, self.poll)
            return
        future, self.pending = self.pending, None
        try:
            status, steps = future.result()
        except (InterruptedError, ValueError):
            status, steps = "stopped", ()
        if self.panel.stop.is_set() or not ready(self.panel):
            return self.close()
        for button in self.actions:
            button.configure(state="normal")
        if not steps:
            for cell in self.cells:
                cell.configure(state="normal")
            message = {"ambiguous": "Multiple solutions. Check for missing clues.",
                       "complete": "This board is already solved.",
                       "invalid": "No solution. Check the clues against the image.",
                       "limit": "Search limit reached. Check the clues and try again."}
            self.note.configure(text=message.get(status, "Stopped. No clues changed."),
                                fg=theme.ACCENT if status == "complete" else theme.ERROR)
            return
        self.steps = steps
        self.title.configure(text="Solved locally")
        self.hint.configure(text="Mint digits fill the blanks. Use Previous and Next to review the reasoning.")
        self.bar.grid_remove()
        self.replay.grid()
        self.show(len(steps))
        self.cells[steps[-1][0]].focus_set()

    def show(self, position):
        previous = self.position
        self.position = max(0, min(len(self.steps), position))
        # Only update the range that changed and the two focus highlights.
        for n in range(max(0, min(previous, self.position)-1), max(previous, self.position)):
            i, digit, _ = self.steps[n]
            cell = self.cells[i]
            cell.configure(state="normal")
            cell.delete(0, "end")
            if n < self.position:
                cell.insert(0, digit)
            cell.configure(state="readonly", fg=theme.ACCENT,
                           readonlybackground=theme.SELECTED if n == self.position-1 else theme.FIELD)
        if self.position:
            reason = self.steps[self.position-1][2]
            self.note.configure(text=f"Step {self.position} of {len(self.steps)}   {reason}", fg=theme.TEXT)
        else:
            self.note.configure(text="Starting clues. Choose Next to see the first move.", fg=theme.TEXT)

    def restore(self):
        self.show(0)
        self.steps = ()
        for cell in self.cells:
            cell.configure(state="normal")
        self.replay.grid_remove()
        self.bar.grid()
        self.title.configure(text="Check every clue against the image")
        self.hint.configure(text="Correct any ? marks. Clear a cell with Backspace or 0.")
        self.note.configure(text=self.review_note, fg=theme.MUTED)

    def key(self, i, event):
        if self.steps and event.keysym in ("Left", "Right"):
            self.show(self.position + (1 if event.keysym == "Right" else -1))
            return "break"
        if self.pending or self.steps:
            return
        if event.keysym in ("Tab", "Escape"):
            return
        step = {"Up": -9, "Down": 9, "Left": -1, "Right": 1}.get(event.keysym)
        if event.keysym in ("BackSpace", "Delete") or re.fullmatch("[0-9]", event.char):
            cell = self.cells[i]
            cell.delete(0, "end")
            if re.fullmatch("[1-9]", event.char):
                cell.insert(0, event.char)
            cell.configure(fg=theme.ACCENT, bg=theme.FIELD)
            step = 1
        if step:
            self.cells[(i+step)%81].focus_set()
        return "break"

    def close(self):
        self.window.destroy()
        self.panel.message("Review closed", "No browser opened. The original image is unchanged.")

    def submit(self, browser):
        if self.pending or self.steps:
            return
        panel = self.panel
        grid = "".join(cell.get() or "0" for cell in self.cells)
        if not re.fullmatch("[0-9]{81}", grid):
            return self.note.configure(text="Correct all unclear digits first.", fg=theme.ERROR)
        if browser not in ("Chrome", "Edge") or not ready(panel) or panel.stop.is_set():
            return self.close()
        self.window.destroy()
        panel.entry.focus_set()
        panel.text.set("Open and solve Sudoku " + grid + " in " + browser)
        panel.open_destination()
