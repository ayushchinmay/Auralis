"""Local settings. Never mutate a live session or replace the distributed defaults."""
from copy import deepcopy
import json
import os
import tkinter as tk
from tkinter import ttk
from uuid import uuid4

from .config import ROLES, load_config
from .maintenance import put, safe


def snapshot(path):
    if os.path.lexists(path):
        if path.name != "config.local.yaml" or safe(path).stat().st_size > 65536:
            raise ValueError("Invalid local settings")
        return path.read_bytes()


def save(path, original, settings):
    if path.name != "config.local.yaml" or path.is_symlink() or snapshot(path) != original:
        raise ValueError("Settings changed on disk. Reopen Settings.")
    payload = (json.dumps(settings, indent=2, allow_nan=False) + "\n").encode()
    if len(payload) > 65536:
        raise ValueError("Settings too large")
    temp = path.with_name("new-" + uuid4().hex + ".local.yaml")
    put(temp, payload)
    try:
        load_config(temp)
        if snapshot(path) != original:
            raise ValueError("Settings changed on disk. Reopen Settings.")
        if original is not None:
            put(path.with_name("previous-" + uuid4().hex + ".local.yaml"), original)
        os.replace(temp, path)
    finally:
        if temp.exists() and safe(temp).read_bytes() == payload:
            temp.unlink()


class SettingsDialog:
    def __init__(self, parent, config, path):
        self.path = path
        self.config = config
        self.original = None
        warning = ""
        try:
            if path is not None:
                self.original = snapshot(path)
                if self.original is not None:
                    self.config = load_config(path)
            else:
                warning = "Read only with an explicit config. Reopen without --config to save."
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self.path = None
            warning = "Cannot safely edit this settings file."
        self.fields = {}
        win = self.win = tk.Toplevel(parent)
        win.title("SkyFall settings")
        win.transient(parent)
        win.resizable(False, False)
        win.bind("<Escape>", lambda _: win.destroy())
        body = ttk.Frame(win, padding=18)
        body.pack(fill="both")
        ttk.Label(body, text="Settings", font=("Segoe UI", 17, "bold")).pack(anchor="w")
        ttk.Label(body, text="Changes apply after you restart SkyFall.").pack(anchor="w", pady=(2, 12))
        tabs = ttk.Notebook(body)
        tabs.pack(fill="x")

        def page(title):
            frame = ttk.Frame(tabs, padding=14)
            tabs.add(frame, text=title)
            return frame

        def note(frame, text):
            ttk.Label(frame, text=text, wraplength=460, justify="left").pack(anchor="w", pady=(4, 8))

        def field(frame, label, section, key, *, boolean=False, role=False):
            group = self.config["roles"][section] if role else self.config[section]
            item = group.get(key, False)
            if isinstance(item, list):
                item = ", ".join(item)
            variable = (tk.BooleanVar if boolean else tk.StringVar)(master=win, value=item)
            self.fields[section, key] = variable
            if boolean:
                ttk.Checkbutton(frame, variable=variable, text=label).pack(anchor="w", pady=5)
            else:
                ttk.Label(frame, text=label).pack(anchor="w", pady=(6, 2))
                ttk.Entry(frame, width=54, textvariable=variable).pack(fill="x")

        local = page("Local AI")
        field(local, "Ollama address · loopback only", "ollama", "url")
        field(local, "Check installed models when the panel opens", "ollama", "panel_inventory", boolean=True)
        if os.name == "nt":
            field(local, "Allow private Ollama startup for diagnostics", "ollama",
                  "windows_private_diagnostics", boolean=True)
        note(local, "Rank models from left to right, separated by commas. Saving never downloads a model.")
        for role, label in zip(ROLES, ("Routing", "Cropped vision", "Offline planning"), strict=True):
            field(local, label, role, "candidates", role=True)
        limits = page("Limits")
        field(limits, "Router context · 512–4096 tokens", "reflex_router", "num_ctx", role=True)
        field(limits, "Keep router loaded · 1s–60s", "reflex_router", "keep_alive", role=True)
        field(limits, "Double Escape interval · 100–1000 ms", "safety", "double_esc_ms")
        field(limits, "Maximum steps · 1–16", "safety", "max_batch")
        note(limits, "Dry run and password exclusion stay enabled. SkyFall admits one local model at a time.")
        help_page = page("Setup & updates")
        note(help_page, "Use Practice without Ollama. For AI, install Ollama and a compatible local model. "
             "Choose Prepare AI in the main panel to check model fit. AI remains optional.")
        note(help_page, "Close SkyFall and run the latest verified SkyFall Setup file. Choose Install for a "
             "new profile, Update for a newer version, or Uninstall to move the managed app into recovery. "
             "Settings, models, logs and documents stay in place.")
        if self.path:
            note(help_page, "Local settings\n" + str(self.path))
        self.status = ttk.Label(body, text=warning, wraplength=480, foreground="#8c382a")
        self.status.pack(anchor="w", pady=8)
        self.close_button = ttk.Button(body, text="Close", command=win.destroy)
        self.close_button.pack(side="right")
        self.save_button = ttk.Button(body, text="Save settings", command=self.apply)
        self.save_button.pack(side="right", padx=6)
        if self.path is None:
            self.save_button.state(["disabled"])
        win.grab_set()

    def apply(self):
        updated = deepcopy(self.config)
        try:
            for (section, key), field in self.fields.items():
                group = updated["roles"][section] if section in ROLES else updated[section]
                value = field.get()
                if key == "candidates":
                    value = [s.strip() for s in value.split(",")]
                elif type(group.get(key)) is int:
                    value = int(value)
                group[key] = value
            save(self.path, self.original, updated)
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            self.status.configure(text="Could not save. " + str(error)[:120])
            return
        self.save_button.state(["disabled"])
        self.status.configure(text="Saved. Restart SkyFall to use these settings.", foreground="#056451")
