// A fresh, non-input desktop. Only inspect and close a test window inside this profile.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

static class SetupWindowLab
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct Startup
    {
        public uint size;
        public string reserved, desktop, title;
        public uint x, y, width, height, xCount, yCount, fill, flags;
        public ushort show, bytes;
        public IntPtr data, stdin, stdout, stderr;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Child { public IntPtr process, thread; public int pid, tid; }
    delegate bool Visit(IntPtr hwnd, IntPtr arg);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    static extern IntPtr CreateDesktopW(string name, IntPtr device, IntPtr mode, uint flags, uint access, IntPtr sd);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW")]
    static extern bool ReadInputFlag(IntPtr h, int index, out int value, int bytes, out int size);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)]
    static extern bool CreateProcessW(string file, StringBuilder args, IntPtr processAttributes,
        IntPtr threadAttributes, bool inherit, uint flags, IntPtr env, string cwd, ref Startup start, out Child child);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint milliseconds);
    [DllImport("kernel32.dll")] static extern bool GetExitCodeProcess(IntPtr h, out int code);
    [DllImport("user32.dll")] static extern bool EnumDesktopWindows(IntPtr desktop, Visit callback, IntPtr value);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowTextW(IntPtr h, StringBuilder s, int max);
    [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h, int msg, IntPtr x, IntPtr y);

    static bool Inactive(IntPtr desk)
    {
        int input, size;
        return ReadInputFlag(desk, 6, out input, 4, out size) && size == 4 && input == 0;
    }

    static int Main(string[] args)
    {
        var root = Path.GetDirectoryName(Process.GetCurrentProcess().MainModule.FileName);
        if (root != Environment.GetEnvironmentVariable("LOCALAPPDATA") || args.Length != 1 ||
            !File.Exists(Path.Combine(root, "fixture-only"))) return 10;
        bool panel = args[0] == "panel";
        string exe = Path.Combine(root, panel ? @"SkyFall\app\Open Computer Use.exe" : "TestSetup.exe");
        string name = "SkyFall-" + Guid.NewGuid().ToString("N");
        var desk = CreateDesktopW(name, IntPtr.Zero, IntPtr.Zero, 0, 0x00c7, IntPtr.Zero);
        if (desk == IntPtr.Zero) return 11;
        try
        {
            if (!Inactive(desk)) return 12;
            var start = new Startup { size = (uint)Marshal.SizeOf(typeof(Startup)), desktop = name };
            Child child;
            var clock = Stopwatch.StartNew();
            if (!CreateProcessW(exe, new StringBuilder("\"" + exe + "\""), IntPtr.Zero, IntPtr.Zero,
                                false, 0x08000000, IntPtr.Zero, root, ref start, out child)) return 13;
            CloseHandle(child.thread);
            try
            {
                bool found = false;
                while (clock.ElapsedMilliseconds < 30000 && !found)
                {
                    if (!Inactive(desk) || WaitForSingleObject(child.process, 0) == 0) return 14;
                    Visit visit = (h, _) => {
                        if (found || !IsWindowVisible(h)) return true;
                        var title = new StringBuilder(80);
                        GetWindowTextW(h, title, 80);
                        int pid;
                        if (title.ToString() != (panel ? "Open Computer Use" : "Open Computer Use Setup") ||
                            GetWindowThreadProcessId(h, out pid) == 0) return true;
                        using (Process owner = Process.GetProcessById(pid))
                        {
                            string binary = owner.MainModule.FileName;
                            if (!binary.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase) ||
                                Path.GetFileName(binary) != "pythonw.exe") return true;
                        }
                        Console.WriteLine(args[0] + " visible ms " + clock.ElapsedMilliseconds);
                        if (Inactive(desk)) found = PostMessageW(h, 0x0010, IntPtr.Zero, IntPtr.Zero);
                        return true;
                    };
                    // An inactive desktop can still be empty during interpreter startup.
                    EnumDesktopWindows(desk, visit, IntPtr.Zero);
                    Thread.Sleep(20);
                }
                int result;
                if (!found || WaitForSingleObject(child.process, 15000) != 0 ||
                    !GetExitCodeProcess(child.process, out result)) return 16;
                return result;
            }
            finally { CloseHandle(child.process); }
        }
        finally { CloseDesktop(desk); }
    }
}
