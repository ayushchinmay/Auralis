// WPF exposes the contents of a menu only after its heading opens.
// Explore one branch at a time. Never use coordinates to dispatch.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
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
        var action = PopupAction(item.item,name,open);
        item = CurrentHeading(original,name);
        ChangePopup(action,item.expand,name,open);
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

    static MenuCommand ReadCommand(Heading heading, MenuCommand[] ancestors, bool settling = false,
                                   IntPtr? applicationPopup = null)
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
        if (applicationPopup.HasValue && !literal.StartsWith("application ",StringComparison.Ordinal) &&
            !literal.StartsWith("program ",StringComparison.Ordinal)) return null;
        Require(MenuItemOf(heading.item,item),"changed");
        IntPtr popup;
        var box = MenuBounds(item,out popup);
        if (applicationPopup.HasValue) Require(popup == applicationPopup.Value,"changed");
        // A child popup can briefly report its parent's surface during animation.
        if (popup == window || ancestors.Any(a => a.popup == popup)) {
            if (settling) return null;
            Require(false,"changed");
        }
        var result = new MenuCommand { name=command, key=Id(item)+"/"+literal, box=box, popup=popup };
        if (item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern)) {
            var expand = (ExpandCollapsePattern)pattern;
            Require(!applicationPopup.HasValue && ancestors.Length < 2 &&
                    !ancestors.Any(a => a.name == command) && literal == command &&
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
        var action = PopupAction(command.branch.item,command.name,true);
        var branch = current();
        ChangePopup(action,branch.expand,command.name,true);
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
        if (preferred == null && settingsOrder.Length > 0) {
            // The last dialog came from a custom top-level menu. Try that
            // branch once, only if its current public heading still matches.
            var result = FindApplicationSettings(menu,new string[0],null,priorOnly:true);
            if (result != "missing") return result;
            attemptedRoot = settingsOrder[0];
        }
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
                var prefix = new[] { name }.Concat(ancestors.Select(a => a.name)).ToArray();
                string result = FindApplicationSettings(menu,prefix,current);
                if (result == "dispatched") return result;
                SetHeading(headings,name,false);
                if (result == "budget") return result;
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
        var fallback = FindApplicationSettings(menu,new string[0],null);
        return fallback == "missing" && menuMoves > 0 ? "exhausted" : fallback;
    }

    // When the usual route ends, use the same verified expansion and
    // backtracking as menu search. Never expose custom labels or obtain
    // an action for an unqualified command on a discovered path.
    static string[] settingsOrder = new string[0];
    static string attemptedRoot;

    static string FindApplicationSettings(AutomationElement menu, string[] prefix, Func<Heading> current,
                                          bool priorOnly = false)
    {
        settingsMenuId = Id(menu);
        try {
            var path = new string[4];
            prefix.CopyTo(path,0);
            var opened = new List<BranchNode>();
            foreach (string name in prefix) {
                var node = ReadBranch(path,opened);
                node.popup = BranchPopup(node,opened);
                Require(node.popup != IntPtr.Zero,"changed");
                opened.Add(node);
            }
            Action verify = delegate {
                if (current != null) {
                    var heading = current();
                    Require(Id(heading.item) == Id(opened[prefix.Length-1].item) &&
                            heading.expand.Current.ExpandCollapseState == ExpandCollapseState.Expanded,"changed");
                }
            };
            return SearchSettingsLevel(path,opened,prefix.Length,verify,priorOnly);
        } finally { settingsMenuId = null; }
    }

    static MenuCommand ApplicationCommand(string[] path, List<BranchNode> opened)
    {
        var parent = BranchParent(path,opened);
        var node = opened.Last();
        var heading = new Heading { item=parent, expand=node.expand };
        return ReadCommand(heading,new MenuCommand[0],applicationPopup:node.popup);
    }

    static MenuPick[] SettingsBranches(AutomationElement parent, int depth, int prefix, bool priorOnly)
    {
        var choices = BranchChoices(parent,new string[0]).Where(p => depth > 0 ||
            (!MenuNames.Parents.Contains(p.name) && p.name != "file" &&
             (attemptedRoot == null || p.tag != attemptedRoot)));
        if (priorOnly) choices = choices.Where(p => p.tag == settingsOrder[0]);
        var prior = settingsOrder.ElementAtOrDefault(depth-prefix);
        return choices.OrderBy(p => p.tag == prior ? 0 : 1).ToArray();
    }

    static string SearchSettingsLevel(string[] path, List<BranchNode> opened, int prefix, Action verify,
                                      bool priorOnly = false)
    {
        verify();
        int depth = opened.Count;
        if (depth > prefix) {
            var command = ApplicationCommand(path,opened);
            if (command != null) {
                Require(remaining >= 2 && command.leaf != null,"changed");
                Require(PointAt(new Target(command.box,null,false,false),"Open " + command.name));
                PermitMenu("invoke application " + command.name);
                var action = MenuAction(command.leaf);
                verify();
                Recheck(command,ApplicationCommand(path,opened));
                DispatchMenu(action);
                pending = false;
                return "dispatched";
            }
        }
        if (depth == path.Length) return "missing";
        var parent = BranchParent(path,opened);
        var picks = SettingsBranches(parent,depth,prefix,priorOnly);
        foreach (var pick in picks) {
            if (path.Take(depth).Contains(pick.name)) continue;
            // We either invoke and visit a page or return from every popup.
            // A known heading can be collapsed in one step.
            int returns = depth - prefix + (prefix > 0 ? 1 : 0) + 1;
            if (remaining < 1 + Math.Max(2,returns)) return "budget";
            path[depth] = pick.name;
            string permit = "scan " + (depth+1) + (pick.tag == null ? "" : " " + pick.tag);
            ExpandBranch(path,opened,permit,depth == 0 ? "Checking app menu" : "Checking submenu",pick.id);
            --remaining;
            var status = SearchSettingsLevel(path,opened,prefix,verify);
            if (status == "dispatched") return status;
            LeaveBranch(path,opened);
            --remaining;
            if (status == "budget") return status;
            verify();
            var live = BranchParent(path,opened);
            Require(Id(parent) == Id(live) && picks.Select(p => p.Identity).SequenceEqual(
                    SettingsBranches(live,depth,prefix,priorOnly).Select(p => p.Identity)),"changed");
        }
        return "missing";
    }

    // A caption alone cannot distinguish a popup from a command. Require
    // the same runtime path, UIA branch role and the specific direction
    // reported by the accessibility peer both before and after revalidation.
    static ILegacyAccessible PopupAction(AutomationElement item, string name, bool open)
    {
        if (name != "edit" && !PublicMenuHeading(name)) return null;
        var node = PassiveNode(item,window,app.Id,Check,"changed");
        var peer = (ILegacyAccessible)node.GetCurrentPattern(10018);
        return peer != null && PopupHeading(peer,name,open) ? peer : null;
    }

    static bool PopupHeading(ILegacyAccessible peer, string name, bool open)
    {
        // STATE_SYSTEM flags from WinUser.h and OleAcc.h.
        const uint disabled = 0x1, marked = 0x10, mixed = 0x20, expanded = 0x200, collapsed = 0x400;
        const uint invisible = 0x8000, offscreen = 0x10000, password = 0x20000000, hasPopup = 0x40000000;
        const uint blocked = disabled | marked | mixed | invisible | offscreen | password;
        Require(peer.CurrentRole() == 0x0c &&
                String.Equals(peer.CurrentName(),name,StringComparison.OrdinalIgnoreCase),"changed");
        string verb = peer.CurrentDefaultAction();
        uint state = peer.CurrentState();
        Require((state & (blocked | (open ? expanded : collapsed))) == 0,"changed");
        return (state & hasPopup) != 0 && (state & (open ? collapsed : expanded)) != 0 &&
               String.Equals(verb,open ? "Open" : "Close",StringComparison.Ordinal);
    }

    static void ChangePopup(ILegacyAccessible peer, ExpandCollapsePattern pattern, string name, bool open)
    {
        var before = open ? ExpandCollapseState.Collapsed : ExpandCollapseState.Expanded;
        Require(pattern.Current.ExpandCollapseState == before,"changed");
        if (peer != null) {
            // Losing any previously verified signal aborts dispatch. Never
            // retry a popup action after the provider has received it.
            Require(PopupHeading(peer,name,open),"changed");
            DispatchMenu(peer);
            return;
        }
        // Incomplete or localized verb metadata. Keep the direction-specific
        // UIA operation on the freshly revalidated, non-invokable branch.
        Check();
        pending = true;
        if (open) pattern.Expand();
        else pattern.Collapse();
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

    static AutomationElement NamedRow(AutomationElement parent, string name, bool ancestor, string[] aliases = null,
                                       string grouped = null)
    {
        Func<string,Condition> exact = label =>
            new PropertyCondition(AutomationElement.NameProperty, label, PropertyConditionFlags.IgnoreCase);
        // For a purpose search, two different plausible labels in one
        // popup are just as ambiguous as two copies of the same label.
        Condition names = aliases == null ? exact(name) : new OrCondition(aliases.Select(exact).ToArray());
        var matches = parent.FindAll(TreeScope.Children, new AndCondition(
            Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false), names));
        Require(matches.Count > 0, ancestor ? "changed" : "missing");
        Require(matches.Count == 1, "ambiguous");
        var item = matches[0];
        string actual = item.Current.Name.ToLowerInvariant();
        Require(actual == name || (grouped != null && (actual == grouped || actual == "show " + grouped)), "changed");
        return item;
    }

    static BranchNode BranchItem(AutomationElement parent, string name, IntPtr expected, bool ancestor)
    {
        var item = NamedRow(parent, name, ancestor);
        object pattern;
        Require(MenuItemOf(parent, item), "changed");
        string reason = settingsMenuId == null ? "not_branch" : "changed";
        Require(!item.TryGetCurrentPattern(InvokePattern.Pattern, out pattern), reason);
        Require(item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern), reason);
        IntPtr surface;
        var box = MenuBounds(item, out surface);
        Require(surface == expected, "changed");
        return new BranchNode { key = Id(parent) + "/" + Id(item), item = item, box = box,
            surface = surface, expand = (ExpandCollapsePattern)pattern };
    }

    static string settingsMenuId;

    static AutomationElement BranchParent(string[] path, List<BranchNode> opened)
    {
        Check();
        AutomationElement parent;
        bool sheet;
        Require(GetMenu(window) == IntPtr.Zero && owner == IntPtr.Zero);
        var button = EntryPoints(out parent, out sheet, menuOnly: settingsMenuId == null);
        if (settingsMenuId != null)
            Require(button == null && parent != null && Id(parent) == settingsMenuId,"changed");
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

    static bool ExpandBranch(string[] path, List<BranchNode> opened, string permit, string caption,
                             string expected = null, string reviewedKey = null)
    {
        var node = ReadBranch(path, opened);
        Require(expected == null || expected == Id(node.item), "changed");
        var state = node.expand.Current.ExpandCollapseState;
        if (reviewedKey != null)
            Require(node.key == reviewedKey && state == ExpandCollapseState.Collapsed, "changed");
        Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.Expanded, "not_branch");
        Require(settingsMenuId == null || state == ExpandCollapseState.Collapsed,"changed");
        Require(PointAt(new Target(node.box, null, false, false), caption));
        PermitMenu(permit);
        var name = path[opened.Count];
        var heading = state == ExpandCollapseState.Collapsed ? PopupAction(node.item,name,true) : null;
        var fresh = ReadBranch(path, opened);
        Require(node.Same(fresh) && fresh.expand.Current.ExpandCollapseState == state, "changed");
        if (state == ExpandCollapseState.Collapsed) ChangePopup(heading,fresh.expand,name,true);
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

    // A fresh scope for each search prevents unrelated trails from sharing
    // identifiers. Only the foreground helper ever sees an app's custom names.
    static byte[] menuScope;
    static int preferredCount;
    static readonly Regex OpaqueSegment = new Regex(@"\A~[a-f0-9]{32}\z");
    static readonly Regex ExcludedHeading = new Regex(
        @"password|passcode|passkey|account|secret|credential|private|recent|history|wallet|billing|token|clipboard|" +
        @"\b(?:favorites|bookmarks|files|documents|personal|profiles?|users?|contacts?|vaults?|" +
        @"logins?|sign|keys?|passkeys?|billing|cards?|banks?|mail|emails?|messages?|chats?|addresses|locations?|downloads?|" +
        @"buy|pay|erase|delete|send|install|uninstall|save|remove|reset|clear|exit|close|quit|open|run|start|edit|" +
        @"execute|scripts?|commands?|macros?|launch|connect|share|upload|publish|admin|administrator|shell|terminal)\b");

    static string[] optionAliases;

    static string[] MenuLabels(string[] tokens, int at, bool search, bool containing = false)
    {
        if (tokens[at].StartsWith("@", StringComparison.Ordinal)) {
            Require(Regex.IsMatch(tokens[at], @"\A@[a-f0-9]{32}\z"));
            menuScope = Encoding.ASCII.GetBytes(tokens[at++].Substring(1));
        }
        string[] alternatives = null;
        if (containing && tokens[at].StartsWith("+", StringComparison.Ordinal)) {
            alternatives = tokens[at++].Substring(1).Split(',').Select(Label).ToArray();
            Require(alternatives.Length >= 1 && alternatives.Length <= (tokens[0] == "inspectmark" ? 5 : 3) &&
                    !alternatives.Any(s => SensitiveBranch.IsMatch(s)) && at < tokens.Length);
        }
        if (search) {
            Require(Regex.IsMatch(tokens[at], @"\A[1-9][0-9]?\z"));
            preferredCount = int.Parse(tokens[at++]);
        }
        var parts = tokens.Skip(at).Select(s => OpaqueSegment.IsMatch(s) ? s : Label(s)).ToArray();
        Require(parts.Length >= (search ? 2 : 1) && parts.Length <= (search ? 64 : 4) &&
                parts.Distinct().Count() == parts.Length && !parts.Any(s => SensitiveBranch.IsMatch(s)) &&
                (!search || (menuScope != null && preferredCount <= parts.Length && !OpaqueSegment.IsMatch(parts[0]))) &&
                (menuScope != null || !parts.Any(s => OpaqueSegment.IsMatch(s))));
        if (alternatives != null) {
            Require(alternatives.Distinct().Count() == alternatives.Length && !parts.Intersect(alternatives).Any());
            optionAliases = parts.Take(1).Concat(alternatives).ToArray();
        }
        return parts;
    }

    static bool PublicMenuHeading(string name)
    {
        return name.Length >= 2 && name.Length <= 48 &&
               Regex.IsMatch(name, @"\A[a-z]+(?:[ -][a-z]+){0,4}\z") &&
               !SensitiveBranch.IsMatch(name) && !ExcludedHeading.IsMatch(name);
    }

    static string HeadingTag(string name)
    {
        if (menuScope == null || !PublicMenuHeading(name)) return null;
        using (var mac = new HMACSHA256(menuScope)) {
            var hash = mac.ComputeHash(Encoding.ASCII.GetBytes(name));
            return "~" + BitConverter.ToString(hash, 0, 16).Replace("-", "").ToLowerInvariant();
        }
    }

    static string OpenBranches(string[] path, List<BranchNode> opened = null)
    {
        if (opened == null) opened = new List<BranchNode>();
        bool moved = false;
        for (int i = 0; i < path.Length; ++i) {
            string expected = null;
            if (OpaqueSegment.IsMatch(path[i])) {
                var parent = BranchParent(path, opened);
                var matches = BranchChoices(parent, new string[0])
                    .Where(p => p.tag == path[i]).ToArray();
                Require(matches.Length == 1, matches.Length == 0 ? "changed" : "ambiguous");
                path[i] = matches[0].name;
                expected = matches[0].id;
            }
            Require(!path.Take(i).Contains(path[i]), "changed");
            moved |= ExpandBranch(path, opened, "branch " + (i+1), "Menu " + (i+1) + " / " + path.Length, expected);
        }
        Check();
        return moved ? "opened" : "present";
    }

    sealed class MenuPick
    {
        public string name, tag, id;
        public int slot, rank;
        public string Identity { get { return name + "/" + id; } }
    }

    // Only a read-only option lookup may use a wording variant. Keep every
    // qualifier and its order. Never normalize a branch or a write target.
    static string[] lookupNames, lookupWords;

    static string OptionWords(string name)
    {
        if (name.Length > 64) return null;
        name = Regex.Replace(name, @"(?:\.\.\.|\u2026)\z", "");
        if (!Regex.IsMatch(name, @"\A[a-z]+(?:[ -][a-z]+){1,6}\z")) return null;
        return Regex.Replace(name.Replace('-', ' '), @"\A(?:show|display) (?=[a-z]+ )", "");
    }

    static int LookupSlot(string name)
    {
        int exact = Array.IndexOf(lookupNames, name);
        if (exact >= 0) return exact;
        string words = OptionWords(name);
        return words == null ? -1 : Array.IndexOf(lookupWords, words);
    }

    // Only direct WPF children with a non-invokable submenu role.
    // A live popup limits discovery to its branch, even during replay.
    static MenuPick[] BranchChoices(AutomationElement parent, string[] choices)
    {
        string grouped = inspectMark && optionAliases != null && optionAliases.Length == 4
            ? GroupedPanel(parent, optionAliases[0]) : null;
        var rows = parent.FindAll(TreeScope.Children, new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false)));
        Require(rows.Count <= 128);
        var picks = new List<MenuPick>();
        MenuPick active = null;
        foreach (AutomationElement row in rows) {
            Check();
            Require(row.Current.ProcessId == app.Id && row.Current.FrameworkId == "WPF" &&
                    row.Current.ClassName == "MenuItem" && DirectChild(parent, row), "changed");
            string name = row.Current.Name.ToLowerInvariant();
            int slot = name.StartsWith("~", StringComparison.Ordinal) ? -1 : Array.IndexOf(choices, name);
            if (optionAliases != null && optionAliases.Contains(name)) slot = 0;
            if (lookupNames != null && LookupSlot(name) >= 0) slot = 0;
            if (grouped != null && (name == grouped || name == "show " + grouped)) slot = 0;
            object pattern;
            var state = row.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern)
                ? ((ExpandCollapsePattern)pattern).Current.ExpandCollapseState : ExpandCollapseState.LeafNode;
            bool expanded = state == ExpandCollapseState.Expanded;
            Require(expanded || state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.LeafNode, "changed");
            string tag = slot < 0 && state != ExpandCollapseState.LeafNode ? HeadingTag(name) : null;
            bool candidate = settingsMenuId != null && PublicMenuHeading(name);
            if (slot != 0 && ((slot < 0 && tag == null && !candidate) || state == ExpandCollapseState.LeafNode ||
                              !MenuItemOf(parent, row) || row.TryGetCurrentPattern(InvokePattern.Pattern, out pattern))) {
                Require(!expanded, "changed");
                continue;
            }
            if (tag != null) slot = Array.IndexOf(choices, tag);
            var pick = new MenuPick { name = name, slot = slot, tag = tag, id = Id(row) };
            if (slot < 0) {
                bool related = choices.Length > 0 && name.Split(' ', '-').Intersect(choices[0].Split(' ', '-'))
                    .Any(word => word.Length >= 4);
                pick.rank = choices.Length + (related ? 0 : 1);
            } else {
                // Verified routes and relevant categories precede new headings.
                // Leave unrelated built-in categories for the last pass.
                pick.rank = slot < preferredCount ? slot : choices.Length + 2 + slot;
            }
            if (expanded) {
                Require(active == null, "changed");
                active = pick;
            }
            picks.Add(pick);
        }
        // Never switch away from an existing popup or dismiss it after a miss.
        return active != null ? new[] { active } : picks.OrderBy(p => p.rank).ToArray();
    }

    static void LeaveBranch(string[] path, List<BranchNode> opened)
    {
        var node = opened.Last();
        opened.RemoveAt(opened.Count - 1);
        var live = ReadBranch(path, opened);
        Require(node.Same(live) && BranchPopup(live, opened) == node.popup, "changed");
        Require(PointAt(new Target(node.box, null, false, false), "Back"));
        PermitMenu(settingsMenuId == null ? "back " + (menuMoves + 1) : "return " + (opened.Count + 1));
        var name = path[opened.Count];
        var heading = PopupAction(node.item,name,false);
        live = ReadBranch(path, opened);
        Require(node.Same(live) && BranchPopup(live, opened) == node.popup, "changed");
        ChangePopup(heading,live.expand,name,false);
        long deadline = age.ElapsedMilliseconds + 950;
        do {
            Pause(30);
            live = ReadBranch(path, opened);
            Require(node.Same(live) && age.ElapsedMilliseconds < deadline, "changed");
        } while (live.expand.Current.ExpandCollapseState != ExpandCollapseState.Collapsed || IsWindowVisible(node.popup));
        pending = false;
    }

    // Discovery is always read-only at the leaf. Only a new setmark process
    // can change a reviewed checkmark, without using Invoke or a click.
    static bool readCheckmark, inspectMark;

    static bool StandardPanel(string name)
    {
        return name == "layers" || name == "properties" || name == "history" ||
               name == "navigator" || name == "toolbox" || name == "output" ||
               name == "solution explorer" || name == "project explorer" ||
               name == "error list" || name == "timeline";
    }

    static string PanelStem(string name)
    {
        var match = Regex.Match(name, @"\A(?:show )?([a-z]+(?: [a-z]+){0,3}) (?:panel|pane)\z");
        if (!match.Success) return null;
        string stem = match.Groups[1].Value;
        if (StandardPanel(stem)) return stem;
        return stem.Length <= 37 && PublicMenuHeading(stem) &&
               !Regex.IsMatch(stem, @"\b(?:control|panes?|panels?|hide|show|disable|enable)\b") ? stem : null;
    }

    // Only these complete groups may be used to discover a changeable row.
    // Apply and undo still require the exact row name and identity.
    static readonly Dictionary<string, string[]> DisplayGroups = new Dictionary<string, string[]> {
        {"word wrap", new[] {"word wrap", "wrap lines", "soft wrap", "wrap text"}},
        {"line numbers", new[] {"line numbers", "show line numbers", "display line numbers"}},
        {"grid lines", new[] {"grid lines", "show grid lines", "gridlines", "show grid", "show gridlines"}},
        {"guides", new[] {"guides", "show guides", "display guides"}},
        {"sidebar", new[] {"sidebar", "show sidebar", "side bar", "show side bar"}},
        {"indent guides", new[] {"indent guides", "show indent guides", "indentation guides", "show indentation guides"}}
    };

    static bool DisplayMark(string name)
    {
        if (PanelStem(name) != null) return true;
        if (name == "dark mode" || DisplayGroups.Values.Any(group => group.Contains(name))) return true;
        if (name.StartsWith("show ", StringComparison.Ordinal)) name = name.Substring(5);
        return name == "toolbar" || name == "status bar" ||
               name == "minimap" || name == "ruler" ||
               StandardPanel(name);
    }

    // A panel group can supply the missing suffix, but only for its
    // direct children. Never infer a panel from a bare command elsewhere.
    static string GroupedPanel(AutomationElement parent, string name)
    {
        string stem = PanelStem(name);
        if (stem == null || StandardPanel(stem)) return null;
        switch (parent.Current.Name.ToLowerInvariant()) {
            case "panels": case "panes": case "tool windows": case "tool panels":
                return stem;
            default: return null;
        }
    }

    static bool DisplaySearch(string name)
    {
        if (!DisplayMark(name)) return false;
        if (optionAliases == null) return true;
        string[] group;
        if (DisplayGroups.TryGetValue(name, out group)) return optionAliases.SequenceEqual(group);
        if (StandardPanel(name) && optionAliases.Length == 6)
            return optionAliases.SequenceEqual(new[] {name, "show " + name,
                name + " panel", "show " + name + " panel", name + " pane", "show " + name + " pane"});
        // The app supplies the nesting. Only the requested stem can vary
        // between pane/panel and the optional Show prefix during discovery.
        string stem = PanelStem(name);
        if (stem != null)
            return name == stem + " panel" && optionAliases.SequenceEqual(new[] {
                name, "show " + name, stem + " pane", "show " + stem + " pane"
            });
        // SetMark always takes one exact name and one reviewed row identity.
        return optionAliases.Length == 2 && optionAliases[0] == name &&
               DisplayMark(optionAliases[1]) &&
               optionAliases[1] == "show " + name;
    }

    static string MarkIdentity(string[] path, List<BranchNode> opened, string name, string row, bool reference = false)
    {
        // Popup HWNDs and positions can change when focus returns to Ask.
        // Bind every accessibility identity and name, even across a reopen.
        Require(menuScope != null && opened.Count >= 1 && DisplayMark(name));
        string key = started + "|" + window + "|" + thread + "|" + name + "|" + row;
        for (int i = 0; i < opened.Count; ++i) key += "|" + path[i] + "|" + opened[i].key;
        // A reference for "turn it on" is never a SetMark approval.
        if (reference) key = "reference|" + key;
        using (var mac = new HMACSHA256(menuScope))
            return BitConverter.ToString(mac.ComputeHash(Encoding.ASCII.GetBytes(key))).Replace("-", "").ToLowerInvariant();
    }

    static Tuple<string,Rectangle> OptionRow(string[] path, List<BranchNode> opened, string name,
                                              out AutomationElement row)
    {
        var parent = BranchParent(path, opened);
        string grouped = inspectMark ? GroupedPanel(parent, name) : null;
        string[] aliases = optionAliases;
        if (grouped != null)
            aliases = new[] { grouped, "show " + grouped, grouped + " panel", "show " + grouped + " panel",
                              grouped + " pane", "show " + grouped + " pane" };
        if (lookupNames != null) {
            // Re-evaluate all siblings on every verification, including after
            // the overlay. A newly introduced equivalent label is ambiguous.
            var cache = new CacheRequest { TreeScope = TreeScope.Element };
            cache.Add(AutomationElement.NameProperty);
            AutomationElementCollection rows;
            using (cache.Activate())
                rows = parent.FindAll(TreeScope.Children, new AndCondition(
                    Automation.ControlViewCondition,
                    new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.MenuItem),
                    new PropertyCondition(AutomationElement.IsPasswordProperty, false)));
            Require(rows.Count <= 128);
            row = null;
            foreach (AutomationElement item in rows) {
                Check();
                if (LookupSlot(item.Cached.Name.ToLowerInvariant()) < 0) continue;
                Require(row == null, "ambiguous");
                row = item;
            }
            Require(row != null && row.Current.Name.ToLowerInvariant() == name, "changed");
        } else row = NamedRow(parent, name, true, aliases, grouped);
        Require(VisibleMenuRow(parent, row), "changed");
        IntPtr surface;
        var box = MenuBounds(row, out surface);
        Require(surface == opened.Last().popup, "changed");
        // Bind the literal label too, including on re-open and undo.
        return Tuple.Create(Id(row) + "|" + row.Current.Name.ToLowerInvariant(), box);
    }

    static string ReadMark(string[] path, List<BranchNode> opened, string name, Tuple<string,Rectangle> expected)
    {
        AutomationElement item;
        Require(expected.Equals(OptionRow(path, opened, name, out item)), "changed");
        if (!readCheckmark) return "located";
        object pattern;
        if (item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern) ||
            (inspectMark && item.TryGetCurrentPattern(SelectionItemPattern.Pattern, out pattern)) ||
            !item.TryGetCurrentPattern(TogglePattern.Pattern,out pattern)) return "unreadable";
        Check();
        var state = ((TogglePattern)pattern).Current.ToggleState;
        Check();
        return state == ToggleState.On ? "checked" : state == ToggleState.Off ? "unchecked" : "unreadable";
    }

    static string LocateOption(string[] path, List<BranchNode> opened, string name, string matchId)
    {
        if (opened.Count == 0) return "missing";
        AutomationElement item;
        var row = OptionRow(path, opened, name, out item);
        Require(row.Item1 == matchId, "changed");
        // Ask rechecks the window lease before the read-only marker.
        // Neither a row label nor an action grant crosses this boundary.
        // Send the matched position in the vetted vocabulary, never a UI string.
        int index = lookupNames != null ? LookupSlot(name) : optionAliases == null ? 0 : Array.IndexOf(optionAliases, name);
        string suffix = optionAliases == null ? "" : " " + index;
        if ((lookupNames == null || lookupNames.Contains(name)) &&
            DisplayMark(name) && (inspectMark || PanelStem(name) == null))
            suffix += " #" + MarkIdentity(path, opened, name, row.Item1, reference: true);
        Console.WriteLine((readCheckmark ? "state " : "row ") + opened.Count + suffix);
        Console.Out.Flush();
        Require(Console.ReadLine() == (readCheckmark ? "read" : "verify"), "interrupted");
        Check();
        var reading = ReadMark(path, opened, name, row);
        if (reading == "unreadable") return reading;
        if (readCheckmark) {
            Pause(60);
            Require(reading == ReadMark(path, opened, name, row), "changed");
        }
        string caption = !readCheckmark ? "Option found" : reading == "checked" ? "Checked" : "Unchecked";
        Require(PointAt(new Target(row.Item2, null, false, false), caption));
        // Keep the marker visible briefly. Stop wakes the wait immediately.
        Pause(650);
        Require(reading == ReadMark(path, opened, name, row), "changed");
        Check();
        return inspectMark ? reading + " " + MarkIdentity(path, opened, name, row.Item1) : reading;
    }

    static string SetMark(string line)
    {
        Require(owner == IntPtr.Zero && line != null && line.Length <= 400);
        var tokens = line.Split(' ');
        Require(tokens.Length >= 6 && tokens.Length <= 9 && tokens[0] == "setmark" &&
                (tokens[1] == "on" || tokens[1] == "off") &&
                Regex.IsMatch(tokens[2], @"\A[a-f0-9]{64}\z") && tokens[4].StartsWith("@", StringComparison.Ordinal));
        string name = Label(tokens[3]);
        Require(DisplayMark(name));
        var path = MenuLabels(tokens, 4, false);
        inspectMark = readCheckmark = true;
        var opened = new List<BranchNode>();
        OpenBranches(path, opened);
        Require(menuMoves == path.Length && !pending, "changed");
        AutomationElement item;
        var row = OptionRow(path, opened, name, out item);
        Require(MarkIdentity(path, opened, name, row.Item1) == tokens[2], "changed");
        bool enable = tokens[1] == "on";
        string before = enable ? "unchecked" : "checked";
        string after = enable ? "checked" : "unchecked";
        Require(ReadMark(path, opened, name, row) == before, "changed");
        Require(PointAt(new Target(row.Item2, null, false, false), enable ? "Turn on" : "Turn off"));
        Console.WriteLine("ready " + before + " " + tokens[2]);
        Console.Out.Flush();
        Require(Console.ReadLine() == "toggle", "interrupted");
        Check();
        Require(row.Equals(OptionRow(path, opened, name, out item)), "changed");
        object pattern;
        Require(!item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern) &&
                !item.TryGetCurrentPattern(SelectionItemPattern.Pattern, out pattern), "changed");
        Require(item.TryGetCurrentPattern(TogglePattern.Pattern, out pattern), "changed");
        var toggle = (TogglePattern)pattern;
        Require(toggle.Current.ToggleState == (enable ? ToggleState.Off : ToggleState.On), "changed");
        Check();
        pending = true;
        // A closing application menu can invalidate the row between UIA
        // reads. Only a fully dismissed path qualifies for one readback.
        try {
            toggle.Toggle();
            VerifyMark(path, opened, name, row, before, after);
        } catch (InvalidOperationException) {
            VerifyDismissedMark(path, opened, name, tokens[2], before, after);
        } catch (ElementNotAvailableException) {
            VerifyDismissedMark(path, opened, name, tokens[2], before, after);
        }
        pending = false;
        return "verified " + after;
    }

    static void VerifyDismissedMark(string[] path, List<BranchNode> prior, string name,
                                    string stamp, string before, string after)
    {
        Check();
        Require(prior.Count == path.Length, "changed");
        // WPF can remove a row from UIA before the closing fade finishes.
        long deadline = age.ElapsedMilliseconds + 500;
        while (prior.Any(n => IsWindowVisible(n.popup))) {
            Require(age.ElapsedMilliseconds < deadline, "changed");
            Pause(20);
        }
        var reopened = new List<BranchNode>();
        for (int i = 0; i < path.Length; ++i) {
            // A different active popup must not be displaced. Match both
            // parent and heading identities before expanding each level.
            var parent = BranchParent(path, reopened);
            Require(BranchChoices(parent, new[] { path[i] }).Any(p => p.slot == 0), "changed");
            ExpandBranch(path, reopened, "recheck " + (i+1), "Checking setting", reviewedKey: prior[i].key);
        }
        AutomationElement item;
        var row = OptionRow(path, reopened, name, out item);
        Require(MarkIdentity(path, reopened, name, row.Item1) == stamp, "changed");
        VerifyMark(path, reopened, name, row, before, after);
    }

    // No TogglePattern action is available on the readback path.
    static void VerifyMark(string[] path, List<BranchNode> opened, string name,
                           Tuple<string,Rectangle> row, string before, string after)
    {
        long deadline = age.ElapsedMilliseconds + 900;
        string state;
        do {
            Pause(35);
            state = ReadMark(path, opened, name, row);
            Require((state == before || state == after) && age.ElapsedMilliseconds < deadline);
        } while (state != after);
        Pause(100);
        Require(ReadMark(path, opened, name, row) == after);
        Require(PointAt(new Target(row.Item2, null, false, false), after == "checked" ? "Checked" : "Unchecked"));
        Pause(360);
        Require(ReadMark(path, opened, name, row) == after);
        Check();
    }

    static string SeekMenu(string[] choices, int limit, bool containing)
    {
        lookupNames = containing && !inspectMark ? optionAliases ?? new[] { choices[0] } : null;
        lookupWords = lookupNames == null ? null : lookupNames.Select(OptionWords).ToArray();
        return SeekLevel(choices, limit, new string[4], new List<BranchNode>(), containing, 0, false);
    }

    static string SeekLevel(string[] choices, int limit, string[] path, List<BranchNode> opened,
                            bool containing, int reserve, bool anotherRoot)
    {
        int depth = opened.Count;
        var parent = BranchParent(path, opened);
        var key = Id(parent);
        var slots = BranchChoices(parent, choices);
        bool deferred = false;
        for (int i = 0; i < slots.Length; ++i) {
            var pick = slots[i];
            int slot = pick.slot;
            if (slot == 0 && containing) {
                string label = lookupNames == null && optionAliases != null && !optionAliases.Contains(pick.name)
                    ? optionAliases[0] : pick.name;
                return LocateOption(path, opened, label, pick.id + "|" + pick.name);
            }
            if (slot != 0 && (depth >= path.Length - (containing ? 0 : 1) || path.Take(depth).Contains(pick.name))) continue;
            // A crowded but unrelated subtree can exhaust the entire turn.
            // Reserve two expand/return pairs for another root, plus one
            // for a containing menu (the option itself cannot be invoked).
            // Keep following single paths and matching or remembered labels.
            int alternateCost = containing ? 6 : 4;
            if (anotherRoot && reserve == depth && slots.Length > 1 && slot != 0 &&
                    !(pick.tag != null && slot > 0) &&
                    !pick.name.Split(' ', '-').Intersect(choices[0].Split(' ', '-')).Any(w => w.Length >= 4) &&
                    limit - menuMoves - reserve >= alternateCost &&
                    limit - menuMoves - reserve < alternateCost + 2) {
                deferred = true;
                continue;
            }
            // Leave enough grants to close every branch we opened on a miss.
            if (menuMoves + (slot == 0 ? 1 : reserve + 2) > limit) return "budget";
            path[depth] = pick.name;
            string permit = slot < 0 ? "explore " + (menuMoves + 1) + " " + pick.tag
                                     : "seek " + (menuMoves + 1) + " " + slot;
            string caption = pick.tag != null ? "Checking submenu" : slot == 0 ? "Open menu" : "Checking " + pick.name;
            bool moved = ExpandBranch(path, opened, permit, caption, pick.id);
            if (slot == 0) return moved ? "opened" : "present";
            var result = SeekLevel(choices, limit, path, opened, containing, reserve + (moved ? 1 : 0),
                                   depth == 0 ? moved && i + 1 < slots.Length : anotherRoot);
            // Once a row is found the read grant is terminal, even when
            // the row cannot expose a checkmark. Do not move another menu.
            if (result != "missing" && result != "budget" && result != "deferred") return result;
            deferred |= result == "deferred";
            if (!moved) {
                opened.RemoveAt(depth);
                return result;
            }
            Require(menuMoves < limit, "budget");
            LeaveBranch(path, opened);
            if (result == "budget") return result;
            parent = BranchParent(path, opened);
            Require(key == Id(parent) && slots.Select(p => p.Identity).SequenceEqual(
                    BranchChoices(parent, choices).Select(p => p.Identity)), "changed");
        }
        // A partial search is never evidence that the destination is absent.
        return deferred ? (depth == 0 ? "budget" : "deferred") : "missing";
    }
}
