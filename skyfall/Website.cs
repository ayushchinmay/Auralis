// Observer for an approved browser handoff. Never type into a
// browser field, invoke a page control or return a document address to Python.
using System;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class BrowserNav
{
    sealed class VisitStrip
    {
        public string[] ids;
        public string strip, active;
        public AutomationElement selected;

        public bool Same(VisitStrip before)
        {
            return strip == before.strip && active == before.active && ids.SequenceEqual(before.ids);
        }

        public bool AddedOne(VisitStrip before)
        {
            return strip == before.strip && ids.Length == before.ids.Length + 1 &&
                !before.ids.Contains(active) && ids.Where(id => id != active).SequenceEqual(before.ids);
        }
    }

    static VisitStrip VisitTabs(bool separateGame = false)
    {
        Check();
        Require(Windows(true).Count == 0);
        var title = Title(root);
        Require(title.Length > 0 && ((separateGame && newGame) ||
            !Regex.IsMatch(title, @"\b(InPrivate|Incognito|Guest)\b", RegexOptions.IgnoreCase)));
        var strip = Strip();
        var rows = Children(strip);
        Require(rows.Length <= 104 && rows.All(n => n.Cached.ControlType == ControlType.TabItem ||
            (edge && n.Cached.ControlType == ControlType.Pane && n.Cached.ClassName == "ScrollView")));
        var tabs = rows.Where(n => n.Cached.ControlType == ControlType.TabItem).ToArray();
        Require(tabs.Length > 0 && tabs.Length <= 100 && tabs.All(n =>
            n.Cached.ClassName == (edge ? "EdgeTab" : "Tab") && n.Cached.ProcessId == pid &&
            !n.Cached.IsPassword && n.Cached.IsEnabled && !n.Cached.IsOffscreen));
        var ids = tabs.Select(RuntimeKey).ToArray();
        Require(ids.Distinct().Count() == ids.Length);
        var active = tabs.Single(n => ((SelectionItemPattern)n.GetCurrentPattern(
            SelectionItemPattern.Pattern)).Current.IsSelected);
        return new VisitStrip { ids = ids, strip = RuntimeKey(strip), active = RuntimeKey(active), selected = active };
    }

    static bool Destination(Uri expected, string address)
    {
        Uri actual;
        if (String.IsNullOrEmpty(address) || address.Length > 8192 ||
            !Uri.TryCreate(address, UriKind.Absolute, out actual) || actual.UserInfo.Length != 0 ||
            actual.Scheme != expected.Scheme || actual.Port != expected.Port || actual.Host != expected.Host)
            return false;
        if (expected.Query.Length == 0) {
            // A provider may add an account or locale path. Never accept a
            // different host, or a different product on a shared host.
            string path = expected.AbsolutePath;
            return actual.AbsolutePath == path.TrimEnd('/') || actual.AbsolutePath.StartsWith(path, StringComparison.Ordinal);
        }
        if (actual.AbsolutePath != expected.AbsolutePath || actual.Query.Length < 2) return false;
        string pair = expected.Query.Substring(1);
        int split = pair.IndexOf('=');
        if (split < 1) return false;
        var matches = actual.Query.Substring(1).Split('&').Where(p =>
            Uri.UnescapeDataString(p.Split('=')[0]) == pair.Substring(0, split)).ToArray();
        return matches.Length == 1 && Uri.UnescapeDataString(matches[0].Replace('+', ' ')) ==
            Uri.UnescapeDataString(pair.Replace('+', ' '));
    }

    static string VerifyReusedTab(Uri expected, string term, string result)
    {
        // A title is controlled by the page. Check the selected document
        // twice and never navigate again if a title led to a different site.
        try {
            var before = VisitTabs();
            string key = null;
            for (int i = 0; i < 2; ++i) {
                var view = ReadStrip();
                var doc = VisibleDocument();
                if (MatchTab(view, term) != view.selected || doc == null ||
                    !MatchesPage(expected, doc, false) || !VisitTabs().Same(before))
                    return "wrong " + result;
                string current = RuntimeKey(doc);
                if (i == 1 && current == key) return "verified " + result;
                key = current;
                Require(!cancel.WaitOne(120));
            }
        } catch (Exception) { Check(); }
        return "wrong " + result;
    }

    static string WatchVisit()
    {
        timeLimit = 11000;
        string line = Console.ReadLine();
        Require(line.Length < 1024);
        if (line.StartsWith("article ", StringComparison.Ordinal)) return WatchArticle(line);
        if (line.StartsWith("guide ", StringComparison.Ordinal)) return WatchGuide(line);
        var reuse = Regex.Match(line, @"\Areuse ([A-Za-z0-9+/=]{4,88}) ");
        string term = null;
        if (reuse.Success) {
            line = line.Substring(reuse.Length);
            var address = new Uri(line, UriKind.Absolute);
            string encoded = reuse.Groups[1].Value;
            term = Words(System.Text.Encoding.UTF8.GetString(Convert.FromBase64String(encoded)));
            string result = SwitchTab(new string[] { "match", encoded });
            if (result == "present" || result.StartsWith("opened ", StringComparison.Ordinal))
                return VerifyReusedTab(address, term, result);
            if (result != "missing") return result;
        }
        var follow = Regex.Match(line, @"\A(video|question|repository) ([1-3]|~[A-Za-z0-9+/=]{4,88}) ");
        if (follow.Success) {
            timeLimit = 27000;
            line = line.Substring(follow.Length);
        }
        var expected = new Uri(line, UriKind.Absolute);
        var before = VisitTabs();
        Require(before.ids.Length <= (follow.Success ? 98 : 99));
        Console.WriteLine(term == null ? "ready" : "absent");
        Console.Out.Flush();
        if (Console.ReadLine() != "check") return "stopped";
        var current = VisitTabs();
        if (!current.Same(before)) return "changed";
        if (term != null && (MatchTab(ReadStrip(), term) != -1 || !VisitTabs().Same(current)))
            return "changed";
        Console.WriteLine("stable");
        Console.Out.Flush();
        if (Console.ReadLine() != "observe") return "stopped";
        stage = "verify";
        VisitStrip after;
        AutomationElement document;
        if (!ObserveVisit(before, expected, out after, out document)) return "unverified";
        if (!follow.Success) return "opened";
        return FollowResult(after, document, expected, new ResultSelector(follow.Groups[1].Value, follow.Groups[2].Value));
    }

    static bool MatchesPage(Uri expected, AutomationElement document, bool exact)
    {
        var address = DocumentAddress(document);
        return exact ? address == expected.OriginalString : Destination(expected, address);
    }

    static void PointAtVisit(VisitStrip tabs, string caption)
    {
        Check();
        try { PointAt(tabs.selected, caption); }
        catch (Exception) { /* An optional drawing cannot change the outcome. */ }
    }

    static bool ObserveVisit(VisitStrip before, Uri expected, out VisitStrip after, out AutomationElement document,
                             bool exact = false, string articleWords = null, GuideTopic topic = null,
                             ResultSelector recovery = null, string caption = null)
    {
        after = null;
        document = null;
        var deadline = timer.ElapsedMilliseconds + 6800;
        string found = null;
        string mismatch = null;
        long since = 0;
        do {
            Check();
            try {
                var next = VisitTabs();
                if (next.AddedOne(before)) {
                    var doc = VisibleDocument();
                    string key = articleWords != null ? ArticleIdentity(doc, expected, articleWords, topic) :
                        doc != null && MatchesPage(expected, doc, exact) ? RuntimeKey(doc) : null;
                    if (recovery != null && key == null && doc != null && MatchesPage(expected, doc, true)) {
                        string sample = next.active + "|" + RuntimeKey(doc) + "|" + Digest(doc.Current.Name);
                        if (mismatch != sample) {
                            mismatch = sample;
                            since = timer.ElapsedMilliseconds;
                        }
                    } else mismatch = null;
                    if (key != null) {
                        string identity = next.active + "|" + key;
                        if (found == identity) {
                            if (articleWords != null && !VisitTabs().Same(next)) return false;
                            PointAtVisit(next, caption ?? (exact ? "Documentation" : "Website"));
                            after = next;
                            document = doc;
                            return true;
                        }
                        found = identity;
                    } else found = null;
                } else {
                    mismatch = null;
                    if (!next.Same(before) || (articleWords != null && found != null)) return false;
                    found = null;
                }
            } catch (ElementNotAvailableException) { found = mismatch = null; }
              catch (InvalidOperationException) { found = mismatch = null; }
            Require(!cancel.WaitOne(found == null ? 80 : 130));
        } while (timer.ElapsedMilliseconds < deadline);
        // Give slow articles the normal verification window. A timeout
        // alone never grants permission to return to an earlier tab.
        if (recovery != null && mismatch != null && timer.ElapsedMilliseconds - since >= 1000)
            recovery.mismatch = mismatch;
        return false;
    }
}
