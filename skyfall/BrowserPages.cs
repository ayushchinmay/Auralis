// Internal destinations and document identity for the Windows browser helper.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Windows.Automation;

static partial class BrowserNav
{
    sealed class Section {
        public readonly string name, path;
        public Section(string name, string path) { this.name = name; this.path = path; }
    }

    static Dictionary<string, Section> Sections()
    {
        var rows = new Dictionary<string, Section> {
            {"appearance", new Section("Appearance", "appearance")},
            {"languages", new Section("Languages", "languages")},
            {"accessibility", new Section("Accessibility", "accessibility")},
            {"downloadprefs", new Section("Downloads", "downloads")},
            {"defaultbrowser", new Section("Default browser", "defaultBrowser")},
            {"privacy", new Section(edge ? "Privacy, search, and services" : "Privacy and security", "privacy")},
            {"startup", new Section(edge ? "Start, home, and new tab page" : "On startup", edge ? "startHomeNTP" : "onStartup")},
            {"system", new Section(edge ? "System and performance" : "System", "system")}
        };
        if (!edge) {
            rows.Add("performance", new Section("Performance", "performance"));
            rows.Add("search", new Section("Search engine", "search"));
        }
        return rows;
    }

    static string Address(string page)
    {
        string scheme = edge ? "edge://" : "chrome://";
        if (page == "extensions" || page == "downloads" || (!edge && page == "bookmarks")) return scheme + page + "/";
        return scheme + "settings/" + (page == "settings" ? (edge ? "profiles" : "") : Sections()[page].path);
    }

    // This is a native document ValuePattern comparison. Never use a page
    // title, HTML text, or the editable address bar to authorize an action.
    static string DocumentAddress(AutomationElement doc)
    {
        object pattern;
        if (doc.Current.ControlType != ControlType.Document || doc.Current.ProcessId != pid ||
            doc.Current.IsOffscreen || doc.Current.IsPassword ||
            !doc.TryGetCurrentPattern(ValuePattern.Pattern, out pattern)) return null;
        return ((ValuePattern)pattern).Current.Value;
    }

    static AutomationElement[] Children(AutomationElement parent)
    {
        var cache = new CacheRequest();
        cache.Add(AutomationElement.ProcessIdProperty);
        cache.Add(AutomationElement.ControlTypeProperty);
        cache.Add(AutomationElement.IsPasswordProperty);
        cache.Add(AutomationElement.IsOffscreenProperty);
        cache.Add(AutomationElement.IsEnabledProperty);
        cache.Add(AutomationElement.ClassNameProperty);
        using (cache.Activate())
            return parent.FindAll(TreeScope.Children, Automation.ControlViewCondition).Cast<AutomationElement>().ToArray();
    }

    static AutomationElement VisibleDocument(AutomationElement start = null, bool internalCheck = false)
    {
        var queue = new Queue<AutomationElement>();
        var window = start ?? AutomationElement.FromHandle(root);
        queue.Enqueue(window);
        int limit = 350;
        AutomationElement found = null, detached = null;
        while (queue.Count != 0) {
            Check();
            var parent = queue.Dequeue();
            foreach (AutomationElement node in Children(parent)) {
                Require(--limit > 0);
                var c = node.Cached;
                if (c.ProcessId != pid || c.IsPassword || c.IsOffscreen) continue;
                var type = c.ControlType;
                if (type == ControlType.Document) {
                    if (internalCheck && !edge && parent == window) {
                        if (detached != null) return null;
                        detached = node;
                        continue;
                    }
                    if (found != null) return null;
                    found = node;
                } else if (type == ControlType.Pane || type == ControlType.Custom ||
                           type == ControlType.Group || type == ControlType.Window) queue.Enqueue(node);
            }
        }
        if (detached == null || found == null) return found;
        // Chrome can retain the old internal document as a direct child of
        // the HWND when reactivating a tab. For read-only page verification
        // require a single document under the native browser frame and a
        // matching selected tab. Never choose between two mounted documents.
        var address = DocumentAddress(detached);
        if (address != Address("downloads") && address != Address("extensions") && address != Address("bookmarks") &&
            CurrentSettings(detached) == null) return null;
        var mounted = VisibleDocument(BrowserView());
        if (mounted == null || !Automation.Compare(mounted, found) || Automation.Compare(detached, found))
            return null;
        var strip = ReadStrip();
        if (WithoutMemoryUsage(strip.labels[strip.selected]) != mounted.Current.Name ||
            Windows(true).Count != 0) return null;
        return mounted;
    }

    static bool AtPage(string page)
    {
        if (Windows(true).Count != 0) return false;
        try {
            var doc = VisibleDocument(internalCheck: true);
            if (doc == null || DocumentAddress(doc) != Address(page)) return false;
            // Chrome changes the document address before it has finished
            // replacing the previous page and closing the navigation drawer.
            return edge || !Sections().ContainsKey(page) ||
                doc.Current.Name == "Settings - " + Sections()[page].name;
        } catch (ElementNotAvailableException) { return false; }
    }

    static string CurrentSettings(AutomationElement doc)
    {
        string address = DocumentAddress(doc);
        if (address == Address("settings")) return "settings";
        foreach (var key in Sections().Keys)
            if (address == Address(key)) return key;
        return null;
    }

    static bool MenuControl(AutomationElement node, ControlType type, string label)
    {
        var c = node.Current;
        return c.ProcessId == pid && !c.IsPassword && c.IsEnabled && !c.IsOffscreen &&
            c.ControlType == type && c.Name == label;
    }

    static AutomationElement PanelControl(AutomationElement doc, Section section, bool expanded, out bool opener)
    {
        opener = false;
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(doc);
        AutomationElement match = null;
        int budget = 320;
        while (queue.Count != 0) {
            Check();
            var container = queue.Dequeue();
            var controls = Children(container);
            budget -= controls.Length;
            Require(budget >= 0);
            var role = edge ? ControlType.RadioButton : ControlType.MenuItem;
            bool navigation = controls.Any(n => n.Cached.ControlType == role)
                && container.Current.ControlType == (edge ? ControlType.Group : ControlType.Menu)
                && controls.Any(n => n.Cached.ControlType == role && MenuControl(n, role, "Appearance"))
                && controls.Any(n => n.Cached.ControlType == role && MenuControl(n, role, "Default browser"));
            foreach (var node in controls) {
                var c = node.Cached;
                if (c.ProcessId != pid || c.IsPassword || c.IsOffscreen || !c.IsEnabled) continue;
                var type = c.ControlType;
                if (type == ControlType.Group || type == ControlType.Window || type == ControlType.Menu ||
                    type == ControlType.Pane || type == ControlType.ToolBar) queue.Enqueue(node);
                if (!expanded && type == ControlType.Button && MenuControl(node, type, edge ? "Settings menu" : "Main menu")) {
                    opener = true;
                    return node;
                } else if (navigation && type == role && MenuControl(node, role, section.name) &&
                           (edge || c.ClassName == "cr-nav-menu-item")) {
                    Require(match == null);
                    match = node;
                    opener = false;
                }
            }
            if (navigation) return match;
        }
        return match;
    }

    static void Follow(AutomationElement doc, string origin, AutomationElement node, Section section, bool opener)
    {
        bool expand = opener && edge;
        object pattern = node.GetCurrentPattern(expand ? ExpandCollapsePattern.Pattern : InvokePattern.Pattern);
        if (expand) Require(((ExpandCollapsePattern)pattern).Current.ExpandCollapseState == ExpandCollapseState.Collapsed);
        var passive = !edge ? DefaultAction(node) : null;
        PointAt(node, opener ? "Settings menu" : section.name);
        Require(Windows(true).Count == 0 && DocumentAddress(doc) == Address(origin) &&
            MenuControl(node, opener ? ControlType.Button : edge ? ControlType.RadioButton : ControlType.MenuItem,
                        opener ? (edge ? "Settings menu" : "Main menu") : section.name));
        Check();
        if (passive != null) passive.DoDefaultAction();
        else if (expand) ((ExpandCollapsePattern)pattern).Expand();
        else ((InvokePattern)pattern).Invoke();
    }

    static string OpenSection(string destination, string origin)
    {
        var section = Sections()[destination];
        stage = "section";
        var until = timer.ElapsedMilliseconds + 2600;
        bool expanded = false;
        do {
            Check();
            if (Windows(true).Count != 0) { Thread.Sleep(35); continue; }
            var doc = VisibleDocument();
            if (doc == null) { Thread.Sleep(30); continue; }
            if (origin == null || CurrentSettings(doc) != origin) return "changed";
            if (origin == destination) return AtPage(destination) ? "present" : "verify";
            bool opener;
            var item = PanelControl(doc, section, expanded, out opener);
            if (item != null && !opener) {
                Follow(doc, origin, item, section, false);
                stage = "verify";
                until = timer.ElapsedMilliseconds + 2800;
                do {
                    if (AtPage(destination)) return "opened";
                    Thread.Sleep(35);
                } while (timer.ElapsedMilliseconds < until);
                return "verify";
            }
            if (!expanded && opener && item != null) {
                Follow(doc, origin, item, section, true);
                expanded = true;
            }
            Thread.Sleep(40);
        } while (timer.ElapsedMilliseconds < until);
        return "section";
    }
}
