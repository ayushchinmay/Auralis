// Discover a page in a picked settings dialog with a category strip
// or sidebar and at most one nested strip. Never invoke content controls.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class TreeNav
{
    static class Sheets
    {
        // A window title alone cannot distinguish a navigation list from
        // a list of actual preference values or open documents.
        public static readonly Condition Sidebar = new OrCondition(
            new[] { "settings categories", "settings pages", "preferences categories", "preferences pages",
                    "options categories", "options pages" }
            .Select(s => (Condition)new PropertyCondition(AutomationElement.NameProperty,s,
                PropertyConditionFlags.IgnoreCase)).ToArray());
        public static readonly Condition Settings = new OrCondition(
            new[] { "settings", "preferences", "options", "application settings", "application preferences",
                    "application options", "program settings", "program options", "settings categories",
                    "preferences categories", "settings pages" }
            .Select(s => (Condition)new PropertyCondition(AutomationElement.NameProperty,s,
                PropertyConditionFlags.IgnoreCase)).ToArray());

        public static readonly string[] Returnable = ("general|overview|preferences|settings|options|display|" +
            "appearance|audio|sound|devices|playback|recording|hardware|input|editor|drawing|interface|keyboard|" +
            "controls|advanced|tools|graphics|video|performance|personalization|fonts|units|colors|colours|" +
            "themes|language|layout|mouse|keyboard shortcuts|hotkeys|grid|snapping|midi|interface language|" +
            "audio devices|audio buffer size|mixer|quality|renderer|output|recording devices|playback devices").Split('|');
    }

    sealed class Sheet
    {
        public string path, contentKey;
        public AutomationElement content;
        public bool sidebar, tree;
        public int active;
        public readonly List<AutomationElement> pages = new List<AutomationElement>();
        public readonly List<string> keys = new List<string>();
        public readonly List<string> labels = new List<string>();
        public readonly List<SelectionItemPattern> selectors = new List<SelectionItemPattern>();

        public bool Same(Sheet other, bool selection = true)
        {
            return other != null && path == other.path && sidebar == other.sidebar && tree == other.tree &&
                   (!selection || (active == other.active && contentKey == other.contentKey)) &&
                   keys.SequenceEqual(other.keys) && labels.SequenceEqual(other.labels);
        }
    }

    sealed class LoadingPage : Exception {}

    // The active category row and its sibling content pane must independently
    // name the same page. Never treat a list selection alone as success.
    static void BindSidebar(Sheet sheet, AutomationElement host, AutomationElement nested)
    {
        var title = sheet.labels[sheet.active];
        Require(!SensitiveBranch.IsMatch(title));
        var panes = host.FindAll(TreeScope.Children,new AndCondition(
            Automation.ControlViewCondition,
            new OrCondition(new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Group),
                            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Pane)),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),
            new PropertyCondition(AutomationElement.NameProperty,title,PropertyConditionFlags.IgnoreCase)));
        if (panes.Count == 0) throw new LoadingPage();
        Require(panes.Count == 1,"ambiguous");
        var content = panes[0];
        Require(Safe(content) && DirectChild(host,content));
        if (nested != null) {
            var item = nested;
            for (int depth = 0; !Automation.Compare(item,content); ++depth) {
                Require(depth < 16 && !Automation.Compare(item,host),"ambiguous");
                item = TreeWalker.ControlViewWalker.GetParent(item);
                Require(item != null && Safe(item));
            }
        }
        sheet.content = content;
        sheet.contentKey = Id(content);
    }

    // Batch structural metadata for this observation only. Never request
    // names or values before validating the role, ownership and ancestry.
    static AutomationElementCollection Headers(AutomationElement strip, bool sidebar, bool tree = false)
    {
        var cache = new CacheRequest { TreeScope = TreeScope.Element };
        foreach (var property in new[] {
            AutomationElement.ControlTypeProperty, AutomationElement.ProcessIdProperty,
            AutomationElement.IsEnabledProperty, AutomationElement.IsOffscreenProperty,
            AutomationElement.IsPasswordProperty, AutomationElement.IsValuePatternAvailableProperty,
            AutomationElement.IsTextPatternAvailableProperty, SelectionItemPattern.IsSelectedProperty,
            SelectionItemPattern.SelectionContainerProperty
        }) cache.Add(property);
        cache.Add(SelectionItemPattern.Pattern);
        if (sidebar) {
            cache.Add(AutomationElement.IsTogglePatternAvailableProperty);
            cache.Add(AutomationElement.IsInvokePatternAvailableProperty);
            if (tree) {
                cache.Add(ExpandCollapsePattern.Pattern);
                cache.Add(ExpandCollapsePattern.ExpandCollapseStateProperty);
            } else cache.Add(AutomationElement.IsExpandCollapsePatternAvailableProperty);
        }
        using (cache.Activate())
            return strip.FindAll(TreeScope.Children,tree ? Filters.Items : Automation.ControlViewCondition);
    }

    static bool Absent(AutomationElement page, AutomationProperty property, AutomationPattern pattern)
    {
        object available = page.GetCachedPropertyValue(property,true);
        if (available != AutomationElement.NotSupported) return Object.Equals(available,false);
        object ignored;
        return !page.TryGetCurrentPattern(pattern,out ignored);
    }

    static void CheckSidebarRow(AutomationElement page)
    {
        Require(Absent(page,AutomationElement.IsTogglePatternAvailableProperty,TogglePattern.Pattern) &&
                Absent(page,AutomationElement.IsInvokePatternAvailableProperty,InvokePattern.Pattern) &&
                Absent(page,AutomationElement.IsExpandCollapsePatternAvailableProperty,ExpandCollapsePattern.Pattern));
        var parts = page.FindAll(TreeScope.Children,Automation.ControlViewCondition);
        Require(parts.Count <= 4);
        foreach (AutomationElement part in parts)
            Require((part.Current.ControlType == ControlType.Text || part.Current.ControlType == ControlType.Image) &&
                    !part.Current.IsPassword && part.Current.ProcessId == app.Id &&
                    part.FindFirst(TreeScope.Children,Automation.ControlViewCondition) == null);
    }

    // Walk visible category rows only. Never expand a branch or select a row
    // based on an arbitrary control name. Include ancestry in layout comparisons.
    static void TreeRows(Sheet sheet, AutomationElement tree, AutomationElement parent,
                         AutomationElement selectedPage, string prefix, int depth)
    {
        Require(depth <= 5);
        // Batch only role, safety and selection metadata for this level of
        // this snapshot. Never request names, text or values in the batch.
        var rows = Headers(parent,true,true);
        Require(rows.Count > 0 && rows.Count + sheet.pages.Count <= 24);
        foreach (AutomationElement page in rows) {
            Check();
            var info = page.Cached;
            Require(sheet.pages.Count < 24 && info.ControlType == ControlType.TreeItem &&
                    info.ProcessId == app.Id && !info.IsPassword && info.IsEnabled && !info.IsOffscreen &&
                    Absent(page,AutomationElement.IsTextPatternAvailableProperty,TextPattern.Pattern) &&
                    Absent(page,AutomationElement.IsTogglePatternAvailableProperty,TogglePattern.Pattern) &&
                    Absent(page,AutomationElement.IsInvokePatternAvailableProperty,InvokePattern.Pattern) &&
                    Absent(page,AutomationElement.IsValuePatternAvailableProperty,ValuePattern.Pattern) &&
                    DirectChild(parent,page));
            var expand = (ExpandCollapsePattern)page.GetCachedPattern(ExpandCollapsePattern.Pattern);
            var state = expand.Cached.ExpandCollapseState;
            Require(state != ExpandCollapseState.PartiallyExpanded);
            var parts = page.FindAll(TreeScope.Children,Automation.ControlViewCondition);
            Require(parts.Count <= 28);
            foreach (AutomationElement part in parts) {
                var type = part.Current.ControlType;
                if (type == ControlType.TreeItem) continue;
                // Ignore the stock WPF disclosure arrow. Never invoke it.
                bool arrow = type == ControlType.Button && part.Current.FrameworkId == "WPF" &&
                             part.Current.AutomationId == "Expander" && !part.Current.IsKeyboardFocusable;
                Require((type == ControlType.Text || type == ControlType.Image || arrow) &&
                        part.Current.ProcessId == app.Id && !part.Current.IsPassword &&
                        part.FindFirst(TreeScope.Children,Automation.ControlViewCondition) == null);
            }
            string name = page.Current.Name;
            Require(!String.IsNullOrEmpty(name) && name.Length <= 80);
            name = name.ToLowerInvariant();
            var selector = (SelectionItemPattern)page.GetCachedPattern(SelectionItemPattern.Pattern);
            var container = selector.Cached.SelectionContainer;
            Require(container == null || Automation.Compare(container,tree));
            bool current = selector.Cached.IsSelected;
            if (selectedPage != null) Require(current == Automation.Compare(selectedPage,page));
            if (current) {
                Require(sheet.active == -1 && !SensitiveBranch.IsMatch(name));
                sheet.active = sheet.pages.Count;
            }
            string key = prefix + "/" + Id(page) + ":" + (int)state;
            Require(!sheet.keys.Contains(key));
            sheet.keys.Add(key);
            sheet.labels.Add(name);
            sheet.pages.Add(page);
            sheet.selectors.Add(selector);
            if (state == ExpandCollapseState.Expanded && !SensitiveBranch.IsMatch(name))
                TreeRows(sheet,tree,page,selectedPage,key,depth+1);
        }
    }

    // Fetch roles in the enumeration call instead of a cross-process query
    // per child. Keep names and values out of the cache, including for edits.
    static AutomationElementCollection ChildrenWithRoles(AutomationElement parent)
    {
        var request = new CacheRequest { TreeScope = TreeScope.Element };
        request.Add(AutomationElement.ControlTypeProperty);
        using (request.Activate())
            return parent.FindAll(TreeScope.Children,Automation.ControlViewCondition);
    }

    // Never descend into the controls of an unselected page, an edit,
    // a document, an embedded window or a second navigation system.
    static Sheet FindSheet(AutomationElement parent, bool outer)
    {
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(parent);
        int capacity = 180;
        AutomationElement tabs = null, sidebar = null, host = null;
        while (queue.Count != 0) {
            Check();
            var container = queue.Dequeue();
            var children = ChildrenWithRoles(container);
            capacity -= children.Count;
            Require(capacity >= 0);
            foreach (AutomationElement item in children) {
                var role = item.Cached.ControlType;
                if (role == ControlType.Tree || (role == ControlType.List &&
                        item.FindFirst(TreeScope.Element,Sheets.Sidebar) != null)) {
                    if (role == ControlType.Tree)
                        Require(item.FindFirst(TreeScope.Element,Sheets.Sidebar) != null ||
                                (controlOnly && item.FindFirst(TreeScope.Element,Sheets.Settings) != null),"changed");
                    Require(outer && sidebar == null,"ambiguous");
                    Require(Safe(item) && DirectChild(container,item));
                    sidebar = item;
                    host = container;
                } else if (role == ControlType.Tab) {
                    Require(tabs == null,"ambiguous");
                    tabs = item;
                } else if (role != ControlType.TabItem && Container(role) && Safe(item)) queue.Enqueue(item);
            }
        }
        var nested = tabs;
        if (sidebar != null) tabs = sidebar;
        if (tabs == null) return null;
        Require(Safe(tabs));
        // Check the raw path too. A flattened control view is insufficient.
        var chain = new List<string> { Id(tabs) };
        var node = tabs;
        while (!Automation.Compare(node,parent)) {
            node = TreeWalker.RawViewWalker.GetParent(node);
            Require(node != null && chain.Count < 20 && Safe(node) &&
                (Automation.Compare(node,parent) || (Container(node.Current.ControlType) &&
                    node.Current.ControlType != ControlType.TabItem && node.Current.ControlType != ControlType.Tab)));
            chain.Add(Id(node));
        }
        if (outer && sidebar == null) Require(tabs.FindFirst(TreeScope.Element,Sheets.Settings) != null ||
                           parent.FindFirst(TreeScope.Element,Sheets.Settings) != null);
        var sheet = new Sheet { path = String.Join("|",chain), active = -1, sidebar = sidebar != null };
        sheet.tree = tabs.Current.ControlType == ControlType.Tree;
        // Some WPF trees expose SelectionItem only. Require exactly one
        // selected row plus its matching sibling pane in either case.
        AutomationElement selectedPage = null;
        object selectionPattern;
        if (tabs.TryGetCurrentPattern(SelectionPattern.Pattern,out selectionPattern)) {
            var selection = ((SelectionPattern)selectionPattern).Current;
            var selectedPages = selection.GetSelection();
            Require(!selection.CanSelectMultiple && selectedPages.Length <= 1);
            if (selectedPages.Length == 1) selectedPage = selectedPages[0];
            else Require(sheet.tree && tabs.Current.FrameworkId == "WPF");
        } else Require(sheet.tree && tabs.Current.FrameworkId == "WPF");
        if (sheet.tree) {
            TreeRows(sheet,tabs,tabs,selectedPage,"",1);
            Require(sheet.active >= 0);
            BindSidebar(sheet,host,nested);
            return sheet;
        }
        var headers = Headers(tabs,sheet.sidebar);
        Require(headers.Count > 0 && headers.Count <= 24);
        foreach (AutomationElement page in headers) {
            Check();
            var info = page.Cached;
            Require(info.ControlType == (sheet.sidebar ? ControlType.ListItem : ControlType.TabItem) &&
                    info.ProcessId == app.Id && !info.IsPassword && info.IsEnabled && !info.IsOffscreen &&
                    Absent(page,AutomationElement.IsTextPatternAvailableProperty,TextPattern.Pattern) &&
                    DirectChild(tabs,page));
            if (!Absent(page,AutomationElement.IsValuePatternAvailableProperty,ValuePattern.Pattern)) {
                Require(!sheet.sidebar && ((ValuePattern)page.GetCurrentPattern(ValuePattern.Pattern)).Current.IsReadOnly);
            }
            if (sheet.sidebar) CheckSidebarRow(page);
            var selector = (SelectionItemPattern)page.GetCachedPattern(SelectionItemPattern.Pattern);
            var container = selector.Cached.SelectionContainer;
            Require(container != null && Automation.Compare(container,tabs));
            bool current = selector.Cached.IsSelected;
            Require(current == Automation.Compare(selectedPage,page));
            if (current) {
                Require(sheet.active == -1);
                sheet.active = sheet.pages.Count;
            }
            string id = Id(page);
            Require(!sheet.keys.Contains(id));
            string name = page.Current.Name;
            Require(!String.IsNullOrEmpty(name) && name.Length <= 80);
            // Header labels stay inside the helper. No content or control
            // values are needed to navigate or to confirm the page.
            sheet.keys.Add(id);
            sheet.labels.Add(name.ToLowerInvariant());
            sheet.pages.Add(page);
            sheet.selectors.Add(selector);
        }
        Require(sheet.active >= 0);
        if (sheet.sidebar) BindSidebar(sheet,host,nested);
        else sheet.content = sheet.pages[sheet.active];
        return sheet;
    }

    sealed class Layout
    {
        public Sheet top, inner;
        public string[] evidence;
        public AutomationElement[] sliders;
        public string[] units;
        public bool confirmed, loading;
        public Rectangle box, second;
        public bool Complete {
            get { return Pair ? evidence.Length == 2 && !box.IsEmpty && !second.IsEmpty : evidence.Length == 1; }
        }
        public bool Ambiguous {
            get { return evidence.Length > 1 && !Complete; }
        }

        public bool SamePage(Layout other)
        {
            return top.Same(other.top) && (inner == null ? other.inner == null : inner.Same(other.inner));
        }

        public bool Same(Layout other)
        {
            return SamePage(other) && evidence.SequenceEqual(other.evidence) && box == other.box && second == other.second;
        }
    }

    // A unit can qualify a caption, but a number or an extra instruction
    // cannot. Keep only the matching public suffix for revalidation.
    static readonly Regex CaptionUnit = new Regex(
        @"\A(?: \((?:ms|s|hz|khz|db|px|pt|mm|cm|dpi|fps|%|samples)\))?:?\z",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    static bool readAudio;
    static string[][] controlNames;
    static bool Pair { get { return controlOnly && wanted.Length == 2; } }
    static readonly string[] RateLabels = {"sample rate","sampling rate","sampling frequency","audio sample rate"};
    static readonly string[] BufferLabels = {"buffer size","buffer length","audio buffer size","audio buffer length"};
    static string[][] evidenceNames;

    // Page titles and passive controls use different vocabularies. Expand only
    // fixed topics, never a literal page, and keep the original route order.
    static string[] TopicCaptions()
    {
        if (wanted.Length < 2) return wanted;
        if (wanted[0] == "sample rate") return wanted.Union(RateLabels).ToArray();
        if (wanted[0] == "buffer size") return wanted.Union(BufferLabels).ToArray();
        return wanted;
    }

    static string CaptionMatch(string name, out int index)
    {
        index = -1;
        if (String.IsNullOrEmpty(name) || name.Length > 64) return null;
        for (int i = 0; i < evidenceNames.Length; ++i) {
            var variants = evidenceNames[i];
            for (int j = 0; j < variants.Length; ++j) {
                if (!name.StartsWith(variants[j],StringComparison.OrdinalIgnoreCase)) continue;
                var suffix = name.Substring(variants[j].Length);
                if (CaptionUnit.IsMatch(suffix)) { index = i; return i + "|" + j + "|" + suffix; }
            }
        }
        return null;
    }

    // A flat group may contain several independent rows. Validate its
    // complete structure once before trusting any positional relationship.
    // Do not read caption text until the roles and geometry are established.
    static bool CaptionRows(AutomationElement parent, AutomationElementCollection children)
    {
        if (children.Count < 2 || children.Count > 16 || children.Count % 2 != 0 ||
            parent.Current.ControlType != ControlType.Group) return false;
        double bottom = Double.NegativeInfinity;
        for (int i = 0; i < children.Count; i += 2) {
            Check();
            var caption = children[i];
            var selector = children[i+1];
            var type = selector.Cached.ControlType;
            if (caption.Cached.ControlType != ControlType.Text ||
                (type != ControlType.ComboBox && type != ControlType.Slider &&
                 type != ControlType.CheckBox && type != ControlType.RadioButton)) return false;
            if (!Safe(caption) || !Safe(selector) || !DirectChild(parent,caption) ||
                !DirectChild(parent,selector)) return false;
            if (type == ControlType.ComboBox) {
                object pattern;
                if (!selector.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern) ||
                    ((ExpandCollapsePattern)pattern).Current.ExpandCollapseState != ExpandCollapseState.Collapsed ||
                    selector.FindFirst(TreeScope.Children,Filters.UnsafeHeader) != null) return false;
            }
            var link = selector.Current.LabeledBy;
            if (link != null && !Automation.Compare(link,caption)) return false;
            var a = caption.Current.BoundingRectangle;
            var b = selector.Current.BoundingRectangle;
            if (a.IsEmpty || b.IsEmpty || a.Width < 2 || a.Height < 2 || b.Width < 2 || b.Height < 2 ||
                Math.Min(a.Top,b.Top) < bottom) return false;
            bool above = a.Bottom <= b.Top && b.Top - a.Bottom <= a.Height &&
                         a.Left < b.Right && b.Left < a.Right;
            bool beside = a.Right <= b.Left && b.Left - a.Right <= 2*a.Height &&
                          a.Top < b.Bottom && b.Top < a.Bottom;
            if (!above && !beside) return false;
            bottom = Math.Max(a.Bottom,b.Bottom);
        }
        return true;
    }

    static string RowEvidence(AutomationElement parent, AutomationElementCollection children,
                              int position, ref bool? valid, out int index)
    {
        index = -1;
        if (position % 2 == 0) return null;
        if (!valid.HasValue) valid = CaptionRows(parent,children);
        if (!valid.Value) return null;
        var caption = children[position-1];
        var link = children[position].Current.LabeledBy;
        if (link != null && !Automation.Compare(link,caption)) return null;
        var text = CaptionMatch(caption.Current.Name,out index);
        return text == null ? null : "row|" + position + "|" + Id(caption) +
                                     (link == null ? "|near|" : "|linked|") + text;
    }

    // A question by purpose may refer to a setting rather than a page
    // title. Only test labels of passive selectors. Never read a value,
    // inspect an edit or match a button that could perform an action.
    static string[] Evidence(Sheet strip, Layout layout, out Rectangle box, out Rectangle second)
    {
        box = second = Rectangle.Empty;
        if ((!controlOnly && wanted.Length < 2) || SensitiveBranch.IsMatch(strip.labels[strip.active]))
            return new string[0];
        // Keep the exact matched variant in the proof so a caption change
        // invalidates an earlier observation even within an equivalent group.
        var variants = evidenceNames.SelectMany(group => group).ToArray();
        var names = variants.Select(s => (Condition)new PropertyCondition(
            AutomationElement.NameProperty,s,PropertyConditionFlags.IgnoreCase)).ToArray();
        Condition condition = names.Length == 1 ? names[0] : new OrCondition(names);
        var unnamed = new PropertyCondition(AutomationElement.NameProperty,"");
        var result = new List<string>();
        var seen = new HashSet<string>();
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(strip.content);
        int capacity = 160;
        while (queue.Count > 0) {
            Check();
            var parent = queue.Dequeue();
            var children = ChildrenWithRoles(parent);
            capacity -= children.Count;
            Require(capacity >= 0);
            bool? validRows = null;
            for (int position = 0; position < children.Count; ++position) {
                var child = children[position];
                var type = child.Cached.ControlType;
                // A visible progress indicator can coexist with stale selectors.
                // Never inspect its label, percentage or current value.
                if (type == ControlType.ProgressBar && child.Current.ProcessId == app.Id &&
                        !child.Current.IsOffscreen && !child.Current.IsPassword) {
                    layout.loading = true;
                    return new string[0];
                }
                bool group = type == ControlType.Pane || type == ControlType.Group || type == ControlType.Custom;
                if (!group && type != ControlType.Slider && type != ControlType.ComboBox &&
                    type != ControlType.CheckBox && type != ControlType.RadioButton) continue;
                if (!Safe(child) || !DirectChild(parent,child)) continue;
                if (group) { queue.Enqueue(child); continue; }
                int index = 0;
                string proof;
                if (type == ControlType.Slider) {
                    var name = child.Current.Name;
                    proof = name == "" ? RowEvidence(parent,children,position,ref validRows,out index) : CaptionMatch(name,out index);
                } else if (position % 2 == 1 && children[position-1].Cached.ControlType == ControlType.Text &&
                           parent.Current.ControlType == ControlType.Group &&
                           child.FindFirst(TreeScope.Element,unnamed) != null) {
                    proof = RowEvidence(parent,children,position,ref validRows,out index);
                } else if (names.Length > 1) {
                    if (child.FindFirst(TreeScope.Element,condition) == null) continue;
                    int variant = Array.FindIndex(names,n => child.FindFirst(TreeScope.Element,n) != null);
                    Require(variant >= 0,"changed");
                    index = variant < evidenceNames[0].Length ? 0 : 1;
                    proof = "exact" + variant;
                } else proof = child.FindFirst(TreeScope.Element,condition) == null ? null : "exact";
                if (proof == null) continue;
                var r = child.Current.BoundingRectangle;
                if (!r.IsEmpty && r.Width > 0 && r.Height > 0) {
                    var bounds = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
                    string identity = Id(child);
                    Require(seen.Add(identity),"changed");
                    result.Add(Id(parent) + "|" + identity + "|" + type.Id + "|" + proof);
                    if (readAudio && type == ControlType.Slider) {
                        layout.sliders[index] = child;
                        layout.units[index] = proof.Substring(proof.LastIndexOf('|') + 1).Trim().TrimEnd(':').ToLowerInvariant();
                    }
                    if (Pair && index == 1) second = bounds;
                    else box = bounds;
                }
            }
        }
        return result.ToArray();
    }

    static Sheet DialogSheet()
    {
        Check();
        int pid;
        Require(owner != IntPtr.Zero && !IsWindowEnabled(owner) && GetWindow(owner,6) == window &&
                GetWindowThreadProcessId(owner,out pid) == thread && pid == app.Id);
        return ReadTop();
    }

    static Sheet ReadTop()
    {
        Check();
        app.Refresh();
        Require(!kicad && app.StartTime.Ticks == started);
        var root = AutomationElement.FromHandle(window);
        Require(root.Current.ControlType == ControlType.Window && Safe(root));
        var top = FindSheet(root,true);
        Require(top != null);
        Require(!SensitiveBranch.IsMatch(top.labels[top.active]));
        return top;
    }

    static Layout ReadLayout(long loadDeadline = 0)
    {
        var state = Snapshot();
        // Retry observation only. No extra selection or new move budget.
        while (state.loading) {
            Require(age.ElapsedMilliseconds < loadDeadline, "changed");
            Pause(65);
            var next = Snapshot();
            Require(state.SamePage(next), "changed");
            state = next;
        }
        return state;
    }

    static Layout Snapshot()
    {
        var top = ReadTop();
        var inner = FindSheet(top.content,false);
        var layout = new Layout { top = top, inner = inner };
        if (readAudio) {
            layout.sliders = new AutomationElement[2];
            layout.units = new string[2];
        }
        layout.evidence = Evidence(inner ?? top,layout,out layout.box,out layout.second);
        Check();
        return layout;
    }

    static void Pause(int ms)
    {
        Require(!stop.WaitOne(ms),"interrupted");
        Check();
    }

    static Layout ChangeTab(Layout prior, bool nested, int index, string move)
    {
        bool visiting = move == "visit" || move == "inspect";
        Require(remaining > (visiting ? 1 : 0),"limit");
        var strip = nested ? prior.inner : prior.top;
        Require(strip.active != index && !SensitiveBranch.IsMatch(strip.labels[index]));
        var r = strip.pages[index].Current.BoundingRectangle;
        Require(!r.IsEmpty && r.Width >= 2 && r.Height >= 2);
        var box = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
        // Only a fixed navigation word can reach the visible caption.
        // Literal user requests and arbitrary provider strings stay private.
        string caption = move == "return" || move == "back" ? "Returning to start" : "Opening page";
        if (visiting) {
            var choices = nested ? RelatedTabs(prior) : Categories();
            var label = choices.FirstOrDefault(name => name == strip.labels[index]);
            caption = label == null ? "Checking category" :
                (nested ? "Checking tab" : "Checking category") + "\n" +
                Char.ToUpperInvariant(label[0]) + label.Substring(1);
        }
        PointAt(new Target(box,null,false,true),caption);
        Console.WriteLine(move + " " + (budget - remaining + 1));
        Console.Out.Flush();
        Require(Console.ReadLine() == "go","interrupted");
        failure = "changed";
        // Resolve an optional selection-only pattern before the final
        // re-read. A failed dispatch must never trigger another attempt.
        var selection = PassiveSelection(strip.pages[index]);
        var fresh = ReadLayout();
        Require(prior.Same(fresh));
        var tab = nested ? fresh.inner : fresh.top;
        Require(tab.pages[index].Current.BoundingRectangle == r && Safe(tab.pages[index]) &&
                !tab.selectors[index].Current.IsSelected &&
                tab.pages[index].Current.Name.ToLowerInvariant() == tab.labels[index]);
        Check();
        pending = true;
        if (selection != null) selection.Select(TakeSelection);
        else tab.selectors[index].Select();
        --remaining;
        long deadline = age.ElapsedMilliseconds + 1300;
        do {
            Pause(25);
            Layout after;
            try { after = ReadLayout(deadline); }
            catch (LoadingPage) {
                if (nested || !strip.sidebar) throw;
                continue;
            }
            Require(prior.top.Same(after.top,nested) && (!nested || strip.Same(after.inner,false)));
            var result = nested ? after.inner : after.top;
            if (result.active == index) {
                // Poll lazy pages once early, then allow the original settling
                // interval on a miss. A result still needs a separate stable read.
                long settle = age.ElapsedMilliseconds + 300;
                for (int poll = 0; visiting && poll < 2 &&
                     (nested ? !after.Complete && !after.Ambiguous : after.inner == null); ++poll) {
                    Pause(poll == 0 ? 85 : (int)Math.Max(0,settle - age.ElapsedMilliseconds));
                    after = ReadLayout(deadline);
                    Require(prior.top.Same(after.top,nested) && (!nested || strip.Same(after.inner,false)) &&
                            (nested ? after.inner : after.top).active == index);
                }
                Pause(65);
                var stable = ReadLayout();
                Require(after.Same(stable));
                stable.confirmed = true;
                pending = false;
                return stable;
            }
            Require(result.active == strip.active);
        } while (age.ElapsedMilliseconds < deadline);
        throw new TimeoutException();
    }

    static string Miss(Layout start, Layout state, string reason)
    {
        if (remaining == budget) return reason;
        var restored = state.top.active == start.top.active ? state : ChangeTab(state,false,start.top.active,"return");
        Require(start.Same(restored),"changed");
        return "returned_" + reason;
    }

    // A one-based index into the built-in public category vocabulary,
    // never a row number, runtime ID or a label from the window.
    static int preferredCategory = -1;
    static int preferredTab;

    static string FoundPage(Layout state, string outcome, bool control = false)
    {
        if (preferredCategory < 0) return outcome;
        int rank = Array.IndexOf(Categories(),state.top.labels[state.top.active]) + 1;
        if (rank == 0) return outcome;
        int tab = control && state.inner != null ?
            Array.IndexOf(RelatedTabs(state),state.inner.labels[state.inner.active]) + 1 : 0;
        return outcome + " " + rank + (tab == 0 ? "" : " " + tab);
    }

    // Only a complete, unambiguous pair of unit-labelled sliders may
    // provide numeric data. Never inspect editable text or selected names.
    static int AudioNumber(Layout layout, int index)
    {
        Check();
        var slider = layout.sliders[index];
        string unit = layout.units[index];
        Require(slider != null && Safe(slider) && slider.Current.ControlType == ControlType.Slider &&
                (index == 0 ? unit == "(hz)" || unit == "(khz)" : unit == "(samples)"), "unreadable");
        object pattern;
        Require(slider.TryGetCurrentPattern(RangeValuePattern.Pattern,out pattern), "unreadable");
        var range = ((RangeValuePattern)pattern).Current;
        double value = range.Value;
        Require(range.Minimum <= value && value <= range.Maximum, "unreadable");
        if (unit == "(khz)") value *= 1000;
        Require(value >= (index == 0 ? 8000 : 1) && value <= (index == 0 ? 768000 : 65536) &&
                Math.Abs(value - Math.Round(value)) < .000001, "unreadable");
        return (int)Math.Round(value);
    }

    static string ReadAudio(Layout state, out string caption)
    {
        int hz = AudioNumber(state,0), samples = AudioNumber(state,1);
        Pause(65);
        var fresh = ReadLayout();
        Require(state.Same(fresh) && hz == AudioNumber(fresh,0) && samples == AudioNumber(fresh,1),"changed");
        Check();
        caption = String.Format(System.Globalization.CultureInfo.InvariantCulture,
            "{0:F2} ms per buffer\n{1} samples at {2} Hz", 1000.0 * samples / hz, samples, hz);
        return " audio " + hz + " " + samples;
    }

    static string FoundControl(Layout state)
    {
        // ChangeTab just matched two complete snapshots 65 ms apart.
        // ReadAudio already verifies a fresh layout and both values after
        // 65 ms. Reuse that confirmation when starting on the target page.
        if (!state.confirmed && !readAudio) {
            Pause(55);
            Require(state.Same(ReadLayout()),"changed");
        }
        Check();
        // Only fixed captions and explicitly requested numeric readings.
        string pairCaption = "Both settings";
        string audio = readAudio ? ReadAudio(state,out pairCaption) : "";
        string caption = controlOnly ? "Setting found" : Char.ToUpperInvariant(wanted[0][0]) + wanted[0].Substring(1);
        if (Pair) {
            // Keep both rings visible for the entire dwell. The lower ring
            // carries the only pointer and its caption avoids both controls.
            var upper = state.box.Bottom <= state.second.Bottom ? state.box : state.second;
            var lower = upper == state.box ? state.second : state.box;
            using (var first = DrawTarget(upper,"","ring",false,Rectangle.Empty))
            using (var last = DrawTarget(lower,pairCaption,"ring",true,upper)) {
                if (first != null && last != null) {
                    Check();
                    ClearPointer();
                    first.ShowPassive();
                    last.ShowPassive();
                    Pause(420);
                    var final = ReadLayout();
                    Require(state.Same(final),"changed");
                    if (readAudio)
                        Require(audio == " audio " + AudioNumber(final,0) + " " + AudioNumber(final,1),"changed");
                }
            }
        } else if (PointAt(new Target(state.box,null,true,true),caption,"ring")) {
            Pause(380);
            Require(state.Same(ReadLayout()),"changed");
        }
        Check();
        return FoundPage(state,remaining == budget ? "present" : "reached",true) + audio;
    }

    // A free-form label is only used for equality against passive controls.
    // Category and tab moves always come from these fixed public names.
    static string[] ControlCategories()
    {
        var words = String.Join(" ",controlNames.SelectMany(group => group)).Split(' ', '-');
        if (words.Intersect(new[]{"audio","sound","playback","recording","midi","buffer","latency",
                                  "volume","microphone","sample","output","input"}).Any())
            return new[]{"audio","sound","devices","playback","recording","hardware"};
        if (words.Intersect(new[]{"mouse","scroll","wheel","keyboard","touchpad","pointer","shortcut"}).Any())
            return new[]{"input","controls","mouse","keyboard","interface","general"};
        if (words.Intersect(new[]{"video","graphics","render","renderer","resolution","quality","frame"}).Any())
            return new[]{"graphics","video","display","performance","advanced"};
        if (words.Intersect(new[]{"font","color","colour","text","theme","contrast"}).Any() ||
            controlNames.Any(group => group.Contains("line spacing")))
            return new[]{"appearance","display","interface","fonts","editor"};
        // A literal caption can be domain-neutral. Search only built-in
        // navigation categories, still reserving a return path on each move.
        return NeutralCategories;
    }

    static readonly string[] NeutralCategories = {
        "general","editor","display","appearance","interface","advanced",
        "audio","sound","graphics","video","input","controls","devices","hardware","performance"
    };

    static string[] ControlTabs(Layout state)
    {
        var categories = ControlCategories();
        string domain = categories[0];
        if (categories == NeutralCategories) {
            // Use the actual public parent of this tab strip. No provider
            // strings are sent to the caller or used as target captions.
            switch (state.top.labels[state.top.active]) {
                case "audio": case "sound": case "devices":
                    return new[]{"playback","recording","devices","hardware","advanced"};
                case "graphics": case "video": case "performance": domain = "graphics"; break;
                case "input": case "controls": domain = "input"; break;
                case "appearance": case "interface": domain = "appearance"; break;
            }
        }
        switch (domain) {
            case "audio":
                if (String.Join(" ",controlNames.SelectMany(group => group)).Split(' ', '-').Intersect(new[]{"microphone","recording","input"}).Any())
                    return new[]{"recording","input","devices","hardware","advanced"};
                return new[]{"playback","output","devices","hardware","advanced"};
            case "input": return new[]{"mouse","keyboard","controls","input","advanced"};
            case "graphics": return new[]{"renderer","quality","display","performance","advanced"};
            case "appearance": return new[]{"fonts","colors","appearance","interface","advanced"};
            default: return new[]{"general","editor","display","appearance","advanced"};
        }
    }

    // In a related category, a setting can live *inside* a tab with a
    // different name. Never use this for a literal page or an arbitrary tab.
    static string[] RelatedTabs(Layout state)
    {
        if (controlOnly) return ControlTabs(state);
        if (wanted.Length < 2) return new string[0];
        switch (wanted[0]) {
            case "audio output": return new[] { "playback", "output", "devices", "audio devices", "hardware" };
            case "audio input": return new[] { "recording", "input", "devices", "audio devices", "hardware" };
            case "sample rate":
            case "buffer size": return new[] { "hardware", "quality", "playback", "advanced" };
            case "hardware acceleration":
            case "frame rate":
            case "rendering backend":
            case "vertical sync": return new[] { "renderer", "quality", "display", "performance", "advanced" };
            case "hotkeys":
            case "mouse": return new[] { "input", "keyboard", "controls" };
            case "grid":
            case "snapping":
            case "units": return new[] { "drawing", "display", "editor" };
            case "fonts":
            case "colors":
            case "themes": return new[] { "appearance", "interface", "editor" };
            default: return new string[0];
        }
    }

    // Prefer a section explicitly named in every requested control. Use
    // literal labels only, never aliases supplied by the provider. Preserve
    // the canonical indexes for verified hints and the allowlist for moves.
    static string[] SearchOrder(string[] allowed, int preferred)
    {
        string hint = preferred > 0 && preferred <= allowed.Length ? allowed[preferred-1] : null;
        // Output and input devices often have dedicated sections even when
        // Audio exists too. Require every requested target to agree on the
        // direction. These are ordering hints, never evidence of a match.
        string direction = null;
        if (controlOnly && controlNames.All(group => group.Contains("playback device")))
            direction = "playback";
        else if (controlOnly && controlNames.All(group => group.Contains("recording device")))
            direction = "recording";
        else if (!controlOnly && wanted.Length > 1) {
            if (wanted[0] == "audio output") direction = "playback";
            if (wanted[0] == "audio input") direction = "recording";
        }
        return allowed.OrderBy(name => name == hint ? 0 : name == direction ? 1 :
            controlOnly && wanted.All(label => label.Split(' ', '-').Contains(name)) ? 2 : 3).ToArray();
    }

    static string InspectTabs(Layout start, ref Layout state, string[] categories, ref bool limited)
    {
        var inner = state.inner;
        if (inner == null || !categories.Contains(state.top.labels[state.top.active])) return null;
        var before = state;
        bool away = start.top.active != state.top.active;
        // Reserve one move to undo this detour and another if we left
        // the original category. A failed rollback ends the entire search.
        int reserve = away ? 2 : 1;
        string problem = null;
        int category = Array.IndexOf(Categories(),state.top.labels[state.top.active]) + 1;
        var order = SearchOrder(RelatedTabs(state), preferredCategory == category ? preferredTab : 0);
        foreach (var name in order) {
            int index = inner.labels.IndexOf(name);
            if (index < 0) continue;
            if (index != inner.labels.LastIndexOf(name)) { problem = "ambiguous"; break; }
            if (index == inner.active) continue;
            string origin = inner.labels[inner.active];
            if (!Sheets.Returnable.Contains(origin) || inner.labels.Count(x => x == origin) != 1) break;
            if (remaining <= reserve) { limited = true; break; }
            state = ChangeTab(state,true,index,"inspect");
            if (state.Ambiguous) { problem = "ambiguous"; break; }
            if (state.Complete) return FoundControl(state);
        }
        if (state.inner.active != inner.active) {
            state = ChangeTab(state,true,inner.active,"back");
            Require(before.Same(state),"changed");
        }
        return problem == null ? null : Miss(start,state,problem);
    }

    static string DiscoverTabs()
    {
        evidenceNames = controlOnly ? controlNames : new[] { TopicCaptions() };
        var start = ReadLayout(age.ElapsedMilliseconds + 1300);
        var state = start;
        bool limited = false;
        var visited = new HashSet<int> { start.top.active };
        var categories = SearchOrder(Categories(), preferredCategory);
        for (;;) {
            Check();
            var matches = new List<Tuple<Sheet,int>>();
            foreach (var strip in new[] { state.top, state.inner }) {
                if (controlOnly || strip == null) continue;
                for (int n = 0; n < strip.pages.Count; ++n)
                    if (wanted.Contains(strip.labels[n])) matches.Add(Tuple.Create(strip,n));
            }
            if (matches.Count > 1) return Miss(start,state,"ambiguous");
            if (matches.Count == 1) {
                var match = matches[0];
                bool nested = match.Item1 == state.inner;
                int index = match.Item2;
                if (index == match.Item1.active) {
                    Pause(55);
                    Require(state.Same(ReadLayout()),"changed");
                    return FoundPage(state,visited.Count == 1 ? "present" : "reached");
                }
                var after = ChangeTab(state,nested,index,"select");
                if (!nested && after.inner != null) Require(!after.inner.labels.Any(wanted.Contains),"changed");
                return FoundPage(after,"opened");
            }
            if (state.Ambiguous) return Miss(start,state,"ambiguous");
            if (state.Complete) return FoundControl(state);
            string result = InspectTabs(start,ref state,categories,ref limited);
            if (result != null) return result;
            int next = -1;
            foreach (string name in categories) {
                int i = state.top.labels.IndexOf(name);
                if (i < 0 || visited.Contains(i)) continue;
                if (state.top.labels.LastIndexOf(name) != i) return Miss(start,state,"ambiguous");
                next = i;
                break;
            }
            if (next < 0) return Miss(start,state,limited ? "limit" : "missing");
            if (remaining < 2) return Miss(start,state,"limit");
            // Exploration must be reversible without visiting any private
            // category. A direct request above never needs a return action.
            Require(Sheets.Returnable.Contains(start.top.labels[start.top.active]));
            Require(visited.Add(next));
            state = ChangeTab(state,false,next,"visit");
        }
    }
}
