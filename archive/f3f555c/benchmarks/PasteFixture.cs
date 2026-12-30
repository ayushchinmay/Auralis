// Test-only replacement for the shared clipboard. No system clipboard API.
using System;
using System.IO;
using System.Runtime.InteropServices;

static partial class SudokuImage
{
    [DllImport("kernel32.dll")] static extern IntPtr GlobalAlloc(uint flags, UIntPtr bytes);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalFree(IntPtr handle);
    static IntPtr sample;

    static bool OpenClipboard(IntPtr owner) { return owner == IntPtr.Zero; }
    static uint GetClipboardSequenceNumber()
    {
        return sample != IntPtr.Zero && Environment.GetEnvironmentVariable("OCU_LAB_BITMAP_CHANGE") == "1"
            ? 12346u : 12345u;
    }

    static IntPtr GetClipboardData(uint format)
    {
        if (format != 8 || sample != IntPtr.Zero) throw new InvalidDataException();
        byte[] dib = File.ReadAllBytes(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "sample.dib"));
        sample = GlobalAlloc(2, (UIntPtr)dib.Length);
        var pointer = GlobalLock(sample);
        if (pointer == IntPtr.Zero) throw new InvalidDataException();
        try { Marshal.Copy(dib, 0, pointer, dib.Length); }
        finally { GlobalUnlock(sample); }
        return sample;
    }

    static bool CloseClipboard()
    {
        if (sample != IntPtr.Zero) GlobalFree(sample);
        return true;
    }
}
