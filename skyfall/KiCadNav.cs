// KiCad 10 exposes these destinations through its native menu handles.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

static partial class EditorNav
{
    [StructLayout(LayoutKind.Sequential)]
    struct Box { public int left, top, right, bottom; }
    delegate bool Visitor(IntPtr h, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumThreadWindows(uint tid, Visitor visitor, IntPtr data);
    [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetSubMenu(IntPtr menu, int index);
    [DllImport("user32.dll")] static extern int GetMenuItemCount(IntPtr menu);
    [DllImport("user32.dll")] static extern uint GetMenuState(IntPtr menu, int index, uint flags);
    [DllImport("user32.dll")] static extern uint GetMenuItemID(IntPtr menu, int index);
    [DllImport("user32.dll")] static extern bool GetMenuItemRect(IntPtr h, IntPtr menu, int index, out Box rect);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetMenuString(IntPtr menu, int index, StringBuilder buffer, int size, uint flags);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool PostMessage(IntPtr h,uint message, IntPtr command, IntPtr extra);

    sealed class Dialog
    {
        public readonly string menu, item, title;
        public readonly bool separate;
        public Dialog(string menu, string item, string title, bool separate = false)
        { this.menu = menu; this.item = item; this.title = title; this.separate = separate; }
    }

    static Dictionary<string,Dialog> Dialogs()
    {
        var choices = new Dictionary<string,Dialog> {
            {"preferences",new Dialog("Preferences","Preferences","Preferences")},
            {"kicadpaths",new Dialog("Preferences","Configure Paths","Configure Paths")},
            {"blocklibs",new Dialog("Preferences","Manage Design Block Libraries","Design Block Libraries")},
            {"hotkeys",new Dialog("Help","List Hotkeys","Hotkey List")},
            {"page",new Dialog("File","Page Settings","Page Settings")}
        };
        if (app == "pcbnew") {
            choices.Add("board",new Dialog("File","Board Setup","Board Setup"));
            choices.Add("stats",new Dialog("Inspect","Show Board Statistics","Board Statistics"));
            choices.Add("footprints",new Dialog("Preferences","Manage Footprint Libraries","Footprint Libraries"));
            choices.Add("footbrowser",new Dialog("View","Footprint Library Browser","Footprint Library Browser", true));
            choices.Add("routersettings",new Dialog("Route","Interactive Router Settings","Interactive Router Settings"));
            choices.Add("zones",new Dialog("Tools","Zone Manager","Zone Manager"));
            choices.Add("ruleeditor",new Dialog("Tools","DRC Rule Editor","Design Rule Editor"));
            choices.Add("drc",new Dialog("Inspect","Design Rules Checker","Design Rules Checker"));
            choices.Add("viewer",new Dialog("View","3D Viewer","3D Viewer", true));
        } else {
            choices.Add("schematicsetup",new Dialog("File","Schematic Setup","Schematic Setup"));
            choices.Add("symbollibs",new Dialog("Preferences","Manage Symbol Libraries","Symbol Libraries"));
            choices.Add("symbolbrowser",new Dialog("View","Symbol Library Browser","Symbol Library Browser", true));
            choices.Add("erc",new Dialog("Inspect","Electrical Rules Checker","Electrical Rules Checker"));
            choices.Add("bus",new Dialog("Inspect","Show Bus Syntax Help","Syntax Help"));
            choices.Add("fields",new Dialog("Tools","Bulk Edit Symbol Fields","Symbol Fields Table"));
            choices.Add("simulator",new Dialog("Inspect","Simulator","SPICE Simulator", true));
        }
        return choices;
    }

    static int UniqueItem(IntPtr menu, string expected)
    {
        int count = GetMenuItemCount(menu), result = -1;
        Require(count > 0 && count < 100);
        for (int i = 0; i < count; ++i) {
            var label = new StringBuilder(160);
            int size = GetMenuString(menu, i, label, label.Capacity, 0x400);
            if (size <= 0 || size >= label.Capacity - 1) continue;
            if (label.ToString().Split('\t')[0].Replace("&", "").TrimEnd('.', '…') != expected) continue;
            Require(result == -1 && (GetMenuState(menu, i, 0x400) & 3) == 0);
            result = i;
        }
        Require(result >= 0);
        return result;
    }

    static string Caption(IntPtr h)
    {
        var title = new StringBuilder(512);
        int n = GetWindowText(h,title,title.Capacity);
        return n > 0 && n < title.Capacity - 1 ? title.ToString() : "";
    }

    // Separate viewer frames can be unowned. Only accept a newly created
    // frame on the exact editor thread, never one already open for a project.
    static int DialogState(Dialog route, HashSet<IntPtr> before, out IntPtr handle)
    {
        int found = 0;
        IntPtr match = IntPtr.Zero;
        Require(EnumThreadWindows(thread, delegate(IntPtr h, IntPtr ignored) {
            if (route.separate && h != root && IsWindow(h, "wxWindowNR")) {
                string title = Caption(h);
                if (title == route.title || title.EndsWith(" — " + route.title, StringComparison.Ordinal)) {
                    found = found == 0 && before != null && !before.Contains(h) && IsWindowEnabled(h)
                            && GetWindow(h, 4) == IntPtr.Zero ? 1 : -1;
                    match = h;
                }
                return true;
            }
            if (GetWindow(h, 4) != root || !IsWindow(h, "#32770")) return true;
            if (route.separate || found != 0 || !IsWindowEnabled(h) || Caption(h) != route.title ||
                (before != null && before.Contains(h))) found = -1;
            else { found = 1; match = h; }
            return true;
        }, IntPtr.Zero));
        handle = match;
        return found;
    }

    // WM_COMMAND carries an ID, not a menu path. A second item with that
    // ID would make the dispatch ambiguous even if its caption differs.
    static int CountCommand(IntPtr menu, uint id, HashSet<IntPtr> seen, int depth, ref int budget)
    {
        Check();
        Require(depth <= 8 && menu != IntPtr.Zero && seen.Add(menu));
        int count = GetMenuItemCount(menu), matches = 0;
        Require(count >= 0 && (budget -= count) >= 0);
        for (int i = 0; i < count; ++i) {
            IntPtr child = GetSubMenu(menu, i);
            if (child != IntPtr.Zero) matches += CountCommand(child, id, seen, depth + 1, ref budget);
            else if (GetMenuItemID(menu, i) == id) ++matches;
        }
        return matches;
    }

    static string KiCad(string key)
    {
        Dialog route;
        Require(Dialogs().TryGetValue(key, out route));
        Require(IsWindow(root,"wxWindowNR") && GetWindow(root,4) == IntPtr.Zero &&
                Caption(root).EndsWith(app == "pcbnew" ? "PCB Editor" : "Schematic Editor", StringComparison.Ordinal));
        IntPtr target;
        int initial = DialogState(route, null, out target);
        if (initial == 1) return "present";
        Require(initial == 0);
        Check();
        stage = "menu";
        IntPtr bar = GetMenu(root);
        int parent = UniqueItem(bar, route.menu);
        IntPtr menu = GetSubMenu(bar, parent);
        int index = UniqueItem(menu, route.item);
        uint id = GetMenuItemID(menu, index);
        Require(id > 0 && id < 0xf000 && GetSubMenu(menu, index) == IntPtr.Zero &&
                GetMenuState(menu, index, 0x400) == 0);
        Box rect;
        Require(GetMenuItemRect(root, bar, parent, out rect));
        PointAt(Rectangle.FromLTRB(rect.left, rect.top, rect.right, rect.bottom), route.menu + " → " + route.item);
        stage = "changed";
        var before = new HashSet<IntPtr>();
        Require(EnumThreadWindows(thread, delegate(IntPtr h, IntPtr ignored) { before.Add(h); return true; }, IntPtr.Zero));
        int budget = 1500;
        Require(CountCommand(bar, id, new HashSet<IntPtr>(), 0, ref budget) == 1);
        Require(DialogState(route, null, out target) == 0);
        Require(GetMenu(root) == bar && UniqueItem(bar, route.menu) == parent &&
                GetSubMenu(bar, parent) == menu && UniqueItem(menu, route.item) == index &&
                GetMenuItemID(menu, index) == id && GetSubMenu(menu, index) == IntPtr.Zero &&
                GetMenuState(menu, index, 0x400) == 0);
        var keyName = Environment.GetEnvironmentVariable("OCU_KICAD_DISPATCH");
        Require(keyName != null && System.Text.RegularExpressions.Regex.IsMatch(keyName, @"\A[a-f0-9]{32}\z"));
        using (var sent = EventWaitHandle.OpenExisting(@"Local\OCU-TaskDispatch-" + keyName,
                System.Security.AccessControl.EventWaitHandleRights.Modify)) Require(sent.Set());
        Check();
        // A single WM_COMMAND with the live native ID. Never send a key sequence,
        // forward a model-supplied ID, press OK, or retry an uncertain dispatch.
        Require(PostMessage(root, 0x0111, new IntPtr((int)id), IntPtr.Zero));
        stage = "verify";
        long deadline = timer.ElapsedMilliseconds + 3500;
        IntPtr prior = IntPtr.Zero;
        do {
            if (cancel.WaitOne(30) || !IsWindow(root,"wxWindowNR")) break;
            int state = DialogState(route, before, out target);
            if (state < 0) break;
            if (state == 1 && prior == target && !cancel.WaitOne(0))
                return "opened " + target.ToInt64();
            prior = target;
        } while (timer.ElapsedMilliseconds < deadline);
        return "verify";
    }
}
