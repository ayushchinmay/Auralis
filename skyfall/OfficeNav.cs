// Office navigation only. Never invoke a split button or choose a leaf.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows.Automation;

public sealed class OfficeRibbon
{
    readonly int pid;
    readonly Action check;
    readonly Action<AutomationElement,string> point;
    readonly AutomationElement window;
    readonly Dictionary<string,string[]> routes = new Dictionary<string,string[]>();
    AutomationElement strip;
    AutomationElement band;
    int budget;

    public OfficeRibbon(AutomationElement root, int process, string app, Action verify,
                        Action<AutomationElement,string> show)
    {
        window = root;
        pid = process;
        check = verify;
        point = show;
        using (var file = typeof(OfficeRibbon).Assembly.GetManifestResourceStream("OfficeRoutes"))
        using (var reader = new StreamReader(file)) {
            string line;
            while ((line = reader.ReadLine()) != null) {
                var fields = line.Split('|');
                if (fields[0] == app) routes.Add(fields[1], fields.Skip(2).ToArray());
            }
        }
    }

    static void Require(bool valid)
    {
        if (!valid) throw new InvalidOperationException();
    }

    bool Visible(AutomationElement node)
    {
        var c = node.Current;
        return c.ProcessId == pid && !c.IsPassword && !c.IsOffscreen;
    }

    void Ready(AutomationElement node)
    {
        var box = node.Current.BoundingRectangle;
        Require(Visible(node) && node.Current.IsEnabled && box.Width > 0 && box.Height > 0);
        check();
    }

    IEnumerable<AutomationElement> Children(AutomationElement parent)
    {
        check();
        var list = parent.FindAll(TreeScope.Children, Automation.ControlViewCondition);
        budget -= list.Count;
        Require(list.Count <= 100 && budget >= 0);
        foreach (AutomationElement node in list) yield return node;
    }

    static bool Named(AutomationElement node, string label)
    {
        return String.Equals(node.Current.Name.Trim(), label, StringComparison.OrdinalIgnoreCase);
    }

    // Traverse only ribbon containers. Do not descend through a document, sheet or edit control.
    static bool Container(ControlType type)
    {
        return type == ControlType.Pane || type == ControlType.Group || type == ControlType.ToolBar;
    }

    void Locate(AutomationElement parent, AutomationElement ribbon, int depth)
    {
        if (depth > 7) return;
        foreach (var node in Children(parent)) {
            var type = node.Current.ControlType;
            if (type == ControlType.Tab && Visible(node) &&
                (node.Current.ClassName == "Ribbon" || Named(node, "Ribbon") || Named(node, "Ribbon Tabs"))) {
                Require(strip == null);
                strip = node;
                band = ribbon;
            } else if (Container(type) && Visible(node)) {
                bool named = Named(node, "Ribbon");
                if (named || node.Current.ClassName == "NetUIHWND" || Named(node, "Ribbon Tabs"))
                    Locate(node, named ? node : ribbon, depth+1);
            }
        }
    }

    static SelectionItemPattern Selection(AutomationElement tab)
    {
        return (SelectionItemPattern)tab.GetCurrentPattern(SelectionItemPattern.Pattern);
    }

    AutomationElement Selected(out AutomationElement destination, string label)
    {
        Ready(strip);
        var tabs = Children(strip).Where(n => n.Current.ControlType == ControlType.TabItem && Visible(n)).ToList();
        var byName = tabs.ToLookup(n => n.Current.Name.Trim(), StringComparer.OrdinalIgnoreCase);
        foreach (string key in new[]{"Home","Insert","Review","View"})
            Require(byName[key].Count() == 1);
        destination = byName[label].Single();
        Ready(destination);
        // Ask the strip for its single selection, then confirm membership and state.
        var selection = (SelectionPattern)strip.GetCurrentPattern(SelectionPattern.Pattern);
        var active = selection.Current.GetSelection().Single();
        var tab = tabs.Single(n => Automation.Compare(n, active));
        Require(Selection(tab).Current.IsSelected);
        return tab;
    }

    IEnumerable<AutomationElement> Groups(AutomationElement parent, string page, string group, int depth)
    {
        if (depth > 4) yield break;
        foreach (var node in Children(parent)) {
            var type = node.Current.ControlType;
            if (!Container(type) || !Visible(node)) continue;
            if (Named(node, group)) yield return node;
            else if (Named(node, page) || Named(node, "Lower Ribbon") || Named(node, "Ribbon"))
                foreach (var match in Groups(node, page, group, depth+1)) yield return match;
        }
    }

    IEnumerable<AutomationElement> Menus(AutomationElement parent, string label, int depth)
    {
        if (depth > 3) yield break;
        foreach (var node in Children(parent)) {
            var type = node.Current.ControlType;
            if (!Visible(node)) continue;
            if (type == ControlType.Button || type == ControlType.SplitButton || type == ControlType.MenuItem ||
                (type == ControlType.MenuBar && node.Current.ClassName == "RibbonMenuButton")) {
                if (Named(node, label)) yield return node;
            } else if (Container(type) || (type == ControlType.ListItem && node.Current.ClassName == "RibbonControl")) {
                foreach (var match in Menus(node, label, depth+1)) yield return match;
            }
        }
    }

    AutomationElement Menu(AutomationElement tab, string[] route)
    {
        var groups = Groups(tab, route[0], route[1], 0);
        if (band != null) groups = groups.Concat(Groups(band, route[0], route[1], 0));
        var group = groups.SingleOrDefault();
        if (group == null) return null;
        Ready(group);
        var menu = Menus(group, route[2], 0).SingleOrDefault();
        if (menu != null) Ready(menu);
        return menu;
    }

    static ExpandCollapsePattern Expansion(AutomationElement node)
    {
        return (ExpandCollapsePattern)node.GetCurrentPattern(ExpandCollapsePattern.Pattern);
    }

    bool Wait(Func<bool> confirmed)
    {
        var timer = Stopwatch.StartNew();
        do {
            check();
            if (confirmed()) return true;
            Thread.Sleep(25);
        } while (timer.ElapsedMilliseconds < 1200);
        return false;
    }

    IEnumerable<AutomationElement> Submenus(AutomationElement parent, string label, int depth)
    {
        foreach (var node in Children(parent)) {
            if (!Visible(node)) continue;
            var type = node.Current.ControlType;
            if (type == ControlType.MenuItem && Named(node, label)) yield return node;
            else if (type == ControlType.Menu && depth == 0)
                foreach (var item in Submenus(node, label, depth+1)) yield return item;
        }
    }

    bool CurrentMenu(AutomationElement tab, AutomationElement menu, string[] route)
    {
        AutomationElement again;
        if (!Automation.Compare(tab, Selected(out again, route[0]))) return false;
        var live = Menu(tab, route);
        return live != null && Automation.Compare(menu, live) &&
            Expansion(menu).Current.ExpandCollapseState == ExpandCollapseState.Expanded;
    }

    string Finish(AutomationElement tab, AutomationElement menu, string[] route, bool moved)
    {
        if (!CurrentMenu(tab, menu, route)) return "changed";
        if (route.Length == 3) return moved ? "opened" : "present";
        Require(route.Length == 4);
        AutomationElement item = null;
        if (!Wait(() => (item = Submenus(menu, route[3], 0).SingleOrDefault()) != null)) return "submenu";
        Ready(item);
        var state = Expansion(item).Current.ExpandCollapseState;
        if (state == ExpandCollapseState.Collapsed) {
            point(item, route[3]);
            if (!CurrentMenu(tab, menu, route) ||
                !Automation.Compare(item, Submenus(menu, route[3], 0).Single())) return "changed";
            var pattern = Expansion(item);
            Require(pattern.Current.ExpandCollapseState == ExpandCollapseState.Collapsed);
            Ready(item);
            pattern.Expand();
            moved = true;
            if (!Wait(() => Expansion(item).Current.ExpandCollapseState == ExpandCollapseState.Expanded))
                return "verify";
        } else Require(state == ExpandCollapseState.Expanded);
        if (!CurrentMenu(tab, menu, route) ||
            !Automation.Compare(item, Submenus(menu, route[3], 0).Single())) return "changed";
        Ready(item);
        Require(Expansion(item).Current.ExpandCollapseState == ExpandCollapseState.Expanded);
        return moved ? "opened" : "present";
    }

    public string Navigate(string key, string previous)
    {
        Require(routes.ContainsKey(key) && (previous == null ||
                (routes.ContainsKey(previous) && routes[previous].Length == 1 && previous != key)));
        string[] route = routes[key];
        budget = 1200;
        strip = band = null;
        Ready(window);
        Locate(window, null, 0);
        Require(strip != null);
        AutomationElement tab, again;
        var start = Selected(out tab, route[0]);
        if (previous != null && !Named(start, routes[previous][0])) return "changed";
        bool moved = !Automation.Compare(start, tab);
        if (moved) {
            var header = Children(tab).SingleOrDefault(n => n.Current.ControlType == ControlType.Header &&
                                                         Visible(n) && Named(n, route[0]));
            point(header ?? tab, route[0]);
            if (!Automation.Compare(start, Selected(out again, route[0])) || !Automation.Compare(tab, again))
                return "changed";
            var pattern = Selection(tab);
            Ready(tab);
            pattern.Select();
            if (!Wait(() => Selection(tab).Current.IsSelected)) return "verify";
        }
        if (!Automation.Compare(tab, Selected(out again, route[0]))) return "changed";
        if (route.Length == 1) return moved ? "opened" : "present";
        // Selection may be published before the new controls are realized.
        // Poll for a missing group only. Never repeat Select or Expand.
        AutomationElement menu = null;
        if (!Wait(() => Selection(tab).Current.IsSelected && (menu = Menu(tab, route)) != null)) return "section";
        var state = Expansion(menu).Current.ExpandCollapseState;
        if (state == ExpandCollapseState.Expanded) return Finish(tab, menu, route, moved);
        Require(state == ExpandCollapseState.Collapsed);
        point(menu, route[2]);
        if (!Automation.Compare(tab, Selected(out again, route[0]))) return "changed";
        var live = Menu(tab, route);
        if (live == null || !Automation.Compare(menu, live)) return "changed";
        var expand = Expansion(menu);
        Require(expand.Current.ExpandCollapseState == ExpandCollapseState.Collapsed);
        Ready(menu);
        expand.Expand();
        if (!Wait(() => Expansion(menu).Current.ExpandCollapseState == ExpandCollapseState.Expanded)) return "verify";
        Ready(menu);
        return Finish(tab, menu, route, true);
    }
}
