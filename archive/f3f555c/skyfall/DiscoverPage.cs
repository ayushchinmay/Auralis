// A request gives possible page names. The current tree supplies the path.
// No discovered labels, IDs or values cross the helper boundary.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class TreeNav
{
    static string[] wanted;
    static bool controlOnly;
    static int budget;
    static readonly Regex SensitiveBranch = new Regex(
        @"\b(?:passwords?|passcodes?|accounts?|credentials?|secrets?|tokens?|security|permissions?|private|wallets?|payments?|banking|authentication)\b");

    // Only these public categories are eligible for exploratory expansion.
    // A visible target can also have unfamiliar, already expanded parents.
    static string[] Categories()
    {
        if (controlOnly) return ControlCategories();
        string groups = "";
        foreach (var topic in wanted) {
            if (Regex.IsMatch(topic,@"\b(?:units|measurement|dimensions|rulers|grid|scale|snapping|routing)\b"))
                groups = "display|general|editor|drawing|interface|tools";
            else if (Regex.IsMatch(topic,@"\b(?:appearance|font|fonts|colors|colours|theme|themes|text|style|styles|contrast)\b"))
                groups = "appearance|display|interface|editor|tools|personalization";
            else if (Regex.IsMatch(topic,@"\b(?:audio|channels|recording|mixer|playback|sound|midi|latency|devices|outputs|inputs|sample|buffer)\b"))
                groups = "audio|sound|devices|playback|recording|hardware";
            else if (Regex.IsMatch(topic,@"\b(?:mouse|keyboard|hotkeys|shortcuts|bindings|keybindings|touchpad|gestures|input)\b"))
                groups = "keyboard|input|controls|interface|editor|general|tools";
            else if (Regex.IsMatch(topic,@"\b(?:graphics|quality|rendering|resolution|performance|video|animation|acceleration|frame|vsync)\b"))
                groups = "graphics|video|display|performance|advanced";
            else if (Regex.IsMatch(topic,@"\b(?:language|languages|layout|panels|interface|workspace|accessibility)\b"))
                groups = "general|interface|appearance|display|editor";
            if (groups.Length > 0) break;
        }
        if (groups.Length == 0) return new string[0];
        return ("preferences|settings|options|" + groups).Split('|').Except(wanted).ToArray();
    }

    static AutomationElementCollection Matches(AutomationElement tree,string[] names)
    {
        Check();
        var queries = names.Select(s => (Condition)new PropertyCondition(
            AutomationElement.NameProperty,s,PropertyConditionFlags.IgnoreCase)).ToArray();
        var nodes = tree.FindAll(TreeScope.Descendants,new AndCondition(Filters.Items,
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),
            queries.Length == 1 ? queries[0] : new OrCondition(queries)));
        Check();
        Require(nodes.Count <= 64);
        return nodes;
    }

    // Bind the ancestry only after filtering by exact final label. Child()
    // separately rechecks every parent, sibling count, role and runtime ID.
    static void Bind(AutomationElement tree,AutomationElement hit,bool category)
    {
        var path = new List<string>();
        var bindings = new List<string>();
        for (var node = hit; !Automation.Compare(node,tree); ) {
            Check();
            Require(path.Count < (category ? 4 : 5) && node.Current.ControlType == ControlType.TreeItem &&
                    Safe(node) && node.FindFirst(TreeScope.Children,Filters.UnsafeHeader) == null);
            var parent = TreeWalker.ControlViewWalker.GetParent(node);
            Require(parent != null && DirectChild(parent,node));
            string name = node.Current.Name.ToLowerInvariant(), id = Id(node);
            Require(!bindings.Contains(id) && name.Length <= 64 && !SensitiveBranch.IsMatch(name) &&
                    Regex.IsMatch(name,@"\A[a-z0-9][a-z0-9 &()/-]*\z"));
            path.Add(name);
            bindings.Add(id);
            node = parent;
        }
        Require(path.Count > 0 && (category ? Categories() : wanted).Contains(path[0]));
        path.Reverse();
        bindings.Reverse();
        if (category) {
            // Force the category through Read's expand-only path. No
            // selection or assumption that its children have loaded yet.
            path.Add(wanted[0]);
            bindings.Add(null);
        }
        labels = path.ToArray();
        ids = bindings.ToArray();
    }

    static AutomationElement Unique(AutomationElement tree)
    {
        var hits = Matches(tree,wanted);
        Require(hits.Count <= 1,"ambiguous");
        return hits.Count == 0 ? null : hits[0];
    }

    static void ConfirmSearch(bool selecting)
    {
        var tree = Tree();
        if (kicad) {
            var path = FindClassicPath(tree,wanted);
            Require(path != null && path.SequenceEqual(labels) && classicBindings.SequenceEqual(ids),"changed");
            return;
        }
        var hit = Unique(tree);
        if (selecting) Require(hit != null && Id(hit) == ids.Last() && Safe(hit),"changed");
        else Require(hit == null,"changed");
    }

    static AutomationElement NextCategory(AutomationElement tree,string[] categories,string parent,out bool related)
    {
        related = false;
        if (categories.Length == 0) return null;
        int best = categories.Length;
        AutomationElement candidate = null;
        foreach (AutomationElement item in Matches(tree,categories)) {
            Check();
            object pattern;
            if (!Safe(item) || !item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern) ||
                ((ExpandCollapsePattern)pattern).Current.ExpandCollapseState != ExpandCollapseState.Collapsed)
                continue;
            int rank = Array.IndexOf(categories,item.Current.Name.ToLowerInvariant());
            if (rank < 0) continue;
            if (parent != null) {
                var branch = TreeWalker.ControlViewWalker.GetParent(item);
                if (branch != null && Id(branch) == parent) rank -= categories.Length;
            }
            if (rank < best) {
                candidate = item;
                best = rank;
                related = rank < 0;
            }
        }
        return candidate;
    }

    static string Discover()
    {
        wanted = labels;
        budget = remaining;
        Require(wanted.Distinct().Count() == wanted.Length);
        if (controlOnly) {
            Require(wanted.Length <= 2 && !wanted.Any(s => SensitiveBranch.IsMatch(s)));
            Require(preferredCategory <= ControlCategories().Length);
            // A matching page name is not evidence of a matching control.
            return DiscoverTabs();
        }
        var tree = Tree(true);
        if (tree == null || (!kicad && wanted.Length > 1 &&
            tree.FindFirst(TreeScope.Element,Sheets.Sidebar) != null)) return DiscoverTabs();
        if (kicad) {
            labels = FindClassicPath(tree,wanted);
            Require(labels != null,"missing");
            ids = classicBindings;
            return Follow();
        }
        string[] categories = Categories();
        var visited = new HashSet<string>();
        long settle = 0;
        string lastParent = null;
        for (;;) {
            Check();
            var hit = Unique(tree);
            if (hit != null) {
                Bind(tree,hit,false);
                return Follow();
            }
            // Prefer newly revealed children to another root-level branch.
            // Wait for lazy content only if there is no useful child yet.
            bool related;
            var next = NextCategory(tree,categories,lastParent,out related);
            if (age.ElapsedMilliseconds < settle && !related) {
                Require(!stop.WaitOne(55),"interrupted");
                tree = Tree();
                continue;
            }
            if (next == null) return "missing";
            if (remaining <= 1) return "limit";
            Require(visited.Add(Id(next)),"changed");
            Bind(tree,next,true);
            int level = labels.Length-2;
            var target = Read(level);
            Require(target != null && !target.selecting && !target.done,"changed");
            lastParent = ids[level];
            Move(target,level);
            settle = age.ElapsedMilliseconds + 340;
            tree = Tree();
        }
    }
}
