// Read-only inspection of the result page from this request. Page text,
// arbitrary URLs and web controls never become executable instructions.
using System;
using System.Collections.Generic;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class BrowserNav
{
    sealed class ResultSelector
    {
        public readonly string kind, words, prefix;
        public readonly int rank;
        public HashSet<string> visited;
        public bool lastHop;
        public string heading;

        public ResultSelector(string type, string value, string guidePrefix = null)
        {
            kind = type;
            prefix = guidePrefix;
            if (value[0] == '~') {
                string term = Encoding.ASCII.GetString(Convert.FromBase64String(value.Substring(1)));
                Require(term.Length >= 2 && term.Length <= 64 &&
                        Regex.IsMatch(term, @"\A[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){0,8}\z"));
                words = Words(term);
            } else rank = int.Parse(value);
        }
    }

    sealed class SearchMatch
    {
        public string key, order, heading;
        public int score;
        public AutomationElement anchor;
    }

    static readonly Regex VideoAddress = new Regex(
        @"\Ahttps://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})(?:&pp=[A-Za-z0-9_%=-]{1,256})?\z");
    static readonly Regex QuestionAddress = new Regex(
        @"\Ahttps://stackoverflow\.com/questions/([1-9][0-9]{0,9})(?:/[a-z0-9-]{1,220})?/?\z");

    // Do not include frames, nested documents or editable containers in the ranking.
    static bool UnderDocument(AutomationElement node, AutomationElement doc)
    {
        for (int i = 0; i < 32; ++i) {
            node = TreeWalker.ControlViewWalker.GetParent(node);
            if (node == null) return false;
            var c = node.Current;
            if (c.ProcessId != pid || c.IsPassword || !c.IsEnabled || c.IsOffscreen ||
                c.ControlType == ControlType.Edit || c.ControlType == ControlType.ComboBox) return false;
            if (c.ControlType == ControlType.Document) return Automation.Compare(node, doc);
        }
        return false;
    }

    static SearchMatch ResultAt(AutomationElement doc, ResultSelector selection)
    {
        Check();
        var bounds = doc.Current.BoundingRectangle;
        Require(!bounds.IsEmpty && bounds.Width > 0 && bounds.Height > 0);
        var conditions = new List<Condition> {
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Hyperlink),
            new PropertyCondition(AutomationElement.ProcessIdProperty, pid),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false),
            new PropertyCondition(AutomationElement.IsOffscreenProperty, false),
            new PropertyCondition(AutomationElement.IsEnabledProperty, true)
        };
        if (selection.kind == "video") {
            conditions.Add(new OrCondition(
                new PropertyCondition(AutomationElement.AutomationIdProperty, "video-title"),
                new PropertyCondition(AutomationElement.AutomationIdProperty, "video-title-link")));
        }
        var links = doc.FindAll(TreeScope.Descendants, new AndCondition(conditions.ToArray()));
        Require(links.Count <= 160);
        var ids = new HashSet<string>();
        var order = new List<string>();
        SearchMatch selected = null;
        bool tied = false;
        foreach (AutomationElement link in links) {
            Check();
            var c = link.Current;
            var box = c.BoundingRectangle;
            object value;
            if (c.IsPassword || !c.IsEnabled || c.IsOffscreen || c.ProcessId != pid ||
                c.ControlType != ControlType.Hyperlink || box.IsEmpty || box.Width < 8 || box.Height < 8 ||
                !bounds.Contains(box.Left + box.Width/2, box.Top + box.Height/2) ||
                !link.TryGetCurrentPattern(ValuePattern.Pattern, out value)) continue;
            var pattern = ((ValuePattern)value).Current;
            if (!pattern.IsReadOnly || !UnderDocument(link, doc) || link.Current.IsPassword) continue;
            string href = pattern.Value;
            if (String.IsNullOrEmpty(href) || href.Length > 512) continue;
            string id;
            if (selection.prefix != null) {
                id = GuidePath(selection.prefix, href);
                if (id == null || ((selection.kind == "scoped" || selection.kind == "seek") && PrivateGuidePath.IsMatch(id))) continue;
            } else {
                var match = (selection.kind == "video" ? VideoAddress : QuestionAddress).Match(href);
                if (!match.Success) continue;
                id = match.Groups[1].Value;
            }
            if (selection.words != null) {
                Require(!link.Current.IsPassword);
                string title = link.Current.Name;
                if (String.IsNullOrEmpty(title) || title.Length > 512) continue;
                string normalized = Words(title);
                if (selection.kind == "seek") {
                    if (selection.visited.Contains(href)) continue;
                    string heading;
                    int score = GuideRelevance(selection.words, normalized, selection.lastHop, out heading);
                    if (score == 0 || (selected != null && score < selected.score)) continue;
                    if (selected != null && score == selected.score) {
                        if (selected.key != id) tied = true;
                        continue;
                    }
                    tied = false;
                    selected = new SearchMatch { key = id, order = RuntimeKey(link) + ":" + id + ":" + Digest(title),
                                                 score = score, heading = heading, anchor = link };
                    continue;
                }
                if (selection.kind == "scoped" ?
                    !String.Equals(normalized, selection.words, StringComparison.OrdinalIgnoreCase) :
                    normalized.IndexOf(selection.words, StringComparison.OrdinalIgnoreCase) < 0) continue;
                if (ids.Add(id)) {
                    if (selected != null) return new SearchMatch(); // Ambiguous across distinct content IDs.
                    selected = new SearchMatch { key = id, order = RuntimeKey(link) + ":" + id + ":" + Digest(title),
                                                 anchor = link };
                }
                continue;
            }
            if (!ids.Add(id)) continue;
            order.Add(RuntimeKey(link) + ":" + id);
            if (ids.Count == selection.rank)
                return new SearchMatch { key = id, order = String.Join("|", order), anchor = link };
        }
        return tied ? new SearchMatch() : selected;
    }

    static SearchMatch CheckResult(VisitStrip tabs, AutomationElement doc, Uri expected, ResultSelector selection)
    {
        Require(VisitTabs().Same(tabs));
        var visible = VisibleDocument();
        bool exact = selection.prefix != null;
        Require(visible != null && Automation.Compare(doc, visible) && MatchesPage(expected, visible, exact));
        var hit = ResultAt(visible, selection);
        Require(MatchesPage(expected, visible, exact) && VisitTabs().Same(tabs));
        return hit;
    }

    static string FollowResult(VisitStrip tabs, AutomationElement doc, Uri expected, ResultSelector selection)
    {
        Console.WriteLine("results");
        Console.Out.Flush();
        if (Console.ReadLine() != "find") return "stopped";
        Uri target;
        var result = ConfirmLink(tabs, doc, expected, selection, null, out target);
        if (result != "stable") return result;
        VisitStrip opened;
        AutomationElement page;
        return ObserveVisit(tabs, target, out opened, out page) ? "opened" : "unverified";
    }

    static string ConfirmLink(VisitStrip tabs, AutomationElement doc, Uri expected, ResultSelector selection,
                              HashSet<string> visited, out Uri target)
    {
        target = null;
        var deadline = timer.ElapsedMilliseconds + 4600;
        SearchMatch prior = null;
        while (timer.ElapsedMilliseconds < deadline) {
            var hit = CheckResult(tabs, doc, expected, selection);
            if (hit != null && hit.key == null) return "ambiguous";
            if (hit != null && prior != null && hit.order == prior.order) {
                Check();
                if (visited != null && visited.Contains(selection.prefix + hit.key)) return "missing";
                PointAt(hit.anchor, selection.prefix != null ? "Guide link" :
                    selection.kind == "video" ? "Video" : "Question");
                selection.heading = hit.heading;
                bool branch = selection.kind == "seek" && hit.score < 3;
                Console.WriteLine((branch ? "branch " : "candidate ") + hit.key);
                Console.Out.Flush();
                string command = Console.ReadLine();
                if (command == null || command.Length > 1024 || !command.StartsWith("check ", StringComparison.Ordinal))
                    return "stopped";
                target = new Uri(command.Substring(6), UriKind.Absolute);
                if (selection.prefix != null && target.OriginalString != selection.prefix + hit.key) return "changed";
                var final = CheckResult(tabs, doc, expected, selection);
                if (final == null || final.order != hit.order) return "changed";
                Check();
                Console.WriteLine("stable");
                Console.Out.Flush();
                if (Console.ReadLine() != "observe") return "stopped";
                return "stable";
            }
            prior = hit;
            Require(!cancel.WaitOne(170));
        }
        return "missing";
    }
}
