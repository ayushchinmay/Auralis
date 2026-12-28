"""Bind a test-only browser helper to one synthetic editor on the inactive lab desktop."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from benchmarks import chrome_lab
from benchmarks.linux_lab import check
from skyfall import windows
from skyfall.audit import branch


BROWSER_SOURCES = ("BrowserNav", "Guide", "BrowserTabs", "Website", "WebGuide", "SearchResults",
                   "BrowserPages", "DestinationWait", "ChromeAppearance", "Sudoku", "PassiveValue", "RuleEditor")


@contextmanager
def fixture_helper(run, address):
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    desk = chrome_lab.user.GetThreadDesktop(chrome_lab.kernel.GetCurrentThreadId())
    import ctypes as c
    name = c.create_unicode_buffer(128)
    size = c.c_uint32()
    check(chrome_lab.user.GetUserObjectInformationW(desk, 2, name, c.sizeof(name), c.byref(size)), "missing desktop")
    chrome_lab.isolated(desk, name.value)
    check(re.fullmatch(r"data:text/html;base64,[A-Za-z0-9+/]{1,24576}={0,2}", address), "local fixture required")
    check(run.directory.resolve().parent == Path("artifacts/runs").resolve(), "private run required")
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    folder = Path(windows.__file__).resolve().parent
    with TemporaryDirectory(dir=run.directory) as staging:
        program = Path(staging).resolve() / "BrowserNav.exe"
        pin = program.with_suffix(".cs")
        digest = sha256(address.encode("ascii")).hexdigest()
        pin.write_text('static partial class BrowserNav { const string RuleFixtureDigest = "' + digest + '"; }\n',
                       encoding="ascii")
        libraries = ("UIAutomationClient", "UIAutomationTypes", "WindowsBase")
        args = [str(framework/"csc.exe"), "/nologo", "/target:exe", "/out:" + str(program),
                "/define:RULE_EDITOR_LAB", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll",
                *("/r:" + str(framework/"WPF"/(item+".dll")) for item in libraries),
                *(str(folder/(item+".cs")) for item in BROWSER_SOURCES), str(pin)]
        result = subprocess.run(args, timeout=25, stdin=subprocess.DEVNULL, capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        check(result.returncode == 0, "fixture compiler " + result.stdout.decode("ascii", "replace")[-116:])
        chrome_lab.isolated(desk, name.value)
        yield str(program)
