// One request, one bound browser window. No global keystrokes or clipboard.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

static partial class BrowserNav
{
    delegate bool Visitor(IntPtr h, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumThreadWindows(uint tid, Visitor visitor, IntPtr data);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, int which);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);

    static IntPtr root;
    static uint thread;
    static int pid;
    static bool edge;
    static int timeLimit = 8000;
    static EventWaitHandle cancel;
    static string taskDispatch, hubDispatch;
    static readonly Stopwatch timer = Stopwatch.StartNew();
    static string stage = "window";
    static NavigationPointer pointer;

    // Draw at the actual UIA target while the browser transitions. Never move
    // the physical pointer or keep a UI action waiting for an animation.
    static void PointAt(AutomationElement node, string caption, Ink.BatchProgress batch = null,
                        bool closesMenu = false)
    {
        var rect = node.Current.BoundingRectangle;
        Require(!rect.IsEmpty && rect.Width > 0 && rect.Height > 0 && rect.Width < 4096 && rect.Height < 1024);
        var box = new Rectangle((int)rect.Left, (int)rect.Top, (int)rect.Width, (int)rect.Height);
        var screen = System.Windows.Forms.Screen.FromRectangle(box).Bounds;
        var ink = Ink.ForControl("point", box, screen, caption, closesMenu);
        ink.Batch = batch;
        float scale = Math.Min(2f, Math.Max(1f, GetDpiForWindow(root) / 96f));
#if CHROME_MOTION_LAB
        BeginFrame(screen);
#elif CHROME_TRACE_LAB
        RecordTarget(ink.Path[0]);
#endif
        pointer.Post(ink, screen, scale);
#if CHROME_MOTION_LAB
        Require(!cancel.WaitOne(430));
#endif
    }

    static void Require(bool ok) { if (!ok) throw new InvalidOperationException(); }
    static bool BrowserWindow(IntPtr h)
    {
        int owner;
        var s = new StringBuilder(64);
        return GetWindowThreadProcessId(h, out owner) == thread && owner == pid && IsWindowVisible(h)
            && GetClassName(h, s, s.Capacity) > 0 && s.ToString() == "Chrome_WidgetWin_1";
    }
    [StructLayout(LayoutKind.Sequential)]
    struct LastInput { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LastInput input);
    static uint? menuTick;

    static uint InputTick()
    {
        var input = new LastInput { size = (uint)Marshal.SizeOf(typeof(LastInput)) };
        Require(GetLastInputInfo(ref input));
        return input.tick;
    }

    static void Check()
    {
        Require(timer.ElapsedMilliseconds < timeLimit && BrowserWindow(root) && !IsIconic(root)
            && IsWindowEnabled(root) && GetWindow(root, 4) == IntPtr.Zero && !cancel.WaitOne(0));
        if (menuTick.HasValue) Require(InputTick() == menuTick.Value);
    }
    static List<IntPtr> Windows(bool owned)
    {
        var list = new List<IntPtr>();
        Require(EnumThreadWindows(thread, delegate(IntPtr h, IntPtr _){
            if (h != root && (!owned || GetWindow(h, 4) == root) && BrowserWindow(h)) list.Add(h);
            return true;
        }, IntPtr.Zero));
        return list;
    }
    static IntPtr Popup(IntPtr parent)
    {
        var until = timer.ElapsedMilliseconds + 1600;
        do {
            Check();
            var menus = Windows(true);
            if (parent != IntPtr.Zero) Require(menus.Remove(parent));
            Require(menus.Count <= 1);
            if (menus.Count == 1) return menus[0];
            Thread.Sleep(20);
        } while (timer.ElapsedMilliseconds < until);
        throw new TimeoutException();
    }
    const string HistoryCommand = "Open history page";
    const string BookmarkManager = "Open bookmarks manager";

    // Only inspect the fixed command group. User-created links can have
    // arbitrary names, including the text of a command and its shortcut.
    static AutomationElement BookmarkCommand(AutomationElement menu)
    {
        var walker = TreeWalker.ControlViewWalker;
        AutomationElement found = null;
        var item = walker.GetFirstChild(menu);
        bool bar = false;
        for (int i = 0; item != null && i < 16; ++i, item = walker.GetNextSibling(item)) {
            Check();
            var c = item.Current;
            Require(c.ProcessId == pid && !c.IsPassword);
            if (c.ControlType == ControlType.Separator) continue;
            if (c.ControlType != ControlType.MenuItem || c.ClassName != "MenuItemView") return null;
            string command = c.Name;
            if (MatchesCommand(command, "Import bookmarks and settings")) return found;
            if (MatchesCommand(command, "Show bookmark bar") || MatchesCommand(command, "Show bookmarks bar")) bar = true;
            if (MatchesCommand(command, BookmarkManager)) {
                Require(bar && found == null && c.IsEnabled && !c.IsOffscreen);
                found = item;
            }
        }
        return null;
    }
    static AutomationElement Find(IntPtr h, string name, string direct = null)
    {
        var queue = new Queue<AutomationElement>();
        var window = AutomationElement.FromHandle(h);
        queue.Enqueue(window);
        AutomationElement match = null, promoted = null;
        int budget = 500;
        while (queue.Count > 0) {
            Check();
            var parent = queue.Dequeue();
            // Children already fetched structural properties in one UIA call.
            // Only the root HWND lacks this per-search snapshot.
            var parentInfo = Object.ReferenceEquals(parent, window) ? parent.Current : parent.Cached;
            Require(parentInfo.ProcessId == pid);
            string parentClass = parentInfo.ClassName;
            if (name == HistoryCommand && parentClass == "SubmenuView") {
                // Only the first native command is eligible. Never enumerate
                // recently closed tabs, even if a page title imitates Ctrl+H.
                var first = TreeWalker.ControlViewWalker.GetFirstChild(parent);
                if (first == null) return null;
                var info = first.Current;
                return info.ProcessId == pid && !info.IsPassword && info.IsEnabled && !info.IsOffscreen &&
                    info.ControlType == ControlType.MenuItem && MatchingItem(first,name) ? first : null;
            }
            if (name == BookmarkManager && parentClass == "SubmenuView")
                return BookmarkCommand(parent);
            var children = Children(parent);
            foreach (AutomationElement node in children) {
                Require(--budget >= 0);
                var c = node.Cached;
                if (c.ProcessId != pid || c.IsPassword || c.IsOffscreen || !c.IsEnabled) continue;
                var type = c.ControlType;
                // With an open menu the browser exposes each popup below
                // BrowserRootView as well as through its own HWND.
                if (name == null && (type == ControlType.Menu || c.ClassName == "Chrome_WidgetWin_1")) continue;
                if (type == ControlType.Pane || type == ControlType.Group ||
                    (type == ControlType.ToolBar && parentClass == "TopContainerView") ||
                    type == ControlType.Custom || type == ControlType.Window || type == ControlType.Menu ||
                    type == ControlType.MenuBar) queue.Enqueue(node);
                bool button = name == null && type == ControlType.Button
                    && parentClass == (edge ? "EdgeToolbarView" : "ToolbarView");
                bool item = name != null && type == ControlType.MenuItem && parentClass == "SubmenuView";
                if (item && c.ClassName == "MenuItemView") {
                    string text = node.Current.Name;
                    if (direct != null && MatchesCommand(text, direct)) {
                        Require(promoted == null);
                        promoted = node;
                        continue;
                    }
                    if (!MatchesCommand(text, name)) continue;
                } else if (!button || c.ClassName != "BrowserAppMenuButton") continue;
                Require(match == null);
                match = node;
            }
        }
        return promoted ?? match;
    }
    static bool MatchingItem(AutomationElement node, string label)
    {
        if (label == null) return node.Current.ClassName == "BrowserAppMenuButton";
        return node.Current.ClassName == "MenuItemView" && MatchesCommand(node.Current.Name, label);
    }
    static string ChromeShortcut(string label)
    {
        if (edge) return null;
        switch (label) {
            case "Downloads": return "Ctrl+J";
            case "Find": return "Ctrl+F";
            case "Task manager": return "Shift+Esc";
            default: return null;
        }
    }

    static bool MatchesCommand(string command, string label)
    {
        // Chrome exposes these native accelerators in the accessible name.
        // Treat them as identity evidence only in the app menu and the
        // fixed More tools / Find and edit groups. Never send the shortcut.
        string key = ChromeShortcut(label);
        if (key != null && command.IndexOf('+') >= 0) {
            if (command.Length > 96 || !command.EndsWith(key, StringComparison.Ordinal)) return false;
            string prefix = command.Substring(0, command.Length - key.Length);
            return Regex.IsMatch(prefix, @"\A\p{L}[\p{L}\p{M}0-9 .…'’()-]*[ \t]\z");
        }
        // Both submenus contain user-controlled labels. Check the complete
        // native command including the accelerator within its fixed group.
        if (label == "Find") return false;
        if (label == "Find on page")
            return edge && command == label;
        if (label == HistoryCommand)
            return !edge && Regex.IsMatch(command, @"\AOpen history page\s+Ctrl\+H\z");
        if (label == BookmarkManager)
            return !edge && Regex.IsMatch(command, @"\AOpen bookmarks manager\s+Ctrl\+Shift\+O\z");
        return String.Equals(Regex.Split(command, @"\s+(Ctrl|Shift|Alt)\s*\+")[0].Trim().TrimEnd('.','…'),
                          label, StringComparison.OrdinalIgnoreCase);
    }
    // A fresh request may arrive with the native app menu still open.
    // Only adopt the exact live chain. Never dismiss a foreign popup, switch
    // branches or infer an action from a prior, interrupted request.
    sealed class OpenMenu
    {
        internal IntPtr first, second;
        AutomationElement toolbar, menu, heading, child;

        static AutomationElement MenuHost(IntPtr handle)
        {
            Check();
            Require(BrowserWindow(handle) && GetWindow(handle, 4) == root && IsWindowEnabled(handle));
            var host = AutomationElement.FromHandle(handle);
            var raw = TreeWalker.RawViewWalker;
            var frame = raw.GetParent(host);
            Require(host.Current.ProcessId == pid && host.Current.ControlType == ControlType.Pane &&
                    host.Current.ClassName == "Chrome_WidgetWin_1" && !host.Current.IsPassword &&
                    frame != null && frame.Current.ClassName == "BrowserRootView" && frame.Current.ProcessId == pid &&
                    Automation.Compare(raw.GetParent(frame), AutomationElement.FromHandle(root)));
            foreach (string name in new[] { "MenuHostRootView", "MenuScrollViewContainer", "View", "SubmenuView" }) {
                host = Children(host).Single(n => n.Cached.ProcessId == pid && !n.Cached.IsPassword &&
                    !n.Cached.IsOffscreen && n.Cached.IsEnabled && n.Cached.ClassName == name);
            }
            Require(host.Current.ControlType == ControlType.Menu);
            return host;
        }

        static AutomationElement Expanded(AutomationElement menu)
        {
            // Query state before names. A History or Bookmarks submenu can
            // contain untrusted page titles which imitate a browser command.
            var expanded = new PropertyCondition(ExpandCollapsePattern.ExpandCollapseStateProperty,
                                                 ExpandCollapseState.Expanded);
            return menu.FindAll(TreeScope.Children, expanded).Cast<AutomationElement>().SingleOrDefault();
        }

        internal static OpenMenu Observe(List<IntPtr> owned, string branch)
        {
            Check();
            Require(owned.Count == 1 || (owned.Count == 2 && branch != null));
            var button = Find(root, null);
            Require(button != null);
            var pattern = (ExpandCollapsePattern)button.GetCurrentPattern(ExpandCollapsePattern.Pattern);
            var state = pattern.Current.ExpandCollapseState;
            Require(state == ExpandCollapseState.Expanded || (edge && state == ExpandCollapseState.LeafNode));
            var path = new OpenMenu { toolbar = button };
            foreach (var hwnd in owned) {
                var menu = MenuHost(hwnd);
                var row = Expanded(menu);
                if (owned.Count == 2 && row == null) {
                    Require(path.child == null);
                    path.second = hwnd;
                    path.child = menu;
                    continue;
                }
                Require(path.menu == null);
                if (owned.Count == 1) Require(row == null);
                else Require(row != null && row.Current.ProcessId == pid && !row.Current.IsPassword &&
                             row.Current.IsEnabled && !row.Current.IsOffscreen &&
                             row.Current.ControlType == ControlType.MenuItem && MatchingItem(row, branch));
                path.first = hwnd;
                path.menu = menu;
                path.heading = row;
            }
            Require(path.menu != null && (owned.Count == 1 || path.child != null));
            // Edge also reports LeafNode when its app menu is closed. Verify
            // both the structure and the native actions on the fixed commands.
            var items = Children(path.menu);
            Require(items.Length <= 96);
            var commands = items.Where(n => n.Cached.ProcessId == pid && !n.Cached.IsPassword &&
                n.Cached.ControlType == ControlType.MenuItem && n.Cached.ClassName == "MenuItemView")
                .Select(n => new { item = n, label = n.Current.Name }).ToArray();
            foreach (string command in new[] { "More tools", "Extensions", "Downloads", "Settings" }) {
                var row = commands.Single(n => MatchesCommand(n.label, command)).item;
                var capability = command == "More tools" || command == "Extensions" ?
                    ExpandCollapsePattern.Pattern : InvokePattern.Pattern;
                Require(row.GetCurrentPattern(capability) != null);
            }
            if (path.heading != null)
                Require(Automation.Compare(commands.Single(n => MatchesCommand(n.label, branch)).item, path.heading));
            Check();
            Require(new HashSet<IntPtr>(Windows(true)).SetEquals(owned));
            return path;
        }

        internal void Recheck(string branch, IntPtr[] handles, AutomationElement target)
        {
            var live = Observe(Windows(true), branch);
            Require(handles.Length == (live.child == null ? 1 : 2) && live.first == first && handles[0] == first &&
                    Automation.Compare(live.toolbar, toolbar) && Automation.Compare(live.menu, menu));
            if (handles.Length == 2) {
                Require(handles[1] == live.second && heading != null && Automation.Compare(heading, live.heading) &&
                        (child == null || (second == live.second && Automation.Compare(child, live.child))));
            }
            Require(Automation.Compare(TreeWalker.ControlViewWalker.GetParent(target), live.child ?? live.menu));
            if (handles.Length == 1 && branch != null) heading = target;
        }
    }

    static bool Act(IntPtr h, string label, bool expand, OpenMenu existing, string branch,
                    string direct, params IntPtr[] chain)
    {
        var until = timer.ElapsedMilliseconds + 1200;
        AutomationElement node;
        while ((node = Find(h, label, direct)) == null) {
            Require(timer.ElapsedMilliseconds < until);
            Thread.Sleep(30);
        }
        if (direct != null && MatchingItem(node, direct)) {
            Require(expand && chain.Length == 1);
            label = direct;
            branch = null;
            expand = false;
        }
        object pattern = node.GetCurrentPattern(expand ? ExpandCollapsePattern.Pattern : InvokePattern.Pattern);
        if (expand) {
            var state = ((ExpandCollapsePattern)pattern).Current.ExpandCollapseState;
            // Edge reports LeafNode on expandable toolbar items. Verify the new
            // owned popup before accepting this transition.
            Require(state == ExpandCollapseState.Collapsed || (edge && state == ExpandCollapseState.LeafNode));
        }
        PointAt(node, label ?? (edge ? "Edge menu" : "Chrome menu"), closesMenu: !expand);
        if ((direct != null && !expand) || label == BookmarkManager || label == HistoryCommand ||
            ChromeShortcut(label) != null || label == "Find on page") {
            var fresh = Find(h, label);
            Require(fresh != null && Automation.Compare(node, fresh));
        }
        // Recheck the live control and its container after discovery, even if
        // the browser reparented a control while the pointer was drawing.
        if (existing != null) existing.Recheck(branch, chain, node);
        var parent = TreeWalker.ControlViewWalker.GetParent(node);
        Require(parent != null && parent.Current.ProcessId == pid &&
                parent.Current.ClassName == (label != null ? "SubmenuView" : edge ? "EdgeToolbarView" : "ToolbarView") &&
                node.Current.IsEnabled && !node.Current.IsOffscreen && !node.Current.IsPassword &&
                node.Current.ProcessId == pid && MatchingItem(node, label) &&
                new HashSet<IntPtr>(Windows(true)).SetEquals(chain));
        Check();
        if (expand) {
#if CHROME_TRACE_LAB
            RecordExpansion(false);
#endif
            ((ExpandCollapsePattern)pattern).Expand();
#if CHROME_TRACE_LAB
            RecordExpansion(true);
#endif
        } else {
            // Arm focus tracking only at the checked command that opens
            // the Task Manager window or an Edge flyout.
            if (taskDispatch != null) {
                Require(label == (edge ? "Browser task manager" : "Task manager") &&
                        (chain.Length == 2 || (chain.Length == 1 && direct == label)));
                using (var sent = EventWaitHandle.OpenExisting(@"Local\OCU-TaskDispatch-" + taskDispatch,
                                                              EventWaitHandleRights.Modify))
                    Require(sent.Set());
                Check();
            }
            if (hubDispatch != null) {
                Require(edge && (label == "Downloads" || label == "Favorites" || label == "History") && chain.Length == 1);
                using (var sent = EventWaitHandle.OpenExisting(@"Local\OCU-TaskDispatch-" + hubDispatch,
                                                              EventWaitHandleRights.Modify))
                    Require(sent.Set());
                Check();
            }
            ((InvokePattern)pattern).Invoke();
        }
        return expand;
    }
    static string Title(IntPtr h)
    {
        var s = new StringBuilder(1024);
        int size = GetWindowText(h, s, s.Capacity);
        return size > 0 && size < s.Capacity - 1 ? s.ToString().Replace("\u200b", "") : "";
    }
    static AutomationElement TaskView(IntPtr h)
    {
        if (Title(h) != (edge ? "Browser Task Manager" : "Task Manager - Google Chrome") || IsIconic(h))
            return null;
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(AutomationElement.FromHandle(h));
        int budget = 48;
        while (queue.Count > 0) {
            var parent = queue.Dequeue();
            Check();
            foreach (AutomationElement node in Children(parent)) {
                if (--budget == 0) return null;
                var c = node.Cached;
                if (c.ProcessId != pid || c.IsPassword) continue;
                switch (c.ClassName) {
                    case "RootView": case "NonClientView": case "NativeFrameView":
                    case "DialogClientView": case "View": queue.Enqueue(node); break;
                    case "TaskManagerView": return c.IsOffscreen ? null : node;
                }
            }
        }
        return null;
    }
    static bool TaskWindow(IntPtr h) { return TaskView(h) != null; }

    static AutomationElement[] Cells(AutomationElement row)
    {
        // Cache structural properties only. Read names selectively after
        // checking the owning process, password flag and cell type.
        var cells = Children(row);
        Require(cells.Length > 0 && cells.Length <= 32);
        foreach (var cell in cells) {
            var info = cell.Cached;
            Require(info.ProcessId == pid && !info.IsPassword && info.ControlType == ControlType.DataItem);
        }
        return cells;
    }
    // Only numeric measurements cross the process boundary. Never send tab names.
    static string MeasureTabs(AutomationElement view, bool cpu, bool both)
    {
        var grid = view.FindAll(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.ClassNameProperty, "TableView")).Cast<AutomationElement>().Single();
        var info = grid.Current;
        Require(info.ProcessId == pid && !info.IsPassword && !info.IsOffscreen && info.ControlType == ControlType.DataGrid);
        var rows = Children(grid);
        Require(rows.Length > 0 && rows.Length <= 512);
        int task = -1, metric = -1, memory = -1, process = -1, width = 0, visible = 0;
        var samples = new List<string>();
        for (int i = 0; i < rows.Length; ++i) {
            Check();
            var row = rows[i].Cached;
            Require(row.ProcessId == pid && !row.IsPassword && row.ControlType == ControlType.DataItem);
            if (i > 0 && row.IsOffscreen) continue;
            var cells = Cells(rows[i]);
            if (i == 0) {
                width = cells.Length;
                string[] names = cells.Select(c => Regex.Replace(c.Current.Name,
                    @" (?:unsorted|sorted in (?:ascending|descending) order)\z", "")).ToArray();
                task = Enumerable.Range(0,width).Single(j => names[j] == "Column Task");
                if (!cpu || both)
                    memory = Enumerable.Range(0,width).Single(j => names[j] == (edge ? "Column Memory" : "Column Memory footprint"));
                metric = cpu ? Enumerable.Range(0,width).Single(j => names[j] == "Column CPU") : memory;
                process = Enumerable.Range(0,width).Single(j => names[j] == "Column Process ID");
                continue;
            }
            Require(cells.Length == width && ++visible <= 100);
            if (!cells[task].Current.Name.StartsWith("Tab: ", StringComparison.Ordinal)) continue;
            string value = cells[metric].Current.Name, id = cells[process].Current.Name;
            if (!Regex.IsMatch(id, @"\A[1-9][0-9]{0,9}\z")) return "";
            if (cpu) {
                if (value == "\u2013" || value == "\u2014" || value == "\u2212") value = "-";
                // A dash is an unavailable reading. Keep its row in the snapshot.
                if (value != "-") {
                    if (!Regex.IsMatch(value, @"\A(?:0|[1-9][0-9]{0,3})(?:\.[0-9])?\z")) return "";
                    value = (value.Contains(".") ? Int32.Parse(value.Replace(".", "")) :
                             Int32.Parse(value) * 10).ToString();
                }
            }
            if (!cpu || both) {
                string amount = both ? cells[memory].Current.Name : value;
                if (!Regex.IsMatch(amount, @"\A[1-9][0-9]{0,2}(?:,[0-9]{3}){0,3}K\z")) return "";
                value = (both ? value + "," : "") + amount.TrimEnd('K').Replace(",", "");
            }
            samples.Add(visible + "," + value + "," + id);
        }
        if (cpu && samples.All(s => s.Contains(",-,"))) return "";
        return String.Join(" ", samples);
    }
    static string TabUsage(IntPtr manager, string column)
    {
        bool cpu = column != "memory";
        timeLimit = cpu ? 4600 : 3200;
        Check();
        var h = Windows(false).Concat(new[]{root}).Single(TaskWindow);
        Require(h == manager && BrowserWindow(h) && IsWindowEnabled(h) && GetWindow(h, 4) == IntPtr.Zero);
        string previous = "";
        int delay = 100;
        while (true) {
            Check();
            Require(BrowserWindow(h) && IsWindowEnabled(h) && GetWindow(h, 4) == IntPtr.Zero);
            var view = TaskView(h);
            Require(view != null);
            string sample = MeasureTabs(view, cpu, column == "both");
            Check();
            if (sample.Length > 0 && sample == previous && TaskWindow(h)) {
                Check();
                return sample;
            }
            previous = sample;
            // A new Chromium manager can show dashes for several seconds.
            // Back off only while no CPU sample is available. Keep the
            // confirmation interval short and every wait interruptible.
            delay = cpu && sample.Length == 0 && timer.ElapsedMilliseconds < 3500
                ? Math.Min(250, delay + 50) : 100;
            Require(!cancel.WaitOne(delay));
        }
    }

    static void ReportTabs(string result, string column)
    {
        // Navigation alone never grants a read. Send only the verified receipt
        // and wait for the controller to recheck focus, input and the lease.
        stage = "verify";
        Require(taskDispatch != null);
        IntPtr manager;
        if (result == "present") {
            Require(TaskWindow(root));
            manager = root;
        } else {
            Require(Regex.IsMatch(result, @"\Aopened [1-9][0-9]{0,18}\z"));
            manager = new IntPtr(long.Parse(result.Substring(7)));
            Require(manager != root);
        }
        pointer.Dispose();
        Check();
        Console.WriteLine(result);
        Console.Out.Flush();
        Require(Console.OpenStandardInput().ReadByte() == '1');
        Check();
        timer.Restart();
        Console.WriteLine(TabUsage(manager, column));
    }
    // Only classify a normal browser plus its native Task Manager. A web
    // page title, a second profile or two ordinary browsers are insufficient.
    static string TaskPair(IntPtr other)
    {
        Check();
        Require(other != root && BrowserWindow(other) && GetWindow(other, 4) == IntPtr.Zero &&
                IsWindowEnabled(other) && !IsIconic(other));
        bool first = TaskWindow(root);
        Require(first != TaskWindow(other));
        var browser = first ? other : root;
        Require(Find(browser, null) != null);
        Check();
        Require(BrowserWindow(other) && TaskWindow(first ? root : other));
        return first ? "first" : "second";
    }
    // Only the header of a verified Edge flyout may open the full page.
    static string EdgeHubLabel(string action)
    {
        if (!edge) return null;
        switch (action) {
            case "downloads": return "Downloads";
            case "favorites": return "Favorites";
            case "history": return "History";
            default: return null;
        }
    }

    // Only match the header. Never traverse saved sites, downloads or history entries.
    static AutomationElement HubButton(IntPtr hub, string action)
    {
        Check();
        Require(edge && BrowserWindow(hub) && GetWindow(hub, 4) == root &&
                Windows(true).SequenceEqual(new[]{hub}));
        var doc = VisibleDocument(AutomationElement.FromHandle(hub));
        string url = action == "favorites" ? "edge://favorites/hub.html" :
                     action == "history" ? "edge://history/hub" : "edge://downloads-hub/";
        if (doc == null || DocumentAddress(doc) != url) return null;
        if (action == "favorites" || action == "history")
            return Children(doc).SingleOrDefault(n => n.Cached.ClassName == "open-full-page-button" &&
                MenuControl(n, ControlType.Button, EdgeHubLabel(action)));
        var group = Children(doc).SingleOrDefault(n => MenuControl(n, ControlType.Group, "Downloads"));
        if (group == null) return null;
        var buttons = Children(group).Where(n => n.Cached.ControlType == ControlType.Button &&
            n.Cached.ProcessId == pid && !n.Cached.IsPassword && !n.Cached.IsOffscreen && n.Cached.IsEnabled).ToArray();
        if (!buttons.Any(n => n.Current.Name == "Search downloads")) return null;
        return buttons.SingleOrDefault(n => n.Current.Name == "Downloads");
    }

    static string OpenEdgeHub(List<IntPtr> before, string action)
    {
        stage = "submenu";
        string label = EdgeHubLabel(action);
        IntPtr hub = IntPtr.Zero;
        AutomationElement button = null;
        if (!DestinationWait.Confirm(cancel, 2100, Check, delegate {
            var owned = Windows(true);
            if (owned.Count != 1 || before.Contains(owned[0])) return false;
            hub = owned[0];
            button = HubButton(hub, action);
            return button != null;
        })) return stage;
        var invoke = (InvokePattern)button.GetCurrentPattern(InvokePattern.Pattern);
        PointAt(button, "Open " + label + " page");
        var fresh = HubButton(hub, action);
        Require(fresh != null && Automation.Compare(fresh, button) &&
                Windows(false).Except(before).SequenceEqual(new[]{hub}));
        Check();
        invoke.Invoke();
        stage = "verify";
        return DestinationWait.Confirm(cancel, 2600, Check, () =>
            !IsWindowVisible(hub) && AtPage(action)) ? "opened " + hub.ToInt64() : stage;
    }

    static bool IsDevicePage(string key)
    {
        return key == "cameraprefs" || key == "micprefs" || key == "locationprefs" || key == "notificationprefs";
    }

    // Follow only the native frame. Page content can imitate a Find bar.
    // No search value, selection, match count or edit name is requested.
    static bool FindBarVisible()
    {
        var owned = Windows(true);
        if (owned.Count != (edge ? 1 : 0)) return false;
        IntPtr host = edge ? owned[0] : root;
        var node = AutomationElement.FromHandle(host);
        var path = edge ? new[] { "RootView", "NonClientView", "FrameView", "ClientView",
                                  "FindBarView", "FindBarCoreView" }
                        : new[] { "BrowserRootView", "RootView", "View", "FindBarView", "BoxLayoutView" };
        foreach (var part in path) {
            Check();
            node = Children(node).SingleOrDefault(n => n.Cached.ProcessId == pid && !n.Cached.IsPassword &&
                !n.Cached.IsOffscreen && n.Cached.ControlType == ControlType.Pane && n.Cached.ClassName == part);
            if (node == null) return false;
        }
        var items = Children(node).Where(n => n.Cached.ProcessId == pid && !n.Cached.IsPassword &&
            !n.Cached.IsOffscreen).ToArray();
        return items.Count(n => n.Cached.ControlType == ControlType.Edit && n.Cached.IsEnabled &&
                                n.Cached.ClassName == "Textfield") == 1 &&
               items.Count(n => n.Cached.ControlType == ControlType.StatusBar &&
                                n.Cached.ClassName == "FindBarMatchCountLabel") == 1 &&
               BrowserWindow(host) && new HashSet<IntPtr>(Windows(true)).SetEquals(owned);
    }

    static void RunMenu(string branch, string command, List<IntPtr> owned)
    {
        stage = "menu";
        OpenMenu path = null;
        IntPtr first, second = IntPtr.Zero;
        if (owned.Count > 0) {
            path = OpenMenu.Observe(owned, branch);
            first = path.first;
            second = path.second;
        } else {
            stage = "toolbar";
            Act(root, null, true, null, null, null);
            stage = "menu";
            first = Popup(IntPtr.Zero);
        }
        if (branch == null) {
            Act(first, command, false, path, null, null, first);
            return;
        }
        // Search the top level once for both the destination and its usual
        // branch. Never extend this lookup into user-named history or links.
        string direct = command == HistoryCommand || command == BookmarkManager ? null : command;
        if (second == IntPtr.Zero && !Act(first, branch, true, path, branch, direct, first)) return;
        stage = "submenu";
        if (second == IntPtr.Zero) second = Popup(first);
        Act(second, command, false, path, branch, null, first, second);
    }

    static string Navigate(string action, string expected, bool allowOpenMenu = false)
    {
        bool section = Sections().ContainsKey(action);
        bool findPage = action == "findpage";
        bool history = !edge && action == "history";
        bool bookmarks = !edge && action == "bookmarks";
        Require(findPage || section || action == "tasks" || action == "settings" || action == "extensions" ||
                action == "downloads" || (edge && (action == "favorites" || action == "history")) || bookmarks || history);
        Check();
        if (action == "tasks" && expected == null && TaskWindow(root)) {
            Check();
            return "present";
        }
        if (findPage) {
            Require(expected == null);
            string title = Title(root);
            Require(title.Length > 0 && !Regex.IsMatch(title, "InPrivate|Incognito|Guest", RegexOptions.IgnoreCase));
            if (FindBarVisible()) { Check(); return "present"; }
            var popups = Windows(true);
            Require(allowOpenMenu || popups.Count == 0);
            RunMenu(edge ? null : "Find and edit", edge ? "Find on page" : "Find", popups);
            stage = "verify";
            return DestinationWait.Confirm(cancel, 1800, Check, FindBarVisible) ? "opened" : "verify";
        }
        // A transient owned window can outlast a settings transition.
        // Wait for it to close, never for a different document to match.
        var deadline = timer.ElapsedMilliseconds + 1100;
        var owned = Windows(true);
        while (owned.Count != 0 && (expected != null || !allowOpenMenu)) {
            Check();
            Require(timer.ElapsedMilliseconds < deadline);
            Thread.Sleep(35);
            owned = Windows(true);
        }
        if (expected != null) {
            stage = "changed";
            Require(AtPage(expected));
            stage = "window";
        }
        string previous = Title(root);
        if (action != "tasks") {
            Require(previous.Length > 0 &&
                !Regex.IsMatch(previous, "InPrivate|Incognito|Guest", RegexOptions.IgnoreCase));
            // The paired device check budgets only Back and the sibling
            // link here. Never reopen Settings if the page has changed.
            if (!edge && action != expected && IsDevicePage(action) && IsDevicePage(expected))
                return OpenSection(action,expected);
            if (owned.Count == 0 && (expected != null || previous.StartsWith("History", StringComparison.Ordinal) ||
                previous.StartsWith("Bookmarks", StringComparison.Ordinal) ||
                previous.StartsWith("Settings", StringComparison.Ordinal) ||
                previous.StartsWith("Extensions", StringComparison.Ordinal) ||
                (edge && (previous.StartsWith("Downloads", StringComparison.Ordinal) ||
                          previous.StartsWith("Favorites", StringComparison.Ordinal))) ||
                previous.StartsWith("Download history", StringComparison.Ordinal))) {
                if (AtPage(action)) return "present";
                if (section) {
                    var current = VisibleDocument();
                    var origin = current == null ? null : CurrentSettings(current);
                    if (origin != null) return OpenSection(action, expected ?? origin);
                }
            }
        }
        var before = Windows(false);
        if (action == "tasks" && before.Any(TaskWindow)) return "present";
        Require(new HashSet<IntPtr>(Windows(true)).SetEquals(owned));
        if (expected != null) {
            stage = "changed";
            Require(AtPage(expected));
        }
        if (action == "tasks") RunMenu("More tools", edge ? "Browser task manager" : "Task manager", owned);
        else if (action == "extensions") RunMenu("Extensions", "Manage extensions", owned);
        else if (bookmarks) RunMenu("Bookmarks and lists", BookmarkManager, owned);
        else if (history) RunMenu("History", HistoryCommand, owned);
        else if (EdgeHubLabel(action) != null) {
            RunMenu(null, EdgeHubLabel(action), owned);
            return OpenEdgeHub(before, action);
        } else RunMenu(null, action == "downloads" ? "Downloads" : "Settings", owned);
        stage = "verify";
        if (action != "tasks") {
            if (!DestinationWait.Confirm(cancel, 3000, Check, () => AtPage(section ? "settings" : action)))
                return "verify";
            return section ? OpenSection(action, "settings") : "opened";
        }
        IntPtr destination = IntPtr.Zero;
        bool confirmed = DestinationWait.Confirm(cancel, 3000, Check, delegate {
            var fresh = Windows(false).Except(before).Where(TaskWindow).ToArray();
            if (fresh.Length != 1) return false;
            destination = fresh[0];
            return BrowserWindow(destination) && GetWindow(destination, 4) == IntPtr.Zero &&
                   IsWindowEnabled(destination) && !IsIconic(destination);
        });
        if (!confirmed) return "verify";
#if CHROME_MOTION_LAB
        Require(!cancel.WaitOne(300) && TaskWindow(destination));
        FinishFrames(destination);
#elif CHROME_TRACE_LAB
        WriteTrace();
#endif
        return taskDispatch == null ? "opened" : "opened " + destination.ToInt64();
    }
    static int Main(string[] args)
    {
        try {
            Require((args.Length == 5 || args.Length == 6) && Regex.IsMatch(args[4], "^[a-f0-9]{32}$"));
            Require(SetProcessDpiAwarenessContext(new IntPtr(-4)));
            pid = int.Parse(args[0]);
            root = new IntPtr(long.Parse(args[1]));
            int owner;
            thread = GetWindowThreadProcessId(root, out owner);
            Require(thread != 0 && owner == pid && (args[2] == "chrome" || args[2] == "msedge"));
            edge = args[2] == "msedge";
            string image = Process.GetProcessById(pid).MainModule.FileName;
            string relative = edge ? @"Microsoft\Edge\Application\msedge.exe" : @"Google\Chrome\Application\chrome.exe";
            Require(new[] {Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86,
                           Environment.SpecialFolder.LocalApplicationData}.Any(folder =>
                String.Equals(image, Path.Combine(Environment.GetFolderPath(folder), relative), StringComparison.OrdinalIgnoreCase)));
            using (cancel = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + args[4], EventWaitHandleRights.Synchronize))
            using (pointer = new NavigationPointer(cancel, args[4])) {
                if (args.Length == 6 && (args[3] == "pairedmemory" || args[3] == "pairedcpu" ||
                                         args[3] == "pairedboth" || args[3] == "locatememory" ||
                                         args[3] == "locatecpu" || args[3] == "locateboth")) {
                    // Private request pipes. The controller verifies both leases
                    // and foreground identity before sending the single read grant.
                    timeLimit = 4000;
                    var other = new IntPtr(long.Parse(args[5]));
                    bool locate = args[3].StartsWith("locate", StringComparison.Ordinal);
                    string which = TaskPair(other);
                    var manager = which == "first" ? root : other;
                    Require(locate || manager == root);
                    Check();
                    Console.WriteLine(locate ? "manager " + manager.ToInt64() : "ready");
                    Console.Out.Flush();
                    Require(Console.OpenStandardInput().ReadByte() == '1');
                    Check();
                    Require(TaskPair(other) == which);
                    timer.Restart();
                    Console.WriteLine(TabUsage(manager, args[3].Substring(6)));
                    return 0;
                }
                if (args.Length == 6 && (args[3] == "existingmemory" || args[3] == "existingcpu" || args[3] == "existingboth")) {
                    Require(new IntPtr(long.Parse(args[5])) == root);
                    Console.WriteLine(TabUsage(root, args[3].Substring(8)));
                    return 0;
                }
                if (args[3] == "taskpair" && args.Length == 6) {
                    Console.WriteLine(TaskPair(new IntPtr(long.Parse(args[5]))));
                    return 0;
                }
                if (args[3] == "website" && args.Length == 5) {
                    try { Console.WriteLine(WatchVisit()); }
                    catch (Exception) { Console.WriteLine(stage == "verify" ? "unverified" : "unavailable"); }
                    return 0;
                }
                if ((args[3] == "pagetext" || args[3] == "tabtext") && args.Length == 5) {
                    menuTick = InputTick();
                    TabView selected = null;
                    if (args[3] == "tabtext") {
                        timeLimit = 12000;
                        try { Console.WriteLine(SwitchTab(selected: view => selected = view)); }
                        catch (Exception) { Console.WriteLine(stage == "verify" ? "uncertain" : "unavailable"); return 0; }
                        Console.Out.Flush();
                        if (selected == null) return 0;
                    }
                    try { Console.WriteLine(LocateText(selected)); }
                    catch (SearchLimit) { Console.WriteLine(stage == "scroll" ? "changed" : "limit"); }
                    catch (Exception) {
                        Console.WriteLine(cancel.WaitOne(0) || InputTick() != menuTick.Value ? "cancelled" :
                                          stage == "scroll" ? "changed" : "unavailable");
                    }
                    return 0;
                }
                if (args[3] == "tabtitle" && args.Length == 5) {
                    try { Console.WriteLine(SwitchTab()); }
                    catch (Exception) { Console.WriteLine(stage == "verify" ? "uncertain" : "unavailable"); }
                    return 0;
                }
                if (args[3] == "chromeoption" && args.Length == 6) {
                    timeLimit = 12000;
                    menuTick = InputTick();
                    ChangeSetting(int.Parse(args[5]));
                    return 0;
                }
                if ((args[3] == "playrules" && args.Length == 5) ||
                    ((args[3] == "newgame" || args[3] == "solvepicked") && args.Length == 6)) {
                    timeLimit = 30000;
                    if (args.Length == 6) gameTick = uint.Parse(args[5]);
                    return RuleEditor(args[3] == "newgame", args[3] == "solvepicked");
                }
                if ((args[3] == "sudoku" || args[3] == "sheet" || args[3] == "repair" ||
                     args[3] == "correct" || args[3] == "restoregrid") && args.Length == 6) {
                    timeLimit = 55000;
                    return Sudoku(int.Parse(args[5]), args[3]);
                }
                bool report = args[3] == "opentabmemory" || args[3] == "opentabcpu" || args[3] == "opentabboth";
                if (args[3] == "tasks" || report) {
                    taskDispatch = Environment.GetEnvironmentVariable("OCU_TASK_DISPATCH");
                    Require(!report || taskDispatch != null);
                    Require(taskDispatch == null || (taskDispatch != args[4] &&
                        Regex.IsMatch(taskDispatch, @"\A[a-f0-9]{32}\z")));
                }
                if (EdgeHubLabel(args[3]) != null) {
                    hubDispatch = Environment.GetEnvironmentVariable("OCU_HUB_DISPATCH");
                    Require(hubDispatch != null && hubDispatch != args[4] &&
                            Regex.IsMatch(hubDispatch, @"\A[a-f0-9]{32}\z"));
                }
                // The parent watches the original approval across processes.
                // Also catch input between watcher polls during this menu traversal.
                menuTick = InputTick();
                pointer.Prepare();
                var result = Navigate(report ? "tasks" : args[3], args.Length == 6 ? args[5] : null,
                                      allowOpenMenu: args.Length == 5);
                if (report) {
                    ReportTabs(result, args[3].Substring(7));
                    return 0;
                }
                var switches = Environment.GetEnvironmentVariable("OCU_CHROME_READ");
                if (!edge && switches != null && (result == "opened" || result == "present")) {
                    stage = "verify";
                    result += " " + SwitchValues(args[3], switches);
                } else if (!edge && (IsDevicePage(args[3]) || args[3] == "jsprefs" ||
                              args[3] == "imageprefs" || args[3] == "popupprefs") &&
                    (result == "opened" || result == "present") &&
                    Environment.GetEnvironmentVariable("OCU_DEVICE_DEFAULT") == "1") {
                    stage = "verify";
                    result += " " + DeviceDefault(args[3]);
                }
                Console.WriteLine(result);
            }
            return 0;
        } catch (Exception) { Console.WriteLine(stage); return 1; }
    }
}
