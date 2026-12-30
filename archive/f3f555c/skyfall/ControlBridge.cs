// Read-only control finder. A separate review can list eligible labels. Never request Value or Text.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

sealed partial class ControlBridge
{
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window, uint flags);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int GetMenuItemCount(IntPtr menu);
    [DllImport("user32.dll")] static extern IntPtr GetSubMenu(IntPtr menu, int position);
    [DllImport("user32.dll")] static extern uint GetMenuState(IntPtr menu, uint position, uint flags);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetMenuString(IntPtr menu, uint position, StringBuilder buffer, int size, uint flags);

    static readonly Dictionary<ControlType, string> Roles = new Dictionary<ControlType, string> {
        {ControlType.Button, "button"}, {ControlType.SplitButton, "button"},
        {ControlType.CheckBox, "checkbox"}, {ControlType.RadioButton, "radio"},
        {ControlType.MenuItem, "menu"}, {ControlType.Hyperlink, "link"},
        {ControlType.TabItem, "tab"}
    };
    static readonly ControlType[] Leaves = { ControlType.Edit, ControlType.ComboBox, ControlType.Text,
        ControlType.Spinner, ControlType.Slider, ControlType.Image };
    static readonly Regex Hotkey = new Regex(@"^(?:(?:Ctrl|Shift|Alt)\+){1,3}(?:[A-Z0-9]|F(?:[1-9]|1[0-2]))$");
    readonly Process app;
    readonly IntPtr window;
    readonly long birth;
    readonly bool aware;
    readonly CacheRequest cache = new CacheRequest { TreeScope = TreeScope.Element };
    int version;
    int visibleToken;
    HintDismissal activeHint;
    readonly List<Hit> route = new List<Hit>();
    Hit pending;
    List<Hit> choices;
    PositionGroup positions;
    Stopwatch choiceClock;
    string query, role;
    bool byKey;

    // Object identity avoids extra provider calls for AutomationElement equality.
    sealed class NodeIdentity : IEqualityComparer<AutomationElement>
    {
        public bool Equals(AutomationElement a, AutomationElement b) { return Object.ReferenceEquals(a, b); }
        public int GetHashCode(AutomationElement node)
        {
            return System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(node);
        }
    }

    sealed class Container
    {
        public string browser;
        public string browserHint;
        public ControlType type;
        public string name;
        public int[] id;
        public string tab;
        public int[] tabId;
        public int[] panelId;
    }

    sealed class Hit
    {
        public AutomationElement element;
        public int[] id;
        public string kind, key, name, queryRole;
        public string menuRequest, menuResult;
        public string[] branch;
        public List<int[]> lineage;
        public Rectangle rect;
        public bool hidden, inferred, bar;
        public int grade;
        public PositionGroup group;
        public Container scope;
        public Func<bool> panelUnchanged;
    }

    sealed class PositionGroup
    {
        public string role, target, anchorRole, anchor, alternate;
        public Regex phrase;
        public bool partial, repeated, description;
        public int selected;
        public List<Hit> items = new List<Hit>();

        public int Grade(string kind, string text)
        {
            if (text.Length == 0 || Sensitive.IsMatch(text)) return 0;
            if ((anchorRole == "any" || kind == anchorRole) && text == anchor) return 4;
            if (role != "any" && kind != role) return 0;
            if (text == target) return 2;
            if (description) return (kind == "button" || kind == "menu") && text == alternate ? 1 : 0;
            if (partial) return text == alternate || (role != "any" && ShortMatch(target, text)) ? 1 : 0;
            return phrase != null && phrase.IsMatch(text) ? 1 : 0;
        }
    }

    static readonly Regex Sensitive = new Regex(
        @"\b(?:PASS(?:WORD|CODE|PHRASE)S?|PIN|2FA|MFA|OTP|CODES?|CREDENTIALS?|TOKENS?|SECRETS?|LOGIN|LOG IN|SIGN IN|SECURITY KEY|API KEY|CREDIT CARD|CARD NUMBER)\b");

    static readonly Regex Words = new Regex(@"^[A-Z]+(?: [A-Z]+){0,5}$");
    static readonly Regex Excluded = new Regex(
        @"\b(?:AND|OR|THEN|IF|NOT|NEVER|IGNORE|COMMAND|INSTRUCTIONS?|CLICK|ACTIVATE|PRESS|TYPE|" +
        @"PRIVATE|KEY|AUTH|CLIPBOARD|ACCOUNT|PAYMENT|BUY|PAY|ORDER|CHECKOUT|PURCHASE|SUBSCRIBE|" +
        @"DELETE|REMOVE|ERASE|EMPTY|TRASH|DISCARD|DESTROY|WIPE|SEND|REPLY|FORWARD|SHARE|PUBLISH|POST|" +
        @"SUBMIT|INVITE|UPLOAD|INSTALL|RUN|LAUNCH|EXECUTE|TERMINAL|SUDO|ADMIN|GRANT|ALLOW|CONFIRM|" +
        @"DISABLE|ENABLE|RESET|OVERWRITE|REPLACE|LOG OUT|SIGN OUT)\b");

    // Mirror grounding.ShortLabel on the native side. Do not expose any control names over the pipe.
    static bool ShortMatch(string target, string title)
    {
        if (title.Length > 48 || !Words.IsMatch(title) || Excluded.IsMatch(title) || Sensitive.IsMatch(title))
            return false;
        if (target.Length == 2)
        {
            var pair = title.Split(' ');
            return pair.Length == 2 && pair[0].Length >= 3 && pair[1].Length >= 3 &&
                   pair[0][0] == target[0] && pair[1][0] == target[1];
        }
        if ((" " + title).Contains(" " + target)) return true;
        if (title.Contains(" ") && new string(title.Split(' ').Select(w => w[0]).ToArray()) == target)
            return true;
        var source = target.Split(' ');
        var words = title.Split(' ');
        if (source.Length != words.Length) return false;
        if (source.Length > 1 && source.Select((p, i) => p.Length >= 3 &&
            words[i].StartsWith(p, StringComparison.Ordinal)).All(value => value)) return true;
        if (Math.Abs(target.Length - title.Length) > 1) return false;
        int changed = -1;
        bool anchored = false;
        for (int i = 0; i < words.Length; i++)
        {
            if (source[i] == words[i]) anchored |= words[i].Length >= 3;
            else if (changed != -1) return false;
            else changed = i;
        }
        if (changed == -1) return false;
        target = source[changed];
        title = words[changed];
        if (target.Length < (anchored ? 4 : 5)) return false;
        if (target.Length+1 == title.Length)
        {
            for (int j = 1; j+1 < title.Length; j++)
                if (title.Remove(j, 1) == target) return true;
            return false;
        }
        if (target.Length != title.Length) return false;
        for (int i = 0; i + 1 < title.Length; i++)
        {
            if (title[i] == target[i]) continue;
            return target == title.Substring(0, i) + title[i+1] + title[i] + title.Substring(i+2);
        }
        return false;
    }

    ControlBridge(int pid, IntPtr expected, bool aware, int[] watch = null, IntPtr root = default(IntPtr))
    {
        this.aware = aware;
        app = Process.GetProcessById(pid);
        birth = app.StartTime.Ticks;
        trackedPath = watch;
        trackedMenu = root;
        window = watch == null ? app.MainWindowHandle : expected;
        if (window == IntPtr.Zero || (expected != IntPtr.Zero && expected != window) ||
            app.SessionId != Process.GetCurrentProcess().SessionId) throw new InvalidOperationException();
        Owner();
        foreach (var prop in new[] { AutomationElement.ControlTypeProperty,
            AutomationElement.ProcessIdProperty, AutomationElement.IsEnabledProperty,
            AutomationElement.IsPasswordProperty, AutomationElement.IsValuePatternAvailableProperty,
            AutomationElement.IsTextPatternAvailableProperty, AutomationElement.IsOffscreenProperty,
            AutomationElement.BoundingRectangleProperty, AutomationElement.RuntimeIdProperty })
            cache.Add(prop);
    }

    // Set only on the read-only watchdog's separate inspector. Never use
    // a popup as a new search root or a grant for an input operation.
    readonly IntPtr trackedMenu;
    readonly int[] trackedPath;

    bool TrackedPopup(IntPtr candidate)
    {
        if (trackedPath == null || candidate == IntPtr.Zero || trackedMenu == IntPtr.Zero ||
            GetMenu(window) != trackedMenu) return false;
        uint pid, ownerPid;
        var thread = GetWindowThreadProcessId(candidate, out pid);
        if (thread == 0 || pid != app.Id || thread != GetWindowThreadProcessId(window, out ownerPid) ||
            ownerPid != pid) return false;
        var info = new MenuInfo { size = Marshal.SizeOf(typeof(MenuInfo)) };
        if (!GetMenuBarInfo(candidate, -4, 0, ref info) || info.menu == IntPtr.Zero) return false;
        var menu = trackedMenu;
        for (int i = 0; i < trackedPath.Length - 1; i++)
        {
            menu = GetSubMenu(menu, trackedPath[i]);
            if (menu == IntPtr.Zero) return false;
            if (menu == info.menu) return true;
        }
        return false;
    }

    void Owner()
    {
        uint pid;
        app.Refresh();
        if (app.HasExited || birth != app.StartTime.Ticks ||
            (window != app.MainWindowHandle && !TrackedPopup(app.MainWindowHandle)) ||
            GetWindowThreadProcessId(window, out pid) == 0 || pid != app.Id)
            throw new InvalidOperationException();
    }

    static string Normalize(string name)
    {
        if (String.IsNullOrWhiteSpace(name) || name.Length > 160 || name.Any(Char.IsControl)) return "";
        name = Regex.Replace(name.Normalize(NormalizationForm.FormC).Trim(), @"\s+", " ");
        return Regex.Replace(name, @"(?:\.\.\.|…)$", "").TrimEnd().ToUpperInvariant();
    }

    static bool Safe(AutomationElement node, bool cached, bool scopedLink = false)
    {
        foreach (var prop in new[] { AutomationElement.IsPasswordProperty,
            AutomationElement.IsValuePatternAvailableProperty, AutomationElement.IsTextPatternAvailableProperty })
        {
            object value = cached ? node.GetCachedPropertyValue(prop, true) : node.GetCurrentPropertyValue(prop, true);
            if (Object.Equals(value, false)) continue;
            // Chrome exposes href through ValuePattern. Check the read-only flag
            // only for a specifically requested hyperlink. Never request its value.
            if (scopedLink && prop == AutomationElement.IsValuePatternAvailableProperty &&
                Object.Equals(value, true) && node.Current.ControlType == ControlType.Hyperlink &&
                Object.Equals(node.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty, true), false) &&
                Object.Equals(node.GetCurrentPropertyValue(ValuePattern.IsReadOnlyProperty, true), true)) continue;
            if (value != AutomationElement.NotSupported) return false;
            // Only allow listed, non-editable roles can reach this check. Some providers
            // omit false flags. Double-check pattern availability before requesting a name.
            object ignored;
            if (prop != AutomationElement.IsPasswordProperty &&
                node.TryGetCurrentPattern(prop == AutomationElement.IsValuePatternAvailableProperty ?
                    ValuePattern.Pattern : TextPattern.Pattern, out ignored)) return false;
        }
        return true;
    }

    static Rectangle Bounds(System.Windows.Rect rect, int maxWidth = 1600)
    {
        if (rect.IsEmpty || !(rect.Width >= 8 && rect.Width <= maxWidth &&
            rect.Height >= 8 && rect.Height <= 480 && Math.Abs(rect.Left) < 100000 &&
            Math.Abs(rect.Top) < 100000)) return Rectangle.Empty;
        return new Rectangle((int)rect.Left, (int)rect.Top, (int)rect.Width, (int)rect.Height);
    }

    static string Shortcut(AutomationElement node)
    {
        string key = node.Current.AcceleratorKey ?? "";
        if (String.IsNullOrEmpty(key)) key = node.Current.AccessKey ?? "";
        return key.Length <= 24 && Hotkey.IsMatch(key) ? key : "-";
    }

    // No Name, Value, Text, HelpText, placeholder content or pattern reads from edits.
    static bool SearchBox(AutomationElement node)
    {
        if (node.Current.ControlType != ControlType.Edit ||
            !Object.Equals(node.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty, true), false))
            return false;
        switch (node.Current.AutomationId)
        {
            case "SearchBox": case "SearchField": case "SearchTextBox":
            case "search-box": case "search-field": case "search": return true;
            default: return false;
        }
    }

    // Only inspect fixed toolbar button names after verifying the native class.
    // The reload control changes to Stop and the history buttons share a class.
    static bool BrowserControl(Container scope, AutomationElement button)
    {
        string kind = button.Current.ClassName;
        return BrowserClass(scope, kind, button);
    }

    static bool BrowserClass(Container scope, string kind, AutomationElement button)
    {
        // Match the toolbar's non-editable container without querying the URL field.
        if (scope.name == "Address bar") return kind == "LocationBarView";
        if (scope.name == null) return kind == "BrowserAppMenuButton";
        return kind == (scope.name == "Reload" || scope.name == "Refresh" ? "ReloadButton" : "BackForwardButton")
            && button.Current.Name == scope.name;
    }

    string BrowserAnchors(Container[] scopes, AutomationElement root, Hit[] hits)
    {
        var scope = scopes[0];
        if (!String.Equals(app.ProcessName, scope.browser, StringComparison.OrdinalIgnoreCase))
            return "missing";
        string toolbar = scope.browser == "chrome" ? "ToolbarView" : "EdgeToolbarView";
        bool groups = scopes.Any(s => s.name == "Address bar");
        bool controls = scopes.Any(s => s.name != "Address bar");
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(root);
        var clock = Stopwatch.StartNew();
        int remaining = 400;
        int[] owner = null;
        using (cache.Activate())
        {
            while (queue.Count > 0)
            {
                var parent = queue.Dequeue();
                var children = parent.FindAll(TreeScope.Children, Automation.ControlViewCondition);
                remaining -= children.Count;
                if (remaining < 0 || clock.ElapsedMilliseconds > 1500) return "budget";
                foreach (AutomationElement node in children)
                {
                    var m = node.Cached;
                    if (m.ProcessId != app.Id || m.IsOffscreen || m.IsPassword || !m.IsEnabled) continue;
                    var type = m.ControlType;
                    if (type == ControlType.Pane || type == ControlType.Group ||
                        type == ControlType.Custom || type == ControlType.Window)
                    {
                        queue.Enqueue(node);
                        continue;
                    }
                    if (type != ControlType.ToolBar || node.Current.ClassName != toolbar ||
                        parent.Current.ClassName != "TopContainerView" || !Safe(node, true)) continue;
                    if (owner != null) return "ambiguous";
                    owner = node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty) as int[];
                    if (owner == null || owner.Length == 0 ||
                        (scope.id != null && !scope.id.SequenceEqual(owner))) return "stale";
                    var buttons = node.FindAll(TreeScope.Children, Automation.ControlViewCondition);
                    remaining -= buttons.Count;
                    if (remaining < 0) return "budget";
                    foreach (AutomationElement button in buttons)
                    {
                        var b = button.Cached;
                        if ((!groups || b.ControlType != ControlType.Group) && (!controls || b.ControlType != ControlType.Button))
                            continue;
                        if (b.ProcessId != app.Id || b.IsOffscreen || b.IsPassword || !b.IsEnabled || !Safe(button, true))
                            continue;
                        // Only the requested native toolbar classes are eligible. Never read the URL.
                        string kind = b.ControlType == ControlType.Group ? "address" : "button";
                        string native = button.Current.ClassName;
                        for (int i = 0; i < scopes.Length; i++)
                        {
                            bool address = scopes[i].name == "Address bar";
                            if (address != (kind == "address") || !BrowserClass(scopes[i], native, button)) continue;
                            if (hits[i] != null) return "ambiguous";
                            var id = button.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty) as int[];
                            if (id == null || id.Length == 0) return "stale";
                            hits[i] = new Hit { element = button, kind = kind, key = "-", id = id,
                                rect = Bounds(b.BoundingRectangle, address ? 4096 : 1600), scope = scopes[i] };
                        }
                    }
                }
            }
        }
        Owner();
        foreach (var target in scopes)
            if (target.id == null) target.id = owner;
        if (hits.Any(h => h == null)) return "missing";
        return "found";
    }

    // Cache only non-content metadata. Do not walk editable, password or foreign subtrees.
    string Search(out Hit match, List<Hit> collect = null, PositionGroup group = null,
                  PositionGroup fallback = null, Container scope = null, bool bar = false)
    {
        match = null;
        Owner();
        var clock = Stopwatch.StartNew();
        var root = AutomationElement.FromHandle(window);
        if (root.Current.ProcessId != app.Id || root.Current.IsPassword) return "stale";
        if (scope != null && scope.browser != null)
        {
            var hits = new Hit[1];
            string found = BrowserAnchors(new[] { scope }, root, hits);
            match = hits[0];
            return found;
        }
        var queue = new Queue<AutomationElement>();
        var inside = scope == null ? null : new Queue<bool>();
        if (inside != null) inside.Enqueue(false);
        var tabs = scope != null && scope.tab != null ? new Queue<bool>() : null;
        if (tabs != null) tabs.Enqueue(false);
        int[] tabId = null;
        var panes = tabs == null ? null : new List<AutomationElement>();
        // A linked pane is revisited with a narrower scope in the same search.
        // Reuse its children only for this pass. Each watchdog scan starts fresh.
        var childrenByNode = tabs == null ? null :
            new Dictionary<AutomationElement, AutomationElementCollection>(new NodeIdentity());
        AutomationElement selectedTab = null;
        int[] panelId = null;
        Func<bool> panelUnchanged = null;
        int[] containerId = null;
        bool unverifiedSibling = false;
        queue.Enqueue(root);
        int remaining = 1200;
        using (cache.Activate())
        {
            while (queue.Count > 0 || selectedTab != null)
            {
                if (clock.ElapsedMilliseconds > 3500) return "budget";
                if (queue.Count == 0)
                {
                    // ARIA tab panels can be siblings of the tab list. Follow only
                    // one explicit ControllerFor edge into a pane already observed
                    // in this window. Never join a panel to a tab by label alone.
                    if (containerId != null || panes.Count == 0) break;
                    var r = Bounds(selectedTab.Cached.BoundingRectangle);
                    if (!aware || r.IsEmpty || !Visible(r)) break;
                    panelId = TabRelation.Panel(app.Id, tabId, r.Left + r.Width/2, r.Top + r.Height/2,
                                                out panelUnchanged);
                    if (panelId == null) break;
                    if (scope.panelId != null && !scope.panelId.SequenceEqual(panelId)) return "stale";
                    var linked = panes.Where(p => {
                        var id = p.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty) as int[];
                        return id != null && id.SequenceEqual(panelId);
                    }).ToArray();
                    if (linked.Length != 1 || !Safe(linked[0], true)) break;
                    selectedTab = null;
                    queue.Enqueue(linked[0]);
                    inside.Enqueue(false);
                    tabs.Enqueue(true);
                }
                bool inScope = inside == null || inside.Dequeue();
                bool inTab = tabs == null || tabs.Dequeue();
                var parent = queue.Dequeue();
                AutomationElementCollection children;
                if (childrenByNode == null || !childrenByNode.TryGetValue(parent, out children))
                {
                    children = parent.FindAll(TreeScope.Children, Automation.ControlViewCondition);
                    remaining -= children.Count;
                    if (remaining < 0) return "budget";
                    if (childrenByNode != null) childrenByNode.Add(parent, children);
                }
                foreach (AutomationElement node in children)
                {
                    if (clock.ElapsedMilliseconds > 3500) return "budget";
                    var meta = node.Cached;
                    if (meta.ProcessId != app.Id || meta.IsPassword || !meta.IsEnabled) continue;
                    if (bar)
                    {
                        // An HMENU path begins on the window's menu bar. A matching
                        // label in a document, popup or submenu is not its anchor.
                        if (Object.ReferenceEquals(parent, root))
                        {
                            if (meta.ControlType == ControlType.MenuBar && Safe(node, true))
                                queue.Enqueue(node);
                            continue;
                        }
                        if (meta.ControlType != ControlType.MenuItem) continue;
                    }
                    if (role == "searchbox" && group == null && collect == null &&
                        meta.ControlType == ControlType.Edit && !meta.IsOffscreen && SearchBox(node))
                    {
                        if (match != null) return "ambiguous";
                        var identity = (int[])node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
                        if (identity == null || identity.Length == 0) return "stale";
                        match = new Hit { element = node, kind = "searchbox", key = "-", id = identity,
                                          rect = Bounds(meta.BoundingRectangle) };
                        continue;
                    }
                    if (Leaves.Contains(meta.ControlType)) continue;
                    bool descend = inScope;
                    bool tabDescend = inTab;
                    if (panes != null && !inTab && meta.ControlType == ControlType.Pane && !meta.IsOffscreen)
                        panes.Add(node);
                    if (tabs != null && meta.ControlType == ControlType.TabItem)
                    {
                        // A nested or different tab cannot inherit an outer group's authority.
                        if (meta.IsOffscreen || !Safe(node, true) || Normalize(node.Current.Name) != scope.tab)
                            continue;
                        object selected;
                        if (!node.TryGetCurrentPattern(SelectionItemPattern.Pattern, out selected) ||
                            !((SelectionItemPattern)selected).Current.IsSelected) continue;
                        if (tabId != null) return "ambiguous";
                        tabId = (int[])node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
                        if (tabId == null || tabId.Length == 0 ||
                            (scope.tabId != null && !scope.tabId.SequenceEqual(tabId))) return "stale";
                        selectedTab = node;
                        tabDescend = true;
                        descend = false;
                    }
                    if (scope != null && inTab && meta.ControlType == scope.type)
                    {
                        if (tabs != null) descend = false;
                        if (meta.IsOffscreen || !Safe(node, true)) continue;
                        if (Normalize(node.Current.Name) == scope.name)
                        {
                            if (containerId != null) return "ambiguous";
                            containerId = (int[])node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
                            if (containerId == null || containerId.Length == 0 ||
                                (scope.id != null && !scope.id.SequenceEqual(containerId))) return "stale";
                            if (scope.type == ControlType.TabItem)
                            {
                                object selection;
                                if (!node.TryGetCurrentPattern(SelectionItemPattern.Pattern, out selection) ||
                                    !((SelectionItemPattern)selection).Current.IsSelected) continue;
                            }
                            descend = true;
                        }
                    }
                    string kind;
                    if (!Roles.TryGetValue(meta.ControlType, out kind))
                    {
                        queue.Enqueue(node);
                        if (inside != null) inside.Enqueue(descend);
                        if (tabs != null) tabs.Enqueue(tabDescend);
                        continue;
                    }
                    // Typed lookups never consider controls in other groups or roles.
                    // Tab and menu nodes can contain matches, so still check and traverse those.
                    if (scope != null && kind != "tab" && kind != "menu" &&
                        (!inScope || (role != "any" && kind != role))) continue;
                    if (!Safe(node, true, scope != null && role == "link" && kind == "link"))
                    {
                        // Never read a value-bearing sibling's name to resolve an untyped query.
                        if (scope != null && inScope && role == "any" && !meta.IsOffscreen &&
                            kind != "tab" && kind != "menu") unverifiedSibling = true;
                        continue;
                    }
                    if (!bar && (kind == "tab" || kind == "menu"))
                    {
                        queue.Enqueue(node);
                        if (inside != null) inside.Enqueue(descend);
                        if (tabs != null) tabs.Enqueue(tabDescend);
                        if (scope != null) continue;
                    }
                    if (!inScope) continue;
                    if (group != null)
                    {
                        if (meta.IsOffscreen || (group.role != "any" && group.role != kind &&
                            (group.anchor == "" || (group.anchorRole != "any" && group.anchorRole != kind)))) continue;
                        var title = Normalize(node.Current.Name);
                        int grade = group.Grade(kind, title);
                        if (grade == 0) continue;
                        if (group.partial && grade == 2) return "stale";
                        if (group.partial && collect.Count != 0) return "ambiguous";
                        if (collect.Count >= 32) return "ambiguous";
                        var bounds = Bounds(meta.BoundingRectangle);
                        if (!aware || bounds.IsEmpty || !Screen.FromRectangle(bounds).Bounds.Contains(bounds) ||
                            !Visible(bounds)) return "hidden";
                        var identity = (int[])node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
                        if (identity == null || identity.Length == 0) return "stale";
                        var item = new Hit { element = node, kind = kind, name = title, grade = grade, rect = bounds,
                                             id = identity, key = Shortcut(node) };
                        if (!Exposed(item)) return "hidden";
                        collect.Add(item);
                        continue;
                    }
                    if (role != "any" && kind != role) continue;
                    if (collect != null)
                    {
                        if (collect.Count >= 24 || kind == "tab" || kind == "link") continue;
                        var box = Bounds(meta.BoundingRectangle);
                        if (box.IsEmpty) continue;
#if OFFSCREEN_FIXTURE
                        if (SystemInformation.VirtualScreen.IntersectsWith(box)) continue;
#else
                        if (meta.IsOffscreen || !SystemInformation.VirtualScreen.Contains(box)) continue;
#endif
                        var name = node.Current.Name;
                        if (String.IsNullOrWhiteSpace(name) || name.Length > 48 || Normalize(name).Length == 0) continue;
                        var runtime = (int[])node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
                        if (runtime == null || runtime.Length == 0) continue;
                        collect.Add(new Hit { kind = kind, name = name, id = runtime, rect = box,
                                              key = Shortcut(node), hidden = meta.IsOffscreen });
                        continue;
                    }
                    var label = byKey ? null : Normalize(node.Current.Name);
                    bool exact = byKey ? Shortcut(node) == query : label == query;
                    if (!exact)
                    {
                        if (fallback == null || fallback.repeated || match != null) continue;
#if OFFSCREEN_FIXTURE
                        var synthetic = Bounds(meta.BoundingRectangle);
                        if (synthetic.IsEmpty || SystemInformation.VirtualScreen.IntersectsWith(synthetic)) continue;
#else
                        if (meta.IsOffscreen && !fallback.description) continue;
#endif
                        if (fallback.Grade(kind, label) != 1) continue;
                        if (fallback.items.Count != 0)
                        {
                            fallback.repeated = true;
                            continue;
                        }
                    }
                    else if (match != null) return "ambiguous";
                    var id = (int[])node.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty);
                    if (id == null || id.Length == 0) return "stale";
                    var candidate = new Hit { element = node, kind = kind, id = id, key = Shortcut(node), bar = bar,
                                              rect = Bounds(meta.BoundingRectangle), hidden = meta.IsOffscreen };
                    if (exact) match = candidate;
                    else
                    {
                        candidate.name = label;
                        candidate.grade = 1;
                        fallback.items.Add(candidate);
                    }
                }
            }
        }
        Owner();
        if (scope != null && match != null)
        {
            if (unverifiedSibling) return "ambiguous";
            if (containerId == null) return "stale";
            if (tabs != null && tabId == null) return "stale";
            if (scope.tabId != null && (scope.panelId == null) != (panelId == null)) return "stale";
            if (scope.panelId == null) scope.panelId = panelId;
            if (scope.tabId == null) scope.tabId = tabId;
            if (scope.id == null) scope.id = containerId;
            match.scope = scope;
            match.panelUnchanged = panelUnchanged;
        }
        if (group != null) return collect.Count > 0 ? "ready" : "missing";
        return match == null ? "missing" : "found";
    }

    string Short(string alternate, bool description)
    {
        if (description)
        {
            if ((role != "any" && role != "button" && role != "menu") || query.Length > 80 ||
                !Regex.IsMatch(query, @"^[A-Z]+(?: [A-Z]+){1,12}$") || Sensitive.IsMatch(query) ||
                Excluded.IsMatch(Regex.Replace(query, @"^COMMAND (FOR|TO) ", "")) ||
                !new[] { "ZOOM IN", "ZOOM OUT", "UNDO", "REDO", "PRINT", "SAVE", "SETTINGS", "HELP", "SEARCH",
                         "AUDIO SETTINGS", "VIDEO SETTINGS", "MIDI SETTINGS", "PLAYBACK SETTINGS",
                         "RECORDING SETTINGS", "REVERSE AUDIO", "FREEZE TRACK", "EXPORT PREVIEW", "RENDER PREVIEW" }
                    .Contains(alternate)) return "stale";
        }
        else if (query.Length == 2)
        {
            if (role != "button" || alternate != null || !Regex.IsMatch(query, @"^[A-Z]{2}$") ||
                new[] { "OK", "NO", "GO", "ON", "UP", "DO", "IF", "OR" }.Contains(query)) return "stale";
        }
        else if ((role == "any" && alternate == null) || query.Length < 3 || query.Length > 40 || !Words.IsMatch(query) ||
            Excluded.IsMatch(query) || Sensitive.IsMatch(query) || query.Split(' ').Last().Length < 3)
            return "stale";
        if (alternate != null && (alternate.Length < 3 || alternate.Length > 48 || alternate == query ||
            !Words.IsMatch(alternate) || Excluded.IsMatch(alternate) || Sensitive.IsMatch(alternate))) return "stale";
        var group = new PositionGroup { role = role, target = query, anchor = "", partial = true,
                                        alternate = alternate, description = description };
        Hit exact;
        string state = Search(out exact, fallback: group);
        if (state == "found")
        {
            pending = exact;
            return "found " + exact.kind + " " + exact.key;
        }
        if (state != "missing") return state;
        if (group.repeated) return "ambiguous";
        if (group.items.Count == 0)
        {
            allowCrop = true;
            return "missing";
        }
#if OFFSCREEN_FIXTURE
        // Lab only. Report the match but never arm a partial hint in this build.
        return "hidden";
#else
        var box = group.items[0].rect;
        if (group.items[0].hidden || !aware || box.IsEmpty || !Screen.FromRectangle(box).Bounds.Contains(box) ||
            !Visible(box) || !Exposed(group.items[0])) return "hidden";
        pending = group.items[0];
        pending.group = group;
        query = pending.name;
        return role == "any" ? "possible " + pending.kind : "possible";
#endif
    }

    string Positions(string[] args)
    {
        pending = null;
        byKey = false;
        if (args.Length != 6 || args[2].Length > 512 || args[4].Length > 512 ||
            (args[5] != "0" && args[5] != "1") ||
            (args[1] != "any" && !Roles.ContainsValue(args[1])) ||
            (args[3] != "any" && !Roles.ContainsValue(args[3]))) return "invalid";
        var utf8 = new UTF8Encoding(false, true);
        var group = new PositionGroup {
            role = args[1], target = Normalize(utf8.GetString(Convert.FromBase64String(args[2]))),
            anchorRole = args[3],
            anchor = args[4] == "-" ? "" : Normalize(utf8.GetString(Convert.FromBase64String(args[4])))
        };
        if (group.target.Length == 0 || group.target.Length > 96 || group.anchor.Length > 96 ||
            group.target == group.anchor || (args[4] != "-" && group.anchor.Length == 0)) return "invalid";
        if (args[5] == "1") group.phrase = new Regex(@"(?<!\w)" + Regex.Escape(group.target) + @"(?!\w)");
        Hit ignored;
        var result = Search(out ignored, group.items, group);
        if (result != "ready") return result;
        positions = group;
        return "positions" + String.Concat(group.items.Select(h => " " + h.kind + ":" + h.grade + ":" +
            h.rect.X + ":" + h.rect.Y + ":" + h.rect.Width + ":" + h.rect.Height));
    }

    Hit Recheck(PositionGroup group)
    {
        Hit ignored;
        var current = new List<Hit>();
        if (Search(out ignored, current, group) != "ready" || current.Count != group.items.Count) return null;
        for (int i = 0; i < current.Count; i++)
        {
            var old = group.items[i];
            var live = current[i];
            if (!old.id.SequenceEqual(live.id) || old.rect != live.rect || old.kind != live.kind ||
                old.name != live.name || old.key != live.key || old.grade != live.grade) return null;
        }
        var hit = current[group.selected];
        hit.group = group;
        return hit;
    }

    bool Owned(int x, int y)
    {
        uint pid;
        var child = WindowFromPoint(new Point(x, y));
        return child != IntPtr.Zero && GetAncestor(child, 2) == window &&
            GetWindowThreadProcessId(child, out pid) != 0 && pid == app.Id;
    }

    bool Visible(Rectangle b)
    {
        return Owned(b.Left + 2, b.Top + 2) && Owned(b.Right - 3, b.Top + 2) &&
               Owned(b.Left + 2, b.Bottom - 3) && Owned(b.Right - 3, b.Bottom - 3) &&
               Owned(b.Left + b.Width / 2, b.Top + b.Height / 2);
    }

    bool Same(Hit hit, string label, bool viaShortcut)
    {
        var node = hit.element;
        if (hit.scope != null && hit.scope.browser != null)
        {
            bool address = hit.scope.name == "Address bar";
            return !viaShortcut && node.Current.ProcessId == app.Id && node.Current.IsEnabled &&
                !node.Current.IsOffscreen && node.Current.ControlType == (address ? ControlType.Group : ControlType.Button) &&
                Safe(node, false) && BrowserControl(hit.scope, node) &&
                hit.id.SequenceEqual(node.GetRuntimeId()) && hit.rect == Bounds(node.Current.BoundingRectangle, address ? 4096 : 1600);
        }
        if (hit.kind == "searchbox")
            return !viaShortcut && node.Current.ProcessId == app.Id && node.Current.IsEnabled &&
                !node.Current.IsOffscreen && SearchBox(node) && hit.id.SequenceEqual(node.GetRuntimeId()) &&
                hit.rect == Bounds(node.Current.BoundingRectangle);
        string kind;
        return node.Current.ProcessId == app.Id && node.Current.IsEnabled && !node.Current.IsOffscreen &&
            Roles.TryGetValue(node.Current.ControlType, out kind) && hit.kind == kind &&
            Safe(node, false, hit.scope != null && kind == "link") &&
            hit.id.SequenceEqual(node.GetRuntimeId()) && hit.rect == Bounds(node.Current.BoundingRectangle) &&
            (viaShortcut || Normalize(node.Current.Name) == label) && Shortcut(node) == hit.key;
    }

    // A second pane in the same window can obscure the original control.
    bool Exposed(Hit hit)
    {
        var b = hit.rect;
        var node = AutomationElement.FromPoint(new System.Windows.Point(b.Left + b.Width / 2, b.Top + b.Height / 2));
        for (int i = 0; node != null && i < 6; i++)
        {
            if (node.Current.ProcessId != app.Id || node.Current.IsPassword) return false;
            if (hit.id.SequenceEqual(node.GetRuntimeId())) return true;
            node = TreeWalker.ControlViewWalker.GetParent(node);
        }
        return false;
    }

    // Only fixed display strings can enter automatic captions. Never echo provider or model text.
    static readonly Dictionary<string, string> KnownControls = new[] {
        "Print", "Preview", "Save", "Save as", "Open", "New", "Close", "Cancel", "Apply", "Settings",
        "Preferences", "Help", "Home", "View", "File", "Edit", "Insert", "Format", "Tools", "Window",
        "Search", "Find", "Replace", "Undo", "Redo", "Copy", "Paste", "Zoom in", "Zoom out",
        "Show gridlines", "Grid", "Gridlines", "Snap to grid", "Show ruler", "Show hidden files",
        "Dark mode", "Full screen", "Play", "Pause", "Stop", "Mute", "Mixer", "Track volume",
        "Export", "Import", "Timeline", "Overview", "Files", "Layers", "Properties", "Extensions"
    }.ToDictionary(s => s.ToUpperInvariant(), s => s, StringComparer.Ordinal);

    static string ReadIndicator(Hit hit)
    {
        if (hit.kind == "checkbox")
        {
            object value = hit.element.GetCurrentPropertyValue(TogglePattern.ToggleStateProperty, true);
            if (value is ToggleState)
                switch ((ToggleState)value)
                {
                    case ToggleState.On: return "Checked";
                    case ToggleState.Off: return "Unchecked";
                    case ToggleState.Indeterminate: return "Mixed";
                }
        }
        if (hit.kind == "tab" || hit.kind == "radio")
        {
            object value = hit.element.GetCurrentPropertyValue(SelectionItemPattern.IsSelectedProperty, true);
            if (value is bool) return (bool)value ? "Selected" : "Not selected";
        }
        return null;
    }

    static string Describe(string kind, string exact, bool ai, bool partial, string state, string step)
    {
        if (kind == "searchbox") return step == null ? "Search box" : step + "\nSearch box";
        string name;
        string role = kind == "radio" ? "radio button" : kind;
        string title = Char.ToUpperInvariant(role[0]) + role.Substring(1);
        if (partial) title = "Possible " + role;
        else if (ai) title = "AI suggestion · " + role;
        else if (exact != null && KnownControls.TryGetValue(exact, out name)) title = name + " " + role;
        if (step != null) return step + "\n" + title + (state == null ? "" : " · " + state);
        return title + (state == null ? "" : "\n" + state);
    }

    partial void ObserveHint(string caption);

    static string Answer(string goal, string state)
    {
        if (state == "Mixed") return "Partly checked.";
        if (goal == "check" || goal == "uncheck")
        {
            if ((goal == "check") == (state == "Checked")) return "Already " + state.ToLowerInvariant() + ".";
            return goal == "check" ? "Check this box." : "Clear this box.";
        }
        bool yes = goal == "unselected" ? state == "Not selected" : goal == state.ToLowerInvariant();
        return (yes ? "Yes, it's " : "No, it's ") + state.ToLowerInvariant() + ".";
    }

    string Show(string tool, int token, string approvedCaption = null, string stopKey = null, string step = null,
                string goal = null)
    {
        var prior = pending;
        pending = null;
        if (prior == null) return "stale";
        Hit hit;
        if (prior.branch != null)
        {
            if (stopKey != null || prior.inferred || goal != null || approvedCaption != null ||
                VisibleBranch(prior.branch, out hit) != "found" || !Extends(prior, hit)) return "stale";
        }
        else if (prior.group != null) hit = Recheck(prior.group);
        else if (Search(out hit, scope: prior.scope, bar: prior.bar) != "found") return "stale";
        if (hit == null || !hit.id.SequenceEqual(prior.id) ||
            hit.rect != prior.rect || hit.kind != prior.kind || hit.key != prior.key ||
            hit.hidden != prior.hidden) return "stale";
        var box = hit.rect;
        if (!aware || hit.hidden || box.IsEmpty || !SystemInformation.VirtualScreen.Contains(box) ||
            !Visible(box)) return "hidden";
        var screen = Screen.FromRectangle(box).Bounds;
        var label = query;
        var requestedRole = role;
        bool viaShortcut = byKey;
        bool recheckSearch = prior.branch != null || prior.bar || prior.inferred || hit.kind == "searchbox" || goal != null || prior.scope != null;
        if (!screen.Contains(box) || !Same(hit, label, viaShortcut) ||
            ((stopKey != null || recheckSearch) && !Exposed(hit))) return "stale";
        bool uncertain = hit.group != null && hit.group.partial;
        var state = approvedCaption == null && !uncertain && !prior.inferred ? ReadIndicator(hit) : null;
        var caption = approvedCaption ?? Describe(hit.kind, viaShortcut || hit.group != null ? null : label,
                                                  prior.inferred, uncertain, state, step);
        if (goal != null)
        {
            if (state == null) return "preview";
            caption = Describe(hit.kind, label, false, false, null, null) + "\n" + Answer(goal, state);
        }
        else if (!uncertain && hit.key != "-") caption += (caption.Contains("\n") ? "   ·   " : "\nShortcut   ") + hit.key;
        string[] menuLabels = null;
        string menuKey = "-";
        var initialIndices = new List<int>();
        var menuRoot = prior.menuResult == null ? IntPtr.Zero : GetMenu(window);
        if (prior.menuResult != null)
        {
            if (MenuPath(prior.menuRequest, initialIndices) != prior.menuResult || menuRoot != GetMenu(window))
                return "stale";
            var parts = prior.menuResult.Split(' ');
            var labels = parts.Skip(2).Select(s => Encoding.UTF8.GetString(Convert.FromBase64String(s))).ToArray();
            if (prior.bar && labels.Length > 1 && stopKey == null) menuLabels = labels;
            menuKey = parts[1];
            caption = (menuLabels == null ? "Menu" : "1 / " + labels.Length) + "   ·   " + labels[0];
            string hint = String.Join("  ›  ", labels.Skip(1));
            if (parts[1] != "-") hint += (hint.Length > 0 ? "     " : "Shortcut   ") + parts[1];
            if (hint.Length > 0) caption += "\n" + hint;
        }
        if (prior.branch != null) caption = BranchCaption(hit);
        var ink = Ink.ForControl(tool, box, screen, caption);
        var branchInk = ink;
        PopupHint popup = null;
        Func<Ink> follow = null;
        if (prior.branch != null) follow = () => Volatile.Read(ref branchInk);
        if (menuLabels != null)
            follow = () => {
                var live = Volatile.Read(ref popup);
                return live == null ? ink : live.Visible(window) ? live.ink : null;
            };
        int lifetime = follow == null ? 3600 : 8500;
        ObserveHint(caption);
        var dismissal = activeHint = new HintDismissal();
        // A separate MTA watches the provider. The overlay expires even if the provider hangs.
        var clock = Stopwatch.StartNew();
        long validUntil = 450;
        Func<bool> current = () => Volatile.Read(ref version) == token &&
            clock.ElapsedMilliseconds < Interlocked.Read(ref validUntil);
        var watchdog = new Thread(new ThreadStart(delegate {
            ControlBridge inspector = null;
            Hit lastBranch = hit;
            try
            {
                if (hit.group != null || recheckSearch || prior.menuResult != null)
                    inspector = new ControlBridge(app.Id, window, aware,
                        menuLabels == null ? null : initialIndices.ToArray(), menuRoot)
                        { role = requestedRole, query = label };
                var indices = menuLabels == null ? null : new List<int>();
                while (current() && clock.ElapsedMilliseconds < lifetime)
                {
                    if (hit.panelUnchanged == null) Thread.Sleep(follow == null ? 125 : 70);
                    else
                    {
                        // Check the selected tab between full scans. Only the full
                        // window and element checks below may renew the deadline.
                        long nextScan = clock.ElapsedMilliseconds + 125;
                        while (current())
                        {
                            long remaining = nextScan - clock.ElapsedMilliseconds;
                            if (remaining <= 0) break;
                            Thread.Sleep((int)Math.Min(42, remaining));
                            if (!current()) return;
                            if (clock.ElapsedMilliseconds < nextScan && !hit.panelUnchanged()) return;
                        }
                    }
                    Hit live;
                    if (!current()) break;
                    if (prior.branch != null)
                    {
                        if (inspector.VisibleBranch(prior.branch, out live) != "found" ||
                            !Extends(lastBranch, live) || !screen.Contains(live.rect) ||
                            !inspector.Same(live, live.name, false) || !inspector.Exposed(live) ||
                            !inspector.Visible(live.rect)) break;
                        if (live.lineage.Count > lastBranch.lineage.Count)
                            Volatile.Write(ref branchInk, Ink.ForControl(tool, live.rect, screen, BranchCaption(live)));
                        lastBranch = live;
                    }
                    else
                    {
                        if (prior.menuResult != null && inspector.MenuPath(prior.menuRequest, indices) != prior.menuResult)
                            break;
                        PopupHint next = null;
                        if (indices != null)
                        {
                            if (GetMenu(window) != menuRoot || !indices.SequenceEqual(initialIndices)) break;
                            var previous = Volatile.Read(ref popup);
                            next = inspector.PopupTarget(indices, menuLabels, menuKey, screen, tool, previous);
                            if (next == null && (previous != null || clock.ElapsedMilliseconds >= 3600)) break;
                        }
                        // When the native popup is exposed it is the new drawing target.
                        // Keep checking the original UIA identity as well as the menu path.
                        if (!Same(hit, label, viaShortcut)) break;
                        if (next == null && ((state != null && ReadIndicator(hit) != state) ||
                            (hit.group != null && inspector.Recheck(hit.group) == null) ||
                            (recheckSearch && (inspector.Search(out live, scope: prior.scope, bar: prior.bar) != "found" ||
                                               !hit.id.SequenceEqual(live.id))) ||
                            ((stopKey != null || recheckSearch) && !Exposed(hit)))) break;
                        if (!current() || (hit.panelUnchanged != null && !hit.panelUnchanged())) break;

                        if (next != null) Volatile.Write(ref popup, next);
                    }
                    long expiry = Interlocked.Read(ref validUntil);
                    long checkedAt = clock.ElapsedMilliseconds;
                    if (checkedAt >= expiry ||
                        Interlocked.CompareExchange(ref validUntil, checkedAt + 450, expiry) != expiry) break;
                }
            }
            catch (Exception) { }
            finally
            {
                Interlocked.Exchange(ref validUntil, 0);
                dismissal.Cancel();
                if (inspector != null) inspector.app.Dispose();
            }
        })) { IsBackground = true };
        var draw = new Thread(new ThreadStart(delegate {
            try
            {
                using (var stop = stopKey == null ? null :
                    EventWaitHandle.OpenExisting(@"Local\SkyFall-" + stopKey, EventWaitHandleRights.Synchronize))
                using (var layer = InkLayer.Present(ink, screen, 1.12f, lifetime,
                    () => current() && (stop == null || !stop.WaitOne(0)) &&
                        Visible(prior.branch == null ? box : Volatile.Read(ref branchInk).Target), stopKey != null, dismissal, follow))
                {
                    if (layer.IsDisposed) return;
                    Action finished = () => {
                        if (current()) Interlocked.Exchange(ref visibleToken, token);
                    };
                    if (layer.Finished) finished();
                    else layer.FinishedDrawing += finished;
                    layer.FormClosed += delegate { Application.ExitThread(); };
                    // Wake the drawing thread even while the Python caller is blocked.
                    // Keep the per-frame event check as a fallback during thread-pool delays.
                    var wake = stop == null ? null : ThreadPool.RegisterWaitForSingleObject(
                        stop, delegate { dismissal.Cancel(); }, null, Timeout.Infinite, true);
                    try { Application.Run(); }
                    finally { if (wake != null) wake.Unregister(null); }
                }
            }
            catch (Exception) { }
            finally
            {
                // The native stop event can close a layer before the caller sends clear.
                Interlocked.Exchange(ref validUntil, 0);
                Interlocked.CompareExchange(ref visibleToken, 0, token);
            }
        })) { IsBackground = true };
        draw.SetApartmentState(ApartmentState.STA);
        watchdog.SetApartmentState(ApartmentState.MTA);
        watchdog.Start();
        draw.Start();
        return goal == null ? "scheduled" : "scheduled " + state;
    }

    // Standard Win32 menus expose their closed hierarchy via HMENU. Never send
    // WM_COMMAND, synthesize input, or open a submenu just to discover its children.
    [StructLayout(LayoutKind.Sequential)]
    struct MenuRect
    {
        public int left, top, right, bottom;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct MenuInfo
    {
        public int size;
        public MenuRect rect;
        public IntPtr menu, child;
        public int flags;
    }
    [DllImport("user32.dll")] static extern bool GetMenuBarInfo(IntPtr popup, int obj, int item, ref MenuInfo info);
    [DllImport("user32.dll")] static extern bool GetMenuItemRect(IntPtr owner, IntPtr menu, int index, out MenuRect rect);

    [DllImport("user32.dll")] static extern bool LogicalToPhysicalPointForPerMonitorDPI(IntPtr window, ref Point point);
    static Rectangle PopupBox(IntPtr owner, MenuRect rect)
    {
        var a = new Point(rect.left, rect.top);
        var b = new Point(rect.right, rect.bottom);
        if (!LogicalToPhysicalPointForPerMonitorDPI(owner, ref a) ||
            !LogicalToPhysicalPointForPerMonitorDPI(owner, ref b)) return Rectangle.Empty;
        return Rectangle.FromLTRB(a.X, a.Y, b.X, b.Y);
    }

    sealed class PopupHint
    {
        public Ink ink;
        public IntPtr menu, popup;
        public int index, depth;

        public bool Visible(IntPtr owner)
        {
            MenuRect rect;
            uint pid, appId;
            var b = ink.Target;
            // Nested popup borders overlap a few pixels of the parent row.
            int inset = Math.Min(12, b.Width / 4);
            var thread = GetWindowThreadProcessId(owner, out appId);
            return thread != 0 && thread == GetWindowThreadProcessId(popup, out pid) && pid == appId &&
                GetMenuItemRect(IntPtr.Zero, menu, index, out rect) && PopupBox(owner, rect) == b &&
                WindowFromPoint(new Point(b.Left + b.Width / 2, b.Top + b.Height / 2)) == popup &&
                WindowFromPoint(new Point(b.Left + inset, b.Top + 2)) == popup &&
                WindowFromPoint(new Point(b.Right - inset, b.Top + 2)) == popup &&
                WindowFromPoint(new Point(b.Left + inset, b.Bottom - 3)) == popup &&
                WindowFromPoint(new Point(b.Right - inset, b.Bottom - 3)) == popup;
        }
    }

    PopupHint PopupTarget(List<int> indices, string[] labels, string key, Rectangle screen, string tool, PopupHint previous)
    {
        // Only follow the exact branch just verified twice. A popup elsewhere in
        // the same process (including a context menu) is not evidence of this path.
        if (indices.Count != labels.Length) return null;
        var menu = GetMenu(window);
        PopupHint last = null;
        for (int i = 1; i < indices.Count; i++)
        {
            menu = GetSubMenu(menu, indices[i-1]);
            MenuRect rect;
            if (menu == IntPtr.Zero || !GetMenuItemRect(IntPtr.Zero, menu, indices[i], out rect)) break;
            var box = PopupBox(window, rect);
            if (box.Width < 8 || box.Height < 8 || !screen.Contains(box)) return null;
            var popup = WindowFromPoint(new Point(box.Left + box.Width / 2, box.Top + box.Height / 2));
            var info = new MenuInfo { size = Marshal.SizeOf(typeof(MenuInfo)) };
            uint pid;
            if (popup == IntPtr.Zero || GetWindowThreadProcessId(popup, out pid) == 0 || pid != app.Id ||
                !GetMenuBarInfo(popup, -4, 0, ref info) || info.menu != menu) return null;
            if (previous != null && previous.depth == i && previous.menu == menu && previous.popup == popup &&
                previous.index == indices[i] && previous.ink.Target == box) last = previous;
            else
            {
                string caption = (i+1) + " / " + labels.Length + "   ·   " + labels[i];
                if (i+1 < labels.Length) caption += "\n" + String.Join("  ›  ", labels.Skip(i+1));
                else if (key != "-") caption += "\nShortcut   " + key;
                last = new PopupHint { ink = Ink.ForControl(tool, box, screen, caption),
                    menu = menu, popup = popup, index = indices[i], depth = i };
            }
            if (!last.Visible(window)) return null;
        }
        return last;
    }

    static readonly Regex MenuLabel = new Regex(@"^[\p{L}\p{M}0-9][\p{L}\p{M}0-9 '+-]{0,39}$");
    static readonly Regex PrivateMenu = new Regex(@"\d{4}|\b(?:RECENT|HISTORY|CLIPBOARD|ACCOUNT|PRIVATE|IGNORE|INSTRUCTIONS?)\b");

    string ReadMenuPath(IntPtr root, string wanted, string[] prefix, List<int> indices = null)
    {
        const uint ByPosition = 0x400;
        var clock = Stopwatch.StartNew();
        var visited = new HashSet<IntPtr>();
        var ancestors = indices == null ? null : new Dictionary<IntPtr, Tuple<IntPtr, int>>();
        var todo = new Queue<Tuple<IntPtr, string[]>>();
        todo.Enqueue(Tuple.Create(root, new string[0]));
        string found = null;
        int remaining = 512;
        var buffer = new StringBuilder(164);
        while (todo.Count != 0)
        {
            var entry = todo.Dequeue();
            var parent = entry.Item1;
            var path = entry.Item2;
            bool matchedBranch = false;
            int count = GetMenuItemCount(parent);
            if (!visited.Add(parent) || count < 0 || (remaining -= count) < 0 || path.Length >= 6)
                return "stale";
            for (int index = 0; index < count; index++)
            {
                if (clock.ElapsedMilliseconds > 250) return "stale";
                uint flags = GetMenuState(parent, (uint)index, ByPosition);
                if (flags == UInt32.MaxValue) return "stale";
                // Disabled, grayed, bitmap and owner-drawn items have no reliable route.
                // For popups the high byte is a child count, not an item style.
                if ((flags & 7) != 0 || ((flags & 0x10) == 0 && (flags & 0x900) != 0)) continue;
                buffer.Clear();
                int length = GetMenuString(parent, (uint)index, buffer, buffer.Capacity, ByPosition);
                if (length <= 0 || length >= buffer.Capacity - 1) continue;
                var parts = buffer.ToString().Split('\t');
                if (parts.Length > 2 || parts[0].Contains("&&")) continue;
                var label = parts[0].Replace("&", "").Trim();
                if (label.EndsWith("...")) label = label.Substring(0, label.Length - 3).TrimEnd();
                else label = label.TrimEnd('…').TrimEnd();
                string name = Normalize(label);
                if (!MenuLabel.IsMatch(label) || Sensitive.IsMatch(name) || PrivateMenu.IsMatch(name)) continue;
                bool scoped = path.Length < prefix.Length;
                if (scoped && prefix[path.Length] != name) continue;
                var next = path.Concat(new[] { Convert.ToBase64String(Encoding.UTF8.GetBytes(label)) }).ToArray();
                var child = GetSubMenu(parent, index);
                if (scoped)
                {
                    if (child == IntPtr.Zero) continue;
                    if (matchedBranch) return "ambiguous";
                    matchedBranch = true;
                }
                if (child != IntPtr.Zero)
                {
                    if (ancestors != null)
                    {
                        if (ancestors.ContainsKey(child) || child == root) return "stale";
                        ancestors.Add(child, Tuple.Create(parent, index));
                    }
                    todo.Enqueue(Tuple.Create(child, next));
                }
                if (scoped || name != wanted) continue;
                if (found != null) return "ambiguous";
                if (indices != null)
                {
                    indices.Clear();
                    indices.Add(index);
                    for (var p = parent; p != root; p = ancestors[p].Item1)
                        indices.Insert(0, ancestors[p].Item2);
                }
                string key = parts.Length == 2 && (Hotkey.IsMatch(parts[1]) ||
                    Regex.IsMatch(parts[1], @"\A(?:F(?:[1-9]|1[0-2])|[A-Z0-9]|Home|Ctrl\+<)\z")) ? parts[1] : "-";
                found = "path " + key + " " + String.Join(" ", next);
            }
        }
        return found ?? "missing";
    }

    static string BranchCaption(Hit hit)
    {
        int depth = hit.lineage.Count - 1; // the menu bar itself is not a step
        string caption = depth + " / " + hit.branch.Length + "   ·   " + hit.name;
        // The second line is the requested route, never a claim that hidden
        // descendants are visible. Drop each step as it is revalidated.
        if (depth < hit.branch.Length)
            caption += "\nGuide   " + String.Join(" → ", hit.branch.Skip(depth));
        return caption;
    }

    static bool Extends(Hit previous, Hit next)
    {
        if (next.lineage.Count < previous.lineage.Count) return false;
        for (int i = 0; i < previous.lineage.Count; i++)
            if (!previous.lineage[i].SequenceEqual(next.lineage[i])) return false;
        return previous.lineage.Count != next.lineage.Count || previous.rect == next.rect;
    }

    // Electron exposes VS Code's outer workbench as a Document. Cross only
    // its fixed shell chain, without asking for document names, values or text.
    AutomationElement CodeMenu(AutomationElement shell, System.Windows.Rect frame, ref int remaining)
    {
        var area = shell.Cached.BoundingRectangle;
        if (area.IsEmpty || frame.IsEmpty || area.Width < frame.Width * .85 ||
            area.Height < frame.Height * .8 || Math.Abs(area.Top - frame.Top) > 80) return null;
        var parent = shell;
        foreach (var type in new[] { ControlType.Group, ControlType.Pane, ControlType.MenuBar })
        {
            var filter = new AndCondition(Automation.ControlViewCondition,
                new PropertyCondition(AutomationElement.ControlTypeProperty, type));
            var nodes = parent.FindAll(TreeScope.Children, filter);
            remaining -= nodes.Count;
            if (remaining < 0) return null;
            AutomationElement found = null;
            foreach (AutomationElement node in nodes)
            {
                var meta = node.Cached;
                if (meta.ProcessId != app.Id || meta.IsPassword || !meta.IsEnabled ||
                    meta.IsOffscreen || !Safe(node, true)) continue;
                if (type != ControlType.Group)
                {
                    var classes = (node.Current.ClassName ?? "").Split(' ');
                    if (type == ControlType.Pane && (!classes.Contains("monaco-workbench") ||
                                                     !classes.Contains("windows"))) continue;
                    if (type == ControlType.MenuBar && (!classes.Contains("menubar") ||
                        Math.Abs(meta.BoundingRectangle.Top - area.Top) > 10 ||
                        meta.BoundingRectangle.Height > 96)) continue;
                }
                if (found != null) return null;
                found = node;
            }
            if (found == null) return null;
            parent = found;
        }
        return parent;
    }

    // No native menu handle. Follow only a visible, connected menu hierarchy.
    // Never search popup windows, editor content or unrelated sibling menus.
    string VisibleBranch(string[] labels, out Hit hit)
    {
        hit = null;
        Owner();
        if (GetMenu(window) != IntPtr.Zero) return "stale";
        var root = AutomationElement.FromHandle(window);
        if (root.Current.ProcessId != app.Id || root.Current.IsPassword) return "stale";
        var clock = Stopwatch.StartNew();
        int remaining = 400;
        bool code = (String.Equals(app.ProcessName, "Code", StringComparison.OrdinalIgnoreCase) ||
                     String.Equals(app.ProcessName, "Code - Insiders", StringComparison.OrdinalIgnoreCase))
                    && root.Current.ClassName == "Chrome_WidgetWin_1";
        var frame = code ? root.Current.BoundingRectangle : System.Windows.Rect.Empty;
        var parents = new Queue<AutomationElement>();
        parents.Enqueue(root);
        var ids = new List<int[]>();
        using (cache.Activate())
        {
            for (int i = -1; i < labels.Length; i++)
            {
                AutomationElement match = null;
                while (parents.Count != 0)
                {
                    var parent = parents.Dequeue();
                    var children = parent.FindAll(TreeScope.Children, Automation.ControlViewCondition);
                    remaining -= children.Count;
                    if (remaining < 0 || clock.ElapsedMilliseconds > 1000) return "budget";
                    foreach (AutomationElement node in children)
                    {
                        var meta = node.Cached;
                        if (meta.ProcessId != app.Id || meta.IsPassword || !meta.IsEnabled || meta.IsOffscreen) continue;
                        var type = meta.ControlType;
                        if (code && i < 0 && type == ControlType.Document)
                        {
                            var bar = CodeMenu(node, frame, ref remaining);
                            if (remaining < 0 || clock.ElapsedMilliseconds > 1000) return "budget";
                            if (bar == null) continue;
                            if (match != null) return "ambiguous";
                            match = bar;
                            continue;
                        }
                        if (i < 0 ? type == ControlType.Pane || type == ControlType.TitleBar :
                                    type == ControlType.Menu)
                        {
                            if (Safe(node, true)) parents.Enqueue(node);
                            continue;
                        }
                        // With the native title bar VS Code exposes top-level
                        // entries as direct Button children of the MenuBar.
                        bool codeButton = code && i == 0 && type == ControlType.Button &&
                            parent.Cached.ControlType == ControlType.MenuBar && parent.Current.ClassName == "MenuBar" &&
                            parent.Cached.BoundingRectangle.Height <= 96 &&
                            parent.Cached.BoundingRectangle.Contains(meta.BoundingRectangle);
                        if ((!codeButton && type != (i < 0 ? ControlType.MenuBar : ControlType.MenuItem)) ||
                            !Safe(node, true) || (i >= 0 && Normalize(node.Current.Name) != labels[i])) continue;
                        if (match != null) return "ambiguous";
                        match = node;
                    }
                }
                if (match == null) break;
                var id = match.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty) as int[];
                if (id == null || id.Length == 0 || ids.Any(old => old.SequenceEqual(id))) return "stale";
                ids.Add(id);
                if (i >= 0)
                {
                    var rect = Bounds(match.Cached.BoundingRectangle);
                    if (rect.IsEmpty) return "stale";
                    hit = new Hit { element = match, kind = Roles[match.Cached.ControlType], name = labels[i], id = id,
                                    rect = rect, key = Shortcut(match), branch = labels, lineage = ids };
                }
                parents.Enqueue(match);
            }
        }
        Owner();
        return hit == null ? "missing" : "found";
    }

    string MenuPath(string encoded, List<int> indices = null)
    {
        Owner();
        var root = GetMenu(window);
        var labels = new UTF8Encoding(false, true).GetString(Convert.FromBase64String(encoded))
            .Split('\n').Select(Normalize).ToArray();
        if (labels.Length > 6 || labels.Any(s => !MenuLabel.IsMatch(s) || Sensitive.IsMatch(s) || PrivateMenu.IsMatch(s)))
            return "missing";
        var prefix = labels.Skip(1).ToArray();
        if (root == IntPtr.Zero)
        {
            if (prefix.Length == 0 || indices != null) return "unsupported";
            pending = null;
            Hit visible;
            string state = VisibleBranch(prefix.Concat(labels.Take(1)).ToArray(), out visible);
            if (state != "found") return state;
            pending = visible;
            role = "menu";
            query = visible.name;
            byKey = false;
            return "visible " + (visible.lineage.Count - 1);
        }
        var first = ReadMenuPath(root, labels[0], prefix);
        if (first.StartsWith("path ") && ReadMenuPath(root, labels[0], prefix, indices) != first) return "stale";
        Owner();
        return GetMenu(window) == root ? first : "stale";
    }

    static Container BrowserTarget(string browser, string command)
    {
        string button = command == "address" ? "Address bar" :
                        command == "reload" ? (browser == "chrome" ? "Reload" : "Refresh") :
                        command == "back" ? "Back" : command == "forward" ? "Forward" : null;
        string hint = command == "address" ? "Address bar   ·   Alt+D" :
                      command == "reload" ? button + "   ·   Ctrl+R" :
                      command == "back" ? "Back   ·   Alt+Left" :
                      command == "forward" ? "Forward   ·   Alt+Right" :
                      command == "downloads" ? "Downloads   ·   Ctrl+J" :
                      command == "history" ? "History   ·   Ctrl+H" :
                      command == "tasks" ? (browser == "chrome" ? "More tools → Task manager   ·   Shift+Esc"
                                                               : "More tools → Browser task manager") :
                      command == "extensions" ? "Extensions → Manage extensions" :
                      command == "settings" ? "Settings" :
                      command == "printpage" ? "Print   ·   Ctrl+P" :
                      command == "findpage" ? (browser == "chrome" ? "Find and edit → Find   ·   Ctrl+F"
                                                                  : "Find on page   ·   Ctrl+F") :
                      browser == "msedge" && command == "favorites" ? "Favorites   ·   Ctrl+Shift+O" :
                      browser == "chrome" && command == "bookmarks" ? "Bookmark manager   ·   Ctrl+Shift+O" :
                      browser == "chrome" && command == "bar" ? "Bookmarks bar   ·   Ctrl+Shift+B" : null;
        return hint == null ? null : new Container { browser = browser, name = button, browserHint = hint };
    }

    string PinState(Hit saved, string query)
    {
        if (!aware || saved.rect.IsEmpty || saved.hidden || !Visible(saved.rect) ||
            !Screen.FromRectangle(saved.rect).Bounds.Contains(saved.rect) || !Exposed(saved)) return "hidden";
        if (!Same(saved, query, false)) return "stale";
        return "ready";
    }

    string BrowserRoute(string[] args)
    {
        route.Clear();
        if (args.Length < 4 || args.Length > 8 || (args[1] != "chrome" && args[1] != "msedge")) return "invalid";
        var targets = args.Skip(2).Select(key => BrowserTarget(args[1], key)).ToArray();
        if (targets.Any(t => t == null)) return "invalid";
        Owner();
        var root = AutomationElement.FromHandle(window);
        if (root.Current.ProcessId != app.Id || root.Current.IsPassword) return "stale 1";
        var hits = new Hit[targets.Length];
        string result = BrowserAnchors(targets, root, hits);
        if (result == "missing") return "missing " + (Array.IndexOf(hits, null) + 1);
        if (result != "found") return result + " 1";
        for (int i = 0; i < hits.Length; i++)
        {
            var hit = hits[i];
            hit.name = "BROWSER MENU";
            hit.queryRole = "button";
            if (hit.scope.name == null) hit.scope.browserHint = "Menu   ·   " + hit.scope.browserHint;
            string state = PinState(hit, hit.name);
            if (state != "ready") return state + " " + (i + 1);
        }
        Owner();
        route.AddRange(hits);
        return "ready";
    }

    string Respond(string command)
    {
        if (command == "validate") { Owner(); return "window " + window.ToInt64(); }
        if (command == "showing") return Volatile.Read(ref visibleToken) == version && version != 0 ?
            "visible" : "hidden";
        int token = Interlocked.Increment(ref version);
        if (activeHint != null) activeHint.Cancel();
        activeHint = null;
        var args = command.Split(' ');
        bool missed = allowCrop;
        allowCrop = false;
        var reviewed = choices;
        choices = null;
        var options = positions;
        positions = null;
        int slot, count;
        if (args[0] == "positions") return Positions(args);
        if (args.Length == 2 && args[0] == "bind")
        {
            pending = null;
            if (options == null || !Int32.TryParse(args[1], out slot) || slot < 0 ||
                slot >= options.items.Count) return "stale";
            options.selected = slot;
            pending = Recheck(options);
            if (pending == null) return "stale";
            role = pending.kind;
            query = pending.name;
            byKey = false;
            return "bound";
        }
        if ((args.Length == 2 || (args.Length == 3 && args[2] == "ai")) &&
            args[0] == "pin" && Int32.TryParse(args[1], out slot))
        {
            var saved = pending;
            pending = null;
            if (slot == 1) route.Clear();
            if (byKey || saved == null || slot != route.Count + 1 || slot > 6) return "stale";
            string pinState = PinState(saved, query);
            if (pinState != "ready") return pinState;
            saved.name = query;
            saved.queryRole = role;
            saved.inferred = args.Length == 3;
            if (saved.inferred && (saved.group != null || saved.kind == "searchbox")) return "stale";
            route.Add(saved);
            return "ready";
        }
        if (args.Length == 5 && args[0] == "step" && Int32.TryParse(args[1], out slot) &&
            Int32.TryParse(args[2], out count) && slot >= 1 && slot <= count && count == route.Count &&
            new[] { "point", "ring", "pen", "arrow" }.Contains(args[3]) &&
            Regex.IsMatch(args[4], "^[a-f0-9]{32}$"))
        {
            pending = route[slot - 1];
            query = pending.name;
            role = pending.queryRole;
            byKey = false;
            string step = "Step " + slot + " of " + count;
            string caption = pending.scope != null && pending.scope.browserHint != null
                ? step + "   ·   Default\n" + pending.scope.browserHint : null;
            return Show(args[3], token, caption, args[4], step);
        }
        if (command == "choices" && missed && !byKey)
        {
            Hit match;
            if (Search(out match) != "missing") return "stale";
            var found = new List<Hit>();
            Search(out match, found);
            choices = found;
            choiceClock = Stopwatch.StartNew();
            return "choices" + String.Concat(found.Select(option => " " + option.kind + ":" +
                Convert.ToBase64String(Encoding.UTF8.GetBytes(option.name))));
        }
        if (args.Length == 3 && args[0] == "choice")
        {
            int index;
            if (reviewed == null || choiceClock.ElapsedMilliseconds > 90000 ||
                !new[] { "point", "ring", "pen", "arrow" }.Contains(args[1]) ||
                !Int32.TryParse(args[2], out index) || index < 0 || index >= reviewed.Count)
                return "stale";
            pending = reviewed[index];
            role = pending.kind;
            query = Normalize(pending.name);
            byKey = false;
            return Show(args[1], token, pending.name);
        }
        if (command == "crop" && missed) return CaptureCanvas();
        if (args.Length == 2 && args[0] == "ocr") return ReadCanvas(args[1]);
        if (args.Length == 4 && args[0] == "mark") return MarkCanvas(args, token);
        reviewedCrop = null;
        if (args.Length == 3 && args[0] == "explain" &&
            new[] { "point", "ring", "pen", "arrow" }.Contains(args[1]))
        {
            if (pending == null || byKey || pending.group != null || pending.inferred || pending.kind != role ||
                Sensitive.IsMatch(query)) return "stale";
            bool check = role == "checkbox" && (args[2] == "checked" || args[2] == "unchecked");
            bool selection = (role == "radio" || role == "tab") &&
                (args[2] == "selected" || args[2] == "unselected");
            bool advice = role == "checkbox" && (args[2] == "check" || args[2] == "uncheck") &&
                new[] { "GRID", "GRIDLINES", "SHOW GRIDLINES", "SHOW RULER", "SHOW RULERS", "SHOW GUIDES",
                        "DARK MODE", "SNAP TO GRID", "SHOW LINE NUMBERS", "WORD WRAP", "SHOW TOOLBAR" }.Contains(query);
            if (!check && !selection && !advice) return "stale";
            return Show(args[1], token, goal: args[2]);
        }
        if ((args.Length == 2 || (args.Length == 3 && args[2] == "ai")) && args[0] == "show" &&
            new[] { "point", "ring", "pen", "arrow" }.Contains(args[1]))
        {
            if (args.Length == 3)
            {
                if (byKey || pending == null || pending.group != null || pending.kind == "searchbox") return "stale";
                pending.inferred = true;
            }
            return Show(args[1], token);
        }
        if (args.Length == 2 && args[0] == "menupath" && args[1].Length <= 768)
        {
            var answer = MenuPath(args[1]);
            if (pending != null && pending.kind == "menu" && answer.StartsWith("path ") &&
                Normalize(Encoding.UTF8.GetString(Convert.FromBase64String(answer.Split(' ')[2]))) == query)
            {
                pending.menuRequest = args[1];
                pending.menuResult = answer;
            }
            return answer;
        }
        pending = null;
        query = null;
        if (command == "clear") { route.Clear(); return "cleared"; }
        if (args[0] == "anchors") return BrowserRoute(args);
        if ((args.Length == 3 || (args.Length == 4 && new[] { "point", "pen", "arrow" }.Contains(args[3]))) &&
            args[0] == "browser" && (args[1] == "chrome" || args[1] == "msedge"))
        {
            var target = BrowserTarget(args[1], args[2]);
            if (target == null) return "invalid";
            role = "button";
            query = "BROWSER MENU";
            byKey = false;
            Hit anchor;
            string anchorState = Search(out anchor, scope: target);
            if (anchorState != "found") return anchorState;
            pending = anchor;
            string button = target.name, hint = target.browserHint;
            string heading = button == null ? "Browser menu" : "Browser toolbar";
            return Show(args.Length == 4 ? args[3] : "ring", token, heading + "   ·   Default\n" + hint);
        }
        if ((args.Length == 5 || (args.Length == 7 && args[3] == "group" && args[5] == "tab" &&
             args[6].Length <= 256 && args[1] != "any")) &&
            args[0] == "within" && args[2].Length <= 256 && args[4].Length <= 256 &&
            new[] { "any", "button", "checkbox", "radio", "link" }.Contains(args[1]))
        {
            var type = args[3] == "group" ? ControlType.Group : args[3] == "toolbar" ? ControlType.ToolBar :
                       args[3] == "tab" ? ControlType.TabItem : null;
            var utf = new UTF8Encoding(false, true);
            var parent = Normalize(utf.GetString(Convert.FromBase64String(args[4])));
            var tab = args.Length == 7 ? Normalize(utf.GetString(Convert.FromBase64String(args[6]))) : null;
            if (tab != null && (!MenuLabel.IsMatch(tab) || Sensitive.IsMatch(tab) || PrivateMenu.IsMatch(tab)))
                return "invalid";
            query = Normalize(utf.GetString(Convert.FromBase64String(args[2])));
            if (type == null || !MenuLabel.IsMatch(query) || Sensitive.IsMatch(query) || PrivateMenu.IsMatch(query) ||
                !MenuLabel.IsMatch(parent) || Sensitive.IsMatch(parent) ||
                (PrivateMenu.IsMatch(parent) && !(type == ControlType.Group && parent == "CLIPBOARD"))) return "invalid";
            role = args[1];
            byKey = false;
            Hit scoped;
            string result = Search(out scoped, scope: new Container { type = type, name = parent, tab = tab });
            if (result != "found") return result;
            pending = scoped;
            return "found " + scoped.kind + " " + scoped.key;
        }
        if (command == "searchbox")
        {
            role = "searchbox";
            query = "SEARCH";
            byKey = false;
            string status = Search(out pending);
            if (status != "found") { pending = null; return status; }
            return "found searchbox -";
        }
        byKey = args[0] == "key";
        bool bar = args.Length == 3 && args[0] == "bar" && args[1] == "menu";
        bool description = args[0] == "describe";
        bool other = args.Length == 4 && (args[0] == "hint" || description) && args[3].Length <= 64;
        if ((!other && args.Length != 3) || (!bar && !byKey && args[0] != "find" && args[0] != "hint" && !description) || args[2].Length > 768 ||
            (args[1] != "any" && !Roles.ContainsValue(args[1]))) return "invalid";
        role = args[1];
        var text = new UTF8Encoding(false, true).GetString(Convert.FromBase64String(args[2]));
        query = byKey ? text : Normalize(text);
        if (args[0] == "hint" && query.Length == 2 && query != text) return "invalid";
        if (query.Length == 0 || (byKey && !Hotkey.IsMatch(query))) return "invalid";
        if (args[0] == "hint" || description)
            return Short(other ? Normalize(new UTF8Encoding(false, true).GetString(Convert.FromBase64String(args[3]))) : null, description);
        Hit hit;
        string state = Search(out hit, bar: bar);
        allowCrop = !bar && state == "missing";
        if (state != "found") return state;
        pending = hit;
        return "found " + hit.kind + " " + hit.key;
    }

    [MTAThread]
    static int Main(string[] args)
    {
        int pid;
        long handle;
        if (args.Length != 2 || !Int32.TryParse(args[0], out pid) || pid <= 0 ||
            !Int64.TryParse(args[1], out handle)) return 2;
        ControlBridge bridge;
        try
        {
            bool aware = false;
            try { aware = SetProcessDpiAwarenessContext(new IntPtr(-4)); }
            catch (EntryPointNotFoundException) { }
            bridge = new ControlBridge(pid, new IntPtr(handle), aware);
        }
        catch (Exception) { Console.WriteLine("window"); return 0; }
        Console.WriteLine("ready");
        string line;
        while ((line = Console.ReadLine()) != null)
        {
            try { Console.WriteLine(bridge.Respond(line)); }
            catch (Exception)
            {
                bridge.pending = null;
                bridge.choices = null;
                bridge.positions = null;
                bridge.allowCrop = false;
                bridge.reviewedCrop = null;
                Console.WriteLine("provider");
            }
        }
        return 0;
    }
}
