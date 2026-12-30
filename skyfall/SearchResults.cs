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
        public GuideTopic topic;
        public int remaining;
        public SearchMatch alternate, required;
        public string sourceTitle, sourceTab, mismatch;
        public string heading;

        public ResultSelector Excluding(string address)
        {
            var other = (ResultSelector)MemberwiseClone();
            other.visited = new HashSet<string>(visited, StringComparer.Ordinal) { address };
            other.lastHop = remaining == 1;
            return other;
        }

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
        public bool offscreen;
        public System.Windows.Rect box;
        public AutomationElement anchor;
    }

    static readonly Regex VideoAddress = new Regex(
        @"\Ahttps://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})(?:&pp=[A-Za-z0-9_%=-]{1,256})?\z");
    static readonly Regex RepositoryAddress = new Regex(
        @"\Ahttps://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99})\z");
    static readonly Regex QuestionAddress = new Regex(
        @"\Ahttps://stackoverflow\.com/questions/([1-9][0-9]{0,9})(?:/[a-z0-9-]{1,220})?/?\z");

    // Do not include frames, nested documents or editable containers in the ranking.
    static bool UnderDocument(AutomationElement node, AutomationElement doc, bool belowFold = false)
    {
        for (int i = 0; i < 32; ++i) {
            node = TreeWalker.ControlViewWalker.GetParent(node);
            if (node == null) return false;
            var c = node.Current;
            if (c.ProcessId != pid || c.IsPassword || !c.IsEnabled || (!belowFold && c.IsOffscreen) ||
                c.ControlType == ControlType.Edit || c.ControlType == ControlType.ComboBox) return false;
            if (c.ControlType == ControlType.Document) return !c.IsOffscreen && Automation.Compare(node, doc);
        }
        return false;
    }

    static SearchMatch ResultAt(AutomationElement doc, ResultSelector selection)
    {
        Check();
        bool guide = selection.prefix != null;
        var bounds = doc.Current.BoundingRectangle;
        Require(!bounds.IsEmpty && bounds.Width > 0 && bounds.Height > 0);
        var conditions = new List<Condition> {
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Hyperlink),
            new PropertyCondition(AutomationElement.ProcessIdProperty, pid),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false),
            new PropertyCondition(AutomationElement.IsEnabledProperty, true)
        };
        // Search results have visible ordinals. Only documentation routes
        // can consider offscreen links, always by label and allowed path.
        if (!guide) conditions.Add(new PropertyCondition(AutomationElement.IsOffscreenProperty, false));
        if (selection.kind == "video") {
            conditions.Add(new OrCondition(
                new PropertyCondition(AutomationElement.AutomationIdProperty, "video-title"),
                new PropertyCondition(AutomationElement.AutomationIdProperty, "video-title-link")));
        }
        // A long reference page can have hundreds of links. Read names on
        // eligible hyperlink nodes in one request. Walk ancestors and read
        // destination values only for plausible matches, then recheck live.
        AutomationElementCollection links;
        var filter = new AndCondition(conditions.ToArray());
        if (guide) {
            var cache = new CacheRequest();
            cache.Add(AutomationElement.NameProperty);
            using (cache.Activate()) links = doc.FindAll(TreeScope.Descendants, filter);
        } else links = doc.FindAll(TreeScope.Descendants, filter);
        Require(links.Count <= (guide ? 512 : 160));
        var ids = new HashSet<string>();
        var order = new List<string>();
        SearchMatch selected = null;
        bool tied = false;
        foreach (AutomationElement link in links) {
            Check();
            if (guide) {
                string name = link.Cached.Name;
                if (String.IsNullOrEmpty(name) || name.Length > 512) continue;
                string normalized = Words(name), heading;
                if (selection.kind == "seek" ?
                    GuideRelevance(selection, normalized, out heading) == 0 :
                    normalized.IndexOf(selection.words, StringComparison.OrdinalIgnoreCase) < 0) continue;
            }
            var c = link.Current;
            var box = c.BoundingRectangle;
            object value;
            bool offscreen = c.IsOffscreen;
            if (c.IsPassword || !c.IsEnabled || c.ProcessId != pid || c.ControlType != ControlType.Hyperlink ||
                (offscreen ? !guide : box.IsEmpty || box.Width < 8 || box.Height < 8 ||
                    !bounds.Contains(box.Left + box.Width/2, box.Top + box.Height/2)) ||
                !link.TryGetCurrentPattern(ValuePattern.Pattern, out value)) continue;
            var pattern = ((ValuePattern)value).Current;
            if (!pattern.IsReadOnly || !UnderDocument(link, doc, offscreen) || link.Current.IsPassword) continue;
            // The URL itself can be read-only inside a rich text editor.
            // Check the containing text range before considering its link.
            if (guide) {
                var range = ((TextPattern)doc.GetCurrentPattern(TextPattern.Pattern)).RangeFromChild(link);
                if (range == null || !Object.Equals(range.GetAttributeValue(TextPattern.IsReadOnlyAttribute), true))
                    continue;
            }
            string href = pattern.Value;
            if (String.IsNullOrEmpty(href) || href.Length > 512) continue;
            string id;
            if (selection.prefix != null) {
                id = GuidePath(selection.prefix, href);
                if (id == null || ((selection.kind == "scoped" || selection.kind == "seek") && PrivateGuidePath.IsMatch(id))) continue;
            } else {
                var match = (selection.kind == "video" ? VideoAddress :
                             selection.kind == "repository" ? RepositoryAddress : QuestionAddress).Match(href);
                if (!match.Success) continue;
                id = match.Groups[1].Value;
                if (selection.kind == "repository") {
                    string label = link.Current.Name;
                    if (String.IsNullOrEmpty(label) || label.Length > 160 ||
                        !String.Equals(Regex.Replace(label.Trim(), " */ *", "/"), id, StringComparison.OrdinalIgnoreCase) ||
                        id.EndsWith(".git", StringComparison.OrdinalIgnoreCase) || id.EndsWith(".")) continue;
                }
            }
            if (selection.words != null) {
                Require(!link.Current.IsPassword);
                string title = link.Current.Name;
                if (String.IsNullOrEmpty(title) || title.Length > 512) continue;
                string normalized = Words(title);
                if (selection.kind == "seek") {
                    if (selection.visited.Contains(href)) continue;
                    string heading;
                    int score = GuideRelevance(selection, normalized, out heading);
                    if (score == 0 || (selected != null && score < selected.score)) continue;
                    if (selected != null && score == selected.score) {
                        if (selected.key != id) tied = true;
                        if (tied || !selected.offscreen || offscreen) continue;
                    }
                    tied = false;
                    selected = new SearchMatch { key = id, order = RuntimeKey(link) + ":" + id + ":" + Digest(title),
                                                 score = score, heading = heading, anchor = link,
                                                 offscreen = offscreen, box = box };
                    continue;
                }
                if (selection.kind == "scoped" ?
                    !String.Equals(normalized, selection.words, StringComparison.OrdinalIgnoreCase) :
                    normalized.IndexOf(selection.words, StringComparison.OrdinalIgnoreCase) < 0) continue;
                if (selected != null && selected.key != id) return new SearchMatch();
                if (selected == null || (selected.offscreen && !offscreen)) {
                    selected = new SearchMatch { key = id, order = RuntimeKey(link) + ":" + id + ":" + Digest(title),
                                                 anchor = link, offscreen = offscreen, box = box };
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
        bool repository = selection.kind == "repository";
        return ObserveVisit(tabs, target, out opened, out page, repository,
                            caption: repository ? "Repository" : "Website") ? "opened" : "unverified";
    }

    static string ConfirmLink(VisitStrip tabs, AutomationElement doc, Uri expected, ResultSelector selection,
                              HashSet<string> visited, out Uri target)
    {
        target = null;
        var deadline = timer.ElapsedMilliseconds + 4600;
        SearchMatch prior = null, revealed = null;
        // Chromium can retain a stale destination in ValuePattern after
        // script-driven edits. Independently pin the native window title.
        string pageTitle = selection.prefix == null ? null : Title(root);
        while (timer.ElapsedMilliseconds < deadline) {
            var hit = CheckResult(tabs, doc, expected, selection);
            if (selection.required != null &&
                (hit == null || hit.key != selection.required.key || hit.order != selection.required.order ||
                 hit.offscreen || hit.heading != selection.required.heading)) return "changed";
            if (pageTitle != null && Title(root) != pageTitle) return "changed";
            if (hit != null && hit.key == null) return "ambiguous";
            if (revealed != null && (hit == null || hit.order != revealed.order ||
                !Automation.Compare(hit.anchor, revealed.anchor))) return "changed";
            if (hit != null && prior != null && hit.order == prior.order &&
                hit.offscreen == prior.offscreen && (revealed == null || hit.box == prior.box)) {
                Check();
                if (visited != null && visited.Contains(selection.prefix + hit.key)) return "missing";
                if (hit.offscreen) {
                    if (revealed == null) {
                        if (!RevealGuideLink(tabs, doc, expected, selection, hit, pageTitle)) return "changed";
                        revealed = hit;
                        prior = null;
                    }
                    // Let the page settle. Never scroll twice or accept a
                    // replacement link even when it points to the same path.
                    Require(!cancel.WaitOne(65));
                    continue;
                }
                PointAt(hit.anchor, selection.prefix != null ? "Guide link" :
                    selection.kind == "video" ? "Video" : selection.kind == "repository" ? "Repository" : "Question");
                selection.heading = hit.heading;
                bool branch = selection.kind == "seek" && hit.heading != selection.words;
                Console.WriteLine((branch ? "branch " : "candidate ") + hit.key);
                Console.Out.Flush();
                string command = Console.ReadLine();
                if (command == null || command.Length > 1024 || !command.StartsWith("check ", StringComparison.Ordinal))
                    return "stopped";
                target = new Uri(command.Substring(6), UriKind.Absolute);
                if (selection.prefix != null && target.OriginalString != selection.prefix + hit.key) return "changed";
                if (selection.remaining > 0) {
                    // Pin one unique alternative before leaving. Never learn
                    // the next action from the page that failed verification.
                    var other = selection.Excluding(target.OriginalString);
                    var next = CheckResult(tabs, doc, expected, other);
                    if (next != null && next.key != null && !next.offscreen) {
                        selection.alternate = next;
                        selection.sourceTitle = Digest(doc.Current.Name);
                        selection.sourceTab = TabLabel(tabs.selected.Current.Name);
                    }
                }
                var final = CheckResult(tabs, doc, expected, selection);
                if (final == null || final.offscreen || final.order != hit.order ||
                    (pageTitle != null && Title(root) != pageTitle) ||
                    (revealed != null && final.box != hit.box)) return "changed";
                Check();
                Console.WriteLine("stable");
                Console.Out.Flush();
                if (Console.ReadLine() != "observe") return "stopped";
                return "stable";
            }
            prior = hit;
            // A matching guide link gets a second live sample and another
            // check on handoff. Allow extra layout time after a scroll.
            int delay = pageTitle == null || hit == null ? 170 : revealed == null ? 65 : 110;
            Require(!cancel.WaitOne(delay));
        }
        return "missing";
    }
}
