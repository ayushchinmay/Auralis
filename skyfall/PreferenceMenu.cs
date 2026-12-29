// Search only the application's menu and toolbar surfaces. Never
// descend through a document, editable control, tab or owned window.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Automation;

static partial class TreeNav
{
    static class MenuNames
    {
        public static readonly string[] Parents = { "tools", "edit", "settings" };
        // Match the dialog vocabulary in menu_preferences._CAPTIONS.
        // Only the fixed verb crosses the pipe. Keep the original full label
        // in each target's identity so a rename between checks invalidates it.
        static readonly Dictionary<string,string> Commands =
            (from name in new[] { "preferences", "options", "settings" }
             from prefix in new[] { "", "application ", "program " }
             from suffix in new[] { "", "...", "\u2026" }
             select new { label = prefix + name + suffix, name }).ToDictionary(
                 entry => entry.label, entry => entry.name, StringComparer.Ordinal);
        public static readonly Condition Labels = new OrCondition(Commands.Keys.Select(value => (Condition)new PropertyCondition(
            AutomationElement.NameProperty,value,PropertyConditionFlags.IgnoreCase)).ToArray());

        public static string Command(string literal)
        {
            string command;
            return Commands.TryGetValue(literal,out command) ? command : null;
        }
    }

    sealed class SettingsButton
    {
        public string command, key;
        public AutomationElement item;
        public InvokePattern action;
        public Rectangle box;
    }

    static SettingsButton EntryPoints(out AutomationElement menu, out bool sheet, bool menuOnly = false)
    {
        menu = null;
        sheet = false;
        Check();
        var main = AutomationElement.FromHandle(window);
        Require(main.Current.ControlType == ControlType.Window && Safe(main));
        sheet = !menuOnly && main.FindFirst(TreeScope.Element,Sheets.Settings) != null;
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(main);
        SettingsButton result = null;
        int budget = 180;
        while (queue.Count != 0) {
            Check();
            var parent = queue.Dequeue();
            var items = parent.FindAll(TreeScope.Children,Automation.ControlViewCondition);
            budget -= items.Count;
            Require(budget >= 0);
            foreach (AutomationElement bar in items) {
                var type = bar.Current.ControlType;
                if (!menuOnly && type == ControlType.List && bar.FindFirst(TreeScope.Element,Sheets.Sidebar) != null) {
                    sheet = true;
                    continue;
                }
                if (type == ControlType.Tab || type == ControlType.Tree) {
                    if (menuOnly) continue;
                    if (bar.FindFirst(TreeScope.Element,Sheets.Settings) != null ||
                        (type == ControlType.Tree && bar.FindFirst(TreeScope.Element,Sheets.Sidebar) != null)) sheet = true;
                    continue;
                }
                if (type == ControlType.Menu && bar.Current.FrameworkId == "WPF" && bar.Current.ClassName == "Menu") {
                    Require(menu == null,"ambiguous");
                    Require(Safe(bar) && DirectChild(parent,bar));
                    menu = bar;
                    continue;
                }
                // A Windows Forms MenuStrip can present an unchecked
                // CheckOnClick action as a plain Invoke-only menu item.
                if (type == ControlType.MenuBar && bar.Current.FrameworkId == "WinForm")
                    Require(false,"unavailable");
                if (type == ControlType.Pane || type == ControlType.Group) {
                    if (Safe(bar) && DirectChild(parent,bar)) queue.Enqueue(bar);
                    continue;
                }
                if (menuOnly || type != ControlType.ToolBar) continue;
                Require(Safe(bar) && DirectChild(parent,bar));
                var buttons = bar.FindAll(TreeScope.Children,new AndCondition(Automation.ControlViewCondition,
                    new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Button),
                    new PropertyCondition(AutomationElement.IsPasswordProperty,false),MenuNames.Labels));
                if (buttons.Count == 0) continue;
                Require(result == null && buttons.Count == 1,"ambiguous");
                var button = buttons[0];
                var literal = button.Current.Name.ToLowerInvariant();
                string name = MenuNames.Command(literal);
                object pattern;
                Require(name != null && Safe(button) && DirectChild(bar,button) &&
                    !button.TryGetCurrentPattern(TogglePattern.Pattern,out pattern) &&
                    !button.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern) &&
                    button.FindFirst(TreeScope.Children,Filters.UnsafeHeader) == null,"changed");
                var r = button.Current.BoundingRectangle;
                Require(!r.IsEmpty && r.Width > 0 && r.Height > 0 && r.Width < 1024 && r.Height < 200);
                var box = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
                var hit = WindowFromPoint(new Point(box.Left + box.Width/2,box.Top + box.Height/2));
                int pid;
                Require(GetWindowThreadProcessId(hit,out pid) == thread && pid == app.Id && GetAncestor(hit,2) == window);
                result = new SettingsButton { item = button, command = name, box = box, key = Id(parent)+"/"+Id(bar)+"/"+Id(button)+"/"+literal,
                    action = (InvokePattern)button.GetCurrentPattern(InvokePattern.Pattern) };
            }
        }
        Check();
        return result;
    }

    static void PermitMenu(string step)
    {
        Console.WriteLine(step);
        Console.Out.Flush();
        Require(Console.ReadLine() == "go","interrupted");
        ++menuMoves;
        failure = "changed";
        Check();
    }

    static string OpenPreferences(bool locate, string preferred)
    {
        if (GetMenu(window) != IntPtr.Zero) return NativePreferences(locate);
        AutomationElement menu;
        bool sheet;
        var button = EntryPoints(out menu,out sheet);
        if (locate && sheet) return "missing";  // Search the already visible settings surface.
        if (button == null) return menu == null ? "missing" : OpenMenuBar(menu,preferred);
        if (locate && remaining < 3) return "budget";
        Require(PointAt(new Target(button.box,null,false,false),"Open " + button.command));
        ILegacyAccessible peer = null;
        foreach (string step in new[] { "inspect toolbar", "invoke " + button.command }) {
            PermitMenu(step);
            // WPF Invoke can block while a modal dialog stays open.
            // Bind the button peer by its full runtime path, then validate the
            // toolbar again. Never try a second action after dispatch.
            if (step.StartsWith("invoke ",StringComparison.Ordinal) && button.item.Current.FrameworkId == "WPF" &&
                    button.item.Current.ClassName == "Button") {
                var node = PassiveNode(button.item,window,app.Id,Check,"changed");
                peer = (ILegacyAccessible)node.GetCurrentPattern(10018);
                Require(peer != null && peer.CurrentRole() == 0x2b,"changed"); // ROLE_SYSTEM_PUSHBUTTON
            }
            var live = EntryPoints(out menu,out sheet);
            Require(GetMenu(window) == IntPtr.Zero && !(locate && sheet) && live != null &&
                    live.key == button.key && live.box == button.box);
            button = live;
        }
        Check();
        pending = true;
        if (peer != null) peer.DoDefaultAction();
        else button.action.Invoke();
        pending = false;
        return "dispatched";
    }
}
