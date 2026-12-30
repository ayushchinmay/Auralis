"""Exercise the native post-dispatch loop without opening or changing a window."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == "nt", "Windows UI Automation")
class DestinationWaitTests(unittest.TestCase):
    def test_only_transient_observation_errors_are_retried(self):
        framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
        source = Path(__file__).resolve().parents[1] / "skyfall/DestinationWait.cs"
        with tempfile.TemporaryDirectory() as tmp:
            harness = Path(tmp) / "Observe.cs"
            harness.write_text(HARNESS, encoding="ascii")
            program = harness.with_suffix(".exe")
            subprocess.run([framework / "csc.exe", "/nologo", "/out:" + str(program),
                            "/r:" + str(framework / "WPF/UIAutomationTypes.dll"),
                            "/r:" + str(framework / "WPF/UIAutomationClient.dll"),
                            "/r:" + str(framework / "WPF/WindowsBase.dll"),
                            source, harness], check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
            subprocess.run([program], timeout=5, check=True, creationflags=subprocess.CREATE_NO_WINDOW)


HARNESS = r"""
using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;

class Observe {
    static int Main() {
        using (var stop = new ManualResetEvent(false)) {
            int reads = 0, checks = 0;
            Action check = () => { checks++; };
            if (!DestinationWait.Confirm(stop, 2000, check, () => {
                switch (++reads) {
                    case 1: throw new ElementNotAvailableException();
                    case 2: throw new COMException("busy", unchecked((int)0x8001010A));
                    case 3: throw new COMException("rejected", unchecked((int)0x80010001));
                    case 4: return false;
                    default: return true;
                }
            }) || reads != 5 || checks != 6) return 1;
            if (DestinationWait.Confirm(stop, 60, check, () => false)) return 2;
            if (DestinationWait.Confirm(stop, 1000, check, () => { stop.Set(); return true; })) return 3;
            if (DestinationWait.Confirm(stop, 1000, check, () => { throw new Exception(); })) return 4;
            stop.Reset();
            try {
                DestinationWait.Confirm(stop, 1000, check, () => { throw new COMException("other"); });
                return 5;
            } catch (COMException) { }
            checks = 0;
            try {
                DestinationWait.Confirm(stop, 1000, () => {
                    if (++checks == 2) throw new InvalidOperationException();
                }, () => true);
                return 6;
            } catch (InvalidOperationException) { }
            return 0;
        }
    }
}
"""
