// A single public puzzle editor. The pipe returns only a binding and a
// progress number. No browser input, page content or form values leave UIA.
using System;
using System.Diagnostics;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class BrowserNav
{
    static bool RuleAddress(string address)
    {
#if RULE_EDITOR_LAB
        // The isolated build cannot operate on the public site. No run-time
        // parameter can authorize another fixture.
        return address != null && address.StartsWith("data:text/html;base64,", StringComparison.Ordinal) &&
               Digest(address) == RuleFixtureDigest;
#else
        return address == "https://neal.fun/password-game/";
#endif
    }

    // Keep these provider queries out of unrelated browser helper starts.
    static class RuleFilters
    {
        public static readonly Condition Badges = new AndCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Text),
            new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
            new PropertyCondition(AutomationElement.IsEnabledProperty,true),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false),
            new OrCondition(Enumerable.Range(1,10).SelectMany(n => new[] { "Rule " + n, "Rule #" + n })
                .Select(s => (Condition)new PropertyCondition(AutomationElement.NameProperty,s)).ToArray()));

        public static readonly Condition Fields = new OrCondition(
            new PropertyCondition(AutomationElement.IsPasswordProperty,true),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Window),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Menu),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.ComboBox),
            new PropertyCondition(AutomationElement.ClassNameProperty,"ProseMirror"),
            new PropertyCondition(AutomationElement.ClassNameProperty,"tiptap ProseMirror"),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit));
    }

    static bool InPage(AutomationElement doc, AutomationElement node)
    {
        var b = node.Current.BoundingRectangle;
        return !b.IsEmpty && b.Width > 0 && b.Height > 0 &&
            doc.Current.BoundingRectangle.Contains(b.Left + b.Width/2, b.Top + b.Height/2) &&
            UnderDocument(node,doc);
    }

    static int HighestBadge(AutomationElement doc)
    {
        int high = 0;
        // Ask the provider only for fixed badge names. Never read prose or
        // use text inside the editable region to control subsequent writes.
        var labels = doc.FindAll(TreeScope.Descendants,RuleFilters.Badges);
        Require(labels.Count <= 20);
        foreach (AutomationElement label in labels) {
            Check();
            if (label.Current.ProcessId != pid || label.Current.IsPassword || !InPage(doc,label)) continue;
            var match = Regex.Match(label.Current.Name,@"\ARule #?([1-9]|10)\z");
            Require(match.Success);
            high = Math.Max(high,int.Parse(match.Groups[1].Value));
        }
        return high;
    }

    static AutomationElement RuleField(AutomationElement doc)
    {
        // Count all edits, including hidden ones. A nested document, other
        // field or popup makes the whole page ineligible.
        var nodes = doc.FindAll(TreeScope.Descendants,RuleFilters.Fields);
        Require(nodes.Count == 1);
        var field = nodes[0];
        var c = field.Current;
        Require(c.ProcessId == pid && c.ControlType == ControlType.Edit && !c.IsPassword &&
                c.IsEnabled && !c.IsOffscreen && c.IsKeyboardFocusable &&
                (c.ClassName == "ProseMirror" || c.ClassName == "tiptap ProseMirror") && InPage(doc,field));
        Require(!((ValuePattern)field.GetCurrentPattern(ValuePattern.Pattern)).Current.IsReadOnly);
        return field;
    }

    sealed class RuleView
    {
        public AutomationElement field;
        public VisitStrip tabs;
        public string identity;
        public int number;

        // Equality in the provider avoids retrieving an unknown initial
        // value or any content entered by a person during the turn.
        public bool Matches(string expected)
        {
            Require(!field.Current.IsPassword);
            var exact = new PropertyCondition(ValuePattern.ValueProperty,expected);
            if (expected.Length != 0) return field.FindFirst(TreeScope.Element,exact) != null;
            // Browsers may represent an empty paragraph's break as a newline.
            return field.FindFirst(TreeScope.Element,new OrCondition(exact,
                new PropertyCondition(ValuePattern.ValueProperty,"\n"),
                new PropertyCondition(ValuePattern.ValueProperty,"\r\n"))) != null;
        }
    }

    static RuleView ObserveRules(RuleView before)
    {
        Check();
        Require(Windows(true).Count == 0);
        var doc = VisibleDocument();
        while (doc == null && before == null && timer.ElapsedMilliseconds < 1400) {
            Require(!cancel.WaitOne(40));
            doc = VisibleDocument();
        }
        Require(doc != null && doc.Current.IsEnabled && doc.Current.AutomationId == "RootWebArea");
        string address = DocumentAddress(doc);
        Require(RuleAddress(address));
        var tabs = VisitTabs();
        Require(before == null || tabs.Same(before.tabs));
        if (before == null) stage = "editor";
        var field = RuleField(doc);
        string identity;
        using (var process = Process.GetProcessById(pid))
            identity = Digest(String.Join("|",pid,process.StartTime.ToUniversalTime().Ticks,root.ToInt64(),
                tabs.strip,tabs.active,RuntimeKey(doc),address,RuntimeKey(field)));
        Require(before == null || identity == before.identity);
        int number = HighestBadge(doc);
        Require(DocumentAddress(doc) == address && Windows(true).Count == 0);
        Check();
        return new RuleView { field = field, tabs = tabs, identity = identity, number = number };
    }

    static RuleView WriteRule(RuleView before, string previous, string next)
    {
        Check();
        var writer = DefaultAction(before.field);
        PointAt(before.field,next == "" ? "Clear puzzle" : "Puzzle");
        var live = ObserveRules(before);
        Require(live.number == before.number && live.Matches(previous));
        Check();
        writer.SetValue(next);

        // A single update can reveal several badges in succession. Wait for
        // a stable high point and never retry an uncertain write.
        long start = timer.ElapsedMilliseconds, since = -1;
        int high = before.number;
        while (true) {
            Require(!cancel.WaitOne(50));
            var after = ObserveRules(before);
            long now = timer.ElapsedMilliseconds;
            if (!after.Matches(next)) {
                Require(since < 0 && now - start < 550 && after.Matches(previous));
                continue;
            }
            if (next != "") Require(after.number >= high);
            if (since < 0 || after.number != high) {
                high = after.number;
                since = now;
            } else if (now - since >= 200 && (next == "" || high > before.number || now - start >= 2000))
                return after;
            Require(now - start < 3000);
        }
    }

    static int RuleEditor()
    {
        try {
            stage = "page";
            string line = Console.ReadLine();
            if (line == null || line == "stop") return 0;
            bool resume = line != "start";
            Require(!resume || Regex.IsMatch(line,@"\Aresume [a-f0-9]{64} [A-Za-z0-9!]{1,64}\z"));
            string expected = resume ? line.Split(' ')[2] : "";
            var view = ObserveRules(null);
            if (resume) {
                stage = "stale";
                Require(view.identity == line.Split(' ')[1]);
            }
            Require(view.Matches(expected));
            stage = "changed";
            int writes = 0;
            while (true) {
                Check();
                Console.WriteLine("ready " + view.identity + " " + view.number);
                Console.Out.Flush();
                line = Console.ReadLine();
                if (line == null || line == "stop") return 0;
                Require(++writes <= 8);
                if (line == "clear") {
                    Require(resume);
                    WriteRule(view,expected,"");
                    Console.WriteLine("cleared");
                    Console.Out.Flush();
                    return 0;
                }
                Require(view.number < 10 && Regex.IsMatch(line,@"\Aset [A-Za-z0-9!]{1,64}\z"));
                string next = line.Substring(4);
                Require(next != expected);
                view = WriteRule(view,expected,next);
                expected = next;
            }
        } catch (Exception) {
            Console.WriteLine(stage);
            Console.Out.Flush();
            return 0;
        }
    }
}
