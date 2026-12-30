// A guarded WPF filter + selection. The production build has no button action.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

sealed partial class FilterBridge
{
    [StructLayout(LayoutKind.Sequential)]
    struct InputInfo { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref InputInfo value);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr handle, out uint pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);

    readonly Process app;
    readonly long started;
    readonly IntPtr window;
    readonly bool writable;
    readonly bool search;
    readonly Stopwatch clock = new Stopwatch();
    Snapshot origin, pending, undo;
    string query, key, target;
    string[] filtered;
    int index, next;
    uint tick;
    long focus;
    bool restoring;
    static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);

    static void Require(bool condition, string detail)
    {
        if (!condition) throw new InvalidOperationException(detail);
    }

    FilterBridge(int pid, bool apply, bool labSearch, long expected)
    {
        app = Process.GetProcessById(pid);
        started = app.StartTime.Ticks;
        window = app.MainWindowHandle;
        Require(expected == 0 || window.ToInt64() == expected, "window");
        writable = apply;
        search = labSearch;
        Require(app.SessionId == Process.GetCurrentProcess().SessionId && window != IntPtr.Zero, "window");
#if SEARCH_LAB
        Require(app.MainModule.FileName == Process.GetCurrentProcess().MainModule.FileName, "window");
#endif
        Owner();
    }

    void Owner()
    {
        uint pid;
        app.Refresh();
        Require(!app.HasExited && app.StartTime.Ticks == started && app.MainWindowHandle == window &&
            GetWindowThreadProcessId(window, out pid) != 0 && pid == app.Id &&
            IsWindowVisible(window) && !IsIconic(window), "stale");
#if SEARCH_LAB
        Require(OutsideDesktop(window) && GetForegroundWindow() != window, "window");
#endif
    }

    sealed class Snapshot
    {
        public string fieldId, containerId, text;
        public string[] ids, labels;
        public int selected = -1;
        public ValuePattern edit;
        public SelectionItemPattern[] items;
#if SEARCH_LAB
        public Action press;
        public string message, opened;
#endif
        public bool Same(Snapshot other)
        {
            return fieldId == other.fieldId && containerId == other.containerId &&
                text == other.text && selected == other.selected &&
#if SEARCH_LAB
                message == other.message && opened == other.opened &&
#endif
                ids.SequenceEqual(other.ids) && labels.SequenceEqual(other.labels);
        }
    }

    static string Id(AutomationElement item)
    {
        var id = item.GetRuntimeId();
        Require(id != null && id.Length > 0, "identity");
        return String.Join(".", id);
    }

    void CheckControl(AutomationElement item, ControlType type)
    {
        Require(item.Current.ProcessId == app.Id && item.Current.ControlType == type &&
                item.Current.FrameworkId == "WPF" && item.Current.IsEnabled, "control");
        Require(Object.Equals(item.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty, true), false),
                "protected");
        Require(!item.Current.IsOffscreen && !item.Current.BoundingRectangle.IsEmpty, "hidden");
    }

    static AutomationElement One(AutomationElement root, Condition condition)
    {
        var items = root.FindAll(TreeScope.Subtree, condition);
        Require(items.Count == 1, "ambiguous");
        return items[0];
    }

    static Condition Role(ControlType type)
    {
        return new PropertyCondition(AutomationElement.ControlTypeProperty, type);
    }

    Snapshot ReadField(AutomationElement root)
    {
        Require(root.Current.ProcessId == app.Id && root.Current.IsEnabled, "window");
        var field = One(root, Role(ControlType.Edit));
        CheckControl(field, ControlType.Edit);
        Require(field.Current.ClassName == "TextBox", "protected");
        string name = field.Current.Name;
        string[] filters = { "Filter", "Filter items", "Filter list", "Filter results", "Filter by name" };
        Require(search ? (name == "Search" && field.Current.AutomationId == "search-field") :
            filters.Contains(name, StringComparer.OrdinalIgnoreCase), "control");
        var edit = (ValuePattern)field.GetCurrentPattern(ValuePattern.Pattern);
        Require(!edit.Current.IsReadOnly, "control");
        return new Snapshot { fieldId = Id(field) + "/" + name, edit = edit, text = edit.Current.Value };
    }

    Snapshot Read()
    {
        Owner();
        var root = AutomationElement.FromHandle(window);
        var view = ReadField(root);
#if SEARCH_LAB
        if (search) { ReadSearch(root, view); return view; }
#endif
        var list = One(root, Role(ControlType.List));
        CheckControl(list, ControlType.List);
        var selection = (SelectionPattern)list.GetCurrentPattern(SelectionPattern.Pattern);
        Require(!selection.Current.CanSelectMultiple, "control");
        view.containerId = Id(list);
        var rows = list.FindAll(TreeScope.Children, Role(ControlType.ListItem));
        Require(rows.Count >= 1 && rows.Count <= 64, "count");
        view.ids = new string[rows.Count];
        view.labels = new string[rows.Count];
        view.items = new SelectionItemPattern[rows.Count];
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < rows.Count; ++i)
        {
            var row = rows[i];
            CheckControl(row, ControlType.ListItem);
            // A tree walk can miss virtualized items or collapse equal backing data.
            // Require independent set size and positions to confirm completeness and ordering.
            Require(Object.Equals(row.GetCurrentPropertyValue(AutomationElement.SizeOfSetProperty, true), rows.Count) &&
                    Object.Equals(row.GetCurrentPropertyValue(AutomationElement.PositionInSetProperty, true), i + 1),
                    "ambiguous");
            object ignored;
            Require(!row.TryGetCurrentPattern(ValuePattern.Pattern, out ignored) &&
                !row.TryGetCurrentPattern(TextPattern.Pattern, out ignored) &&
                row.FindFirst(TreeScope.Descendants, new OrCondition(Role(ControlType.Edit),
                    new PropertyCondition(AutomationElement.IsPasswordProperty, true))) == null, "protected");
            var item = (SelectionItemPattern)row.GetCurrentPattern(SelectionItemPattern.Pattern);
            Require(Id(item.Current.SelectionContainer) == view.containerId, "identity");
            if (item.Current.IsSelected)
            {
                Require(view.selected < 0, "ambiguous");
                view.selected = i;
            }
            string label = row.Current.Name;
            Require(Regex.IsMatch(label, @"\A[\p{L}\p{N} ._()'/-]{1,96}\z") &&
                label.Trim() == label && seen.Add(label), "ambiguous");
            view.ids[i] = Id(row);
            view.labels[i] = label;
            view.items[i] = item;
        }
        Require(view.ids.Distinct().Count() == rows.Count, "identity");
        return view;
    }

    void Inspect(string encoded)
    {
        Require(origin == null && encoded.Length <= 256, "request");
        query = Utf8.GetString(Convert.FromBase64String(encoded));
        Require(Regex.IsMatch(query, @"\A[\p{L}\p{N} _-]{1,48}\z") && query.Trim() == query &&
                query.Any(Char.IsLetterOrDigit), "request");
        origin = Read();
        Require(origin.text == "", "occupied");
        if (!search)
        {
            // One prior selection lets us restore it without toggling unrelated controls.
            Require(origin.selected >= 0, "selection");
            filtered = origin.labels.Where(label =>
                label.IndexOf(query, StringComparison.OrdinalIgnoreCase) >= 0).ToArray();
            Require(filtered.Length > 0 && filtered.Length < origin.labels.Length, "no_match");
        }
    }

    void Preview(string rank)
    {
        Require(index == 0 && Int32.TryParse(rank, out index) &&
                index >= 1 && index <= (search ? 3 : 64), "request");
        if (!search)
        {
            Require(index <= filtered.Length, "no_match");
            target = filtered[index - 1];
        }
#if SEARCH_LAB
        else
        {
            Require(origin.labels.Length == 0 && origin.message == "No search yet" &&
                origin.opened == "Nothing opened", "stale");
            target = query + " result " + index;
        }
#endif
        pending = origin;
        clock.Restart();
        Console.WriteLine("preview " + Convert.ToBase64String(Utf8.GetBytes(target)));
    }

    void CheckInput(EventWaitHandle stop)
    {
        var info = new InputInfo { size = (uint)Marshal.SizeOf(typeof(InputInfo)) };
        Require(GetLastInputInfo(ref info) && info.tick == tick &&
            GetForegroundWindow().ToInt64() == focus && !stop.WaitOne(0), "cancelled");
        Require(clock.ElapsedMilliseconds < 30000, "expired");
    }

    bool After(Snapshot state)
    {
        Require(state.fieldId == origin.fieldId && origin.containerId == state.containerId, "stale");
#if SEARCH_LAB
        if (search) return SearchAfter(state);
#endif
        string expected = restoring ? "" : query;
        if (state.text != expected || !state.labels.SequenceEqual(restoring ? origin.labels : filtered))
            return false;
        if (next == 0) return true;
        Require(state.ids.SequenceEqual(pending.ids), "stale");
        return state.selected == (restoring ? origin.selected : index - 1);
    }

    void Step(string[] args)
    {
        uint timestamp;
        long handle;
        Guid token;
        Require(writable && pending != null && args.Length == 5 && args[4] == next.ToString(), "stale");
        Require(Guid.TryParseExact(args[1], "N", out token), "request");
        Require(UInt32.TryParse(args[2], out timestamp), "request");
        Require(Int64.TryParse(args[3], out handle) && handle > 0, "request");
        if (next == 0) { key = args[1]; tick = timestamp; focus = handle; }
        Require(key == args[1] && tick == timestamp && focus == handle, "stale");
        using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + key, EventWaitHandleRights.Synchronize))
        {
            CheckInput(stop);
            var validation = Stopwatch.StartNew();
            var before = Read();
            Require(before.Same(pending), "stale");
            // Walking a list may take time. Recheck the edit after the last row,
            // including role and password status, before dispatching to it.
            if (next == 0)
            {
                var field = ReadField(AutomationElement.FromHandle(window));
                Require(before.fieldId == field.fieldId && before.text == field.text, "stale");
                before.edit = field.edit;
            }
            Owner();
            Require(validation.ElapsedMilliseconds < 4000, "expired");
            CheckInput(stop);
            if (next == 0) clock.Restart(); // A valid approval starts a separate bounded execution interval.
            if (next == 0) before.edit.SetValue(restoring ? "" : query);
#if SEARCH_LAB
            else if (search) before.press();
#endif
            else
            {
                int destination = restoring ? origin.selected : index - 1;
                if (before.selected != destination) before.items[destination].Select();
            }
            var timer = Stopwatch.StartNew();
            do
            {
                CheckInput(stop);
                var state = Read();
                if (After(state))
                {
                    CheckInput(stop);
                    ++next;
                    if (!search && !restoring) undo = state;
                    if (next == (search ? 3 : 2))
                    {
                        if (restoring) undo = null;
                        pending = null;
                    }
                    else pending = state;
                    Console.WriteLine("verified " + next);
                    return;
                }
                Thread.Sleep(10);
            } while (timer.ElapsedMilliseconds < 1300);
            throw new InvalidOperationException("postcondition");
        }
    }

    void Respond(string line)
    {
        var args = line.Split(' ');
        if (line == "clear" && !search)
        {
            // Reuse the process only. Drop every reference and start the next
            // observation from scratch. Never clear a verified partial change.
            Require(undo == null && (next == 0 || (restoring && next == 2)), "stale");
            Owner();
            origin = pending = null;
            query = key = target = null;
            filtered = null;
            index = next = 0;
            restoring = false;
            clock.Reset();
            Console.WriteLine("cleared");
        }
        else if (args[0] == "count" && args.Length == 2 && !search)
        {
            Inspect(args[1]);
            Console.WriteLine("count " + filtered.Length);
        }
        else if (args[0] == "choose" && args.Length == 2 && !search && origin != null && pending == null)
            Preview(args[1]);
        else if (args[0] == "preview" && args.Length == 3)
        {
            Inspect(args[1]);
            Preview(args[2]);
        }
        else if (args[0] == "step") Step(args);
        else if (line == "undo" && undo != null && (!restoring || next == 0))
        {
            Require(undo.Same(Read()), "stale");
            pending = undo;
            restoring = true;
            next = 0;
            clock.Restart();
            Console.WriteLine("restore " + Convert.ToBase64String(Utf8.GetBytes(origin.labels[origin.selected])));
        }
        else throw new InvalidOperationException("request");
    }

    [MTAThread]
    static int Main(string[] args)
    {
        try
        {
            bool search = false;
#if SEARCH_LAB
            if (args.Length == 2 && args[0] == "fixture") return SearchFixture.Run(args[1]);
            if (args.Length == 3 && args[2] == "search") search = true;
#endif
            int pid;
            long expected = 0;
            if ((args.Length != 2 && args.Length != 3) || !Int32.TryParse(args[0], out pid) || pid < 1 ||
                (!search && args.Length == 3 && (!Int64.TryParse(args[2], out expected) || expected < 0)) ||
                (args[1] != "apply" && args[1] != "preview")) return 2;
            var bridge = new FilterBridge(pid, args[1] == "apply", search, expected);
            string command;
            while ((command = Console.ReadLine()) != null) bridge.Respond(command);
        }
        catch (Exception error)
        {
            string[] known = { "window", "control", "protected", "ambiguous", "stale", "cancelled",
                "hidden", "occupied", "request", "count", "selection", "no_match", "identity",
                "postcondition", "expired" };
            Console.WriteLine("error " + (known.Contains(error.Message) ? error.Message : "provider"));
        }
        return 0;
    }
}
