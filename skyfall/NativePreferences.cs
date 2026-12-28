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
        public IntPtr bar, group;
        public int heading, index;
        public string parent, command;
        public uint id;
        public Rectangle box;

        public bool Same(NativeRoute other)
        {
            return bar == other.bar && group == other.group && parent == other.parent &&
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
        var parents = new HashSet<string>();
        for (int i = 0; i < count; ++i) {
            string parent = MenuText(bar,i);
            if (!MenuNames.Parents.Contains(parent)) continue;
            Require(parents.Add(parent),"ambiguous");
            IntPtr group = GetSubMenu(bar,i);
            if (group == IntPtr.Zero) continue;
            int size = CountItems(group);
            for (int j = 0; j < size; ++j) {
                string title = MenuText(group,j);
                string key = MenuNames.Commands.FirstOrDefault(x => title == x || title == x+"..." || title == x+"\u2026");
                if (key == null) continue;
                Require(route == null,"ambiguous");
                // An enabled, plain command. Never a checkmark, owner-drawn,
                // separator, system command, submenu or disabled item.
                var leaf = new ItemInfo { size = (uint)Marshal.SizeOf(typeof(ItemInfo)), mask = 0x10f };
                Require(GetMenuItemInfo(group,j,true,ref leaf) && leaf.type == 0 && leaf.state == 0 &&
                    leaf.on == IntPtr.Zero && leaf.off == IntPtr.Zero && leaf.sub == IntPtr.Zero &&
                    (GetMenuState(bar,i,0x400) & 0xff) == 0x10 && leaf.id > 15 && leaf.id < 0xf000,"changed");
                MenuRect rect;
                Require(GetMenuItemRect(window,bar,i,out rect));
                var box = Rectangle.FromLTRB(rect.left,rect.top,rect.right,rect.bottom);
                Require(box.Width > 0 && box.Height > 0 && box.Width < 1024 && box.Height < 200 &&
                    WindowFromPoint(new Point(box.Left+box.Width/2,box.Top+box.Height/2)) == window);
                route = new NativeRoute { bar = bar, group = group, heading = i, index = j, parent = parent,
                    command = key, id = leaf.id, box = box };
            }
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
        Require(PointAt(new Target(route.box,null,false,false),route.parent + " → " + route.command));
        foreach (string step in new[] { "inspect " + route.parent, "invoke " + route.command }) {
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
