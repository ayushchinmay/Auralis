// Read a standard Win32 menu without expanding it. A command can come only
// from the live menu of this picked, unowned, non-elevated application.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;

static partial class TreeNav
{
    [StructLayout(LayoutKind.Sequential)]
    struct MenuStyle
    {
        public uint size, mask, style, maxHeight;
        public IntPtr background;
        public uint help;
        public UIntPtr data;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct MenuRect { public int left, top, right, bottom; }
    [StructLayout(LayoutKind.Sequential)]
    struct ItemInfo
    {
        public uint size, mask, type, state, id;
        public IntPtr sub, on, off, data, text;
        public uint length;
        public IntPtr bitmap;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct GuiState
    {
        public int size, flags;
        public IntPtr active, focus, capture, menu, sizing, caret;
        public MenuRect box;
    }
    [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool GetMenuInfo(IntPtr menu, ref MenuStyle info);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool GetMenuItemInfo(
        IntPtr menu, int position, bool byPosition, ref ItemInfo info);
    [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint id, ref GuiState info);
    [DllImport("user32.dll")] static extern int GetMenuItemCount(IntPtr menu);
    [DllImport("user32.dll")] static extern IntPtr GetSubMenu(IntPtr menu, int position);
    [DllImport("user32.dll")] static extern uint GetMenuItemID(IntPtr menu, int position);
    [DllImport("user32.dll")] static extern uint GetMenuState(IntPtr menu, int position, uint flags);
    [DllImport("user32.dll")] static extern bool GetMenuItemRect(IntPtr h, IntPtr menu, int position, out MenuRect rect);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetMenuString(
        IntPtr menu, int position, StringBuilder label, int length, uint flags);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint message, IntPtr w, IntPtr l);

    sealed class NativeRoute
    {
        public IntPtr bar, group, branch;
        public int heading, index, middle;
        public string parent, command, category, title;
        public string Path { get { return category == null ? parent : parent + " " + category; } }
        public uint id;
        public Rectangle box;

        public bool Same(NativeRoute other)
        {
            return bar == other.bar && group == other.group && parent == other.parent &&
                branch == other.branch && middle == other.middle && category == other.category && title == other.title &&
                heading == other.heading && index == other.index && command == other.command &&
                id == other.id && box == other.box;
        }
    }

    static int CountItems(IntPtr menu)
    {
        var info = new MenuStyle { size = (uint)Marshal.SizeOf(typeof(MenuStyle)), mask = 0x10 };
        // MNS_NOTIFYBYPOS menus do not dispatch WM_COMMAND by identifier.
        Require(menu != IntPtr.Zero && GetMenuInfo(menu,ref info) && (info.style & 0x08000000) == 0);
        int count = GetMenuItemCount(menu);
        Require(count >= 0 && count <= 128);
        return count;
    }

    static string MenuText(IntPtr menu, int index)
    {
        var label = new StringBuilder(160);
        int n = GetMenuString(menu,index,label,label.Capacity,0x400);
        if (n <= 0 || n == label.Capacity-1) return "";
        string text = label.ToString().Split('\t')[0];
        int key = text.IndexOf('&');
        if (key >= 0 && key + 1 < text.Length && Char.IsLetter(text[key+1])) text = text.Remove(key,1);
        return text.ToLowerInvariant();
    }

    static int Occurrences(IntPtr menu, uint wantedId, int depth, ref int budget, HashSet<IntPtr> seen)
    {
        Check();
        Require(depth < 8 && seen.Add(menu));
        int count = CountItems(menu), matches = 0;
        budget -= count;
        Require(budget >= 0);
        for (int i = 0; i < count; ++i) {
            IntPtr child = GetSubMenu(menu,i);
            if (child != IntPtr.Zero) matches += Occurrences(child,wantedId,depth+1,ref budget,seen);
            else if (GetMenuItemID(menu,i) == wantedId) ++matches;
        }
        return matches;
    }

    static ItemInfo PlainMenuItem(IntPtr menu, int position, IntPtr child)
    {
        var info = new ItemInfo { size = (uint)Marshal.SizeOf(typeof(ItemInfo)), mask = 0x10f };
        Require(GetMenuItemInfo(menu,position,true,ref info) && info.type == 0 && info.state == 0 &&
                info.on == IntPtr.Zero && info.off == IntPtr.Zero && info.sub == child,"changed");
        return info;
    }

    static void InspectGroup(IntPtr bar, int heading, string parent, IntPtr group, int middle,
                             IntPtr branch, string category, ref NativeRoute route, ref int capacity)
    {
        Check();
        int count = CountItems(branch);
        capacity -= count;
        Require(capacity >= 0);
        for (int j = 0; j < count; ++j) {
            string title = MenuText(branch,j);
            string key = MenuNames.Commands.FirstOrDefault(x => title == x || title == x+"..." || title == x+"\u2026");
            if (key == null) continue;
            IntPtr child = GetSubMenu(branch,j);
            if (child != IntPtr.Zero) {
                // One exact settings category only. Never descend into documents or arbitrary folders.
                Require(category == null && title == key && child != group && child != bar,"changed");
                PlainMenuItem(branch,j,child);
                InspectGroup(bar,heading,parent,group,j,child,key,ref route,ref capacity);
                continue;
            }
            if (parent == "file" && category == null) continue;
            Require(route == null,"ambiguous");
            PlainMenuItem(bar,heading,group);
            var leaf = PlainMenuItem(branch,j,IntPtr.Zero);
            Require((GetMenuState(bar,heading,0x400) & 0xff) == 0x10 && leaf.id > 15 && leaf.id < 0xf000,"changed");
            MenuRect rect;
            Require(GetMenuItemRect(window,bar,heading,out rect));
            var box = Rectangle.FromLTRB(rect.left,rect.top,rect.right,rect.bottom);
            Require(box.Width > 0 && box.Height > 0 && box.Width < 1024 && box.Height < 200 &&
                WindowFromPoint(new Point(box.Left+box.Width/2,box.Top+box.Height/2)) == window);
            route = new NativeRoute { bar = bar, group = group, heading = heading, index = j, parent = parent,
                middle = middle, branch = branch, category = category, title = title,
                command = key, id = leaf.id, box = box };
        }
    }

    static NativeRoute ResolveMenu()
    {
        Check();
        var gui = new GuiState { size = Marshal.SizeOf(typeof(GuiState)) };
        Require(GetGUIThreadInfo(thread,ref gui));
        Require(gui.menu == IntPtr.Zero && gui.capture == IntPtr.Zero && (gui.flags & 0x1e) == 0);
        IntPtr popup = GetWindow(window,6);
        Require(popup == window || popup == IntPtr.Zero);
        IntPtr bar = GetMenu(window);
        int count = CountItems(bar);
        Require(count > 0 && count <= 32);
        NativeRoute route = null;
        int capacity = 1024;
        var parents = new HashSet<string>();
        for (int i = 0; i < count; ++i) {
            string parent = MenuText(bar,i);
            if (!MenuNames.Parents.Contains(parent) && parent != "file") continue;
            Require(parents.Add(parent),"ambiguous");
            IntPtr group = GetSubMenu(bar,i);
            if (group != IntPtr.Zero)
                InspectGroup(bar,i,parent,group,-1,group,null,ref route,ref capacity);
        }
        if (route == null) return null;
        int budget = 1024;
        Require(Occurrences(bar,route.id,0,ref budget,new HashSet<IntPtr>()) == 1,"ambiguous");
        Check();
        return route;
    }

    static string NativePreferences(bool locate)
    {
        var route = ResolveMenu();
        if (route == null) return "missing";
        if (locate && remaining < 3) return "budget";
        Require(PointAt(new Target(route.box,null,false,false),route.Path.Replace(" "," → ") + " → " + route.command));
        foreach (string step in new[] { "inspect " + route.Path, "invoke " + route.command }) {
            PermitMenu(step);
            var live = ResolveMenu();
            Require(live != null && route.Same(live));
        }
        Check();
        pending = true;
        Require(PostMessage(window,0x111,new IntPtr((int)route.id),IntPtr.Zero));
        pending = false;
        return "dispatched";
    }
}
