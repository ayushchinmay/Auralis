// A single public puzzle editor. The pipe returns only a binding and a
// progress number. No browser input, page content or form values leave UIA.
using System;
using System.Diagnostics;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;
using System.Windows.Automation.Text;

static partial class BrowserNav
{
    static bool newGame, pickedSolve;
    // Cross-checked against the solver in test_rule_play. No text from
    // the page or the request can be supplied to the new-window writer.
    const string OpeningDigest = "3a9768eefbb5b67a5537f3fcc5cdb4a62f683cbc8deffc55d18bebfc5befe0b8";
    const string Opening = "play1A!1968mayVpepsiArZnVII";
    const string CompactOpening = "1996V!maypePSiKVII";

    static readonly string RuleNinePrefix = Opening.Substring(0,Opening.Length-3);

    // The input language is finite, even for a picked tab. A tilde and
    // one digit encode the moon and egg as two Unicode scalar values.
    // Insert both before the final factor so the handoff remains last.
    static string GameEntry(string token, bool full, bool symbols)
    {
        Require(Regex.IsMatch(token,@"\A[A-Za-z0-9!]{1,64}(?:~[0-7](?:VII)?)?\z"));
        var parts = token.Split('~');
        string core = parts[0];
        if (parts.Length == 1) {
            Require(Opening.StartsWith(core,StringComparison.Ordinal) &&
                    new[] {5,6,7,11,14,15,24,27}.Contains(core.Length));
            if (full) Require(Digest(core) == OpeningDigest);
            return core;
        }
        Require(symbols && ((core == CompactOpening && parts[1].Length == 1) ||
                (!full && core == RuleNinePrefix && parts[1].Length == 4)));
        if (core == RuleNinePrefix) core = Opening;
        string moon = Char.ConvertFromUtf32(0x1f311 + parts[1][0] - '0');
        return core.Insert(core.Length-3,moon + Char.ConvertFromUtf32(0x1f95a));
    }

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
            new OrCondition(Enumerable.Range(1,35).SelectMany(n => new[] { "Rule " + n, "Rule #" + n })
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
            // A visible later badge makes even a blank editor ineligible.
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
        Require(c.ProcessId == pid && (c.ControlType == ControlType.Edit ||
                (newGame || pickedSolve) && c.ControlType == ControlType.Group) && !c.IsPassword &&
                c.IsEnabled && !c.IsOffscreen && c.IsKeyboardFocusable &&
                (c.ClassName == "ProseMirror" || c.ClassName == "tiptap ProseMirror") && InPage(doc,field));
        if (c.ControlType == ControlType.Edit)
            Require(!((ValuePattern)field.GetCurrentPattern(ValuePattern.Pattern)).Current.IsReadOnly);
        else
            EditableRange(field);
        return field;
    }

    // A role-less contenteditable may be a group with TextPattern only.
    // Require a uniformly editable range and check equality by endpoints.
    // Never fetch unknown text, touch the clipboard or inject global keys.
    static TextPatternRange EditableRange(AutomationElement field)
    {
        var range = ((TextPattern)field.GetCurrentPattern(TextPattern.Pattern)).DocumentRange;
        Require(Object.Equals(range.GetAttributeValue(TextPattern.IsReadOnlyAttribute),false));
        return range;
    }

    static bool Covers(TextPatternRange range,string text)
    {
        var match = range.FindText(text,false,false);
        return match != null &&
            range.CompareEndpoints(TextPatternRangeEndpoint.Start,match,TextPatternRangeEndpoint.Start) == 0 &&
            range.CompareEndpoints(TextPatternRangeEndpoint.End,match,TextPatternRangeEndpoint.End) == 0;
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
            if (field.Current.ControlType == ControlType.Group) {
                var range = EditableRange(field);
                if (expected.Length != 0) return Covers(range,expected);
                return range.CompareEndpoints(TextPatternRangeEndpoint.Start,range,TextPatternRangeEndpoint.End) == 0 ||
                    Covers(range,"\n") || Covers(range,"\r\n");
            }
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
        var tabs = VisitTabs(newGame);
        Require(!newGame || tabs.ids.Length == 1);
        Require(before == null || tabs.Same(before.tabs));
        if (before == null) stage = "editor";
        var field = RuleField(doc);
        if (field.Current.ControlType == ControlType.Group)
            Require(tabs.ids.Length == 1 && IsWindowUnicode(root));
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

    static RuleView FirstView()
    {
        if (!newGame) return ObserveRules(null);
        // A fresh browser can show an empty document before the editor is mounted.
        // Only inspect here. Never retry a write or follow a different page.
        long until = timer.ElapsedMilliseconds + 6000;
        while (true) {
            try {
                stage = "page";
                var first = ObserveRules(null);
                Require(first.Matches("") && first.number <= 3);
                Require(!cancel.WaitOne(150));
                var second = ObserveRules(first);
                Require(second.Matches("") && second.number == first.number);
                return second;
            } catch (InvalidOperationException) {
                Check();
                if (timer.ElapsedMilliseconds >= until) throw;
                Require(!cancel.WaitOne(120));
            }
        }
    }

    [System.Runtime.InteropServices.DllImport("user32.dll",ExactSpelling=true)]
    static extern IntPtr SendMessageTimeoutW(IntPtr window,uint msg,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    static uint gameTick;

    static void GameForeground()
    {
#if !RULE_EDITOR_LAB
        Require(GetForegroundWindow() == root && InputTick() == gameTick);
#endif
        Check();
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool IsWindowUnicode(IntPtr window);

    // A role-less editor does not expose ValuePattern. A one-shot solve
    // may address only the verified single-tab game window.
    static void WriteGroup(RuleView before,string next)
    {
        Require((newGame || pickedSolve) && before.tabs.ids.Length == 1 && before.Matches("") && (Digest(next) == OpeningDigest ||
                Enumerable.Range(0,8).Any(n => GameEntry(CompactOpening+"~"+n,true,true) == next)));
        GameForeground();
        before.field.SetFocus();
        long focusUntil = timer.ElapsedMilliseconds + 850;
        while (!before.field.Current.HasKeyboardFocus) {
            GameForeground();
            Require(timer.ElapsedMilliseconds < focusUntil && !cancel.WaitOne(25));
        }
        int high = before.number;
        int count = 0;
        int total = next.Count(c => !Char.IsLowSurrogate(c));
        for (int i=0; i<next.Length; ) {
            int scalar = Char.ConvertToUtf32(next,i);
            int end = i + (scalar > 0xffff ? 2 : 1);
            var live = ObserveRules(before);
            Require(live.number >= high && live.number < 10 &&
                live.field.Current.ControlType == ControlType.Group &&
                live.Matches(next.Substring(0,i)) && live.field.Current.HasKeyboardFocus &&
                !live.field.Current.IsPassword);
            high = live.number;
            GameForeground();
            // A Unicode window receives WM_CHAR in UTF-16 code units.
            // Recheck the actual editor even between halves of a symbol.
            // UIA cannot match an unpaired surrogate. Compare exact text
            // on either side of the scalar, never advance on a partial one.
            for (int unit=i; unit<end; ++unit) {
                if (unit != i) {
                    live = ObserveRules(before);
                    Require(live.number == high && live.field.Current.ControlType == ControlType.Group &&
                            live.field.Current.HasKeyboardFocus && !live.field.Current.IsPassword);
                    GameForeground();
                }
                IntPtr result;
                Require(SendMessageTimeoutW(root,0x102,new IntPtr((int)next[unit]),new IntPtr(1),
                                            0x23,250,out result) != IntPtr.Zero);
            }
            long until = timer.ElapsedMilliseconds + 600;
            while (true) {
                Require(!cancel.WaitOne(20));
                GameForeground();
                if (live.Matches(next.Substring(0,end))) break;
                Require(timer.ElapsedMilliseconds < until && live.Matches(next.Substring(0,i)));
            }
            ++count;
            i = end;
            // Only verified Unicode characters count. The label contains
            // no page strings and never reports a partially written symbol.
            if (count % 4 == 0 || count == total) {
                GameForeground();
                PointAt(live.field,"Puzzle opening  " + count.ToString("00") + " / " + total +
                        (count == total ? "\nChecking the rules" : "\nMove mouse to stop"));
            }
            if (i < next.Length) {
                Console.WriteLine("part " + count);
                Console.Out.Flush();
                Require(Console.ReadLine() == "next");
            }
        }
    }

    static RuleView WriteRule(RuleView before, string previous, string next, bool opening = false)
    {
        Check();
        PointAt(before.field,next == "" ? "Clear puzzle" : "Puzzle opening\nMove mouse to stop");
        var live = ObserveRules(before);
        Require(live.number == before.number && live.Matches(previous));
        if (live.field.Current.ControlType == ControlType.Group) {
            Require(previous == "" && (newGame || pickedSolve));
            WriteGroup(live,next);
        } else {
            var writer = DefaultAction(live.field);
            Require(live.Matches(previous) && !live.field.Current.IsPassword);
            if (newGame) GameForeground();
            Check();
            writer.SetValue(next);
        }

        // A single update can reveal several badges in succession. Wait for
        // a stable high point and never retry an uncertain write.
        // Completed openings may reveal several intermediate badges hundreds
        // of milliseconds apart. Keep checking identity and exact contents,
        // without sending another input or delaying a confirmed Rule 10.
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
            } else if (now - since >= 200) {
                // The first prefix already meets the length and digit rules.
                // A staggered reveal of badges 1 and 2 is not a new move.
                bool advanced = opening ? high == 10 :
                    high > before.number && (next.Length != 5 || high >= 3);
                if (next == "" || advanced || now - start >= 2000) return after;
            }
            Require(now - start < 3000);
        }
    }

    static int RuleEditor(bool launched, bool picked)
    {
        try {
            newGame = launched;
            pickedSolve = picked;
            stage = "page";
            string line = Console.ReadLine();
            if (line == null || line == "stop") return 0;
            bool resume = line != "start";
            Require(!(launched || picked) || !resume);
            // Finish binds the observed rule as well as the exact prefix and editor.
            bool finishing = line.StartsWith("finish ",StringComparison.Ordinal);
            if (finishing)
                Require(Regex.IsMatch(line,@"\Afinish [a-f0-9]{64} [A-Za-z0-9!]{1,64} [0-9]\z"));
            else Require(!resume || Regex.IsMatch(line,@"\Aresume [a-f0-9]{64} [A-Za-z0-9!]{1,64}(?:~[0-7](?:VII)?)?\z"));
            string expected = resume ? GameEntry(line.Split(' ')[2],false,true) : "";
            var view = FirstView();
            if (resume) {
                stage = "stale";
                Require(view.identity == line.Split(' ')[1]);
                if (finishing) Require(expected.Length < Opening.Length && view.number == line.Split(' ')[3][0] - '0'
                                       && view.field.Current.ControlType == ControlType.Edit);
            }
            Require(view.Matches(expected));
            stage = "changed";
            bool symbols = !resume || finishing;
            bool stream = picked && view.field.Current.ControlType == ControlType.Group;
            int writes = 0;
            while (true) {
                Check();
                bool extend = !launched && !finishing && view.number == 9 && expected == RuleNinePrefix &&
                              view.field.Current.ControlType == ControlType.Edit;
                string capability = extend ? " extend" : symbols && writes == 0 ? " symbols" : "";
                if (stream && writes == 0) capability += " stream";
                Console.WriteLine("ready " + view.identity + " " + view.number + capability);
                Console.Out.Flush();
                line = Console.ReadLine();
                if (line == null || line == "stop") return 0;
                Require(++writes <= (launched || picked || finishing ? 1 : 8));
                if (line == "clear") {
                    Require(resume && !finishing);
                    WriteRule(view,expected,"");
                    Console.WriteLine("cleared");
                    Console.Out.Flush();
                    return 0;
                }
                Require(view.number < 10 && line.StartsWith("set ",StringComparison.Ordinal));
                string token = line.Substring(4);
                Require(!finishing || token.Contains("~"));
                Require(token.StartsWith(RuleNinePrefix + "~",StringComparison.Ordinal) == extend);
                string next = GameEntry(token,launched || picked || finishing,extend || (symbols && writes == 1));
                Require(next != expected);
                view = WriteRule(view,expected,next,token == Opening || token.Contains("~"));
                expected = next;
            }
        } catch (Exception) {
            Console.WriteLine(stage);
            Console.Out.Flush();
            return 0;
        }
    }
}
