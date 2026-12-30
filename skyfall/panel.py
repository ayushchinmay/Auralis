"""Small, local Tk controller. All blocking accessibility and model work runs off the UI thread."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import os
import re
from queue import Empty, SimpleQueue
import time
from threading import Thread
import tkinter as tk

from . import app_choice, app_switch, chrome_intent, chrome_status, display_turn, here_commands, menu_intent, menu_path, sudoku_image, theme, workspace_plan
from .navigation import PREVIOUS_VIEW, continuing, next_goals, next_tool, permission_followup, repeated_goals
from .annotations import COLORS, TOOLS
from .ask import Workspace
from .editors import IMAGES as EDITOR_IMAGES, NAMES as EDITOR_NAMES
from .finder import LabelReview, eligible_label
from .interruption import ApprovalStop, input_boundary
from .ollama import ModelStop, Ollama, ProbeError
from .page_hints import PageHints
from .page_intent import Purpose as PagePurpose
from .probe import inventory
from .quick_voice import QuickVoice, voice_puzzle
from .routine_panel import RoutinePanel, routine_request
from .rule_play import LABELS as RULE_ACTIONS, NEW_GAME, can_finish, new_game, request as rule_request
from .session import Session
from . import system_status
from .settings_pages import CHILD_PAGES, PAGES as WINDOWS_PAGES, request as settings_request
from .settings_intent import question as settings_question
from . import powertoys
from .explorer_goals import needs_folder, request as explorer_request, with_folder, with_documents_and_downloads
from .explorer_goals import conversion
from .tabs import Strip
from .tree_goals import eligible as tree_eligible, is_continuation, menu_body, request as tree_request
from .voice import listen
from .views import Settings, label as view_label, meaning


BG = "#f4f6f8"
INK = "#162633"
GRAY = "#516473"
LINE = "#d6dfe6"
GREEN = "#056451"
MINT = "#c4f5de"
FONT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
PUZZLE_ACTIONS = ("Open board", "Open and solve", "Solve", "Fill one", "Check board", "Show hint", "Fix and solve", "Fix mistakes", "Resume Sudoku", "Undo cells")
WEB_ACTIONS = ("Find page", "Follow links", "Open site", "Search web", "Find topic", "Open both", "Switch or open")
TAB_ACTIONS = ("Open tab", "Find in tabs", "Open with OCR")
EXPLORER_ACTIONS = ("Open folder", "Show file", "Choose folder")
IMAGE_ACTIONS = ("Solve screenshot", "Solve clipboard")
SEQUENCE_ACTIONS = ("Open apps", "Run tools", "Run plan")


def _picked_window(panel):
    """Require an existing, writable Pick window connection with its original PID."""
    return (os.name == "nt" and panel.ask_mode.get() is True and isinstance(panel.target_image, str)
            and type(panel.work.pid) is int and panel.work.pid > 0
            and type(panel.work.handle) is int and panel.work.handle > 0 and panel.work.writable is True
            and panel.pid_text.get().strip() == str(panel.work.pid))


def _picked_code(panel):
    return _picked_window(panel) and panel.target_image.lower() == "code.exe"


def _game_browser(panel):
    return _picked_window(panel) and panel.target_image.lower() in ("chrome.exe", "msedge.exe")


def _tree_window(panel):
    return _picked_window(panel) and tree_eligible(panel.target_image)


def _tree_allowed(panel):
    goal = tree_request(panel.text.get(), panel.target_image)
    return (_tree_window(panel) and goal is not None and
            (not isinstance(goal, PagePurpose) or panel.ai.get() is True))


def _code_task(panel):
    """Keep a VS Code request out of generic checkbox and app navigation planning."""
    if os.name != "nt" or panel.ask_mode.get() is not True:
        return None
    from .code_appearance import request
    text = panel.text.get()
    task = request(text, "code.exe")
    if (task and task[0] in ("minimap", "statusbar", "sidebar", "panel", "layout") and _picked_window(panel) and not _picked_code(panel)
            and not re.search(r"\b(?:vs ?code|visual studio code|code)\b", text, re.I)):
        return None  # A different picked app can expose its own display controls.
    return task


def _desktop_tabs(panel):
    if not _picked_window(panel):
        return False
    from .tab_explore import eligible
    return eligible(panel.target_image)


def _desktop_goal(panel):
    if _desktop_tabs(panel):
        from .tab_explore import request
        goal = request(panel.text.get())
        if (goal and not goal.painted and not goal.inferred and _tree_window(panel)
                and getattr(panel, "ocr_offer", None) == (panel.work.pid, panel.work.handle, panel.text.get())):
            return request(goal.command() + " using windows ocr")
        if not goal or not goal.painted or _tree_window(panel):
            return goal


ERRORS = {
    "filter_window": "Choose a trusted WPF window with a single local filter and list.",
    "filter_no_match": "No unambiguous position matches a proper subset of this list.",
    "filter_stale": "The list changed or the review expired. Check the app before retrying.",
    "filter_occupied": "The app already has filter text. Open Computer Use will leave it untouched.",
    "filter_selection": "Choose a list with one existing selection to restore.",
    "filter_ambiguous": "The filter or list is ambiguous. Choose a simpler window.",
    "filter_protected": "An input is protected or editable. No filter allowed.",
    "filter_control": "This app needs one supported local Filter box and a standard WPF list.",
    "tabs_window": "Choose a running app's main window.",
    "named_missing": "No matching window. Enable Start apps if needed or open the app first. Check the batch limit.",
    "switch_missing": "No matching app window. Open the program first, then try switching again.",
    "switch_ambiguous": "Several windows match. Add a unique title, for example “Switch to Chrome window titled Project Atlas”.",
    "switch_title_missing": "No window title matched. Check the app name and use a few words from its title.",
    "named_ambiguous": "More than one window matches. Use Pick window to choose one.",
    "named_unavailable": "Could not verify a standard installation. Use Pick window to choose a trusted app.",
    "named_hidden": "Restore the window on this desktop and close any open dialog before trying again.",
    "named_changed": "The matching window changed. Check the app before trying again.",
    "named_focus": "Windows could not bring the app forward. Use Pick window instead.",
    "sequence_limit": "Too many steps including startup. Try fewer apps or views.",
    "launch_missing": "No supported installation found. Open the app yourself if you trust it.",
    "launch_ambiguous": "Multiple installations found. Open the one you want, then pick its window.",
    "launch_untrusted": "Could not verify the installed file and its publisher. Action blocked.",
    "launch_failed": "Windows could not start this application.",
    "launch_handoff": "A different process opened the window. Check the app and pick the window to continue.",
    "launch_timeout": "No ready window appeared in time. The app may still be starting. Check before retrying.",
    "tabs_ambiguous_strip": "Choose a window with exactly one accessible tab strip.",
    "tabs_cancelled": "Input or focus changed. If this repeats, try Settings → Limits & safety → Check input.",
    "tabs_sequence": "Use distinct destinations, such as “tab 2 then last tab”. Check the tab count and batch limit.",
    "workflow_unchanged": "A requested step is already set. Remove it and preview the remaining steps.",
    "tabs_replay_stale": "No verified sequence starts here. Restore the starting tab or preview a new sequence.",
    "tabs_input_unavailable": "Input could not be verified. Keep this panel in focus and try again.",
    "tabs_hidden": "Show the whole tab strip beside the panel and preview again.",
    "tabs_preview_only": "Moves need a local X11 session with one monitor. Turn off Allow tab moves to preview.",
    "tabs_unverified": "The app did not expose one stable, selectable set of tabs.",
    "tabs_unnamed": "The app did not provide names for all of its tabs.",
    "tabs_ocr": "Could not safely read these tab headers with Windows OCR. Check the layout and installed OCR languages.",
    "control_query": "Enter one visible control label, up to 120 characters.",
    "control_provider": "The accessibility provider changed or stopped responding. Reconnect to try again.",
    "control_cancelled": "Lookup cancelled.",
    "control_stale": "That hint expired. Preview the request again.",
    "labels_missing": "No eligible visible labels. Preview the request again to try a different method.",
    "control_budget": "The window was too large or slow to verify. Try a smaller window.",
    "crop_blocked": "Choose a non-editable canvas without child controls. Some apps cannot render a crop.",
    "crop_stale": "The preview expired or the window changed. Look up the label again.",
    "no_vision": "No local vision model passed the checks. Try a different label.",
    "tabs_stale": "The tab layout changed. Reconnect and try again.",
    "tabs_protected": "The app exposed a protected item or the selected page could not be verified. Check the open tab.",
    "tabs_postcondition": "Selection uncertain. Check the app before retrying.",
    "tabs_stale_after": "The layout changed during selection. Check the app.",
    "no_router": "No suitable local model. Direct commands still work.",
    "model_draining": "The previous model is being released. Direct commands still work. Try AI again shortly.",
    "model_preparing": "Local AI is still loading. Ask again when ready. Direct commands still work.",
    "daemon_busy": "Ollama is busy. Direct commands still work.",
    "vram_budget": "GPU memory is low. Close other GPU workloads or use a direct command.",
    "vram_unavailable": "GPU memory readings stopped. AI paused. Direct commands still work.",
    "probe_busy": "The model slot is busy or unavailable. Release AI in other Open Computer Use windows. Direct commands still work.",
    "unavailable": "Ollama is unavailable. Try a direct command.",
    "unexpected_residency": "The local model expired. Preview again to reconnect.",
    "model_changed": "Ollama could not confirm the same local model. Check the installed tag before retrying.",
    "eviction_failed": "Could not confirm model release. Check Ollama.",
    "atspi_unavailable": "Install the system AT-SPI and PyGObject bindings.",
    "ink_caption": "Use up to 60 characters on one line.",
    "ink_empty": "Enter a caption first to place a text label.",
    "ink_unavailable": "Drawing stopped. Try a smaller display or reopen the panel.",
    "native_build_failed": "Check the local .NET Framework installation.",
    "native_timeout": "The local helper timed out. Reconnect before retrying.",
    "voice_engine": "The offline Windows US English recognizer is unavailable. You can still type.",
    "voice_pack": "Open Settings → Voice to verify the English pack or switch back to Windows speech.",
    "voice_cancelled": "The voice request was discarded. Keep Open Computer Use in focus while speaking.",
    "voice_device": "Check the default microphone and Windows permission for desktop apps.",
    "view_window": "Choose a visible, trusted window with display checkboxes.",
    "view_missing": "No matching display checkbox. Check the visible settings in this window.",
    "view_ambiguous": "Multiple checkboxes match. No changes made.",
    "view_stale": "The layout or values changed, or the review expired. Preview again.",
    "view_expired": "Review expired. Check the app and preview again.",
    "view_hidden": "Uncover the checkbox and reconnect. Keep the panel beside the target.",
    "view_postcondition": "Unexpected change. Check the app before doing anything else.",
    "view_provider": "The app stopped responding or changed. Check its settings before reconnecting.",
    "view_request": "Use up to four distinct display settings per request.",
}


def foreground():
    """Return identity only. Never retrieve a window title or enumerate other apps."""
    import ctypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = ctypes.c_void_p
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    handle = user.GetForegroundWindow()
    pid = ctypes.c_uint32()
    if not handle or not user.GetWindowThreadProcessId(handle, ctypes.byref(pid)) or pid.value == os.getpid():
        raise ProbeError("tabs_window")
    return pid.value, handle


def scan_inventory(config, stop, results):
    """Read an existing service only. No Tk access, model lock or private server."""
    try:
        with stop:
            stop.check()
            client = Ollama(dict(config["ollama"], timeout_s=1))
            matches = inventory(client, config)
            stop.check()
        results.put({role: len(tags) for role, tags in matches.items()})
    except (ProbeError, OSError, ValueError):
        if not stop.cancelled.is_set():
            results.put(None)


@dataclass(frozen=True, repr=False)
class TopicOffer:
    store: PageHints
    purpose: PagePurpose
    via_menu: bool
    topic: str
    saved: bool
    retired: bool = False

    @property
    def can_preview(self):
        return self.saved and not self.retired


def _follow_tool(panel, text):
    if continuing(text):
        return True
    context = getattr(panel.work, "tool_context", None)
    if (context is None or os.name != "nt" or not panel.ask_mode.get() or panel.work.pid is not None
            or panel.target_image or panel.pid_text.get().strip()):
        return False
    return bool(repeated_goals(context, text, ai=panel.ai.get()))


class Panel(RoutinePanel, QuickVoice):
    def __init__(self, root, session, *, start_in_ask=False):
        self.root, self.session = root, session
        self.work = Workspace(session)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="desktop")
        self.release_job = None
        self.prepare_after_release = None
        self.resume_on_insert = False
        self.preparing = None
        self.voice_preparation = None
        self.voice_navigation = None
        self.inventory_stop = ModelStop()
        self.inventory_results = SimpleQueue()
        self.inventory_note = ""
        self.preparation_error = ""
        self.reported_release_failure = False
        self.busy = self.closing = False
        self.photos = self.documents = self.charts = self.video = None
        self.drawing = self.discard_result = False
        self.plan = self.countdown = None
        self.review_hint = None
        self.review_ticket = self.review_frame = self.review_timer = None
        self.buttons = []
        self.ai = tk.BooleanVar(value=False)
        self.ask_mode = tk.BooleanVar(value=start_in_ask)
        self.auto_open = tk.BooleanVar(value=False)
        self.auto_panels = tk.BooleanVar(value=False)
        self.auto_open.trace_add("write", lambda *_: self.auto_panels.set(False))
        self.allow_start = tk.BooleanVar(value=False)
        self.auto_sites = tk.BooleanVar(value=False)
        self.reviewed_web_request = None
        self.reviewed_chrome = None
        self.reviewed_menu = None
        self.reviewed_display = None
        self.reviewed_routine = self.routine_store = None
        self.menu_data = None
        self.approved_routines = {}
        self.auto_sudoku = tk.BooleanVar(value=False)
        self.target_image = None
        self.find_mode = tk.BooleanVar(value=False)
        self.view_mode = tk.BooleanVar(value=False)
        self.move_mode = tk.BooleanVar(value=False)
        self.stop = ApprovalStop()
        self.progress = SimpleQueue()
        self.tour_updates = SimpleQueue()
        self.applying = False
        self.voice_open = False
        self.voice_focus = None
        self.folder_origin = None
        self.voice_updates = SimpleQueue()
        self.text = tk.StringVar()
        root.title("Open Computer Use")
        root.configure(bg=theme.BASE)
        theme.titlebar(root)
        root.after_idle(lambda: theme.titlebar(root))
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", self.cancel)
        root.bind("<KeyRelease-Return>", self.enter)
        self.indicators = theme.check_images(root)
        self.draw()
        self.shortcut_store = self.reminder_store = self.next_due = None
        self.init_reminders(getattr(session.run, "preferences", None))
        if start_in_ask:
            self.mode_changed(initial=True)
        else:
            self.show_view(Strip(5, 1))
            self.reset()
        self.text.trace_add("write", lambda *_: self.reset() if not self.busy else None)
        self.pid_text.trace_add("write", self.pid_changed)
        self.auto_open.trace_add("write", self.work.plan_memory.disable)
        self.allow_start.trace_add("write", self.work.plan_memory.disable)
        self.entry.focus_set()
        self.idle_check = root.after(500, self.check_idle)

    def start_inventory(self):
        if not self.closing and self.session.config["ollama"].get("panel_inventory", False):
            Thread(target=scan_inventory, args=(self.session.config, self.inventory_stop, self.inventory_results),
                   name="skyfall-inventory", daemon=True).start()

    def inventory_update(self):
        try:
            counts = self.inventory_results.get_nowait()
        except Empty:
            return
        if counts is None:
            self.session.run.emit(dict(event="inventory", status="unavailable"))
            return
        for role, count in counts.items():
            self.session.run.emit(dict(event="inventory", role=role, matches=count, status="inventory"))
        n = counts["reflex_router"]
        self.inventory_note = f"At launch · {n} router " + ("match. " if n == 1 else "matches. ")

    def check_idle(self):
        if self.closing:
            return
        trail = self.work.last_menu
        if not self.busy and self.work.menu_meanings:
            menu_path.prune_meanings(self.work)
        if not self.busy and isinstance(trail, menu_path.Trail) and not trail.current(self.work):
            self.work.last_menu = None
        reading = getattr(self.work, "display_reading", None)
        if not self.busy and reading and not reading.current(self.work, (self.target_image or "").lower()):
            self.work.display_reading = self.reviewed_display = None
            self.controls()
        if getattr(self, "next_due", None) is not None:
            from datetime import datetime
            if datetime.now() >= self.next_due:
                self.update_due(self.open_items)
        self.inventory_update()
        if not self.reported_release_failure and not self.busy and self.session.models.failed.is_set():
            self.reported_release_failure = True
            self.ai.set(False)
            self.verified_tools = None
            self.reset()
            self.message("Check Ollama", ERRORS["eviction_failed"])
        if self.release_job is not None and self.release_job.done():
            pending = self.prepare_after_release is self.release_job
            self.prepare_after_release = None
            if self.release_job.cancelled() or self.release_job.exception() is not None:
                self.resume_on_insert = False
                self.ai.set(False)
                self.verified_tools = None
                self.reset()
                self.message("Check Ollama", ERRORS["eviction_failed"])
            self.release_job = None
            if pending:
                self.prepare_on_insert()
        deadline = self.session.release_at
        idle = not self.busy or (self.documents is not None and not self.documents.busy)
        if (idle and not self.session.models.busy and self.release_job is None
                and deadline is not None and time.monotonic() >= deadline):
            # A cancelled model worker owns cleanup. Keep the reviewed proposal intact.
            self.resume_on_insert = (self.ai.get() and self.session.config["ollama"].get("prepare_after_idle") is True)
            self.release_job = self.executor.submit(self.session.release_model)
        self.model_controls()
        self.idle_check = self.root.after(50 if self.release_job is not None else 500, self.check_idle)

    def model_controls(self):
        if self.preparing and self.preparing.done.is_set():
            reason = self.preparing.error
            self.preparing = None
            self.preparation_error = (ERRORS.get(reason, ERRORS["unavailable"])
                                      if reason not in (None, "control_cancelled") else "")
        deadline = self.session.release_at
        disabled = False
        if self.session.models.failed.is_set():
            label, disabled = "Check Ollama", True
        elif self.release_job is not None:
            label, disabled = "Releasing…", True
        elif self.preparing:
            disabled = self.preparing.signal.cancelled.is_set()
            label = "Stopping…" if disabled else "Loading · Stop"
        elif self.session.models.busy:
            label, disabled = "AI busy", True
        elif deadline is not None:
            label = f"Release · {max(0, int(deadline-time.monotonic()+.99))}s"
            self.preparation_error = ""
        else:
            label = "Prepare AI"
        self.prepare_button.configure(text=label, state="disabled" if disabled or self.busy else "normal")
        phase = self.session.model_phase
        progress = ""
        if phase and self.release_job is None and not self.session.models.failed.is_set():
            title, started = phase
            seconds = max(0, int(time.monotonic() - started))
            if seconds >= 1:
                progress = f"{title} · {seconds}s"
                if self.preparing and not self.busy and not self.documents and not disabled:
                    progress += " · Direct commands still work."
        self.ai_note.configure(text=progress or self.preparation_error or self.inventory_note +
                               "App labels and images require separate approval.")
        if self.documents:
            self.documents.prepare_button.configure(text=label,
                state="disabled" if disabled or self.documents.busy else "normal")
            self.documents.ai_note.configure(text=progress or self.preparation_error or self.documents.explanation)

    def cancel_preparation(self):
        return self.preparing is not None and self.preparing.cancel()

    def toggle_preparation(self):
        if (self.closing or self.release_job is not None
                or (self.documents.busy if self.documents else self.busy)):
            return
        self.resume_on_insert = False
        self.preparation_error = ""
        if not self.cancel_preparation() and not self.session.models.busy:
            if self.session.release_at is not None:
                self.release_job = self.executor.submit(self.session.release_model)
            else:
                try:
                    # A guarded request can share this load. The loader only receives
                    # synthetic probes and never owns the user's pending action.
                    self.preparing = self.session.prepare_model(helpers=self.documents is None, allow_wait=True)
                except (ProbeError, RuntimeError) as error:
                    self.preparation_error = ERRORS.get(str(error), ERRORS["unavailable"])
        self.model_controls()

    def label(self, parent, text, size=10, color=theme.TEXT, bold=False, **kwargs):
        return tk.Label(parent, text=text, fg=color, bg=parent["bg"], anchor="w",
                        font=(FONT, size, "bold" if bold else "normal"), **kwargs)

    def button(self, parent, text, command, bg=theme.SURFACE, fg=theme.TEXT, **padding):
        button = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                           font=(FONT, 10, "bold"), relief="flat", bd=0, cursor="hand2",
                           activeforeground=theme.TEXT, activebackground=theme.SELECTED, highlightthickness=0,
                           disabledforeground=theme.DIM if bg != theme.PRIMARY else theme.ON_PRIMARY,
                           padx=padding.get("x", 12), pady=padding.get("y", 8))
        self.buttons.append(button)
        return button

    def open_guide(self, initial=""):
        if self.busy or self.closing or self.applying or self.drawing or self.countdown is not None:
            return
        from .app_guide import GuideDialog
        self.reset()

        def available():
            return (os.name == "nt" and self.ask_mode.get() and not self.work.pid
                    and not self.pid_text.get().strip() and not self.target_image
                    and not self.busy and not self.closing and not self.applying
                    and not self.drawing and self.countdown is None)

        def preview_topic(command):
            if available():
                self.quick(command)

        def open_tool(tool):
            from .guide_tools import catalog
            if not available() or not any(tool in rows for _, rows in catalog()):
                return
            self.text.set(tool.command)
            expected = "Open Settings" if tool.app in ("windows", "powertoys") else "Open"
            if self.allow_start.get() == allow_start and self.navigation_action() == expected:
                self.open_destination()
            else:
                self.preview()

        named = available()
        allow_start = self.allow_start.get() if named else False
        return GuideDialog(self.root, initial, preview_topic=preview_topic if named else None,
                           open_tool=open_tool if named else None, allow_start=allow_start)

    def init_reminders(self, path):
        if path is None:
            return
        from .maintenance import profile, safe
        from .reminders import Reminders
        try:
            data = profile() / "data"
            if data / "config.local.yaml" != path:
                return
            safe(data.parent / ".owner")
            from .routines import Routines
            from .text_shortcuts import Shortcuts
            self.routine_store = Routines(data)
            self.menu_data = data
            self.shortcut_store = Shortcuts(data)
            self.reminder_store = Reminders(data)
            self.update_due(self.reminder_store.read()[1])
        except (OSError, ValueError, ProbeError, RecursionError):
            self.reminder_button.configure(text="Check reminders")

    def update_due(self, items):
        from datetime import datetime
        now = datetime.now()
        self.open_items = tuple(i for i in items if not i.done)
        due = sum(i.due <= now for i in self.open_items)
        self.next_due = min((i.due for i in self.open_items if i.due > now), default=None)
        self.reminder_button.configure(text=f"{due} due" if due else "Reminders",
                                       bg=theme.SELECTED if due else theme.BASE)
        self.root.title(f"Open Computer Use · {due} due" if due else "Open Computer Use")

    def open_shortcuts(self, request=""):
        if self.busy or self.closing or self.applying or self.drawing or self.countdown is not None:
            return
        self.reset()
        if self.shortcut_store is None:
            self.message("Shortcuts unavailable", "Use the installed panel with its default data folder.")
            return
        from .shortcut_dialog import ShortcutDialog
        return ShortcutDialog(self.root, self.shortcut_store, self.use_caption if os.name == "nt" else None, request)

    def use_caption(self, text):
        if self.busy or self.closing or self.drawing:
            return
        self.toggle_tools()
        self.caption.delete(0, "end")
        self.caption.insert(0, text)
        self.ink_note.configure(text="Choose Text only and click where the caption should appear. Esc cancels placement.")

    def open_reminders(self, request=""):
        if self.busy or self.closing or self.applying or self.drawing or self.countdown is not None:
            return
        self.reset()
        if self.reminder_store is None:
            self.message("Reminders unavailable", "Use the installed panel with its default data folder.")
            return
        from .reminder_dialog import ReminderDialog
        return ReminderDialog(self.root, self.reminder_store, self.update_due, request)

    def tour(self, *, first=False):
        from .welcome import show
        show(self, first=first)

    def open_settings(self, *, check_ai=False):
        if self.busy or self.closing or self.applying or self.drawing or self.countdown is not None:
            return
        from .preferences import SettingsDialog
        self.reset()
        dialog = SettingsDialog(self.root, self.session.config, getattr(self.session.run, "preferences", None),
                                artifact_root=getattr(self.session.run, "root", None))
        if check_ai and dialog.model_setup:
            def enable():
                if not self.ai.get() and not self.busy and not self.closing:
                    self.ai.set(True)
                    self.change_ai()
            dialog.select("Models")
            if not self.ai.get() and self.ask_mode.get() and dialog.config == self.session.config:
                dialog.model_setup.offer_activation(enable)
            dialog.model_setup.start()

    def draw(self):
        self.body = body = tk.Frame(self.root, bg=theme.BASE, padx=24, pady=20)
        body.pack(fill="both")
        header = tk.Frame(body, bg=theme.BASE)
        header.pack(fill="x", pady=(0, 16))
        logo = tk.Canvas(header, bg=theme.BASE, width=36, height=34, highlightthickness=0)
        logo.pack(side="left", padx=(0, 7))
        logo.create_polygon(1, 4, 31, 4, 16, 32, fill=theme.ACCENT)
        logo.create_polygon(4, 4, 14, 4, 20, 17, fill=theme.SELECTED)
        self.label(header, "Open Computer Use", 14, bold=True).pack(side="left")
        self.button(header, "Settings", self.open_settings, theme.BASE, theme.ACCENT, x=6).pack(side="left", padx=6)
        if os.name == "nt":
            self.button(header, "Tour", self.tour, theme.BASE, theme.ACCENT, x=5).pack(side="left")
            self.toggle = self.button(header, "Draw on screen", self.toggle_tools, theme.SELECTED, theme.ACCENT)
            self.toggle.pack(side="right")
            self.button(header, "Clear marks", self.clear_marks, theme.BASE, theme.MUTED).pack(side="right")
            self.tools = self.palette(body)
        else:
            self.label(header, "AT-SPI", 9, theme.MUTED, True).pack(side="right")
        self.photo_button = self.button(header, "Photos", self.open_photos, theme.BASE, theme.ACCENT, x=8)
        self.photo_button.pack(side="right")
        self.document_button = self.button(header, "Write", self.open_documents, theme.BASE, theme.ACCENT, x=6)
        self.document_button.pack(side="right")
        convert = tk.Menubutton(header, text="Convert ▾", bg=theme.BASE, activebackground=theme.SELECTED, activeforeground=theme.ACCENT, fg=theme.ACCENT, font=(FONT, 10, "bold"))
        menu = tk.Menu(convert, tearoff=False)
        menu.add_command(label="Pie chart to bars", command=self.open_chart)
        menu.add_command(label="PDF table to Excel", command=lambda: self.open_chart(True))
        menu.add_command(label="Find a video frame", command=self.open_video)
        if os.name == "nt":
            menu.add_command(label="Paste and solve Sudoku", command=lambda: sudoku_image.paste(self))
            menu.add_command(label="Sudoku from PNG...", command=lambda: sudoku_image.choose(self))
        convert.configure(menu=menu)
        convert.pack(side="right")
        self.navigator = outer = tk.Frame(body, bg=theme.BASE)
        outer.pack(fill="x")
        card = tk.Frame(outer, bg=theme.SURFACE, padx=14, pady=12, highlightbackground=theme.LINE, highlightthickness=1)
        card.pack(fill="x")
        line = tk.Frame(card, bg=theme.SURFACE)
        line.pack(fill="x", pady=(0, 8))
        self.target = self.label(line, "Practice", 11, bold=True)
        self.target.pack(side="left")
        self.position = self.label(line, "", 10, theme.ACCENT, True)
        self.position.pack(side="right")
        row = tk.Frame(card, bg=theme.SURFACE)
        row.pack(fill="x")
        if os.name == "nt":
            self.pick = self.button(row, "Pick window", self.pick_window, theme.SELECTED, theme.ACCENT)
            self.pick.pack(side="left", padx=(0, 8))
        self.label(row, "PID", 9, theme.MUTED).pack(side="left", padx=(2, 5))
        self.pid_text = tk.StringVar()
        self.pid = tk.Entry(row, width=7, textvariable=self.pid_text, bg=theme.BASE, relief="flat", fg=theme.TEXT, insertbackground=theme.TEXT, disabledbackground=theme.SURFACE, font=(FONT, 11))
        self.pid.pack(side="left", ipady=6)
        self.button(row, "Connect", self.connect, theme.BASE, theme.ACCENT, x=8).pack(side="left", padx=(4, 0))
        if os.name == "nt":
            self.routine_button = self.button(row, "Routines", self.open_routines, theme.SELECTED, theme.ACCENT, x=9)
        self.button(row, "Practice", self.practice, theme.SURFACE, theme.MUTED, x=6).pack(side="right")
        modes = tk.Frame(card, bg=theme.SURFACE)
        modes.pack(fill="x", pady=(9, 0))

        def option(title, variable):
            def choose():
                if variable is self.ask_mode:
                    self.find_mode.set(False)
                    self.view_mode.set(False)
                    self.move_mode.set(False)
                elif variable is self.move_mode:
                    self.find_mode.set(False)
                else:
                    self.ask_mode.set(False)
                    self.move_mode.set(False)
                    (self.view_mode if variable is self.find_mode else self.find_mode).set(False)
                self.mode_changed()
            control = tk.Checkbutton(modes, text=title, variable=variable, command=choose,
                                     selectcolor=theme.SURFACE, highlightbackground=theme.SURFACE, **self.indicators,
                                     font=(FONT, 10, "bold"), fg=theme.ACCENT, bg=theme.SURFACE,
                                     activebackground=theme.SURFACE, activeforeground=theme.ACCENT, anchor="w", padx=0, cursor="hand2")
            control.pack(side="left", padx=(0, 12))
            return control
        self.ask_button = option("Ask", self.ask_mode)
        self.mode_button = option("Find controls", self.find_mode)
        if os.name == "nt":
            self.view_button = option("View settings", self.view_mode)
            self.view_menu = tk.Menu(self.root, tearoff=False)
        else:
            self.move_button = option("Allow tab moves", self.move_mode)
        self.strip = tk.Frame(card, bg=theme.SURFACE)
        self.labels = []
        for i in range(1, 6):
            tab = self.label(self.strip, f"Tab {i}", 10, theme.MUTED, True, pady=4)
            tab.configure(anchor="center")
            tab.pack(side="left", padx=2, fill="x", expand=True)
            self.labels.append(tab)
        heading = tk.Frame(outer, bg=theme.BASE)
        heading.pack(fill="x", pady=(12, 5))
        self.question = self.label(heading, "Where should I point or move?", 11, bold=True)
        self.question.pack(side="left")
        self.button(heading, "App guide", self.open_guide, theme.BASE, theme.ACCENT, y=4).pack(side="right")
        self.button(heading, "Shortcuts", self.open_shortcuts, theme.BASE, theme.ACCENT, x=6, y=4).pack(side="right")
        self.reminder_button = self.button(heading, "Reminders", self.open_reminders, theme.BASE, theme.ACCENT, x=6, y=4)
        self.reminder_button.pack(side="right")
        if os.name == "nt":
            self.voice_button = self.button(heading, "Voice", self.offer_voice, theme.SELECTED, theme.ACCENT, y=4)
            self.voice_button.pack(side="right")
            self.tool_toggle = self.button(heading, "Quick bar", self.toggle_tool_shortcut,
                                           theme.SELECTED, theme.ACCENT, x=9, y=4)
        field = tk.Frame(outer, bg=theme.SURFACE, highlightbackground=theme.LINE, highlightthickness=1)
        field.pack(fill="x")
        self.entry = tk.Entry(field, textvariable=self.text, width=26, font=(FONT, 12),
                              bd=0, fg=theme.TEXT, bg=theme.SURFACE, insertbackground=theme.TEXT, disabledbackground=theme.SURFACE)
        if self.session.config["ollama"].get("prepare_after_idle") is True:
            # Tk passes only the edit type. A StringVar update from a shortcut or voice is -1.
            self.entry.configure(validate="key", validatecommand=(self.entry.register(self.on_edit), "%d"))
        self.entry.pack(side="left", fill="x", expand=True, padx=12, ipady=12)
        self.button(field, "Preview", self.preview, theme.PRIMARY, theme.ON_PRIMARY, x=16, y=12).pack(side="right")
        self.repeat_context = None
        self.open_button = self.button(field, "Open", self.open_destination, theme.SELECTED, theme.ACCENT, y=12)
        self.auto_toggle = tk.Checkbutton(outer, text="Open browser tools or switch tabs by title on Enter or voice",
                                          selectcolor=theme.BASE, highlightbackground=theme.BASE, **self.indicators,
                                          variable=self.auto_open, font=(FONT, 10, "bold"), fg=theme.ACCENT, bg=theme.BASE,
                                          activebackground=theme.BASE, activeforeground=theme.ACCENT, command=self.reset, cursor="hand2", padx=0)
        self.panel_toggle = tk.Checkbutton(outer, text="Also show or hide tool panels on Enter or voice",
                                          variable=self.auto_panels, selectcolor=theme.BASE, **self.indicators,
                                          font=(FONT, 10, "bold"), fg=theme.ACCENT, bg=theme.BASE,
                                          activebackground=theme.BASE, activeforeground=theme.ACCENT,
                                          highlightbackground=theme.BASE, command=self.reset, cursor="hand2", padx=0)
        self.launch_toggle = tk.Checkbutton(outer, text="Start apps if needed", variable=self.allow_start,
                                            selectcolor=theme.BASE, highlightbackground=theme.BASE, **self.indicators,
                                            font=(FONT, 10, "bold"), fg=theme.ACCENT, bg=theme.BASE,
                                            activebackground=theme.BASE, activeforeground=theme.ACCENT,
                                            command=self.reset, cursor="hand2", padx=0)
        self.site_toggle = tk.Checkbutton(outer, text="Visit known sites or follow docs links on Enter or voice",
                                          variable=self.auto_sites, selectcolor=theme.BASE, **self.indicators,
                                          font=(FONT, 10, "bold"), fg=theme.ACCENT, bg=theme.BASE,
                                          activebackground=theme.BASE, activeforeground=theme.ACCENT,
                                          highlightbackground=theme.BASE, command=self.reset, cursor="hand2", padx=0)
        self.sudoku_toggle = tk.Checkbutton(outer, text="Solve Sudoku from images or fill boards on Enter or voice",
                                            variable=self.auto_sudoku, selectcolor=theme.BASE, **self.indicators,
                                            font=(FONT, 10, "bold"), fg=theme.ACCENT, bg=theme.BASE,
                                            activebackground=theme.BASE, activeforeground=theme.ACCENT,
                                            highlightbackground=theme.BASE, command=self.reset, cursor="hand2", padx=0)
        quick = tk.Frame(outer, bg=theme.BASE)
        quick.pack(fill="x", pady=(9, 16))
        self.shortcuts = []
        for i, key in enumerate(("First", "Previous", "Next", "Last")):
            button = self.button(quick, key, lambda n=i: self.shortcut(n), theme.SURFACE, theme.ACCENT, x=8)
            button.pack(side="left", expand=True, fill="x", padx=(0, 5 if i < 3 else 0))
            self.shortcuts.append(button)
        if os.name == "nt":
            from .launch import CATALOG
            self.app_choices = tk.Frame(outer, bg=theme.SURFACE, padx=6, pady=6)
            self.label(self.app_choices, "Preview an app, folder or Windows page", 10, theme.ACCENT, True).grid(
                row=0, column=0, columnspan=3, sticky="w", padx=5, pady=(0, 4))
            for i, name in enumerate(sorted(item.title for item in CATALOG.values())):
                self.app_choices.columnconfigure(i % 3, weight=1, uniform="apps")
                self.button(self.app_choices, name, lambda value=name: self.choose_app(value),
                            theme.BASE, theme.TEXT, x=6, y=4).grid(row=1+i//3, column=i%3, padx=3, pady=2, sticky="ew")
            switch = tk.Menubutton(self.app_choices, text="Switch to ▾", bg=theme.SELECTED,
                                   fg=theme.ACCENT, activebackground=theme.BASE, activeforeground=theme.TEXT,
                                   font=(FONT, 10, "bold"))
            switch.grid(row=1+len(CATALOG)//3, column=len(CATALOG)%3, padx=3, pady=2, sticky="ew")
            colors = dict(tearoff=False, bg=theme.BASE, fg=theme.TEXT, activebackground=theme.SELECTED,
                          activeforeground=theme.ACCENT)
            self.switch_menu = tk.Menu(switch, **colors)
            switch.configure(menu=self.switch_menu)
            titles = sorted(app_switch.APPS, key=str.casefold)
            for start in range(0, len(titles), 14):
                group = titles[start:start+14]
                choices = tk.Menu(self.switch_menu, **colors)
                self.switch_menu.add_cascade(label=group[0] + " – " + group[-1], menu=choices)
                for title in group:
                    choices.add_command(label=title, command=lambda value=title: self.choose_app(value, switch=True))
            places = ("Downloads folder", "Documents folder", "Pictures folder",
                      "Screenshots folder", "Camera Roll folder", "Saved Pictures folder",
                      "Windows Settings", "Sound settings", "Display settings")
            for i, name in enumerate(places):
                self.button(self.app_choices, name, lambda value=name: self.choose_app(value),
                            theme.SELECTED, theme.ACCENT, x=6, y=4).grid(
                                row=2+len(CATALOG)//3+i//3, column=i%3, padx=3, pady=2, sticky="ew")
        self.note = note = tk.Frame(outer, bg=theme.NAV, padx=16, pady=13)
        note.pack(fill="x")
        self.summary = self.label(note, "", 14, theme.ACCENT, True, width=33)
        self.summary.pack(fill="x")
        self.detail = self.label(note, "", 10, "#e1e9ed", justify="left", wraplength=390, height=2, width=48)
        self.detail.pack(fill="x", pady=(3, 10))
        from .navigation import APP_NAMES
        self.tool_options = tk.Frame(note, bg=theme.NAV)
        self.tool_options.columnconfigure((0, 1), weight=1, uniform="tools")
        self.tool_buttons = {key: self.button(self.tool_options, name, lambda app=key: self.choose_tool_app(app),
                                              theme.SELECTED, theme.ACCENT, x=4, y=6)
                             for key, name in APP_NAMES.items()}
        self.tool_offer = None
        self.file_choice = None
        self.folder_options = tk.Frame(note, bg=theme.NAV)
        for i, folder in enumerate(("downloads", "documents", "desktop", "pictures", "music", "videos",
                                    "screenshots", "camera roll", "saved pictures")):
            self.folder_options.columnconfigure(i % 3, weight=1)
            self.button(self.folder_options, folder.title(), lambda key=folder: self.choose_file_folder(key),
                        theme.SELECTED, theme.ACCENT, x=5, y=4).grid(row=i//3, column=i%3, sticky="ew", padx=2, pady=2)
        self.paired_folders = self.button(self.folder_options, "Documents and Downloads",
                                          lambda: self.choose_file_folder(None),
                                          theme.SELECTED, theme.ACCENT, x=5, y=4)
        self.file_options = tk.Frame(note, bg=theme.NAV)
        for order in ("newest", "oldest", "largest", "smallest"):
            self.button(self.file_options, order.title(), lambda key=order: self.select_match(key),
                        theme.SELECTED, theme.ACCENT, x=8, y=6).pack(side="left", padx=(0, 6))
        self.site_fallback = self.button(note, "", lambda: None, theme.SELECTED, theme.ACCENT, y=6)
        self.remaining_request = None
        self.remaining_button = self.button(note, "Review remaining steps", self.stage_remaining,
                                            theme.SELECTED, theme.ACCENT, y=6)
        self.topic_row = tk.Frame(note, bg=theme.NAV)
        self.topic_save = self.button(self.topic_row, "", self.change_topic, theme.SELECTED, theme.ACCENT, y=5)
        self.topic_save.pack(side="left")
        self.topic_use = self.button(self.topic_row, "Preview shortcut", self.preview_topic, theme.LINE, theme.TEXT, y=5)
        self.category_review = None
        self.category_button = self.button(note, "", self.change_category, theme.SELECTED, theme.ACCENT, y=5)
        self.menu_hint_button = self.button(note, "", self.change_menu_hint, theme.SELECTED, theme.ACCENT, y=5)
        self.plan_button = self.button(note, "", self.toggle_plan, theme.SELECTED, theme.ACCENT, y=5)
        self.forget_plan_button = self.button(note, "Forget plan", self.forget_plan, theme.LINE, theme.TEXT, y=5)
        actions = tk.Frame(note, bg=theme.NAV)
        actions.pack(fill="x")
        self.undo = self.button(actions, "Review undo", lambda: self.quick("undo"), theme.LINE, theme.TEXT)
        self.undo.pack(side="left")
        self.replay = self.button(actions, "Replay", lambda: self.quick("replay"), theme.LINE, theme.TEXT, x=9)
        self.replay.pack(side="left", padx=(6, 0))
        self.apply = self.button(actions, "Apply move", self.confirm, theme.SELECTED, theme.ACCENT)
        self.apply.pack(side="right")
        self.remember = self.button(actions, "Remember hint", self.save_hint, theme.SELECTED, theme.ACCENT)
        self.crop_button = self.button(actions, "Review crop", self.pick_crop, theme.SELECTED, theme.ACCENT)
        self.names_button = self.button(actions, "Review labels", self.pick_labels, theme.SELECTED, theme.ACCENT)
        self.forget = self.button(actions, "Forget hints", self.forget_hints, theme.LINE, theme.TEXT)
        ai_row = tk.Frame(outer, bg=theme.BASE)
        ai_row.pack(fill="x", pady=(10, 1))
        self.prepare_button = self.button(ai_row, "Prepare AI", self.toggle_preparation, theme.SELECTED, theme.ACCENT, x=8, y=4)
        self.prepare_button.pack(side="right")
        self.checkbox = tk.Checkbutton(ai_row, text="Use local AI for unfamiliar phrases", variable=self.ai,
                                       selectcolor=theme.BASE, highlightbackground=theme.BASE, **self.indicators,
                                       font=(FONT, 10, "bold"), fg=theme.TEXT, bg=theme.BASE, activebackground=theme.BASE, activeforeground=theme.ACCENT,
                                       command=self.change_ai, cursor="hand2", anchor="w", padx=0)
        self.checkbox.pack(side="left")
        self.ai_note = self.label(outer, "", 9, theme.MUTED, wraplength=420, justify="left")
        self.ai_note.pack(fill="x")
        if os.name == "nt":
            self.voice_card = card = tk.Frame(outer, bg=theme.NAV, padx=16, pady=13)
            self.voice_title = self.label(card, "", 14, theme.ACCENT, True)
            self.voice_title.pack(fill="x")
            self.voice_detail = self.label(card, "", 10, "#e1e9ed", justify="left", wraplength=550, height=3)
            self.voice_detail.pack(fill="x", pady=(3, 10))
            self.folder_consent = tk.BooleanVar(value=False)
            self.folder_toggle = tk.Checkbutton(
                card, text="Listen again once if a file request needs a folder", variable=self.folder_consent,
                selectcolor=theme.BASE, highlightbackground=theme.NAV, **self.indicators,
                font=(FONT, 10), fg=theme.TEXT, bg=theme.NAV, activebackground=theme.NAV,
                activeforeground=theme.ACCENT, cursor="hand2", padx=0)
            # These controls stay active while normal actions are locked.
            row = tk.Frame(card, bg=theme.NAV)
            row.pack(fill="x")
            self.voice_back = tk.Button(row, text="Cancel", command=self.cancel, bg=theme.LINE, fg=theme.TEXT,
                                        relief="flat", padx=14, pady=8, font=(FONT, 10, "bold"))
            self.voice_back.pack(side="left")
            self.voice_start = tk.Button(row, text="Listen once", command=self.start_voice, bg=theme.SELECTED, fg=theme.ACCENT,
                                         relief="flat", padx=14, pady=8, font=(FONT, 10, "bold"))
            self.voice_start.pack(side="right")
            self.voice_wake = tk.Button(row, text="Arm wake phrase", command=lambda: self.start_voice(wake=True),
                                        bg=theme.LINE, fg=theme.TEXT, relief="flat", padx=12, pady=8,
                                        font=(FONT, 10, "bold"))
            self.voice_wake.pack(side="right", padx=10)
            self.shortcut_row = tk.Frame(card, bg=theme.NAV)
            self.shortcut_toggle = tk.Button(
                self.shortcut_row, command=self.toggle_voice_shortcut, bg=theme.SELECTED, fg=theme.ACCENT,
                activebackground=theme.HOVER, activeforeground=theme.TEXT, cursor="hand2",
                relief="flat", padx=8, pady=5, font=(FONT, 10, "bold"))
            self.shortcut_toggle.pack(fill="x")
            self.label(self.shortcut_row, "Listen once. “Here” uses your current Chrome, Edge or VS Code window.",
                       9, theme.MUTED, wraplength=550).pack(pady=(3, 0))
            # Begin on release so the activating keystroke cannot invalidate the turn.
            armed_key = None

            def arm_key(event):
                nonlocal armed_key
                if event is None:
                    armed_key = None
                    return
                armed_key = event.widget, event.keysym
                return "break"

            def release_key(event):
                match = armed_key == (event.widget, event.keysym)
                arm_key(None)
                if match:
                    event.widget.invoke()
                return "break"

            for button in (self.voice_start, self.voice_wake, self.shortcut_toggle):
                button.bind("<FocusOut>", lambda _: arm_key(None))
                for key in ("space", "Return"):
                    button.bind(f"<KeyPress-{key}>", arm_key)
                    button.bind(f"<KeyRelease-{key}>", release_key)

    def show_voice_card(self):
        # Hide disabled typing controls so consent and Cancel remain visible
        # on smaller displays. Keep the session permissions in view.
        self.entry.master.pack_forget()
        self.shortcuts[0].master.pack_forget()
        self.note.pack_forget()
        self.voice_card.pack(fill="x", before=self.checkbox.master)

    def offer_voice(self):
        if self.busy or self.drawing or self.closing or self.view_mode.get() or os.name != "nt":
            return
        self.reset()
        self.busy = self.voice_open = True
        self.controls()
        self.show_voice_card()
        self.folder_consent.set(False)
        if self.ask_mode.get() and not self.work.pid and not self.pid_text.get().strip() and not self.target_image:
            self.folder_toggle.pack(before=self.voice_back.master, anchor="w", pady=(0, 8))
        self.voice_start.configure(state="normal")
        self.voice_wake.configure(state="normal")
        self.shortcut_toggle.configure(state="normal")
        self.offer_shortcut()
        self.voice_back.focus_set()
        natural = self.session.config.get("voice", {}).get("vosk") is True
        self.voice_title.configure(text="One voice request · Vosk" if natural else "One voice request", fg=theme.ACCENT)
        phrase = self.session.config.get("voice", {}).get("wake_phrase", "Hey cursor")
        self.voice_detail.configure(text=f'Listen once for 7 seconds or wait up to 2 minutes for “{phrase}” first. '
                                         'Local microphone only. No audio saved. Stay in this window.')
        if self.auto_open.get():
            self.voice_detail.configure(text=f'Say “{phrase}” when armed, then wait for Listening. '
                                             'Tools and tab switches run automatically. Audio stays local.')
            if self.work.pid is None:
                self.voice_detail.configure(text='Name the app in your request. A matching window will come forward '
                                                 'and open the tool or matching tab. Stay here while speaking.')
                if self.allow_start.get():
                    self.voice_detail.configure(text='Voice can show local files and open apps, tools, tabs or Settings. '
                                                     'Apps may restore sessions or connect to the network.')
        if self.auto_sudoku.get():
            tools = " Browser tools can also open." if self.auto_open.get() else ""
            example = "Solve Sudoku" if self.work.pid or self.work.sudoku_target else "Solve Sudoku in Chrome"
            self.voice_detail.configure(text=f'After “{phrase}”, wait for Listening. “{example}” will fill the board.'
                                             + tools + " Audio stays local.")
        if self.auto_sites.get():
            self.voice_detail.configure(text="Recognized website requests can contact sites immediately. "
                                             "Use public site names. Search terms always need a click.")
        if self.routine_scope() and self.work.plan_memory.repeat(self.allow_start.get()):
            self.voice_title.configure(text="Voice · “Run my plan” enabled")
        if _desktop_tabs(self):
            mode = "The cursor can switch tabs immediately." if self.auto_open.get() else "You can review before moving."
            if self.auto_panels.get() and _tree_window(self):
                mode = "Tabs and tool panels can change immediately."
            example = "Open the Playback tab"
            if _tree_window(self) and self.work.panel_names:
                example = f"Open the {self.work.panel_names[0].title()} panel"
            self.voice_detail.configure(text=f'After “{phrase}”, wait for Listening. Try “{example}”. '
                                             + mode)
        elif _picked_code(self):
            if self.auto_panels.get():
                self.voice_detail.configure(text='Try “Show panel” or “Hide primary side bar”. '
                                                 'Panel and sidebar requests run immediately.')
                return
            mode = "Tools open automatically. " if self.auto_open.get() else ""
            self.voice_detail.configure(text=f'After “{phrase}”, wait for Listening. Try “Hide minimap”. '
                                             + mode + "Appearance changes always need a click.")

    def start_voice(self, *, wake=False, shortcut_origin=None):
        if not self.voice_open or self.voice_focus is not None or self.closing:
            return
        try:
            origin = input_boundary()
            if shortcut_origin is not None:
                if (origin != shortcut_origin or wake or self.shortcut_kind != "voice"
                        or not self.shortcut_scope() or self.shortcut_popup is None
                        or origin[1] != self.shortcut_popup.hwnd() or not self.shortcut_popup.visible()):
                    return self.cancel()
            elif self.shortcut_popup is not None:
                return self.cancel()
            self.voice_focus = focus = origin[1]
        except ProbeError:
            self.cancel()
            self.message("Voice unavailable", ERRORS["voice_cancelled"])
            return
        find, ask = self.find_mode.get(), self.ask_mode.get()
        browser = self.target_image if ask else None
        if ask and self.work.pid is None and not self.pid_text.get().strip():
            browser = "puzzle" if self.work.sudoku_target else "named"
        elif browser == "code.exe" and not _picked_code(self):
            browser = None
        elif _desktop_tabs(self):
            browser = "desktop-tabs"
        follow = (shortcut_origin is None and browser in ("named", "puzzle") and self.folder_toggle.winfo_ismapped()
                  and self.folder_consent.get() is True)
        if browser in ("named", "puzzle"):
            self.folder_toggle.pack_forget()
            self.folder_consent.set(False)
        routine_names = tuple(item.name for item in self.routine_items()) if browser in ("named", "puzzle") else ()
        if shortcut_origin is None:
            self.voice_back.focus_set()
        self.shortcut_toggle.configure(state="disabled")
        self.voice_start.configure(state="disabled")
        self.voice_wake.configure(state="disabled")
        self.voice_title.configure(text="Preparing microphone…")
        self.voice_detail.configure(text="Wait for Listening. Press Esc or leave the panel to cancel.")
        self.stop.clear()
        self.voice_updates = SimpleQueue()
        self.busy = False
        here = {}
        if browser == "desktop-tabs" and _tree_window(self):
            here["panel_names"] = self.work.panel_names
        if shortcut_origin is not None and self.shortcut_target is not None and browser == "named":
            here["here_app"] = self.shortcut_target.app
        self.dispatch(lambda: listen(self.session.run, self.session.config, approved=True, focus=focus,
                                     finder=find, stop=self.stop, update=self.voice_updates.put, wake=wake, ask=ask,
                                     progress=self.session.task_badge, origin=origin,
                                     browser=browser, routine_names=routine_names, **here),
                      lambda draft: self.voice_draft(draft, origin=origin, follow=follow), cancellable=True)

    def listen_for_folder(self, original, origin):
        # Continue the same approval. A fresh input timestamp would hide intervening physical input.
        self.voice_open = True
        self.voice_focus = origin[1]
        self.folder_origin = origin
        self.voice_updates = SimpleQueue()
        self.show_voice_card()
        self.shortcut_row.pack_forget()
        self.voice_back.focus_set()
        self.voice_title.configure(text="Which folder?")
        self.voice_detail.configure(text="Wait for Listening. Say “in Documents” or “in Downloads”. Esc cancels.")
        self.dispatch(lambda: listen(self.session.run, self.session.config, approved=True, focus=origin[1],
                                     finder=False, stop=self.stop, update=self.voice_updates.put,
                                     progress=self.session.task_badge, origin=origin, browser="folder-answer"),
                      lambda reply: self.folder_reply(original, origin, reply), cancellable=True)

    def folder_reply(self, original, origin, reply):
        if (self.closing or self.stop.is_set() or self.text.get() != original
                or self.navigation_action() != "Choose folder"):
            return
        if reply.text == "cancel":
            self.message("Cancelled", "No folder was searched.")
            return
        scoped = with_folder(original, reply.text)
        if not scoped:
            self.preview_explorer()
            return
        self.voice_draft(replace(reply, text=scoped), origin=origin)

    def prepare_voice_model(self):
        # The recognizer never shares audio or an unfinished phrase with the
        # router. Only the normal synthetic admission probes run concurrently.
        if (self.session.config["ollama"].get("prepare_on_voice") is True
                and self.ai.get() and not self.closing and not self.stop.is_set()
                and self.voice_open and self.voice_focus is not None and not self.folder_origin
                and self.voice_preparation is None and self.preparing is None
                and self.release_job is None and self.session.release_at is None
                and not self.session.models.busy and not self.session.models.failed.is_set()):
            self.start_preparation()
            self.voice_preparation = self.preparing

    def prepare_voice_navigation(self):
        # Only overlap the target-free Windows process with an actual Ask
        # utterance. Wake listening, review-only sessions and unpicked apps
        # never start it. The worker receives neither audio nor a target.
        if (self.voice_navigation is None and self.voice_open and self.voice_focus is not None
                and not self.closing and not self.stop.is_set() and not self.folder_origin
                and self.auto_open.get() is True and _tree_window(self) and _desktop_tabs(self)):
            from .tree_standby import prepare
            self.voice_navigation = prepare(self.work, immediate=True)

    def finish_voice_preparation(self, draft):
        preparation, self.voice_preparation = self.voice_preparation, None
        navigation, self.voice_navigation = self.voice_navigation, None
        if preparation is not None and (not draft or not draft.text):
            preparation.cancel()
        if navigation is None:
            return
        if (self.closing or self.stop.is_set() or not draft or not draft.text or draft.review_only
                or not (menu_path.request(draft.text, self.target_image) or tree_request(draft.text, self.target_image)
                        or isinstance(menu_path.edit_request(draft.text, self.target_image), menu_path.Edit))):
            navigation.retire.set()

    def voice_progress(self, *, finished=False):
        popup = getattr(self, "shortcut_popup", None)
        try:
            current = input_boundary()
            if (self.voice_focus != current[1] or (self.folder_origin and self.folder_origin != current)
                    or (popup is not None and not popup.visible())):
                self.cancel()
        except ProbeError:
            self.cancel()
        if self.stop.is_set():
            self.voice_title.configure(text="Cancelling…", fg=theme.ACCENT)
            return
        while True:
            try:
                stage = self.voice_updates.get_nowait()
            except Empty:
                return
            if popup is not None and stage in ("listening", "processing"):
                popup.stage(stage)
            if stage == "armed":
                phrase = self.session.config["voice"]["wake_phrase"]
                self.voice_title.configure(text="●  Microphone on", fg="#ffb5a5")
                self.voice_detail.configure(text=f'Say “{phrase}”, then wait for Listening before your command. '
                                                 'Esc or switching windows stops the microphone.')
            elif stage == "awake":
                self.voice_title.configure(text="Wake phrase heard", fg=theme.ACCENT)
                self.voice_detail.configure(text="Wait for Listening before speaking your command.")
            elif stage == "listening" and self.folder_origin:
                self.voice_title.configure(text="●  Listening · Which folder?", fg="#ffb5a5")
                self.voice_detail.configure(text="Say “in Downloads” or “in Documents”. Esc cancels.\n"
                                                 "Or use Desktop, Pictures, Music, Videos,\n"
                                                 "Screenshots, Camera Roll and Saved Pictures.")
            elif stage == "listening":
                if not finished:
                    self.prepare_voice_navigation()
                    self.prepare_voice_model()
                example = ("“Where is the task manager in Chrome?”" if self.ask_mode.get() and not self.work.pid else
                           "“Open the tab with the Monitor button”" if _desktop_tabs(self) else
                           "“Where is the preview pane in File Explorer?”" if self.ask_mode.get() else
                           "“circle print” or “point to settings”" if self.find_mode.get() else
                           "“next tab” or “circle tab three”")
                self.voice_title.configure(text="●  Listening", fg="#ffb5a5")
                self.voice_detail.configure(text=f"Try {example}. Pause to finish. Esc cancels. "
                                                 "Moving the mouse pauses automatic actions.")
            else:
                self.voice_title.configure(text="Checking speech…", fg=theme.ACCENT)
                self.voice_detail.configure(text="Microphone off. Your request stays on this computer.")

    def hide_voice(self):
        self.folder_origin = None
        self.folder_toggle.pack_forget()
        self.folder_consent.set(False)
        if self.voice_card.winfo_manager():
            self.voice_card.pack_forget()
            self.entry.master.pack(fill="x", after=self.question.master)
            self.shortcuts[0].master.pack(fill="x", after=self.entry.master, pady=(9, 16))
            self.note.pack(fill="x", before=self.checkbox.master)
        self.voice_focus = None
        self.voice_open = False

    def voice_draft(self, draft, *, origin=None, follow=False):
        def prompt(state):
            if origin is not None and not self.stop.is_set():
                badge = getattr(self.session, "task_badge", None)
                if badge:
                    badge.voice_prompt(origin, state)

        if draft.text is None:
            prompt("missed")
            title = {"empty": "No speech detected", "timeout": "Time limit reached"}.get(
                draft.outcome, "No clear command")
            self.message(title, "The request is unchanged. Try one short phrase or type a request.")
            return
        interrupted = False
        if origin is not None:
            try:
                current = input_boundary()
            except ProbeError:
                current = None
            if self.stop.is_set() or current is None or current[1] != origin[1]:
                self.message("Voice stopped", ERRORS["voice_cancelled"])
                return
            # A pointer move in the same window revokes hands-free execution,
            # even when it happened before the recognizer finished.
            interrupted = current != origin
        self.text.set(draft.text)
        if getattr(self, "shortcut_popup", None) is None:
            self.entry.focus_set()
        self.entry.icursor("end")
        if interrupted:
            self.message("Voice action paused", "Input changed. Review the request before running it. No action has run.")
            return
        if getattr(draft, "review_only", False) is True:
            if (origin and getattr(self, "shortcut_popup", None) is not None
                    and self.review_spoken_tools(draft.text, origin)):
                return
            prompt("review")
            if (getattr(self, "shortcut_popup", None) is None
                    and (pane := menu_path.panel_request(draft.text, getattr(self, "target_image", None)))
                    and _tree_window(self)):
                verb = "Open" if pane.desired else "Hide"
                self.message("Review what I heard", f"Check the panel name, then choose {verb} panel. "
                             "After verification, you can use this name by voice in this window.")
                return
            self.message("Review what I heard", "Check or edit the request before continuing. No action has run.")
            return
        target = getattr(self, "shortcut_target", None)
        if origin is not None and getattr(self, "shortcut_popup", None) is not None:
            from .browser_shortcut import voice_action
            if target is not None and (action := voice_action(target.app, draft.text)):
                return self.voice_browser_here(draft.text, origin, action)
            if target is not None and voice_puzzle(target.app, draft.text):
                return self.voice_puzzle_here(draft.text, origin)
            if (draft.text.lower().endswith((" here", " in this window"))
                    or (target is not None and here_commands.for_window(target.app, draft.text))):
                return self.open_here(draft.text, origin)
        if target is not None:
            self.release_shortcut_target()
        if _follow_tool(self, draft.text) and not self.named_app() and not tree_request(draft.text, self.target_image):
            prompt("scope")
            return self.preview_request()
        if workspace_plan.follow_metric(draft.text) and not self.app_steps():
            prompt("scope")
            return self.missing_tab_scope()
        if routine_request(draft.text):
            return self.request_routine(automatic=True, origin=origin)
        if rule_request(draft.text) or new_game(draft.text):
            prompt("review")
            return self.preview_rules()
        if _code_task(self) and not self.automatic_action():
            prompt("review")
            return self.preview_code()
        if self.automatic_action() is True:
            self.open_destination(automatic=True, origin=origin)
            return
        action = self.navigation_action()
        if action == "Choose folder" and follow is True and origin is not None:
            return self.listen_for_folder(draft.text, origin)
        prompt({"Open with AI": "choose", "Reuse views": "reuse"}.get(action, "review"))
        if action == "Preview copy":
            return self.preview_copy()
        if action in IMAGE_ACTIONS:
            return sudoku_image.preview(self, action)
        if action == "Run choice":
            return app_choice.preview(self)
        if action in ("Switch app", "Switch and open"):
            return app_switch.preview(self)
        if action == "Run check":
            return self.preview_check()
        if action == "Open Settings":
            return self.preview_settings()
        if action in EXPLORER_ACTIONS:
            return self.preview_explorer()
        if action == "Open menu":
            return self.preview_menu_path()
        if action == "Review menu":
            return self.preview_menu_edit()
        if action in ("Check setting", "Review setting"):
            return self.preview_display()
        if tree_request(draft.text, self.target_image):
            return self.preview_tree()
        if action in TAB_ACTIONS:
            return self.preview_explore()
        if action in WEB_ACTIONS:
            self.preview_visit()
            return
        if action in PUZZLE_ACTIONS:
            self.describe_puzzle()
            return
        if action in SEQUENCE_ACTIONS:
            self.preview_sequence()
            return
        if action == "Change Chrome":
            self.preview_chrome()
            return
        if action in ("Switch tab", "Restore tab", "Locate text", "Find in tab"):
            self.preview_tab_switch()
            return
        if action == "Reuse views" or (action == "Open with AI" and _follow_tool(self, draft.text)):
            return self.preview_request()
        if action in ("Open", "Open with AI", "Open app"):
            self.message("Review what I heard", "Choose Open to navigate or Preview to check the request.")
            return
        self.message("Review what I heard", "Edit the request if needed, then choose Preview. No action has run.")

    def palette(self, body):
        tools = tk.Frame(body, bg=theme.BASE)
        self.label(tools, "Screen ink", 16, bold=True).pack(fill="x")
        self.label(tools, "Type a label or leave it blank to draw without text.", 10, theme.MUTED).pack(fill="x", pady=(2, 10))
        box = tk.Frame(tools, bg=theme.SURFACE, padx=12, pady=12, highlightbackground=theme.LINE, highlightthickness=1)
        box.pack(fill="x")
        self.caption = tk.Entry(box, width=34, font=(FONT, 12), relief="flat", bg=theme.SURFACE, fg=theme.TEXT, insertbackground=theme.TEXT)
        self.caption.pack(fill="x")
        row = tk.Frame(tools, bg=theme.BASE)
        row.pack(fill="x", pady=(10, 15))
        self.color = tk.StringVar(value=COLORS[0])
        self.swatches = []
        for color, fg, bg in zip(COLORS, ("#9abbff", "#ffaaaa", "#82ddad"),
                                ("#18365b", "#4a252f", "#164033")):
            swatch = tk.Radiobutton(row, text=color.title(), font=(FONT, 10, "bold"),
                                    bg=theme.BASE, fg=fg, selectcolor=bg, activebackground=bg,
                                    activeforeground=fg, variable=self.color, value=color, cursor="hand2")
            swatch.pack(side="left", expand=True, fill="x")
            self.swatches.append(swatch)
        grid = tk.Frame(tools, bg=theme.BASE)
        grid.pack(fill="x")
        grid.columnconfigure((0, 1), weight=1, uniform="tool")
        self.tool_buttons = {}
        titles = ("Point + text", "Circle", "Arrow", "Freehand", "Text only")
        for i, (tool, title) in enumerate(zip(TOOLS, titles, strict=True)):
            button = self.button(grid, title, lambda t=tool: self.stroke(t), theme.SURFACE, theme.TEXT, y=13)
            padding = (0, 4) if i % 2 == 0 else (4, 0)
            button.grid(row=i // 2, column=i % 2, columnspan=2 if tool == "text" else 1,
                        sticky="ew", padx=0 if tool == "text" else padding, pady=(0, 8))
            self.tool_buttons[tool] = button
        footer = tk.Frame(tools, bg=theme.BASE)
        footer.pack(fill="x", pady=(8, 10))
        self.button(footer, "Undo last mark", self.undo_mark, theme.SURFACE, theme.ACCENT).pack(side="left")
        self.button(footer, "Done", self.toggle_tools, theme.SELECTED, theme.ACCENT, x=22).pack(side="right")
        self.ink_note = self.label(tools, "", 10, theme.MUTED, justify="left", wraplength=370, width=45, height=3)
        self.ink_note.pack(fill="x")
        self.label(tools, "Marks fade after 90 seconds. No screen capture.", 9, theme.MUTED).pack(fill="x", pady=(8, 0))
        return tools

    def enter(self, _):
        if not self.drawing and self.root.focus_get() == self.entry:
            if self.ask_mode.get() and routine_request(self.text.get()):
                return self.request_routine(automatic=True)
            if self.automatic_action():
                self.open_destination(automatic=True)
            else:
                self.preview()

    def automatic_action(self):
        action = self.navigation_action()
        if action == "Change VS Code":
            task = _code_task(self)
            return bool(task and task[0] in ("sidebar", "panel", "layout") and _picked_code(self)
                        and self.auto_open.get() is True and self.auto_panels.get() is True)
        if action in ("Preview copy", "Switch app", "Switch and open", "Run choice"):
            return self.auto_open.get() is True
        if action in IMAGE_ACTIONS:
            return self.auto_sudoku.get() is True
        if action == "Check setting":
            return self.auto_open.get() is True and _picked_window(self)
        if action == "Reuse views":
            from .navigation import automatic_views
            return (self.auto_open.get() is True and self.work.pid is None
                    and automatic_views(self.work.tool_context, self.text.get(), self.session.config["safety"]["max_batch"]))
        if action == "Open with AI" and _follow_tool(self, self.text.get()):
            return False
        if action == "Run tools" and any(s.when and s.purposes for s in self.app_steps()):
            return False
        if action == "Run check":
            goal = system_status.conditional(self.text.get())
            return self.auto_open.get() is True and (goal.kind == "ram" or self.allow_start.get() is True)
        if action == "Read status":
            return True
        if action == "Run plan":
            return self.auto_open.get() is True and workspace_plan.hands_free(self.app_steps(), self.allow_start.get())
        if action == "Open Settings" and settings_question(self.text.get()) and not self.ai.get():
            return False
        if action == "Choose folder":
            return False
        if action == "Open Settings" or action in EXPLORER_ACTIONS:
            return self.auto_open.get() is True and self.allow_start.get() is True
        if action == "Open menu":
            path = menu_path.request(self.text.get(), self.target_image)
            return (_tree_window(self) and self.auto_open.get() is True
                    and (not isinstance(path, menu_intent.Purpose) or self.ai.get() is True
                         or bool(menu_path.remembered(self.work, path))))
        if action == "Review menu":
            # Only explicit panel commands have a separate hands-free opt-in.
            # Automatic input can never approve an outstanding review.
            task = menu_path.edit_request(self.text.get(), self.target_image)
            return (self.auto_open.get() is True and self.reviewed_menu is None
                    and isinstance(task, menu_path.Edit)
                    and (task.option is not None or menu_path.follow_option(self.work) is not None))
        if action == "Open page":
            return _tree_allowed(self) and self.auto_open.get() is True
        if action in TAB_ACTIONS:
            goal = _desktop_goal(self)
            return (goal is not None and not goal.painted and self.auto_open.get() is True
                    and (not goal.inferred or self.ai.get() is True))
        if action in ("Locate text", "Find in tab"):
            from .page_text import is_topic
            return self.auto_open.get() is True and (not is_topic(self.text.get()) or self.ai.get() is True)
        return ((self.auto_open.get() and action in ("Open", "Open with AI", "Run tools", "Switch tab"))
                or (action in ("Open site", "Find topic") and self.auto_sites.get() is True)
                or (action in ("Open both", "Switch or open") and self.auto_sites.get() is True and self.auto_open.get() is True)
                or (self.auto_open.get() and self.allow_start.get() and action in ("Open app", "Open apps"))
                or (self.auto_sudoku.get() and self.allow_start.get() and action in ("Open board", "Open and solve"))
                or (self.auto_sudoku.get() and action in ("Solve", "Fill one", "Check board", "Show hint")))

    def named_app(self):
        if (os.name == "nt" and self.ask_mode.get() and self.work.pid is None and
                not self.target_image and not self.pid_text.get().strip()):
            from .launch import request
            from .navigation import named_app
            if _follow_tool(self, self.text.get()):
                routes = next_tool(self.work.tool_context, self.text.get())
                if routes:
                    return routes[0][0]
                goals = next_goals(self.work.tool_context, self.text.get(), ai=self.ai.get())
                return goals[0].app if goals else None
            if command := request(self.text.get().strip()):
                return command[0]
            return named_app(self.text.get().strip(), ai=self.ai.get())

    def missing_tab_scope(self):
        if (workspace_plan.follow_metric(self.text.get()) == "rank"
                and workspace_plan.follow_steps(self.work, "Check again")):
            return self.message("Choose CPU or memory", 'Try "Show the top three by CPU" or "Show the top three by memory".')
        return self.message("Name the browser", "Try Which Chrome tab uses the most CPU? Follow-ups last two minutes.")

    def app_steps(self):
        if (os.name == "nt" and self.ask_mode.get() and self.work.pid is None and
                not self.target_image and not self.pid_text.get().strip()):
            from .app_sequence import parse
            text = self.text.get().strip()
            if workspace_plan.repeat_request(text):
                return self.work.plan_memory.repeat(self.allow_start.get()) if self.auto_open.get() is True else ()
            if workspace_plan.follow_metric(text):
                return workspace_plan.follow_steps(self.work, text)
            return parse(text, ai=self.ai.get()) or workspace_plan.parse(self.text.get())
        return ()

    def preview_sequence(self):
        steps = self.app_steps()
        startup = self.allow_start.get()
        verified = self.work.plan_memory.lookup(steps)
        partial = self.work.plan_memory.prefill(steps) if not verified else ()
        detail = [s.describe(startup) for s in verified or partial or steps]
        plan = bool(steps and steps[0].workspace)
        if workspace_plan.repeat_request(self.text.get()):
            detail.append("Say “Run my plan” or press Enter to repeat these steps without local AI.")
        elif any(s.when and s.purposes for s in steps):
            detail.append("Choose Run tools to resolve the view locally before checking Chrome.")
        elif verified:
            detail.append("Run plan rechecks these views without local AI.")
        elif partial and all(p.exact for s in partial for p in s.purposes):
            detail.append("These views cannot be combined in this order. Change the request or forget the plan.")
        elif partial:
            detail.append("Only unfamiliar steps need local AI." if self.ai.get() else
                          "Enable local AI for the remaining steps or name each view.")
        elif plan and any(s.purposes for s in steps) and not self.ai.get():
            detail.append("Enable local AI for unfamiliar phrases or name each view.")
        elif plan and not (self.auto_open.get() and workspace_plan.hands_free(steps, startup)):
            detail.append("Choose Run plan to open these tools.")
        if steps and steps[-1].file_goal:
            if verified:
                detail.append("Choose Run plan to check the file again.")
            elif plan:
                detail.append("Local AI only chooses app views. The file request stays out of the prompt.")
            detail.append("Explorer may show previews. No file will be opened or saved for replay.")
        if steps and steps[0].manager:
            detail.append("Only the previous Task Manager can be used. No apps will start.")
        elif startup or any(s.explicit for s in steps):
            detail.append("Starting apps can restore work or use the network.")
        self.detail.configure(height=max(3, sum(1 + len(line)//45 for line in detail)))
        title = ("Conditional check · Preview" if any(s.when for s in steps) else
                 "Workspace · Preview" if plan else f"{len({s.app for s in steps})} apps · Preview")
        if verified:
            title = "Reusing verified views"
        self.message(title, "\n".join(detail))

    def toggle_plan(self):
        if self.busy or self.closing or not self.routine_scope():
            return
        memory = self.work.plan_memory
        if memory.enabled:
            memory.disable()
            self.reset()
            return
        verified = memory.candidate(self.app_steps())
        startup = self.allow_start.get()
        if (self.auto_open.get() is not True or not verified or verified != memory.last
                or not workspace_plan.hands_free(verified, startup)):
            return
        memory.enable(verified, startup)
        self.text.set(workspace_plan.REPEAT)

    def forget_plan(self):
        if self.busy or self.closing:
            return
        if _follow_tool(self, self.text.get()) and self.work.tool_context:
            from dataclasses import dataclass, replace
            self.work.tool_context = replace(self.work.tool_context, choices=(), views=())
            self.work.app_replay = None
            self.reset()
            self.message("Follow-ups cleared", "Forgot the saved views for this window.")
            return
        steps = self.app_steps()
        verified = self.work.plan_memory.lookup(steps)
        if verified or self.work.plan_memory.prefill(steps):
            from .app_sequence import replay_command
            if verified and self.work.app_replay == replay_command(verified, [(s.routes(), False) for s in verified]):
                self.work.tool_context = self.work.tab_context = self.work.app_replay = None
            self.work.plan_memory.forget(steps)
            self.reset()

    def needs_plan_model(self):
        steps = self.app_steps()
        return any(s.purposes for s in steps) and not self.work.plan_memory.lookup(steps)

    def navigation_action(self):
        from .navigation import plan, navigation_question
        from .sudoku import request
        from .puzzle_window import request as puzzle
        from .tab_titles import request as by_title
        from .websites import request as website
        if os.name == "nt" and self.ask_mode.get():
            if _picked_window(self):
                if display_turn.question(self.text.get(), self.target_image):
                    return "Check setting"
                if display_turn.follow(self.text.get(), self.target_image):
                    return "Review setting"
            if _follow_tool(self, self.text.get()):
                if tree_request(self.text.get(), self.target_image):
                    return "Open page" if _tree_window(self) else None
                if not self.named_app():
                    return None
                if next_tool(self.work.tool_context, self.text.get()):
                    return "Open"
                goals = next_goals(self.work.tool_context, self.text.get(), ai=self.ai.get())
                if goals:
                    return "Reuse views" if all(p.exact for p in goals) else "Open with AI"
                return None
            if routine_request(self.text.get()):
                return "Run routine" if self.reviewed_routine and self.routine_scope() else None
            if task := rule_request(self.text.get()):
                return RULE_ACTIONS[task] if _game_browser(self) else None
            if _tree_window(self) and menu_path.edit_request(self.text.get(), self.target_image):
                return "Review menu"
            if _tree_window(self) and menu_path.request(self.text.get(), self.target_image):
                return "Open menu"
            if new_game(self.text.get()):
                return NEW_GAME if self.work.pid is None and not self.pid_text.get().strip() and not self.target_image else None
            if tree_request(self.text.get(), self.target_image):
                return "Open page" if _tree_window(self) else None
            if _code_task(self):
                return "Change VS Code" if _picked_code(self) else None
            named = self.work.pid is None and not self.pid_text.get().strip() and not self.target_image
            picked = self.work.pid and self.pid_text.get().strip() == str(self.work.pid) and self.target_image
            if named and (image_action := sudoku_image.request(self.text.get())):
                return image_action
            if named and app_choice.plans(self.text.get()):
                return "Run choice"
            if named and app_switch.request(self.text.get()):
                return "Switch app"
            if named and app_switch.tool_request(self.text.get()):
                return "Switch and open"
            if named and conversion(self.text.get()):
                return "Preview copy"
            if named and system_status.conditional(self.text.get()):
                return "Run check"
            if named and system_status.request(self.text.get()):
                return "Read status"
            if named and (powertoys.request(self.text.get()) or settings_request(self.text.get()) or settings_question(self.text.get())):
                return "Open Settings"
            if named and (file_goal := explorer_request(self.text.get())):
                return "Open folder" if file_goal.order == "folder" else "Show file"
            if named and needs_folder(self.text.get()):
                return "Choose folder"
            if named and (board := puzzle(self.text.get(), self.work.sudoku_target)):
                return board.action
            if picked and (goal := _desktop_goal(self)):
                if goal.painted:
                    return "Open with OCR"
                return "Open tab" if goal.role == "tab" else "Find in tabs"
            from .page_text import direction, request as page_phrase, tab_request
            if (named or picked) and direction(self.text.get()):
                return "Locate text"
            if (named or picked) and tab_request(self.text.get(), self.target_image):
                return "Find in tab"
            if (named or picked) and page_phrase(self.text.get(), self.target_image):
                return "Locate text"
            if (named or picked) and (tab := by_title(self.text.get(), self.target_image)):
                return "Switch tab" if tab[1] else "Restore tab"
            if (named or picked) and (visit := website(self.text.get(), self.target_image)):
                from .guide_topics import Topic
                if isinstance(visit, Topic):
                    return "Open both" if visit.editor else "Find topic"
                if getattr(visit, "discover", False):
                    return "Find page"
                if getattr(visit, "scoped", False):
                    return "Follow links"
                if getattr(visit, "reuse", False):
                    return "Switch or open"
                return "Search web" if visit.query else "Open site"
        if app := self.named_app():
            from .launch import request as start_request
            if start_request(self.text.get().strip()):
                return "Open app"
            return "Open" if plan(self.text.get().strip(), app+".exe") else "Open with AI"
        if self.work.pid is None and (steps := self.app_steps()):
            if steps[0].workspace:
                return "Run plan"
            return "Open apps" if any(step.explicit for step in steps) else "Run tools"
        if (self.target_image and self.ask_mode.get() and self.work.pid and
                self.pid_text.get().strip() == str(self.work.pid)):
            text = self.text.get().strip()
            from .chrome_appearance import plan as preference
            if preference(text, self.target_image):
                return "Change Chrome"
            if task := request(text, self.target_image):
                return {"step": "Fill one", "solve": "Solve", "resume": "Resume Sudoku", "undo": "Undo cells",
                        "hint": "Show hint", "check": "Check board", "repair": "Fix and solve", "correct": "Fix mistakes"}[task]
            if plan(text, self.target_image):
                return "Open"
            if self.ai.get():
                from .goal_views import single
                if (chrome_intent.question(text, self.target_image) or navigation_question(text, self.target_image)
                        or single(text, self.target_image, picked=True)):
                    return "Open with AI"

    def describe_puzzle(self):
        from .launch import CATALOG
        from .puzzle_window import request
        task = request(self.text.get(), self.work.sudoku_target) if self.work.pid is None else None
        if task and (task.grid or task.fresh):
            browser = CATALOG[task.app].title
            action = " and fill the empty cells" if task.task == "solve" else ""
            level = "hard" if task.fresh == "hard" else "random"
            start = f"Generate a {level} puzzle, open a private window" if task.fresh else "Open a new private window"
            self.message("Offline Sudoku in " + browser, start + action +
                         ". The starting digits appear in the browser command line. Preview stays local.")
        elif self.navigation_action() == "Resume Sudoku":
            receipt = self.work.sudoku_receipt
            action = {"solve": "Fill remaining blanks", "repair": "Correct mistakes and fill blanks",
                      "correct": "Correct mistakes only, leaving blanks empty"}.get(receipt and receipt.continuation)
            self.message("Resume Sudoku", f"{action} on the same unchanged board. A live site can see edits. "
                         "Click Resume Sudoku to continue." if action else "No interrupted Sudoku edits to resume.")
        elif self.navigation_action() == "Fix mistakes":
            self.message("Fix Sudoku mistakes", "Correct wrong digits only if the clues give one solution. "
                         "Blank cells stay empty. A live site can see edits. Click Fix mistakes to proceed.")
        elif self.navigation_action() == "Fix and solve":
            self.message("Fix and solve Sudoku", "Replace incorrect entries and fill blanks only if the clues "
                         "give one solution. A live site can see edits. Click Fix and solve to proceed.")
        elif self.navigation_action() in ("Check board", "Show hint"):
            self.message("Review Sudoku", "Check your entries against the fixed clues without changing the board.")
        elif self.navigation_action() == "Undo cells":
            self.message("Review Sudoku undo", "Restore only the last verified entries on the same unchanged board.")
        else:
            target = ("the last verified board" if task and task.resume else
                      "one running " + CATALOG[task.app].title + " window" if task else "the picked window")
            self.message("Sudoku", f"Use {target}. Preview checks the clues. A live site can see puzzle edits.")

    def preview_visit(self):
        from .guide_topics import Article, Discovery, Topic
        from .launch import CATALOG
        from .web_guides import Guide
        from .websites import KINDS, ORDINALS, SITES, request
        task = request(self.text.get(), self.target_image)
        browser = CATALOG[task.app].title
        if getattr(task, "reuse", False):
            self.message("Switch or open in " + browser,
                         f"Select one {task.site} title and check its address. If missing, visit {task.url}\n"
                         "May start the browser. A misleading title may reveal a different page.")
            return
        if isinstance(task, Discovery):
            if self.ai.get() is not True:
                self.message("Local AI is off", "Enable local AI or use Find with the page title.")
                return
            from .web_guides import GUIDES
            scope = task.site if task.site in GUIDES else "https://" + task.site
            start = "Current tab" if task.current else "May start the browser"
            scope = " → ".join((scope, *task.via))
            known = self.work.guide_meanings.get(task.key())
            heading = (f"Recheck {task.guide(known).steps[0]}" if known in task.choices else
                       "Local AI will choose a topic from your question")
            self.detail.configure(height=0)
            self.message(f"Find a page in {browser}", f"{heading} · {scope}\n{start}. Up to {task.count} new tabs. "
                         "May scroll once per page. The site can see visits and redirect your browser.")
            self.reviewed_web_request = task
            return
        if isinstance(task, Topic):
            from .navigation import LABELS
            self.detail.configure(height=0)
            action = ""
            if task.exact:
                article = Article(task, task.choices[0])
                route = article.chapter.title
                if task.editor:
                    action = LABELS[task.route(article.key)[0][1]]
            else:
                if self.ai.get() is not True:
                    self.message("Local AI is off", "Use a chapter name or enable local AI for unfamiliar phrases.")
                    return
                route = "Local AI picks a chapter for “" + task.phrase + "”"
                action = "matching view"
            if task.editor:
                route += " → " + CATALOG[task.editor].title + " · " + action
            self.message(f"{task.site} docs in {browser}",
                         f"{route}\nMay start apps and visit the site using your browser profile.")
        elif isinstance(task, Guide):
            self.detail.configure(height=0)
            start = f"Current {task.site} page" if task.current else task.url
            route = " → ".join((start, *task.steps))
            tabs = "1 new tab" if task.count == 1 else f"{task.count} new tabs"
            if task.discover:
                start = "Current tab" if task.current else "Open guide"
                start = " → ".join((start, *task.via))
                self.message(f"Find “{task.steps[0]}” in {browser}",
                             f"{start} · {task.prefix}\nUp to {task.count} new tabs. May scroll once per page. "
                             "The site can see visits and redirect your browser.")
                self.reviewed_web_request = task
                return
            if task.scoped:
                self.message(f"Follow links in {browser}",
                             f"{task.prefix} → " + " → ".join(task.steps) +
                             f"\n{tabs}. May scroll once per page. Check the site first. It can see visits and redirect your browser.")
                self.reviewed_web_request = task
                return
            scroll = " May scroll once per page." if task.steps else ""
            self.message(f"{task.site} documentation in {browser}",
                         f"{route}\n{tabs}.{scroll} Uses your browser profile. The site can see each visit.")
        elif task.query:
            self.detail.configure(height=0)
            follow = ""
            if task.follow:
                item = (f"one {KINDS[task.site]} matching “{task.title}”" if task.title else
                        f"the {ORDINALS[task.rank-1]} visible {KINDS[task.site]} link")
                follow = f"Open {item} in a second tab. "
                if task.site == "YouTube":
                    follow += "Playback may start. "
            self.message("Search " + task.site + " in " + browser,
                         f"Send “{task.query}” to {SITES[task.site]}?\n"
                         f"{follow}May start the browser. Use public terms only. Searches can appear in history and process arguments.")
            self.reviewed_web_request = task
        else:
            self.message("Open site in " + browser,
                         task.url + "\nUses the browser profile and may start the browser. The site can see this visit.")

    def can_stage_remaining(self, original):
        return (not self.busy and not self.closing and self.ask_mode.get() and self.work.pid is None
                and not self.pid_text.get().strip() and self.text.get().strip() == original)

    def stage_remaining(self):
        # Stage a new preview. No window, input boundary or approval survives.
        pending, self.remaining_request = self.remaining_request, None
        self.remaining_button.pack_forget()
        if pending and self.can_stage_remaining(pending[0]):
            self.text.set(pending[1])
            self.preview()

    def tab_result(self, reply):
        self.message(reply.title, reply.detail)
        if reply.outcome not in ("closed", "missing"):
            return
        from .launch import CATALOG
        from .tab_titles import request
        from .websites import ALIASES, SITES
        task = request(self.text.get(), self.target_image)
        if not task or task[1] not in ALIASES:
            return
        site, browser = ALIASES[task[1]], CATALOG[task[0]].title

        def visit_instead():
            if self.busy or self.closing or request(self.text.get(), self.target_image) != task:
                return
            self.text.set(f"Open {site} in {browser}")
            self.open_destination()

        self.message("No matching tab", "Open a new tab instead? This contacts the site and may start the browser.")
        self.site_fallback.configure(text=f"Open {SITES[site]} in {browser}", command=visit_instead)
        self.site_fallback.pack(after=self.detail, anchor="w", pady=(0, 8))

    def preview_explore(self):
        goal = _desktop_goal(self)
        if not goal:
            return
        self.detail.configure(height=0)
        if goal.painted:
            if goal.second_tab:
                plan = (f"Compare {goal.label} on {goal.tab.title()} and {goal.second_tab.title()}, "
                        "then return to the starting tab.")
            elif goal.tab:
                action = "read the state of" if goal.question else "find"
                plan = f"Open {goal.tab.title()} and {action} {goal.label}."
            else:
                plan = f"Select {goal.label.title()} in this app."
            self.message("Open with OCR", plan + " Windows OCR may read unnamed tab headers locally for "
                         "this request and any reviewed undo. No buttons pressed or images saved. "
                         "Choose Open with OCR to continue.")
            return
        if goal.inferred and self.ai.get() is not True:
            self.message("Local AI is off", "Name a tab or control, or enable Use local AI for unfamiliar phrases.")
            return
        limit = self.session.config["safety"]["max_batch"]
        if goal.second_tab:
            role = "radio button" if goal.role == "radio" else goal.role
            self.message("Compare tabs", f"Read the {goal.label} {role} on {goal.tab} and {goal.second_tab}. "
                         f"Up to {min(limit, 3)} moves including return to the starting tab. No values changed.")
            return
        if goal.role == "tab":
            title = "Open tab"
            plan = f"Select the tab named “{goal.label}” in the picked window."
        else:
            title = "Find in tabs"
            role = "radio button" if goal.role == "radio" else goal.role
            target = "a button using local AI" if goal.inferred else f"the “{goal.label}” {role}"
            if goal.inferred and goal.role == "checkbox":
                target = "one display setting suggested by local AI. Apply is separate"
            if goal.match_state:
                state = "not selected" if goal.match_state == "unselected" else goal.match_state
                target += f" in state: {state}. Check the current tab first, then stop at the first match"
            if goal.question:
                target += " and read its state" + ("" if goal.tab else " on the first matching tab")
            if goal.desired is not None:
                target += " and review turning it " + ("on" if goal.desired else "off") + ". Apply is separate"
            if goal.tab:
                limit = min(limit, 2)
                target += f" · Only on the “{goal.tab}” tab"
            plan = (f"Look for {target}. Up to {limit} tab move{'s' if limit != 1 else ''}. "
                    "If no match is found and the window stays stable, return to the starting tab.")
        self.message(title, plan + " No buttons will be pressed.")

    def preview_tab_switch(self):
        from .page_text import is_heading, is_topic, topic_text
        if self.navigation_action() in ("Find in tab", "Locate text") and is_heading(self.text.get()):
            tab = self.navigation_action() == "Find in tab"
            topic = is_topic(self.text.get())
            if topic and not self.ai.get():
                return self.message("Describe a section", "Enable local AI for unfamiliar phrases or give the exact heading.")
            passage = topic_text(self.text.get())
            self.message("Find text by topic" if passage else "Go to section",
                         ("Local AI uses only your description to suggest headings. " if topic else "") +
                         ("Select the requested tab. " if tab else "") +
                         ("Find the phrase inside one matching section. " if passage else "Find a unique read-only heading. ") +
                         "Scroll once if needed. No links will be opened." +
                         (" Undo restores the tab selection only." if tab else ""))
            return
        if self.navigation_action() == "Find in tab":
            self.message("Find in tab", "Select the requested open tab and search its static text locally. "
                         "May scroll once. Undo restores the tab selection only.")
            return
        if self.navigation_action() == "Locate text":
            from .page_text import Section, direction, request
            if direction(self.text.get()):
                return self.message("Continue search", "Check the previous match in the same tab. May scroll once.")
            task = request(self.text.get(), self.target_image)
            scope = ("Search static text only within the named section."
                     if task and isinstance(task.after, Section) else
                     "Search after the first occurrence of the reference phrase."
                     if task and task.after else "Search static text in the current tab locally.")
            self.message("Find on this page", scope + " May scroll to underline a match. No field entry or clicks.")
            return
        from .tab_titles import OrderedTitle, across, request
        target = request(self.text.get(), self.target_image)
        if self.navigation_action() == "Restore tab":
            self.message("Review tab return", "Restore the previous tab only if the window, tabs and selection still match.")
        elif across(self.text.get()):
            self.message("Search browser windows", "Match one tab locally across up to four visible browser windows. "
                         "This can reveal a page in another profile. Titles can be misleading.")
        elif target and isinstance(target[1], OrderedTitle):
            position = target[1].position
            order = ("Wrap around at the ends." if position in ("next", "previous")
                     else "Count matching titles in tab strip order.")
            self.message("Switch by title", f"Select the {position} matching tab. {order} Titles can be misleading.")
        else:
            self.message("Switch by title", "Match one open tab locally. Titles can be misleading. "
                         "Switching can reveal the page or resume its activity.")

    def preview_menu_edit(self):
        task = menu_path.edit_request(self.text.get(), self.target_image)
        if self.reviewed_menu and self.reviewed_menu.accepts(self.work, task):
            return
        self.detail.configure(height=0)
        if pane := menu_path.panel_request(self.text.get(), self.target_image):
            verb = "Open" if pane.desired else "Hide"
            if self.auto_panels.get():
                return self.message(f"{verb} the {pane.panel_title()}?",
                                    "Enter or voice changes panel visibility immediately. The app may save this layout.")
            return self.message(f"{verb} the {pane.panel_title()}?",
                                "The button changes the matching menu checkmark if needed. The app may save this layout.")
        if task == "undo":
            saved = self.work.menu_receipt
            if not saved or not saved.accepts(self.work, task):
                return self.message("No menu change to undo", "Undo needs a verified change in this window within two minutes.")
            name = menu_path.display_option(saved.trail.item)
            value = "off" if saved.before else "on"
            self.message(f"Restore {name} to {value}?", "Check the menu and restore only the last verified change.")
            self.reviewed_menu = saved
        elif task:
            if task.option is None:
                trail = menu_path.follow_option(self.work)
                if not trail:
                    return self.message(*menu_path.OUTCOMES["no_option"])
                name = menu_path.display_option(trail.item)
                return self.message(f"Check {name}", menu_path.display_path(trail.labels) +
                                    f" → {name}. Verify this option again before changing it.")
            name = menu_path.display_option(task.option)
            if task.alternatives:
                labels = " or ".join(menu_path.display_option(item) for item in (task.option, *task.alternatives))
                return self.message(f"Check {name}", f"Find {labels} in this window. Review the exact option before changing it.")
            self.message(f"Check {name}", "Find the option in the picked window. Review the live checkmark before changing it.")

    def preview_menu_path(self):
        path = menu_path.request(self.text.get(), self.target_image)
        if isinstance(path, menu_intent.Purpose):
            known = menu_path.remembered(self.work, path)
            if not known and not self.ai.get():
                return self.message("Describe a menu option", "Enable local AI for unfamiliar phrases or use "
                                    "the exact name, such as Which menu has Word Wrap?")
            source = "Reuse the verified meaning" if known else "Use local AI on your description"
            result = "read the checkmark" if path.read else "find the option"
            return self.message("Search menus by purpose", f"{source}, then open menus and {result}. "
                                "The assistant will leave the option unchanged.")
        search = isinstance(path, menu_path.Discovery)
        labels = menu_path.resolve(self.work, path) if path and not search else None
        if not (search or labels):
            return self.message(*menu_path.OUTCOMES["expired"])
        if not self.busy and not self.closing and _tree_window(self):
            from .tree_standby import prepare
            prepare(self.work)
        if search:
            if path.read:
                return self.message("Check " + menu_path.display_option(path.target),
                                    "Open menus in the picked app and read the checkmark. "
                                    "The setting will stay unchanged.")
            if path.containing:
                return self.message("Find " + menu_path.display_option(path.target),
                                    "Open menus in the picked app until this option is visible. "
                                    "The cursor will point to it and leave it unchanged.")
            return self.message("Find " + path.target.title(),
                                "Search accessible submenus in the picked app. The assistant may open and "
                                "close several menus. No command will be selected.")
        self.message("Open menu", menu_path.display_path(labels) +
                     "\nExpand these menus in the picked app. No command will be selected.")

    def preview_tree(self):
        from .page_goals import Search
        goal = tree_request(self.text.get(), self.target_image)
        if not _tree_window(self) or goal is None:
            self.message("Pick a window", "Pick a trusted app or its settings dialog.")
            return
        if is_continuation(self.text.get()):
            if self.work.settings_dialog is None:
                self.message("No active dialog", "Try “Open preferences and find the buffer size” first.")
                return
            if isinstance(goal, PagePurpose):
                if self.ai.get() is not True:
                    if goal.control:
                        return self.message("Name the control", "Enable local AI or try Now find the font size control.")
                    return self.message("Name the page", "Enable local AI or try Now find audio devices.")
                known = self.work.known_page(goal, False, continuing=True)
                if goal.control:
                    target = known.preview if known else "a control chosen by local AI"
                    return self.message("Continue in preferences", f"Verify {target} in this dialog only. No value changes.")
                topic = known.preview if known else "a topic chosen by local AI"
                return self.message("Continue in preferences", f"Find {topic} in this dialog only. No menus will open.")
            target = goal.preview if isinstance(goal, Search) else " → ".join(n.title() for n in goal.labels)
            self.message("Continue in preferences", f"Find {target} in the same dialog. No menus will open.")
            return
        explicit = menu_body(self.text.get(), self.target_image)
        # Only warm the target-free process. The owner, focus and permission
        # checks still run at dispatch, including for a question typed in Ask.
        passive_search = type(goal) is Search and goal.control and not goal.read_audio
        prepare_search = (self.ai.get() is True if isinstance(goal, PagePurpose)
                          else explicit or passive_search or (type(goal) is Search and goal.can_locate))
        if (prepare_search and not self.busy and not self.closing
                and self.target_image.lower() not in ("audacity.exe", "pcbnew.exe", "eeschema.exe")):
            from .tree_standby import prepare
            prepare(self.work)
        if explicit == "dialog":
            self.detail.configure(height=0)
            self.message("Open app preferences", "Verify the settings dialog without changing pages or values.")
            return
        if explicit and not isinstance(goal, (Search, PagePurpose)):
            self.detail.configure(height=0)
            path = " → ".join(name.title() for name in goal.labels)
            self.message("Open app settings", f"Open preferences and follow {path}. The app may remember the page.")
            return
        if isinstance(goal, Search) and goal.control:
            self.detail.configure(height=0)
            where = "Open app preferences and search" if explicit else "Search this settings window"
            if goal.locate_controls:
                where = "Use current settings or open app preferences and search"
            if goal.read_audio:
                self.message("Read audio settings", f"{where} for Sample Rate and Buffer Size. "
                             "Read both numeric sliders to calculate one buffer duration. No values change.")
                return
            if goal.pair:
                self.message("Find both settings", f"{where} for {goal.preview} on the same page. "
                             "The cursor may switch categories and tabs. Both values stay unchanged.")
                return
            self.message("Find a setting", f"{where} for {goal.preview}. The cursor may switch categories "
                         "and tabs. It leaves the value unchanged.")
            return
        topic_request = isinstance(goal, PagePurpose) or isinstance(goal, Search) and len(goal.labels) > 1
        if explicit or (topic_request and self.target_image not in ("pcbnew.exe", "eeschema.exe")):
            self.detail.configure(height=0)
            if isinstance(goal, PagePurpose) and not self.ai.get():
                if goal.control:
                    return self.message("Name the control", "Enable local AI or try “Find the font size control in preferences”.")
                self.message("Name the page", "Enable local AI or try “Where can I adjust the buffer size?”")
                return
            if isinstance(goal, PagePurpose):
                known = self.work.known_page(goal, bool(explicit))
                topic = known.preview if isinstance(known, Search) else "a topic chosen by local AI"
            else:
                topic = goal.preview
            where = ("Open settings from the app’s menu or toolbar." if explicit else
                     "Use the current settings window or open one from the app’s menu or toolbar.")
            if isinstance(goal, PagePurpose) and goal.control:
                target = known.preview if known else "a control chosen by local AI"
                return self.message("Find a setting", f"{where} Verify {target}. The value stays unchanged.")
            self.message("Open app settings", f"{where} Find {topic}. The app may remember your selection.")
            return
        if isinstance(goal, PagePurpose):
            self.detail.configure(height=0)
            if self.ai.get() is not True:
                self.message("Name the page", "Enable local AI for this question or try “Find the Units page in settings”.")
                return
            self.message("Find a settings page", "Local AI can choose a topic from your words. "
                         "The cursor can expand categories or switch tabs to find the page.")
            return
        if isinstance(goal, Search):
            self.detail.configure(height=0)
            where = "KiCad Preferences" if self.target_image in ("pcbnew.exe", "eeschema.exe") else "this window"
            self.message("Open page", f"Find {goal.preview} in {where}.\n"
                         "The cursor may switch tabs or select a sidebar category. The app may remember the selection.")
            return
        path = " → ".join(label.title() for label in goal.labels)
        if self.target_image in ("pcbnew.exe", "eeschema.exe"):
            path = "Preferences → " + path.replace("Pcb Editor", "PCB Editor")
        self.detail.configure(height=0)
        self.message("Open page", path + "\nOpening a category may also select it. "
                     "The app may load content or remember your selection.")

    def preview_rules(self):
        if app := new_game(self.text.get()):
            if self.navigation_action() != NEW_GAME:
                self.message("New game window", "Clear the PID and choose Connect to leave this window first.")
                return
            browser = "Chrome" if app == "chrome" else "Edge"
            self.detail.configure(height=0)
            self.message("New game · " + browser,
                         "Visits neal.fun in a fresh profile. The site sees the entry, including clues for later rules. "
                         "Stops by Rule 10. No automatic undo. Choose Open & solve.")
            return
        if not _game_browser(self):
            self.message("Pick the game window", "Use Pick window for the game on neal.fun in Chrome or Edge.")
            return
        task = rule_request(self.text.get())
        if task in ("start", "solve"):
            how = "One opening with a moon and egg" if task == "solve" else "Step by step"
            warning = " Rich text needs a single tab and has no undo." if task == "solve" else ""
            self.message("Experimental opening", f"{how} in a blank editor on neal.fun. "
                         f"The site sees the text. Stops by Rule 10.{warning} Choose {RULE_ACTIONS[task]}.")
        elif not self.work.rule_receipt:
            self.message("No verified move", "Keep the original game window connected after playing the opening.")
        elif task == "finish":
            if not can_finish(self.work):
                self.message("No partial opening", "Only an unfinished step-by-step entry can be replaced.")
                return
            self.message("Finish in one edit", "Replace the unchanged partial entry with a moon and egg solution. "
                         "The site sees the text. Stops by Rule 10. Choose Finish opening to confirm.")
        elif task == "undo":
            self.message("Clear this entry", "Only the unchanged game entry from this session can be cleared. "
                         "The game may keep its progress. Choose Undo opening to confirm.")
        else:
            self.message("Continue the opening", "Checks the last entry, then plays up to Rule 10. "
                         "The site can read the text. Choose Continue opening to confirm.")

    def preview_display(self):
        text, image = self.text.get(), self.target_image.lower()
        self.detail.configure(height=0)
        if key := display_turn.question(text, image):
            destination = "View → Appearance in VS Code" if image == display_turn.CODE else "Chrome Settings → Appearance"
            return self.message("Check " + display_turn.label(image, key),
                                f"Read {destination} in the picked window. No setting will change.")
        approval = display_turn.review(self.work, text, image)
        if not approval:
            example = "Is the minimap on?" if image == display_turn.CODE else "Is the Home button on?"
            return self.message("Which setting?", f'First check one display setting in this window. Try “{example}”')
        row, desired = approval
        from . import chrome_appearance, code_appearance
        options = code_appearance.OPTIONS if image == display_turn.CODE else chrome_appearance.OPTIONS
        action = options[row.key][1][desired]
        note = ("Already set. Check again to verify the same value." if desired == row.value else
                f'Apply “{action}” in this window? The setting may be saved or synced.')
        self.message(row.describe(row.value), note)
        self.reviewed_display = approval
        self.open_button.configure(text=self.display_button())

    def display_button(self):
        if self.reviewed_display and self.reviewed_display == display_turn.review(
                self.work, self.text.get(), self.target_image):
            row, desired = self.reviewed_display
            return "Check again" if desired == row.value else "Apply change"
        return "Review setting"

    def preview_code(self):
        from .code_appearance import OPTIONS
        task = _code_task(self)
        if not task or not _picked_code(self):
            self.message("Pick a VS Code window", "Choose Pick window and switch to the VS Code window you want to change.")
            return
        key, value = task
        if key == "undo":
            receipt = self.work.code_receipt
            if not receipt:
                self.message("Nothing to undo", "No verified VS Code change in this connection.")
                return
            key, value = receipt.key, receipt.before
        title, choices = OPTIONS[key]
        verb = "Restore" if task[0] == "undo" else "Apply"
        if task[0] in ("sidebar", "panel", "layout") and self.automatic_action():
            return self.message(title, f"Enter or voice will run “{choices[value]}” in the picked VS Code window.")
        note = "Keep a text file open. " if key == "sticky" else ""
        self.detail.configure(height=0)
        self.message(title, f"{verb} “{choices[value]}” in the picked window? {note}"
                     "VS Code may save or sync this setting beyond this window. Choose Change VS Code to confirm.")

    def preview_chrome(self):
        from .chrome_appearance import UNDO, describe, plan, targets_for
        tasks = plan(self.text.get().strip(), self.target_image)
        targets = targets_for(tasks, self.work.chrome_receipt)
        if not targets:
            return self.message("Nothing to undo", "No verified Chrome change in this connection.")
        title = "Restore Chrome preferences" if tasks == UNDO else "Change Chrome preferences"
        self.message(title, f"{describe(targets)}. Changes to this profile may sync.")
        self.reviewed_chrome = (tasks, self.work.check, self.work.handle, self.work.chrome_receipt)

    def choose_file_folder(self, folder):
        if (self.busy or self.closing or not self.folder_options.winfo_ismapped()
                or self.file_choice != self.text.get() or self.navigation_action() != "Choose folder"):
            return
        if folder is None:
            if not self.paired_folders.winfo_ismapped():
                return
            scoped = with_documents_and_downloads(self.text.get())
        else:
            scoped = with_folder(self.text.get(), folder)
        if scoped:
            # A click authorizes only the displayed scope. Recheck input before dispatch.
            self.text.set(scoped)
            if self.navigation_action() == "Show file":
                self.open_destination()

    def preview_explorer(self):
        from .explorer import preview
        if goal := explorer_request(self.text.get()):
            self.detail.configure(height=0)
            self.message("File Explorer · Preview", preview(goal, self.automatic_action()))
        elif needs_folder(self.text.get()):
            self.detail.configure(height=0)
            self.message("Which folder?", "Choose where to look for the file. "
                         "Explorer may show previews.")
            self.file_choice = self.text.get()
            if with_documents_and_downloads(self.file_choice):
                self.paired_folders.grid(row=3, column=0, columnspan=3, sticky="ew", padx=2, pady=2)
            else:
                self.paired_folders.grid_remove()
            self.folder_options.pack(after=self.detail, fill="x", pady=(0, 8))

    def explorer_result(self, result, original):
        self.message(result.title, result.detail)
        goal = explorer_request(original)
        if (result.outcome == "ambiguous" and goal and goal.order == "matching"
                and self.text.get().strip() == original and self.navigation_action() == "Show file"):
            self.detail.configure(text="Which match should I select? Choose by modified time or file size.")
            self.file_choice = goal
            self.file_options.pack(after=self.detail, anchor="w", pady=(0, 8))

    def select_match(self, order):
        goal = self.file_choice
        if (self.busy or self.closing or not goal or not self.file_options.winfo_ismapped()
                or self.navigation_action() != "Show file" or explorer_request(self.text.get()) != goal
                or order not in ("newest", "oldest", "largest", "smallest")):
            return
        # This click authorizes a fresh scan with the same filename filter and folder.
        self.text.set(f'Select the {order} {goal.kind} matching "{goal.fragment}" in {goal.folder.title()}')
        self.open_destination()

    def preview_settings(self):
        if key := powertoys.request(self.text.get()):
            how = ("Enter or voice can open this page." if self.automatic_action()
                   else "Choose Open Settings to continue.")
            return self.message("PowerToys · Preview", f"PowerToys → {powertoys.MODULES[key].heading}\n"
                                f"{how} PowerToys must be running in the tray. No settings will change.")
        if page := settings_request(self.text.get()):
            how = ("Enter or voice can open this page." if self.automatic_action()
                   else "Choose Open Settings to continue.")
            notice = ""
            if page in CHILD_PAGES and self.session.config["safety"]["max_batch"] >= 2:
                notice = " May follow the matching link on the parent page."
            if page == WINDOWS_PAGES["about"]:
                notice = " Device identifiers may be visible."
            elif page == WINDOWS_PAGES["installed"]:
                notice = " Installed app names may be visible."
            elif page in (WINDOWS_PAGES["ethernet"], WINDOWS_PAGES["advancednetwork"]):
                notice = " Network details may be visible."
            self.message("Windows Settings · Preview", f"{page.path}\n{how} No values will change.{notice}")
        elif goal := settings_question(self.text.get()):
            source = powertoys.MODULES if goal.tools else WINDOWS_PAGES
            pages = ", ".join(source[key].heading for key in goal.choices)
            how = ("Choose Open Settings." if self.ai.get() else "Enable local AI or name a page.")
            title = "PowerToys" if goal.tools else "Windows Settings"
            if goal.tools:
                how += " PowerToys must be running in the tray."
            self.message(title + " · Preview", f"Possible pages — {pages}.\n{how} No values will change.")

    def open_colors(self, dialog):
        if (self.busy or self.closing or self.work.pid is not None or self.target_image
                or self.pid_text.get().strip() or not self.ask_mode.get()):
            return
        try:
            boundary = input_boundary()
        except ProbeError:
            dialog.note.configure(text="Could not monitor input. Open Personalization → Colors manually.")
            return
        self.stop.clear()
        dialog.action.configure(state="disabled")
        dialog.note.configure(text="Opening Colors… Close this dialog or move the mouse to stop before launch.")
        dialog.win.bind("<Destroy>", lambda e: self.stop.set() if e.widget is dialog.win and self.busy else None)
        self.dispatch_settings("Open Windows color settings", boundary, dialog)

    def preview_check(self):
        goal = system_status.conditional(self.text.get())
        if goal:
            self.detail.configure(height=0)
            self.message("Run check", goal.preview)

    def read_status(self, text, boundary=None):
        kind = system_status.request(text)
        if not kind:
            return

        def show(sample):
            if self.stop.is_set() or self.text.get().strip() != text:
                return
            if not sample:
                reason = ("Video memory requires one NVIDIA GPU with working driver telemetry."
                          if kind == "vram" else "Windows could not report this value.")
                return self.message("Reading unavailable", reason)
            self.message(*sample.describe(self.session.config))
            if boundary and self.session.task_badge:
                self.session.task_badge.capacity(boundary, sample)

        self.message("Checking Windows", "Reading local capacity. No apps will open.")
        self.dispatch(lambda: system_status.read(kind), show, cancellable=True)

    def dispatch_settings(self, text, boundary, dialog=None):
        def done(result):
            if dialog is not None and dialog.win.winfo_exists():
                dialog.win.destroy()
            self.message(result.title, result.detail)

        ai = self.ai.get() if dialog is None else False
        goal = settings_question(text)
        if goal:
            title = "Finding a PowerToys page…" if goal.tools else "Finding a Windows page…"
        else:
            title = "Opening PowerToys settings…" if powertoys.request(text) else "Opening Windows Settings…"
        self.message(title, "Move the mouse or press Esc to stop before launch.")
        self.dispatch(lambda: self.work.open_windows_settings(text, boundary=boundary, stop=self.stop, ai=ai), done)

    def show_tool_result(self, text, result):
        from .navigation import APP_NAMES
        self.message(result.title, result.detail)
        if not result.app_options or self.stop.is_set() or self.text.get().strip() != text:
            return
        self.tool_offer = (text, {choice.app: choice for choice in result.app_options})
        for button in self.tool_buttons.values():
            button.grid_forget()
        for i, (app, choice) in enumerate(self.tool_offer[1].items()):
            self.tool_buttons[app].configure(text=("Start " if choice.start else "") + APP_NAMES[app])
            self.tool_buttons[app].grid(row=i//2, column=i%2, sticky="ew", padx=2, pady=2)
        self.tool_options.pack(after=self.detail, fill="x", pady=(0, 8))

    def choose_tool_app(self, app):
        if (self.busy or self.closing or not self.tool_offer or not self.tool_options.winfo_ismapped()
                or self.text.get().strip() != self.tool_offer[0] or app not in self.tool_offer[1]
                or self.navigation_action() != "Run choice"):
            return
        self.open_destination(selection=self.tool_offer[1][app])

    def open_destination(self, *, preview=False, automatic=False, origin=None, selection=None):
        if self.busy or self.closing:
            return
        # A stale button must never change a same-window repeat into a fresh
        # named request with inference or application startup privileges.
        expected = getattr(self, "repeat_context", None) if self.work.pid is None else None
        if expected is not None and (expected is not self.work.tool_context or
                                     not _follow_tool(self, self.text.get())):
            self.reset()
            return self.message("Follow-up expired", "Review the request again. No app was opened.")
        if not (action := self.navigation_action()):
            return
        if selection is not None and action != "Run choice":
            return
        if action == "Check setting" and (preview or (automatic and not self.automatic_action())):
            return self.preview_display()
        if action == "Review setting":
            approval = display_turn.review(self.work, self.text.get(), self.target_image)
            if preview or automatic or not approval or approval != self.reviewed_display:
                self.preview_display()
                return self.controls()
        if action in ("Open", "Open with AI") and (preview or (automatic and not self.automatic_action())):
            return self.preview_request()
        replay_context = None
        if action == "Reuse views":
            if preview or (automatic and not self.automatic_action()):
                return self.preview_request()
            if automatic:
                replay_context = self.work.tool_context
                if replay_context is None:
                    return self.preview_request()
        if action == "Open with AI" and _follow_tool(self, self.text.get()) and (preview or automatic):
            return self.preview_request()
        if action == "Run routine":
            if preview or automatic:
                return self.request_routine(automatic=automatic and not preview, origin=origin)
            return self.run_routine(self.reviewed_routine[0], automatic=False)
        if action == NEW_GAME and (preview or automatic):
            return self.preview_rules()
        if action in RULE_ACTIONS.values():
            if (preview or automatic or not _game_browser(self)
                    or (action == "Finish opening" and not can_finish(self.work))
                    or (action in ("Continue opening", "Undo opening") and not self.work.rule_receipt)):
                return self.preview_rules()
        if action == "Open menu":
            path = menu_path.request(self.text.get(), self.target_image)
            if (preview or (automatic and not self.automatic_action()) or
                    (isinstance(path, menu_intent.Purpose) and not self.ai.get()
                     and not menu_path.remembered(self.work, path))):
                return self.preview_menu_path()
        if action == "Review menu":
            task = menu_path.edit_request(self.text.get(), self.target_image)
            snapshot = self.reviewed_menu
            if (preview or not _tree_window(self) or (automatic and (snapshot is not None or not self.automatic_action()))
                    or (task == "undo" and snapshot is None)):
                return self.preview_menu_edit()
            if snapshot is not None and not snapshot.accepts(self.work, task):
                self.message("Review expired", "Check the current menu again. No change sent.")
                return self.controls()
        if action == "Open page" and (preview or not _tree_allowed(self) or (automatic and not self.automatic_action())):
            return self.preview_tree()
        if action == "Run check" and (preview or automatic and not self.automatic_action()):
            return self.preview_check()
        if action == "Open Settings" and (preview or (automatic and not self.automatic_action())
                                          or (not self.ai.get() and settings_question(self.text.get()))):
            return self.preview_settings()
        if action == "Choose folder" or (action in EXPLORER_ACTIONS and (preview or automatic and not self.automatic_action())):
            return self.preview_explorer()
        if action in IMAGE_ACTIONS and (preview or automatic and not self.automatic_action()):
            return sudoku_image.preview(self, action)
        if action == "Run choice" and (preview or automatic and not self.automatic_action()):
            return app_choice.preview(self)
        if action in ("Switch app", "Switch and open") and (preview or automatic and not self.automatic_action()):
            return app_switch.preview(self)
        if action == "Change VS Code":
            task = _code_task(self)
            if (preview or (automatic and not self.automatic_action()) or not task or not _picked_code(self)
                    or (task[0] == "undo" and not self.work.code_receipt)):
                return self.preview_code()
        if action in TAB_ACTIONS:
            goal = _desktop_goal(self)
            if (preview or not goal or (goal.inferred and self.ai.get() is not True)
                    or (automatic and not self.automatic_action())):
                return self.preview_explore()
        if action == "Change Chrome":
            from .chrome_appearance import plan as chrome_plan
            tasks = chrome_plan(self.text.get().strip(), self.target_image)
            if (preview or automatic or not tasks or
                    self.reviewed_chrome != (tasks, self.work.check, self.work.handle, self.work.chrome_receipt)):
                return self.preview_chrome()
        if action in WEB_ACTIONS and (preview or automatic and not self.automatic_action()):
            return self.preview_visit()
        if action in ("Search web", "Follow links", "Find page"):
            from .websites import request
            if self.reviewed_web_request != request(self.text.get(), self.target_image):
                return self.preview_visit()
        if preview and action in ("Switch tab", "Restore tab", "Locate text", "Find in tab"):
            return self.preview_tab_switch()
        if action == "Run plan" and ((automatic and not self.automatic_action())
                                     or (not self.ai.get() and self.needs_plan_model())):
            return self.preview_sequence()
        if preview and action in SEQUENCE_ACTIONS:
            return self.preview_sequence()
        text, ai = self.text.get().strip(), self.ai.get()
        if action == "Reuse views":
            ai = False  # Never fall back to inference from the replay button.
        if action in PUZZLE_ACTIONS and automatic and not self.automatic_action():
            return self.describe_puzzle()
        try:
            boundary = input_boundary()
        except ProbeError:
            self.message("Stopped", "Could not monitor input. Try picking the window again.")
            return
        if origin is not None and (self.stop.is_set() or boundary != origin):
            self.message("Voice action paused", "Input changed. Review the request before running it. No action has run.")
            return
        if origin is None:
            self.stop.clear()
        follow = _follow_tool(self, text)
        if ((expected is not None and not follow) or (replay_context is not None and
                (not follow or replay_context is not self.work.tool_context or not self.automatic_action()))):
            return self.message("Follow-up expired", "Review the request again. No app was opened.")
        if not follow:
            self.work.tool_context = None
        if action not in ("Open menu", "Review menu"):
            self.work.last_menu = None
        if action != "Review setting":
            self.work.display_reading = None
        if action != "Locate text":
            self.work.passage = None
        if not workspace_plan.follow_metric(text):
            self.work.tab_context = None
        if action == "Run check":
            self.message("Checking Windows", "Reading capacity once. Move the mouse or press Esc to stop.")
            self.detail.configure(height=0)
            return self.dispatch(lambda: self.work.check_capacity(text, boundary=boundary, stop=self.stop),
                                 lambda result: self.message(result.title, result.detail), cancellable=True)
        if action == "Check setting":
            self.message("Checking appearance", "Reading the selected window. Move the mouse or press Esc to stop.")
            return self.dispatch(lambda: self.work.check_display(text, boundary=boundary, stop=self.stop),
                                 lambda result: self.message(result.title, result.detail), cancellable=True)
        if action == "Review setting":
            self.message("Verifying the setting", "Move the mouse or press Esc to stop. No automatic retry.")
            return self.dispatch(lambda: self.work.change_checked(text, approval, boundary=boundary, stop=self.stop),
                                 lambda result: self.message(result.title, result.detail))
        if action == "Read status":
            return self.read_status(text, None if preview else boundary)
        if action == "Preview copy":
            if preview or automatic and not self.automatic_action():
                return self.preview_copy()
            goal = conversion(text)
            if goal:
                table = goal.kind == "pdf" or goal.name.lower().endswith(".pdf")
                dialog = self.open_chart(table, goal.name or None)
                if dialog:
                    dialog.load_goal(goal)
                return dialog
            return
        if action in IMAGE_ACTIONS:
            return sudoku_image.latest(self) if action == "Solve screenshot" else sudoku_image.paste(self)
        if action == "Run choice":
            self.message("Checking running apps…", "Move the mouse or press Esc to stop.")
            return self.dispatch(lambda: self.work.navigate_sequence(
                text, boundary=boundary, stop=self.stop, selection=selection, ai=ai,
                progress=lambda i, count, label: self.app_updates.put((i, count, label))),
                lambda result: self.show_tool_result(text, result), cancellable=True)
        if action == "Switch app":
            self.message("Finding window…", "Move the mouse or press Esc to stop.")
            return self.dispatch(lambda: app_switch.run(self.work, text, boundary, self.stop),
                                 lambda name: self.message("Switched to " + name, "Verified the active window."),
                                 cancellable=True)
        if action == "Switch and open":
            self.message("Finding window and opening tools…", "Move the mouse or press Esc to stop.")
            return self.dispatch(lambda: app_switch.run(self.work, text, boundary, self.stop, tools=True),
                                 lambda result: self.message(result.title, result.detail), cancellable=True)
        if action == "Open Settings":
            return self.dispatch_settings(text, boundary)
        if action in EXPLORER_ACTIONS:
            self.message("Checking File Explorer…", "Move the mouse or press Esc to stop before launch.")
            self.dispatch(lambda: self.work.show_in_explorer(text, boundary=boundary, stop=self.stop),
                          lambda result: self.explorer_result(result, text))
            return
        if action == "Review menu":
            if snapshot is not None:
                self.message("Verifying checkmark", "Move the mouse or press Esc to stop. No automatic retry.")
                # Keep the result even after Stop. The provider might already
                # have received the single change and need manual verification.
                return self.dispatch(lambda: self.work.apply_menu(text, snapshot, boundary=boundary, stop=self.stop),
                                     lambda result: self.message(result.title, result.detail))
            pane = menu_path.panel_request(text, self.target_image)
            if pane and (not automatic or self.auto_panels.get() is True):
                self.message("Checking panel visibility", "Move the mouse or press Esc to stop.")
                return self.dispatch(lambda: self.work.set_panel(text, boundary=boundary, stop=self.stop),
                                     lambda result: self.message(result.title, result.detail))
            self.message("Checking menu", "No change until you confirm. Move the mouse or press Esc to stop.")
            def offer_menu(result):
                self.detail.configure(height=0)
                self.message(result.title, result.detail)
                if result.outcome == "review":
                    self.reviewed_menu = self.work.menu_offer
            return self.dispatch(lambda: self.work.inspect_menu(
                text, boundary=boundary, stop=self.stop,
                progress=lambda index, total, label: self.app_updates.put((index - 1, total, label))),
                offer_menu, cancellable=True)
        if action == "Open menu":
            self.message("Opening menu", "Move the mouse or press Esc to stop.")
            def show_menu(result):
                trail = self.work.last_menu
                if result.outcome in ("opened", "present", "located") and isinstance(trail, menu_path.Trail) and trail.current(self.work):
                    path = menu_path.display_path(trail.labels)
                    if trail.item:
                        if menu_path.follow_option(self.work):
                            return self.message(result.title, path + " → " + menu_path.display_option(trail.item) +
                                                "\nTry “Turn it on” or “Turn it off” to review a change.")
                        return self.message(result.title, path + " → " + menu_path.display_option(trail.item) +
                                            "\nNo option selected. Press Esc to close the menu.")
                    return self.message(result.title, path + "\nPress Esc to close the menu.")
                self.message(result.title, result.detail)
            return self.dispatch(lambda: self.work.open_menu(
                text, boundary=boundary, stop=self.stop, ai=ai,
                progress=lambda index, total, label: self.app_updates.put((index - 1, total, label))),
                show_menu, cancellable=True)
        if action == "Open page":
            goal = tree_request(text, self.target_image)
            inferred = isinstance(goal, PagePurpose) and not self.work.known_page(
                goal, bool(menu_body(text, self.target_image)), continuing=is_continuation(text))
            if getattr(goal, "control", False):
                status = "Identifying the setting with local AI…" if inferred else "Finding the setting…"
            else:
                status = "Choosing a page with local AI…" if inferred else "Finding the settings page…"
            self.message(status, "Move the mouse or press Esc to stop.")
            self.dispatch(lambda: self.work.navigate_tree(
                text, boundary=boundary, stop=self.stop, ai=ai,
                progress=lambda index, total, label: self.app_updates.put((index - 1, total, label))),
                lambda result: self.message(result.title, result.detail))
            return
        if action == NEW_GAME or action in RULE_ACTIONS.values():
            self.message("Checking game…", "Move the mouse or press Esc to stop.")
            self.dispatch(lambda: self.work.play_rules(
                text, boundary=boundary, stop=self.stop,
                progress=lambda n: self.app_updates.put((n-1, 10, "Game rule")) if n else None),
                lambda result: self.message(result.title, result.detail))
            return
        if action in TAB_ACTIONS:
            self.message("Checking tabs…", "Move the mouse or press Esc to stop.")
            picked = (self.work.pid, self.work.handle, self.text.get())
            approved = action == "Open with OCR" and not automatic
            command = goal.command() if approved else text
            def tab_result(result):
                if (getattr(result, "outcome", None) == "offer_ocr" and
                        picked == (self.work.pid, self.work.handle, self.text.get())):
                    self.ocr_offer = picked
                    self.message(result.title, result.detail)
                elif result is self.work.pending and result.kind == "views":
                    self.plan = result
                    self.message(result.title, result.detail + "\nApply within 30 seconds. Esc cancels.")
                else:
                    self.message(result.title, result.detail)
            self.dispatch(lambda: self.work.explore_tabs(
                command, boundary=boundary, stop=self.stop, ai=ai, ocr_approved=approved,
                progress=lambda index, total, label: self.app_updates.put((index - 1, total, label))),
                tab_result, cancellable=True)
            return
        if action in WEB_ACTIONS:
            allow_start = not automatic or self.allow_start.get()
            def progress(step):
                self.app_updates.put(step if isinstance(step, tuple) else (1, 2, f"Checking {step} link"))
            self.message("Checking browser…", "Move the mouse or press Esc to stop. A sent address cannot be recalled.")
            self.dispatch(lambda: self.work.visit(text, boundary=boundary, stop=self.stop, allow_start=allow_start,
                                                   approved_search=action == "Search web" and not automatic,
                                                   approved_links=action in ("Follow links", "Find page") and not automatic,
                                                   ai=ai, allow_tools=action in ("Open both", "Switch or open"),
                                                   progress=progress),
                          lambda result: self.message(result.title, result.detail), cancellable=True)
            return
        if action in ("Locate text", "Find in tab"):
            from .page_text import is_heading
            self.message("Finding section" if is_heading(text) else "Finding text", "Move the mouse or press Esc to stop.")
            self.dispatch(lambda: self.work.locate_text(text, boundary=boundary, stop=self.stop, ai=ai),
                          lambda result: self.message(result.title, result.detail), cancellable=True)
            return
        if action in ("Switch tab", "Restore tab"):
            self.message("Checking tabs…", "Move the mouse or press Esc to stop.")
            self.dispatch(lambda: self.work.switch_tab(text, boundary=boundary, stop=self.stop),
                          self.tab_result, cancellable=True)
            return
        if action in SEQUENCE_ACTIONS:
            startup = self.allow_start.get()
            planning = self.needs_plan_model()
            self.message("Planning with local AI…" if planning else "Checking all apps…",
                         "Move the mouse or press Esc to stop.")
            def show_sequence(result):
                detail = result.detail
                if result.outcome == "opened" and workspace_plan.follow_steps(self.work, "Check again"):
                    self.detail.configure(height=0)
                    metric = self.work.tab_context.metric
                    rank = {"both": "Show the top three by CPU", "topmemory": "Show the top three by CPU",
                            "topcpu": "Show the top three by memory"}.get(metric, "Show the top three")
                    other = "What about CPU?" if metric in ("memory", "topmemory") else "What about memory?"
                    detail += f'\nFor two minutes, try "{rank}", "{other}" or "Check both again".'
                self.message(result.title, detail)
                if result.outcome == "interrupted" and result.remaining and self.can_stage_remaining(text):
                    self.remaining_request = (text, result.remaining)
                    self.remaining_button.pack(after=self.detail, anchor="w", pady=(0, 8))

            def run_sequence():
                from .app_sequence import HandoffStopped
                from .ask import Review
                try:
                    return self.work.navigate_sequence(
                        text, boundary=boundary, stop=self.stop, ai=ai, allow_start=startup, explicit=action == "Open apps",
                        workspace=action == "Run plan", automatic=automatic,
                        progress=lambda done, count, app: self.app_updates.put((done, count, app)))
                except HandoffStopped as exc:
                    if not exc.remaining:
                        raise
                    return Review("navigation", "Stopped between apps", ERRORS[str(exc)], "interrupted",
                                  remaining=exc.remaining)

            self.dispatch(run_sequence, show_sequence, cancellable=True)
            return
        if action == "Change VS Code":
            self.message("Checking VS Code…", "Move the mouse or press Esc to stop. Check the setting if interrupted.")
            self.dispatch(lambda: self.work.code_appearance(text, boundary=boundary, stop=self.stop),
                          lambda result: self.message(result.title, result.detail))
            return
        if action == "Change Chrome":
            self.message("Checking Chrome…", "Move the mouse or press Esc to stop. Check Appearance if interrupted.")
            self.dispatch(lambda: self.work.chrome_appearance(text, boundary=boundary, stop=self.stop,
                          progress=lambda i, count, label: self.app_updates.put((i, count, label))),
                          lambda result: self.message(result.title, result.detail))
            return
        if action in PUZZLE_ACTIONS:
            self.message("Checking Sudoku…" if preview else "Working on Sudoku…",
                         "Move the mouse or press Esc to stop.")
            self.applying = not preview
            self.progress = SimpleQueue()
            self.work.completed = 0
            def report(index, total):
                self.work.completed = index
                self.progress.put((None, index, total))
            self.dispatch(lambda: self.work.sudoku(text, boundary=boundary, stop=self.stop,
                                                 preview=preview, progress=report),
                          lambda result: self.message(result.title, result.detail), cancellable=preview)
            return
        self.message("Opening app…" if action == "Open app" else "Planning with local AI…" if action == "Open with AI"
                     else "Opening tool…", "Move the mouse or press Esc to stop.")
        named = self.named_app()
        navigate = self.work.navigate_named if named else self.work.navigate
        options = {"allow_start": not follow and (self.allow_start.get() or action == "Open app")} if named else {}
        if replay_context is not None:
            if not named or named != replay_context.app:
                return self.message("Follow-up expired", "Review the request again. No app was opened.")
            options["replay_context"] = replay_context
        if named and follow and not continuing(text):
            options["repeat"] = True

        def show_tool(result):
            detail = result.detail
            if named in ("code", "chrome", "msedge") and result.outcome in ("opened", "present"):
                from .launch import CATALOG
                example = "Settings" if "extensions" in text.lower() else "Extensions"
                if next_tool(self.work.tool_context, PREVIOUS_VIEW):
                    example = "the previous view"
                suggestion = "Now open " + example
                if next_tool(self.work.tool_context, "What about Energy Saver?"):
                    suggestion = ("What about Memory Saver?" if "Energy Saver" in detail else "What about Energy Saver?")
                if next_tool(self.work.tool_context, "What about notifications?"):
                    suggestion = ("What about location?" if self.work.tool_context.views[-1] == "notificationprefs"
                                  else "What about notifications?")
                if action == "Open with AI" and self.work.tool_context and self.work.tool_context.choices:
                    detail += ('\nFor two minutes, repeat a description with "Now show me" in this window. '
                               'Verified repeats skip the model.')
                else:
                    detail += f'\nFor two minutes, try "{suggestion}" in the same {CATALOG[named].title} window.'
                self.detail.configure(height=0)
            self.message(result.title, detail)

        self.dispatch(lambda: navigate(text, boundary=boundary, stop=self.stop, ai=ai, **options),
                      show_tool, cancellable=True)

    def open_documents(self):
        if self.busy or self.closing:
            return
        from .document_dialog import DocumentDialog
        self.reset()
        self.documents = DocumentDialog(self)
        self.busy = True
        self.controls()

    def open_video(self, color="red"):
        if self.busy or self.closing or self.applying or self.drawing or self.countdown is not None:
            return
        from .video_dialog import VideoDialog
        self.reset()
        self.video = VideoDialog(self, color)
        self.busy = True
        self.controls()
        return self.video

    def preview_copy(self):
        self.message("Preview copy", "Press Enter to find the file and preview the conversion locally. "
                     "Review the result before creating a new file.")

    def open_chart(self, table=False, filename=None):
        if self.busy or self.closing or self.applying or self.drawing or self.countdown is not None:
            return
        from .chart_dialog import ChartDialog
        self.reset()
        self.charts = ChartDialog(self, table, filename)
        self.busy = True
        self.controls()
        return self.charts

    def open_photos(self):
        if self.busy or self.closing:
            return
        from .photo_dialog import PhotoDialog
        self.reset()
        self.photos = PhotoDialog(self)
        self.busy = True
        self.controls()

    def toggle_tools(self):
        if self.busy:
            return
        self.reset()
        self.drawing = not self.drawing
        if self.drawing:
            self.navigator.pack_forget()
            self.tools.pack(fill="x")
            self.toggle.configure(text="Back to panel")
            self.ink_note.configure(text="Pick a tool, then click or drag on this monitor. Esc or right-click cancels drawing.")
            self.caption.focus_set()
        else:
            self.tools.pack_forget()
            self.navigator.pack(fill="x")
            self.toggle.configure(text="Draw on screen")
            self.entry.focus_set()

    def stroke(self, tool):
        if self.busy or not self.drawing:
            return
        caption, color = self.caption.get(), self.color.get()
        self.ink_note.configure(text="Preparing the drawing surface…")
        self.dispatch(lambda: self.session.ink.draw(tool, color, caption),
                      lambda _: self.ink_note.configure(text="One mark at a time. Esc or right-click cancels. Pick a tool to draw again."))

    def undo_mark(self):
        self.dispatch(self.session.ink.undo, lambda _: self.ink_note.configure(text="Removed the last mark, if present."))

    def clear_marks(self):
        def complete(_):
            if self.drawing:
                self.ink_note.configure(text="Marks cleared.")
            else:
                self.reset()
        def clear():
            self.session.clear_marks()
            if self.work.flow:
                self.work.discard()
        self.dispatch(clear, complete)

    def show_view(self, view):
        pid = self.session.pid
        self.target.configure(text=f"Process {pid}" if pid else "Practice viewer")
        if isinstance(view, Settings):
            self.strip.pack_forget()
            self.position.configure(text=f"{len(view.items)} view settings")
            return
        self.position.configure(text=f"Tab {view.active} of {view.count}")
        if pid is None:
            self.strip.pack(fill="x", pady=(10, 0))
            for index, label in enumerate(self.labels, 1):
                label.configure(bg=theme.SELECTED if index == view.active else theme.BASE,
                                fg=theme.ACCENT if index == view.active else theme.MUTED)
        else:
            self.strip.pack_forget()

    def message(self, title, text):
        self.tool_offer = None
        self.tool_options.pack_forget()
        self.file_choice = None
        self.file_options.pack_forget()
        self.folder_options.pack_forget()
        self.site_fallback.pack_forget()
        self.remaining_request = None
        self.remaining_button.pack_forget()
        self.reviewed_web_request = None
        self.reviewed_chrome = None
        self.reviewed_menu = None
        self.reviewed_display = None
        self.reviewed_routine = None
        self.summary.configure(text=title)
        self.detail.configure(text=text)

    def controls(self):
        state = "disabled" if self.busy else "normal"
        if os.name == "nt":
            if self.routine_scope():
                self.routine_button.pack(side="left", padx=(8, 0))
            else:
                self.routine_button.pack_forget()
            if self.shortcut_scope():
                self.tool_toggle.pack(side="right", padx=(0, 6))
            else:
                self.tool_toggle.pack_forget()
        if os.name == "nt" and self.ask_mode.get():
            if self.work.pid is None and not self.pid_text.get().strip():
                choices = ("Apps ▴" if self.app_choices.winfo_manager() else "Apps ▾", "Browser", "Editor", "Puzzle")
            else:
                choices = ("Tabs", "Point", "View", "Filter")
            for button, label in zip(self.shortcuts, choices):
                button.configure(text=label)
        self.auto_toggle.configure(state=state)
        if hasattr(self, "panel_toggle"):
            self.panel_toggle.configure(state=state)
            if self.auto_open.get() and (_tree_window(self) or _picked_code(self)) and self.note.winfo_manager():
                if not self.panel_toggle.winfo_manager():
                    self.panel_toggle.pack(anchor="w", before=self.note)
            else:
                self.panel_toggle.pack_forget()
        self.launch_toggle.configure(state=state)
        self.site_toggle.configure(state=state)
        self.sudoku_toggle.configure(state=state)
        self.repeat_context = None
        if action := self.navigation_action():
            if action in ("Reuse views", "Open with AI") and not continuing(self.text.get()) and _follow_tool(self, self.text.get()):
                self.repeat_context = self.work.tool_context
            if app := self.named_app():
                from .launch import CATALOG
                label = {"Open": "Open in ", "Open app": "Open "}.get(action)
                label = label + CATALOG[app].title if label else action
            else:
                label = action
            if action == "Open with AI" and chrome_intent.question(self.text.get(), "chrome.exe"):
                label = "Check with AI"
            if action == "Review menu":
                undo = menu_path.edit_request(self.text.get(), self.target_image) == "undo"
                label = "Restore setting" if undo else "Apply change" if self.reviewed_menu else "Find setting"
                if not self.reviewed_menu and (pane := menu_path.panel_request(self.text.get(), self.target_image)):
                    label = "Open panel" if pane.desired else "Hide panel"
            if action == "Review setting":
                label = self.display_button()
            if action == "Change Chrome":
                from .chrome_appearance import OPTIONS, UNDO, plan as chrome_plan
                tasks = chrome_plan(self.text.get().strip(), self.target_image)
                key, value = tasks[0]
                label = ("Undo Chrome" if tasks == UNDO else f"Apply {len(tasks)} settings" if len(tasks) > 1
                         else OPTIONS[key][1][value])
            if action in ("Open site", "Search web"):
                from .web_guides import Guide
                from .websites import request
                visit = request(self.text.get(), self.target_image)
                if isinstance(visit, Guide):
                    label = "Follow links" if visit.current else "Open guide"
                elif action == "Search web":
                    label = "Search and open" if visit.follow else "Search " + visit.site
            self.open_button.configure(text=label)
            self.open_button.pack(side="right")
        else:
            self.open_button.pack_forget()
        if self.find_mode.get() and self.review_ticket:
            self.remember.pack_forget()
            if eligible_label(self.review_ticket.name):
                self.forget.pack_forget()
                self.names_button.pack(side="left")
            self.crop_button.pack(side="right")
        elif self.crop_button.winfo_manager():
            self.crop_button.pack_forget()
            self.names_button.pack_forget()
            if self.find_mode.get():
                self.forget.pack(side="left")
                self.remember.pack(side="right")
        for button in self.buttons:
            button.configure(state=state)
        if action in TAB_ACTIONS and (goal := _desktop_goal(self)) and goal.inferred and self.ai.get() is not True:
            self.open_button.configure(state="disabled")
        if hasattr(self, "topic_row"):
            self.topic_controls()
        if hasattr(self, "category_button"):
            self.category_review = self.category_offer()
            if self.category_review:
                label = "Archive saved page order" if self.category_review[-1] else "Remember page order on this PC"
                self.category_button.configure(text=label)
                self.category_button.pack(after=self.detail, anchor="w", pady=(0, 7))
            else:
                self.category_button.pack_forget()
        hint = self.work.menu_hints
        if (not self.busy and hint and _tree_window(self) and (hint.saved or self.work.preference_heading)):
            label = (f"Archive {hint.saved.title()} menu hint" if hint.saved else
                     f"Remember {self.work.preference_heading.title()} menu on this PC")
            self.menu_hint_button.configure(text=label)
            self.menu_hint_button.pack(after=self.detail, anchor="w", pady=(0, 7))
        else:
            self.menu_hint_button.pack_forget()
        memory = self.work.plan_memory
        if not self.busy and self.routine_scope() and memory.enabled:
            self.plan_button.configure(text="Disable “Run my plan”")
            self.plan_button.pack(after=self.detail, anchor="w", pady=(0, 7))
        elif (not self.busy and action == "Run plan" and self.auto_open.get() is True and memory.last
              and memory.candidate(self.app_steps())
              and workspace_plan.hands_free(memory.last, self.allow_start.get())):
            self.plan_button.configure(text="Enable “Run my plan” for this session")
            self.plan_button.pack(after=self.detail, anchor="w", pady=(0, 7))
        else:
            self.plan_button.pack_forget()
        if ((action == "Run plan" and self.work.plan_memory.prefill(self.app_steps()))
                or (action in ("Open with AI", "Reuse views") and _follow_tool(self, self.text.get())
                    and self.work.tool_context and self.work.tool_context.choices)):
            self.forget_plan_button.pack(after=self.detail, anchor="w", pady=(0, 7))
        else:
            self.forget_plan_button.pack_forget()
            if action == "Run plan" and not self.ai.get() and self.needs_plan_model():
                self.open_button.configure(state="disabled")
        if action == "Open Settings" and not self.ai.get() and settings_question(self.text.get()):
            self.open_button.configure(state="disabled")
        if action == "Open page" and not _tree_allowed(self):
            self.open_button.configure(state="disabled")
        if action == "Change VS Code" and _code_task(self)[0] == "undo" and not self.work.code_receipt:
            self.open_button.configure(state="disabled")
        if (action == "Review menu" and menu_path.edit_request(self.text.get(), self.target_image) == "undo"
                and not self.work.menu_receipt):
            self.open_button.configure(state="disabled")
        if action == "Finish opening" and not can_finish(self.work):
            self.open_button.configure(state="disabled")
        if action in ("Continue opening", "Undo opening") and not self.work.rule_receipt:
            self.open_button.configure(state="disabled")
        for widget in (self.entry, self.pid, self.checkbox, self.mode_button, self.ask_button):
            widget.configure(state=state)
        if os.name == "nt":
            self.view_button.configure(state=state)
            if self.view_mode.get():
                self.voice_button.configure(state="disabled")
            for widget in (self.caption, *self.swatches):
                widget.configure(state=state)
        else:
            self.move_button.configure(state=state)
        if not self.plan:
            self.apply.configure(state="disabled")
        if action == NEW_GAME or action in RULE_ACTIONS.values():
            if action == NEW_GAME or not self.work.rule_receipt:
                self.undo.configure(state="disabled")
        elif action in PUZZLE_ACTIONS:
            if not self.work.sudoku_receipt:
                self.undo.configure(state="disabled")
        elif action in ("Switch tab", "Restore tab", "Switch or open", "Find in tab", "Locate text"):
            if not self.work.title_receipt:
                self.undo.configure(state="disabled")
        elif action == "Review menu":
            if not self.work.menu_receipt:
                self.undo.configure(state="disabled")
        elif action == "Change Chrome" or (action == "Review setting" and not _picked_code(self)):
            if not self.work.chrome_receipt:
                self.undo.configure(state="disabled")
        elif action in ("Change VS Code", "Review setting"):
            if not self.work.code_receipt:
                self.undo.configure(state="disabled")
        elif not (self.work.can_undo if self.ask_mode.get() else self.session.can_undo):
            if not (_picked_code(self) and self.work.code_receipt):
                self.undo.configure(state="disabled")
        sequence = self.ask_mode.get() and self.work.app_replay and not self.pid_text.get().strip()
        self.replay.configure(text="Replay apps" if sequence else "Replay")
        if not sequence and not (self.work.can_replay if self.ask_mode.get() else self.session.last_route):
            self.replay.configure(state="disabled")
        if self.review_hint is None:
            self.remember.configure(state="disabled")
        if not self.session.hints and not getattr(self.session, "grid_reading", None):
            self.forget.configure(state="disabled")
        self.model_controls()

    def pid_changed(self, *_):
        if getattr(self, "voice_shortcut", None) is not None:
            self.stop_voice_shortcut()
        self.clear_routine_permissions()
        self.work.title_receipt = None
        self.work.passage = None
        self.work.last_menu = None
        self.work.menu_meanings.clear()
        self.work.display_reading = self.reviewed_display = None
        self.work.menu_offer = self.work.menu_receipt = None
        self.work.code_receipt = None
        self.work.rule_receipt = None
        self.work.tab_replay = ""
        self.work.tree_replay = ""
        self.work.settings_dialog = None
        self.work.clear_tab_hints()
        self.work.page_meanings.clear()
        self.work.windows_meanings.clear()
        self.work.view_meanings.clear()
        self.work.switch_meanings.clear()
        self.work.guide_meanings.clear()
        self.work.page_categories.clear()
        self.work.plan_memory.clear()
        self.work.sudoku_receipt = self.work.sudoku_target = None
        self.auto_sites.set(False)
        self.work.tool_context = self.work.tab_context = self.work.app_replay = None
        self.auto_open.set(False)
        self.allow_start.set(False)
        self.auto_sudoku.set(False)
        if not self.busy:
            self.reset()

    def reset(self):
        self.tool_offer = None
        self.tool_options.pack_forget()
        self.reviewed_menu = None
        self.reviewed_display = None
        self.reviewed_routine = None
        self.ocr_offer = None
        if os.name == "nt" and self.app_choices.winfo_manager():
            self.app_choices.pack_forget()
            self.note.pack(fill="x", before=self.checkbox.master)
        if (self.plan is not None or self.review_hint is not None or self.session.guiding or self.review_ticket
                or self.work.hint_result):
            # This worker is serialized ahead of any subsequent preview or confirmation.
            self.executor.submit(self.work.discard if self.ask_mode.get() else self.session.discard)
        self.plan = None
        self.review_hint = None
        self.review_ticket = None
        self.apply.configure(text="Apply changes" if self.view_mode.get() else "Apply move")
        self.detail.configure(height=2)
        self.controls()
        if self.ask_mode.get():
            self.apply.configure(text="Apply")
            self.detail.configure(height=3)
            if self.work.pid is None and os.name == "nt" and not self.pid_text.get().strip():
                if not self.auto_toggle.winfo_manager() and self.note.winfo_manager():
                    self.auto_toggle.configure(text="Open tools, tabs, folders or Settings on Enter or voice")
                    self.auto_toggle.pack(anchor="w", before=self.note)
                    self.launch_toggle.pack(anchor="w", before=self.note)
                    self.site_toggle.pack(anchor="w", before=self.note)
                    self.sudoku_toggle.pack(anchor="w", before=self.note)
                how = ("Enter or voice brings a single matching window forward and opens the tool."
                       if self.auto_open.get() else "Choose Open to bring one matching window forward. Enter previews.")
                if routine_request(self.text.get()):
                    self.message("Run a routine", "Use Preview to inspect the steps or Routines to manage saved names.")
                elif rule_request(self.text.get()) or new_game(self.text.get()):
                    self.preview_rules()
                elif tree_request(self.text.get()):
                    self.preview_tree()
                elif _code_task(self):
                    self.preview_code()
                elif (action := self.navigation_action()) == "Read status":
                    self.message("Windows status", "Press Enter for a local reading. No apps will open.")
                elif action == "Run check":
                    self.preview_check()
                elif action == "Open Settings":
                    self.preview_settings()
                elif action in EXPLORER_ACTIONS:
                    self.preview_explorer()
                elif action in IMAGE_ACTIONS:
                    sudoku_image.preview(self, action)
                elif action == "Run choice":
                    app_choice.preview(self)
                elif action in ("Switch app", "Switch and open"):
                    app_switch.preview(self)
                elif action == "Preview copy":
                    self.preview_copy()
                elif action in PUZZLE_ACTIONS:
                    self.describe_puzzle()
                elif action in WEB_ACTIONS:
                    self.preview_visit()
                elif action in ("Switch tab", "Restore tab", "Locate text", "Find in tab"):
                    self.preview_tab_switch()
                elif action in SEQUENCE_ACTIONS:
                    self.preview_sequence()
                elif self.allow_start.get() or action == "Open app":
                    how = ("Enter or voice can start apps." if self.auto_open.get() and self.allow_start.get()
                           else "Choose Open to start or switch to an app.")
                    self.message("Open an app", how + " Apps may restore previous work or use the network.")
                else:
                    self.message("What do you need?", "Try “Open Chrome and VS Code” or "
                                 "“Help me review my Git changes”. " + how)
            elif self.work.pid is None:
                self.auto_toggle.pack_forget()
                self.launch_toggle.pack_forget()
                self.site_toggle.pack_forget()
                self.sudoku_toggle.pack_forget()
                if _code_task(self):
                    self.preview_code()
                else:
                    self.message("Ask", "Try “Remind me to call Sam tomorrow at 9 AM”. Connect to a trusted app for tabs and control hints.")
            elif rule_request(self.text.get()) or new_game(self.text.get()):
                self.preview_rules()
            elif self.navigation_action() in ("Check setting", "Review setting"):
                self.preview_display()
            elif tree_request(self.text.get(), self.target_image) and not _desktop_tabs(self):
                self.preview_tree()
            elif _code_task(self):
                self.preview_code()
            elif _desktop_tabs(self):
                if not self.auto_toggle.winfo_manager() and self.note.winfo_manager():
                    self.auto_toggle.configure(text="Open tabs, menus or settings pages on Enter or voice" if _tree_window(self)
                                               else "Open or explore tabs on Enter or voice")
                    self.auto_toggle.pack(anchor="w", before=self.note)
                if menu_path.edit_request(self.text.get(), self.target_image):
                    self.preview_menu_edit()
                elif menu_path.request(self.text.get(), self.target_image):
                    self.preview_menu_path()
                elif tree_request(self.text.get(), self.target_image):
                    self.preview_tree()
                elif self.navigation_action() in TAB_ACTIONS:
                    self.preview_explore()
                elif _tree_window(self):
                    self.message("Window connected", "Try “Open the Playback tab” or “Where can I adjust the buffer size?” "
                                 "Use a trusted app. The selected page may load content.")
                else:
                    self.message("Window connected", "Try “Open the Playback tab” or “Open the tab with the Monitor button”. "
                                 "Use a trusted app with one tab strip.")
            elif (self.target_image and self.target_image not in EDITOR_IMAGES
                  and self.target_image not in ("chrome.exe", "msedge.exe")):
                self.auto_toggle.pack_forget()
                self.message("Check the window", "Pick a trusted window before exploring its tabs.")
            elif self.navigation_action() in PUZZLE_ACTIONS:
                self.describe_puzzle()
            elif self.navigation_action() in WEB_ACTIONS:
                self.preview_visit()
            elif self.navigation_action() in ("Switch tab", "Restore tab", "Locate text", "Find in tab"):
                self.preview_tab_switch()
            elif self.navigation_action() == "Change Chrome":
                self.preview_chrome()
            elif self.target_image in EDITOR_IMAGES:
                app = EDITOR_IMAGES[self.target_image]
                example = {"code": "Open Search then Problems", "pcbnew": "Open board statistics",
                           "vlc": "Open track synchronization", "audacity": "Open audio settings",
                           "eeschema": "Open the electrical rules checker", "winword": "Open margins",
                           "excel": "Open conditional formatting", "powerpnt": "Open slide size"}[app]
                mode = "Enter or voice opens tools." if self.auto_open.get() else "Choose Open to navigate."
                self.message(EDITOR_NAMES[app] + " connected", "Try “" + example + "”. " + mode)
            elif self.target_image:
                mode = "Enter and voice open matching tools." if self.auto_open.get() else "Choose Open to run or Preview for guidance."
                example = "Show the bookmarks bar" if self.target_image == "chrome.exe" else "Open download settings"
                if self.auto_sudoku.get():
                    example, mode = "Solve this Sudoku", "Enter or voice fills empty cells. Move the mouse to stop."
                self.message("Browser connected", "Try “" + example + "”. " + mode)
            else:
                self.message("Ask", "Try “next tab then circle the Print button”. Changing task type clears the previous undo.")
        elif self.view_mode.get():
            if self.session.backend is None:
                self.message("Choose a trusted app", "Connect to a window with display checkboxes. Only use local view preferences.")
            else:
                self.message("Review a view change", "Open Settings to pick a checkbox, or try “show gridlines and hide the ruler”.")
        elif self.find_mode.get():
            if self.session.backend is None:
                self.message("Choose a window", "Connect to a trusted app to look up its control labels. No clicks are sent.")
            else:
                self.message("Ready to point", "Try “circle Print then underline Settings”. Move the mouse or press Esc to stop.")
        elif self.move_mode.get() and self.session.pid is None:
            self.message("Choose a trusted app", "Connect by PID on local X11. Keep its tabs visible beside the panel.")
        elif self.session.backend is None:
            self.message("Choose an app", "Connect by PID or return to the practice viewer.")
        elif self.session.pid is None:
            self.message("Practice safely", "Try “circle tab 3” or “tab 2 then last tab”. Practice changes stay in this panel.")
        else:
            self.message("Ready to preview", "Try “point to tab 2” or “next tab”. Esc discards the preview.")

    def dispatch(self, job, done, *, cancellable=False):
        if self.busy or self.closing:
            return
        self.busy = True
        self.discard_result = False
        self.plan = None
        self.review_hint = None
        self.review_ticket = None
        self.controls()
        self.app_updates = SimpleQueue()
        future = self.executor.submit(job)
        app_status = None

        def poll():
            nonlocal app_status
            if self.voice_focus is not None:
                self.voice_progress(finished=future.done())
            while True:
                try:
                    app_status = self.app_updates.get_nowait()
                except Empty:
                    break
                index, total, title = app_status
                label = f"Move {index+1}" if total is None else f"{index+1} of {total}"
                self.message(f"{label} · {title}", "Move the mouse or press Esc to stop.")
            while True:
                try:
                    index, total = self.tour_updates.get_nowait()
                except Empty:
                    break
                if not self.stop.is_set():
                    self.message(f"Hint {index} of {total}", "Move the mouse or press Esc to stop. No controls will be activated.")
            while self.applying:
                try:
                    view, index, total = self.progress.get_nowait()
                except Empty:
                    break
                if not self.ask_mode.get():
                    self.show_view(view)
                if not self.stop.is_set():
                    note = "" if self.session.settings or self.ask_mode.get() else f"Tab {view.active} selected. "
                    self.message(f"Verified {index} of {total}", note + "Move the mouse or press Esc to stop.")
            if not future.done():
                self.root.after(25, poll)
                return
            self.expire_browser_search()
            self.busy = False
            if self.voice_focus is not None:
                failed = self.discard_result or future.cancelled() or future.exception() is not None
                self.finish_voice_preparation(None if failed else future.result())
                self.hide_voice()
                if self.shortcut_popup is not None and not failed:
                    self.shortcut_popup.stage("working")
            applied, self.applying = self.applying, False
            if self.closing:
                self.close()
                return
            try:
                result = future.result()
                if cancellable and self.discard_result:
                    self.executor.submit(self.work.discard if self.ask_mode.get() else self.session.discard)
                    self.reset()
                else:
                    done(result)
            except Exception as error:
                if self.session.backend is None and not (self.ask_mode.get() and self.work.pid):
                    self.strip.pack_forget()
                    self.target.configure(text="No target")
                    self.position.configure(text="")
                if app_status:
                    index, total, title = app_status
                    count = f"Completed {index} moves. " if total is None else f"Verified {index} of {total} steps. "
                    self.message(f"Stopped at {title}", count +
                                 ERRORS.get(str(error), "Check the last window before retrying."))
                elif applied and self.ask_mode.get() and self.navigation_action() in PUZZLE_ACTIONS:
                    self.message("Sudoku stopped", ERRORS.get(str(error), "Check the board before retrying."))
                elif applied and self.ask_mode.get():
                    self.message(f"Stopped · {self.work.completed} verified",
                                 "Check the app before retrying. A change may have taken effect. " +
                                 ("Review undo to restore verified steps." if self.work.can_undo else ""))
                elif applied and self.session.settings:
                    if self.session.verified_view is not None:
                        self.show_view(self.session.verified_view)
                    n = self.session.completed
                    note = ("Check the app. Review undo can restore verified changes."
                            if self.session.can_undo else "Check the app before retrying. A change may have taken effect.")
                    self.message(f"Stopped · {n} verified", note)
                elif applied and str(error) == "tabs_cancelled" and self.session.completed:
                    self.show_view(self.session.verified_view)
                    note = "Review undo to restore the starting tab." if self.session.can_undo else "No moves remain queued."
                    n = self.session.completed
                    self.message(f"Stopped after {n} move" + ("s" if n > 1 else ""), note)
                elif self.drawing:
                    self.ink_note.configure(text=ERRORS.get(str(error), "Drawing stopped. Try reopening the panel."))
                else:
                    self.message("Operation stopped", ERRORS.get(str(error), "Check the app and reconnect before retrying."))
            if not self.busy:
                if self.voice_shortcut is not None:
                    self.voice_shortcut.take()  # Drop any press between the last idle poll and completion.
                if self.shortcut_popup is not None:
                    self.finish_shortcut(review=not self.discard_result)
            self.controls()
        self.root.after(25, poll)

    def cancel(self, _=None):
        if getattr(self, "shortcut_popup", None) is not None:
            if self.voice_open and self.voice_focus is None:
                self.finish_shortcut()
            else:
                self.shortcut_popup.stage("cancelling")
        self.prepare_after_release = None
        self.resume_on_insert = False
        if self.voice_preparation is not None:
            self.voice_preparation.cancel()
        if self.voice_navigation is not None:
            self.voice_navigation.retire.set()
        if not self.busy and os.name == "nt" and self.app_choices.winfo_manager():
            self.reset()
            self.entry.focus_set()
            return
        if not self.busy and self.cancel_preparation():
            self.model_controls()
            self.reset()
            return
        if self.documents:
            self.documents.cancel()
            return
        if self.video:
            self.video.cancel()
            return
        if self.charts:
            self.charts.cancel()
            return
        if self.photos:
            self.photos.cancel()
            return
        if self.voice_open and self.voice_focus is None:
            self.hide_voice()
            self.busy = False
            self.reset()
            return
        if self.review_frame is not None:
            self.finish_review(False)
            return
        if self.countdown is not None:
            self.root.after_cancel(self.countdown)
            self.countdown = None
            self.busy = False
        if self.busy:
            self.discard_result = True
            self.stop.set()
            if self.applying:
                self.message("Stopping…", "No more actions will be queued. Checking the current state.")
        elif self.drawing:
            self.clear_marks()
        else:
            self.reset()

    def on_edit(self, action):
        """Only remember an insertion against this exact automatic eviction."""
        self.prepare_after_release = None
        if (action == "1" and self.resume_on_insert and not self.closing and not self.busy
                and not self.drawing and not self.voice_open):
            if self.release_job is not None:
                self.prepare_after_release = self.release_job
            else:
                self.prepare_on_insert()
        return True

    def prepare_on_insert(self):
        if not self.resume_on_insert:
            return
        self.resume_on_insert = False
        if (not self.closing and not self.busy and not self.drawing and not self.voice_open
                and self.ai.get() and self.session.config["ollama"].get("prepare_after_idle") is True
                and self.release_job is None and self.session.release_at is None and not self.session.models.busy
                and not self.session.models.failed.is_set() and self.preparing is None):
            self.start_preparation()

    def start_preparation(self):
        self.preparation_error = ""
        try:
            self.preparing = self.session.prepare_model(allow_wait=True)
        except (ProbeError, RuntimeError) as error:
            self.preparation_error = ERRORS.get(str(error), ERRORS["unavailable"])
        self.model_controls()

    def change_ai(self):
        self.prepare_after_release = None
        self.resume_on_insert = False
        if not self.ai.get():
            self.verified_tools = None
            self.work.clear_tab_hints()
            self.work.suggestions = None
            self.work.page_meanings.clear()
            self.work.menu_meanings.clear()
            self.work.windows_meanings.clear()
            self.work.view_meanings.clear()
            self.work.switch_meanings.clear()
            self.work.guide_meanings.clear()
        self.reset()
        if self.ai.get():
            if not self.closing and self.session.task_badge:
                self.session.task_badge.prepare()
            if (self.session.config["ollama"].get("prepare_on_enable", False)
                    and not self.closing and not self.busy and self.release_job is None
                    and self.session.release_at is None and not self.session.models.busy
                    and not self.session.models.failed.is_set()):
                self.start_preparation()
        elif not self.cancel_preparation() and not self.session.models.busy and self.release_job is None:
            self.dispatch(self.session.release_model, lambda _: self.reset())

    def quick(self, text):
        if (text == "replay" and self.ask_mode.get() and _tree_window(self)
                and isinstance(self.work.tree_replay, str) and self.work.tree_replay):
            text = self.work.tree_replay
        if text == "undo" and self.navigation_action() in RULE_ACTIONS.values() and self.work.rule_receipt:
            text = "Undo puzzle opening"
        if text == "undo" and self.navigation_action() in PUZZLE_ACTIONS and self.work.sudoku_receipt:
            text = "Undo Sudoku"
        if text == "replay" and self.ask_mode.get() and self.work.tab_replay:
            if not _desktop_tabs(self):
                self.message("Check the window", "Pick the original window and make a new tab request.")
                return
            text = self.work.tab_replay
        if text == "replay" and self.ask_mode.get() and self.work.app_replay and not self.pid_text.get().strip():
            text = self.work.app_replay
        if text == "undo" and self.navigation_action() == "Review menu":
            text = "Undo menu change"
        if text == "undo" and self.navigation_action() == "Review setting":
            text = "Undo VS Code change" if _picked_code(self) else "Undo Chrome change"
        if text == "undo" and self.navigation_action() == "Change Chrome":
            text = "Undo Chrome change"
        if text == "undo" and (_code_task(self) or
                                (_picked_code(self) and self.work.code_receipt and not self.work.can_undo)):
            text = "Undo VS Code change"
        if text == "undo" and self.navigation_action() in ("Switch tab", "Restore tab", "Switch or open", "Find in tab", "Locate text") and self.work.title_receipt:
            text = "Undo tab switch in " + ("Chrome" if self.work.title_receipt.app == "chrome" else "Edge")
        self.text.set(text)
        self.preview()

    def choose_app(self, name, *, switch=False):
        if self.busy or self.closing or not self.ask_mode.get() or self.work.pid or self.pid_text.get().strip():
            return
        self.text.set(("Switch to " if switch else "Open ") + name)
        self.entry.focus_set()
        self.entry.icursor("end")
        self.preview()

    def shortcut(self, index):
        if self.ask_mode.get():
            examples = ["Next tab", "Circle the Print button", "Show gridlines", 'Filter for "Lake" then select the second match']
            if os.name == "nt" and self.work.pid is None and not self.pid_text.get().strip():
                if index == 0:
                    if self.app_choices.winfo_manager():
                        self.reset()
                    else:
                        self.note.pack_forget()
                        self.app_choices.pack(fill="x", before=self.checkbox.master)
                        self.shortcuts[0].configure(text="Apps ▴")
                    return
                examples = ["", "Open privacy settings in Chrome", "Open Search then Problems in VS Code", "Open and solve Sudoku"]
            elif _desktop_tabs(self):
                examples[0] = "Open the tab with the Monitor button"
            elif os.name != "nt":
                examples[2:] = ["Circle tab 2", "Next tab then last tab"]
            self.text.set(examples[index])
            self.entry.focus_set()
            self.entry.icursor("end")
        elif self.view_mode.get():
            if index == 0:
                if not self.session.settings or self.session.backend is None:
                    self.reset()
                    return
                self.view_menu.delete(0, "end")
                for key, on in self.session.backend.current.items:
                    title = f"{view_label(key)}    ·    {'On' if on else 'Off'}"
                    request = ("Hide " if on else "Show ") + meaning(key)
                    self.view_menu.add_command(label=title, command=lambda s=request: self.quick(s))
                anchor = self.shortcuts[0]
                self.view_menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
                return
            self.text.set(("", "Show ", "Hide ", self.text.get().rstrip() + " then ")[index])
            self.entry.focus_set()
            self.entry.icursor("end")
        elif self.find_mode.get():
            prefix = ("Point to ", "Circle ", "Draw an arrow to ", "Underline ")[index]
            self.text.set(prefix)
            self.entry.focus_set()
            self.entry.icursor("end")
        else:
            self.quick(("first tab", "previous tab", "next tab", "last tab")[index])

    def practice(self):
        self.ask_mode.set(False)
        self.find_mode.set(False)
        self.view_mode.set(False)
        self.move_mode.set(False)
        self.mode_changed()

    def mode_changed(self, *, initial=False):
        if getattr(self, "voice_shortcut", None) is not None:
            self.stop_voice_shortcut()
        self.clear_routine_permissions()
        self.work.plan_memory.clear()
        self.work.sudoku_receipt = self.work.sudoku_target = None
        self.work.rule_receipt = None
        self.work.tool_context = self.work.tab_context = self.work.app_replay = None
        find = self.find_mode.get()
        for button in (self.undo, self.replay, self.apply, self.forget, self.remember, self.crop_button, self.names_button):
            button.pack_forget()
        (self.forget if find else self.undo).pack(side="left")
        if not find:
            self.replay.pack(side="left", padx=(6, 0))
        (self.remember if find else self.apply).pack(side="right")
        labels = ("Point", "Circle", "Arrow", "Underline") if find else ("First", "Previous", "Next", "Last")
        if self.view_mode.get():
            labels = ("Settings ▾", "Show", "Hide", "Then")
        if self.ask_mode.get():
            labels = ("Tabs", "Point", "View", "Filter") if os.name == "nt" else ("Tabs", "Point", "Circle", "Batch")
        for button, label in zip(self.shortcuts, labels):
            button.configure(text=label)
        self.question.configure(text="Which control should I find?" if find else "Where should I point or move?")
        if self.view_mode.get():
            self.question.configure(text="Which view settings should change?")
        if self.ask_mode.get():
            self.question.configure(text="What should I help with?")
        if initial:
            # At launch there is no live window to disconnect or wait on.
            self.session.disconnect()
            self.target.configure(text="Open apps")
            self.position.configure(text="Ask")
            self.reset()
            return
        # The user chooses a window again for the different accessibility permission.
        self.attach(None)

    def topic_offer(self):
        if self.busy or self.closing or self.applying or not _tree_window(self) or not self.work.page_hints:
            return None
        text = self.text.get()
        purpose = tree_request(text, self.target_image)
        if is_continuation(text):
            return None
        body = menu_body(text, self.target_image)
        via = body is not None
        store = self.work.page_hints
        if not isinstance(purpose, PagePurpose):
            from .page_goals import Search, previous_purpose
            if isinstance(purpose, Search):
                previous = previous_purpose(body or text)
                if previous and (saved := store.saved(previous, via)):
                    return TopicOffer(store, previous, via, saved, saved=True, retired=True)
            return None
        saved = store.saved(purpose, via)
        live = self.work.session_page(purpose, via)
        if saved or live:
            return TopicOffer(store, purpose, via, saved or live.labels[0], saved=bool(saved))

    def topic_controls(self):
        self.topic_review = self.topic_offer()
        if not self.topic_review:
            self.topic_row.pack_forget()
            return
        title = self.topic_review.topic.title()
        label = f"Archive {title} shortcut" if self.topic_review.saved else f"Remember {title} on this PC"
        self.topic_save.configure(text=label)
        if self.topic_review.can_preview:
            self.topic_use.pack(side="left", padx=(6, 0))
        else:
            self.topic_use.pack_forget()
        self.topic_row.pack(after=self.detail, anchor="w", pady=(0, 7))

    def preview_topic(self):
        from .tree_goals import menu_command
        offer = self.topic_offer()
        if offer and offer == self.topic_review and offer.can_preview and self.topic_use.winfo_ismapped():
            goal = offer.purpose.destination(offer.topic)
            self.text.set(menu_command(goal) if offer.via_menu else goal.command())
            self.preview_tree()

    def change_topic(self):
        offer = self.topic_offer()
        if not offer or offer != self.topic_review or not self.topic_save.winfo_ismapped():
            return

        def change():
            try:
                offer.store.change(self.work, offer.purpose, offer.via_menu, offer.topic,
                                   archive=offer.saved, approved=True)
            except (OSError, ValueError, ProbeError, RecursionError):
                return "Check shortcut", "Reconnect to check the saved topics before trying again."
            if offer.saved:
                return "Shortcut archived", "Earlier local records remain on disk."
            return "Shortcut saved", "Saved a fingerprint and topic on this PC. No permissions saved."

        self.dispatch(change, lambda result: self.message(*result))

    def category_offer(self):
        if self.busy or self.closing or self.applying or not _tree_window(self) or not self.work.category_hints:
            return None
        goal = tree_request(self.text.get(), self.target_image)
        return self.work.category_hints.offer(self.work, goal)

    def change_category(self):
        offer = self.category_offer()
        if not offer or offer != self.category_review or not self.category_button.winfo_ismapped():
            return
        store, goal, order, archive = offer

        def change():
            try:
                store.change(self.work, goal, order, archive=archive, approved=True)
            except (OSError, ValueError, ProbeError, RecursionError):
                return "Check page order", "Reconnect to check the saved order before trying again."
            if archive:
                return "Page order archived", "Earlier local records remain on disk."
            return "Page order saved", "Saved a fingerprint and search order. Every page will be checked again."

        self.dispatch(change, lambda result: self.message(*result))

    def change_menu_hint(self):
        hint = self.work.menu_hints
        if (self.busy or self.closing or self.applying or not _tree_window(self) or not hint
                or not self.menu_hint_button.winfo_ismapped()):
            return
        archive = hint.saved is not None
        heading = hint.saved or self.work.preference_heading
        if not heading:
            return

        def change():
            try:
                hint.change(self.work, heading, archive=archive, approved=True)
            except (OSError, ValueError, ProbeError, RecursionError):
                return "Check menu hint", "Reconnect to check the saved hint before trying again."
            if archive:
                return "Hint archived", "This hint is inactive. Earlier local records remain on disk."
            return "Menu remembered", f"Saved the app path fingerprint and {heading.title()} heading. No permissions saved."

        self.dispatch(change, lambda result: self.message(*result))

    def save_hint(self):
        hint = self.review_hint
        if hint is None or self.busy:
            return
        self.dispatch(lambda: self.session.remember_hint(hint),
                      lambda _: self.message("Hint remembered", "This phrase will reuse the meaning until you disconnect."))

    def forget_hints(self):
        self.verified_tools = None
        self.work.last_menu = None
        self.work.menu_meanings.clear()
        self.work.clear_tab_hints()
        self.work.page_meanings.clear()
        self.work.windows_meanings.clear()
        self.work.view_meanings.clear()
        self.work.switch_meanings.clear()
        self.work.guide_meanings.clear()
        if self.work.tool_context:
            self.work.tool_context = replace(self.work.tool_context, choices=())
        self.dispatch(self.session.forget_hints,
                      lambda _: self.message("Hints cleared", "All remembered phrases for this connection were removed."))

    def preview(self):
        if self.busy:
            return
        from .text_shortcuts import TASK
        if TASK.match(self.text.get().strip()):
            return self.open_shortcuts(self.text.get().strip())
        if self.ask_mode.get():
            self.preview_request()
            return
        if (self.session.backend is None or self.session.finding != self.find_mode.get()
                or self.session.settings != self.view_mode.get()
                or self.session.linux_actions != self.move_mode.get()):
            self.reset()
            return
        if self.pid_text.get().strip() != (str(self.session.pid) if self.session.pid else ""):
            self.reset()
            self.message("Connect first", "The PID has changed. Connect to verify the new window.")
            return
        text, ai = self.text.get().strip(), self.ai.get()
        if not text:
            self.reset()
            return
        self.message("Checking request…", "Waiting for a verified preview. No selection has been sent.")
        labels = tuple(tab.winfo_id() for tab in self.labels) if os.name == "nt" and self.session.pid is None else ()
        self.stop.clear()
        self.dispatch(lambda: self.session.preview(text, ai, labels, cancelled=self.stop, progress=self.tour_progress),
                      self.review, cancellable=True)

    def tour_progress(self, index, total):
        self.tour_updates.put((index, total))

    def preview_request(self):
        text, ai = self.text.get().strip(), self.ai.get()
        if self.navigation_action() in ("Check setting", "Review setting"):
            return self.preview_display()
        if os.name == "nt" and not ai and (clauses := chrome_intent.question(text, "chrome.exe")):
            if (self.work.pid is None and not self.target_image and not self.pid_text.get().strip()
                    or self.target_image == "chrome.exe" and self.work.pid and self.pid_text.get().strip() == str(self.work.pid)):
                self.detail.configure(height=0)
                return self.message("Chrome settings", chrome_intent.offline_hint(clauses))
        if _follow_tool(self, text) and not self.named_app() and not tree_request(text, self.target_image):
            if check := chrome_status.followup(text):
                return self.message("Check Chrome settings", f'Try "{check} in Chrome". Follow up within two minutes.')
            if check := permission_followup(text):
                return self.message("Check Chrome permissions", f'Try "{check} in Chrome". Follow up within two minutes.')
            if text.lower() == PREVIOUS_VIEW.lower():
                return self.message("No previous view", "Open two different tools in the same window. Follow up within two minutes.")
            if not ai and next_goals(self.work.tool_context, text, ai=True):
                return self.message("Describe a view", "Enable local AI for unfamiliar phrases or use Now open with the tool name.")
            return self.message("Name the app", "Try Open Search in VS Code. Follow-ups last two minutes.")
        if workspace_plan.follow_metric(text) and not self.app_steps():
            return self.missing_tab_scope()
        if workspace_plan.repeat_request(text) and not self.app_steps():
            return self.message("No enabled plan", "Run a workspace plan, review the result and enable it for this session.")
        if routine_request(text):
            return self.request_routine(automatic=False)
        if rule_request(text) or new_game(text):
            return self.preview_rules()
        if _tree_window(self) and menu_path.edit_request(text, self.target_image):
            return self.preview_menu_edit()
        if _tree_window(self) and menu_path.request(text, self.target_image):
            return self.preview_menu_path()
        if tree_request(text, self.target_image):
            return self.preview_tree()
        if _code_task(self):
            return self.preview_code()
        if (action := self.navigation_action()) == "Read status":
            return self.open_destination(preview=True)
        if action == "Run choice":
            return app_choice.preview(self)
        if action in ("Switch app", "Switch and open"):
            return app_switch.preview(self)
        if action == "Run check":
            return self.preview_check()
        if action == "Open Settings":
            return self.preview_settings()
        if action in EXPLORER_ACTIONS:
            return self.preview_explorer()
        if action in IMAGE_ACTIONS:
            return sudoku_image.preview(self, action)
        if action == "Preview copy":
            return self.open_destination()
        if action in TAB_ACTIONS:
            return self.preview_explore()
        if action in PUZZLE_ACTIONS:
            return self.open_destination(preview=True)
        if action in WEB_ACTIONS:
            return self.preview_visit()
        if action in ("Switch tab", "Restore tab", "Locate text", "Find in tab"):
            return self.preview_tab_switch()
        if action in SEQUENCE_ACTIONS:
            return self.preview_sequence()
        if app := self.named_app():
            from .launch import CATALOG, request as start_request
            from .navigation import device_preview, plan, preview_path
            if _follow_tool(self, text):
                routes = next_tool(self.work.tool_context, text)
                if routes and (check := chrome_status.followup(text)):
                    self.detail.configure(height=0)
                    return self.message("Chrome follow-up", "Use the same window only. " +
                                        chrome_status.preview(chrome_status.request(check)))
                if routes and (check := permission_followup(text)):
                    self.detail.configure(height=0)
                    return self.message("Chrome follow-up", "Use the same window only. " + device_preview(check, routes))
                path = " > ".join(preview_path(*step) for step in routes)
                if not routes:
                    from .navigation import LABELS
                    goals = next_goals(self.work.tool_context, text, ai=ai)
                    if not goals:
                        return self.message("Name the app", "The previous window selection expired.")
                    path = " then ".join(" or ".join(LABELS[key] for key, _ in goal.choices)
                                         for goal in goals)
                    if all(p.exact for p in goals):
                        path += (". Enter or voice can reuse these views without a model call"
                                 if self.automatic_action() else ". Choose Reuse views to open without a model call")
                    else:
                        path = "Possible views include " + path + ". Choose Open with AI to continue"
                self.detail.configure(height=0)
                return self.message(CATALOG[app].title + " follow-up",
                                    "Use the same window only. " + path + ". No apps will start.")
            explicit = start_request(text)
            command = explicit[1] if explicit else text
            routes = plan(command, app + ".exe") if command else ()
            if ai and not explicit and (clauses := chrome_intent.question(text, app + ".exe")):
                self.detail.configure(height=0)
                scope = "Start or switch to Chrome. " if self.allow_start.get() else "Use a running Chrome window. "
                return self.message("Chrome settings", scope + chrome_intent.preview(clauses))
            if checks := chrome_status.report(command, routes):
                self.detail.configure(height=3)
                self.message("Chrome settings", chrome_status.preview(checks))
                return
            if note := device_preview(command, routes):
                self.detail.configure(height=3)
                self.message("Chrome permission defaults", note)
                return
            steps = " → ".join(preview_path(*step) for step in routes)
            if command and not steps:
                from .goal_views import single, describe
                goals = single(command, app+".exe")
                steps = describe(goals) if goals else "Local AI can select one view"
                self.detail.configure(height=max(3, 2 + len(steps)//45))
            scope = ("Start or switch to " if explicit or self.allow_start.get() else "Use a running window of ")
            self.message(CATALOG[app].title + " · Preview", scope + CATALOG[app].title +
                         (" → " + steps if steps else "") + ". Choose Open to proceed.")
            return
        if os.name == "nt":
            from .editors import ambiguous_explorer
            if (ambiguous_explorer(text) and (self.target_image == "code.exe" or
                    re.search(r"\b(?:visual studio code|vs code|vscode)\b", text, re.I))):
                self.message("Which Explorer?", "Try “Open Explorer in VS Code” for project files "
                             "or “Open Windows Explorer” for the Windows app.")
                return
            from .chrome_appearance import plan as preference
            if preference(text, "chrome.exe"):
                if self.navigation_action() == "Change Chrome":
                    return self.preview_chrome()
                self.message("Pick a Chrome window", "Choose Pick window and switch to the Chrome profile you want to change.")
                return
            from .sudoku import request
            from .puzzle_window import request as puzzle
            if puzzle(text):
                self.message("Open a new board", "Clear the PID and choose Connect to start a new Sudoku session.")
                return
            if request(text, "chrome.exe") or request(text, "msedge.exe"):
                self.message("Name the browser", "Try “Solve Sudoku in Chrome” or choose Pick window.")
                return
        from .appearance import TASK as appearance_task, AppearanceDialog
        if match := appearance_task.fullmatch(text):
            self.reset()
            callback = self.open_colors if self.work.pid is None and not self.pid_text.get().strip() else None
            return AppearanceDialog(self.root, match[1].lower(), on_colors=callback)
        from .video import TASK as video_task
        if match := video_task.fullmatch(" ".join(text.split())):
            return self.open_video(match[1].lower())
        from .charts import TASK as chart_task
        from .tables import TASK as table_task
        match = table_task.fullmatch(" ".join(text.split()))
        if match:
            return self.open_chart(True, match["name"])
        if chart_task.fullmatch(" ".join(text.split())):
            return self.open_chart()
        from .reminders import TASK
        if TASK.match(" ".join(text.split())):
            return self.open_reminders(text)
        from .app_guide import default_note, editor_hint, question, lookup
        topic = question(text)
        if not self.work.pid or self.pid_text.get().strip() != str(self.work.pid) or not text:
            self.reset()
            if topic:
                if hint := editor_hint(topic):
                    self.message("Connect to the editor", hint)
                    return
                match = lookup(None, topic)
                if not match:
                    self.open_guide(topic)
                    return
                profile, command, keys = match
                self.message(profile.title + " · Default", default_note(profile, command, keys))
                return
            if text:
                self.message("Connect first", "Connect to the trusted app before asking.")
            return
        self.message("Checking request…", "Esc cancels. Only a preview can be prepared.")
        self.stop.clear()
        def review(result):
            self.plan = self.work.pending
            name = {"find": "Control hint", "filter": "List filter", "views": "Display", "tabs": "Tabs",
                    "workflow": "Sequence"}
            self.position.configure(text=name.get(result.kind, "Ask"))
            title = result.title
            detail = result.detail
            if result.inferred:
                detail = "Local AI suggestion\n" + detail
            if self.plan:
                detail += "\nApply within 30 seconds. Esc cancels."
            elif result.kind in ("tabs", "workflow") and result.outcome in ("sequence", "preview", "suggestion"):
                detail += "\nPreview only. Allow tab moves and reconnect to apply."
            self.detail.configure(height=0)
            self.message(title, detail)
            if result.kind == "reference" and result.outcome == "abstain" and topic and not editor_hint(topic):
                self.root.after_idle(lambda: self.open_guide(topic))
        self.dispatch(lambda: self.work.preview(text, ai, stop=self.stop, progress=self.tour_progress), review, cancellable=True)

    def review(self, result):
        if "active" in result:
            self.show_view(Strip(result["count"], result["active"]))
        state = result["result"]
        if self.session.settings:
            self.show_view(self.session.backend.current)
            self.plan = self.session.pending
            if self.plan:
                title = {"ai": "Review AI suggestion", "direct": "Review changes",
                         "replay": "Review replay", "undo": "Review restoration"}[self.plan.source]
                lines = self.plan.lines()
                self.detail.configure(height=len(lines) + 1)
                self.message(title, "\n".join([*lines, "Apply within 30 seconds. Esc cancels."]))
            elif state == "unchanged":
                self.message("Already set", "All requested display preferences match. No change needed.")
            else:
                self.message("No clear change", "Try “show line numbers” or choose a checkbox from Settings.")
            return
        if self.session.finding:
            if result.get("scoped"):
                from .finder import scoped_note
                if note := scoped_note(result):
                    self.message("No clear match", note)
                    return
            if result.get("question"):
                from .control_questions import summary
                self.message(*summary(result))
                return
            if result.get("menu_path") or result.get("menu_lookup"):
                from .finder import menu_note
                self.message("Menu path" if result.get("menu_path") else "No clear menu path", menu_note(result))
                return
            if result.get("tour"):
                from .tours import summary
                self.message(*summary(result))
                return
            if state == "missing" and self.session.fallback_request is not None:
                self.review_ticket = self.session.fallback_request
                self.message("No exact match", "Review available controls or an image from a canvas. Skip sensitive windows.")
                return
            messages = {"ambiguous": ("Multiple matches", "Try a role or position, such as “circle the second Copy button”."),
                        "stale": ("Window changed", "The control changed before the hint. Preview again."),
                        "missing": ("No eligible match", "Check the label. Protected controls are excluded.")}
            if state in messages:
                self.message(*messages[state])
                return
            title = "Found " + result["kind"] if result["kind"] else "No visible match"
            if result["kind"] == "searchbox":
                title = "Found search box"
            if result.get("partial"):
                title = "Possible match · " + (result.get("suggestion") or result["kind"]).title()
            if result.get("inferred"):
                title = "AI suggestion · " + result["suggestion"].title()
                self.review_hint = self.session.to_review
            elif result.get("replayed"):
                title = "Remembered · " + result["suggestion"].title()
            note = {"hidden": "The target is offscreen or covered.", "preview": "AT-SPI preview only.",
                    "scheduled": "Hint requested. The control stays untouched."}[state]
            if result.get("shortcut"):
                note += " Shortcut reported by app · " + result["shortcut"]
            self.message(title, note)
            return
        if state == "sequence":
            self.plan = self.session.pending
            count = len(result["targets"])
            route = " → ".join(map(str, (result["active"], *result["targets"])))
            title = "Replay" if result["replayed"] else "Review"
            heading = f"{title} {count} tab moves"
            if "replay_pause_ms" in result:
                heading += f" · {result['replay_pause_ms']} ms pause"
            self.apply.configure(text=f"Apply {count} moves")
            self.detail.configure(height=4 if count > 7 else 3)
            note = ("Input or a change of focus stops remaining moves." if self.session.pid else
                    "Practice only. Esc stops the remaining moves.") if self.plan else "Preview only. Enable tab moves and reconnect on X11."
            self.message(heading, f"{route}\n{note}")
        elif state in ("guide", "hidden"):
            note = ("Visual hint only. The selection stays where it is." if state == "guide"
                    else "No overlay shown. Hints need a visible target on Windows or local X11.")
            self.message(f"Tab {result['target']} of {result['count']}", note)
        elif state in ("suggestion", "preview"):
            self.plan = self.session.pending
            target = result["target"]
            title = "Restore previous tab" if target == "undo" else f"Tab {result['active']}  →  Tab {target}"
            note = "Local AI suggestion. " if state == "suggestion" else ""
            note += "Apply to confirm, or Esc to discard." if self.plan else "Preview only. Enable tab moves and reconnect on X11."
            self.message(title, note)
        else:
            title = {"out_of_range": "Tab out of range", "unchanged": "Already selected",
                     "observed": "Selection checked", "no_undo": "No move to undo"}.get(state, "No safe match")
            self.message(title, "No changes made. Try a tab number or a direction.")

    def pick_labels(self):
        if self.busy or self.review_ticket is None:
            return
        ticket = self.review_ticket
        self.message("Reading labels…", "Looking for buttons, menu items, checkboxes and radio buttons.")
        self.stop.clear()
        self.dispatch(lambda: self.session.review_labels(ticket, self.stop), self.show_labels, cancellable=True)

    def show_labels(self, review):
        self.busy = True
        self.navigator.pack_forget()
        self.review_frame = frame = tk.Frame(self.navigator.master, bg=theme.BASE)
        frame.pack(fill="x")
        self.label(frame, f"Find “{review.name}”", 14, bold=True, wraplength=420, justify="left").pack(fill="x")
        self.label(frame, "Review every label. Discard if any are sensitive.", 10, theme.MUTED).pack(fill="x", pady=(3, 10))
        box = tk.Frame(frame, bg=theme.SURFACE)
        box.pack(fill="x")
        names = tk.Text(box, width=42, height=min(14, len(review.labels) + 2), font=(FONT, 11),
                        wrap="word", padx=10, pady=8, bg=theme.SURFACE, fg=theme.TEXT, bd=0, exportselection=False)
        scroll = tk.Scrollbar(box, command=names.yview)
        scroll.pack(side="right", fill="y")
        names.configure(yscrollcommand=scroll.set)
        names.pack(side="left", fill="both", expand=True)
        names.tag_configure("role", foreground=theme.ACCENT, font=(FONT, 10, "bold"))
        for option in review.labels:
            names.insert("end", option.kind.title() + "    ", "role")
            names.insert("end", option.text + "\n")
        names.configure(state="disabled")
        self.label(frame, "Local Ollama will see this request and the entire list.\nHints only. This review closes in 30 seconds.",
                   10, theme.MUTED, justify="left").pack(fill="x", pady=10)
        count = len(review.labels)
        self.approval_row(frame, f"Use {count} label" + ("s" if count > 1 else ""))

    def pick_crop(self, remaining=3):
        if self.review_ticket is None or self.closing:
            return
        if remaining:
            self.busy = True
            self.controls()
            self.message(f"App crop in {remaining}…", "Hover over the canvas in the connected app. Esc cancels while this panel has focus.")
            self.countdown = self.root.after(1000, lambda: self.pick_crop(remaining - 1))
            return
        self.countdown = None
        self.busy = False
        ticket = self.review_ticket
        self.stop.clear()
        self.message("Preparing preview…", "Waiting for the app to render its own content.")
        self.dispatch(lambda: self.session.capture_crop(ticket, self.stop), self.show_crop, cancellable=True)

    def show_crop(self, review):
        try:
            photo = tk.PhotoImage(data=review.crop.png)
        except tk.TclError:
            self.executor.submit(self.session.discard)
            raise ProbeError("crop_blocked") from None
        self.busy = True
        self.navigator.pack_forget()
        self.review_frame = frame = tk.Frame(self.navigator.master, bg=theme.BASE)
        frame.pack(fill="x")
        self.label(frame, f"Find “{review.request.name}”", 14, bold=True, wraplength=440,
                   justify="left").pack(fill="x")
        self.label(frame, "Skip sensitive content. This preview closes in 30 seconds.",
                   10, theme.MUTED).pack(fill="x", pady=(2, 8))
        # Keep the full image visible on short displays without cropping it again.
        if photo.height() + 340 > self.root.winfo_screenheight():
            photo = photo.subsample(2)
        picture = tk.Label(frame, image=photo, bg=theme.SURFACE, bd=1, relief="solid")
        picture.image = photo
        picture.pack(pady=(0, 10))
        self.label(frame, "Check with Windows OCR. Open Computer Use will recheck the area\nbefore drawing a hint. No clicks.",
                   10, theme.MUTED, justify="left").pack(fill="x")
        self.vision_opt_in = tk.BooleanVar(value=False)
        tk.Checkbutton(frame, variable=self.vision_opt_in, bg=theme.BASE, activebackground=theme.BASE, fg=theme.TEXT,
                       selectcolor=theme.BASE, highlightbackground=theme.BASE, **self.indicators,
                       text="If OCR misses, send crop and label to local Ollama\nor reuse the same grid reading for 30 seconds", justify="left",
                       font=(FONT, 10, "bold"), anchor="w").pack(fill="x", pady=10)
        self.approval_row(frame, "Check label")

    def approval_row(self, frame, action):
        row = tk.Frame(frame, bg=theme.BASE)
        row.pack(fill="x")
        for approve, label in ((False, "Discard"), (True, action)):
            button = tk.Button(row, text=label, command=lambda yes=approve: self.finish_review(yes),
                               bg=theme.PRIMARY if approve else theme.SURFACE, fg=theme.ON_PRIMARY if approve else theme.TEXT,
                               relief="flat", padx=14, pady=9, font=(FONT, 10, "bold"))
            button.pack(side="right" if approve else "left")
            if not approve:
                button.focus_set()
        self.review_timer = self.root.after(30000, lambda: self.finish_review(False))

    def finish_review(self, approve):
        if self.review_frame is None:
            return
        self.root.after_cancel(self.review_timer)
        self.review_frame.destroy()
        self.review_frame = self.review_timer = None
        self.navigator.pack(fill="x")
        self.busy = False
        if not approve:
            self.executor.submit(self.session.discard)
            self.reset()
            return
        review = self.session.active_review
        self.stop.clear()
        self.message("Checking locally…", "Esc discards the result. A cold model may take several seconds.")
        if isinstance(review, LabelReview):
            def show_match(result):
                state = result["result"]
                if state == "abstain":
                    self.message("No clear match", "Try naming one of the visible controls.")
                elif state == "stale":
                    self.message("Controls changed", "The label or its position changed. Preview again.")
                else:
                    note = "Hint requested" if state == "scheduled" else "Offscreen or covered"
                    self.message("Suggested control", f"{result['label']}  ·  {note}. No click sent.")
            self.dispatch(lambda: self.session.analyze_labels(review, approved=True, cancelled=self.stop),
                          show_match, cancellable=True)
            return
        ai = self.vision_opt_in.get()
        def complete(result):
            state = result["result"]
            title = {"ocr": "Windows OCR", "vision": "Local vision",
                     "reused": "Reused local vision reading"}[result["source"]]
            self.message(title, {
                "scheduled": "Estimated position marked. Verify the label before using it.",
                "hidden": "The spot is covered, offscreen or too near the edge.",
                "stale": ERRORS["crop_stale"],
                "ambiguous": "Several labels matched. No hint drawn.",
                "missing": "No matching label detected. Try a clearer region.",
                "unavailable": "Windows OCR is unavailable. No hint drawn.",
                "abstain": "No unique visual match. No hint drawn.",
            }[state])
        self.dispatch(lambda: self.session.analyze_crop(review, approved=True, ai=ai, cancelled=self.stop),
                      complete, cancellable=True)

    def confirm(self):
        if self.busy or not self.plan:
            return
        plan = self.plan
        ask = self.ask_mode.get()
        if ask and (self.pid_text.get().strip() != str(self.work.pid) or plan is not self.work.pending):
            self.reset()
            return
        linux = self.work.linux_actions if ask else self.session.linux_actions
        try:
            if linux:
                from .linux_input import X11Boundary
                boundary = X11Boundary(panel=self.root.winfo_id())
            else:
                boundary = input_boundary() if ask or self.session.pid is not None else None
        except ProbeError as error:
            self.reset()
            self.message("Move blocked", ERRORS.get(str(error), ERRORS["tabs_input_unavailable"]))
            return
        def complete(view):
            if ask:
                self.message(*self.work.report())
                return
            self.show_view(view)
            if self.session.settings:
                self.detail.configure(height=2)
                self.message(f"Verified · {self.session.completed} changed",
                             "Review undo to restore previous values." if self.session.can_undo
                             else "Restored previous values. Replay requires another review.")
                return
            if self.session.completed > 1:
                self.message(f"Verified {self.session.completed} moves", f"Tab {view.active} selected. Replay requires the original starting tab.")
            else:
                self.message("Selection verified", f"Tab {view.active} is now selected.")
        self.stop.clear()
        self.applying = True
        self.progress = SimpleQueue()
        def progress(view, index, total):
            self.progress.put((view, index, total))
        if ask:
            self.message("Verifying changes…", "Move the mouse or press Esc to stop queued actions.")
        elif self.session.settings:
            self.message("Verifying changes…", "Checking each setting. Move the mouse or press Esc to stop.")
        else:
            self.message("Verifying selection…", "Checking the original tab strip and the resulting selection.")
        def apply():
            try:
                if ask:
                    return self.work.confirm(plan, boundary, stop=self.stop,
                                             progress=lambda i, n: progress(None, i, n))
                return self.session.confirm(plan, boundary, stop=self.stop, progress=progress)
            finally:
                if linux:
                    boundary.close()
        self.dispatch(apply, complete)

    def connect(self):
        value = self.pid.get().strip()
        if not value and os.name == "nt" and self.ask_mode.get():
            self.attach(None)
            return
        if not value.isascii() or not value.isdigit() or len(value) > 10 or not 0 < int(value) < 2**31:
            self.reset()
            self.message("Enter a valid PID", "Use a process ID from your system task manager.")
            return
        self.attach(int(value))

    def attach(self, pid, handle=0):
        # When several windows matched, keep the request for a manual Open.
        # Selecting a window by itself never executes the saved text.
        requested = self.named_app() if pid and handle else None
        if pid and handle and self.ask_mode.get():
            from .chrome_appearance import plan as request
            from .code_appearance import request as code_request
            from .puzzle_window import request as puzzle
            from .tab_titles import request as by_title
            if (task := puzzle(self.text.get())) and not (task.grid or task.fresh) and task.task != "undo":
                requested = task.app
            if (tab := by_title(self.text.get())) and tab[1]:
                requested = tab[0]
            if request(self.text.get().strip(), "chrome.exe"):
                requested = "chrome"
            if code_request(self.text.get(), "code.exe"):
                requested = "code"
        draft = self.text.get() if requested else ""
        self.auto_open.set(False)
        self.allow_start.set(False)
        self.auto_sudoku.set(False)
        self.auto_toggle.pack_forget()
        self.launch_toggle.pack_forget()
        self.auto_sites.set(False)
        self.site_toggle.pack_forget()
        self.sudoku_toggle.pack_forget()
        self.target_image = None
        find = self.find_mode.get()
        settings = self.view_mode.get()
        moves = self.move_mode.get()
        ask = self.ask_mode.get()
        self.pid.delete(0, "end")
        if pid:
            self.pid.insert(0, str(pid))
        self.text.set("")
        self.message("Checking window…", "Looking for display checkboxes." if settings else
                     "Checking the selected process." if ask else
                     "Connecting for read-only guidance." if find else "Reading tab metadata only.")
        def complete(view):
            if ask:
                if view in ("chrome.exe", "msedge.exe") or view in EDITOR_IMAGES:
                    self.target_image = view
                    if requested and view == requested + ".exe":
                        self.text.set(draft)
                    category = "editor" if view in EDITOR_IMAGES else "browser"
                    self.auto_toggle.configure(text="Open player tools on Enter or voice" if view == "vlc.exe"
                                               else "Open editor tools or tree pages on Enter or voice" if _tree_window(self)
                                               else "Open editor tools on Enter or voice" if category == "editor"
                                               else "Open browser tools or switch tabs by title on Enter or voice")
                    self.auto_toggle.pack(anchor="w", before=self.note)
                    if category == "browser":
                        self.site_toggle.pack(anchor="w", before=self.note)
                        self.sudoku_toggle.pack(anchor="w", before=self.note)
                elif view and self.work.writable is True and pid and handle:
                    from .tab_explore import eligible
                    if eligible(view):
                        self.target_image = view
                self.strip.pack_forget()
                self.target.configure(text=f"Process {pid}" if pid else "Open apps" if os.name == "nt" else "No target")
                self.position.configure(text="Ask")
            elif (settings or moves) and pid is None:
                self.strip.pack_forget()
                self.target.configure(text="No target")
                self.position.configure(text="View settings" if settings else "Tab navigation")
            elif find:
                self.strip.pack_forget()
                self.target.configure(text=f"Process {pid}" if pid else "No target")
                self.position.configure(text="Control finder")
            else:
                self.show_view(view)
            self.reset()
        def connect():
            if ask:
                self.work.connect(pid, handle, writable=os.name == "nt" or moves)
                if pid and handle and os.name == "nt":
                    self.work.load_menu_hints(self.menu_data)
                    return (self.work.check.image_name() or "").lower()
                return None
            if self.work.pid:
                self.work.close()
            return self.session.attach(pid, handle, find=find, settings=settings,
                                       writable=True if settings or moves else None)
        self.dispatch(connect, complete)

    def pick_window(self, remaining=3):
        self.auto_sites.set(False)
        self.auto_open.set(False)
        self.allow_start.set(False)
        self.auto_sudoku.set(False)
        self.plan = None
        self.busy = True
        self.controls()
        if remaining:
            self.message(f"Pick in {remaining}…", "Switch to the app you want to use. Esc cancels while this panel has focus.")
            self.countdown = self.root.after(1000, lambda: self.pick_window(remaining - 1))
            return
        self.countdown = None
        self.busy = False
        self.controls()
        try:
            self.attach(*foreground())
        except ProbeError:
            self.message("No window picked", "Switch to another app during the countdown.")

    def close(self):
        self.closing = True
        if getattr(self, "voice_shortcut", None) is not None:
            self.stop_voice_shortcut()
        self.inventory_stop.stop()
        self.stop.set()
        self.cancel_preparation()
        self.root.after_cancel(self.idle_check)
        if self.documents:
            self.documents.close()
            return
        if self.video:
            self.video.close()
            return
        if self.charts:
            self.charts.close()
            return
        if self.photos:
            self.photos.close()
            return
        if self.countdown is not None or self.review_frame is not None or self.voice_open:
            self.cancel()
        if self.busy:
            self.message("Finishing safely…", "Waiting for the current operation before releasing resources.")
            return
        self.executor.shutdown(wait=True)
        if self.work.pid:
            self.work.close()
        self.root.destroy()


def launch(config, run):
    session = Session(config, run)
    try:
        if os.name == "nt":
            import ctypes
            ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID("OpenComputerUse.Desktop")
        root = tk.Tk()
        panel = Panel(root, session, start_in_ask=os.name == "nt")
        if os.name == "nt":
            from .desktop_bar import DesktopBar
            panel.desktop_bar = DesktopBar(panel)
        root.after_idle(panel.start_inventory)
        root.mainloop()
    finally:
        session.close()
