"""One visible Windows command or voice turn from a session shortcut.

Typing and listening are mutually exclusive. Audio still needs the ordinary
one-use grant for a foreground window owned by this process.
"""

from contextlib import closing
from queue import SimpleQueue
import time
import tkinter as tk

from . import here_commands, theme, voice_target
from .interruption import input_boundary
from .ollama import ProbeError
from .voice_popup import VoicePopup
from .voice_shortcut import VoiceShortcut, bring_forward, ready_for_voice


_PUZZLE_LABELS = {
    "opening": "Solve opening · site sees entry · no undo",
    "solve": "Solve Sudoku · fill empty cells",
    "step": "Next Sudoku move · fill one cell",
    "hint": "Sudoku hint · show the next move",
    "check": "Check Sudoku · leave entries unchanged",
    "resume": "Resume Sudoku · fill remaining cells",
    "undo": "Undo Sudoku · restore previous entries",
}
_VOICE_PUZZLES = {
    "Solve Sudoku": ("solve", "Fill empty cells"),
    "Solve this Sudoku": ("solve", "Fill empty cells"),
    "Next Sudoku move": ("step", "Fill one empty cell"),
    "Sudoku hint": ("hint", "Explain one move"),
    "Check my Sudoku": ("check", "Check for mistakes"),
}


def voice_puzzle(app, text):
    """Accept only explicit scope in a constrained voice transcription."""
    name = {"chrome": "Chrome", "msedge": "Edge"}.get(app)
    if name:
        for suffix in (" here", " in " + name):
            if text.endswith(suffix):
                return _VOICE_PUZZLES.get(text.removesuffix(suffix))


def _puzzle_task(app, query):
    from .sudoku import request
    if (app not in ("chrome", "msedge") or type(query) is not str or len(query) > 100
            or not query.isascii() or not query.isprintable()):
        return None
    words = " ".join(query.lower().split()).rstrip(".!?")
    for suffix in (" here", " in this window"):
        if words.endswith(suffix):
            words = words.removesuffix(suffix)
            if " in " in words:
                return None
            break
    if words in ("solve the password game", "solve password game"):
        return "opening"
    task = request(words, app + ".exe")
    return task if task in _PUZZLE_LABELS else None


class QuickVoice:
    voice_shortcut = shortcut_popup = shortcut_timer = shortcut_release = None
    shortcut_target = shortcut_deadline = None
    shortcut_kind = "voice"
    verified_tools = None
    tool_preparation = None
    _passage_deadline = None

    def shortcut_scope(self):
        return (not self.closing and self.ask_mode.get() and not self.find_mode.get()
                and not self.view_mode.get() and self.routine_scope())

    def offer_shortcut(self):
        if self.shortcut_scope():
            active = self.voice_shortcut is not None
            label = "Turn off Ctrl+Alt+Space" if active else "Enable Ctrl+Alt+Space for this session"
            if active and self.shortcut_kind == "type":
                label = "Ctrl+Alt+Space is in use · Turn off Quick bar first"
                self.shortcut_toggle.configure(state="disabled")
            self.shortcut_toggle.configure(text=label)
            self.shortcut_row.pack(before=self.voice_back.master, fill="x", pady=(0, 10))
        else:
            self.shortcut_row.pack_forget()

    def _register_shortcut(self, kind):
        shortcut = VoiceShortcut()
        if not shortcut.start():
            shortcut.stop()
            return False
        self.shortcut_kind = kind
        self.voice_shortcut = shortcut
        self.shortcut_timer = self.root.after(40, self.poll_voice_shortcut)
        return True

    def toggle_tool_shortcut(self):
        if (self.busy or self.drawing or self.voice_open or self.shortcut_popup is not None
                or not self.shortcut_scope()):
            return
        if self.voice_shortcut is not None:
            if self.shortcut_kind == "type":
                self.stop_voice_shortcut()
                self.message("Quick bar off", "Ctrl+Alt+Space is available to other apps again.")
            else:
                self.message("Voice shortcut is on", "Turn off Ctrl+Alt+Space in Voice before enabling Quick bar.")
            return
        self.reset()
        if not self._register_shortcut("type"):
            self.message("Shortcut unavailable", "Windows couldn’t reserve Ctrl+Alt+Space. Another app may use it.")
            return
        self.tool_toggle.configure(text="Quick bar · On", bg=theme.PRIMARY, fg=theme.ON_PRIMARY)
        self.message("Quick bar on for this session", "Press Ctrl + left Alt + Space in Chrome, Edge, VS Code, "
                     "Word, Excel, PowerPoint or a KiCad editor. Type a tool and press Enter. Esc cancels.")

    def toggle_voice_shortcut(self):
        if (not self.voice_open or self.voice_focus is not None or self.shortcut_popup is not None
                or not self.shortcut_scope() or self.shortcut_kind == "type"):
            return
        enabling = self.voice_shortcut is None
        if enabling:
            if not self._register_shortcut("voice"):
                self.voice_title.configure(text="Shortcut unavailable", fg=theme.ERROR)
                self.voice_detail.configure(text="Windows couldn’t reserve Ctrl+Alt+Space. Another app may use it. "
                                                 "You can still choose Listen once.")
                return
            self.voice_button.configure(bg=theme.PRIMARY, fg=theme.ON_PRIMARY)
        else:
            self.stop_voice_shortcut()
        self.cancel()
        if enabling:
            self.message("Ctrl+Alt+Space is on", "Release the keys and wait for Listening. "
                         "Each press starts one request. To turn it off, open Voice.")
        else:
            self.message("Voice shortcut off", "Ctrl+Alt+Space is available to other apps again.")

    def stop_voice_shortcut(self):
        self.verified_tools = None
        if self.shortcut_timer is not None:
            self.root.after_cancel(self.shortcut_timer)
            self.shortcut_timer = None
        if self.voice_shortcut is not None:
            self.voice_shortcut.stop()
            self.voice_shortcut = None
            if self.shortcut_kind == "type":
                self.tool_toggle.configure(text="Quick bar", bg=theme.SELECTED, fg=theme.ACCENT)
            else:
                self.voice_button.configure(bg=theme.SELECTED, fg=theme.ACCENT)
            self.shortcut_kind = "voice"
        if self.shortcut_popup is not None:
            self.cancel()
            self.finish_shortcut()

    def poll_voice_shortcut(self):
        self.shortcut_timer = None
        shortcut = self.voice_shortcut
        if shortcut is None:
            return
        if not self.shortcut_scope() or not shortcut.active:
            self.stop_voice_shortcut()
            return
        if self.tool_preparation is not None and self.ai.get() is not True:
            self._cancel_tool_preparation()
        if self.shortcut_deadline is not None:
            if not self.here_review_current():
                self.cancel()
        elif self.shortcut_popup is not None and not self.voice_open:
            # Get the topmost prompt out of the way after navigation brings
            # up its target. No subsequent step may raise the panel over it.
            try:
                if input_boundary()[1] != self.shortcut_popup.hwnd():
                    self.finish_shortcut()
            except (OSError, ProbeError, RuntimeError, tk.TclError):
                self.finish_shortcut()
        # Consume and discard presses during work. Never queue another turn.
        hwnd = shortcut.take()
        if hwnd and not self.busy:
            self.shortcut_pressed(hwnd)
        if self.voice_shortcut is shortcut:
            self.shortcut_timer = self.root.after(40, self.poll_voice_shortcut)

    def shortcut_pressed(self, hwnd):
        if (not self.shortcut_scope() or self.busy or self.drawing or self.voice_open
                or self.shortcut_popup is not None or self.voice_shortcut is None
                or not self.voice_shortcut.active
                or self.review_frame is not None or self.countdown is not None):
            return
        try:
            if not hwnd or self.root.grab_current() is not None or input_boundary()[1] != hwnd:
                return
            self.reset()
            self.busy = self.voice_open = True
            self.controls()
            self.shortcut_toggle.configure(state="disabled")
            self.voice_wake.configure(state="disabled")
            self.voice_start.configure(state="disabled")
            if input_boundary()[1] != hwnd:
                self.cancel()
                return
            if self.shortcut_kind == "type" or not self.work.sudoku_target:
                self.shortcut_target = voice_target.capture(hwnd, tools=self.shortcut_kind == "type")
                if input_boundary()[1] != hwnd:
                    self.release_shortcut_target()
                    return self.cancel()
            if self.shortcut_kind == "type":
                if self.shortcut_target is None:
                    self.cancel()
                    self.message("Quick bar unavailable", "Try Chrome, Edge, VS Code, Word, Excel, PowerPoint "
                                 "or a KiCad PCB or Schematic Editor window. Close any dialogs first.")
                    return
                from . import tool_plans
                from .tool_popup import ToolPopup
                self.stop.clear()
                app = self.shortcut_target.app
                popup = ToolPopup(self.root, self.cancel, app,
                                  lambda command: self.choose_tool(popup, command))
                popup.max_batch = self.session.config["safety"]["max_batch"]
                if app in ("chrome", "msedge"):
                    from . import browser_shortcut
                    target = self.shortcut_target
                    turn = browser_shortcut.Turn(self.work, target)
                    popup.browser_choice = lambda query: turn.choice(
                        self.work, query, popup.max_batch, ai=self.ai.get() is True)
                    popup.browser_request = lambda query, clicked: self.choose_browser(
                        popup, turn, query, clicked)
                    board, receipt = self.work.sudoku_target, self.work.sudoku_receipt
                    popup.puzzle_choice = lambda query: self.puzzle_choice(target, board, receipt, query)
                    popup.puzzle_request = lambda query, clicked: self.choose_puzzle(
                        popup, target, board, receipt, query, clicked)
                if self.ai.get() is True:
                    popup.direct = self.auto_open.get() is True
                    popup.can_plan = lambda query: (
                        self.ai.get() is True and bool(tool_plans.purposes(app, query, popup.max_batch)))
                    popup.plan_request = lambda query: self.plan_tools(popup, query)
                    popup.recall = lambda query: tool_plans.recalled(
                        self.verified_tools, self.shortcut_target, query, popup.max_batch)
                    if getattr(self, "resume_on_insert", False) is True:
                        popup.prepare_request = lambda: self.prepare_tools(popup)
            else:
                popup = VoicePopup(self.root, self.cancel)
                if self.shortcut_target is not None:
                    popup.here_app = self.shortcut_target.app
            self.shortcut_popup = popup
            popup.show()
            if self.shortcut_popup is not popup:
                return
            focus = popup.hwnd()
            current = input_boundary()[1]
            if current != focus and (current != hwnd or not bring_forward(focus)):
                self.cancel()
                return
            self.await_shortcut_release(popup, time.monotonic() + 1.5)
        except (tk.TclError, OSError, ProbeError, ValueError, RuntimeError):
            if self.voice_open:
                self.release_shortcut_target()
                self.cancel()

    def await_shortcut_release(self, popup, deadline):
        self.shortcut_release = None
        if self.shortcut_popup is not popup:
            return
        try:
            if (not self.shortcut_scope() or self.voice_shortcut is None
                    or not self.voice_shortcut.active or not popup.visible()
                    or input_boundary()[1] != popup.hwnd() or time.monotonic() >= deadline):
                return self.cancel()
            released = ready_for_voice()
            if released is None:
                return self.cancel()
            if not released:
                self.shortcut_release = self.root.after(20, self.await_shortcut_release, popup, deadline)
                return
            if self.shortcut_kind == "type":
                self.shortcut_deadline = time.monotonic() + 60
                popup.activate()
                self.prepare_tools(popup, opening=True)
                return
            # Capture the only action boundary after the activating keys come
            # up. Never replace it with a fresh timestamp after recognition.
            origin = input_boundary()
            if origin[1] != popup.hwnd():
                return self.cancel()
            popup.stage("preparing")
            self.start_voice(shortcut_origin=origin)
        except (tk.TclError, OSError, ProbeError, ValueError, RuntimeError):
            self.cancel()

    def _cancel_tool_preparation(self):
        # Signal only this bar's synthetic load. The model worker owns cleanup.
        # A completed admission keeps its ordinary idle deadline.
        preparation, self.tool_preparation = self.tool_preparation, None
        if preparation is not None:
            preparation.cancel()

    def finish_shortcut(self, *, review=False):
        self._cancel_tool_preparation()
        self.shortcut_deadline = None
        self.release_shortcut_target()
        if self.shortcut_release is not None:
            self.root.after_cancel(self.shortcut_release)
            self.shortcut_release = None
        popup, self.shortcut_popup = self.shortcut_popup, None
        if popup is None:
            return
        try:
            # Show a draft or local result only if we still own focus. Once
            # navigation has handed off to another app, leave it in front.
            if (review and not self.closing and not self.stop.is_set()
                    and popup.visible() and input_boundary()[1] == popup.hwnd()):
                self.root.deiconify()
                self.root.lift()
                self.entry.focus_set()
        except (tk.TclError, OSError, ProbeError):
            pass
        finally:
            popup.close()

    def release_shortcut_target(self):
        target, self.shortcut_target = self.shortcut_target, None
        if target is not None:
            target.close()

    def here_review_current(self):
        popup = self.shortcut_popup
        try:
            return (self.shortcut_deadline is not None and time.monotonic() < self.shortcut_deadline
                    and self.shortcut_scope() and self.shortcut_target is not None
                    and self.voice_shortcut is not None and self.voice_shortcut.active
                    and not self.stop.is_set() and popup is not None and popup.visible()
                    and input_boundary()[1] == popup.hwnd())
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return False

    def prepare_tools(self, popup, *, opening=False):
        """Share one synthetic load on activation or after idle, only as opted in."""
        policy = self.session.config.get("ollama", {})
        if opening:
            if policy.get("prepare_on_quick_bar") is not True:
                return
        elif policy.get("prepare_after_idle") is not True or self.resume_on_insert is not True:
            return
        if (self.shortcut_popup is not popup or self.shortcut_kind != "type"
                or not self.busy or not self.voice_open or self.voice_focus is not None
                or self.ai.get() is not True or not self.here_review_current()
                or self.release_job is not None or self.session.release_at is not None
                or self.session.models.busy or self.session.models.failed.is_set()
                or self.preparing is not None or self.tool_preparation is not None):
            return
        # An incomplete phrase can look unfamiliar until the last keystroke.
        # With verified matches for this window, defer a cold load to Enter
        # rather than storing fingerprints for every prefix of private text.
        target = self.shortcut_target
        if self.verified_tools and self.verified_tools.scope == (target.app, target.pid, target.handle):
            return
        self.resume_on_insert = False
        self.start_preparation()
        self.tool_preparation = self.preparing

    def plan_tools(self, popup, query):
        """Plan in the foreground and honor the opening mode shown at selection."""
        from . import tool_plans
        if (self.shortcut_popup is not popup or self.shortcut_kind != "type"
                or not self.voice_open or not self.busy or self.voice_focus is not None):
            return
        target = self.shortcut_target
        direct = popup.direct is True
        preparation = self.tool_preparation
        verified = self.verified_tools

        def current():
            return (self.shortcut_popup is popup and self.shortcut_target is target
                    and self.shortcut_kind == "type" and self.here_review_current()
                    and self.ai.get() is True
                    and (not direct or self.auto_open.get() is True)
                    and popup.entry.get() == query)

        try:
            if not current() or not ready_for_voice() or not popup.can_plan(query):
                return self.cancel()
            origin = input_boundary()
            if origin[1] != popup.hwnd():
                return self.cancel()
        except (OSError, ProbeError, RuntimeError, tk.TclError):
            return self.cancel()

        def suggest():
            try:
                # If the loader already exited, ModelWait has no active job
                # to join. Do not silently retry a failed or cancelled load.
                if preparation is not None and (preparation.error or preparation.signal.cancelled.is_set()):
                    raise ProbeError(preparation.error or "control_cancelled")
                row = tool_plans.suggest(self.session, target, query, origin, self.stop, hint=verified)
            except ProbeError as error:
                if self.stop.is_set() or str(error) in ("named_changed", "tabs_cancelled", "tabs_input_unavailable"):
                    self.stop.set()
                    return None, ""
                if str(error) == "sequence_limit":
                    return None, "Too many steps. Try fewer tools."
                return None, "Local AI unavailable. Try a tool name."
            return row, "No clear match. Try a tool name."

        def present(result):
            try:
                if not current() or input_boundary() != origin:
                    self.finish_shortcut()
                    return
                self._cancel_tool_preparation()
                command = popup.planned(*result)
                if direct and command:
                    # Only the explicitly labelled Find and open action can
                    # dispatch on the original Enter/click. Never refresh
                    # the input clock or trust a model-authored command.
                    hint = tool_plans.candidate(target, query, command, popup.max_batch)
                    if not hint or not current() or input_boundary() != origin:
                        self.finish_shortcut()
                        return
                    self.shortcut_deadline = None
                    return self.run_here(command, origin, typed=True, hint=hint)
                # Manual review or a retry keeps the original deadline.
                self.busy = self.voice_open = True
            except (OSError, ProbeError, RuntimeError, tk.TclError):
                self.finish_shortcut()

        # During inference cancel() must signal the worker. The deadline
        # keeps the prompt focused and the lease live until dispatch ends.
        self.voice_open = self.busy = False
        self.dispatch(suggest, present, cancellable=True)

    def choose_tool(self, popup, command):
        """One deliberate selection. No raw typing, microphone or Ask draft is used."""
        from . import tool_choices, tool_plans
        if (self.shortcut_popup is not popup or self.shortcut_kind != "type"
                or self.shortcut_deadline is None):
            return
        if (not self.voice_open or not self.busy or self.voice_focus is not None
                or not self.here_review_current()):
            return self.cancel()
        try:
            origin = input_boundary()
            if (origin[1] != popup.hwnd() or not tool_choices.routes(self.shortcut_target.app, command)
                    or not ready_for_voice()):
                return self.cancel()
            hint = None
            if query := popup.approved_question():
                if self.ai.get() is not True:
                    return self.cancel()
                hint = tool_plans.candidate(self.shortcut_target, query, command,
                                            self.session.config["safety"]["max_batch"])
                if not hint:
                    return self.cancel()
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return self.cancel()
        self._cancel_tool_preparation()
        self.shortcut_deadline = None
        self.busy = self.voice_open = False
        self.run_here(command, origin, typed=True, hint=hint)

    def puzzle_choice(self, target, board, receipt, query):
        """Only offer edits for the original window and the current undo history."""
        task = _puzzle_task(target.app, query)
        if not task:
            return None
        if task == "opening":
            return (task, _PUZZLE_LABELS[task], True) if self.shortcut_target is target else ()
        from .puzzle_window import available_here
        if (self.shortcut_target is not target or self.work.sudoku_target is not board
                or self.work.sudoku_receipt is not receipt
                or not available_here(task, target, board, receipt)):
            return ()
        click = task in ("undo", "resume") or (task in ("solve", "step") and self.auto_sudoku.get() is not True)
        return task, _PUZZLE_LABELS[task], click

    def _typed_grant(self, popup, target, query, clicked, row):
        """Recheck both the displayed choice and the release at the point of handoff."""
        origin = input_boundary()
        if (not row or type(clicked) is not bool or (row[2] and not clicked)
                or self.shortcut_target is not target or not self.voice_open or not self.busy
                or self.voice_focus is not None or popup.entry.get() != query or origin[1] != popup.hwnd()
                or not self.here_review_current() or not ready_for_voice() or input_boundary() != origin):
            return None
        return origin

    def choose_browser(self, popup, turn, query, clicked):
        if (self.shortcut_popup is not popup or self.shortcut_kind != "type"
                or self.shortcut_deadline is None):
            return
        try:
            action = turn.resolve(self.work, query, ai=self.ai.get() is True)
            limit = self.session.config["safety"]["max_batch"]
            if not action or not turn.eligible(self.work, action, limit):
                return self.cancel()
            origin = self._typed_grant(popup, turn.target, query, clicked, action.row())
            if not origin:
                return self.cancel()
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return self.cancel()
        if not action.topic:
            self._cancel_tool_preparation()
        self.run_browser_here(action, origin)

    def _browser_notice(self, target, origin, notice):
        from .windows import bundled_helpers
        if notice and bundled_helpers() and not self.stop.is_set():
            try:
                if input_boundary() == (origin[0], target.handle):
                    target.verify(self.stop)
                    self.session.ink.lookup(target.pid, target.handle, origin[0], notice)
            except (ProbeError, OSError):
                pass  # Never retry the action just because its caption failed.

    def run_browser_here(self, action, origin):
        self.shortcut_deadline = None
        self.busy = self.voice_open = False
        if action.task == "measure":
            return self.run_here(action.command, origin)
        topic = action.topic
        self.message("Finding a section with local AI…" if topic else
                     "Checking tabs…" if action.task in ("switch", "undo_tab") else "Finding text…",
                     "Move the mouse or press Esc to stop.")
        target, self.shortcut_target = self.shortcut_target, None

        def run():
            with closing(target):
                result = self.work.browser_here(action.command, target, boundary=origin, stop=self.stop,
                                                ai=topic, refinement=action.refinement)
                self._browser_notice(target, origin, action.notice(result.outcome))
                return result

        self.dispatch(run, lambda result: self.message(result.title, result.detail), cancellable=True)

    def expire_browser_search(self):
        """A late cancellation may discard the result even after the worker stored a match."""
        saved = getattr(self.work.passage, "expires", None)
        if not isinstance(saved, (float, int)) or self._passage_deadline == saved:
            return
        self._passage_deadline = saved

        def expire():
            if getattr(self.work.passage, "expires", None) == saved:
                self.work.passage = None

        self.root.after(max(0, int((saved - time.monotonic()) * 1000) + 1), expire)

    def choose_puzzle(self, popup, target, board, receipt, query, clicked):
        if (self.shortcut_popup is not popup or self.shortcut_kind != "type"
                or self.shortcut_deadline is None):
            return
        try:
            row = self.puzzle_choice(target, board, receipt, query)
            origin = self._typed_grant(popup, target, query, clicked, row)
            if not origin:
                return self.cancel()
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return self.cancel()
        self._cancel_tool_preparation()
        if row[0] == "opening":
            self.shortcut_deadline = None
            self.busy = self.voice_open = False
            self.shortcut_target = None
            self.message("Playing the opening", "Move the mouse or press Esc to stop.")

            def solve():
                with closing(target):
                    result = self.work.solve_game_here(target, boundary=origin, stop=self.stop)
                    self._browser_notice(target, origin, "gamehandoff" if result.outcome == "handoff" else "gamecheck")
                    return result

            return self.dispatch(solve, lambda result: self.message(result.title, result.detail), cancellable=True)
        self.run_puzzle_here(row[0], origin)

    def review_spoken_tools(self, text, origin):
        """Offer a Quick bar sequence for a scoped, review-only voice draft."""
        from . import navigation, tool_choices
        target = self.shortcut_target
        if not target or self.shortcut_kind != "voice" or not self.shortcut_popup:
            return False
        app = target.app
        words = text.lower()
        scopes = (" here", " in this window")
        if app in ("chrome", "msedge"):
            from .browser_shortcut import reviewed_topic
            if self.ai.get() is True and (action := reviewed_topic(app, text)):
                try:
                    self.voice_browser_here(text, origin, action)
                except ValueError:
                    return False
                return True
            scopes += (" in this browser",)
        suffix = next((s for s in scopes if words.endswith(s)), None)
        if not suffix:
            return False
        # Each clause must resolve in full. No prefixes, arbitrary text,
        # model calls or unreviewed commands from free-form speech.
        query = words.removesuffix(suffix)
        command = tool_choices.resolve(app, query)
        routes = tool_choices.routes(app, command)
        if not routes:
            return False
        detail, _ = tool_choices.row_for(app, routes)

        def allowed():
            return (navigation.cost(routes) <= self.session.config["safety"]["max_batch"]
                    and tool_choices.resolve(app, query) == command
                    and tool_choices.routes(app, command) == routes)

        def execute(clock):
            self.shortcut_deadline = None
            self.busy = self.voice_open = False
            self.run_here(command, clock, typed=True)

        if not allowed():
            return False
        try:
            self._voice_review(text, origin, detail, allowed, None, execute)
        except ValueError:
            # An over-wide label must be reviewed in the full panel.
            return False
        return True

    def voice_browser_here(self, text, origin, action):
        from .browser_shortcut import Turn
        turn = Turn(self.work, self.shortcut_target)

        def allowed():
            return ((not action.topic or self.ai.get() is True)
                    and turn.eligible(self.work, action, self.session.config["safety"]["max_batch"]))

        return self._voice_review(text, origin, action.detail(turn.target.app), allowed,
                                  None if action.topic else self.auto_open,
                                  lambda clock: self.run_browser_here(action, clock),
                                  browser=action.task)

    def voice_puzzle_here(self, text, origin):
        task, detail = voice_puzzle(self.shortcut_target.app, text)
        return self._voice_review(text, origin, detail,
                                  lambda: self.work.sudoku_target is None and self.work.sudoku_receipt is None,
                                  self.auto_sudoku, lambda clock: self.run_puzzle_here(task, clock), puzzle=task)

    def _voice_review(self, text, origin, detail, allowed, automatic, execute, **scope):
        """Keep the voice grant on the original window until handoff or a reviewed click."""
        popup, target = self.shortcut_popup, self.shortcut_target

        def current():
            return (self.shortcut_popup is popup and self.shortcut_target is target
                    and self.shortcut_kind == "voice" and self.voice_focus is None
                    and self.voice_shortcut is not None and self.voice_shortcut.active
                    and self.shortcut_scope() and not self.stop.is_set() and popup.visible()
                    and self.text.get() == text and allowed())

        def approve():
            if self.shortcut_popup is not popup or self.shortcut_deadline is None:
                return
            try:
                click = input_boundary()
                if (not self.busy or not self.voice_open or not current() or not self.here_review_current()
                        or click[1] != popup.hwnd() or not ready_for_voice() or input_boundary() != click):
                    return self.cancel()
                popup.stage("working")
                execute(click)
            except (OSError, ProbeError, tk.TclError, RuntimeError):
                self.cancel()

        if (not current() or self.busy or self.voice_open or input_boundary() != origin
                or origin[1] != popup.hwnd() or not ready_for_voice()):
            return self.message("Voice stopped", "Try the shortcut again in the original window.")
        if automatic is not None and automatic.get() is True:
            return execute(origin)
        popup.review(detail, approve, **scope)
        self.shortcut_deadline = time.monotonic() + 30
        self.busy = self.voice_open = True
        self.message("Waiting for approval", detail + ". Confirm in the prompt or press Esc.")

    def run_puzzle_here(self, task, origin):
        self.shortcut_deadline = None
        self.busy = self.voice_open = False
        self.message("Working on Sudoku…", "Move the mouse or press Esc to stop.")
        self.applying = True
        self.progress = SimpleQueue()
        self.work.completed = 0
        target, self.shortcut_target = self.shortcut_target, None

        def report(index, total):
            self.work.completed = index
            self.progress.put((None, index, total))

        def run():
            with closing(target):
                return self.work.sudoku_here(task, target, boundary=origin, stop=self.stop, progress=report)

        # A stop can still return a verified prefix. Preserve its undo receipt.
        self.dispatch(run, lambda result: self.message(result.title, result.detail))

    def open_here(self, text, origin):
        """Resolve 'here' only during the shortcut turn that captured it."""
        from .navigation import LABELS, cost
        popup, target = self.shortcut_popup, self.shortcut_target
        routes = here_commands.for_window(target.app, text) if target is not None else ()
        if (not routes or not origin or not self.shortcut_scope() or not popup or not popup.visible()
                or not self.voice_shortcut or not self.voice_shortcut.active or self.stop.is_set()
                or input_boundary() != origin or origin[1] != popup.hwnd()):
            self.message("Window unavailable", "Press the shortcut again in a supported window.")
            return
        if cost(routes) > self.session.config["safety"]["max_batch"]:
            self.message("Batch limit", "Try one tool at a time.")
            return
        if self.auto_open.get() is True:
            return self.run_here(text, origin)
        # The prompt remains in front for an explicit click. No microphone
        # is open and neither a new utterance nor a timer can approve a move.
        detail = " → ".join(LABELS[key] + (" menu" if key.startswith("menu") else "") for _, key in routes)
        if metric := here_commands.measurement(target.app, text):
            detail = "Task Manager · " + here_commands.MEASURE_LABELS[metric]
        popup.review(detail, lambda: self.confirm_here(popup, text))
        self.shortcut_deadline = time.monotonic() + 30
        self.busy = self.voice_open = True
        self.message("Waiting for approval", detail + ". Choose Open in the prompt or press Esc.")

    def confirm_here(self, popup, text):
        if self.shortcut_popup is not popup or self.shortcut_deadline is None:
            return
        if not self.here_review_current() or self.text.get() != text:
            return self.cancel()
        try:
            origin = input_boundary()
            if origin[1] != popup.hwnd():
                return self.cancel()
        except (OSError, ProbeError, tk.TclError, RuntimeError):
            return self.cancel()
        self.shortcut_deadline = None
        self.busy = self.voice_open = False
        self.run_here(text, origin)

    def run_here(self, text, origin, *, typed=False, hint=None):
        from . import tool_plans
        if hint:
            self.verified_tools = tool_plans.consume(self.verified_tools, hint)
        self.shortcut_popup.stage("working")
        self.message("Opening in the same window", "Move the mouse or press Esc to stop.")
        # The popup retires on focus handoff. Give sole ownership of the
        # process handle to the worker until the destination is verified.
        target, self.shortcut_target = self.shortcut_target, None

        def navigate():
            with closing(target):
                return self.work.navigate_here(text, target, boundary=origin, stop=self.stop, typed=typed)

        def finished(result):
            if (hint and result.outcome in ("opened", "present") and not self.stop.is_set()
                    and self.ai.get() is True and self.shortcut_kind == "type"
                    and self.voice_shortcut is not None and self.voice_shortcut.active):
                self.verified_tools = tool_plans.remember(self.verified_tools, hint)
            self.message(result.title, result.detail)

        self.dispatch(navigate, finished, cancellable=True)
