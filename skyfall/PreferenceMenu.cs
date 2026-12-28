// For a picked app, use only an unambiguous native menu route or
// a direct, non-toggle toolbar button. Never search document contents.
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
        public static readonly string[] Commands = { "preferences", "options", "settings" };
        public static readonly Condition Labels = new OrCondition(Commands.SelectMany(
            name => new[] { name, name+"...", name+"\u2026" }).Select(value => (Condition)new PropertyCondition(
                AutomationElement.NameProperty,value,PropertyConditionFlags.IgnoreCase)).ToArray());
    }

    sealed class SettingsButton
    {
        public string command, key;
        public InvokePattern action;
        public Rectangle box;
    }

    static SettingsButton ToolbarSettings()
    {
        Check();
        var main = AutomationElement.FromHandle(window);
        Require(main.Current.ControlType == ControlType.Window && Safe(main));
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(main);
        SettingsButton result = null;
        int budget = 180;
        while (queue.Count != 0) {
            var parent = queue.Dequeue();
            var items = parent.FindAll(TreeScope.Children,Automation.ControlViewCondition);
            budget -= items.Count;
            Require(budget >= 0);
            foreach (AutomationElement bar in items) {
                var type = bar.Current.ControlType;
                if (type == ControlType.Pane || type == ControlType.Group) {
                    if (Safe(bar) && DirectChild(parent,bar)) queue.Enqueue(bar);
                    continue;
                }
                if (type != ControlType.ToolBar) continue;
                Require(Safe(bar) && DirectChild(parent,bar));
                var buttons = bar.FindAll(TreeScope.Children,new AndCondition(Automation.ControlViewCondition,
                    new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Button),
                    new PropertyCondition(AutomationElement.IsPasswordProperty,false),MenuNames.Labels));
                if (buttons.Count == 0) continue;
                Require(result == null && buttons.Count == 1,"ambiguous");
                var button = buttons[0];
                var literal = button.Current.Name.ToLowerInvariant();
                string name = MenuNames.Commands.FirstOrDefault(x => literal == x || literal == x+"..." || literal == x+"\u2026");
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
                result = new SettingsButton { command = name, box = box, key = Id(parent)+"/"+Id(bar)+"/"+Id(button)+"/"+literal,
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
        failure = "changed";
        Check();
    }

    static string OpenPreferences()
    {
        if (GetMenu(window) != IntPtr.Zero) return NativePreferences();
        var button = ToolbarSettings();
        if (button == null) return "missing";
        Require(PointAt(new Target(button.box,null,false,false),"Open " + button.command));
        foreach (string step in new[] { "inspect toolbar", "invoke " + button.command }) {
            PermitMenu(step);
            var live = ToolbarSettings();
            Require(GetMenu(window) == IntPtr.Zero && live != null && live.key == button.key && live.box == button.box);
            button = live;
        }
        Check();
        pending = true;
        button.action.Invoke();
        pending = false;
        return "dispatched";
    }
}
