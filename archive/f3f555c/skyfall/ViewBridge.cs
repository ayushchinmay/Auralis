// Reviewed changes to binary display preferences only. No mouse, keystrokes or InvokePattern.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

sealed class ViewBridge
{
    [StructLayout(LayoutKind.Sequential)] struct InputInfo { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref InputInfo value);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window, uint flags);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("advapi32.dll")] static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);
    [DllImport("advapi32.dll")] static extern bool GetTokenInformation(IntPtr token, int type,
        out uint value, int size, out int returned);

    static readonly HashSet<string> Allowed = new HashSet<string> {
        "grid", "gridlines", "grid lines", "ruler", "rulers", "guides", "line numbers",
        "status bar", "word wrap", "wrap text", "toolbar", "sidebar", "side bar",
        "navigation pane", "minimap", "syntax highlighting", "whitespace", "white space",
        "column headings", "row headings", "page breaks", "scroll bars"
    };
    static readonly ControlType[] Exclude = { ControlType.Edit, ControlType.ComboBox, ControlType.Text,
        ControlType.Spinner, ControlType.Slider, ControlType.Image, ControlType.Document,
        ControlType.Hyperlink, ControlType.Button, ControlType.DataGrid, ControlType.List };
    readonly Process app;
    readonly IntPtr window;
    readonly long birth;
    readonly bool writable;
    readonly Stopwatch clock = new Stopwatch();
    readonly CacheRequest cache = new CacheRequest { TreeScope = TreeScope.Element };
    int layout, next, generation;
    HintDismissal activeHint;
    Item[] snapshot;
    string[] plan;
    string approval;

    sealed class Item
    {
        public string key, page;
        public int[] id;
        public Rectangle box;
        public bool on;
        public AutomationElement element;
        public TogglePattern toggle;

        public bool Same(Item other)
        {
            return key == other.key && page == other.page && box == other.box && id.SequenceEqual(other.id);
        }
    }

    static void Require(bool ok, string code)
    {
        if (!ok) throw new InvalidOperationException(code);
    }

    // Product and fixture builds both reject elevated and different-user targets.
    static void CheckUser(int pid)
    {
        const uint QueryLimitedInformation = 0x1000, TokenQuery = 8;
        const int TokenElevation = 20;
        IntPtr process = OpenProcess(QueryLimitedInformation, false, pid);
        Require(process != IntPtr.Zero, "window");
        try
        {
            IntPtr token;
            Require(OpenProcessToken(process, TokenQuery, out token), "window");
            try
            {
                uint elevated;
                int returned;
                Require(GetTokenInformation(token, TokenElevation, out elevated, 4, out returned) &&
                    returned == 4 && elevated == 0, "window");
                using (var owner = new WindowsIdentity(token))
                using (var caller = WindowsIdentity.GetCurrent())
                    Require(caller.User != null && caller.User.Equals(owner.User), "window");
            }
            finally { CloseHandle(token); }
        }
        finally { CloseHandle(process); }
    }

    internal ViewBridge(int pid, long handle, bool apply)
    {
        writable = apply;
        app = Process.GetProcessById(pid);
        birth = app.StartTime.Ticks;
        window = app.MainWindowHandle;
        Require(window != IntPtr.Zero && (handle == 0 || window.ToInt64() == handle) &&
                app.SessionId == Process.GetCurrentProcess().SessionId, "window");
        CheckUser(pid);
#if VIEW_LAB
        Require(app.MainModule.FileName == Process.GetCurrentProcess().MainModule.FileName, "window");
#endif
        Owner();
        foreach (var prop in new[] { AutomationElement.ControlTypeProperty,
            AutomationElement.ProcessIdProperty, AutomationElement.IsEnabledProperty,
            AutomationElement.IsPasswordProperty, AutomationElement.IsOffscreenProperty })
            cache.Add(prop);
    }

    void Owner()
    {
        uint pid;
        app.Refresh();
        Require(!app.HasExited && app.StartTime.Ticks == birth && app.MainWindowHandle == window &&
            GetWindowThreadProcessId(window, out pid) != 0 && pid == app.Id && IsWindowVisible(window)
            && IsWindowEnabled(window) && !IsIconic(window), "window");
#if VIEW_LAB
        Require(ViewFixture.Outside(window) && GetForegroundWindow() != window, "window");
#endif
    }

    bool Owned(int x, int y)
    {
        uint pid;
        IntPtr child = WindowFromPoint(new Point(x, y));
        return child != IntPtr.Zero && GetAncestor(child, 2) == window &&
            GetWindowThreadProcessId(child, out pid) != 0 && pid == app.Id;
    }

    bool Visible(Rectangle b)
    {
#if VIEW_LAB
        return ViewFixture.Outside(window) && b.Right < SystemInformation.VirtualScreen.Left;
#else
        return Screen.FromRectangle(b).Bounds.Contains(b) && Owned(b.Left + 2, b.Top + 2) &&
            Owned(b.Left + 2, b.Bottom - 3) && Owned(b.Right - 3, b.Top + 2) &&
            Owned(b.Right - 3, b.Bottom - 3) && Owned(b.Left + b.Width / 2, b.Top + b.Height / 2);
#endif
    }

    bool HitTest(Item item)
    {
        var b = item.box;
        if (!Visible(b)) return false;
#if VIEW_LAB
        return true;  // Outside the entire desktop, no screen hit is possible.
#else
        // A different pane in the same window can cover a checkbox without changing its bounds.
        var hit = AutomationElement.FromPoint(new System.Windows.Point(
            b.Left + b.Width / 2, b.Top + b.Height / 2));
        for (int level = 0; level < 4 && hit != null; ++level)
        {
            if (hit.Current.ProcessId != app.Id || hit.Current.IsPassword) return false;
            if (hit.GetRuntimeId().SequenceEqual(item.id)) return true;
            hit = TreeWalker.ControlViewWalker.GetParent(hit);
        }
        return false;
#endif
    }

    static string Fingerprint(string text)
    {
        using (var hash = System.Security.Cryptography.SHA256.Create())
            return Convert.ToBase64String(hash.ComputeHash(System.Text.Encoding.UTF8.GetBytes(text)));
    }

    string SelectedPage(AutomationElement node)
    {
        // Match the tab bridge's proof. Recheck it at preview, apply, undo and replay.
        for (int depth = 0; depth < 32; ++depth)
        {
            node = TreeWalker.ControlViewWalker.GetParent(node);
            Require(node != null && node.Current.ProcessId == app.Id && !node.Current.IsPassword, "stale");
            if (node.Current.ControlType != ControlType.TabItem) continue;
            object pattern;
            Require(node.Current.IsEnabled && !node.Current.IsOffscreen &&
                    !node.TryGetCurrentPattern(ValuePattern.Pattern, out pattern) &&
                    !node.TryGetCurrentPattern(TextPattern.Pattern, out pattern) &&
                    ((SelectionItemPattern)node.GetCurrentPattern(SelectionItemPattern.Pattern)).Current.IsSelected,
                    "stale");
            return String.Join(",", node.GetRuntimeId()) + "|" + Fingerprint(node.Current.Name);
        }
        throw new InvalidOperationException("stale");
    }

    Item Inspect(AutomationElement node, bool nested)
    {
        object raw;
        if (node.Current.ProcessId != app.Id || node.Current.ControlType != ControlType.CheckBox ||
            !node.Current.IsEnabled || node.Current.IsOffscreen ||
            !Object.Equals(node.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty, true), false) ||
            node.TryGetCurrentPattern(ValuePattern.Pattern, out raw) ||
            node.TryGetCurrentPattern(TextPattern.Pattern, out raw) ||
            !node.TryGetCurrentPattern(TogglePattern.Pattern, out raw)) return null;
        var toggle = (TogglePattern)raw;
        var state = toggle.Current.ToggleState;
        if (state != ToggleState.Off && state != ToggleState.On) return null;
        string name = (node.Current.Name ?? "").ToLowerInvariant();
        if (name.Length > 40 || !Allowed.Contains(Regex.Replace(name, @"\A(show|display|enable) ", "")))
            return null;
        var r = node.Current.BoundingRectangle;
        var id = node.GetRuntimeId();
        Require(!r.IsEmpty && r.Width >= 8 && r.Width <= 1600 && r.Height >= 8 && r.Height <= 260 &&
            Math.Abs(r.X) < 100000 && Math.Abs(r.Y) < 100000 && id != null && id.Length > 0, "control");
        return new Item { page = nested ? SelectedPage(node) : null, key = name.Replace(' ', '_'), element = node, toggle = toggle, id = id,
            box = new Rectangle((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height), on = state == ToggleState.On };
    }

    Item[] Scan()
    {
        Owner();
        var timer = Stopwatch.StartNew();
        var root = AutomationElement.FromHandle(window);
        Require(root.Current.ProcessId == app.Id && !root.Current.IsPassword && root.Current.IsEnabled, "window");
        var items = new List<Item>();
        var pending = new Queue<Tuple<AutomationElement,bool>>();
        pending.Enqueue(Tuple.Create(root,false));
        int remaining = 1200;
        using (cache.Activate())
        {
            while (pending.Count > 0)
            {
                Require(timer.ElapsedMilliseconds < 3200, "budget");
                var parent = pending.Dequeue();
                var children = parent.Item1.FindAll(TreeScope.Children, Automation.ControlViewCondition);
                remaining -= children.Count;
                Require(remaining >= 0, "budget");
                foreach (AutomationElement node in children)
                {
                    Require(timer.ElapsedMilliseconds < 3200, "budget");
                    var meta = node.Cached;
                    if (meta.ProcessId != app.Id || !meta.IsEnabled || meta.IsPassword ||
                        Exclude.Contains(meta.ControlType)) continue;
                    if (meta.ControlType != ControlType.CheckBox)
                    {
                        pending.Enqueue(Tuple.Create(node, parent.Item2 || meta.ControlType == ControlType.TabItem));
                        continue;
                    }
                    if (meta.IsOffscreen) continue;
                    var hit = Inspect(node, parent.Item2);
                    if (hit == null) continue;
                    Require(!items.Any(x => x.key == hit.key || x.id.SequenceEqual(hit.id)), "ambiguous");
                    items.Add(hit);
                    Require(items.Count <= 24, "budget");
                }
            }
        }
        Owner();
        Require(items.Count > 0, "missing");
        return items.ToArray();
    }

    bool SameLayout(Item[] items)
    {
        return snapshot != null && items.Length == snapshot.Length &&
               items.Select((item, i) => item.Same(snapshot[i])).All(x => x);
    }

    Item[] Validate()
    {
        var items = Scan();
        Require(SameLayout(items) && items.Select(x => x.on).SequenceEqual(snapshot.Select(x => x.on)), "stale");
        return items;
    }

    void Clear()
    {
        DismissPreview();
        plan = null;
        next = 0;
        approval = null;
        clock.Reset();
    }

    void DismissPreview()
    {
        Interlocked.Increment(ref generation);
        if (activeHint != null) activeHint.Cancel();
        activeHint = null;
    }

    void Mark(Item item, int count)
    {
#if !VIEW_LAB
        int version = Volatile.Read(ref generation);
        Rectangle b = item.box;
        var screen = Screen.FromRectangle(b).Bounds;
        var ink = Ink.ForControl("ring", b, screen, count == 1 ? "Preview" : "Preview   1 / " + count);
        var dismissal = activeHint = new HintDismissal();
        var worker = new Thread(new ThreadStart(delegate {
            try
            {
                Func<bool> valid = () => Volatile.Read(ref generation) == version && Visible(b);
                if (!valid()) return;
                using (var layer = InkLayer.Present(ink, screen, 1.1f, 3200, valid, dismissal: dismissal))
                {
                    if (layer.IsDisposed) return;
                    layer.FormClosed += delegate { Application.ExitThread(); };
                    Application.Run();
                }
            }
            catch (Exception) { }
        })) { IsBackground = true };
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
#endif
    }

    void Prepare(string[] args)
    {
        Require(snapshot != null && args.Length >= 3 && args.Length <= 6 && args[1] == layout.ToString(), "request");
        Clear();
        var items = Validate();
        var keys = new List<string>();
        foreach (string value in args.Skip(2))
        {
            var hit = items.SingleOrDefault(x => value == x.key + (x.on ? ":0" : ":1"));
            Require(hit != null && !keys.Contains(hit.key), "request");
            Require(HitTest(hit), "hidden");
            keys.Add(hit.key);
        }
        plan = keys.ToArray();
        clock.Restart();
        Mark(items.Single(x => x.key == plan[0]), plan.Length);
        Console.WriteLine("prepared " + plan.Length);
    }

    static void Guard(EventWaitHandle stop, uint timestamp, long focus)
    {
        var input = new InputInfo { size = (uint)Marshal.SizeOf(typeof(InputInfo)) };
        Require(GetLastInputInfo(ref input) && input.tick == timestamp &&
            GetForegroundWindow().ToInt64() == focus && !stop.WaitOne(0), "cancelled");
    }

    void Step(string[] args)
    {
        Guid token;
        uint tick;
        long focus;
        Require(writable && plan != null && next < plan.Length && args.Length == 5 &&
            args[4] == next.ToString() && Guid.TryParseExact(args[1], "N", out token), "stale");
        Require(UInt32.TryParse(args[2], out tick), "request");
        Require(Int64.TryParse(args[3], out focus) && focus > 0, "request");
        string grant = String.Join(" ", args.Skip(1).Take(3));
        if (next == 0) approval = grant;
        Require(grant == approval, "stale");
        DismissPreview();
        using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + args[1], EventWaitHandleRights.Synchronize))
        {
            Guard(stop, tick, focus);
            var items = Validate();
            var selected = items.Single(x => x.key == plan[next]);
            Require(HitTest(selected), "hidden");
            var fresh = Inspect(selected.element, selected.page != null);
            Require(fresh != null && fresh.Same(selected) && selected.on == fresh.on, "stale");
            Owner();
            Require(Visible(fresh.box), "hidden");
            Require(clock.ElapsedMilliseconds < 30000, "expired");
            Guard(stop, tick, focus);
            fresh.toggle.Toggle();
            // No retries of Toggle. Verify the full set, including untouched controls.
            var wait = Stopwatch.StartNew();
            do
            {
                var after = Scan();
                Require(SameLayout(after), "postcondition");
                bool correct = true;
                for (int i = 0; i < after.Length; ++i)
                {
                    bool requested = after[i].key == selected.key;
                    if (requested) correct = after[i].on != selected.on;
                    else Require(after[i].on == snapshot[i].on, "postcondition");
                }
                if (correct)
                {
                    snapshot = after;
                    ++next;
                    Console.WriteLine("verified " + next);
                    if (next == plan.Length) Clear();
                    return;
                }
                Thread.Sleep(12);
            } while (wait.ElapsedMilliseconds < 1000);
            throw new InvalidOperationException("postcondition");
        }
    }

    internal void Respond(string line)
    {
        var args = line.Split(' ');
        if (line == "read")
        {
            Clear();
            var items = Scan();
            if (!SameLayout(items)) ++layout;
            snapshot = items;
            Console.WriteLine("view " + layout + " " +
                String.Join(" ", items.Select(x => x.key + (x.on ? ":1" : ":0"))));
        }
        else if (line == "clear") { Clear(); Console.WriteLine("cleared"); }
        else if (args[0] == "bind")
        {
            Require(args.Length == 3 && plan != null && next == 0 && plan.Length == 1 &&
                    plan[0] == args[1] && clock.ElapsedMilliseconds < 30000, "stale");
            var item = Validate().Single(x => x.key == args[1]);
            Require(item.page != null && Fingerprint(String.Join(",", item.id) + "|" + item.page) == args[2], "stale");
            Console.WriteLine("bound");
        }
        else if (line == "validate" || line == "verified")
        {
            Require(snapshot != null, "stale");
            var items = Validate();
            if (line == "validate")
            {
                Require(plan != null && next == 0 && clock.ElapsedMilliseconds < 30000, "stale");
                foreach (string key in plan) Require(HitTest(items.Single(x => x.key == key)), "hidden");
            }
            Console.WriteLine("window " + window.ToInt64());
        }
        else if (args[0] == "prepare") Prepare(args);
        else if (args[0] == "step") Step(args);
        else throw new InvalidOperationException("request");
    }

    [MTAThread]
    static int Main(string[] args)
    {
        try
        {
            Require(SetProcessDpiAwarenessContext(new IntPtr(-4)), "window");
#if VIEW_LAB
            if (args.Length == 1 && args[0] == "fixture") return ViewFixture.Run();
#endif
            int pid;
            long handle;
            if (args.Length != 3 || !Int32.TryParse(args[0], out pid) || pid < 1 ||
                !Int64.TryParse(args[1], out handle) || handle < 0 ||
                (args[2] != "apply" && args[2] != "preview")) return 2;
            var client = new ViewBridge(pid, handle, args[2] == "apply");
            Console.WriteLine("ready");
            string line;
            while ((line = Console.ReadLine()) != null)
            {
                try { client.Respond(line); }
                catch (InvalidOperationException e)
                {
                    if ((line == "validate" || line == "verified") && e.Message == "stale")
                    {
                        client.Clear();
                        Console.WriteLine("changed");
                        continue;
                    }
                    if (e.Message != "cancelled") throw;
                    client.Clear();
                    Console.WriteLine("error cancelled");
                }
            }
        }
        catch (Exception error)
        {
            string[] codes = { "window", "control", "ambiguous", "missing", "budget", "stale",
                "request", "hidden", "expired", "cancelled", "postcondition" };
            Console.WriteLine("error " + (codes.Contains(error.Message) ? error.Message : "provider"));
        }
        return 0;
    }
}
