// VLC's Qt 5 menu exposes a closed Tools branch through MSAA. Resolve only
// built-in navigation items. Never traverse the playlist or read media fields.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Accessibility;

public sealed class VlcTools
{
    delegate bool Visitor(IntPtr h, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumThreadWindows(uint tid, Visitor visitor, IntPtr data);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, int which);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder s,int n);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder s,int n);
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h,uint id,ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IAccessible obj);
    [DllImport("oleacc.dll")] static extern int AccessibleChildren(IAccessible parent,int start,int count,
        [Out,MarshalAs(UnmanagedType.LPArray,SizeParamIndex=2)] object[] dest,out int read);

    const int Client = 10, MenuBar = 2, Popup = 11, Item = 12, Dialog = 18, Tabs = 60, Tab = 37;
    const int Invisible = 0x8000, Unsafe = 1 | 0x10000 | 0x20000000; // disabled, offscreen, protected
    const string Frame = "Qt5QWindowIcon", Tool = "Qt5QWindowToolSaveBits";
    sealed class Route {
        public readonly string label, title, tab, page;
        public Route(string label, string title, string tab = null, string page = null)
        { this.label = label; this.title = title; this.tab = tab; this.page = page; }
    }
    static readonly Dictionary<string,Route> Routes = new Dictionary<string,Route> {
        {"vlcprefs", new Route("Preferences Ctrl+P","Simple Preferences")},
        {"vlceffects", new Route("Effects and Filters Ctrl+E","Adjustments and Effects","Audio Effects")},
        {"vlcvideo", new Route("Effects and Filters Ctrl+E","Adjustments and Effects","Video Effects")},
        {"vlcsync", new Route("Track Synchronization Alt+T","Adjustments and Effects","Synchronization")},
        {"vlcinfo", new Route("Media Information Ctrl+I","Current Media Information","General Alt+G")},
        {"vlccodec", new Route("Codec Information Ctrl+J","Current Media Information","Codec Alt+d")},
        {"vlctoolbars", new Route("Customize Interface... Alt+z","Toolbars Editor","Main Toolbar")}
    };
    static readonly string[] Outer = { "Audio Effects", "Video Effects", "Synchronization" };
    static readonly string[] Audio = { "Equalizer", "Compressor", "Spatializer", "Stereo Widener", "Advanced" };
    static readonly string[] Video = { "Essential", "Crop", "Colors", "Geometry", "Overlay", "Advanced" };
    static VlcTools()
    {
        Routes.Add("vlcequalizer", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Audio Effects", "Equalizer"));
        Routes.Add("vlccompressor", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Audio Effects", "Compressor"));
        Routes.Add("vlcspatializer", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Audio Effects", "Spatializer"));
        Routes.Add("vlcwidener", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Audio Effects", "Stereo Widener"));
        Routes.Add("vlcaudioadvanced", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Audio Effects", "Advanced"));
        Routes.Add("vlcessential", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Video Effects", "Essential"));
        Routes.Add("vlccrop", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Video Effects", "Crop"));
        Routes.Add("vlccolors", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Video Effects", "Colors"));
        Routes.Add("vlcgeometry", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Video Effects", "Geometry"));
        Routes.Add("vlcoverlay", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Video Effects", "Overlay"));
        Routes.Add("vlcvideoadvanced", new Route("Effects and Filters Ctrl+E", "Adjustments and Effects", "Video Effects", "Advanced"));
    }
    readonly IntPtr root;
    readonly int pid;
    readonly uint thread;
    readonly WaitHandle cancel;
    readonly Action<Rectangle,string> point;
    readonly Stopwatch clock = Stopwatch.StartNew();

    public VlcTools(IntPtr root,int pid,WaitHandle cancel,Action<Rectangle,string> point)
    {
        this.root = root;
        this.pid = pid;
        this.cancel = cancel;
        this.point = point;
        int owner;
        thread = GetWindowThreadProcessId(root,out owner);
        Require(thread != 0 && owner == pid);
    }

    static void Require(bool ok) { if (!ok) throw new InvalidOperationException(); }

    bool Window(IntPtr h,string kind)
    {
        int owner;
        var text = new StringBuilder(96);
        return GetWindowThreadProcessId(h,out owner) == thread && owner == pid &&
            IsWindowVisible(h) && !IsIconic(h) && GetClassName(h,text,text.Capacity)>0 && text.ToString()==kind;
    }

    void Check()
    {
        Require(!cancel.WaitOne(0) && clock.ElapsedMilliseconds < 6500 && Window(root,Frame) &&
                GetWindow(root,4) == IntPtr.Zero && IsWindowEnabled(root));
    }

    static IAccessible ClientObject(IntPtr window)
    {
        var iid = typeof(IAccessible).GUID;
        IAccessible node;
        Require(AccessibleObjectFromWindow(window,0xfffffffc,ref iid,out node) == 0 && node != null);
        return node;
    }

    static IEnumerable<IAccessible> Children(IAccessible parent,int role,bool hidden = false)
    {
        int count = parent.accChildCount, read;
        Require(count > 0 && count <= 64);
        object[] nodes = new object[count];
        Require(AccessibleChildren(parent,0,count,nodes,out read) == 0 && read == count);
        return nodes.Cast<IAccessible>().Where(n => (int)n.get_accRole(0) == role &&
            ((int)n.get_accState(0) & (Unsafe | Invisible)) == (hidden ? Invisible : 0));
    }

    static Rectangle Bounds(IAccessible item)
    {
        int x,y,w,h;
        item.accLocation(out x,out y,out w,out h,0);
        Require(w>0 && h>0 && w<=8192 && h<=8192);
        return new Rectangle(x,y,w,h);
    }

    IAccessible Command(Route route,out Rectangle anchor)
    {
        var frame = ClientObject(root);
        Require((int)frame.get_accRole(0) == 9 && ((int)frame.get_accState(0) & (Unsafe|Invisible)) == 0);
        var bar = Children(frame,MenuBar).Single();
        var tools = Children(bar,Item).Single(n => n.get_accName(0) == "Tools Alt+s");
        anchor = Bounds(tools);
        Require(tools.get_accDefaultAction(0) == "ShowMenu" && Bounds(bar).Contains(anchor));
        // Qt makes Press available on a closed menu. Invoking ShowMenu first
        // leaves a second popup behind the dialog and can steal input.
        var menu = Children(tools,Popup,true).Single();
        var leaf = Children(menu,Item,true).Single(n => n.get_accName(0) == route.label);
        Require(leaf.accChildCount == 0 && leaf.get_accDefaultAction(0) == "Press");
        return leaf;
    }

    List<IntPtr> OtherWindows()
    {
        var result = new List<IntPtr>();
        Require(EnumThreadWindows(thread,delegate(IntPtr h,IntPtr ignored) {
            if (h != root && IsWindowVisible(h)) result.Add(h);
            return result.Count <= 16;
        },IntPtr.Zero));
        return result;
    }

    bool At(IntPtr window,Route route)
    {
        bool info = route.title == "Current Media Information";
        string kind = route.title == "Adjustments and Effects" ? Tool : Frame;
        if (!Window(window,kind) || !IsWindowEnabled(window) ||
            GetWindow(window,4) != (info ? IntPtr.Zero : root)) return false;
        var title = new StringBuilder(100);
        if (GetWindowText(window,title,title.Capacity) != route.title.Length || title.ToString() != route.title)
            return false;
        var dialog = ClientObject(window);
        if ((int)dialog.get_accRole(0) != (info ? Client : Dialog) ||
            ((int)dialog.get_accState(0) & (Unsafe|Invisible)) != 0) return false;
        if (route.tab == null) return Children(dialog,16).Count() == 1 && Children(dialog,20).Count() == 2;
        // The Qt tab list's accessible name tracks its selected page.
        // The individual tab flags do not reliably report selection.
        var bar = Children(dialog,Client).SelectMany(n => Children(n,Tabs)).Single();
        return bar.get_accName(0) == route.tab && Children(bar,Tab).Count(n => n.get_accName(0) == route.tab) == 1;
    }

    // Follow only the visible Qt tab strips. Do not visit the controls on an effects page.
    IAccessible EffectTab(IntPtr window, Route route, bool nested, out Rectangle box, out string selected)
    {
        Require(OtherWindows().Single() == window);
        if (nested) Require(At(window, route));
        else Require(At(window, Routes["vlceffects"]) || At(window, Routes["vlcsync"]) ||
                     At(window, Routes["vlcvideo"]));
        var containers = Children(ClientObject(window), Client);
        if (nested)
            foreach (int role in new[] {16, Client, Client})
                containers = containers.Where(n => n.accChildCount > 0).SelectMany(n => Children(n, role)).ToArray();
        var bar = containers.Where(n => n.accChildCount > 0).SelectMany(n => Children(n, Tabs)).Single();
        var names = !nested ? Outer : route.tab == "Audio Effects" ? Audio : Video;
        var tabs = Children(bar, Tab).ToArray();
        Require(tabs.Select(n => n.get_accName(0)).SequenceEqual(names));
        selected = bar.get_accName(0);
        Require(names.Contains(selected));
        var tab = tabs[Array.IndexOf(names, nested ? route.page : route.tab)];
        Require(tab.accChildCount == 0 && tab.get_accDefaultAction(0) == "Press");
        // Qt can clip the last tab horizontally. Only the overlay uses the
        // rectangle. Press targets the verified accessible object, never pixels.
        var strip = Bounds(bar);
        var full = Bounds(tab);
        box = Rectangle.Intersect(strip, full);
        Require(box.Height == full.Height && (nested ? box.Width > 0 : box == full));
        return tab;
    }

    string SelectEffect(IntPtr window, Route route, bool nested)
    {
        Check();
        Rectangle box, latest;
        string original, current;
        string target = nested ? route.page : route.tab;
        EffectTab(window, route, nested, out box, out original);
        if (original == target) return "present";
        Check();
        point(box, target);
        var tab = EffectTab(window, route, nested, out latest, out current);
        Require(box == latest && current == original && OtherWindows().Single() == window);
        Check();
        tab.accDoDefaultAction(0);
        long until = clock.ElapsedMilliseconds + 1200;
        do {
            Check();
            EffectTab(window, route, nested, out latest, out current);
            if (current == target) return "opened";
            if (current != original) return "changed";
            Thread.Sleep(30);
        } while (clock.ElapsedMilliseconds < until);
        return "verify";
    }

    string ShowEffects(IntPtr window, Route route, bool opened)
    {
        string outer = SelectEffect(window, route, false);
        if (outer != "present" && outer != "opened") return outer;
        string inner = route.page == null ? "present" : SelectEffect(window, route, true);
        return inner == "present" && (opened || outer == "opened") ? "opened" : inner;
    }

    public string Open(string key)
    {
        string stage = "window";
        try {
            var route = Routes[key];
            Check();
            var before = OtherWindows();
            if (before.Count != 0) {
                if (before.Count == 1 && route.title == "Adjustments and Effects") {
                    stage = "changed";
                    return ShowEffects(before[0],route,false);
                }
                return before.Count == 1 && At(before[0],route) ? "present" : "window";
            }
            stage = "menu";
            Rectangle box, latest;
            Command(route,out box);
            Check();
            point(box,"Tools → "+route.label.Substring(0,route.label.LastIndexOf(' ')));
            stage = "changed";
            var item = Command(route,out latest);
            Require(box == latest && OtherWindows().Count == 0);
            Check();
            stage = "verify";
            item.accDoDefaultAction(0);
            // Only an owned effects tool permits subsequent tab actions.
            // Other dialogs are observed without further input.
            long until = clock.ElapsedMilliseconds + 3000;
            do {
                if (!Window(root,Frame)) break;
                var now = OtherWindows();
                if (now.Count > 1) break;
                if (now.Count == 1) {
                    // A new Qt window can become visible before the tab
                    // provider is ready. Retry only the read, never the Press.
                    bool effectsReady = false;
                    try {
                        if (At(now[0],route) && route.page == null) return "opened";
                        effectsReady = route.title == "Adjustments and Effects" &&
                            (At(now[0],Routes["vlceffects"]) || At(now[0],Routes["vlcvideo"]) ||
                             At(now[0],Routes["vlcsync"]));
                    }
                    catch (InvalidOperationException) {}
                    catch (COMException) {}
                    // Keep the second action outside the read retry block.
                    if (effectsReady) {
                        stage = "changed";
                        return ShowEffects(now[0],route,true);
                    }
                }
                Thread.Sleep(35);
            } while (clock.ElapsedMilliseconds < until);
        } catch (Exception) {}
        return stage;
    }
}
