// Read-only visibility test. Its only target is a child of this binary on a fresh, inactive desktop.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static partial class ViewVisibility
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
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint id);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    static extern bool GetUserObjectInformationW(IntPtr h, int index, StringBuilder buffer, int bytes, out int size);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW")]
    static extern bool ReadInputFlag(IntPtr h, int index, out int value, int bytes, out int size);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern bool CreateProcessW(string file, StringBuilder args, IntPtr processAttributes,
        IntPtr threadAttributes, bool inherit, uint flags, IntPtr env, string cwd, ref Startup start, out Child child);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint milliseconds);
    [DllImport("kernel32.dll")] static extern bool GetExitCodeProcess(IntPtr h, out int code);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int state);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern bool EnumDesktopWindows(IntPtr desktop, Visit callback, IntPtr value);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr hwnd, int index);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    static IntPtr Desktop { get { return GetThreadDesktop(GetCurrentThreadId()); } }

    static bool Isolated(string name)
    {
        int bytes, input;
        var text = new StringBuilder(128);
        return GetUserObjectInformationW(Desktop, 2, text, 256, out bytes) && text.ToString() == name &&
            ReadInputFlag(Desktop, 6, out input, 4, out bytes) && bytes == 4 && input == 0;
    }

    sealed class Worker : IDisposable
    {
        readonly IntPtr handle;
        public readonly int Id;
        public Worker(IntPtr h, int pid) { handle = h; Id = pid; }
        public bool WaitForExit(uint ms) { return WaitForSingleObject(handle, ms) == 0; }
        public int ExitCode
        {
            get { int code; return GetExitCodeProcess(handle, out code) ? code : 18; }
        }
        public void Dispose() { CloseHandle(handle); }
    }

    static Worker Start(string name, string role)
    {
        string exe = Process.GetCurrentProcess().MainModule.FileName;
        var args = new StringBuilder("\"" + exe + "\" " + name + " " + role);
        var start = new Startup { size = (uint)Marshal.SizeOf(typeof(Startup)), desktop = name };
        Child child;
        if (!CreateProcessW(exe, args, IntPtr.Zero, IntPtr.Zero, false, 0x08000000,
                    IntPtr.Zero, null, ref start, out child)) throw new System.ComponentModel.Win32Exception();
        CloseHandle(child.thread);
        return new Worker(child.process, child.pid);
    }

    static bool Layer()
    {
        int owner = Process.GetCurrentProcess().Id;
        bool visible = false;
        Visit visit = (h, _) => {
            uint pid;
            const int passive = 0x80000 | 0x08000000 | 0x20;
            if (GetWindowThreadProcessId(h, out pid) != 0 && pid == owner && IsWindowVisible(h) &&
                (GetWindowLong(h, -20) & passive) == passive && (GetWindowLong(h, -16) & 0x08000000) != 0)
                visible = true;
            return true;
        };
        if (!EnumDesktopWindows(Desktop, visit, IntPtr.Zero)) throw new InvalidOperationException();
        return visible;
    }

    static int Fixture(string name)
    {
        using (var ready = EventWaitHandle.OpenExisting(@"Local\" + name + "-ready"))
        using (var cover = EventWaitHandle.OpenExisting(@"Local\" + name + "-cover"))
        using (var done = EventWaitHandle.OpenExisting(@"Local\" + name + "-done"))
        {
            var options = new HwndSourceParameters("SkyFall isolated visibility", 340, 130);
            options.WindowStyle = unchecked((int)0x80000000);
            options.ExtendedWindowStyle = 0x08000080;
            options.SetPosition(80, 80);
            using (var host = new HwndSource(options))
            {
                var root = new Grid();
                var target = new CheckBox { Content = "Show gridlines", Width = 200, Height = 36 };
                var tabs = new TabControl { Width = 270, Height = 44, SelectedIndex = 0 };
                tabs.Items.Add(new TabItem { Header = "Overview", Width = 112 });
                tabs.Items.Add(new TabItem { Header = "Timeline", Width = 112 });
                var radio = new RadioButton { Content = "Preview", Width = 170, Height = 24 };
                var fields = new StackPanel { Orientation = Orientation.Horizontal, Height = 32 };
                var search = new TextBox { Width = 146, Text = "synthetic query" };
                var decoy = new PasswordBox { Width = 80 };
                var second = new TextBox { Width = 92 };
                System.Windows.Automation.AutomationProperties.SetAutomationId(search, "SearchBox");
                System.Windows.Automation.AutomationProperties.SetAutomationId(decoy, "SearchBox");
                fields.Children.Add(search);
                fields.Children.Add(decoy);
                fields.Children.Add(second);
                root.Children.Add(target);
                var button = new Button { Content = "Print", Width = 160, Height = 30,
                    VerticalAlignment = System.Windows.VerticalAlignment.Bottom };
                bool pressed = false;
                button.Click += delegate { pressed = true; };
                root.Children.Add(button);
                foreach (var align in new[] { System.Windows.HorizontalAlignment.Right,
                                              System.Windows.HorizontalAlignment.Center,
                                              System.Windows.HorizontalAlignment.Left })
                {
                    var duplicate = new Button { Width = 96, Height = 29,
                        Content = align == System.Windows.HorizontalAlignment.Center ? "Settings" : "Export",
                        HorizontalAlignment = align, VerticalAlignment = System.Windows.VerticalAlignment.Top };
                    duplicate.Click += delegate { pressed = true; };
                    root.Children.Add(duplicate);
                }
                var volume = new Button { Content = "Track volume", Width = 86, Height = 29,
                    VerticalAlignment = System.Windows.VerticalAlignment.Bottom,
                    HorizontalAlignment = System.Windows.HorizontalAlignment.Left };
                volume.Click += delegate { pressed = true; };
                root.Children.Add(volume);
                host.RootVisual = root;
                if (!Isolated(name)) return 12;
                ShowWindow(host.Handle, 4);
                var clock = Stopwatch.StartNew();
                int changes = 0;
                var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                timer.Tick += delegate {
                    if (done.WaitOne(0) || clock.ElapsedMilliseconds > 28000 || !Isolated(name))
                    {
                        timer.Stop();
                        host.Dispatcher.InvokeShutdown();
                        return;
                    }
                    if (cover.WaitOne(0) && root.Children.Count == 6)
                    {
                        changes++;
                        if (changes < 3)
                            ((Button)root.Children[3]).Content = changes == 1 ? "Different" : "Settings";
                        else if (changes < 5)
                            ((Button)root.Children[2]).Content = changes == 3 ? "Setup" : "Export";
                        else if (changes <= 7)
                            target.IsChecked = changes == 6 ? (bool?)null : changes == 5;
                        else if (changes == 8 || changes == 11 || changes == 14)
                        {
                            root.Children.RemoveAt(0);
                            root.Children.Insert(0, changes == 8 ? (System.Windows.UIElement)tabs :
                                changes == 11 ? (System.Windows.UIElement)radio : target);
                        }
                        else if (changes <= 10)
                            tabs.SelectedIndex = changes == 9 ? 1 : 0;
                        else if (changes <= 13)
                            radio.IsChecked = changes == 12;
                        else if (changes == 15 || changes == 18)
                        {
                            root.Children.RemoveAt(0);
                            root.Children.Insert(0, changes == 15 ? (System.Windows.UIElement)fields : target);
                        }
                        else if (changes == 16 || changes == 17)
                        {
                            System.Windows.Automation.AutomationProperties.SetAutomationId(second,
                                changes == 16 ? "SearchField" : "Other");
                            if (changes == 17)
                                System.Windows.Automation.AutomationProperties.SetAutomationId(search, "Filter");
                        }
                        else
                            root.Children.Add(new Button { Content = "Cover" });
                        root.UpdateLayout();
                        ready.Set();
                    }
                };
                timer.Start();
                host.Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, (Action)delegate { ready.Set(); });
                Dispatcher.Run();
                return target.IsChecked == false && !pressed && search.Text == "synthetic query" ? 0 : 13;
            }
        }
    }

    static int Observe(string name)
    {
        using (var ready = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\" + name + "-ready"))
        using (var cover = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\" + name + "-cover"))
        using (var done = new EventWaitHandle(false, EventResetMode.ManualReset, @"Local\" + name + "-done"))
        using (var fixture = Start(name, "fixture"))
        {
            int stage = 20;
            try
            {
                if (!ready.WaitOne(5000) || !Isolated(name) || fixture.WaitForExit(0)) return stage;
                stage = 50;
                int tour = ControlBridge.CheckTour(fixture.Id, Layer);
                if (tour != 0) return tour;
                stage = 60;
                int position = ControlBridge.CheckPosition(fixture.Id, Layer, cover, ready);
                if (position != 0) return position;
                stage = 71;
                int shorthand = ControlBridge.CheckShort(fixture.Id, Layer, cover, ready);
                if (shorthand != 0) return shorthand;
                stage = 83;
                int states = ControlBridge.CheckIndicators(fixture.Id, Layer, cover, ready);
                if (states != 0) return states;
                stage = 21;
                var app = new ViewBridge(fixture.Id, 0, false);
                var output = new StringWriter();
                Console.SetOut(output);
                stage = 22;
                app.Respond("read");
                if (output.ToString().Trim() != "view 1 show_gridlines:0") return stage;
                stage = 23;
                app.Respond("prepare 1 show_gridlines:1");
                var timer = Stopwatch.StartNew();
                while (!Layer() && timer.ElapsedMilliseconds < 2000) Thread.Sleep(20);
                if (!Layer()) return 24;
                app.Respond("clear");
                timer.Restart();
                while (Layer() && timer.ElapsedMilliseconds < 1200) Thread.Sleep(20);
                if (Layer()) return 25;
                cover.Set();
                if (!ready.WaitOne(2000) || !Isolated(name)) return 26;
                if (!ControlBridge.CheckCover(fixture.Id)) return 58;
                stage = 27;
                app.Respond("read");
                try { app.Respond("prepare 1 show_gridlines:1"); }
                catch (InvalidOperationException e)
                {
                    if (e.Message != "hidden" || Layer()) return 28;
                    done.Set();
                    return fixture.WaitForExit(3000) && fixture.ExitCode == 0 ? 0 : 29;
                }
                return 30;
            }
            catch (Exception) { return stage; }
            finally { done.Set(); }
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        int at = args.Length == 0 ? 40 : 45;
        try
        {
            bool ribbon = args.Length == 1 && args[0] == "--ribbon";
            if (args.Length == 0 || ribbon)
            {
                string desk = "SkyFall-" + Guid.NewGuid().ToString("N");
                // Create, read and enumerate. Never request the right to switch the input desktop.
                var handle = CreateDesktopW(desk, IntPtr.Zero, IntPtr.Zero, 0, 0x00c7, IntPtr.Zero);
                if (handle == IntPtr.Zero) return 10;
                at = 41;
                try
                {
                    if (ribbon) return RunRibbon(desk);
                    using (var worker = Start(desk, "observe"))
                        return worker.WaitForExit(31000) ? worker.ExitCode : 11;
                }
                finally { CloseDesktop(handle); }
            }
            Guid nonce;
            at = 46;
            if (args.Length != 2 || !args[0].StartsWith("SkyFall-") ||
                !Guid.TryParseExact(args[0].Substring(8), "N", out nonce) || !Isolated(args[0]) ||
                !SetProcessDpiAwarenessContext(new IntPtr(-4))) return 12;
            at = 47;
            if (args[1] == "fixture") return Fixture(args[0]);
            if (args[1] == "ribbon") return RibbonFixture(args[0]);
            if (args[1] != "observe" && args[1] != "observe-ribbon") return 14;
            int result = 15;
            var reader = new Thread(new ThreadStart(delegate {
                try { if (Isolated(args[0])) result = args[1] == "observe" ? Observe(args[0]) : ObserveRibbon(args[0]); }
                catch (Exception) { result = 16; }
            }));
            reader.SetApartmentState(ApartmentState.MTA);
            reader.Start();
            reader.Join();
            return result;
        }
        catch (Exception) { return at; }
    }
}

// Compiled only into the inactive desktop lab. The bridge and layer are production code.
sealed partial class ControlBridge
{
    static string Lookup(string label)
    {
        return "find any " + Convert.ToBase64String(Encoding.UTF8.GetBytes(label));
    }

    public static bool CheckCover(int pid)
    {
        var bridge = new ControlBridge(pid, IntPtr.Zero, true);
        return bridge.Respond(Lookup("Show gridlines")).StartsWith("found ") &&
               bridge.Respond("pin 1") == "hidden";
    }

    static bool CompletedHint(ControlBridge bridge, Func<bool> visible)
    {
        // The popup maps before the last stroke is drawn. Check both independently.
        var clock = Stopwatch.StartNew();
        while (clock.ElapsedMilliseconds < 1550)
        {
            if (!visible()) return false;
            if (bridge.Respond("showing") == "visible") return true;
            Thread.Sleep(10);
        }
        return false;
    }

    public static int CheckPosition(int pid, Func<bool> visible, EventWaitHandle change, EventWaitHandle ready)
    {
        var bridge = new ControlBridge(pid, IntPtr.Zero, true);
        if (bridge.Respond(Lookup("Export")) != "ambiguous") return 61;
        var request = "positions button " + Convert.ToBase64String(Encoding.UTF8.GetBytes("Export")) +
            " button " + Convert.ToBase64String(Encoding.UTF8.GetBytes("Settings")) + " 0";
        var reply = bridge.Respond(request).Split(' ');
        if (reply.Length != 4 || reply[0] != "positions") return 62;
        // Declaration order is right, center, left. Verify the wire metadata independently.
        int anchor = -1, left = -1, right = -1;
        for (int i = 1; i < reply.Length; i++)
        {
            var data = reply[i].Split(':');
            if (data.Length != 6 || data[0] != "button") return 63;
            int x = Int32.Parse(data[2]);
            if (data[1] == "4") anchor = x;
        }
        for (int i = 1; i < reply.Length; i++)
        {
            var data = reply[i].Split(':');
            if (data[1] != "2") continue;
            if (Int32.Parse(data[2]) < anchor) left = i-1; else right = i-1;
        }
        if (left < 0 || right < 0 || bridge.Respond("bind " + right) != "bound" ||
            bridge.pending.rect.X <= anchor || bridge.Respond("show ring") != "scheduled") return 64;
        var timer = Stopwatch.StartNew();
        while (!visible() && timer.ElapsedMilliseconds < 1400) Thread.Sleep(15);
        if (!CompletedHint(bridge, visible)) return 65;
        bridge.Respond("clear");
        timer.Restart();
        while (visible() && timer.ElapsedMilliseconds < 800) Thread.Sleep(10);
        if (visible() || bridge.Respond(request).Split(' ').Length != 4 ||
            bridge.Respond("bind " + left) != "bound" || bridge.pending.rect.X >= anchor ||
            bridge.Respond("show arrow") != "scheduled") return 66;
        timer.Restart();
        while (!visible() && timer.ElapsedMilliseconds < 1400) Thread.Sleep(15);
        if (!visible()) return 67;
        change.Set();
        if (!ready.WaitOne(1500)) return 68;
        timer.Restart();
        while (visible() && timer.ElapsedMilliseconds < 1200) Thread.Sleep(10);
        if (visible() || bridge.Respond(request).Split(' ').Length != 3) return 69;
        change.Set();
        return ready.WaitOne(1500) ? 0 : 70;
    }

    public static int CheckShort(int pid, Func<bool> visible, EventWaitHandle change, EventWaitHandle ready)
    {
        var bridge = new ControlBridge(pid, IntPtr.Zero, true);
        Func<string, string, string> lookup = (kind, text) => {
            var request = kind + " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(text));
            return bridge.Respond("hint " + request);
        };
        if (!ShortMatch("HSL", "HUE SATURATION LIGHTNESS") || !ShortMatch("PALE", "COLOR PALETTE") ||
            ShortMatch("SET", "RESET") || ShortMatch("ALLOW", "ALLOW ACCESS") ||
            ShortMatch("CRED", "CREDENTIALS") || ShortMatch("SET", "SECRET SETTINGS")) return 72;
        if (!ShortMatch("DAKR GREEN", "DARK GREEN") || !ShortMatch("ARHCIVE MESSAGE", "ARCHIVE MESSAGE") ||
            ShortMatch("TRCAK VLOUME", "TRACK VOLUME") || ShortMatch("MUTE LEFT", "MUTE RIGHT") ||
            ShortMatch("TRAK", "TRACK") || ShortMatch("TRAK VOLUME", "TRACK VOLUME DOWN")) return 79;
        Func<string, string> encoded = s => Convert.ToBase64String(Encoding.ASCII.GetBytes(s));
        string phrase = encoded("volume of this track") + " " + encoded("track volume");
        if (bridge.Respond("hint checkbox " + phrase) != "missing" ||
            bridge.Respond("hint any " + encoded("x test") + " " + encoded("secret settings")) != "stale" ||
            bridge.Respond("hint any " + encoded("x test") + " " + encoded("Export")) != "ambiguous" ||
            lookup("button", "Track Voume") != "possible" || bridge.pending.name != "TRACK VOLUME" ||
            bridge.Respond("hint any " + phrase) != "possible button" ||
            bridge.pending.name != "TRACK VOLUME" || bridge.Respond("show ring") != "scheduled") return 80;
        var wait = Stopwatch.StartNew();
        while (!visible() && wait.ElapsedMilliseconds < 1200) Thread.Sleep(10);
        if (!CompletedHint(bridge, visible)) return 81;
        bridge.Respond("clear");
        wait.Restart();
        while (visible() && wait.ElapsedMilliseconds < 1200) Thread.Sleep(10);
        if (visible()) return 82;
        if (!lookup("button", "Settings").StartsWith("found button ") ||
            lookup("button", "Setings") != "possible" || lookup("button", "Export") != "ambiguous" ||
            lookup("button", "Exp") != "ambiguous" || lookup("button", "Gri") != "missing" ||
            lookup("checkbox", "Gri") != "possible" || bridge.pending.name != "SHOW GRIDLINES" ||
            lookup("button", "Setitngs") != "possible" || bridge.pending.name != "SETTINGS") return 73;
        if (lookup("button", "Set") != "possible" || bridge.Respond("show pen") != "scheduled") return 74;
        var timer = Stopwatch.StartNew();
        while (!visible() && timer.ElapsedMilliseconds < 1400) Thread.Sleep(10);
        if (!CompletedHint(bridge, visible)) return 75;
        change.Set();
        if (!ready.WaitOne(1500)) return 76;
        timer.Restart();
        while (visible() && timer.ElapsedMilliseconds < 1200) Thread.Sleep(10);
        if (visible() || lookup("button", "Set") != "ambiguous") return 77;
        change.Set();
        return ready.WaitOne(1500) && lookup("button", "Set") == "possible" ? 0 : 78;
    }

    string lastHint;
    partial void ObserveHint(string caption) { lastHint = caption; }

    public static int CheckIndicators(int pid, Func<bool> visible, EventWaitHandle change, EventWaitHandle ready)
    {
        var bridge = new ControlBridge(pid, IntPtr.Zero, true);
        if (Describe("button", "PRIVATE DOCUMENT", false, false, null, null) != "Button" ||
            Describe("button", "PRINT", false, true, null, null) != "Possible button" ||
            Describe("button", "PRINT", false, false, null, null) != "Print button") return 84;
        Func<bool> changeFixture = () => { change.Set(); return ready.WaitOne(1500); };
        foreach (var item in new[] {
            new { name = "Show gridlines", kind = "checkbox", states = new[] { "Unchecked", "Checked", "Mixed" } },
            new { name = "Timeline", kind = "tab", states = new[] { "Not selected", "Selected" } },
            new { name = "Preview", kind = "radio", states = new[] { "Not selected", "Selected" } }
        })
        {
            foreach (var state in item.states)
            {
                if (!bridge.Respond(Lookup(item.name)).StartsWith("found " + item.kind + " ")) return 85;
                if (bridge.Respond("show ring") != "scheduled") return 90;
                string role = item.kind == "radio" ? "radio button" : item.kind;
                if (bridge.lastHint != item.name + " " + role + "\n" + state) return 91;
                var mapped = Stopwatch.StartNew();
                while (!visible() && mapped.ElapsedMilliseconds < 1200) Thread.Sleep(10);
                if (!CompletedHint(bridge, visible)) return 86;
                bridge.Respond("clear");
                mapped.Restart();
                while (visible() && mapped.ElapsedMilliseconds < 800) Thread.Sleep(5);
                string request = Lookup(item.name).Replace("find any ", "find " + item.kind + " ");
                string goal = item.kind == "checkbox" ? "checked" : "selected";
                string answer = state == "Mixed" ? "Partly checked." : state == "Checked" ? "Yes, it's checked." :
                    state == "Unchecked" ? "No, it's unchecked." :
                    state == "Selected" ? "Yes, it's selected." : "No, it's not selected.";
                if (visible() || !bridge.Respond(request).StartsWith("found " + item.kind + " ") ||
                    bridge.Respond("explain ring " + goal) != "scheduled " + state ||
                    bridge.lastHint != item.name + " " + role + "\n" + answer) return 98;
                mapped.Restart();
                while (!visible() && mapped.ElapsedMilliseconds < 1200) Thread.Sleep(10);
                if (!CompletedHint(bridge, visible)) return 99;
                var clock = Stopwatch.StartNew();
                if (!changeFixture()) return 87;
                while ((visible() || bridge.Respond("showing") == "visible") && clock.ElapsedMilliseconds < 500)
                    Thread.Sleep(5);
                if (clock.ElapsedMilliseconds >= 500) return 88;
            }
            if (!changeFixture()) return 92;
        }
        if (!changeFixture() || bridge.Respond("searchbox") != "found searchbox -") return 93;
        if (bridge.Respond("show ring") != "scheduled" || bridge.lastHint != "Search box") return 94;
        var searchClock = Stopwatch.StartNew();
        while (!visible() && searchClock.ElapsedMilliseconds < 1200) Thread.Sleep(10);
        if (!CompletedHint(bridge, visible) || !changeFixture()) return 95;
        searchClock.Restart();
        while (visible() && searchClock.ElapsedMilliseconds < 800) Thread.Sleep(10);
        if (visible() || bridge.Respond("searchbox") != "ambiguous") return 96;
        if (!changeFixture() || bridge.Respond("searchbox") != "missing" ||
            bridge.Respond("show ring") == "scheduled" || !changeFixture()) return 97;
        return 0;
    }

    public static int CheckTour(int pid, Func<bool> visible)
    {
        var bridge = new ControlBridge(pid, IntPtr.Zero, true);
        var key = Guid.NewGuid().ToString("N");
        using (var stop = new EventWaitHandle(false, EventResetMode.ManualReset, @"Local\SkyFall-" + key))
        {
            if (!bridge.Respond(Lookup("Show gridlines")).StartsWith("found checkbox ") ||
                bridge.Respond("pin 1") != "ready") return 51;
            if (!bridge.Respond(Lookup("Print")).StartsWith("found button ") ||
                bridge.Respond("pin 2 ai") != "ready" || !bridge.route[1].inferred) return 52;
            foreach (var step in new[] { "1 2 ring ", "2 2 arrow " })
            {
                if (bridge.Respond("step " + step + key) != "scheduled") return 53;
                if (bridge.lastHint != (step[0] == '1' ? "Step 1 of 2\nShow gridlines checkbox · Unchecked"
                                                       : "Step 2 of 2\nAI suggestion · button")) return 89;
                var timer = Stopwatch.StartNew();
                while (bridge.Respond("showing") != "visible" && timer.ElapsedMilliseconds < 1800) Thread.Sleep(10);
                Thread.Sleep(600);
                if (bridge.Respond("showing") != "visible" || !visible()) return 54;
            }
            stop.Set();
            var clock = Stopwatch.StartNew();
            while (visible() && clock.ElapsedMilliseconds < 800) Thread.Sleep(5);
            if (visible()) return 55;
            bridge.Respond("clear");
            if (bridge.Respond("step 1 2 ring " + key) == "scheduled") return 56;
            return 0;
        }
    }
}
