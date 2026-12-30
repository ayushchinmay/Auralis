// Foreground single turns, or a visible bar session. No files or network.
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;

[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]

static partial class VoiceInput
{
    const int Samples = 320, Bytes = Samples * 2, MaxFrames = 350;
    [StructLayout(LayoutKind.Sequential, Pack = 2)]
    struct Format
    {
        public ushort type, channels;
        public uint rate, bytesPerSecond;
        public ushort alignment, bits, extra;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Header
    {
        public IntPtr data;
        public uint length, recorded;
        public IntPtr user;
        public uint flags, loops;
        public IntPtr next, reserved;
    }
#if !VOICE_FIXTURE
    static VoiceBadge badge;
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] static extern bool GetUserObjectInformationW(
        IntPtr desktop, int index, out int active, int size, out int used);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("winmm.dll")] static extern uint waveInOpen(out IntPtr device, uint input,
        ref Format format, IntPtr callback, IntPtr instance, uint flags);
    [DllImport("winmm.dll")] static extern uint waveInPrepareHeader(IntPtr device, IntPtr block, int length);
    [DllImport("winmm.dll")] static extern uint waveInUnprepareHeader(IntPtr device, IntPtr block, int length);
    [DllImport("winmm.dll")] static extern uint waveInAddBuffer(IntPtr device, IntPtr block, int length);
    [DllImport("winmm.dll")] static extern uint waveInStart(IntPtr device);
    [DllImport("winmm.dll")] static extern uint waveInReset(IntPtr device);
    [DllImport("winmm.dll")] static extern uint waveInClose(IntPtr device);

    static bool Focus(uint pid, IntPtr expected)
    {
        uint owner;
        return expected != IntPtr.Zero && GetForegroundWindow() == expected &&
               GetWindowThreadProcessId(expected, out owner) != 0 && owner == pid;
    }
#endif

    static bool AllowedWindow(uint pid, IntPtr window, bool bar)
    {
#if !VOICE_FIXTURE
        if (bar)
        {
            uint owner;
            int active, used;
            return GetWindowThreadProcessId(window, out owner) != 0 && owner == pid &&
                IsWindowVisible(window) && !IsIconic(window) &&
                GetUserObjectInformationW(GetThreadDesktop(GetCurrentThreadId()), 6,
                                          out active, 4, out used) && active != 0;
        }
#endif
        return Focus(pid, window);
    }

    static int Main(string[] args)
    {
        uint pid;
        long window;
        string mode = args.Length == 3 ? args[2] : "";
        bool folder = mode == "folder-meter" || mode == "folder-still";
        bool meter = mode == "meter" || mode == "folder-meter";
        bool bar = mode == "bar";
        if ((args.Length != 2 && !folder && !meter && mode != "still" && !bar) ||
            !UInt32.TryParse(args[0], out pid) || pid == 0 ||
            !Int64.TryParse(args[1], out window) || window <= 0) return 2;
        var focus = new IntPtr(window);
        // The parent sends a one-use grant only after the recognizer is ready.
        if (Console.ReadLine() != "once" || !AllowedWindow(pid, focus, bar)) return 3;
        var cancelled = new ManualResetEventSlim(false);
        // A closed parent pipe also revokes access if the panel exits.
        new Thread(new ThreadStart(delegate {
            try { Console.ReadLine(); }
            catch (System.IO.IOException) { }
            finally { cancelled.Set(); }
        })) { IsBackground = true }.Start();
        var lifetime = Stopwatch.StartNew();
        Func<bool> allowed = () => !cancelled.IsSet && lifetime.ElapsedMilliseconds < (bar ? 3601000 : 7500) &&
                                    AllowedWindow(pid, focus, bar);
        // Also stop a helper blocked inside a driver or a full stdout pipe.
        new Thread(new ThreadStart(delegate {
            while (allowed()) Thread.Sleep(10);
            cancelled.Set();
            Thread.Sleep(150);
            Environment.Exit(3);
        })) { IsBackground = true }.Start();
#if !VOICE_FIXTURE
        if (!bar && args.Length == 3) badge = VoiceBadge.Prepare(meter ? "meter" : "still", focus, false, allowed, folder);
#endif
        try { return Capture(allowed, meter, bar ? 180000 : MaxFrames); }
        catch (Exception) { return 4; }
    }

    static int Capture(Func<bool> allowed, bool meter, int limit)
    {
        var format = new Format { type = 1, channels = 1, rate = 16000,
            bytesPerSecond = 32000, alignment = 2, bits = 16 };
        var ring = new IntPtr[8];
        int size = Marshal.SizeOf(typeof(Header)), prepared = 0;
        IntPtr handle;
        if (!allowed()) return 3;
        if (waveInOpen(out handle, UInt32.MaxValue, ref format, IntPtr.Zero, IntPtr.Zero, 0) != 0) return 4;
        try
        {
            for (int i = 0; i < ring.Length; i++)
            {
                ring[i] = Marshal.AllocHGlobal(size + Bytes);
                var header = new Header { data = IntPtr.Add(ring[i], size), length = Bytes };
                Marshal.StructureToPtr(header, ring[i], false);
                if (waveInPrepareHeader(handle, ring[i], size) != 0) return 4;
                prepared++;
                if (waveInAddBuffer(handle, ring[i], size) != 0) return 4;
            }
            if (!allowed() || waveInStart(handle) != 0) return 4;
#if !VOICE_FIXTURE
            if (badge != null) badge.Ready();
#endif
            var data = new byte[Bytes];
            using (var output = Console.OpenStandardOutput())
            {
                output.WriteByte(1);
                output.Flush();
                for (int count = 0; count < limit && allowed(); count++)
                {
                    IntPtr ptr = ring[count % ring.Length];
                    Header header;
                    for (;;)
                    {
                        if (!allowed()) return 3;
                        header = (Header)Marshal.PtrToStructure(ptr, typeof(Header));
                        if ((header.flags & 1) != 0) break; // WHDR_DONE
                        Thread.Sleep(3);
                    }
                    if (header.recorded != Bytes || !allowed()) return 4;
                    Marshal.Copy(header.data, data, 0, Bytes);
                    output.Write(data, 0, Bytes);
                    output.Flush();
#if !VOICE_FIXTURE
                    if (meter && badge != null) badge.Meter(data);
#endif
                    if (waveInAddBuffer(handle, ptr, size) != 0) return 4;
                }
            }
            return 0;
        }
        finally
        {
            // Never free a block still held by a driver. The OS reclaims
            // abandoned buffers at helper exit even on a device failure.
            if (waveInReset(handle) == 0)
                for (int i = 0; i < prepared; i++)
                    if (waveInUnprepareHeader(handle, ring[i], size) == 0) Marshal.FreeHGlobal(ring[i]);
            waveInClose(handle);
        }
    }
}
