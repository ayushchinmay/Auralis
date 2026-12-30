"""One typed choice in a verified window. Catalog tools receive canonical commands only."""

import tkinter as tk
from tkinter import font
from typing import Callable, NamedTuple

from . import editors, navigation, theme, tool_choices
from .ollama import ProbeError
from .voice_popup import VoicePopup


_APPS = {app: navigation.APP_NAMES[app] for app in tool_choices.APPS}
_LIMIT = 5
_LOCKS = 0x02 | 0x10  # Caps Lock and Num Lock
_BUTTON1 = 0x100
_FIND = ("Find with local AI", None)
_OPEN = ("Find and open with local AI", None)
_OVER_BUDGET = "Too many steps. Try fewer tools."
_BROWSER_TASKS = ("switch", "undo_tab", "find", "find_tab", "topic", "topic_tab", "next", "previous", "measure")
_PUZZLE_TASKS = ("solve", "step", "check", "hint", "undo", "resume", "opening")


class _WindowAction(NamedTuple):
    """A fixed, single-window row. A missing request reserves the input without granting a route."""

    kind: str
    task: str = ""
    label: str = ""
    requires_click: bool = False
    request: Callable | None = None

    @property
    def click_only(self):
        return self.requires_click or self.task in ("undo_tab", "undo", "resume")


class ToolPopup(VoicePopup):
    """Share the non-grabbing Win32 tool window, positioning and Escape handling."""

    max_batch = 8
    direct = False

    def __init__(self, root, cancel, app, choose):
        super().__init__(root, cancel)
        if app not in _APPS:
            raise ValueError("Unsupported tool window")
        self._app, self._choose = app, choose
        self.entry = None
        self.rows = []
        self._items = ()
        self._selected = self._pressed = self._held = None
        self._query = ""
        self.plan_request = self.can_plan = self.recall = None
        self.prepare_request = None
        self.puzzle_choice = self.puzzle_request = None
        self.browser_choice = self.browser_request = None
        self._action = None
        self._proposal = self._reused = False
        self._costs = {}
        self._paths = {}

    def _build(self, scale):
        def px(n):
            return round(n * scale)

        surface = theme.SURFACE
        self.win.title("Open Computer Use · Quick tools")
        body = tk.Frame(self.win, bg=surface, padx=px(14), pady=px(12))
        body.pack(fill="both", expand=True, padx=1, pady=1)
        header = tk.Frame(body, bg=surface)
        header.pack(fill="x", pady=(0, px(10)))
        mark = tk.Canvas(header, width=px(25), height=px(24), bg=surface, bd=0, highlightthickness=0)
        mark.pack(side="left", padx=(px(3), px(7)))
        for x, y, size in ((10, 14, 10), (20, 5, 4)):
            mark.create_polygon([px(v) for dx, dy in (
                (0, -1), (.27, -.27), (1, 0), (.27, .27), (0, 1), (-.27, .27), (-1, 0), (-.27, -.27))
                for v in (x + size*dx, y + size*dy)], fill=theme.ACCENT)
        self._title = tk.Label(header, text="Open in " + _APPS[self._app], bg=surface, fg=theme.TEXT,
                               font=("Segoe UI", -px(17), "bold"), bd=0)
        self._title.pack(side="left")
        self._button = tk.Button(header, text="Cancel   Esc", command=self._stop, bg=theme.LINE, fg=theme.TEXT,
                                 activebackground=theme.HOVER, activeforeground=theme.TEXT, disabledforeground=theme.DIM,
                                 font=("Segoe UI", -px(12)), relief="flat", bd=0, highlightthickness=0,
                                 padx=px(10), pady=px(5), takefocus=False, cursor="hand2")
        self._button.pack(side="right")

        field = tk.Frame(body, bg=theme.FIELD, highlightthickness=1,
                         highlightcolor=theme.PRIMARY, highlightbackground=theme.LINE)
        field.pack(fill="x", pady=(0, px(8)))
        glass = tk.Canvas(field, width=px(20), height=px(20), bg=theme.FIELD, bd=0, highlightthickness=0)
        glass.pack(side="left", padx=(px(12), px(8)))
        glass.create_oval(px(2), px(2), px(13), px(13), outline=theme.ACCENT, width=px(2))
        glass.create_line(px(12), px(12), px(18), px(18), fill=theme.ACCENT, width=px(2))
        face = ("Segoe UI", -px(16))
        self.entry = entry = tk.Entry(field, bg=theme.FIELD, fg=theme.TEXT, insertbackground=theme.ACCENT,
                                      selectbackground=theme.SELECTED, selectforeground=theme.ACCENT,
                                      disabledbackground=theme.FIELD, disabledforeground=theme.MUTED,
                                      font=face, relief="flat", bd=0, highlightthickness=0, width=1,
                                      exportselection=False, state="disabled")
        entry.pack(side="left", fill="x", expand=True, pady=px(10), padx=(0, px(10)))
        prompt = "Find a tool, tab or page text" if self.browser_choice else "Find a tool or page"
        self._placeholder = tk.Label(field, text=prompt, bg=theme.FIELD, fg=theme.MUTED,
                                     font=face, bd=0, padx=0, pady=0, cursor="xterm")
        self._placeholder.bind("<Button-1>", lambda _: entry.focus_set())
        self._height = px(37)
        width = px(584 if self._app in tool_choices.SINGLE_APPS or self.plan_request and self.can_plan else 444)
        self._list = tk.Frame(body, bg=surface, height=self._height * _LIMIT, width=width)
        self._list.pack(fill="x")
        self._list.pack_propagate(False)
        self._label_width = width - px(34)
        self._empty = tk.Label(self._list, bg=surface, fg=theme.MUTED, font=("Segoe UI", -px(14)),
                               wraplength=self._label_width)
        self._row_font = font.Font(root=self.win, family="Segoe UI", size=-px(15))
        for index in range(_LIMIT):
            row = tk.Button(self._list, anchor="w", justify="left", font=self._row_font, fg=theme.TEXT,
                            bg=surface, relief="flat", bd=0, padx=px(13), pady=0, highlightthickness=0,
                            takefocus=False, cursor="hand2", command=lambda i=index: self._submit(i))
            # The native Button class also binds the space bar and key repeats.
            # Only a complete click on the same named result can invoke this row.
            row.bindtags((str(row), str(self.win)))
            row.bind("<ButtonPress-1>", lambda e, i=index: self._press(e, i))
            # A fast response must not turn the second half of a double-click
            # on Find into approval of the newly displayed plan.
            row.bind("<Double-ButtonPress-1>", lambda e, i=index: self._double_press(e, i))
            row.bind("<ButtonRelease-1>", lambda e, i=index: self._release(e, i))
            row.bind("<Enter>", lambda _, i=index: self._paint(i))
            row.bind("<Leave>", lambda _: self._paint())
            self.rows.append(row)
        tk.Frame(body, bg=theme.LINE, height=1).pack(fill="x", pady=(px(8), px(9)))
        self._hint = tk.Label(body, bg=surface, fg=theme.MUTED, font=("Segoe UI", -px(13)),
                              bd=0, anchor="w", padx=px(4), pady=0, width=1)
        self._hint.pack(fill="x")
        entry.configure(validate="key", validatecommand=(entry.register(self._edit), "%P", "%d"))
        entry.bind("<FocusOut>", self._disarm)
        entry.bind("<KeyPress>", self._disarm)
        for key in ("Return", "KP_Enter"):
            entry.bind("<KeyPress-" + key + ">", self._press)
            entry.bind("<KeyRelease-" + key + ">", self._release)
        entry.bind("<Up>", lambda e: self._move(e, -1))
        entry.bind("<Down>", lambda e: self._move(e, 1))

    def activate(self):
        if self._stage == "release" and self.visible():
            self._width = self.win.winfo_width()
            self._frame_height = self.win.winfo_height() - self._height * _LIMIT
            self._stage = "ready"
            self.entry.configure(state="normal")
            self.entry.master.configure(highlightbackground=theme.PRIMARY)
            self.entry.focus_set()
            self._edit(self.entry.get())

    def stage(self, name):
        if self._closed or self._stage == "cancelling":
            return
        self._stage = name
        self._disarm()
        if self.win is None:
            return
        self.entry.configure(state="disabled")
        self.entry.master.configure(highlightbackground=theme.LINE)
        if name == "release":
            self._edit("")
            self._hint.configure(text="Release the shortcut to start typing.")
        elif name == "planning":
            self._items, self._selected = (), None
            self._layout("Finding tools with local AI…")
            self._hint.configure(text="Opening automatically. Move the mouse or press Esc to stop."
                                 if self.direct else "Review the suggestion before opening. Esc cancels.")
        elif name == "working":
            title = "Opening in " + _APPS[self._app] + "…"
            if self._action:
                title = ("Playing the opening…" if self._action.task == "opening" else
                         "Working on Sudoku…" if self._action.kind == "puzzle" else
                         "Switching tabs…" if self._action.task in ("switch", "undo_tab") else "Finding text…")
            self._title.configure(text=title)
            self._hint.configure(text="Move the mouse or press Esc to stop.")
        elif name == "cancelling":
            self._button.configure(state="disabled")
            self._title.configure(text="Stopping…")
            self._hint.configure(text="Cancelling this request.")
        self._paint()

    def _eligible(self):
        return (self._action is None and bool(self._query and self._query.strip()) and callable(self.plan_request)
                and callable(self.can_plan) and self.can_plan(self._query) is True)

    def _match_action(self, kind):
        """Only an explicit non-match allows another search, including local AI."""
        if kind == "browser":
            choice, request, tasks = self.browser_choice, self.browser_request, _BROWSER_TASKS
        else:
            choice, request, tasks = self.puzzle_choice, self.puzzle_request, _PUZZLE_TASKS
        if not self._query or not self._query.strip() or choice is None:
            return None
        if not callable(choice):
            return _WindowAction(kind)
        try:
            row = choice(self._query)
        except (ProbeError, OSError, RuntimeError, TypeError, ValueError, tk.TclError):
            return _WindowAction(kind)
        if row is None:
            return None
        if (self._app not in ("chrome", "msedge") or not callable(request)
                or type(row) is not tuple or len(row) != 3 or type(row[0]) is not str or row[0] not in tasks
                or type(row[1]) is not str or not row[1].strip() or not row[1].isprintable()
                or type(row[2]) is not bool):
            return _WindowAction(kind)
        return _WindowAction(kind, *row, request)

    def _fits(self, command):
        # All individual catalog tools fit the default budget. Cache only
        # canonical commands for the life of this popup, never typed prefixes.
        if self.max_batch >= 8 and " then open " not in command:
            return True
        if command not in self._costs:
            steps = tool_choices.routes(self._app, command)
            if not steps:
                return False
            self._costs[command] = navigation.cost(steps)
        return self._costs[command] <= self.max_batch

    def _edit(self, query, action=None):
        # Validate the entire new entry, including a paste, before offering a
        # match. A rejected edit also clears any previously armed selection.
        if self._stage not in ("release", "ready"):
            return False
        self._disarm()
        self._proposal = self._reused = False
        valid = len(query) <= 120 and query.isascii() and query.isprintable()
        self._query = query if valid else None
        shown = query if valid else self.entry.get()
        if shown:
            self._placeholder.place_forget()
        else:
            self._placeholder.place(in_=self.entry, x=3, rely=.5, anchor="w")
        previous = self._action and self._action.kind
        self._action = self._match_action("browser") or self._match_action("puzzle")
        kind = self._action and self._action.kind
        if previous != kind or kind == "puzzle":
            prefix = {"browser": "Tabs and Find · ", "puzzle": "Sudoku in "}.get(kind, "Open in ")
            if kind == "puzzle" and self._action.task == "opening":
                prefix = "Password Game · "
            self._title.configure(text=prefix + _APPS[self._app])
        if self._action:
            self._items = ((self._action.label, None),) if self._action.request is not None else ()
            self._selected = 0 if self._items else None
            self._layout("Try a tab title or a quoted phrase in this window." if kind == "browser"
                         else "Unavailable here. Check the original board in Ask.")
            return valid
        matches = tool_choices.choices(self._app, query)[:_LIMIT] if valid else ()
        self._items = tuple(item for item in matches if self._fits(item[1]))
        exact = tool_choices.resolve(self._app, query) if query and self._items else None
        self._selected = next((i for i, (_, command) in enumerate(self._items) if command == exact), None)
        if not matches and self._eligible():
            self._items, self._selected = (_OPEN if self.direct else _FIND,), 0
            cached = self.recall(query) if self.recall else None
            if cached and self._fits(cached[1]):
                self._items = (cached,)
                self._proposal = self._reused = True
            elif action == "1" and self.prepare_request:
                # Let Tk apply the edit first. Never send the typed text
                # to the synthetic model loader.
                self.win.after_idle(self._prepare)
        self._layout(_OVER_BUDGET if matches else
                     "No matching tools" if valid else "Use one line of up to 120 characters.")
        return valid

    def _prepare(self):
        if (not self._closed and self._stage == "ready" and self._action is None and self.prepare_request
                and self._items in ((_FIND,), (_OPEN,)) and self.entry.get() == self._query):
            self.prepare_request()

    def _label(self, title):
        steps = title.split(" → ")
        if len(steps) > 2 or len(steps) == 2 and self._row_font.measure(title) > self._label_width:
            return "\n".join(f"{n}.   {step}" for n, step in enumerate(steps, 1))
        return title

    def _layout(self, message):
        # Shrink only below the last match. The search field, Cancel button
        # and every remaining hit target stay at their original coordinates.
        self._empty.place_forget()
        height = 0
        if not self._items:
            self._empty.configure(text=message)
            self._empty.place(relx=.5, rely=.5, anchor="center")
            height = max(self._height, self._empty.winfo_reqheight() + self._height // 4)
        for i, row in enumerate(self.rows):
            if i < len(self._items):
                text = self._label(self._items[i][0])
                row.configure(text=text)
                size = self._height + text.count("\n") * self._row_font.metrics("linespace")
                row.place(x=0, y=height, relwidth=1, height=size)
                height += size
            else:
                row.place_forget()
        self._list.configure(height=height)
        if self._stage in ("ready", "planning"):
            self.win.geometry(f"{self._width}x{self._frame_height + height}")
        self._paint()

    def _route_hint(self):
        if self._selected is None or self._app not in tool_choices.SINGLE_APPS:
            return None
        command = self._items[self._selected][1]
        if not command:
            return None
        # Show the actual menu path before approval. This comes from the
        # fixed editor manifest, never a model response or document title.
        if command not in self._paths:
            steps = tool_choices.routes(self._app, command)
            if len(steps) != 1:
                return None
            self._paths[command] = editors.DESTINATIONS[self._app][steps[0][1]].path
        return self._paths[command]

    def _paint(self, hover=None):
        active = self._stage == "ready"
        for i, row in enumerate(self.rows):
            selected = i == self._selected
            row.configure(bg=theme.SELECTED if selected else theme.HOVER if active and hover == i else theme.SURFACE,
                          fg=theme.ACCENT if selected else theme.TEXT, cursor="hand2" if active else "")
        if active:
            if self._action:
                if self._action.request is None:
                    self._hint.configure(text="No changes made   ·   Esc to close")
                    return
                action = "Click to approve" if self._action.click_only else "Press Enter or click"
                note = ("This window only" if self._action.kind == "browser" else
                        "Read only" if self._action.task in ("check", "hint") else "The site may see edits")
                self._hint.configure(text=f"{action}   ·   {note}   ·   Esc to stop")
                return
            hint = ("Press Enter to open matching tools in this window." if self._items == (_OPEN,) else
                    "Press Enter to find a tool. You can review it before opening." if self._items == (_FIND,) else
                    "Reused tool matches. Press Enter or click to open." if self._reused else
                    "Local AI suggestion. Press Enter or click to open." if self._proposal else
                    "Press Enter or click to open." if self._selected is not None else
                    "Use ↑ ↓ to select, then press Enter or click a result." if self._items else
                    "Try a different tool name.")
            path = self._route_hint()
            if path:
                prefix = "Verified earlier" if self._reused else "Local AI suggestion" if self._proposal else "Enter to open"
                hint = prefix + "   ·   " + path
            self._hint.configure(text=hint)

    def _disarm(self, event=None):
        self._pressed = None

    def _double_press(self, event, row):
        if self._proposal or self._action is not None:
            self._disarm()
            return "break"
        return self._press(event, row)

    def _move(self, event, delta):
        self._disarm()
        if self._stage == "ready" and self._items and not event.state & ~_LOCKS:
            if self._selected is None:
                self._selected = 0 if delta > 0 else len(self._items) - 1
            else:
                self._selected = (self._selected + delta) % len(self._items)
            self._paint()
        return "break"

    def _press(self, event, row=None):
        if row is None:
            if self._held is not None:
                return "break"
            self._held = event.keysym
        self._disarm()
        if self._action:
            if row is None and self._action.click_only:
                return "break"
            if row is not None and (row != 0 or event.widget is not self.rows[0] or self._held is not None
                                    or not event.widget.winfo_viewable()
                                    or not 0 <= event.x < event.widget.winfo_width()
                                    or not 0 <= event.y < event.widget.winfo_height()):
                return "break"
        # Allow lock indicators only. Alt, Ctrl, Shift and mouse chords cannot submit.
        if self._stage == "ready" and not event.state & ~_LOCKS:
            index = self._selected if row is None else row
            if index is not None and index < len(self._items):
                self._pressed = row, index
        return "break"

    def _release(self, event, row=None):
        pressed, self._pressed = self._pressed, None
        if row is None:
            key, self._held = self._held, None
            if key != event.keysym or self.win.focus_get() is not self.entry:
                return "break"
        elif not (0 <= event.x < event.widget.winfo_width() and 0 <= event.y < event.widget.winfo_height()):
            return "break"
        allowed = _LOCKS if row is None else _LOCKS | _BUTTON1
        if pressed and pressed[0] == row and not event.state & ~allowed:
            if row is None or event.widget is self.rows[pressed[1]]:
                self._submit(pressed[1], clicked=row is not None)
        return "break"

    def _submit(self, index, *, clicked=None):
        if (self._stage != "ready" or not self.visible() or not 0 <= index < len(self._items)
                or self.entry.get() != self._query or not self.rows[index].winfo_viewable()):
            return
        label, command = self._items[index]
        if self.rows[index].cget("text") != self._label(label):
            return
        action = self._action
        if action:
            # A Button.invoke() or keyboard auto-repeat is not a completed
            # click. Match task, caption and permission again on release.
            if (action.request is None or type(clicked) is not bool or not clicked and action.click_only
                    or self._items != ((action.label, None),)):
                return
            if self._match_action(action.kind) != action:
                self._items, self._action, self._selected = (), _WindowAction(action.kind), None
                self._layout("Action changed. Type your request again.")
                return
            self.stage("working")
            action.request(self._query, clicked)
            return
        if command is not None and not self._fits(command):
            self._items, self._selected, self._proposal = (), None, False
            self._layout(_OVER_BUDGET)
            return
        if command is None or self._proposal:
            if not self._eligible() or tool_choices.choices(self._app, self._query):
                self._edit(self._query)
                return
            if self._reused and (not self.recall or self.recall(self._query) != (label, command)):
                self._edit(self._query)
                return
            if command is None:
                if self._items != (_OPEN if self.direct else _FIND,):
                    self._edit(self._query)
                    return
                self.stage("planning")
                self.plan_request(self._query)
                return
        self._selected = index
        self.stage("working")
        self._choose(command)

    def close(self):
        super().close()
        self._query = self._action = None
        self.browser_request = self.browser_choice = None
        self.puzzle_request = self.puzzle_choice = None

    def approved_question(self):
        return self._query if self._proposal and self._stage == "working" else None

    def planned(self, row, message):
        """Only present a catalog destination. A result never invokes the tool."""
        if self._stage != "planning" or not self.visible():
            return
        self._disarm()
        self._stage = "ready"
        self.entry.configure(state="normal")
        self.entry.master.configure(highlightbackground=theme.PRIMARY)
        self.entry.focus_set()
        if self.entry.get() != self._query:
            self._edit(self.entry.get())
            return
        if row is not None:
            # Display fixed labels only, even for a malformed planner reply.
            message = "No matching tools"
            if type(row) is tuple and len(row) == 2 and self._eligible():
                steps = tool_choices.routes(self._app, row[1])
                canonical = tool_choices.row_for(self._app, steps)
                if canonical and canonical == row:
                    self._costs[row[1]] = navigation.cost(steps)
                    if self._costs[row[1]] <= self.max_batch:
                        self._items, self._selected, self._proposal = (canonical,), 0, True
                    else:
                        message = _OVER_BUDGET
        self._layout(message or "No matching tools")
        return self._items[0][1] if self._proposal and self._items else None
