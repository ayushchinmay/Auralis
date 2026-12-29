"""Read a printed Sudoku in a user-selected PNG without a model."""
from dataclasses import dataclass, replace
from pathlib import Path
import ctypes
import os
import re
import struct
import subprocess
import tkinter as tk
from tkinter import filedialog
import zlib

from . import theme
from .maintenance import safe
from .windows import compiled_helper, ProbeError

LIMIT = 8 << 20
PNG = b"\x89PNG\r\n\x1a\n"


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
                    or min(w, h) < 225 or max(w, h) > 2560 or w*h > 3_840_000):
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
            result = subprocess.run([exe], input=raster, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode == 0:
            return located(png, raster, result.stdout, stop)
    except (OSError, ValueError, subprocess.TimeoutExpired, ProbeError, zlib.error):
        return None


def ready(panel):
    return (not (panel.busy or panel.closing or panel.applying or panel.drawing or panel.target_image)
            and panel.countdown is None and panel.ask_mode.get() and panel.work.pid is None
            and not panel.pid_text.get().strip())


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
        window = self.window = tk.Toplevel(panel.root)
        window.title("Review Sudoku")
        window.transient(panel.root)
        window.configure(bg=theme.BASE, padx=18, pady=16)
        window.bind("<Escape>", lambda _: self.close())
        window.protocol("WM_DELETE_WINDOW", self.close)
        tk.Label(window, text="Check every clue against the image", font=("Segoe UI", 14, "bold"),
                 bg=theme.BASE, fg=theme.TEXT).grid(row=0, columnspan=2, sticky="w")
        tk.Label(window, text="Correct any ? marks. Clear a cell with Backspace or 0.",
                 bg=theme.BASE, fg=theme.MUTED).grid(row=1, columnspan=2, sticky="w", pady=(2, 12))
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
        self.note = tk.Label(window, bg=theme.BASE, fg=theme.MUTED,
                             text="Only the clues go to a new private, offline browser board.")
        if board.inferred:
            self.note.configure(text=f"Check the highlighted clues inferred from Sudoku rules ({len(board.inferred)}).",
                                fg=theme.ACCENT)
        self.note.grid(row=3, columnspan=2, pady=12)
        bar = tk.Frame(window, bg=theme.BASE)
        bar.grid(row=4, columnspan=2, sticky="ew")
        tk.Button(bar, text="Cancel", command=self.close, relief="flat", bg=theme.SURFACE,
                  fg=theme.TEXT, padx=12).pack(side="left")
        for name in ("Edge", "Chrome"):
            tk.Button(bar, text="Solve in "+name, command=lambda b=name: self.submit(b),
                      bg=theme.PRIMARY, fg=theme.ON_PRIMARY, relief="flat", padx=12).pack(side="right", padx=4)
        window.update_idletasks()
        theme.titlebar(window)
        window.grab_set()
        first = board.inferred[0] if board.inferred else 0
        self.cells[board.grid.index("?") if "?" in board.grid else first].focus_set()

    def key(self, i, event):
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
        self.panel.message("Review closed", "No puzzle opened.")

    def submit(self, browser):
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
