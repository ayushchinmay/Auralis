// Select one native browser tab. Never traverse a web document or echo its title.
using System;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class BrowserNav
{
    sealed class TabView
    {
        public AutomationElement[] tabs;
        public string[] labels;
        public string order;
        public int selected;

        public string Stamp(int before, int after)
        {
            // Bind undo to the same strip, order and the two titles in this switch.
            return Digest(order + "|" + before + "|" + after + "|" +
                          Digest(labels[before]) + "|" + Digest(labels[after]));
        }
    }

    static AutomationElement Part(AutomationElement parent, ControlType type, params string[] classes)
    {
        Check();
        var child = Children(parent).Single(n => n.Cached.ControlType == type && classes.Contains(n.Cached.ClassName));
        Require(child.Cached.ProcessId == pid && !child.Cached.IsPassword &&
                !child.Cached.IsOffscreen && child.Cached.IsEnabled);
        return child;
    }

    static AutomationElement BrowserView()
    {
        // Follow the native frame down to its tab strip. Descendant queries can
        // mistake ARIA tablists in pages, iframes or sidebars for real tabs.
        var node = AutomationElement.FromHandle(root);
        node = Part(node, ControlType.Pane, "BrowserRootView");
        node = Part(node, ControlType.Pane, "NonClientView");
        node = Part(node, ControlType.Pane, edge ? "EdgeBrowserFrameViewWin" : "BrowserFrameViewWin");
        return Part(node, ControlType.Pane, "BrowserView");
    }

    static AutomationElement Strip()
    {
        var node = BrowserView();
        node = edge ? Part(node, ControlType.Tab, "EdgeTabStripRegionView") :
            Part(node, ControlType.Pane, "HorizontalTabStripRegionViewOld", "HorizontalTabStripRegionView");
        node = Part(node, ControlType.Pane, edge ? "EdgeTabStrip" : "TabStrip");
        return Part(node, ControlType.Tab, edge ? "EdgeTabContainerImpl" : "TabContainer");
    }

    static string RuntimeKey(AutomationElement node)
    {
        return String.Join(",", node.GetRuntimeId());
    }

    // Chromium can append a memory counter to a reactivated tab's UIA name.
    static string WithoutMemoryUsage(string name)
    {
        return Regex.Replace(name, @" - Memory usage - [0-9]{1,4}(?:[.,][0-9]{1,2})? [KMG]B\z", "");
    }

    static string TabLabel(string name)
    {
        return WithoutMemoryUsage(name);
    }

    static TabView ReadStrip()
    {
        Check();
        var title = Title(root);
        Require(title.Length > 0 && !Regex.IsMatch(title, @"\b(InPrivate|Incognito|Guest)\b", RegexOptions.IgnoreCase)
                && Windows(true).Count == 0);
        var strip = Strip();
        var cache = new CacheRequest();
        foreach (var key in new[] {AutomationElement.ProcessIdProperty, AutomationElement.ClassNameProperty,
                AutomationElement.ControlTypeProperty, AutomationElement.IsPasswordProperty, AutomationElement.NameProperty,
                AutomationElement.IsEnabledProperty, AutomationElement.IsOffscreenProperty,
                SelectionItemPattern.IsSelectedProperty}) cache.Add(key);
        AutomationElement[] items;
        using (cache.Activate()) {
            items = strip.FindAll(TreeScope.Children, Automation.ControlViewCondition).Cast<AutomationElement>().ToArray();
        }
        Require(items.Length > 0 && items.Length <= 104);
        var tabs = items.Where(n => n.Cached.ControlType == ControlType.TabItem).ToArray();
        Require(tabs.Length > 0 && tabs.Length <= 100);
        // Decline unrecognized layouts such as grouped or hidden tabs.
        Require(items.All(n => (n.Cached.ControlType == ControlType.TabItem ||
                     (edge && n.Cached.ControlType == ControlType.Pane && n.Cached.ClassName == "ScrollView")) &&
                     n.Cached.ProcessId == pid && !n.Cached.IsPassword));
        Require(tabs.All(n => n.Cached.ClassName == (edge ? "EdgeTab" : "Tab") && n.Cached.IsEnabled &&
                     !n.Cached.IsOffscreen && !String.IsNullOrWhiteSpace(n.Cached.Name) && n.Cached.Name.Length <= 2048));
        var ids = tabs.Select(RuntimeKey).ToArray();
        Require(ids.Distinct().Count() == ids.Length);
        int current = Enumerable.Range(0, tabs.Length).Single(i =>
            (bool)tabs[i].GetCachedPropertyValue(SelectionItemPattern.IsSelectedProperty, true));
        // Chromium exposes selected items through SelectionItem even when
        // the parent SelectionPattern returns an empty collection.
        var selected = ((SelectionItemPattern)tabs[current].GetCurrentPattern(SelectionItemPattern.Pattern)).Current;
        Require(selected.IsSelected && Automation.Compare(selected.SelectionContainer, strip));
        return new TabView { tabs = tabs, selected = current, labels = tabs.Select(n => TabLabel(n.Cached.Name)).ToArray(),
            order = pid + "|" + root + "|" + RuntimeKey(strip) + "|" + String.Join(";", ids) };
    }

    static string Words(string text)
    {
        return " " + Regex.Replace(text, @"[^\p{L}\p{M}\p{Nd}]+", " ").Trim() + " ";
    }

    static int[] MatchingTabs(TabView view, string term)
    {
        return Enumerable.Range(0, view.tabs.Length).Where(i =>
            Words(view.labels[i]).IndexOf(term, StringComparison.OrdinalIgnoreCase) >= 0).ToArray();
    }

    // Website reuse requires a unique title and a separately verified address.
    static int MatchTab(TabView view, string term)
    {
        return ChooseMatch(MatchingTabs(view, term), view.selected, null);
    }

    static int ChooseMatch(int[] matches, int active, string position)
    {
        if (matches.Length == 0) return -1;
        if (position == null) return matches.Length == 1 ? matches[0] : -2;
        if (position == "last") return matches.Last();
        if (position == "next") return matches.Where(i => i > active).DefaultIfEmpty(matches.First()).First();
        if (position == "previous") return matches.Where(i => i < active).DefaultIfEmpty(matches.Last()).Last();
        int index = Array.IndexOf(new[] { "first", "second", "third", "fourth", "fifth" }, position);
        Require(index >= 0);
        return index < matches.Length ? matches[index] : -1;
    }

    static bool StableMatches(TabView prior, TabView current, string term, int[] matches)
    {
        return matches.SequenceEqual(MatchingTabs(current, term)) &&
            matches.All(i => prior.labels[i] == current.labels[i]);
    }

    static string SwitchTab(string[] supplied = null, Action<TabView> selected = null)
    {
        string[] args = supplied ?? Console.ReadLine().Split(' ');
        if (selected != null) Require(args[0] == "match" || args[0] == "ordered");
        bool undo = args[0] == "undo";
        bool ordered = args[0] == "ordered" && supplied == null;
        int[] matches = null;
        string term = null;
        int destination = -1, from = -1;
        if (undo) {
            Require(args.Length == 4 && Regex.IsMatch(args[3], @"\A[a-f0-9]{64}\z"));
            destination = Int32.Parse(args[1]);
            from = Int32.Parse(args[2]);
        } else {
            Require(ordered ? args.Length == 3 : (args[0] == "match" || args[0] == "probe") && args.Length == 2);
            Require(args.Last().Length <= 320);
            string query = new UTF8Encoding(false, true).GetString(Convert.FromBase64String(args.Last()));
            term = Words(query);
            Require(query.Length <= 80 && term.Length >= 4 && !query.Any(Char.IsControl));
        }
        var prior = ReadStrip();
        if (undo) {
            if (prior.selected != from || destination < 0 || destination >= prior.tabs.Length || destination == from ||
                    prior.Stamp(destination, from) != args[3]) return "stale";
        } else {
            from = prior.selected;
            matches = MatchingTabs(prior, term);
            destination = ChooseMatch(matches, from, ordered ? args[1] : null);
            if (destination < 0) return destination == -1 ? "missing" : "ambiguous";
            if (args[0] == "probe") return "found";
        }

        // The parent verifies the request and focus only after a unique match.
        Console.WriteLine(supplied == null ? "ready" : "reuse");
        Console.Out.Flush();
        if (Console.ReadLine() != "select") return "stopped";
        Check();
        var item = prior.tabs[destination];
        if (from != destination) PointAt(item, undo ? "Return to tab" : "Switch tab");
        var live = ReadStrip();
        if (live.order != prior.order || live.selected != from || live.labels[from] != prior.labels[from] ||
            live.labels[destination] != prior.labels[destination] || (!undo && !StableMatches(prior, live, term, matches)))
            return "stale";
        if (from == destination) {
            if (selected != null) selected(live);
            return "present";
        }
        var pattern = (SelectionItemPattern)item.GetCurrentPattern(SelectionItemPattern.Pattern);
        Require(!pattern.Current.IsSelected && item.Current.ProcessId == pid && !item.Current.IsPassword &&
                item.Current.IsEnabled && !item.Current.IsOffscreen && TabLabel(item.Current.Name) == prior.labels[destination] &&
                Windows(true).Count == 0);
        stage = "verify";
        Check();
        pattern.Select();
        var until = timer.ElapsedMilliseconds + 1600;
        // Edge can briefly display an owned popup during the switch.
        // Wait for it to disappear. Never select again or dismiss a popup.
        do {
            Check();
            if (Windows(true).Count == 0) {
                TabView after;
                try { after = ReadStrip(); }
                catch (ElementNotAvailableException) { after = null; }
                catch (InvalidOperationException) { after = null; }
                if (after != null) {
                    if (after.order != prior.order || after.labels[destination] != prior.labels[destination] ||
                        after.labels[from] != prior.labels[from] || (!undo && !StableMatches(prior, after, term, matches)))
                        return "uncertain";
                    if (after.selected == destination && Windows(true).Count == 0) {
                        Check();
                        if (selected != null) selected(after);
                        return undo ? "undone" : "opened " + from + " " + destination + " " + after.Stamp(from, destination);
                    }
                    if (after.selected != from && after.selected != destination) return "uncertain";
                }
            }
            Require(!cancel.WaitOne(25));
        } while (timer.ElapsedMilliseconds < until);
        return "uncertain";
    }
}
