// The VS Code workbench exposes a narrow, fixed accessibility structure.
// Never descend into open files, webviews, terminal contents or search results.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

static partial class EditorNav
{
    static readonly Dictionary<string,string> Activity = new Dictionary<string,string> {
        {"explorer","Explorer"}, {"find","Search"}, {"scm","Source Control"},
        {"debug","Run and Debug"}, {"addons","Extensions"}
    };
    static readonly Dictionary<string,string[]> CodePaths = new Dictionary<string,string[]> {
        {"palette",new[] {"View","Command Palette..."}},
        {"quick",new[] {"Go","Go to File..."}},
        {"bindings",new[] {"File","Preferences","Keyboard Shortcuts"}},
        {"codeprefs",new[] {"File","Preferences","Settings"}},
        {"problems",new[] {"View","Problems"}},
        {"output",new[] {"View","Output"}}
    };
    // This suffix is presentation only. Never synthesize a shortcut.
    const string FunctionKey = @"F(?:[1-9]|1[0-9]|2[0-4])";
    const string Key = @"(?:(?:(?:Ctrl|Shift|Alt)\+){1,3}(?:[A-Z0-9,]|" + FunctionKey + ")|" + FunctionKey + ")";
    static readonly Regex Binding = new Regex(@"\A " + Key + "(?: " + Key + @")?\z",
                                              RegexOptions.CultureInvariant);

    static bool Has(AutomationElement node, string token)
    {
        return (node.Current.ClassName ?? "").Split(' ').Contains(token);
    }

    static IEnumerable<AutomationElement> Children(AutomationElement parent, ControlType type, string name = null)
    {
        Check();
        Condition filter = new AndCondition(Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ControlTypeProperty, type),
            new PropertyCondition(AutomationElement.ProcessIdProperty, pid),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false));
        if (name != null) filter = new AndCondition(filter, new PropertyCondition(AutomationElement.NameProperty, name));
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
        if (!Has(item, "action-item") || Has(item, "icon") != sidebar) return false;
        string label = item.Current.Name;
        if (label != title && !label.StartsWith(title + " (", StringComparison.Ordinal)) return false;
        Require(item.Current.IsEnabled);
        return Visible(item);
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

    // With a hidden Activity Bar there may be no selected tab to inspect.
    // The toolbar can keep the previous view's accessible name after
    // switching. Check the title, adjacent action strip and their placement
    // directly under the workbench, never names in documents or tree content.
    static bool Header(AutomationElement work, string key)
    {
        string title = key == "debug" ? "Run And Debug: Run" : Activity[key];
        var label = Children(work, ControlType.Text, title).SingleOrDefault(n =>
            Visible(n) && String.IsNullOrEmpty(n.Current.ClassName));
        if (label == null) return false;
        var bar = TreeWalker.ControlViewWalker.GetNextSibling(label);
        if (bar == null || !Visible(bar) || !Has(bar,"actions-container")) return false;
        var type = bar.Current.ControlType;
        if (type != ControlType.ToolBar && type != ControlType.List) return false;
        var left = label.Current.BoundingRectangle;
        var right = bar.Current.BoundingRectangle;
        var frame = work.Current.BoundingRectangle;
        if (left.IsEmpty || left.Width <= 0 || left.Height <= 0 || !frame.Contains(left)) return false;
        string tools = key == "debug" ? "Run and Debug: Run actions" : title + " actions";
        if (bar.Current.Name == tools) return true;
        if (right.IsEmpty || !frame.Contains(right) || Math.Abs(left.Top-right.Top) > 2 ||
            Math.Abs(left.Height-right.Height) > 2 || Math.Abs(left.Right-right.Left) > 16) return false;
        // Require a separate view-specific control when the toolbar is stale.
        if (key == "explorer") return Children(work, ControlType.Button).Any(n =>
            Visible(n) && Has(n,"pane-header") && Has(n,"timeline-view"));
        if (key == "find") return Children(work, ControlType.Button).Any(n =>
            Visible(n) && Has(n,"toggle-replace-button") && Has(n,"codicon-search-show-replace"));
        if (key == "addons") return Children(work, ControlType.Button).Any(n =>
            Visible(n) && Has(n,"pane-header") && Has(n,"extension-view-header"));
        if (key == "debug") return Children(work, ControlType.Group).Any(n =>
            Visible(n) && Has(n,"welcome-view-content") &&
            Children(n, ControlType.Button, "Run and Debug").Any(Visible));
        return false;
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
        if (Has(work,"nosidebar")) return false;
        var item = Tab(work, Activity[key], true);
        return item != null ? Selected(item) : Header(work,key);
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

    static bool Leaf(AutomationElement node, string label)
    {
        var c = node.Current;
        if (c.ProcessId != pid || c.IsPassword || !c.IsEnabled || c.ControlType != ControlType.MenuItem ||
            !Has(node,"action-menu-item") || Has(node,"monaco-submenu-item")) return false;
        string text = c.Name;
        return text == label || (text.Length <= label.Length + 52 &&
            text.StartsWith(label, StringComparison.Ordinal) && Binding.IsMatch(text.Substring(label.Length)));
    }

    static void StillOn(AutomationElement work, string previous)
    {
        Check();
        var fresh = Workbench();
        Require(fresh != null && Automation.Compare(fresh,work) && Modal(fresh) == null &&
                (previous == null || At(fresh,previous)));
    }

    static void Menu(AutomationElement work, string action, string previous)
    {
        bool fallback = Activity.ContainsKey(action);
        bool debug = action == "debug";
        var path = fallback ? new[] {"View", debug ? "Run" : Activity[action]} : CodePaths[action];
        stage = "layout";
        var bar = Children(work, ControlType.MenuBar).Single(n => Visible(n) && Has(n, "menubar"));
        var top = Children(bar, ControlType.MenuItem).Single(n => Visible(n) && Item(n,path[0],"menubar-menu-button"));
        stage = "menu";
        Require(!Children(bar,ControlType.MenuItem).Any(n => Popup(n) != null));
        StillOn(work,previous);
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
        Func<AutomationElement> find = () => Children(menu,ControlType.MenuItem)
            .SingleOrDefault(n => Leaf(n,target));
        var leaf = WaitFor(find, 1200);
        string original = leaf.Current.Name;
        // Only the stock sidebar navigation command under View can open
        // Run and Debug. Never use a remapped Run command or press a key.
        if (debug) Require(path[0] == "View" && original == "Run Ctrl+Shift+D");
        var invoke = DefaultAction(leaf);
        PointAt(Bounds(leaf),debug ? Activity[action] : target.TrimEnd('.'));
        StillOn(work,previous);
        var live = Popup(top);
        if (path.Length == 3) live = Popup(live);
        Require(live != null && Automation.Compare(menu,live) && Visible(top) &&
                Item(top,path[0],"menubar-menu-button") && Automation.Compare(leaf,find()) &&
                Item(leaf,original,"action-menu-item") && !Has(leaf,"monaco-submenu-item"));
        if (fallback) Require(Tab(work,Activity[action],true) == null && !At(work,action));
        Check();
        invoke.DoDefaultAction();
    }

    static string Code(string action, string previous, bool alternate)
    {
        Require(Activity.ContainsKey(action) || CodePaths.ContainsKey(action));
        stage = "window";
        var work = WaitFor(Workbench, 1700);
        if (previous != null) {
            stage = "changed";
            Require((Activity.ContainsKey(previous) || previous == "problems" || previous == "output") &&
                    previous != action && At(work,previous));
        }
        if (At(work,action)) return "present";
        Require(Modal(work) == null);
        stage = "toolbar";
        bool sidebar = Activity.ContainsKey(action);
        bool panel = action == "problems" || action == "output";
        string title = sidebar ? Activity[action] : CodePaths[action].Last();
        var item = sidebar || (panel && !Has(work, "nopanel")) ? Tab(work,title,sidebar) : null;
        bool recovered = false;
        if (item != null) {
            Require(!Has(item,"checked"));
            var selection = (SelectionItemPattern)item.GetCurrentPattern(SelectionItemPattern.Pattern);
            var activate = DefaultAction(item);
            PointAt(Bounds(item),title);
            StillOn(work,previous);
            Require(Automation.Compare(item, Tab(work,title,sidebar)) && !selection.Current.IsSelected);
            Check();
            activate.DoDefaultAction();
        } else {
            if (sidebar) {
                if (!alternate) return "budget";
                // A missing tab before dispatch permits a different route.
                // Never try a second route after issuing a tab selection.
                recovered = true;
            }
            Menu(work,action,previous);
        }
        stage = "verify";
        WaitFor(() => At(work,action) ? work : null, 2400);
        return recovered ? "opened-menu" : "opened";
    }
}
