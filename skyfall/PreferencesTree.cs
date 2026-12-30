// A native preferences tree may appear as a generic UIA pane.
// Continue only on an actual SysTreeView32 under the same checked dialog.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;
using Accessibility;

static partial class TreeNav
{
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder text, int size);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder text, int size);
    [DllImport("user32.dll", EntryPoint="GetWindowLongW", ExactSpelling=true)]
    static extern int TreeStyle(IntPtr h, int index);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(
        IntPtr h, uint message, IntPtr w, IntPtr l, uint flags, uint timeout, out IntPtr result);
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h, uint obj, ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IAccessible accessible);

    static string ClassOf(IntPtr h)
    {
        var s = new StringBuilder(64);
        Require(GetClassName(h,s,s.Capacity) > 0);
        return s.ToString();
    }

    delegate bool ChildVisitor(IntPtr h, IntPtr argument);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent, ChildVisitor visit, IntPtr argument);
    [StructLayout(LayoutKind.Sequential)]
    struct ClientBounds { public int left, top, right, bottom; }
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr hwnd, out ClientBounds box);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr hwnd, ref Point point);

    // The MSAA provider and the drawing helper can use different DPI
    // contexts. Match their client rectangles without assuming a monitor scale.
    static Rectangle PhysicalRow(IntPtr h, IAccessible acc, Rectangle row)
    {
        int x, y, w, height;
        acc.accLocation(out x,out y,out w,out height,0);
        var logical = new Rectangle(x,y,w,height);
        Require(w > 0 && height > 0 && logical.Contains(row));
        ClientBounds physical;
        var origin = new Point(0,0);
        Require(GetClientRect(h,out physical) && ClientToScreen(h,ref origin));
        double sx = (double)physical.right / w, sy = (double)physical.bottom / height;
        Require(sx >= .5 && sx <= 4 && Math.Abs(sx-sy) < .025);
        var box = Rectangle.FromLTRB(origin.X + (int)Math.Round((row.Left-x)*sx),
            origin.Y + (int)Math.Round((row.Top-y)*sy),origin.X + (int)Math.Round((row.Right-x)*sx),
            origin.Y + (int)Math.Round((row.Bottom-y)*sy));
        Require(box.Width > 0 && box.Height > 0 &&
                WindowFromPoint(new Point(box.Left+box.Width/2,box.Top+box.Height/2)) == h);
        return box;
    }

    static IntPtr Ancestor(IntPtr h, int levels)
    {
        int pid;
        for (int n = 0; n < levels; ++n) {
            Require(h != IntPtr.Zero && GetWindowThreadProcessId(h,out pid) == thread && pid == app.Id);
            h = GetAncestor(h,1);  // GA_PARENT, never cross an owner boundary
        }
        return h;
    }

    static AutomationElement PreferencesTree(AutomationElement root)
    {
        var title = new StringBuilder(64);
        Require(owner != IntPtr.Zero && ClassOf(owner) == "wxWindowNR" && ClassOf(window) == "#32770" &&
                GetWindowText(window,title,title.Capacity) > 0 && (audacity ?
                    (title.ToString().StartsWith("Preferences: ",StringComparison.Ordinal) && !IsWindowEnabled(owner)) :
                    title.ToString() == "Preferences"));
        // Only signed KiCad and Audacity modals use this adapter. Enumerating
        // HWNDs avoids requesting UIA descendants of the entire shortcuts
        // table every time the selection needs to be checked.
        var trees = new List<IntPtr>();
        int visited = 0;
        bool valid = true;
        Require(window != IntPtr.Zero && root.Current.ProcessId == app.Id);
        var className = new StringBuilder(128);
        EnumChildWindows(window,delegate(IntPtr h,IntPtr unused) {
            if (++visited > 2048 || GetClassName(h,className,className.Capacity) == 0) {
                valid = false;
                return false;
            }
            if (className.ToString() == "SysTreeView32") trees.Add(h);
            return trees.Count <= 8;
        },IntPtr.Zero);
        Check();
        Require(valid && trees.Count > 0 && trees.Count <= (audacity ? 1 : 8));
        // The KiCad 10 navigator is three native child levels below
        // Preferences. Toolbar customization creates a second tree in
        // the page body. Never read labels from that nested tree.
        IntPtr match = IntPtr.Zero;
        foreach (IntPtr h in trees) {
            Require(GetAncestor(h,2) == window);
            if (Ancestor(h,audacity ? 2 : 3) != window) continue;
            Require(match == IntPtr.Zero,"ambiguous");
            match = h;
        }
        Require(match != IntPtr.Zero);
        foreach (IntPtr h in trees)
            if (h != match) Require(Ancestor(h,3) == Ancestor(match,1),"ambiguous");
        CheckClassicStyle(match);
        CheckNavigationRoots(match);
        var tree = AutomationElement.FromHandle(match);
        var c = tree.Current;
        Require((c.ControlType == ControlType.Pane || c.ControlType == ControlType.Tree) &&
                c.ClassName == "SysTreeView32" && c.ProcessId == app.Id && new IntPtr(c.NativeWindowHandle) == match);
        return tree;
    }

    // Only scalar tree relations and expand. Never send pointers, item
    // text, arbitrary user data, simulated input or command identifiers.
    const uint NextItem = 0x110a, FromAccessible = 0x112a, ToAccessible = 0x112b, ExpandItem = 0x1102;
    static IntPtr Query(IntPtr h, uint message, IntPtr w, IntPtr l)
    {
        int pid;
        Check();
        Require(GetWindowThreadProcessId(h,out pid) == thread && pid == app.Id &&
                GetAncestor(h,2) == window && ClassOf(h) == "SysTreeView32" &&
                IsWindowVisible(h) && IsWindowEnabled(h));
        IntPtr result;
        Require(SendMessageTimeout(h,message,w,l,2,350,out result) != IntPtr.Zero);
        return result;
    }

    // Only the signed Audacity Audio Settings dialog uses this read.
    // No general edit reader, device names, or user-provided selectors.
    [DllImport("user32.dll", EntryPoint="SendMessageTimeoutW", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern IntPtr ReadCaption(IntPtr h, uint message, IntPtr capacity, StringBuilder text,
                                    uint flags, uint timeout, out IntPtr result);

    static string AudioText(IntPtr h, string kind)
    {
        Check();
        Require(audacity && Ancestor(h,1) != IntPtr.Zero && GetAncestor(h,2) == window &&
                ClassOf(h) == kind && IsWindowVisible(h) && IsWindowEnabled(h));
        IntPtr result;
        if (kind == "Edit") {
            Require((TreeStyle(h,-16) & 0xffff) == 0x80 &&
                    SendMessageTimeout(h,0xd2,IntPtr.Zero,IntPtr.Zero,2,250,out result) != IntPtr.Zero &&
                    result == IntPtr.Zero); // EM_GETPASSWORDCHAR
        }
        if (kind != "Static") {
            var node = AutomationElement.FromHandle(h);
            Require(node.Current.ProcessId == app.Id && !node.Current.IsPassword && !node.Current.IsOffscreen &&
                    node.Current.ControlType == (kind == "Edit" ? ControlType.Edit : ControlType.ComboBox));
        }
        var text = new StringBuilder(64);
        Require(ReadCaption(h,13,(IntPtr)text.Capacity,text,2,250,out result) != IntPtr.Zero &&
                result.ToInt64() == text.Length && text.Length < 63);
        return text.ToString();
    }

    static string AudioSnapshot(out IntPtr[] controls)
    {
        Check();
        var title = new StringBuilder(64);
        Require(labels.Length == 1 && labels[0] == "audio settings" && Read(0).done &&
                GetWindowText(window,title,title.Capacity) > 0 && title.ToString() == "Preferences: Audio Settings");
        var groups = new Dictionary<IntPtr,List<IntPtr>>();
        int count = 0;
        bool ok = true;
        EnumChildWindows(window,delegate(IntPtr h,IntPtr unused) {
            if (++count > 2048) return ok = false;
            if (!IsWindowVisible(h)) return true;
            int pid;
            if (GetWindowThreadProcessId(h,out pid) != thread || pid != app.Id) return ok = false;
            var parent = GetAncestor(h,1);
            if (!groups.ContainsKey(parent)) groups[parent] = new List<IntPtr>();
            groups[parent].Add(h);
            return true;
        },IntPtr.Zero);
        Require(ok);
        IntPtr rates = IntPtr.Zero, latency = IntPtr.Zero;
        foreach (var group in groups) {
            var fields = group.Value;
            if (ClassOf(group.Key) != "Button" || (TreeStyle(group.Key,-16) & 15) != 7) continue;
            string shape = String.Join(" ",fields.ConvertAll(ClassOf));
            if (shape == "Static ComboBox Edit Button Static ComboBox Edit Static ComboBox" &&
                AudioText(fields[0],"Static") == "&Project Sample Rate:" &&
                AudioText(fields[4],"Static") == "D&efault Sample Rate:" &&
                AudioText(fields[7],"Static") == "Default Sample &Format:") {
                Require(rates == IntPtr.Zero);
                rates = group.Key;
            }
            if (shape == "Static Edit Static Static Edit Static" &&
                AudioText(fields[0],"Static") == "&Buffer length:" &&
                AudioText(fields[2],"Static") == "milliseconds" &&
                AudioText(fields[3],"Static") == "&Latency compensation:" &&
                AudioText(fields[5],"Static") == "milliseconds") {
                Require(latency == IntPtr.Zero);
                latency = group.Key;
            }
        }
        Require(rates != IntPtr.Zero && latency != IntPtr.Zero && Ancestor(rates,1) == Ancestor(latency,1));
        controls = new[]{rates,latency,groups[rates][1],groups[rates][5],groups[latency][1]};
        string project = AudioText(controls[2],"ComboBox"), standard = AudioText(controls[3],"ComboBox");
        string buffer = AudioText(controls[4],"Edit");
        Require(Regex.IsMatch(project,@"\A[1-9][0-9]{3,5} Hz\z") &&
                Regex.IsMatch(standard,@"\A[1-9][0-9]{3,5} Hz\z") &&
                Regex.IsMatch(buffer,@"\A[1-9][0-9]{0,3}\z"));
        Check();
        return project.Split(' ')[0] + " " + standard.Split(' ')[0] + " " + buffer;
    }

    static string[] classicBindings;
    static readonly string[] ClassicGroups = {
        "common", "pcb editor", "schematic editor", "gerbview", "3d viewer",
        "footprint editor", "symbol editor", "page layout editor"
    };

    static string ClassicBinding(IntPtr h, IntPtr node, int id)
    {
        return "native:" + h + ":" + node + ":" + id;
    }

    static void CheckClassicStyle(IntPtr h)
    {
        // Reject editable labels and any active in-place editor before
        // asking MSAA for an item name. TVM_GETEDITCONTROL is scalar.
        int style = TreeStyle(h,-16);
        Require(style != 0 && (style & 8) == 0 && Query(h,0x110f,IntPtr.Zero,IntPtr.Zero) == IntPtr.Zero);
    }

    sealed class ClassicNode
    {
        public IntPtr item;
        public int id;
        public string label;
    }

    static int ClassicId(IntPtr h, IAccessible acc, IntPtr parent, IntPtr node)
    {
        int id = checked((int)Query(h,ToAccessible,node,IntPtr.Zero).ToInt64());
        Require(id > 0 && Query(h,FromAccessible,(IntPtr)id,IntPtr.Zero) == node &&
                Query(h,NextItem,(IntPtr)3,node) == parent, "changed");
        Require((int)acc.get_accRole(id) == 36 && ((int)acc.get_accState(id) & 0x20000000) == 0);
        return id;
    }

    static void CheckNavigationRoots(IntPtr h)
    {
        Guid iid = typeof(IAccessible).GUID;
        IAccessible acc;
        Require(AccessibleObjectFromWindow(h,0xfffffffc,ref iid,out acc) == 0 &&
                (int)acc.get_accRole(0) == 35 && acc.accChildCount >= 3 && acc.accChildCount <= 256);
        IntPtr node = Query(h,NextItem,IntPtr.Zero,IntPtr.Zero);
        var roots = audacity ? new[] { "Audio Settings", "Playback", "Recording" } :
                               new[] { "Common", "Mouse and Touchpad", "Hotkeys" };
        foreach (string label in roots) {
            Require(node != IntPtr.Zero);
            int id = ClassicId(h,acc,IntPtr.Zero,node);
            Require(acc.get_accName(id) == label,"changed");
            node = Query(h,NextItem,(IntPtr)1,node);
        }
    }

    // TVGN_CHILD and TVGN_NEXT enumerate materialized children even on
    // collapsed branches. Discovery never expands or selects an item.
    static void ScanClassic(IntPtr h, IAccessible acc, string[] wanted, int count,
                            HashSet<IntPtr> seen, List<ClassicNode> path, ref ClassicNode[] hit)
    {
        IntPtr parent = path.Count == 0 ? IntPtr.Zero : path[path.Count-1].item;
        var first = Query(h,NextItem,(IntPtr)(path.Count == 0 ? 0 : 4),parent);
        for (var node = first; node != IntPtr.Zero; node = Query(h,NextItem,(IntPtr)1,node)) {
            Require(path.Count < 5 && seen.Count < count && seen.Add(node),"changed");
            int id = ClassicId(h,acc,parent,node);
            bool leaf = Query(h,NextItem,(IntPtr)4,node) == IntPtr.Zero;
            // A provider indicating an unloaded category cannot prove a
            // unique leaf. Do not open it to find out.
            if (leaf) Require(((int)acc.get_accState(id) & 0x600) == 0);
            string name = acc.get_accName(id);
            string label = Array.Find(leaf ? wanted : ClassicGroups,
                candidate => String.Equals(candidate,name,StringComparison.OrdinalIgnoreCase));
            path.Add(new ClassicNode { item = node, id = id, label = label });
            if (!leaf) ScanClassic(h,acc,wanted,count,seen,path,ref hit);
            else if (label != null) {
                // Count matching leaves under every parent, including
                // groups we would never permit as an expansion target.
                Require(hit == null,"ambiguous");
                hit = path.ToArray();
            }
            path.RemoveAt(path.Count-1);
        }
    }

    static string[] FindClassicPath(AutomationElement tree, string[] wanted)
    {
        classicBindings = null;
        Check();
        Require(kicad && Safe(tree) && tree.Current.ClassName == "SysTreeView32" &&
                wanted != null && wanted.Length >= 1 && wanted.Length <= 4);
        foreach (string label in wanted)
            Require(label != null && label.Length >= 2 && label.Length <= 48 &&
                    Regex.IsMatch(label,@"\A[a-z][a-z0-9]*(?:[ -][a-z0-9]+){0,5}\z"));
        var h = new IntPtr(tree.Current.NativeWindowHandle);
        CheckClassicStyle(h);
        const uint Count = 0x1105;
        int count = checked((int)Query(h,Count,IntPtr.Zero,IntPtr.Zero).ToInt64());
        Require(count > 0 && count <= 256);
        var current = Query(h,NextItem,(IntPtr)9,IntPtr.Zero);
        Guid iid = typeof(IAccessible).GUID;
        IAccessible acc;
        Require(AccessibleObjectFromWindow(h,0xfffffffc,ref iid,out acc) == 0 &&
                (int)acc.get_accRole(0) == 35 && ((int)acc.get_accState(0) & 0x20018001) == 0 &&
                acc.accChildCount > 0 && acc.accChildCount <= 256);
        var seen = new HashSet<IntPtr>();
        ClassicNode[] hit = null;
        ScanClassic(h,acc,wanted,count,seen,new List<ClassicNode>(),ref hit);
        CheckClassicStyle(h);
        Require(seen.Count == count && Query(h,Count,IntPtr.Zero,IntPtr.Zero) == (IntPtr)count &&
                Query(h,NextItem,(IntPtr)9,IntPtr.Zero) == current && Safe(tree) &&
                new IntPtr(tree.Current.NativeWindowHandle) == h,"changed");
        if (hit == null) return null;
        var result = new string[hit.Length];
        var bindings = new string[hit.Length];
        IntPtr parent = IntPtr.Zero;
        for (int i=0; i<hit.Length; ++i) {
            var part = hit[i];
            Require(part.label != null);
            Require(ClassicId(h,acc,parent,part.item) == part.id &&
                    String.Equals(acc.get_accName(part.id),part.label,StringComparison.OrdinalIgnoreCase) &&
                    ((int)acc.get_accState(part.id) & 0x200001) == 0x200000,"changed");
            result[i] = part.label;
            bindings[i] = ClassicBinding(h,part.item,part.id);
            parent = part.item;
        }
        Require(Query(h,NextItem,(IntPtr)4,parent) == IntPtr.Zero,"changed");
        Check();
        classicBindings = bindings;
        return result;
    }

    static Target ClassicPage(AutomationElement tree, int level)
    {
        var h = new IntPtr(tree.Current.NativeWindowHandle);
        if (classicBindings != null) CheckClassicStyle(h);
        Guid iid = typeof(IAccessible).GUID;
        IAccessible acc;
        var current = Query(h,NextItem,(IntPtr)9,IntPtr.Zero);
        Require(AccessibleObjectFromWindow(h,0xfffffffc,ref iid,out acc) == 0 &&
                (int)acc.get_accRole(0) == 35 && acc.accChildCount > 0 && acc.accChildCount <= 256);
        var parent = IntPtr.Zero;
        int budget = 256;
        for (int i=0; i<=level; ++i) {
            IntPtr item = IntPtr.Zero;
            int id = 0;
            var first = Query(h,NextItem,(IntPtr)(i == 0 ? 0 : 4),parent);
            for (var node = first; node != IntPtr.Zero; node = Query(h,NextItem,(IntPtr)1,node)) {
                Require(--budget >= 0);
                int key = checked((int)Query(h,ToAccessible,node,IntPtr.Zero).ToInt64());
                Require(key > 0 && (int)acc.get_accRole(key) == 36 && ((int)acc.get_accState(key) & 0x20000000) == 0);
                if (!String.Equals(acc.get_accName(key),labels[i],StringComparison.OrdinalIgnoreCase)) continue;
                Require(Query(h,FromAccessible,(IntPtr)key,IntPtr.Zero) == node &&
                        Query(h,NextItem,(IntPtr)3,node) == parent);
                Require(item == IntPtr.Zero,ids[i] == null ? "ambiguous" : "changed");
                item = node;
                id = key;
            }
            if (item == IntPtr.Zero) {
                Require(ids[i] == null,"changed");
                return null;
            }
            string binding = ClassicBinding(h,item,id);
            if (ids[i] == null) ids[i] = binding;
            Require(ids[i] == binding,"changed");
            int state = (int)acc.get_accState(id);
            // Exclude unavailable, protected, invisible or clipped items.
            Require((state & 0x20018001) == 0 && (state & 0x200000) != 0);
            if (i < level) {
                Require((state & 0x600) == 0x200,"changed");
                parent = item;
                continue;
            }
            int left, top, width, height;
            acc.accLocation(out left,out top,out width,out height,id);
            var box = new Rectangle(left,top,width,height);
            Require(width > 0 && height > 0);
            if (audacity) box = PhysicalRow(h,acc,box);
            Require(tree.Current.BoundingRectangle.Contains(box.Left+box.Width/2,box.Top+box.Height/2));
            if (level == labels.Length-1) {
                bool done = current == item;
                Require(done == ((state & 2) != 0));
                if (selected == null) selected = current.ToString();
                Require(selected == current.ToString() || (pending && done),"changed");
                // Pin follow-up timing reads to the verified destination after a page change.
                if (audacity && pending && done) selected = current.ToString();
                // SELFLAG_TAKESELECTION. Do not invoke the default action.
                return new Target(box,delegate {
                    Require(Query(h,FromAccessible,(IntPtr)id,IntPtr.Zero) == item);
                    Check();
                    acc.accSelect(2,id);
                },done,true);
            }
            Require((state & 0x600) == 0x200 || (state & 0x600) == 0x400,"missing");
            return new Target(box,delegate {
                Require(Query(h,ExpandItem,(IntPtr)2,item) != IntPtr.Zero);
            },(state & 0x200) != 0,false);
        }
        throw new InvalidOperationException();
    }
}
