// Documentation traversal. The parent supplies a catalog root or an explicit current scope.
// Only an eligible relative link path may leave this helper, never page text.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class BrowserNav
{
    // Match the independent Python gate in web_guides.Page before crossing the pipe.
    static readonly Regex GuideSlug = new Regex(
        @"\A(?:(?:[A-Za-z0-9_-]{1,80}|v?[0-9]{1,3}(?:\.[0-9]{1,3}){1,2})/){0,12}" +
        @"[A-Za-z0-9_-]{1,96}(?:\.html?|/)?(?:#[A-Za-z0-9_-]{1,80})?\z");
    static readonly Regex ReservedPath = new Regex(
        @"(?:\A|/)(?:login|logout|sign-in|sign-out|signin|signout|auth|oauth|accounts?|" +
        @"users?|admin|redirect|download|downloads|register|billing|payment|checkout|" +
        @"delete|edit|upload|submit|raw)(?:[./#]|\z)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    // For sites outside the catalog, reject sensitive source and destination
    // path segments before sending any candidate to the parent.
    static readonly Regex PrivateGuidePath = new Regex(
        @"(?:\A|[/_.-])(?:dashboard|console|manage|settings|profile|password|tokens?|" +
        @"secrets?|private|session|invite|callback|redirect|connect|authorize|login|logout|" +
        @"delete|remove|submit|upload|download|billing|checkout|admin)(?:[/_.#-]|\z)",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    static string GuidePath(string prefix, string address)
    {
        if (String.IsNullOrEmpty(address) || !address.StartsWith(prefix, StringComparison.Ordinal)) return null;
        var path = address.Substring(prefix.Length);
        return path.Length <= 320 && GuideSlug.IsMatch(path) && !ReservedPath.IsMatch(path) ? path : null;
    }

    static void RequireGuideRoot(string prefix)
    {
        var origin = new Uri(prefix, UriKind.Absolute);
        // Production roots are HTTPS. Offline lab pages use a literal loopback host.
        Require((origin.Scheme == "https" || (origin.Scheme == "http" && origin.Host == "127.0.0.1")) &&
                origin.AbsoluteUri == prefix && prefix.EndsWith("/", StringComparison.Ordinal) &&
                origin.UserInfo == "" && origin.Fragment == "" && origin.Query == "");
    }

    // Derive variations from the user's topic, never from instructions on the page.
    // A shortened link needs a verified parent. It cannot prove arrival by itself.
    sealed class GuideTopic
    {
        readonly List<string> variations = new List<string>();
        readonly HashSet<string> children = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        public GuideTopic(string goal, string parent)
        {
            string[] terms = goal.Trim().Split(' ');
            if (terms.Length < 2 || terms.Length > 5 ||
                Regex.IsMatch(goal, @"\b(?:from|to|for|and|or|not|no|without|with|vs|before|after|in|by|on|of|the|a|an)\b",
                              RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)) return;
            for (int cut = 1; cut < terms.Length; ++cut) {
                string group = String.Join(" ", terms, 0, cut);
                string leaf = String.Join(" ", terms, cut, terms.Length - cut);
                if (group.Length < 3 || leaf.Length < 3) continue;
                variations.Add(" " + leaf + " for " + group + " ");
                variations.Add(" " + leaf + " for the " + group + " ");
                variations.Add(" " + leaf + " in " + group + " ");
                if (String.Equals(parent, " " + group + " ", StringComparison.OrdinalIgnoreCase))
                    children.Add(" " + leaf + " ");
                if (String.Equals(parent, " " + leaf + " ", StringComparison.OrdinalIgnoreCase))
                    children.Add(" " + group + " ");
            }
        }

        public bool Matches(string words)
        {
            foreach (string variation in variations)
                if (words.IndexOf(variation, StringComparison.OrdinalIgnoreCase) >= 0) return true;
            return false;
        }

        public bool Child(string label) { return children.Contains(label); }
    }

    // Read a title only after the protected document checks and exact address
    // match. Neither text nor fingerprint leaves the observer.
    static string ArticleIdentity(AutomationElement doc, Uri expected, string words, GuideTopic topic = null)
    {
        if (doc == null || !MatchesPage(expected, doc, true)) return null;
        string title = doc.Current.Name;
        if (String.IsNullOrEmpty(title) || title.Length > 512) return null;
        string normalized = Words(title);
        if (normalized.IndexOf(words, StringComparison.OrdinalIgnoreCase) < 0 &&
            (topic == null || !topic.Matches(normalized))) return null;
        if (!MatchesPage(expected, doc, true)) return null;
        return RuntimeKey(doc) + "|" + Digest(title);
    }

    static string WatchArticle(string line)
    {
        var args = line.Split(' ');
        Require(args.Length == 4);
        RequireGuideRoot(args[1]);
        Require(GuidePath(args[1], args[2]) != null);
        var expected = new Uri(args[2], UriKind.Absolute);
        Require(expected.AbsoluteUri == args[2] && expected.Query == "");
        Require(Regex.IsMatch(args[3], @"\A[A-Za-z0-9+/=]{4,108}\z"));
        var bytes = Convert.FromBase64String(args[3]);
        var label = Encoding.ASCII.GetString(bytes);
        Require(Convert.ToBase64String(bytes) == args[3] &&
                Regex.IsMatch(label, @"\A[A-Za-z0-9][A-Za-z0-9 ,:-]{1,79}\z"));
        string words = Words(label);
        var tabs = VisitTabs();
        Console.WriteLine("ready");
        Console.Out.Flush();
        if (Console.ReadLine() != "check") return "stopped";
        if (!VisitTabs().Same(tabs)) return "changed";
        var doc = VisibleDocument();
        if (doc != null && MatchesPage(expected, doc, true)) {
            // A wrong title at the exact address is not permission to retry.
            var identity = ArticleIdentity(doc, expected, words);
            if (identity == null) return "mismatch";
            Require(!cancel.WaitOne(130));
            if (ArticleIdentity(VisibleDocument(), expected, words) != identity ||
                !VisitTabs().Same(tabs)) return "changed";
            PointAtVisit(tabs, "Documentation");
            return "present";
        }
        if (tabs.ids.Length == 100 || !VisitTabs().Same(tabs)) return "changed";
        Console.WriteLine("stable");
        Console.Out.Flush();
        stage = "verify";
        if (Console.ReadLine() != "observe") return "stopped";
        VisitStrip after;
        return ObserveVisit(tabs, expected, out after, out doc, true, words) ? "opened" : "unverified";
    }

    // Only reveal the chosen link. Revalidate the document, tab strip and
    // winning link after the parent checks the path and action budget.
    static bool RevealGuideLink(VisitStrip tabs, AutomationElement doc, Uri expected,
                                ResultSelector selection, SearchMatch hit, string pageTitle)
    {
        Require(selection.prefix != null && selection.words != null && hit.offscreen);
        uint input = InputTick();
        object move;
        if (!hit.anchor.TryGetCurrentPattern(ScrollItemPattern.Pattern, out move)) return false;
        Console.WriteLine("reveal " + hit.key);
        Console.Out.Flush();
        if (Console.ReadLine() != "scroll") return false;
        var fresh = CheckResult(tabs, doc, expected, selection);
        if (fresh == null || fresh.order != hit.order || !fresh.offscreen ||
            !Automation.Compare(fresh.anchor, hit.anchor) || !hit.anchor.Current.IsOffscreen ||
            Title(root) != pageTitle) return false;
        Check();
        if (InputTick() != input) return false;
        ((ScrollItemPattern)move).ScrollIntoView();
        return true;
    }

    // Rank eligible links. The topic stays fixed throughout.
    // Never send document text, link labels or instructions to a model.
    static int GuideRelevance(ResultSelector selection, string label, out string heading)
    {
        string goal = selection.words;
        heading = goal;
        if (label.Length > 98 || Regex.IsMatch(label,
            @"\b(?:ignore|click|submit|execute|delete|install now|sign in|log in|buy|payment|upload|download)\b",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)) return 0;
        if (String.Equals(label, goal, StringComparison.OrdinalIgnoreCase)) return 7;
        if (label.IndexOf(goal, StringComparison.OrdinalIgnoreCase) >= 0) return 6;
        if (selection.topic.Matches(label)) return 5;
        if (selection.topic.Child(label)) return 4;
        if (selection.lastHop) return 0;
        // Only short section labels may serve as waypoints. Strip a chapter number.
        string section = Regex.Replace(label.Trim().ToLowerInvariant(), @"^(?:\d{1,3} ){1,3}", "");
        if (!Regex.IsMatch(section, @"\A[a-z]{3,24}(?: [a-z]{2,24}){0,2}\z")) return 0;
        heading = " " + section + " ";
        if (goal.IndexOf(heading, StringComparison.OrdinalIgnoreCase) >= 0 &&
            !Regex.IsMatch(section, @"^(?:the|for|how|with|from|using|more|about|new)$"))
            return goal.StartsWith(heading, StringComparison.OrdinalIgnoreCase) ? 3 : 2;
        string topic = goal.ToLowerInvariant();
        switch (section) {
            case "customization": case "customizing": case "interface": case "preferences":
                return Regex.IsMatch(topic, @"\b(?:keyboard|shortcuts|keybindings|theme|themes|appearance|toolbar)\b") ? 1 : 0;
            case "tutorial": case "tutorials": case "getting started":
                return Regex.IsMatch(topic, @"\b(?:loops|control flow|functions|data structures|modules|classes|exceptions|basics|first|installation|setup|quickstart)\b") ? 1 : 0;
            case "audio": case "sound":
                return Regex.IsMatch(topic, @"\b(?:latency|playback|recording|buffer|midi|sample rate)\b") ? 1 : 0;
            case "api": case "api reference":
                return Regex.IsMatch(topic, @"\b(?:api|classes|methods|modules|parameters|exceptions)\b") ? 1 : 0;
            default: return 0;
        }
    }

    // Only a stable, exact-address title miss can trigger recovery. Leave
    // both tabs intact. Switching back consumes a separate parent grant.
    static bool ReturnToGuide(VisitStrip source, Uri expected, Uri target, ResultSelector plan,
                              out VisitStrip restored, out AutomationElement document)
    {
        restored = null;
        document = null;
        var failed = VisitTabs();
        if (!failed.AddedOne(source)) return false;
        var wrong = VisibleDocument();
        if (wrong == null || !MatchesPage(target, wrong, true)) return false;
        string title = wrong.Current.Name;
        if (String.IsNullOrWhiteSpace(title) || title.Length > 512 ||
            failed.active + "|" + RuntimeKey(wrong) + "|" + Digest(title) != plan.mismatch ||
            ArticleIdentity(wrong, target, plan.heading, plan.heading == plan.words ? plan.topic : null) != null)
            return false;
        Console.WriteLine("recover " + plan.alternate.key);
        Console.Out.Flush();
        if (Console.ReadLine() != "return") return false;
        Check();
        var item = source.selected;
        var pattern = (SelectionItemPattern)item.GetCurrentPattern(SelectionItemPattern.Pattern);
        PointAt(item, "Return to guide");
        if (!VisitTabs().Same(failed) || !Automation.Compare(wrong, VisibleDocument()) ||
            !MatchesPage(target, wrong, true) || wrong.Current.Name != title ||
            RuntimeKey(item) != source.active || item.Current.ProcessId != pid ||
            item.Current.IsOffscreen || item.Current.IsPassword || !item.Current.IsEnabled ||
            TabLabel(item.Current.Name) != plan.sourceTab || pattern.Current.IsSelected) return false;
        Check();
        pattern.Select();
        long deadline = timer.ElapsedMilliseconds + 1800;
        do {
            Check();
            // Edge may briefly show an owned popup while changing tabs.
            VisitStrip live = null;
            if (Windows(true).Count == 0) {
                try { live = VisitTabs(); }
                catch (ElementNotAvailableException) { }
                catch (InvalidOperationException) { }
            }
            if (live == null) {
                Require(!cancel.WaitOne(55));
                continue;
            }
            if (live.strip != source.strip || !live.ids.SequenceEqual(failed.ids)) return false;
            if (live.active == source.active) {
                var doc = VisibleDocument();
                if (doc != null && MatchesPage(expected, doc, true) && Digest(doc.Current.Name) == plan.sourceTitle &&
                    TabLabel(live.selected.Current.Name) == plan.sourceTab && VisitTabs().Same(live)) {
                    restored = live;
                    document = doc;
                    return true;
                }
            } else if (live.active != failed.active) return false;
            Require(!cancel.WaitOne(55));
        } while (timer.ElapsedMilliseconds < deadline);
        return false;
    }

    static string WatchGuide(string line)
    {
        timeLimit = 52000;
        var args = line.Split(' ');
        Require(args.Length == 5 || args.Length == 6);
        bool discover = args[1] == "seek" || args[1] == "start";
        // Explicit section links consume the same three-link budget as discovery.
        int via = 0;
        if (args.Length == 6) {
            Require(discover && args[4] == "3" && (args[5] == "1" || args[5] == "2"));
            via = int.Parse(args[5]);
        }
        bool scoped = args[1] == "scoped";
        bool current = scoped || args[1] == "current" || args[1] == "seek";
        Require(discover || current || args[1] == "open");
        int count = int.Parse(args[4]);
        Require(count >= (current ? 1 : 0) && count <= 3);
        string prefix = args[2], landing = args[3];
        RequireGuideRoot(prefix);
        if (scoped) Require(landing == prefix);
        Require(landing == prefix || landing == prefix.TrimEnd('/') || GuidePath(prefix, landing) != null);
        var tabs = VisitTabs();
        Require(tabs.ids.Length + count + (current ? 0 : 1) <= 100);
        AutomationElement doc = null;
        string address = landing;
        if (current) {
            doc = VisibleDocument();
            if (doc == null) return "wrong-guide";
            address = DocumentAddress(doc);
            if ((scoped || discover) && address != null && address.StartsWith(prefix, StringComparison.Ordinal) &&
                PrivateGuidePath.IsMatch(address.Substring(prefix.Length))) return "wrong-guide";
            if (address != landing && !((scoped || discover) && address == prefix.TrimEnd('/')) &&
                GuidePath(prefix, address) == null) return "wrong-guide";
        }
        var expected = new Uri(address, UriKind.Absolute);
        Console.WriteLine("ready");
        Console.Out.Flush();
        if (Console.ReadLine() != "check") return "stopped";
        if (!VisitTabs().Same(tabs)) return "changed";
        if (current) {
            var visible = VisibleDocument();
            if (visible == null || !Automation.Compare(doc, visible) || !MatchesPage(expected, visible, true))
                return "wrong-guide";
        }
        Console.WriteLine("stable");
        Console.Out.Flush();
        stage = "verify";
        if (!current) {
            if (Console.ReadLine() != "observe") return "stopped";
            if (!ObserveVisit(tabs, expected, out tabs, out doc, true)) return "unverified";
        }
        var visited = new HashSet<string>(StringComparer.Ordinal) { address };
        string original = null;
        string parent = null;
        SearchMatch required = null;
        bool recovered = false;
        for (int index = 0; index < count; ++index) {
            if (index > 0 || !current) {
                Console.WriteLine("page");
                Console.Out.Flush();
            }
            string find = Console.ReadLine();
            if (find == null || !Regex.IsMatch(find, @"\Afind [A-Za-z0-9+/=]{4,88}\z")) return "stopped";
            bool waypoint = index < via;
            var selection = new ResultSelector(waypoint ? "scoped" : discover ? "seek" : scoped ? "scoped" : "guide",
                                               "~" + find.Substring(5), prefix);
            if (discover && !waypoint) {
                // A user may start on the section itself. Only use a stable
                // full title here, never a substring of an arbitrary title.
                if (parent == null && current && index == 0) {
                    string page = doc.Current.Name;
                    if (!String.IsNullOrEmpty(page) && page.Length <= 98) {
                        string section = Words(page);
                        if (ArticleIdentity(doc, expected, section) == null || doc.Current.Name != page)
                            return "changed";
                        parent = section;
                    }
                }
                selection.topic = new GuideTopic(selection.words, parent);
                if (index == via) {
                    original = find;
                    var key = ArticleIdentity(doc, expected, selection.words, selection.topic);
                    if (key != null) {
                        if (cancel.WaitOne(130) || !VisitTabs().Same(tabs) ||
                            ArticleIdentity(VisibleDocument(), expected, selection.words, selection.topic) != key) return "changed";
                        PointAtVisit(tabs, "Topic found");
                        return "present";
                    }
                }
                Require(find == original);
                selection.visited = visited;
                selection.lastHop = index + 1 == count;
                selection.required = required;
                selection.remaining = recovered ? 0 : count - index - 1;
            }
            Uri target;
            string status = ConfirmLink(tabs, doc, expected, selection, visited, out target);
            if (status != "stable") return status;
            // A section must match both the exact link and the new document title.
            string title = waypoint ? selection.words : selection.heading;
            bool final = discover && !waypoint && selection.heading == selection.words;
            var source = tabs;
            if (!ObserveVisit(source, target, out tabs, out doc, true, title, final ? selection.topic : null,
                              selection.alternate == null ? null : selection)) {
                if (selection.mismatch == null ||
                    !ReturnToGuide(source, expected, target, selection, out tabs, out doc)) return "unverified";
                visited.Add(target.OriginalString);
                recovered = true;
                required = selection.alternate;
                continue;
            }
            required = null;
            if (final) return "found";
            parent = title;
            expected = target;
            visited.Add(target.OriginalString);
        }
        return "page";
    }
}
