// Discover a page in a picked settings dialog with one category strip
// and at most one nested strip. Select tabs only. Never invoke controls.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Automation;

static partial class TreeNav
{
    static class Sheets
    {
        public static readonly Condition Settings = new OrCondition(
            new[] { "settings", "preferences", "options", "application settings", "application preferences",
                    "application options", "program settings", "program options", "settings categories",
                    "preferences categories", "settings pages" }
            .Select(s => (Condition)new PropertyCondition(AutomationElement.NameProperty,s,
                PropertyConditionFlags.IgnoreCase)).ToArray());

        public static readonly string[] Returnable = ("general|overview|preferences|settings|options|display|" +
            "appearance|audio|sound|devices|playback|recording|hardware|input|editor|drawing|interface|keyboard|" +
            "controls|advanced|tools|graphics|video|performance|personalization|fonts|units|colors|colours|" +
            "themes|language|layout|mouse|keyboard shortcuts|hotkeys|grid|snapping|midi|interface language").Split('|');
    }

    sealed class Sheet
    {
        public string path;
        public int active;
        public readonly List<AutomationElement> pages = new List<AutomationElement>();
        public readonly List<string> keys = new List<string>();
        public readonly List<string> labels = new List<string>();
        public readonly List<SelectionItemPattern> selectors = new List<SelectionItemPattern>();

        public bool Same(Sheet other, bool selection = true)
        {
            return other != null && path == other.path && (!selection || active == other.active) &&
                   keys.SequenceEqual(other.keys) && labels.SequenceEqual(other.labels);
        }
    }

    // Never descend into the controls of an unselected page, an edit,
    // a document, an embedded window or a second navigation system.
    static Sheet FindSheet(AutomationElement parent, bool outer)
    {
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(parent);
        int capacity = 180;
        AutomationElement tabs = null;
        while (queue.Count != 0) {
            Check();
            var children = queue.Dequeue().FindAll(TreeScope.Children,Automation.ControlViewCondition);
            capacity -= children.Count;
            Require(capacity >= 0);
            foreach (AutomationElement item in children) {
                var role = item.Current.ControlType;
                Require(role != ControlType.Tree,"changed");
                if (role == ControlType.Tab) {
                    Require(tabs == null,"ambiguous");
                    tabs = item;
                } else if (role != ControlType.TabItem && Container(role) && Safe(item)) queue.Enqueue(item);
            }
        }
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
        if (outer) Require(tabs.FindFirst(TreeScope.Element,Sheets.Settings) != null ||
                           parent.FindFirst(TreeScope.Element,Sheets.Settings) != null);
        var sheet = new Sheet { path = String.Join("|",chain), active = -1 };
        var selection = ((SelectionPattern)tabs.GetCurrentPattern(SelectionPattern.Pattern)).Current;
        var selectedPages = selection.GetSelection();
        Require(!selection.CanSelectMultiple && selectedPages.Length == 1);
        var headers = tabs.FindAll(TreeScope.Children,Automation.ControlViewCondition);
        Require(headers.Count > 0 && headers.Count <= 24);
        foreach (AutomationElement page in headers) {
            Check();
            Require(page.Current.ControlType == ControlType.TabItem && Safe(page) && DirectChild(tabs,page));
            var selector = (SelectionItemPattern)page.GetCurrentPattern(SelectionItemPattern.Pattern);
            var container = selector.Current.SelectionContainer;
            Require(container != null && Automation.Compare(container,tabs));
            bool current = selector.Current.IsSelected;
            Require(current == Automation.Compare(selectedPages[0],page));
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
        return sheet;
    }

    sealed class Layout
    {
        public Sheet top, inner;
        public string[] evidence;
        public Rectangle box;

        public bool Same(Layout other)
        {
            return top.Same(other.top) && (inner == null ? other.inner == null : inner.Same(other.inner)) &&
                   evidence.SequenceEqual(other.evidence) && box == other.box;
        }
    }

    // A question by purpose may refer to a setting rather than a page
    // title. Only test labels of passive selectors. Never read a value,
    // inspect an edit or match a button that could perform an action.
    static string[] Evidence(Sheet strip, out Rectangle box)
    {
        box = Rectangle.Empty;
        if (wanted.Length < 2 || SensitiveBranch.IsMatch(strip.labels[strip.active])) return new string[0];
        var condition = new OrCondition(wanted.Select(s => (Condition)new PropertyCondition(
            AutomationElement.NameProperty,s,PropertyConditionFlags.IgnoreCase)).ToArray());
        var result = new List<string>();
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(strip.pages[strip.active]);
        int capacity = 160;
        while (queue.Count > 0) {
            Check();
            var parent = queue.Dequeue();
            var children = parent.FindAll(TreeScope.Children,Automation.ControlViewCondition);
            capacity -= children.Count;
            Require(capacity >= 0);
            foreach (AutomationElement child in children) {
                var type = child.Current.ControlType;
                bool group = type == ControlType.Pane || type == ControlType.Group || type == ControlType.Custom;
                if (!group && type != ControlType.Slider && type != ControlType.ComboBox &&
                    type != ControlType.CheckBox && type != ControlType.RadioButton) continue;
                if (!Safe(child) || !DirectChild(parent,child)) continue;
                if (group) queue.Enqueue(child);
                else if (child.FindFirst(TreeScope.Element,condition) != null) {
                    var r = child.Current.BoundingRectangle;
                    if (!r.IsEmpty && r.Width > 0 && r.Height > 0) {
                        result.Add(Id(parent) + "|" + Id(child) + "|" + type.Id);
                        box = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
                    }
                }
            }
        }
        return result.ToArray();
    }

    static Layout ReadLayout()
    {
        Check();
        app.Refresh();
        Require(!kicad && app.StartTime.Ticks == started);
        var root = AutomationElement.FromHandle(window);
        Require(root.Current.ControlType == ControlType.Window && Safe(root));
        var top = FindSheet(root,true);
        Require(top != null);
        Require(!SensitiveBranch.IsMatch(top.labels[top.active]));
        var inner = FindSheet(top.pages[top.active],false);
        Rectangle box;
        var evidence = Evidence(inner ?? top,out box);
        Check();
        return new Layout { top = top, inner = inner, evidence = evidence, box = box };
    }

    static void Pause(int ms)
    {
        Require(!stop.WaitOne(ms),"interrupted");
        Check();
    }

    static Layout ChangeTab(Layout prior, bool nested, int index, string move)
    {
        bool visiting = move == "visit";
        Require(remaining > (visiting ? 1 : 0),"limit");
        var strip = nested ? prior.inner : prior.top;
        Require(strip.active != index);
        var r = strip.pages[index].Current.BoundingRectangle;
        Require(!r.IsEmpty && r.Width >= 2 && r.Height >= 2);
        var box = new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height);
        PointAt(new Target(box,null,false,true),visiting ? "Check category" :
                move == "return" ? "Return to start" : "Open page");
        Console.WriteLine(move + " " + (budget - remaining + 1));
        Console.Out.Flush();
        Require(Console.ReadLine() == "go","interrupted");
        failure = "changed";
        var fresh = ReadLayout();
        Require(prior.Same(fresh));
        var tab = nested ? fresh.inner : fresh.top;
        Require(tab.pages[index].Current.BoundingRectangle == r);
        Check();
        pending = true;
        tab.selectors[index].Select();
        --remaining;
        long deadline = age.ElapsedMilliseconds + 1300;
        do {
            Pause(25);
            var after = ReadLayout();
            Require(prior.top.Same(after.top,nested) && (!nested || strip.Same(after.inner,false)));
            var result = nested ? after.inner : after.top;
            if (result.active == index) {
                // Allow lazy categories to create their tab control.
                if (visiting && after.inner == null) {
                    Pause(300);
                    after = ReadLayout();
                    Require(prior.top.Same(after.top,false) && after.top.active == index);
                }
                Pause(65);
                var stable = ReadLayout();
                Require(after.Same(stable));
                pending = false;
                return stable;
            }
            Require(result.active == strip.active);
        } while (age.ElapsedMilliseconds < deadline);
        throw new TimeoutException();
    }

    static string Miss(Layout start, Layout state, string reason)
    {
        if (state.top.active == start.top.active) return reason;
        var restored = ChangeTab(state,false,start.top.active,"return");
        Require(start.Same(restored),"changed");
        return "returned_" + reason;
    }

    static string DiscoverTabs()
    {
        var start = ReadLayout();
        var state = start;
        var visited = new HashSet<int> { start.top.active };
        var categories = Categories();
        for (;;) {
            Check();
            var matches = new List<Tuple<Sheet,int>>();
            foreach (var strip in new[] { state.top, state.inner }) {
                if (strip == null) continue;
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
                    return visited.Count == 1 ? "present" : "reached";
                }
                var after = ChangeTab(state,nested,index,"select");
                if (!nested && after.inner != null) Require(!after.inner.labels.Any(wanted.Contains),"changed");
                return "opened";
            }
            if (state.evidence.Length > 1) return Miss(start,state,"ambiguous");
            if (state.evidence.Length == 1) {
                Pause(55);
                Require(state.Same(ReadLayout()),"changed");
                // Only the reviewed public topic is drawn. The selector's
                // displayed value and actual accessible label stay private.
                string caption = Char.ToUpperInvariant(wanted[0][0]) + wanted[0].Substring(1);
                if (PointAt(new Target(state.box,null,true,true),caption,"ring")) {
                    Pause(380);
                    Require(state.Same(ReadLayout()),"changed");
                }
                return visited.Count == 1 ? "present" : "reached";
            }
            int next = -1;
            foreach (string name in categories) {
                int i = state.top.labels.IndexOf(name);
                if (i < 0 || visited.Contains(i)) continue;
                if (state.top.labels.LastIndexOf(name) != i) return Miss(start,state,"ambiguous");
                next = i;
                break;
            }
            if (next < 0) return Miss(start,state,"missing");
            if (remaining < 2) return Miss(start,state,"limit");
            // Exploration must be reversible without visiting any private
            // category. A direct request above never needs a return action.
            Require(Sheets.Returnable.Contains(start.top.labels[start.top.active]));
            Require(visited.Add(next));
            state = ChangeTab(state,false,next,"visit");
        }
    }
}
