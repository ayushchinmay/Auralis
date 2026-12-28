// Read-only proof of a completed File Explorer handoff. No folder enumeration,
// navigation or selection. The caller receives only a yes/no result.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

internal static class FolderView
{
    const string Shell = "{13709620-C279-11CE-A49E-444553540000}";
    const string Windows = "{9BA05972-F6A8-11CF-A442-00A0C90A8F39}";
    const int Budget = 2350;

    static bool Equal(string a,string b)
    {
        return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);
    }

    // Compare local, absolute paths as supplied. No resolving shortcuts,
    // current directories, environment variables or filesystem aliases.
    static string LocalPath(string path)
    {
        if (String.IsNullOrEmpty(path) || path.Length > 32767 || path.Length < 3 ||
            !((path[0] >= 'A' && path[0] <= 'Z') || (path[0] >= 'a' && path[0] <= 'z')) ||
            path[1] != ':' || path[2] != '\\') return null;
        if (path.Length > 3 && path[path.Length-1] == '\\') {
            if (path[path.Length-2] == '\\') return null;
            path = path.Substring(0,path.Length-1);
        }
        for (int i=3; i<path.Length; ++i) {
            char c = path[i];
            if (Char.IsControl(c) || "/:*?\"<>|".IndexOf(c) >= 0 ||
                (c == '\\' && (path[i-1] == '\\' || path[i-1] == '.' || path[i-1] == ' '))) return null;
        }
        char last = path[path.Length-1];
        return last == ' ' || last == '.' || (last == '\\' && path.Length != 3) ? null : path;
    }

    static bool Requested(string expected,string file)
    {
        if (expected == null) return false;
        if (file == null) return true;
        if (file.Length <= 3 || file[file.Length-1] == '\\' || LocalPath(file) == null) return false;
        int split = file.LastIndexOf('\\');
        return Equal(expected,file.Substring(0,Math.Max(3,split)));
    }

    internal static bool Matches(string folder,string absoluteFileOrNull,string observedFolder,string[] selectedPaths)
    {
        string expected = LocalPath(folder);
        return Requested(expected,absoluteFileOrNull) && Equal(expected,LocalPath(observedFolder)) &&
            (absoluteFileOrNull == null || (selectedPaths != null && selectedPaths.Length == 1 &&
                Equal(absoluteFileOrNull,selectedPaths[0])));
    }

    [StructLayout(LayoutKind.Sequential)]
    struct LastInput { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LastInput input);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out int pid);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window,uint flag);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern int GetClassName(IntPtr window,StringBuilder name,int size);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern IntPtr FindWindowEx(IntPtr parent,IntPtr after,string name,string title);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]
    static extern uint GetSystemWindowsDirectory(StringBuilder path,uint size);
    [DllImport("kernel32.dll")] static extern SafeProcessHandle OpenProcess(uint access,bool inherit,int pid);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]
    static extern bool QueryFullProcessImageName(SafeProcessHandle process,uint flags,StringBuilder path,ref uint size);

    static bool Unchanged(uint tick)
    {
        var input = new LastInput { size = (uint)Marshal.SizeOf(typeof(LastInput)) };
        return GetLastInputInfo(ref input) && input.tick == tick;
    }

    static bool NoOverrides(RegistryView view)
    {
        using (var user = RegistryKey.OpenBaseKey(RegistryHive.CurrentUser,view)) {
            foreach (string key in new[] { "Shell.Application", "Shell.Application.1",
                @"CLSID\" + Shell, @"CLSID\" + Windows, @"AppID\" + Windows,
                // Standard dispatch and automation proxy classes, Shell32
                // and SHDocVw type libraries, and IDispatch itself.
                @"CLSID\{00020420-0000-0000-C000-000000000046}",
                @"CLSID\{00020424-0000-0000-C000-000000000046}",
                @"TypeLib\{50A7E9B0-70EF-11D1-B75A-00A0C90564FE}",
                @"TypeLib\{EAB22AC0-30C1-11CF-A7EB-0000C05BAE0B}",
                @"Interface\{00020400-0000-0000-C000-000000000046}" }) {
                using (var entry = user.OpenSubKey(@"Software\Classes\" + key,false))
                    if (entry != null) return false;
            }
        }
        return true;
    }

    static bool Registered(RegistryKey classes,string root)
    {
        using (var shell = classes.OpenSubKey(@"CLSID\" + Shell))
        using (var windows = classes.OpenSubKey(@"CLSID\" + Windows))
        using (var app = classes.OpenSubKey(@"AppID\" + Windows))
        using (var dll = shell.OpenSubKey("InProcServer32"))
        using (var server = windows.OpenSubKey("LocalServer32")) {
            foreach (var key in new[] { shell, windows }) {
                foreach (string sub in new[] { "TreatAs", "AutoTreatAs", "InprocHandler32",
                    key == shell ? "LocalServer32" : "InProcServer32" }) {
                    using (var redirect = key.OpenSubKey(sub))
                        if (redirect != null) return false;
                }
            }
            string command = Path.Combine(root,@"System32\rundll32.exe") +
                " shell32.dll,SHCreateLocalServerRunDll " + Windows;
            return shell.GetValue("AppID") == null &&
                Equal((string)dll.GetValue(""),Path.Combine(root,@"System32\shell32.dll")) &&
                Equal((string)dll.GetValue("ThreadingModel"),"Apartment") &&
                Equal((string)windows.GetValue("AppID"),Windows) &&
                Equal((string)server.GetValue(""),command) && server.GetValue("ServerExecutable") == null &&
                Equal((string)app.GetValue("RunAs"),"Interactive User") &&
                app.GetValue("LocalService") == null && app.GetValue("RemoteServerName") == null &&
                app.GetValue("DllSurrogate") == null;
        }
    }

    // Resolve by fixed class ID, never a user-controlled ProgID. Require the
    // same built-in registrations in the machine and merged registry views.
    static string TrustedExplorer()
    {
        var path = new StringBuilder(512);
        uint length = GetSystemWindowsDirectory(path,(uint)path.Capacity);
        if (length == 0 || length >= path.Capacity || !Environment.Is64BitProcess ||
            !NoOverrides(RegistryView.Registry64) || !NoOverrides(RegistryView.Registry32)) return null;
        string root = path.ToString();
        using (var machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine,RegistryView.Registry64))
        using (var classes = machine.OpenSubKey(@"Software\Classes"))
        using (var effective = RegistryKey.OpenBaseKey(RegistryHive.ClassesRoot,RegistryView.Registry64))
            return Registered(classes,root) && Registered(effective,root) ? Path.Combine(root,"explorer.exe") : null;
    }

    sealed class Observation : IDisposable
    {
        readonly Stack<object> references = new Stack<object>();
        readonly Stopwatch timer;
        readonly uint input, thread;
        readonly int pid;
        readonly IntPtr window, tab;

        public Observation(Stopwatch timer,uint input)
        {
            this.timer = timer;
            this.input = input;
            window = GetForegroundWindow();
            if (window == IntPtr.Zero) return;
            thread = GetWindowThreadProcessId(window,out pid);
            tab = FindWindowEx(window,IntPtr.Zero,"ShellTabWindowClass",null);
        }

        bool Current()
        {
            int owner;
            return thread != 0 && timer.ElapsedMilliseconds < Budget && Unchanged(input) &&
                GetForegroundWindow() == window && GetWindowThreadProcessId(window,out owner) == thread &&
                owner == pid && IsWindowVisible(window) && !IsIconic(window) &&
                FindWindowEx(window,IntPtr.Zero,"ShellTabWindowClass",null) == tab &&
                (tab == IntPtr.Zero || FindWindowEx(window,tab,"ShellTabWindowClass",null) == IntPtr.Zero);
        }

        object Read(object target,string member,params object[] args)
        {
            if (!Current() || !Marshal.IsComObject(target)) throw new InvalidOperationException();
            var value = target.GetType().InvokeMember(member,BindingFlags.GetProperty | BindingFlags.InvokeMethod,
                null,target,args);
            if (value != null && Marshal.IsComObject(value)) references.Push(value);
            return value;
        }

        public void Dispose()
        {
            while (references.Count != 0) Marshal.ReleaseComObject(references.Pop());
        }

        // Check only HWNDs until a unique entry for this foreground window
        // has been established. Never inspect another entry's Document.
        object Unique(object collection)
        {
            int count = (int)Read(collection,"Count");
            if (count <= 0 || count > 128) return null;
            object match = null;
            for (int i=0; i<count; ++i) {
                object entry = Read(collection,"Item",i);
                var handle = new IntPtr(Convert.ToInt64(Read(entry,"HWND")));
                if (handle == IntPtr.Zero) return null;
                if (handle == window) {
                    if (match != null) return null;
                    match = entry;
                } else if (GetAncestor(handle,2) == window) return null;
            }
            return (int)Read(collection,"Count") == count ? match : null;
        }

        public string Check(string folder,string file)
        {
            var buffer = new StringBuilder(512);
            if (!Current() || GetClassName(window,buffer,buffer.Capacity) == 0 ||
                buffer.ToString() != "CabinetWClass" || GetAncestor(window,2) != window) return null;
            using (var process = OpenProcess(0x1000,false,pid)) {
                string explorer = TrustedExplorer();
                if (explorer == null) throw new InvalidOperationException();
                uint size = (uint)buffer.Capacity;
                if (process.IsInvalid || !QueryFullProcessImageName(process,0,buffer,ref size) ||
                    !Equal(buffer.ToString(),explorer) || !Current()) return null;
                object shell = Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid(Shell),true));
                references.Push(shell);
                object browser = Unique(Read(shell,"Windows"));
                if (browser == null || Convert.ToInt64(Read(browser,"HWND")) != window.ToInt64()) return null;
                object document = Read(browser,"Document");
                string observed = (string)Read(Read(Read(document,"Folder"),"Self"),"Path");
                if (!Matches(folder,null,observed,null)) return null;
                if (file != null) {
                    object items = Read(document,"SelectedItems");
                    if ((int)Read(items,"Count") != 1) return null;
                    string selected = (string)Read(Read(items,"Item",0),"Path");
                    if (!Matches(folder,file,observed,new[] { selected })) return null;
                }
                return Current() ? pid + "|" + thread + "|" + window + "|" + tab : null;
            }
        }
    }

    internal static bool Confirm(string folder,string absoluteFileOrNull,uint inputTick)
    {
        if (!Requested(LocalPath(folder),absoluteFileOrNull)) return false;
        var timer = Stopwatch.StartNew();
        bool verified = false;
        // A stalled out-of-process provider cannot hold up the caller.
        var worker = new Thread(new ThreadStart(delegate {
            try {
                string prior = null;
                while (timer.ElapsedMilliseconds < Budget && Unchanged(inputTick)) {
                    string current;
                    using (var view = new Observation(timer,inputTick))
                        current = view.Check(folder,absoluteFileOrNull);
                    if (current != null && current == prior) {
                        verified = true;
                        return;
                    }
                    prior = current;
                    Thread.Sleep(110);
                }
            } catch (Exception) { /* Missing or unreliable evidence stays unverified. */ }
        })) { IsBackground = true };
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
        return worker.Join(2450) && verified && timer.ElapsedMilliseconds < 2500 && Unchanged(inputTick);
    }
}
