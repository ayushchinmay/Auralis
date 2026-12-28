"""Read-only capacity answers from Windows. Never accept a path or send a sample to inference."""
import ctypes as c
from dataclasses import dataclass
import os
import re


QUESTIONS = {
    "ram": ("how much ram do i have", "how much ram is available", "how much memory do i have",
            "how much ram is installed", "how much ram is free", "how much ram am i using",
            "how much memory is available", "what is my ram usage", "check my ram usage"),
    "vram": ("how much video memory do i have", "how much video memory is available",
             "how much video memory is free", "how much gpu memory do i have",
             "how much gpu memory is available", "how much gpu memory am i using",
             "how much vram do i have", "how much vram is free", "how much vram is available",
             "how much vram am i using", "how much vram is available for local ai", "check my vram"),
    "disk": ("how much disk space do i have", "how much disk space is free",
             "how much free disk space do i have", "how much disk space is left",
             "how much space is left on my windows drive", "how much storage do i have left",
             "check my disk space", "how much storage is available"),
}
SPOKEN = tuple(phrase for phrases in QUESTIONS.values() for phrase in phrases[:3])
_GIB = 1 << 30

# The condition and destination are a closed pair. Never pass an arbitrary
# trailing clause to another parser, a shell, or a model.
CHECKS = {
    "if ram usage is above eighty percent check chrome tab memory usage":
        "If RAM usage is above 80%, check Chrome tab memory usage",
    "if ram usage is above eighty percent check edge tab memory usage":
        "If RAM usage is above 80%, check Edge tab memory usage",
    "if free disk space is below ten gigabytes open windows storage settings":
        "If free disk space is below 10 GB, open Windows Storage settings",
}
_BROWSER = re.compile(
    r"if (?:ram usage is above ([1-9][0-9]?)%|(?:free|available) ram is below ([1-9][0-9]{0,2}) (gib|gb)),? "
    r"check (chrome|edge) tab memory usage")
_DISK = re.compile(
    r"if free disk space is below ([1-9][0-9]{0,3}) (gib|gb),? open windows storage settings")


@dataclass(frozen=True)
class Check:
    kind: str
    threshold: int
    unit: str
    browser: str = ""

    @property
    def preview(self):
        where = ("Open Windows Storage settings" if self.kind == "disk" else
                 f"Use the running {self.browser} browser to compare visible tab memory in Task Manager")
        condition = ("RAM usage above" if self.unit == "%" else
                     "Available RAM below" if self.kind == "ram" else "Free Windows drive space below")
        unit = self.unit if self.unit == "%" else " " + self.unit
        return f"Check once for {condition} {self.threshold}{unit}. {where} only if true."

    def evaluate(self, sample):
        if type(sample) is not Capacity or sample.kind != self.kind:
            return None
        if self.unit == "%":
            used = sample.total - sample.available
            matched = used * 100 > sample.total * self.threshold
            value = f"{100*used/sample.total:.2f}"
            if matched and value == f"{self.threshold}.00":
                value = f"just above {self.threshold}"
            return matched, f"RAM usage {value}%"
        scale = _GIB if self.unit == "GiB" else 10**9
        label = "RAM" if self.kind == "ram" else "Windows drive space"
        matched = sample.available < self.threshold * scale
        value = f"{sample.available/scale:.2f}"
        if matched and value == f"{self.threshold}.00":
            value = f"just below {self.threshold}"
        return matched, f"Available {label} {value} {self.unit}"


def conditional(text):
    if type(text) is not str or not 1 <= len(text) <= 140 or not text.isascii() or not text.isprintable():
        return None
    phrase = " ".join(text.lower().split()).removeprefix("please ").removesuffix(".")
    if match := _BROWSER.fullmatch(phrase):
        percent, free, unit, browser = match.groups()
        return Check("ram", int(percent or free), "%" if percent else "GiB" if unit == "gib" else "GB",
                     browser.title())
    if match := _DISK.fullmatch(phrase):
        return Check("disk", int(match[1]), "GiB" if match[2] == "gib" else "GB")


def request(text):
    if type(text) is not str or not 1 <= len(text) <= 100 or not text.isascii() or not text.isprintable():
        return None
    phrase = " ".join(text.lower().split()).removeprefix("please ")
    if phrase.endswith(("?", ".")):
        phrase = phrase[:-1]
    return next((key for key, phrases in QUESTIONS.items() if phrase in phrases), None)


@dataclass(frozen=True, repr=False)
class Capacity:
    kind: str
    total: int
    available: int
    installed: int = 0

    def __post_init__(self):
        if (self.kind not in QUESTIONS or any(type(n) is not int for n in
                (self.total, self.available, self.installed)) or
                not 0 <= self.available <= self.total < 2**63 or not self.total or
                (self.installed and (self.kind != "ram" or not self.total <= self.installed < 2**63))):
            raise ValueError("Invalid Windows capacity")

    def describe(self, config=None):
        free = f"{self.available/_GIB:,.1f} GiB"
        total = f"{self.total/_GIB:,.1f} GiB"
        if self.kind == "vram":
            detail = f"{free} available out of {total}. {(self.total-self.available)/_GIB:,.1f} GiB in use."
            if config is not None:
                from .probe import gpu_budget
                limit = gpu_budget(None, config, free=self.available)
                # Round down so the estimate never promises more than the admission check.
                detail += (f"\nUp to {limit*10//_GIB/10:.1f} GiB for new model allocations after reserve."
                           " Model fit requires a probe.")
            return "NVIDIA video memory", detail
        if self.kind == "disk":
            return "Windows drive", f"{free} available to you out of {total}. Other drives are excluded."
        installed = f"{self.installed/_GIB:,.1f} GiB installed." if self.installed else "Installed capacity unavailable."
        return "System RAM", (f"{installed} {total} usable by Windows.\n"
                              f"{free} available. {(self.total-self.available)/_GIB:,.1f} GiB in use.")


class _Memory(c.Structure):
    _fields_ = [("length", c.c_uint32), ("load", c.c_uint32),
                ("total", c.c_uint64), ("available", c.c_uint64), ("unused", c.c_uint64 * 5)]


def _read(api, kind):
    if kind == "ram":
        data = _Memory(length=c.sizeof(_Memory))
        if not api.GlobalMemoryStatusEx(c.byref(data)):
            return None
        installed = c.c_uint64()
        size = 0
        if api.GetPhysicallyInstalledSystemMemory(c.byref(installed)):
            size = installed.value * 1024
        return Capacity(kind, data.total, data.available, size if size >= data.total else 0)
    if kind == "disk":
        directory = c.create_unicode_buffer(512)
        length = api.GetSystemWindowsDirectoryW(directory, len(directory))
        if not 3 <= length < len(directory):
            return None
        root = directory.value[:3]
        if root[1:] != ":\\" or root[0] not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz":
            return None
        path = c.c_wchar_p(root)
        if api.GetDriveTypeW(path) != 3:  # DRIVE_FIXED
            return None
        free, total = c.c_uint64(), c.c_uint64()
        if api.GetDiskFreeSpaceExW(path, c.byref(free), c.byref(total), None):
            return Capacity(kind, total.value, free.value)
    return None


def read(kind):
    if os.name != "nt" or kind not in QUESTIONS:
        return None
    try:
        if kind == "vram":
            from .startup import vram_monitor
            with vram_monitor(include_total=True) as sample:
                values = sample() if sample else None
                return Capacity(kind, *values) if values else None
        return _read(c.WinDLL("kernel32.dll"), kind)
    except (ValueError, AttributeError, OSError):
        return None
