// WPF exposes the contents of a menu only after its heading opens.
// Explore one branch at a time. Never use coordinates to dispatch.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Automation;

static partial class TreeNav
{
    // Resolve only the prevalidated WPF menu peer. Do not substitute
    // a coordinate click or retry if the provider rejects the action.
    static ILegacyAccessible MenuAction(AutomationElement item)
    {
        var node = PassiveNode(item, window, app.Id, Check, "changed");
        var action = (ILegacyAccessible)node.GetCurrentPattern(10018);
        Require(action != null && action.CurrentRole() == 0x0c, "changed"); // ROLE_SYSTEM_MENUITEM
        return action;
    }

    static void DispatchMenu(ILegacyAccessible action)
    {
        Check();
        pending = true;
        action.DoDefaultAction();
    }

    sealed class Heading
    {
        public string key;
        public AutomationElement item;
        public ExpandCollapsePattern expand;
        public Rectangle box;
    }

    sealed class MenuCommand
    {
        public string name, key;
        public AutomationElement leaf;
        public Heading branch;
        public Rectangle box;
        public IntPtr popup;
    }

    static Rectangle MenuBounds(AutomationElement item, out IntPtr surface)
    {
        var r = item.Current.BoundingRectangle;
        Require(!r.IsEmpty && r.Width >= 2 && r.Height >= 2 && r.Width <= 1024 && r.Height <= 200);
        var box = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
        var hit = WindowFromPoint(new Point(box.Left + box.Width/2,box.Top + box.Height/2));
        int pid;
        Require(GetWindowThreadProcessId(hit,out pid) == thread && pid == app.Id);
        surface = GetAncestor(hit,2);
        Require(surface != IntPtr.Zero && IsWindowVisible(surface) &&
                GetWindowThreadProcessId(surface,out pid) == thread && pid == app.Id);
        return box;
    }

    static bool MenuItemOf(AutomationElement parent, AutomationElement item)
    {
        object pattern;
        var c = item.Current;
        return c.ControlType == ControlType.MenuItem && c.FrameworkId == "WPF" && c.ClassName == "MenuItem" &&
               Safe(item) && DirectChild(parent,item) &&
               !item.TryGetCurrentPattern(TogglePattern.Pattern,out pattern) &&
               item.FindFirst(TreeScope.Children,Filters.UnsafeHeader) == null;
    }

    static Dictionary<string,Heading> Headings(AutomationElement menu, string active)
    {
        Check();
        Require(GetMenu(window) == IntPtr.Zero && menu != null);
        var headings = new Dictionary<string,Heading>();
        var children = menu.FindAll(TreeScope.Children,Automation.ControlViewCondition);
        Require(children.Count <= 32);
        foreach (AutomationElement item in children) {
            if (item.Current.ControlType != ControlType.MenuItem) continue;
            Require(!item.Current.IsPassword && item.Current.ProcessId == app.Id);
            string name = item.Current.Name.ToLowerInvariant();
            object pattern;
            bool canExpand = item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern);
            var expand = (ExpandCollapsePattern)pattern;
            var state = canExpand ? expand.Current.ExpandCollapseState : ExpandCollapseState.LeafNode;
            if (name != active)
                Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.LeafNode,"changed");
            if (!MenuNames.Parents.Contains(name) && name != "file") continue;
            Require(!headings.ContainsKey(name),"ambiguous");
            Require(canExpand && state != ExpandCollapseState.LeafNode && MenuItemOf(menu,item) &&
                    !item.TryGetCurrentPattern(InvokePattern.Pattern,out pattern),"changed");
            IntPtr surface;
            var box = MenuBounds(item,out surface);
            Require(surface == window,"changed");
            headings.Add(name,new Heading { item=item, key=Id(menu)+"/"+Id(item), box=box, expand=expand });
        }
        Check();
        return headings;
    }

    static Heading CurrentHeading(Dictionary<string,Heading> original, string name)
    {
        AutomationElement menu;
        bool sheet;
        Require(EntryPoints(out menu,out sheet) == null && menu != null,"changed");
        var current = Headings(menu,name);
        Require(current.Count == original.Count,"changed");
        foreach (var pair in original) {
            Heading other;
            Require(current.TryGetValue(pair.Key,out other) &&
                    pair.Value.key == other.key && pair.Value.box == other.box,"changed");
        }
        return current[name];
    }

    static Heading SetHeading(Dictionary<string,Heading> original, string name, bool open)
    {
        var before = open ? ExpandCollapseState.Collapsed : ExpandCollapseState.Expanded;
        var after = open ? ExpandCollapseState.Expanded : ExpandCollapseState.Collapsed;
        var item = CurrentHeading(original,name);
        Require(item.expand.Current.ExpandCollapseState == before,"changed");
        Require(PointAt(new Target(item.box,null,false,false),(open ? "Open " : "Close ") + name));
        PermitMenu((open ? "expand " : "collapse ") + name);
        // Resolve the passive action first, then recheck the full path and
        // expand state immediately before dispatch. Collapse is never a toggle.
        var action = open ? MenuAction(item.item) : null;
        item = CurrentHeading(original,name);
        Require(item.expand.Current.ExpandCollapseState == before,"changed");
        if (open) DispatchMenu(action);
        else {
            Check();
            pending = true;
            item.expand.Collapse();
        }
        --remaining;
        long until = age.ElapsedMilliseconds + 950;
        do {
            Require(!stop.WaitOne(30),"interrupted");
            item = CurrentHeading(original,name);
            if (item.expand.Current.ExpandCollapseState == after) {
                pending = false;
                return item;
            }
        } while (age.ElapsedMilliseconds < until);
        throw new TimeoutException();
    }

    static MenuCommand ReadCommand(Heading heading, MenuCommand[] ancestors, bool settling = false)
    {
        Check();
        Require(heading.expand.Current.ExpandCollapseState == ExpandCollapseState.Expanded,"changed");
        var commands = heading.item.FindAll(TreeScope.Children,new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.MenuItem),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),MenuNames.Labels));
        if (commands.Count == 0) return null;
        Require(commands.Count == 1,"ambiguous");
        var item = commands[0];
        string literal = item.Current.Name.ToLowerInvariant();
        string command = MenuNames.Command(literal);
        object pattern;
        Require(command != null,"changed");
        Require(MenuItemOf(heading.item,item),"changed");
        IntPtr popup;
        var box = MenuBounds(item,out popup);
        // A child popup can briefly report its parent's surface during animation.
        if (popup == window || ancestors.Any(a => a.popup == popup)) {
            if (settling) return null;
            Require(false,"changed");
        }
        var result = new MenuCommand { name=command, key=Id(item)+"/"+literal, box=box, popup=popup };
        if (item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern)) {
            var expand = (ExpandCollapsePattern)pattern;
            Require(ancestors.Length < 2 && !ancestors.Any(a => a.name == command) && literal == command &&
                    !item.TryGetCurrentPattern(InvokePattern.Pattern,out pattern),"changed");
            result.branch = new Heading { item=item, expand=expand };
            Check();
            return result;
        }
        // WPF can expose the access-key caption as a child Text peer.
        var children = item.FindAll(TreeScope.Children,Automation.ControlViewCondition);
        Require(children.Count <= 2,"changed");
        foreach (AutomationElement label in children) {
            Require(label.Current.ControlType == ControlType.Text && label.Current.FrameworkId == "WPF" &&
                    !label.Current.IsKeyboardFocusable && Safe(label) && DirectChild(item,label) &&
                    !label.TryGetCurrentPattern(InvokePattern.Pattern,out pattern) &&
                    !label.TryGetCurrentPattern(TogglePattern.Pattern,out pattern) &&
                    label.FindFirst(TreeScope.Children,Automation.ControlViewCondition) == null,"changed");
        }
        Require(item.TryGetCurrentPattern(InvokePattern.Pattern,out pattern),"changed");
        result.leaf = item;
        Check();
        return result;
    }

    static MenuCommand Recheck(MenuCommand original, MenuCommand live)
    {
        Require(live != null && live.key == original.key && live.popup == original.popup &&
                live.box == original.box && (live.branch == null) == (original.branch == null),"changed");
        return live;
    }

    static Heading OpenBranch(MenuCommand command, Func<Heading> current)
    {
        Require(command.branch.expand.Current.ExpandCollapseState == ExpandCollapseState.Collapsed,"changed");
        Require(PointAt(new Target(command.box,null,false,false),"Open " + command.name));
        PermitMenu("submenu " + command.name);
        var action = MenuAction(command.branch.item);
        var branch = current();
        Require(branch.expand.Current.ExpandCollapseState == ExpandCollapseState.Collapsed,"changed");
        DispatchMenu(action);
        --remaining;
        long until = age.ElapsedMilliseconds + 950;
        do {
            Require(!stop.WaitOne(30),"interrupted");
            branch = current();
            if (branch.expand.Current.ExpandCollapseState == ExpandCollapseState.Expanded) {
                pending = false;
                return branch;
            }
        } while (age.ElapsedMilliseconds < until);
        throw new TimeoutException();
    }

    static string OpenMenuBar(AutomationElement menu, string preferred)
    {
        var popup = GetWindow(window,6);
        Require(popup == window || popup == IntPtr.Zero);
        var headings = Headings(menu,null);
        if (headings.Count == 0) return "missing";
        var order = MenuNames.Parents.Concat(new[] { "file" }).OrderBy(s => s == preferred ? 0 : 1);
        foreach (string name in order) {
            if (!headings.ContainsKey(name)) continue;
            if (remaining < 3) return "budget";  // Expand, invoke or close, and reserve one page move.
            var heading = SetHeading(headings,name,true);
            Func<Heading> current = () => CurrentHeading(headings,name);
            var ancestors = new MenuCommand[0];
            MenuCommand command;
            while (true) {
                command = ReadCommand(heading,ancestors,true);
                if (command == null) {
                    Require(!stop.WaitOne(200),"interrupted");
                    command = ReadCommand(current(),ancestors);
                }
                if (command == null || command.branch == null) break;
                if (remaining < 3) {
                    SetHeading(headings,name,false);
                    return "budget";
                }
                var parent = command;
                // Capture the preceding path so each permission gate revalidates
                // every ancestor from the menu bar down to this popup.
                var previous = current;
                var path = ancestors;
                current = () => Recheck(parent,ReadCommand(previous(),path)).branch;
                ancestors = path.Concat(new[] { parent }).ToArray();
                heading = OpenBranch(parent,current);
            }
            if (command == null) {
                SetHeading(headings,name,false);
                continue;
            }
            Require(PointAt(new Target(command.box,null,false,false),"Open " + command.name));
            PermitMenu("invoke " + command.name);
            var action = MenuAction(command.leaf);
            Recheck(command,ReadCommand(current(),ancestors));
            DispatchMenu(action);
            pending = false;
            return "dispatched";
        }
        return "exhausted";
    }

    // Generic menu navigation is expansion-only. Never ask an arbitrary
    // item for a default action or fall through to preference invocation.
    sealed class BranchNode
    {
        public string key;
        public IntPtr surface;
        public Rectangle box;
        public ExpandCollapsePattern expand;
        public AutomationElement item;

        public bool Same(BranchNode other)
        {
            return other != null && key == other.key && surface == other.surface && box == other.box;
        }
    }

    static BranchNode ReadBranch(string[] path, List<BranchNode> opened)
    {
        Check();
        AutomationElement menu;
        bool sheet;
        Require(GetMenu(window) == IntPtr.Zero && owner == IntPtr.Zero);
        EntryPoints(out menu, out sheet);
        Require(menu != null, "unavailable");
        var parent = menu;
        var surfaces = new HashSet<IntPtr>();
        for (int i = 0; i <= opened.Count; ++i) {
            var matches = parent.FindAll(TreeScope.Children, new AndCondition(
                Automation.ControlViewCondition,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
                new PropertyCondition(AutomationElement.IsPasswordProperty, false),
                new PropertyCondition(AutomationElement.NameProperty, path[i], PropertyConditionFlags.IgnoreCase)));
            Require(matches.Count > 0, i < opened.Count ? "changed" : "missing");
            Require(matches.Count == 1, "ambiguous");
            var item = matches[0];
            object pattern;
            Require(MenuItemOf(parent, item) &&
                    String.Equals(item.Current.Name, path[i], StringComparison.OrdinalIgnoreCase), "changed");
            Require(!item.TryGetCurrentPattern(InvokePattern.Pattern, out pattern), "not_branch");
            Require(item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern), "not_branch");
            IntPtr surface;
            var box = MenuBounds(item, out surface);
            Require((i != 0 || surface == window) && surfaces.Add(surface), "changed");
            var node = new BranchNode { key = Id(parent) + "/" + Id(item), item = item, box = box,
                surface = surface, expand = (ExpandCollapsePattern)pattern };
            if (i == opened.Count) return node;
            Require(node.Same(opened[i]) && node.expand.Current.ExpandCollapseState == ExpandCollapseState.Expanded, "changed");
            parent = item;
            Check();
        }
        throw new InvalidOperationException();
    }

    // Confirm a separate, visible child popup owned by this GUI thread.
    // No child text, values or shortcuts leave the process.
    static IntPtr BranchPopup(BranchNode node, List<BranchNode> opened)
    {
        if (node.expand.Current.ExpandCollapseState != ExpandCollapseState.Expanded) return IntPtr.Zero;
        var rows = node.item.FindAll(TreeScope.Children, new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false),
            new PropertyCondition(AutomationElement.IsOffscreenProperty, false)));
        Require(rows.Count <= 128);
        foreach (AutomationElement child in rows) {
            Check();
            if (child.Current.ProcessId != app.Id || child.Current.FrameworkId != "WPF" ||
                child.Current.ClassName != "MenuItem" || !DirectChild(node.item, child) ||
                child.Current.BoundingRectangle.IsEmpty) continue;
            IntPtr popup;
            MenuBounds(child, out popup);
            if (popup != window && popup != node.surface && !opened.Any(n => n.surface == popup))
                return popup;
        }
        return IntPtr.Zero;
    }

    static string OpenBranches(string[] path)
    {
        var opened = new List<BranchNode>();
        bool moved = false;
        for (int i = 0; i < path.Length; ++i) {
            var node = ReadBranch(path, opened);
            var state = node.expand.Current.ExpandCollapseState;
            Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.Expanded, "not_branch");
            Require(PointAt(new Target(node.box, null, false, false), "Menu " + (i + 1) + " / " + path.Length));
            PermitMenu("branch " + (i + 1));
            var fresh = ReadBranch(path, opened);
            Require(node.Same(fresh) && fresh.expand.Current.ExpandCollapseState == state, "changed");
            if (state == ExpandCollapseState.Collapsed) {
                Check();
                pending = true;
                fresh.expand.Expand();
                moved = true;
            }
            long deadline = age.ElapsedMilliseconds + 1100;
            IntPtr popup = IntPtr.Zero;
            do {
                Pause(35);
                fresh = ReadBranch(path, opened);
                Require(node.Same(fresh), "changed");
                IntPtr live = BranchPopup(fresh, opened);
                if (live != IntPtr.Zero && live == popup) break;
                popup = live;
                Require(age.ElapsedMilliseconds < deadline, "changed");
            } while (true);
            pending = false;
            opened.Add(fresh);
        }
        Check();
        return moved ? "opened" : "present";
    }
}
