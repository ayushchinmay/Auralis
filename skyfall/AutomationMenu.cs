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

    static bool VisibleMenuRow(AutomationElement parent, AutomationElement item)
    {
        var c = item.Current;
        return c.ControlType == ControlType.MenuItem && c.FrameworkId == "WPF" && c.ClassName == "MenuItem" &&
               Safe(item) && DirectChild(parent,item) &&
               item.FindFirst(TreeScope.Children,Filters.UnsafeHeader) == null;
    }

    static bool MenuItemOf(AutomationElement parent, AutomationElement item)
    {
        object pattern;
        return VisibleMenuRow(parent,item) && !item.TryGetCurrentPattern(TogglePattern.Pattern,out pattern);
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

    // Only fixed, structural WPF headings can use the same passive path
    // as Preferences. Unknown labels always require explicit Expand.
    static readonly HashSet<string> FastHeadings = new HashSet<string>(StringComparer.Ordinal) {
        "file", "edit", "view", "format", "insert", "tools", "window", "layout",
        "appearance", "display", "workspace", "panels", "toolbars", "themes",
        "color themes", "color theme", "fonts", "font size", "text size", "zoom",
        "audio", "audio devices", "input devices", "output devices", "playback"
    };

    static bool PopupHeading(ILegacyAccessible peer)
    {
        // STATE_SYSTEM flags from WinUser.h and OleAcc.h. Never dispatch
        // through a disabled, checked, open, hidden or protected peer.
        const uint disabled = 0x1, marked = 0x10, mixed = 0x20, expanded = 0x200, collapsed = 0x400;
        const uint invisible = 0x8000, offscreen = 0x10000, password = 0x20000000, hasPopup = 0x40000000;
        const uint blocked = disabled | marked | mixed | expanded | invisible | offscreen | password;
        uint state = peer.CurrentState();
        Require(peer.CurrentRole() == 0x0c && (state & blocked) == 0, "changed");
        return (state & (hasPopup | collapsed)) != 0;
    }

    sealed class BranchNode
    {
        public string key;
        public IntPtr surface, popup;
        public Rectangle box;
        public ExpandCollapsePattern expand;
        public AutomationElement item;

        public bool Same(BranchNode other)
        {
            return other != null && key == other.key && surface == other.surface && box == other.box;
        }
    }

    static AutomationElement NamedRow(AutomationElement parent, string name, bool ancestor)
    {
        var matches = parent.FindAll(TreeScope.Children, new AndCondition(
            Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false),
            new PropertyCondition(AutomationElement.NameProperty, name, PropertyConditionFlags.IgnoreCase)));
        Require(matches.Count > 0, ancestor ? "changed" : "missing");
        Require(matches.Count == 1, "ambiguous");
        var item = matches[0];
        Require(String.Equals(item.Current.Name, name, StringComparison.OrdinalIgnoreCase), "changed");
        return item;
    }

    static BranchNode BranchItem(AutomationElement parent, string name, IntPtr expected, bool ancestor)
    {
        var item = NamedRow(parent, name, ancestor);
        object pattern;
        Require(MenuItemOf(parent, item), "changed");
        Require(!item.TryGetCurrentPattern(InvokePattern.Pattern, out pattern), "not_branch");
        Require(item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern), "not_branch");
        IntPtr surface;
        var box = MenuBounds(item, out surface);
        Require(surface == expected, "changed");
        return new BranchNode { key = Id(parent) + "/" + Id(item), item = item, box = box,
            surface = surface, expand = (ExpandCollapsePattern)pattern };
    }

    static AutomationElement BranchParent(string[] path, List<BranchNode> opened)
    {
        Check();
        AutomationElement parent;
        bool sheet;
        Require(GetMenu(window) == IntPtr.Zero && owner == IntPtr.Zero);
        EntryPoints(out parent, out sheet, menuOnly: true);
        Require(parent != null, "unavailable");
        for (int i = 0; i < opened.Count; ++i) {
            var node = BranchItem(parent, path[i], i == 0 ? window : opened[i-1].popup, true);
            Require(node.Same(opened[i]) && node.expand.Current.ExpandCollapseState == ExpandCollapseState.Expanded, "changed");
            parent = node.item;
            Check();
        }
        return parent;
    }

    static BranchNode ReadBranch(string[] path, List<BranchNode> opened)
    {
        return BranchItem(BranchParent(path, opened), path[opened.Count],
                          opened.Count == 0 ? window : opened.Last().popup, false);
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

    static bool ExpandBranch(string[] path, List<BranchNode> opened, string permit, string caption)
    {
        var node = ReadBranch(path, opened);
        var state = node.expand.Current.ExpandCollapseState;
        Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.Expanded, "not_branch");
        Require(PointAt(new Target(node.box, null, false, false), caption));
        PermitMenu(permit);
        ILegacyAccessible heading = null;
        if (state == ExpandCollapseState.Collapsed && FastHeadings.Contains(path[opened.Count])) {
            var peer = MenuAction(node.item);
            if (PopupHeading(peer)) heading = peer;
        }
        var fresh = ReadBranch(path, opened);
        Require(node.Same(fresh) && fresh.expand.Current.ExpandCollapseState == state, "changed");
        if (state == ExpandCollapseState.Collapsed) {
            if (heading != null) {
                Require(PopupHeading(heading), "changed");
                DispatchMenu(heading);
            } else {
                Check();
                pending = true;
                fresh.expand.Expand();
            }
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
        fresh.popup = popup;
        opened.Add(fresh);
        return state == ExpandCollapseState.Collapsed;
    }

    static string OpenBranches(string[] path)
    {
        var opened = new List<BranchNode>();
        bool moved = false;
        for (int i = 1; i <= path.Length; ++i)
            moved |= ExpandBranch(path, opened, "branch " + i, "Menu " + i + " / " + path.Length);
        Check();
        return moved ? "opened" : "present";
    }

    // Inspect direct children only. Report positions in the approved vocabulary,
    // never strings supplied by an application. Leave pre-existing popups alone.
    static int[] BranchChoices(AutomationElement parent, string[] choices, out string matchId)
    {
        matchId = null;
        var rows = parent.FindAll(TreeScope.Children, new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false)));
        Require(rows.Count <= 128);
        var slots = new SortedSet<int>();
        int active = -1;
        foreach (AutomationElement row in rows) {
            Check();
            Require(row.Current.ProcessId == app.Id && row.Current.FrameworkId == "WPF" &&
                    row.Current.ClassName == "MenuItem" && DirectChild(parent, row), "changed");
            string name = row.Current.Name;
            int slot = Array.FindIndex(choices, s => String.Equals(s, name, StringComparison.OrdinalIgnoreCase));
            object pattern;
            var state = row.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern)
                ? ((ExpandCollapsePattern)pattern).Current.ExpandCollapseState : ExpandCollapseState.LeafNode;
            if (state == ExpandCollapseState.Expanded) {
                Require(slot >= 0 && active < 0, "changed");
                active = slot;
            } else Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.LeafNode, "changed");
            if (slot < 0) continue;
            if (slot == 0) matchId = Id(row);
            if (slot == 0 || (state == ExpandCollapseState.Collapsed && MenuItemOf(parent, row) &&
                              !row.TryGetCurrentPattern(InvokePattern.Pattern, out pattern)))
                slots.Add(slot);
        }
        // Never switch away from an existing popup or dismiss it after a miss.
        return active >= 0 ? new[] { active } : slots.ToArray();
    }

    static void LeaveBranch(string[] path, List<BranchNode> opened)
    {
        var node = opened.Last();
        opened.RemoveAt(opened.Count - 1);
        var live = ReadBranch(path, opened);
        Require(node.Same(live) && BranchPopup(live, opened) == node.popup, "changed");
        Require(PointAt(new Target(node.box, null, false, false), "Back"));
        PermitMenu("back " + (menuMoves + 1));
        live = ReadBranch(path, opened);
        Require(node.Same(live) && BranchPopup(live, opened) == node.popup, "changed");
        Check();
        pending = true;
        live.expand.Collapse();
        long deadline = age.ElapsedMilliseconds + 950;
        do {
            Pause(30);
            live = ReadBranch(path, opened);
            Require(node.Same(live) && age.ElapsedMilliseconds < deadline, "changed");
        } while (live.expand.Current.ExpandCollapseState != ExpandCollapseState.Collapsed || IsWindowVisible(node.popup));
        pending = false;
    }

    // The requested row can be a command or a checkbox. Return only its
    // identity and drawing bounds. Never obtain an action for that row.
    static Tuple<string,Rectangle> OptionRow(string[] path, List<BranchNode> opened, string name)
    {
        var parent = BranchParent(path, opened);
        var row = NamedRow(parent, name, true);
        Require(VisibleMenuRow(parent, row), "changed");
        IntPtr surface;
        var box = MenuBounds(row, out surface);
        Require(surface == opened.Last().popup, "changed");
        return Tuple.Create(Id(row), box);
    }

    static string LocateOption(string[] path, List<BranchNode> opened, string name, string matchId)
    {
        if (opened.Count == 0) return "missing";
        var row = OptionRow(path, opened, name);
        Require(row.Item1 == matchId, "changed");
        // Ask rechecks the window lease before the read-only marker.
        // Neither a row label nor an action grant crosses this boundary.
        Console.WriteLine("row " + opened.Count);
        Console.Out.Flush();
        Require(Console.ReadLine() == "verify", "interrupted");
        Check();
        Require(row.Equals(OptionRow(path, opened, name)), "changed");
        Require(PointAt(new Target(row.Item2, null, false, false), "Option found"));
        // Keep the marker visible briefly. Stop wakes the wait immediately.
        Pause(650);
        Require(row.Equals(OptionRow(path, opened, name)), "changed");
        Check();
        return "located";
    }

    static string SeekMenu(string[] choices, int limit, bool containing)
    {
        return SeekLevel(choices, limit, new string[4], new List<BranchNode>(), containing);
    }

    static string SeekLevel(string[] choices, int limit, string[] path, List<BranchNode> opened, bool containing)
    {
        int depth = opened.Count;
        var parent = BranchParent(path, opened);
        var key = Id(parent);
        string matchId;
        var slots = BranchChoices(parent, choices, out matchId);
        foreach (int slot in slots) {
            if (slot == 0 && containing) return LocateOption(path, opened, choices[0], matchId);
            if (slot != 0 && (depth >= path.Length - (containing ? 0 : 1) || path.Take(depth).Contains(choices[slot]))) continue;
            if (menuMoves + (slot == 0 ? 1 : 2) > limit) return "budget";
            path[depth] = choices[slot];
            bool moved = ExpandBranch(path, opened, "seek " + (menuMoves + 1) + " " + slot,
                                      slot == 0 ? "Open menu" : "Checking " + choices[slot]);
            if (slot == 0) return moved ? "opened" : "present";
            var result = SeekLevel(choices, limit, path, opened, containing);
            if (result == "opened" || result == "present" || result == "located") return result;
            if (!moved) {
                opened.RemoveAt(depth);
                return result;
            }
            Require(menuMoves < limit, "budget");
            LeaveBranch(path, opened);
            if (result == "budget") return result;
            parent = BranchParent(path, opened);
            Require(key == Id(parent) && slots.SequenceEqual(BranchChoices(parent, choices, out matchId)), "changed");
        }
        return "missing";
    }
}
