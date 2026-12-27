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
            {"page",new Dialog("File","Page Settings","Page Settings")}
        };
        if (app == "pcbnew") {
            choices.Add("board",new Dialog("File","Board Setup","Board Setup"));
            choices.Add("stats",new Dialog("Inspect","Show Board Statistics","Board Statistics"));
            choices.Add("hotkeys",new Dialog("Help","List Hotkeys","Hotkey List"));
            choices.Add("drc",new Dialog("Inspect","Design Rules Checker","Design Rules Checker"));
            choices.Add("viewer",new Dialog("View","3D Viewer","3D Viewer", true));
        } else {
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
    static int DialogState(Dialog route, HashSet<IntPtr> before = null)
    {
        int found = 0;
        Require(EnumThreadWindows(thread, delegate(IntPtr h, IntPtr ignored) {
            if (route.separate && h != root && IsWindow(h, "wxWindowNR")) {
                string title = Caption(h);
                if (title == route.title || title.EndsWith(" — " + route.title, StringComparison.Ordinal)) {
                    found = found == 0 && before != null && !before.Contains(h) && IsWindowEnabled(h) ? 1 : -1;
                }
                return true;
            }
            if (GetWindow(h, 4) != root || !IsWindow(h, "#32770")) return true;
            if (found != 0 || !IsWindowEnabled(h) || Caption(h) != route.title) found = -1;
            else found = 1;
            return true;
        }, IntPtr.Zero));
        return found;
    }

    static string KiCad(string key)
    {
        Dialog route;
        Require(Dialogs().TryGetValue(key, out route));
        Require(IsWindow(root,"wxWindowNR") && GetWindow(root,4) == IntPtr.Zero &&
                Caption(root).EndsWith(app == "pcbnew" ? "PCB Editor" : "Schematic Editor", StringComparison.Ordinal));
        if (DialogState(route) == 1) return "present";
        Check();
        stage = "menu";
        IntPtr bar = GetMenu(root);
        int parent = UniqueItem(bar, route.menu);
        IntPtr menu = GetSubMenu(bar, parent);
        int index = UniqueItem(menu, route.item);
        uint id = GetMenuItemID(menu, index);
        Require(id > 0 && id < 65536 && GetSubMenu(menu, index) == IntPtr.Zero);
        Box rect;
        Require(GetMenuItemRect(root, bar, parent, out rect));
        PointAt(Rectangle.FromLTRB(rect.left, rect.top, rect.right, rect.bottom), route.menu + " → " + route.item);
        stage = "changed";
        var before = new HashSet<IntPtr>();
        Require(EnumThreadWindows(thread, delegate(IntPtr h, IntPtr ignored) { before.Add(h); return true; }, IntPtr.Zero));
        Require(DialogState(route) == 0 && GetMenu(root) == bar && UniqueItem(bar, route.menu) == parent &&
                GetSubMenu(bar, parent) == menu && UniqueItem(menu, route.item) == index &&
                GetMenuItemID(menu, index) == id && GetSubMenu(menu, index) == IntPtr.Zero);
        Check();
        // A single WM_COMMAND with the live native ID. Never send a key sequence,
        // forward a model-supplied ID, press OK, or retry an uncertain dispatch.
        Require(PostMessage(root, 0x0111, new IntPtr((int)id), IntPtr.Zero));
        stage = "verify";
        long deadline = timer.ElapsedMilliseconds + 3500;
        do {
            if (!IsWindow(root,"wxWindowNR")) break;
            int state = DialogState(route, before);
            if (state == 1) return "opened";
            if (state != 0) break;
            Thread.Sleep(30);
        } while (timer.ElapsedMilliseconds < deadline);
        return "verify";
    }
}
