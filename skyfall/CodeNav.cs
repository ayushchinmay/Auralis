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

    // A narrow panel can replace all tab labels with Additional Views.
    // Require one row of adjacent switcher, view actions and panel controls
    // plus a separate view-specific control. Never read output or filter text.
    static bool FoldedPanel(AutomationElement work, string key)
    {
        string title = key == "problems" ? "Problems" : "Output";
        var actions = Children(work,ControlType.ToolBar,title+" actions")
            .SingleOrDefault(n => Visible(n) && Has(n,"actions-container"));
        if (actions == null) return false;
        var walker = TreeWalker.ControlViewWalker;
        var tabs = walker.GetPreviousSibling(actions);
        var tools = walker.GetNextSibling(actions);
        if (tabs == null || tools == null || !Visible(tabs) || !Visible(tools) ||
            tabs.Current.ControlType != ControlType.Tab || tabs.Current.Name != "Active View Switcher" ||
            !Has(tabs,"actions-container") || tools.Current.ControlType != ControlType.ToolBar ||
            !Has(tools,"actions-container") || !Has(tools,"highlight-toggled")) return false;
        var visible = Children(tabs,ControlType.TabItem).Where(Visible).ToArray();
        if (visible.Length != 1 || visible[0].Current.Name != "Additional Views" ||
            !Has(visible[0],"action-item") || !Has(visible[0],"icon") ||
            !Children(tools,ControlType.Button).Any(n => Visible(n) && Has(n,"codicon-panel-close"))) return false;
        var left = tabs.Current.BoundingRectangle;
        var center = actions.Current.BoundingRectangle;
        var right = tools.Current.BoundingRectangle;
        var frame = work.Current.BoundingRectangle;
        if (new[] {left,center,right}.Any(r => r.IsEmpty || r.Width <= 0 || r.Height <= 0 ||
                !frame.Contains(r) || Math.Abs(r.Top-center.Top) > 2 || Math.Abs(r.Height-center.Height) > 2) ||
            Math.Abs(left.Right-center.Left) > 16 || Math.Abs(center.Right-right.Left) > 16) return false;
        var content = key == "problems" ?
            Children(work,ControlType.Edit,"Filter Problems").SingleOrDefault(n => Visible(n) && Has(n,"input")) :
            Children(work,ControlType.Document).SingleOrDefault(n => Visible(n) &&
                Has(n,"pane-body") && Has(n,"output-view"));
        if (content == null) return false;
        var box = content.Current.BoundingRectangle;
        return !box.IsEmpty && box.Width > 0 && box.Height > 0 && frame.Contains(box) &&
            box.Top >= center.Bottom-2 && box.Left >= left.Left-16 && box.Right <= right.Right+16;
    }

    // Single and hidden tabs have no selected tab peer. Match the built-in
    // page's fixed chrome, never a document title, edit value or list row.
    static bool PreferencePage(AutomationElement editor, string key)
    {
        // A visible page in an inactive split must not count as the destination.
        var headers = Children(editor, ControlType.Group).Where(n => Visible(n) && Has(n,"title")).Take(2).ToArray();
        Require(headers.Length == 1 && !Has(headers[0],"tabs"));
        if (key == "codeprefs") {
            var instance = Children(editor, ControlType.Group).SingleOrDefault(n =>
                Visible(n) && Has(n,"editor-instance"));
            if (instance == null) return false;
            var page = Children(instance, ControlType.Group).SingleOrDefault(n =>
                Visible(n) && Has(n,"settings-editor"));
            return page != null && Children(page, ControlType.Tree, "Settings")
                .SingleOrDefault(n => Visible(n) && Has(n,"settings-editor-tree") && Has(n,"monaco-list")) != null;
        }
        var list = Children(editor, ControlType.List, "Keybindings")
            .SingleOrDefault(n => Visible(n) && Has(n,"monaco-list"));
        if (list == null) return false;
        var search = Children(editor, ControlType.Edit).SingleOrDefault(n => Visible(n) && Has(n,"input"));
        if (search == null || !Regex.IsMatch(search.Current.Name, @"\AShowing [0-9]{1,7} Keybindings\b"))
            return false;
        var toolbar = TreeWalker.ControlViewWalker.GetNextSibling(search);
        return toolbar != null && Visible(toolbar) && toolbar.Current.ControlType == ControlType.ToolBar &&
            Has(toolbar,"actions-container") && Automation.Compare(editor,TreeWalker.ControlViewWalker.GetParent(toolbar));
    }

    // With workbench.editor.useModal off, verify the active built-in editor.
    static bool PreferenceTab(AutomationElement work, string expected, string key)
    {
        var editor = Children(work, ControlType.Group).SingleOrDefault(n =>
            Visible(n) && Has(n,"part") && Has(n,"editor"));
        if (editor == null) return false;
        if (!Has(editor,"editor-tabs-multiple")) return PreferencePage(editor,key);
        var strip = Children(editor, ControlType.Group).Where(n => Visible(n) && Has(n,"title") && Has(n,"tabs"))
            .SelectMany(n => Children(n, ControlType.Tab))
            .Where(n => Visible(n) && Has(n,"tabs-container")).Take(2).ToArray();
        if (strip.Length != 1) return false;
        var tab = Children(strip[0], ControlType.TabItem, expected).SingleOrDefault(n =>
            Visible(n) && Has(n,"tab") && Has(n,"active") && Has(n,"selected"));
        if (tab == null || !((SelectionItemPattern)tab.GetCurrentPattern(SelectionItemPattern.Pattern))
                .Current.IsSelected) return false;
        string icon = key == "bindings" ? "codicon-keybindings-editor-label-icon" : "codicon-settings-editor-label-icon";
        return Children(tab, ControlType.Group, expected).Any(n =>
            Visible(n) && Has(n,"tab-label") && Has(n,"predefined-file-icon") && Has(n,icon));
    }

    static bool At(AutomationElement work, string key)
    {
        var modal = Modal(work);
        if (key == "bindings" || key == "codeprefs") {
            string expected = key == "bindings" ? "Keyboard Shortcuts" : "Settings";
            if (modal == null) return PreferenceTab(work, expected, key);
            return Has(modal, "monaco-modal-editor-block") &&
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
        if (key == "problems" || key == "output") {
            if (Has(work,"nopanel")) return false;
            var tab = Tab(work,key == "output" ? "Output" : "Problems",false);
            return tab != null ? Selected(tab) : FoldedPanel(work,key);
        }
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

    // VS Code publishes the popup before it will accept another action.
    // Use that interval to locate the next item, then recheck its identity.
    static void WaitForMenu(long ready)
    {
        long remaining = ready - timer.ElapsedMilliseconds;
        if (remaining > 0) Require(!cancel.WaitOne((int)remaining));
        Check();
    }

    static void StillOn(AutomationElement work, string previous)
    {
        Check();
        var fresh = Workbench();
        Require(fresh != null && Automation.Compare(fresh,work) && Modal(fresh) == null &&
                (previous == null || At(fresh,previous)));
    }

    static string Menu(AutomationElement work, string action, string previous, bool allowOverflow)
    {
        bool fallback = Activity.ContainsKey(action);
        bool debug = action == "debug";
        var path = fallback ? new[] {"View", debug ? "Run" : Activity[action]} : CodePaths[action];
        stage = "layout";
        Func<AutomationElement> liveBar = () => Children(work,ControlType.MenuBar)
            .Single(n => Visible(n) && Has(n,"menubar"));
        var bar = liveBar();
        Func<string,AutomationElement> button = label => Children(bar,ControlType.MenuItem,label)
            .SingleOrDefault(n => Visible(n) && Item(n,label,"menubar-menu-button"));
        var top = button(path[0]);
        bool folded = top == null;
        bool compact = Has(bar,"compact");
        string opener = folded ? (compact ? "Application Menu" : "More") : path[0];
        if (folded) {
            top = button(opener);
            Require(top != null && (!compact || Has(bar,"overflow-menu-only")));
            if (!allowOverflow) return "budget";
        }
        // Track every live popup and the item that opened it. Nested VS Code
        // menus are children of their parent menu, not of the invoking item.
        var branches = path.Take(path.Length-1).Skip(folded ? 0 : 1).ToArray();
        var triggers = new List<AutomationElement>();
        var popups = new List<AutomationElement>();
        Func<AutomationElement,string,AutomationElement> branch = (parent,label) =>
            Children(parent,ControlType.MenuItem,label).SingleOrDefault(n => Item(n,label,"monaco-submenu-item"));
        Action validate = () => {
            StillOn(work,previous);
            Require(Automation.Compare(bar,liveBar()) && Has(bar,"compact") == compact &&
                Automation.Compare(top,button(opener)) && (!folded || button(path[0]) == null));
            Require(!Children(bar,ControlType.MenuItem).Any(n => !Automation.Compare(n,top) && Popup(n) != null));
            for (int i = 0; i < popups.Count; ++i) {
                var parent = i == 0 ? top : popups[i-1];
                Require(Automation.Compare(popups[i],Popup(parent)));
                if (i > 0) Require(Automation.Compare(triggers[i-1],branch(parent,branches[i-1])));
            }
            Require(Popup(popups.Count == 0 ? top : popups.Last()) == null);
        };
        stage = "menu";
        validate();
        Expand(top,opener,"menubar-menu-button");
        popups.Add(WaitFor(() => Popup(top), 1400));
        long ready = timer.ElapsedMilliseconds + 230;
        foreach (var name in branches) {
            stage = "submenu";
            var parent = popups.Last();
            var sub = WaitFor(() => branch(parent,name), 1200);
            WaitForMenu(ready);
            validate();
            Require(Automation.Compare(sub,branch(parent,name)));
            Expand(sub,name,"monaco-submenu-item");
            triggers.Add(sub);
            popups.Add(WaitFor(() => Popup(parent), 1400));
            ready = timer.ElapsedMilliseconds + 230;
        }
        var menu = popups.Last();
        string target = path.Last();
        Func<AutomationElement> find = () => Children(menu,ControlType.MenuItem)
            .SingleOrDefault(n => Leaf(n,target));
        var leaf = WaitFor(find, 1200);
        WaitForMenu(ready);
        string original = leaf.Current.Name;
        // Only the stock sidebar navigation command under View can open
        // Run and Debug. Never use a remapped Run command or press a key.
        if (debug) Require(path[0] == "View" && original == "Run Ctrl+Shift+D");
        var invoke = DefaultAction(leaf);
        PointAt(Bounds(leaf),debug ? Activity[action] : target.TrimEnd('.'));
        validate();
        Require(Automation.Compare(leaf,find()) &&
                Item(leaf,original,"action-menu-item") && !Has(leaf,"monaco-submenu-item"));
        if (fallback) Require(Tab(work,Activity[action],true) == null && !At(work,action));
        Check();
        invoke.DoDefaultAction();
        return folded ? "opened-overflow" : fallback ? "opened-menu" : "opened";
    }

    static readonly Dictionary<string,string[]> Categories = new Dictionary<string,string[]> {
        {"codetext",new[] {"Text Editor"}},
        {"codefont",new[] {"Text Editor","Font"}},
        {"codeformat",new[] {"Text Editor","Formatting"}},
        {"codeminimap",new[] {"Text Editor","Minimap"}},
        {"codecursor",new[] {"Text Editor","Cursor"}},
        {"codefiles",new[] {"Text Editor","Files"}},
        {"codebench",new[] {"Workbench"}},
        {"codewindow",new[] {"Window"}}
    };

    // Only walk the active built-in settings editor. Never read setting values.
    static AutomationElement SettingsPage(AutomationElement work)
    {
        if (!At(work,"codeprefs")) return null;
        var modal = Modal(work);
        var editor = modal == null ?
            Children(work,ControlType.Group).SingleOrDefault(n => Visible(n) && Has(n,"part") && Has(n,"editor")) :
            Children(modal,ControlType.Window,"Settings").SingleOrDefault(n => Visible(n) && Has(n,"modal-editor-part"));
        if (editor == null) return null;
        var instance = Children(editor,ControlType.Group).SingleOrDefault(n => Visible(n) && Has(n,"editor-instance"));
        return instance == null ? null : Children(instance,ControlType.Group)
            .SingleOrDefault(n => Visible(n) && Has(n,"settings-editor"));
    }

    static AutomationElement Category(AutomationElement page, string title)
    {
        var wrapper = Children(page,ControlType.Group,"Settings")
            .SingleOrDefault(n => Visible(n) && Has(n,"settings-toc-wrapper"));
        if (wrapper == null) return null;
        var tree = Children(wrapper,ControlType.Tree,"Settings Table of Contents")
            .SingleOrDefault(n => Visible(n) && Has(n,"monaco-list"));
        return tree == null ? null : Children(tree,ControlType.TreeItem,title + ", group")
            .SingleOrDefault(n => Visible(n) && Has(n,"monaco-list-row"));
    }

    static bool SelectedRow(AutomationElement page, string title)
    {
        var row = Category(page,title);
        return row != null && Has(row,"selected") &&
            ((SelectionItemPattern)row.GetCurrentPattern(SelectionItemPattern.Pattern)).Current.IsSelected;
    }

    static bool SelectedCategory(AutomationElement page, string title)
    {
        if (!SelectedRow(page,title)) return false;
        var pane = Children(page,ControlType.Tree,"Settings")
            .SingleOrDefault(n => Visible(n) && Has(n,"settings-editor-tree") && Has(n,"monaco-list"));
        return pane != null && Children(pane,ControlType.TreeItem,title)
            .Any(n => Visible(n) && Has(n,"monaco-list-row"));
    }

    sealed class SettingField
    {
        internal readonly string category, name, caption;
        internal readonly ControlType role;
        internal SettingField(string category, string name, ControlType role, string caption)
        {
            this.category = category;
            this.name = name;
            this.role = role;
            this.caption = caption;
        }
    }

    static readonly Dictionary<string,SettingField> Fields = new Dictionary<string,SettingField> {
        {"codefontsize",new SettingField("codefont","editor.fontSize",ControlType.Spinner,"Font Size")},
        {"codefamily",new SettingField("codefont","editor.fontFamily",ControlType.Edit,"Font Family")},
        {"codefmtsave",new SettingField("codeformat","editor.formatOnSave",ControlType.CheckBox,"Format On Save")},
        {"codefmtpaste",new SettingField("codeformat","editor.formatOnPaste",ControlType.CheckBox,"Format On Paste")},
        {"codefmttype",new SettingField("codeformat","editor.formatOnType",ControlType.CheckBox,"Format On Type")},
        {"codefmtmode",new SettingField("codeformat","editor.formatOnSaveMode",ControlType.ComboBox,"Format On Save Mode")},
        {"codeautosave",new SettingField("codefiles","files.autoSave",ControlType.ComboBox,"Auto Save")},
        {"codedelay",new SettingField("codefiles","files.autoSaveDelay",ControlType.Spinner,"Auto Save Delay")},
    };

    static AutomationElement Field(AutomationElement page, SettingField field, bool partial = false)
    {
        var pane = Children(page,ControlType.Tree,"Settings")
            .SingleOrDefault(n => Visible(n) && Has(n,"settings-editor-tree") && Has(n,"monaco-list"));
        if (pane == null) return null;
        // Match only the built-in identifier and role. Never query the value,
        // focus an editor, open a dropdown or invoke a checkbox.
        var nodes = pane.FindAll(TreeScope.Descendants,new AndCondition(
            Automation.ControlViewCondition,
            new PropertyCondition(AutomationElement.ProcessIdProperty,pid),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),
            new PropertyCondition(AutomationElement.ControlTypeProperty,field.role),
            new PropertyCondition(AutomationElement.NameProperty,field.name)));
        if (nodes.Count == 0) return null;
        Require(nodes.Count == 1);
        var node = nodes[0];
        if (!Visible(node) || !Has(node,"setting-control-focus-target")) return null;
        var rect = node.Current.BoundingRectangle;
        var viewport = pane.Current.BoundingRectangle;
        if (rect.IsEmpty || viewport.IsEmpty || !viewport.IntersectsWith(rect) ||
            (!partial && !viewport.Contains(rect))) return null;
        var parent = TreeWalker.ControlViewWalker.GetParent(node);
        for (int depth = 0; parent != null && depth < 12; depth++) {
            Check();
            if (!Visible(parent) || Automation.Compare(parent,pane)) return null;
            if (parent.Current.ControlType == ControlType.TreeItem) {
                if (!Has(parent,"monaco-list-row") ||
                    !Automation.Compare(TreeWalker.ControlViewWalker.GetParent(parent),pane)) return null;
                return node;
            }
            parent = TreeWalker.ControlViewWalker.GetParent(parent);
        }
        return null;
    }

    static string OpenField(SettingField field, string previous, bool alternate, bool overflow)
    {
        var path = Categories[field.category];
        string status;
        AutomationElement priorPage = null;
        if (previous != null && Fields.ContainsKey(previous)) {
            // A follow-up never opens Settings or expands a parent. Recheck
            // the prior field before using the reduced action budget.
            stage = "changed";
            var prior = Fields[previous];
            var active = Workbench();
            var settings = SettingsPage(active);
            var title = Categories[prior.category].Last();
            Require(field != prior && settings != null && SelectedRow(settings,title));
            var anchor = Field(settings,prior);
            Require(anchor != null);
            status = "present";
            if (prior.category != field.category) {
                var sibling = Category(settings,path.Last());
                Require(sibling != null);
                var selection = (SelectionItemPattern)sibling.GetCurrentPattern(SelectionItemPattern.Pattern);
                PointAt(Bounds(sibling),path.Last());
                Require(Automation.Compare(settings,SettingsPage(active)) && SelectedRow(settings,title) &&
                        Automation.Compare(anchor,Field(settings,prior)) &&
                        Automation.Compare(sibling,Category(settings,path.Last())));
                Check();
                selection.Select();
                stage = "verify";
                WaitFor(() => SelectedCategory(settings,path.Last()) ? settings : null,1400);
                status = "opened";
            }
            Check();
            priorPage = settings;
        } else status = OpenCategory(path,previous,alternate,overflow,field);
        if (status == "budget") return status;
        stage = "verify";
        var work = Workbench();
        var page = SettingsPage(work);
        Require(page != null && (priorPage == null || Automation.Compare(priorPage,page)) &&
                SelectedRow(page,path.Last()));
        var node = WaitFor(() => Field(page,field,true),900);
        var visible = Field(page,field);
        if (visible != null) Require(Automation.Compare(node,visible));
        else {
            // Compact settings windows can clip the bottom of a control.
            // Scroll only the already identified, partially visible field.
            var scroll = (ScrollItemPattern)node.GetCurrentPattern(ScrollItemPattern.Pattern);
            Require(Automation.Compare(page,SettingsPage(work)) && SelectedCategory(page,path.Last()) &&
                    Automation.Compare(node,Field(page,field,true)));
            Check();
            scroll.ScrollIntoView();
            Require(Automation.Compare(node,WaitFor(() => Field(page,field),750)));
        }
        var box = Bounds(node);
        Check();
        PointAt(box,field.caption);
        // Keep the final pointer visible while the approval guard is live.
        Require(!cancel.WaitOne(520));
        Check();
        // The section heading can scroll out of the virtualized content
        // tree. Recheck the selected contents row and the exact field.
        Require(Automation.Compare(page,SettingsPage(work)) && SelectedRow(page,path.Last()));
        var current = Field(page,field);
        Require(current != null && Automation.Compare(node,current) && box == Bounds(current));
        Check();
        return status;
    }

    static string OpenCategory(string[] path, string previous, bool alternate, bool overflow, SettingField field = null)
    {
        string result = Code("codeprefs",previous,alternate,overflow);
        if (result == "budget") return result;
        stage = "verify";
        var work = WaitFor(Workbench,1200);
        var page = WaitFor(() => SettingsPage(work),1200);
        if (field != null && SelectedRow(page,path.Last()) && Field(page,field) != null) return result;
        if (SelectedCategory(page,path.Last())) return result;
        foreach (string title in path) {
            // Selecting an already expanded parent can collapse its children.
            if (title != path.Last() && Category(page,path.Last()) != null) continue;
            if (SelectedCategory(page,title)) continue;
            var row = WaitFor(() => Category(page,title),1000);
            var select = (SelectionItemPattern)row.GetCurrentPattern(SelectionItemPattern.Pattern);
            PointAt(Bounds(row),title);
            Require(Automation.Compare(page,SettingsPage(work)) && Automation.Compare(row,Category(page,title)));
            Check();
            select.Select();
            WaitFor(() => SelectedCategory(page,title) ? page : null,1400);
        }
        Require(Automation.Compare(page,SettingsPage(work)) && SelectedCategory(page,path.Last()));
        Check();
        return result == "present" ? "opened" : result;
    }

    // Preserve the built-in preference editor as a tab before navigating
    // behind it. Do not dismiss prompts, quick input or document editors.
    static AutomationElement DockButton(AutomationElement work, string title)
    {
        var modal = Modal(work);
        Require(modal != null && Has(modal, "monaco-modal-editor-block"));
        var editor = Children(modal, ControlType.Window).Single(n => Visible(n) && Has(n,"modal-editor-part"));
        Require(Has(editor,"editor") && editor.Current.Name == title);
        var header = Children(editor, ControlType.Group).Single(n => Visible(n) && Has(n,"modal-editor-header"));
        return Children(header, ControlType.ToolBar).Where(n => Visible(n) && Has(n,"actions-container"))
            .SelectMany(bar => Children(bar, ControlType.Button, "Open Modal Editor in Main Window"))
            .Single(n => Visible(n) && Has(n,"action-label") && Has(n,"codicon-open-in-product"));
    }

    static AutomationElement DockPreferences(AutomationElement work)
    {
        stage = "changed";
        string key = At(work,"bindings") ? "bindings" : "codeprefs";
        string title = key == "bindings" ? "Keyboard Shortcuts" : "Settings";
        var button = DockButton(work,title);
        var move = DefaultAction(button);
        PointAt(Bounds(button), "Keep " + title + " open");
        Require(Automation.Compare(work,Workbench()) && Automation.Compare(button,DockButton(work,title)));
        Check();
        move.DoDefaultAction();
        stage = "verify";
        return WaitFor(() => {
            var fresh = Workbench();
            return fresh != null && Modal(fresh) == null && PreferenceTab(fresh,title,key) ? fresh : null;
        }, 2400);
    }

    static string Code(string action, string previous, bool alternate, bool overflow)
    {
        if (Fields.ContainsKey(action)) return OpenField(Fields[action],previous,alternate,overflow);
        if (Categories.ContainsKey(action)) return OpenCategory(Categories[action],previous,alternate,overflow);
        Require(Activity.ContainsKey(action) || CodePaths.ContainsKey(action));
        stage = "window";
        var work = WaitFor(Workbench, 1700);
        if (previous != null) {
            stage = "changed";
            Require((Activity.ContainsKey(previous) || previous == "problems" || previous == "output") &&
                    previous != action && At(work,previous));
        }
        if (At(work,action)) return "present";
        bool sidebar = Activity.ContainsKey(action);
        bool panel = action == "problems" || action == "output";
        bool docked = Modal(work) != null;
        if (docked) {
            Require(previous == null && (sidebar || panel));
            if (!alternate) return "budget";
            work = DockPreferences(work);
            if (At(work,action)) return "opened-docked";
        }
        stage = "toolbar";
        string title = sidebar ? Activity[action] : CodePaths[action].Last();
        var item = sidebar || (panel && !Has(work, "nopanel")) ? Tab(work,title,sidebar) : null;
        string result = docked ? "opened-docked" : "opened";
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
            // Never try a second route after issuing a tab selection.
            if (docked) return "budget";
            if (sidebar && !alternate) return "budget";
            result = Menu(work,action,previous,overflow);
            if (result == "budget") return result;
        }
        stage = "verify";
        WaitFor(() => At(work,action) ? work : null, 2400);
        return result;
    }
}
