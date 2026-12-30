// A process-scoped UIA tab selector. Only an explicit seek inspects labels locally.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

sealed partial class TabBridge
{
    [StructLayout(LayoutKind.Sequential)]
    struct InputInfo { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref InputInfo value);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr handle, out uint pid);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);

    static void Require(bool valid, string reason)
    {
        if (!valid) throw new InvalidOperationException(reason);
    }

    static uint InputTick()
    {
        var info = new InputInfo { size = (uint)Marshal.SizeOf(typeof(InputInfo)) };
        Require(GetLastInputInfo(ref info), "input_unavailable");
        return info.tick;
    }

    sealed class View
    {
        public int current;
        public int[][] ids;
        public SelectionItemPattern[] selectors;
        public string[] headers;
        public string[] pixels;
        public IntPtr stripHandle;
        public IntPtr[] pageHosts;
        public AutomationElement page;
        public AutomationElement[] items;
        public int namedTab;
        public bool SameTabs(View other)
        {
            return ids.Length == other.ids.Length &&
                (headers == null || (other.headers != null && headers.SequenceEqual(other.headers))) &&
                ids.Zip(other.ids, (x,y) => x.SequenceEqual(y)).All(equal => equal);
        }
    }

    readonly Process app;
    readonly IntPtr window;
    readonly long started;
    readonly bool canSelect;
    readonly IntPtr expectedHandle;
    View pending;
    View undo;
    int undoIndex;
    uint lastInput;
    IntPtr foreground;
    bool pixelCoordinates;
    volatile int guideVersion;
    HintDismissal activeHint;
    string walkKey, walkPath;
    int walkNext, walkStart;
    View completedStart, walkOrigin, verified;
    string completedPath;

    void EndWalk()
    {
        walkKey = walkPath = null;
        walkOrigin = null;
        walkNext = walkStart = 0;
        pending = null;
    }

    TabBridge(int pid, bool apply, IntPtr handle)
    {
        app = Process.GetProcessById(pid);
        window = app.MainWindowHandle;
        started = app.StartTime.Ticks;
        canSelect = apply;
        expectedHandle = handle;
        Require(window != IntPtr.Zero && app.SessionId == Process.GetCurrentProcess().SessionId, "window");
        Require(expectedHandle == IntPtr.Zero || window == expectedHandle, "window");
    }

    void CheckOwner()
    {
        uint pid;
        app.Refresh();
        Require(!app.HasExited && app.StartTime.Ticks == started && app.MainWindowHandle == window &&
                GetWindowThreadProcessId(window, out pid) != 0 && pid == app.Id, "stale");
    }

    static bool NoPattern(AutomationElement item, AutomationProperty property, AutomationPattern pattern)
    {
        object supported = item.GetCachedPropertyValue(property, true);
        if (supported != AutomationElement.NotSupported) return Object.Equals(supported, false);
        object ignored;
        return !item.TryGetCurrentPattern(pattern, out ignored);
    }

    View Read(bool inspectHeaders = false, string label = null, View painted = null, EventWaitHandle stop = null,
              bool offerOnly = false)
    {
        CheckOwner();
        var root = AutomationElement.FromHandle(window);
        Require(root.Current.ProcessId == app.Id, "owner");
        // Some native owner-drawn tabs are present only in the raw tree.
        // Count the whole tree so a second strip still invalidates the pick.
        AutomationElementCollection strips;
        var raw = new CacheRequest { TreeScope = TreeScope.Element, TreeFilter = Automation.RawViewCondition };
        using (raw.Activate())
            strips = root.FindAll(TreeScope.Subtree,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Tab));
        Require(strips.Count == 1, "ambiguous_strip");
        var strip = strips[0];
        Require(strip.Current.ProcessId == app.Id && strip.Current.IsEnabled, "owner");
        if (inspectHeaders) CheckStrip(root, strip);
        var selection = (SelectionPattern)strip.GetCurrentPattern(SelectionPattern.Pattern);
        Require(!selection.Current.CanSelectMultiple, "multi_select");
        // Each Read gets a new cache. Batch property transfers across the process boundary
        // without retaining any tab metadata beyond this observation.
        var cache = new CacheRequest { TreeScope = TreeScope.Element, TreeFilter = Automation.RawViewCondition };
        cache.Add(AutomationElement.RuntimeIdProperty);
        cache.Add(AutomationElement.ProcessIdProperty);
        cache.Add(AutomationElement.IsEnabledProperty);
        cache.Add(AutomationElement.ControlTypeProperty);
        cache.Add(AutomationElement.IsPasswordProperty);
        cache.Add(AutomationElement.IsValuePatternAvailableProperty);
        cache.Add(AutomationElement.IsTextPatternAvailableProperty);
        if (inspectHeaders)
        {
            cache.Add(AutomationElement.IsOffscreenProperty);
            cache.Add(AutomationElement.BoundingRectangleProperty);
        }
        cache.Add(SelectionItemPattern.Pattern);
        cache.Add(SelectionItemPattern.IsSelectedProperty);
        cache.Add(SelectionItemPattern.SelectionContainerProperty);
        AutomationElementCollection items;
        using (cache.Activate())
            items = strip.FindAll(TreeScope.Children,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.TabItem));
        Require(items.Count >= 1 && items.Count <= 64, "count");
        var view = new View {
            ids = new int[items.Count + 1][], selectors = new SelectionItemPattern[items.Count]
        };
        if (inspectHeaders) {
            view.headers = new string[items.Count];
            view.items = new AutomationElement[items.Count];
        }
        view.ids[items.Count] = strip.GetRuntimeId();
        for (int i = 0; i < items.Count; i++)
        {
            var item = items[i];
            Require(item.Cached.ProcessId == app.Id && item.Cached.IsEnabled &&
                item.Cached.ControlType == ControlType.TabItem, "unverified");
            object flag = item.GetCachedPropertyValue(AutomationElement.IsPasswordProperty, true);
            // Only non-editable selection items are allowed, even if a provider omits IsPassword.
            Require((Object.Equals(flag, false) || flag == AutomationElement.NotSupported) &&
                    NoPattern(item, AutomationElement.IsValuePatternAvailableProperty, ValuePattern.Pattern) &&
                    NoPattern(item, AutomationElement.IsTextPatternAvailableProperty, TextPattern.Pattern), "protected");
            view.ids[i] = (int[])item.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
            Require(view.ids[i].Length > 0 && !view.ids.Take(i).Any(id => id.SequenceEqual(view.ids[i])), "identity");
            var selector = (SelectionItemPattern)item.GetCachedPattern(SelectionItemPattern.Pattern);
            Require(selector.Cached.SelectionContainer.GetRuntimeId().SequenceEqual(view.ids[items.Count]), "owner");
            if (inspectHeaders) {
                InspectHeader(view, item, i, label, painted != null);
                view.items[i] = item;
            }
            if (selector.Cached.IsSelected)
            {
                Require(view.current == 0, "multi_select");
                view.current = i + 1;
                if (inspectHeaders) view.page = item;
            }
            view.selectors[i] = selector;
        }
        Require(view.current != 0, "selection");
        if (painted != null && view.headers.Any(h => h == null))
            ReadPainted(strip, view, painted, label, stop, offerOnly);
        if (painted != null && painted.pageHosts != null)
            BindPaintedPage(view, painted.pageHosts);
        return view;
    }

    bool OwnedPixel(int x, int y)
    {
        uint pid;
        return GetWindowThreadProcessId(WindowFromPoint(new Point(x, y)), out pid) != 0 && pid == app.Id;
    }

    bool Highlight(int index, string tool)
    {
        if (!pixelCoordinates) return false;
        var item = pending.selectors[index - 1];
        AutomationElementCollection children;
        var raw = new CacheRequest { TreeScope = TreeScope.Element, TreeFilter = Automation.RawViewCondition };
        using (raw.Activate())
            children = item.Current.SelectionContainer.FindAll(TreeScope.Children,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.TabItem));
        if (children.Count != pending.selectors.Length) return false;
        var target = children[index - 1];
        if (target.Current.ProcessId != app.Id || !target.GetRuntimeId().SequenceEqual(pending.ids[index - 1]) ||
            target.Current.IsOffscreen) return false;
        var rect = target.Current.BoundingRectangle;
        if (rect.IsEmpty || !(rect.Width >= 14 && rect.Width <= 1200 && rect.Height >= 12 && rect.Height <= 200))
            return false;
        var box = new Rectangle((int)rect.Left, (int)rect.Top, (int)rect.Width, (int)rect.Height);
        if (!SystemInformation.VirtualScreen.Contains(box)) return false;
        // The helper never takes coordinates from the caller. Suppress if a sampled point is covered.
        Func<bool> visible = () => OwnedPixel(box.Left + 2, box.Top + 2) &&
            OwnedPixel(box.Right - 3, box.Top + 2) && OwnedPixel(box.Left + 2, box.Bottom - 3) &&
            OwnedPixel(box.Right - 3, box.Bottom - 3) && OwnedPixel(box.Left + box.Width/2, box.Top + box.Height/2);
        if (!visible()) return false;
        int version = ++guideVersion;
        var screen = Screen.FromRectangle(box).Bounds;
        if (!screen.Contains(box)) return false;
        var ink = Ink.ForTab(tool, box, screen, index);
        var dismissal = activeHint = new HintDismissal();
        var thread = new Thread(new ThreadStart(delegate {
            try
            {
                if (version != guideVersion || !visible()) return;
                using (var layer = InkLayer.Present(ink, screen, 1.1f, 3600,
                    () => version == guideVersion && visible(), dismissal: dismissal))
                {
                    if (!layer.IsDisposed)
                    {
                        layer.FormClosed += delegate { Application.ExitThread(); };
                        Application.Run();
                    }
                }
            }
            catch (Exception) { /* An optional drawing failure must never trigger selection. */ }
        })) { IsBackground = true };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        return true;
    }

    void Respond(string command)
    {
        ++guideVersion;
        if (activeHint != null) activeHint.Cancel();
        activeHint = null;
        if (command == "clear") { EndWalk(); Console.WriteLine("cleared"); return; }
        if (command == "validate" || command == "validate undo" || command == "verified")
        {
            var expected = command == "verified" ? verified : pending;
            var source = command == "validate undo" ? undo : expected;
            var observed = Read((expected != null && expected.headers != null) ||
                                (source != null && source.headers != null), painted:
                                source != null && source.pixels != null ? source : null);
            Require(expected != null && expected.SameTabs(observed) && expected.current == observed.current, "stale");
            if (command == "validate undo")
                Require(undo != null && undo.SameTabs(observed) && undo.current == observed.current, "stale");
            Console.WriteLine("window " + window.ToInt64());
            return;
        }
        if (command.StartsWith("guard ", StringComparison.Ordinal))
        {
            Guarded(command);
            return;
        }
        if (command.StartsWith("replay ", StringComparison.Ordinal))
        {
            EndWalk();
            var current = Read();
            Require(completedStart != null && completedPath == command.Substring(7) &&
                current.SameTabs(completedStart) && current.current == completedStart.current, "replay_stale");
            pending = current;
            Console.WriteLine("view {0} {1}", current.selectors.Length, current.current);
            return;
        }
        if (walkKey != null) EndWalk();
        if (command == "read")
        {
            lastInput = InputTick();
            foreground = GetForegroundWindow();
            pending = Read();
            Console.WriteLine("view {0} {1}", pending.selectors.Length, pending.current);
            return;
        }
        if (command.StartsWith("seek ", StringComparison.Ordinal))
        {
            try { Seek(command); }
            catch (Exception error)
            {
                // Refuse this request without losing a verified stop/undo or
                // replacing its refusal with a later helper shutdown error.
                EndWalk();
                verified = null;
                Console.WriteLine("error " + ErrorCode(error));
            }
            return;
        }
        int target;
        if (command.StartsWith("highlight "))
        {
            Require(pending != null, "stale");
            var args = command.Split(' ');
            Require(args.Length == 3, "range");
            Require(Int32.TryParse(args[1], out target) &&
                    target >= 1 && target <= pending.selectors.Length, "range");
            CheckOwner();
            Console.WriteLine(Highlight(target, args[2]) ? "scheduled" : "skipped");
            return;
        }
        Require(canSelect && pending != null, "disabled");
        var prior = pending;
        pending = null;
        if (command.StartsWith("confirm "))
        {
            // Preserve the input boundary from the panel click even if a worker was busy.
            var parts = command.Split(new char[] { ' ' }, 4);
            long approvedWindow;
            Require(parts.Length == 4, "input_unavailable");
            Require(UInt32.TryParse(parts[1], out lastInput), "input_unavailable");
            Require(Int64.TryParse(parts[2], out approvedWindow), "input_unavailable");
            foreground = new IntPtr(approvedWindow);
            Require(GetForegroundWindow() == foreground && InputTick() == lastInput, "cancelled");
            command = parts[3];
        }
        Select(command, prior, null, false, false);
    }

    void Guarded(string command)
    {
        // Bind each successive request to the approved list, the original input boundary,
        // and the last independently verified UIA result. No unattended native loop.
        var fields = command.Split(' ');
        Guid token;
        long handle;
        uint tick;
        int index;
        Require(canSelect && pending != null && fields.Length == 6, "stale");
        Require(Guid.TryParseExact(fields[1], "N", out token), "input_unavailable");
        Require(UInt32.TryParse(fields[2], out tick), "input_unavailable");
        Require(Int64.TryParse(fields[3], out handle) && handle > 0, "input_unavailable");
        Require(Int32.TryParse(fields[4], out index), "range");
        var path = fields[5].Split(',');
        Require(path.Length >= 1 && path.Length <= 16 && index >= 0 && index < path.Length, "range");
        if (fields[5] != "undo")
        {
            int last = index == 0 ? pending.current : walkStart;
            foreach (string step in path)
            {
                int number;
                Require(Int32.TryParse(step, out number) && number != last && number >= 1 &&
                    number <= pending.selectors.Length, "range");
                last = number;
            }
        }
        if (index == 0)
        {
            Require(walkKey == null, "stale");
            walkStart = pending.current;
            walkOrigin = pending;
            walkPath = fields[5];
            walkKey = fields[1];
            foreground = new IntPtr(handle);
            lastInput = tick;
        }
        Require(walkNext == index && walkPath == fields[5] && walkKey == fields[1] &&
            lastInput == tick && foreground == new IntPtr(handle), "stale");
        var prior = pending;
        pending = null;
        using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + walkKey,
                                                       EventWaitHandleRights.Synchronize))
        {
            CheckInput(stop);
            Select(fields[5] == "undo" ? "undo" : "select " + path[index],
                   prior, stop, path.Length > 1, index + 1 == path.Length);
        }
    }

    void CheckInput(EventWaitHandle stop)
    {
        var active = GetForegroundWindow();
#if OFFSCREEN_FIXTURE
        // Inactive desktop only. No production binary defines this symbol.
        Require(active == IntPtr.Zero && app.ProcessName == "TabExploreFixture" &&
                (app.MainWindowTitle == "Open Computer Use painted tab lab" ||
                 app.MainWindowTitle == "Open Computer Use tab lab"), "cancelled");
        active = window;
#endif
        Require(active == foreground && InputTick() == lastInput &&
            (stop == null || !stop.WaitOne(0)), "cancelled");
    }

    // Resolve the provider before the final strip and control checks.
    // Only named navigation and its reviewed undo have inspected the full strip.
    ILegacyAccessible PrepareTab(View view, int target, EventWaitHandle stop)
    {
        if (view.headers == null || target == view.current || stop == null) return null;
        var item = view.items[target - 1];
        Require(item.Current.ControlType == ControlType.TabItem &&
                item.GetRuntimeId().SequenceEqual(view.ids[target - 1]), "stale");
        return PassiveSelection(item, window, app.Id, () => CheckInput(stop), "stale");
    }

    static void SelectTab(View fresh, int target, ILegacyAccessible selection)
    {
        // Never issue a second action after an uncertain dispatch.
        if (selection != null) selection.Select(TakeSelection);
        else fresh.selectors[target - 1].Select();
    }

    void Select(string command, View prior, EventWaitHandle stop, bool batch, bool last)
    {
        int target;
        if (command == "undo")
        {
            Require(undo != null && prior.SameTabs(undo) && prior.current == undo.current, "stale");
            if (undo.headers != null)
            {
                Require(stop != null, "disabled");
                prior = undo; // Bind the reviewed undo to every original header as well as its ID.
            }
            target = undoIndex;
        }
        else
        {
            Require(command.StartsWith("select "), "disabled");
            Require(Int32.TryParse(command.Substring(7), out target) &&
                    target >= 1 && target <= prior.selectors.Length, "range");
        }
        var age = Stopwatch.StartNew();
        var selection = PrepareTab(prior, target, stop);
        var fresh = Read(prior.headers != null, null, prior.pixels != null ? prior : null, stop);
        Require(prior.SameTabs(fresh) && fresh.current == prior.current, "stale");
        CheckOwner();
        Require(age.ElapsedMilliseconds < 5000, "cancelled");
        CheckInput(stop);
        if (target != fresh.current) SelectTab(fresh, target, selection);
        if (prior.headers != null) CheckInput(stop);
        var timer = Stopwatch.StartNew();
        do
        {
            var after = Read(prior.headers != null, null, prior.pixels != null ? prior : null, stop);
            if (prior.headers != null) CheckInput(stop);
            Require(prior.SameTabs(after), "stale_after");
            if (after.current == target)
            {
                if (command == "undo") undo = null;
                else if (target != prior.current)
                {
                    undoIndex = batch ? walkStart : prior.current;
                    undo = after.current == undoIndex ? null : after;
                }
                if (stop != null)
                {
                    verified = after;
                    if (command != "undo" && last)
                    {
                        completedStart = walkOrigin;
                        completedPath = walkPath;
                    }
                    if (last) EndWalk();
                    else { pending = after; walkNext++; }
                }
                Console.WriteLine("selected {0}", target);
                return;
            }
            Thread.Sleep(15);
        } while (timer.ElapsedMilliseconds < 750);
        throw new InvalidOperationException("postcondition");
    }

    // WPF selection updates its model without the WinForms proxy bringing the host to front.
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int mode);
    static void Fixture()
    {
        var options = new System.Windows.Interop.HwndSourceParameters("SkyFall tabs", 600, 240);
        options.WindowStyle = unchecked((int)0x80000000); // WS_POPUP, initially hidden
        options.ExtendedWindowStyle = 0x08000080; // WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        options.SetPosition(SystemInformation.VirtualScreen.Left - 1600, 0);
        using (var host = new System.Windows.Interop.HwndSource(options))
        {
            var tabs = new System.Windows.Controls.TabControl();
            for (int i = 0; i < 5; i++)
                tabs.Items.Add(new System.Windows.Controls.TabItem {
                    Header = "Example " + i, Content = new System.Windows.Controls.PasswordBox()
                });
            tabs.SelectedIndex = 0;
            int changes = 0;
            tabs.SelectionChanged += delegate { changes++; };
            host.RootVisual = tabs;
            ShowWindow(host.Handle, 4);
            var dispatcher = host.Dispatcher;
            var resume = new ManualResetEvent(false);
            dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.ApplicationIdle,
                (Action)delegate {
                    if (GetForegroundWindow() == host.Handle) { dispatcher.InvokeShutdown(); return; }
                    Console.WriteLine("ready");
                    new Thread(new ThreadStart(delegate {
                        while (true)
                        {
                            string line = Console.ReadLine();
                            if (line == null) { dispatcher.BeginInvoke((Action)dispatcher.InvokeShutdown); return; }
                            if (line == "resume") { resume.Set(); continue; }
                            if (line == "hold")
                            {
                                resume.Reset();
                                dispatcher.BeginInvoke((Action)delegate {
                                    Console.WriteLine("held");
                                    // Simulate a slow UIA provider without waiting indefinitely.
                                    resume.WaitOne(1500);
                                });
                                continue;
                            }
                            dispatcher.Invoke((Action)delegate {
                                if (line == "state")
                                    Console.WriteLine("state {0} {1}", tabs.SelectedIndex + 1, changes);
                                else if (line == "replace")
                                {
                                    tabs.Items[4] = new System.Windows.Controls.TabItem { Header = "Replacement" };
                                    Console.WriteLine("ok");
                                }
                                else Console.WriteLine("invalid");
                            });
                        }
                    })) { IsBackground = true }.Start();
                });
            System.Windows.Threading.Dispatcher.Run();
        }
    }

    static string ErrorCode(Exception error)
    {
        string[] known = { "window", "stale", "owner", "ambiguous_strip", "multi_select",
            "count", "unverified", "protected", "identity", "selection", "disabled",
            "range", "cancelled", "stale_after", "postcondition", "input_unavailable", "ocr", "unnamed" };
        return known.Contains(error.Message) ? error.Message : "provider";
    }

    [MTAThread]
    static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "fixture")
        {
            var thread = new Thread(new ThreadStart(delegate {
                try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }
                catch (EntryPointNotFoundException) { }
                Fixture();
            }));
            thread.SetApartmentState(ApartmentState.STA);
            thread.Start();
            thread.Join();
            return 0;
        }
        int pid;
        long expected = 0;
        if ((args.Length != 2 && args.Length != 3) ||
                (args.Length == 3 && !Int64.TryParse(args[2], out expected)) ||
                !Int32.TryParse(args[0], out pid) || pid <= 0 ||
                (args[1] != "preview" && args[1] != "apply")) return 2;
        try
        {
            bool aware = false;
            try { aware = SetProcessDpiAwarenessContext(new IntPtr(-4)); }
            catch (EntryPointNotFoundException) { }
            var bridge = new TabBridge(pid, args[1] == "apply", new IntPtr(expected));
            bridge.pixelCoordinates = aware;
            string command;
            while ((command = Console.ReadLine()) != null)
            {
                try { bridge.Respond(command); }
                catch (InvalidOperationException error)
                {
                    // Consume a stale named undo without terminating the pipe.
                    // Its exact refusal must reach Python even during cleanup.
                    if (bridge.walkPath == "undo" && bridge.undo != null && bridge.undo.headers != null &&
                        (error.Message == "stale" || error.Message == "stale_after"))
                    {
                        bridge.undo = bridge.verified = null;
                        bridge.EndWalk();
                        Console.WriteLine("error " + error.Message);
                        continue;
                    }
                    if ((command.StartsWith("validate", StringComparison.Ordinal) || command == "verified")
                            && error.Message == "stale")
                    {
                        if (command == "validate undo") bridge.undo = null;
                        bridge.EndWalk();
                        Console.WriteLine("changed");
                        continue;
                    }
                    if (error.Message != "cancelled" && error.Message != "replay_stale") throw;
                    bridge.EndWalk();
                    Console.WriteLine("error " + error.Message);
                }
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.WriteLine("error " + ErrorCode(error));
            return 1;
        }
    }
}
