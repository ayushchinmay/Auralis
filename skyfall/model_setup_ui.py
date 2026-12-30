"""Windows model setup. Only the Tk thread reads widgets or delivers results."""
from copy import deepcopy
import os
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk

from . import theme
from .config import ROLES, validate_config
from .model_setup import Report, SIZES, check_role
from .ollama import ModelStop
from .preferences import FONT, card, label, prefer_tag


_HINTS = {
    "reflex_router": "Check quick decisions on the GPU using a short sample. Each model is released before the next.",
    "roi_grounder": "Check vision on the GPU with a generated image. Your screen stays private.",
    "planner_critic": "Check planning on the CPU. Large models can take several minutes. No automatic downloads.",
}
_REASONS = {
    "probe_busy": "AI is busy. Close Settings, release AI or wait for it to finish, then retry.",
    "daemon_busy": "Ollama is in use. Wait for the other model to unload.",
    "vram_unavailable": "Cannot read free GPU memory. Check your NVIDIA driver.",
    "ram_unavailable": "Cannot read free system memory.",
    "vram_budget": "Insufficient GPU memory. Try a smaller model.",
    "ram_budget": "Insufficient system memory.",
    "spill": "Only part of the model fit on the GPU.",
    "eviction_failed": "Release unconfirmed. Check Ollama before trying again.",
    "context_unverified": "Ollama did not confirm the context size.",
    "unexpected_residency": "Loaded models changed. Check Ollama before retrying.",
    "model_changed": "Model changed during the check.",
    "remote_disabled": "Cloud models are disabled.",
    "missing_vision": "Image input unsupported.",
    "missing_completion": "Text generation unsupported.",
    "latency_budget": "Too slow for routing.",
    "planner_used_gpu": "Planning requires CPU only.",
    "schema_failed": "Invalid structured response.",
    "disk_budget": "Free more space on the model drive before downloading.",
    "disk_unknown": "Could not verify local model storage.",
    "setup_changed": "Available models changed. Test again before downloading.",
    "pull_failed": "Download incomplete. Check Ollama and your internet connection.",
    "control_cancelled": "Stopped. Ollama may keep downloaded files.",
    "unavailable": "Cannot reach local Ollama. Check Connection or install Ollama.",
    "log_error": "Could not save diagnostics. Check available space and folder permissions.",
}


def _result(row):
    tag = row["candidate"]
    if row["status"] != "ok":
        return tag + "   ·   " + _REASONS.get(row["status"], "Check failed.")
    parts = [tag]
    if row.get("load_ms") is not None:
        parts.append(f"load {row['load_ms']/1000:.2f} s")
    parts.append(f"warm {row['probe_ms']:.0f} ms")
    if row.get("resident_bytes"):
        device = "RAM" if row["role"] == "planner_critic" else "GPU"
        parts.append(f"{row['resident_bytes']/2**30:.2f} GiB {device}")
    return "   ·   ".join(parts)


def _button(parent, text, command, primary=False):
    fg = theme.ON_PRIMARY if primary else theme.TEXT
    return tk.Button(parent, text=text, command=command, font=(FONT, 9, "bold"),
                     bg=theme.PRIMARY if primary else theme.LINE, fg=fg, relief="flat",
                     activebackground=theme.ACCENT if primary else theme.HOVER, activeforeground=fg,
                     disabledforeground=theme.DIM, bd=0, padx=12, pady=7, cursor="hand2")


class SetupCard:
    def __init__(self, dialog, page):
        self.dialog = dialog
        self.win = dialog.win
        self.stop = None
        self.role = ROLES[0]
        self.roles = {}
        self.stale = False
        box = card(page, theme.SURFACE, theme.LINE)
        head = tk.Frame(box, bg=theme.SURFACE)
        head.pack(fill="x")
        label(head, "Local AI setup", 11, theme.TEXT, True).pack(side="left")
        label(head, "ONE MODEL AT A TIME", 8, theme.ACCENT, True).pack(side="right")
        tabs = tk.Frame(box, bg=theme.FIELD, padx=3, pady=3)
        tabs.pack(fill="x", pady=12)
        for role, name in zip(ROLES, ("Routing", "Vision", "Planning"), strict=True):
            btn = self.roles[role] = _button(tabs, name, lambda key=role: self.select(key))
            btn.pack(side="left", expand=True, fill="x")
        self.status = tk.StringVar(master=self.win)
        self.message = label(box, "", 10, theme.MUTED, textvariable=self.status,
                             wraplength=int(420*dialog.scale))
        self.message.pack(anchor="w", fill="x")
        self.rows = tk.Frame(box, bg=theme.SURFACE)
        self.rows.pack(fill="x")
        bar = tk.Frame(box, bg=theme.SURFACE)
        bar.pack(fill="x", pady=(12, 0))
        self.test = _button(bar, "Test installed", self.start, True)
        self.test.pack(side="left")
        self.action = _button(bar, "", None)
        self.activate = _button(box, "Enable local AI in Ask", self.enable, True)
        self.on_enable = None
        self.select(self.role)
        self.win.bind("<Destroy>", self.destroy, add="+")

    @property
    def busy(self):
        return self.stop is not None

    def links(self, parent):
        bar = tk.Frame(parent, bg=theme.SURFACE)
        bar.pack(fill="x", pady=(10, 0))
        _button(bar, "Get Ollama ↗", self.ollama).pack(side="left")
        _button(bar, "Set up models", lambda: self.dialog.select("Models"), True).pack(side="left", padx=8)

    def ollama(self):
        try:
            os.startfile("https://ollama.com/download/windows")
        except OSError:
            self.dialog.status.configure(text="Visit ollama.com/download/windows", fg=theme.ERROR)

    def bind_fields(self):
        self.fields = {key: field for key, field in self.dialog.fields.items()
                       if key[1] in ("url", "windows_private_diagnostics", "candidates", "num_ctx", "keep_alive")}
        for field in self.fields.values():
            field.trace_add("write", self.changed)

    def draft(self):
        config = deepcopy(self.dialog.config)
        for (section, key), field in self.fields.items():
            group = config["roles"][section] if section in ROLES else config[section]
            value = field.get()
            if key == "candidates":
                value = [s.strip() for s in value.split(",")]
            if key == "num_ctx":
                value = int(value)
            group[key] = value
        return validate_config(config)

    def changed(self, *_):
        if self.busy:
            self.stale = True
            self.cancel()
        else:
            self.clear()
            self.say("Settings changed. Test again to check these choices.")

    def select(self, role):
        if self.busy:
            return
        self.role = role
        for key, button in self.roles.items():
            button.configure(bg=theme.SELECTED if key == role else theme.FIELD,
                             fg=theme.ACCENT if key == role else theme.MUTED)
        self.clear()
        self.say(_HINTS[role])

    def say(self, message, color=theme.MUTED):
        self.status.set(message)
        self.message.configure(fg=color)

    def clear(self):
        self.activate.pack_forget()
        self.action.pack_forget()
        self.action.configure(command="", text="")
        for widget in self.rows.winfo_children():
            widget.destroy()

    def offer_activation(self, callback):
        self.on_enable = callback
        def edited(*_):
            # An edited draft may differ from the running session. Keep
            # Settings open so the user can save and restart normally.
            self.on_enable = None
            self.activate.pack_forget()
        for field in self.dialog.fields.values():
            field.trace_add("write", edited)

    def enable(self):
        if (self.busy or not self.on_enable or self.role != "reflex_router"
                or not self.activate.winfo_ismapped()):
            return
        callback = self.on_enable
        self.on_enable = None
        self.dialog.dismiss()
        callback()

    def offer(self, caption, callback):
        self.action.configure(text=caption, command=callback)
        self.action.pack(side="left", padx=(8, 0))

    def destroy(self, event):
        if event.widget is self.win and self.busy:
            self.stop.stop()

    def cancel(self):
        if self.busy:
            self.stop.stop()
            self.test.configure(state="disabled", text="Stopping…")
            self.say("Stopping. An active load must finish before release.")

    def start(self, download=None):
        if self.busy:
            self.cancel()
            return
        self.clear()
        if self.dialog.path and str(self.dialog.save_button["state"]) == "disabled":
            self.say("Wait for speech setup to finish first.")
            return
        try:
            config = self.draft()
        except (ValueError, TypeError, KeyError, tk.TclError):
            self.say("Check Connection, model names and context limits first.", theme.ERROR)
            return
        role, root = self.role, self.dialog.artifact_root or Path("artifacts")
        updates = SimpleQueue()
        stop = self.stop = ModelStop()
        self.stale = False
        self.say("Checking local Ollama…")
        for button in self.roles.values():
            button.configure(state="disabled")
        self.test.configure(text="Stop")
        self.dialog.save_button.configure(state="disabled")

        def work():
            try:
                result = check_role(config, role, root, stop, lambda *item: updates.put(item), download=download)
            except OSError:
                result = Report("log_error")
            except Exception:
                result = Report("failed")
            updates.put(("finished", result))

        # Never abandon ownership during a load or eviction, even on parent shutdown.
        try:
            Thread(target=work, name="model-setup", daemon=False).start()
        except RuntimeError:
            updates.put(("finished", Report("failed")))
        self.win.after(60, self.poll, updates)

    def poll(self, updates):
        while True:
            try:
                key, value = updates.get_nowait()
            except Empty:
                self.win.after(60, self.poll, updates)
                return
            if key == "finished":
                cancelled = self.stop.cancelled.is_set()
                self.stop = None
                for button in self.roles.values():
                    button.configure(state="normal")
                self.test.configure(text="Test installed", state="normal")
                if self.dialog.path:
                    self.dialog.save_button.configure(state="normal")
                if cancelled and value.status in ("ok", "missing", "no_match", "control_cancelled"):
                    if self.stale:
                        self.changed()
                        return
                    value = Report("control_cancelled")
                self.show(value)
                return
            if self.stop.cancelled.is_set():
                continue
            if key == "progress":
                done, size = value
                self.say(f"Downloading layer    {done / 1e6:.1f} of {size / 1e6:.1f} MB")
            elif key == "testing":
                self.say(f"Testing {value}…  First load can take a while.")
            elif key == "downloading":
                self.say(f"Downloading {value} through Ollama…")

    def show(self, report):
        if report.status == "missing" and report.offer and self.dialog.path:
            offer = report.offer
            self.say(f"No matching model installed. Download {offer.tag} from Ollama over the internet, "
                     "then test it. Files stay on disk even if you stop.")
            self.offer(f"Download · about {SIZES[offer.tag]:g} GB", lambda: self.start(offer))
        elif report.status == "missing":
            self.say("No matching model installed. Choose an installed tag below or install one in Ollama.")
        elif report.status == "ok":
            chosen = next(row["selected_model"] for row in report.rows if row.get("selected_model"))
            self.say(f"Ready   ·   {chosen} passed. All test models released.", theme.ACCENT)
            if self.on_enable and self.role == "reflex_router":
                self.activate.pack(fill="x", pady=(10, 0))
            field = self.fields[self.role, "candidates"]
            fastest = report.fastest
            if self.dialog.path and fastest and fastest != field.get().split(",")[0].strip():
                def prefer():
                    field.set(prefer_tag(field.get(), fastest))
                    self.dialog.entries[self.role, "candidates"][0].xview_moveto(0)
                    self.say(f"{fastest} is first. Save settings and restart to use this order.", theme.ACCENT)
                self.offer("Prefer fastest", prefer)
        elif report.status == "no_match":
            self.say("No installed choice passed this check.", theme.ERROR)
        else:
            self.say(_REASONS.get(report.status, "Check failed. Review Ollama and retry."),
                     theme.MUTED if report.status == "control_cancelled" else theme.ERROR)
            if report.status == "unavailable":
                self.offer("Get Ollama ↗", self.ollama)
        for row in report.rows:
            label(self.rows, _result(row), 9, theme.TEXT if row["status"] == "ok" else theme.MUTED,
                  wraplength=int(430*self.dialog.scale)).pack(anchor="w", pady=(6, 0))
