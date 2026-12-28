// KiCad's native preferences tree may appear as a generic UIA pane.
// Continue only on an actual SysTreeView32 under the same checked dialog.
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Automation;
using Accessibility;

static partial class TreeNav
{
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder text, int size);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder text, int size);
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

    static AutomationElement PreferencesTree(AutomationElement root)
    {
        var title = new StringBuilder(64);
        Require(owner != IntPtr.Zero && ClassOf(owner) == "wxWindowNR" && ClassOf(window) == "#32770" &&
                GetWindowText(window,title,title.Capacity) == 11 && title.ToString() == "Preferences");
        var trees = root.FindAll(TreeScope.Descendants, new OrCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Tree),
            new PropertyCondition(AutomationElement.ClassNameProperty,"SysTreeView32")));
        Require(trees.Count == 1,trees.Count > 1 ? "ambiguous" : "unavailable");
        var c = trees[0].Current;
        Require((c.ControlType == ControlType.Pane || c.ControlType == ControlType.Tree) &&
                c.ClassName == "SysTreeView32" && c.ProcessId == app.Id);
        return trees[0];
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

    static Target ClassicPage(AutomationElement tree, int level)
    {
        var h = new IntPtr(tree.Current.NativeWindowHandle);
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
            string binding = "native:" + h + ":" + item + ":" + id;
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
            Require(width > 0 && height > 0 && tree.Current.BoundingRectangle.Contains(
                left+width/2,top+height/2));
            if (level == labels.Length-1) {
                bool done = current == item;
                Require(done == ((state & 2) != 0));
                if (selected == null) selected = current.ToString();
                Require(selected == current.ToString() || (pending && done),"changed");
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
