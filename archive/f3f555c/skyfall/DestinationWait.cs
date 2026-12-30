using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;

// Post-dispatch only. The caller supplies a read of the exact destination.
// Never put an Invoke, Expand, or any other action inside this loop.
internal static class DestinationWait
{
    internal static bool Confirm(WaitHandle stop, int milliseconds, Action check, Func<bool> observe)
    {
        var clock = Stopwatch.StartNew();
        while (clock.ElapsedMilliseconds < milliseconds && !stop.WaitOne(0)) {
            check();
            bool match = false;
            try {
                match = observe();
            } catch (ElementNotAvailableException) {
                // Reacquire from the original HWND on the next observation.
            } catch (COMException error) {
                // A busy provider can reject a call while swapping documents.
                if (error.ErrorCode != unchecked((int)0x80010001) && // RPC_E_CALL_REJECTED
                    error.ErrorCode != unchecked((int)0x8001010A)) throw; // RPC_E_SERVERCALL_RETRYLATER
            }
            if (stop.WaitOne(0) || clock.ElapsedMilliseconds >= milliseconds) return false;
            if (match) {
                check();
                return !stop.WaitOne(0) && clock.ElapsedMilliseconds < milliseconds;
            }
            if (stop.WaitOne(Math.Max(0, Math.Min(35, milliseconds - (int)clock.ElapsedMilliseconds)))) return false;
        }
        return false;
    }
}
