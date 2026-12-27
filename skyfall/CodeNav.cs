// The VS Code workbench exposes a narrow, fixed accessibility structure.
// Never descend into open files, webviews, terminal contents or search results.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Threading;
using System.Windows.Automation;

static partial class EditorNav
{
    static readonly Dictionary<string,string> Activity = new Dictionary<string,string> {
        {"explorer","Explorer"}, {"find","Search"}, {"scm","Source Control"},
        {"debug","Run and Debug"}, {"addons","Extensions"}
    };
    static readonly Dictionary<string,string[]> CodePaths = new Dictionary<string,string[]> {
        {"palette",new[] {"View","Command Palette... Ctrl+Shift+P"}},
        {"quick",new[] {"Go","Go to File... Ctrl+P"}},
        {"bindings",new[] {"File","Preferences","Keyboard Shortcuts Ctrl+K Ctrl+S"}},
        {"codeprefs",new[] {"File","Preferences","Settings Ctrl+,"}},
        {"problems",new[] {"View","Problems Ctrl+Shift+M"}},
        {"output",new[] {"View","Output Ctrl+Shift+U"}}
    };

    static bool Has(AutomationElement node, string token)
    {
        return (node.Current.ClassName ?? "").Split(' ').Contains(token);
    }

    static IEnumerable<AutomationElement> Children(AutomationElement parent, ControlType type)
    {
        Check();
        var filter = new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, type),
            new PropertyCondition(AutomationElement.ProcessIdProperty, pid),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false));
        var matches = parent.FindAll(TreeScope.Children, filter);
        Require(matches.Count < 100);
        return matches.Cast<AutomationElement>();
    }

    static bool Visible(AutomationElement node)
    {
        var info = node.Current;
        return info.IsEnabled && !info.IsOffscreen && info.ProcessId == pid && !info.IsPassword;
    }

    static AutomationElement Workbench()
    {
        var rootElement = AutomationElement.FromHandle(root);
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(rootElement);
        AutomationElement shell = null;
        int budget = 90;
        while (queue.Count > 0) {
            Require(--budget >= 0);
            var parent = queue.Dequeue();
            foreach (var doc in Children(parent, ControlType.Document).Where(Visible)) {
                Require(shell == null && doc.Current.AutomationId == "RootWebArea");
                shell = doc;
            }
            if (shell != null) continue;
            foreach (var pane in Children(parent, ControlType.Pane).Where(Visible)) queue.Enqueue(pane);
        }
        if (shell == null) return null;
        var frame = rootElement.Current.BoundingRectangle;
        var area = shell.Current.BoundingRectangle;
        Require(!area.IsEmpty && area.Width >= frame.Width*.85 && area.Height >= frame.Height*.8);
        var group = Children(shell, ControlType.Group).Where(Visible).SingleOrDefault();
        if (group == null) return null;
        return Children(group, ControlType.Pane).SingleOrDefault(n => Visible(n) &&
            Has(n,"monaco-workbench") && Has(n,"windows") && Has(n,"chromium"));
    }

    static AutomationElement WaitFor(Func<AutomationElement> find, int ms)
    {
        long deadline = timer.ElapsedMilliseconds + ms;
        do {
            Check();
            try {
                var result = find();
                if (result != null) return result;
            } catch (ElementNotAvailableException) {}
            Thread.Sleep(25);
        } while (timer.ElapsedMilliseconds < deadline);
        throw new TimeoutException();
    }

    static bool MatchTab(AutomationElement item, string title, bool sidebar)
    {
        if (!Visible(item) || !Has(item, "action-item") || Has(item, "icon") != sidebar) return false;
        string label = item.Current.Name;
        return label == title || label.StartsWith(title + " (", StringComparison.Ordinal);
    }

    static AutomationElement Tab(AutomationElement work, string title, bool sidebar)
    {
        return Children(work, ControlType.Tab)
            .Where(tab => Visible(tab) && tab.Current.Name == "Active View Switcher" && Has(tab, "actions-container"))
            .SelectMany(tab => Children(tab, ControlType.TabItem))
            .SingleOrDefault(item => MatchTab(item, title, sidebar));
    }

    static bool Selected(AutomationElement node)
    {
        return node != null && Has(node, "checked") &&
            ((SelectionItemPattern)node.GetCurrentPattern(SelectionItemPattern.Pattern)).Current.IsSelected;
    }

    static AutomationElement Modal(AutomationElement work)
    {
        return Children(work, ControlType.Group).SingleOrDefault(n => Visible(n) &&
            (Has(n,"monaco-modal-editor-block") || Has(n,"quick-input-widget")));
    }

    static bool At(AutomationElement work, string key)
    {
        var modal = Modal(work);
        if (key == "bindings" || key == "codeprefs") {
            string expected = key == "bindings" ? "Keyboard Shortcuts" : "Settings";
            return modal != null && Has(modal, "monaco-modal-editor-block") &&
                Children(modal, ControlType.Window).Any(n => Visible(n) && Has(n,"modal-editor-part") &&
                    Has(n,"editor") && n.Current.Name == expected);
        }
        if (key == "palette" || key == "quick") {
            if (modal == null || !Has(modal, "quick-input-widget")) return false;
            string expected = key == "palette" ? "Type the name of a command to run." : "Search files by name";
            return Children(modal, ControlType.Edit).Any(n => Visible(n) && Has(n,"input") &&
                n.Current.Name.StartsWith(expected, StringComparison.Ordinal));
        }
        if (modal != null) return false;
        if (key == "problems" || key == "output")
            return !Has(work, "nopanel") && Selected(Tab(work, key == "output" ? "Output" : "Problems", false));
        return !Has(work,"nosidebar") && Selected(Tab(work, Activity[key], true));
    }

    // Electron may flag a newly expanded drop-down as offscreen even when
    // the popup sits inside the window. Accept only a fresh, anchored menu
    // with a real on-screen rectangle and an exact, fixed label.
    static Rectangle Bounds(AutomationElement node)
    {
        var r = node.Current.BoundingRectangle;
        var frame = AutomationElement.FromHandle(root).Current.BoundingRectangle;
        Require(!r.IsEmpty && r.Width > 0 && r.Height > 0 &&
                frame.Contains(r.Left + r.Width/2, r.Top + r.Height/2));
        return new Rectangle((int)r.Left, (int)r.Top, (int)r.Width, (int)r.Height);
    }

    static bool Item(AutomationElement n, string expected, string style)
    {
        var c = n.Current;
        return c.ProcessId == pid && !c.IsPassword && c.IsEnabled &&
            c.ControlType == ControlType.MenuItem && Has(n,style) && c.Name == expected;
    }

    static AutomationElement Popup(AutomationElement parent)
    {
        return Children(parent, ControlType.Menu).SingleOrDefault(n => Has(n, "actions-container"));
    }

    static void Expand(AutomationElement item, string name, string style)
    {
        var pattern = (ExpandCollapsePattern)item.GetCurrentPattern(ExpandCollapsePattern.Pattern);
        var state = pattern.Current.ExpandCollapseState;
        // Electron can expose a working menu as LeafNode. Check that the
        // exact child popup appears in response to this one expansion.
        Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.LeafNode);
        var expand = DefaultAction(item);
        PointAt(Bounds(item),name);
        Require(Item(item, name, style) && pattern.Current.ExpandCollapseState == state);
        Check();
        expand.DoDefaultAction();
    }

    static void Menu(AutomationElement work, string[] path)
    {
        stage = "menu";
        var bar = Children(work, ControlType.MenuBar).Single(n => Visible(n) && Has(n, "menubar"));
        var top = Children(bar, ControlType.MenuItem).Single(n => Visible(n) && Item(n,path[0],"menubar-menu-button"));
        Require(Popup(top) == null);
        Expand(top,path[0],"menubar-menu-button");
        var menu = WaitFor(() => Popup(top), 1400);
        // VS Code publishes its menu tree before it accepts an item action.
        // Keep the pointer and Stop live while the popup finishes opening.
        Require(!cancel.WaitOne(230));
        if (path.Length == 3) {
            stage = "submenu";
            string branch = path[1];
            var sub = WaitFor(() => Children(menu,ControlType.MenuItem).SingleOrDefault(
                n => Item(n,branch,"monaco-submenu-item")), 1200);
            Require(Popup(menu) == null && Automation.Compare(menu,Popup(top)));
            Expand(sub,branch,"monaco-submenu-item");
            var parent = menu;
            menu = WaitFor(() => Popup(parent), 1400);
            Require(!cancel.WaitOne(230));
        }
        string target = path.Last();
        var leaf = WaitFor(() => Children(menu,ControlType.MenuItem).SingleOrDefault(
            n => Item(n, target,"action-menu-item")), 1200);
        var invoke = DefaultAction(leaf);
        PointAt(Bounds(leaf),target.Split(new[] {" Ctrl+"},StringSplitOptions.None)[0].TrimEnd('.'));
        var live = Popup(top);
        if (path.Length == 3) live = Popup(live);
        Require(Automation.Compare(menu,live) && Item(leaf,target,"action-menu-item") &&
                !Has(leaf,"monaco-submenu-item") && Visible(top));
        Check();
        invoke.DoDefaultAction();
    }

    static string Code(string action, string previous)
    {
        Require(Activity.ContainsKey(action) || CodePaths.ContainsKey(action));
        stage = "window";
        var work = WaitFor(Workbench, 1700);
        if (previous != null) {
            stage = "changed";
            Require(Activity.ContainsKey(previous) && At(work,previous));
        }
        if (At(work,action)) return "present";
        Require(Modal(work) == null);
        if (Activity.ContainsKey(action)) {
            stage = "toolbar";
            string title = Activity[action];
            var item = Tab(work,title,true);
            Require(item != null && !Selected(item));
            var selection = (SelectionItemPattern)item.GetCurrentPattern(SelectionItemPattern.Pattern);
            var activate = DefaultAction(item);
            PointAt(Bounds(item),title);
            Require(MatchTab(item,title,true) && !selection.Current.IsSelected &&
                    (previous == null || At(work,previous)));
            Check();
            activate.DoDefaultAction();
        } else Menu(work,CodePaths[action]);
        stage = "verify";
        WaitFor(() => At(work,action) ? work : null, 2400);
        return "opened";
    }
}
