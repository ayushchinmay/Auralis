"""Provide the foreground events which are unavailable on an inactive lab desktop."""
from contextlib import contextmanager
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.named_window import Desktop


@contextmanager
def foreground(desk, name, hwnd, panel):
    lab.isolated(desk, name)
    desktop = Desktop()
    requests = []
    # No activation on the primary desktop. Window enumeration, ownership,
    # the process lease, UIA, native menus and verification are real.
    def activate(handle):
        lab.isolated(desk, name)
        check(handle == hwnd and not requests, "unexpected focus transfer")
        requests.append(handle)
        return True

    desktop.activate = activate
    with (patch("skyfall.named_window.Desktop", return_value=desktop),
          patch("skyfall.interruption.input_reader", return_value=lambda: (100, hwnd if requests else panel))):
        yield
    check(requests == [hwnd], "no focus transfer")


def ambiguous(desk, name, app, windows):
    from threading import Event
    from skyfall.named_window import select
    from skyfall.ollama import ProbeError
    lab.isolated(desk, name)
    original = set(windows())
    check(len(original) == 2 and len({pid for _, pid in original}) == 2, "separate profiles required")
    try:
        with select({"Chrome": "chrome", "Edge": "msedge"}[app], Event()):
            raise RuntimeError("an ambiguous window was selected")
    except ProbeError as error:
        check(str(error) == "named_ambiguous", "unexpected rejection " + str(error))
    check(set(windows()) == original, "browser changed")
    return dict(app=app, windows=2, selection="rejected")


if __name__ == "__main__":
    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from benchmarks.browser_guide_lab import trial
    from benchmarks.installed_menu_lab import install
    from skyfall.audit import branch
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        package = install(Path(tmp)/"private", "0.234.0")
        for browser in ("Chrome", "Edge"):
            print(trial(browser, package, paths=5), flush=True)
