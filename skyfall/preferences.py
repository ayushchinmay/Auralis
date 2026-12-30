"""Local settings. Never mutate a live session or replace the distributed defaults."""
import json
import os
import tkinter as tk
from uuid import uuid4

from . import theme
from .config import load_config, local_tag
from .maintenance import put, safe


def prefer_tag(value, tag):
    if not local_tag(tag):
        raise ValueError("Invalid local model")
    return ", ".join(dict.fromkeys([tag, *(s.strip() for s in value.split(",") if s.strip())]))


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


FONT = "Segoe UI"


def label(frame, text, size=10, color=theme.TEXT, bold=False, **options):
    return tk.Label(frame, text=text, bg=frame["bg"], fg=color, anchor="w", justify="left",
                    font=(FONT, size, "bold" if bold else "normal"), padx=0, pady=0, **options)


def card(parent, bg=theme.SURFACE, border=theme.LINE):
    outer = tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1,
                     padx=18, pady=15)
    outer.pack(fill="x", pady=(0, 12))
    return outer
