// Read-only documentation traversal. The parent supplies a catalog root or an explicit current scope.
// Only an eligible relative link path may leave this helper, never page text.
using System;
using System.Collections.Generic;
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

    // Read a title only after the protected document checks and exact address
    // match. Neither text nor fingerprint leaves the observer.
    static string ArticleIdentity(AutomationElement doc, Uri expected, string words)
    {
        if (doc == null || !MatchesPage(expected, doc, true)) return null;
        string title = doc.Current.Name;
        if (String.IsNullOrEmpty(title) || title.Length > 512 ||
            Words(title).IndexOf(words, StringComparison.OrdinalIgnoreCase) < 0 ||
            !MatchesPage(expected, doc, true)) return null;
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

    static string WatchGuide(string line)
    {
        timeLimit = 52000;
        var args = line.Split(' ');
        Require(args.Length == 5 && (args[1] == "open" || args[1] == "current" || args[1] == "scoped"));
        bool scoped = args[1] == "scoped";
        bool current = scoped || args[1] == "current";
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
            if (scoped && address != null && address.StartsWith(prefix, StringComparison.Ordinal) &&
                PrivateGuidePath.IsMatch(address.Substring(prefix.Length))) return "wrong-guide";
            if (address != landing && !(scoped && address == prefix.TrimEnd('/')) &&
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
        for (int index = 0; index < count; ++index) {
            if (index > 0 || !current) {
                Console.WriteLine("page");
                Console.Out.Flush();
            }
            string find = Console.ReadLine();
            if (find == null || !Regex.IsMatch(find, @"\Afind [A-Za-z0-9+/=]{4,88}\z")) return "stopped";
            var selection = new ResultSelector(scoped ? "scoped" : "guide", "~" + find.Substring(5), prefix);
            Uri target;
            string status = ConfirmLink(tabs, doc, expected, selection, visited, out target);
            if (status != "stable") return status;
            if (!ObserveVisit(tabs, target, out tabs, out doc, true)) return "unverified";
            expected = target;
            visited.Add(target.OriginalString);
        }
        return "page";
    }
}
