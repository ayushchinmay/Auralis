// Search a single, explicitly picked tab strip. The only possible UI change
// is selection of a revalidated tab after a per-move handshake.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

sealed partial class TabBridge
{
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);

    static string Normalize(string text)
    {
        if (String.IsNullOrWhiteSpace(text) || text.Length > 160 || text.Any(Char.IsControl)) return "";
        string words = Regex.Replace(text.Normalize().Trim(), @"\s+", " ");
        return Regex.Replace(words, @"(?:\.\.\.|…)\z", "").TrimEnd().ToUpperInvariant();
    }

    // Retain only fingerprints, never the actual headers, for later undo.
    static string Fingerprint(string text)
    {
        using (var hash = SHA256.Create())
            return Convert.ToBase64String(hash.ComputeHash(Encoding.UTF8.GetBytes(text)));
    }

    static bool Container(ControlType type)
    {
        return type == ControlType.Group || type == ControlType.Pane || type == ControlType.Custom;
    }

    void CheckStrip(AutomationElement root, AutomationElement strip)
    {
        Require(IsWindowVisible(window) && IsWindowEnabled(window) && !IsIconic(window), "window");
        // A tab strip embedded in a document, editable area or menu is not a
        // settings panel. Check the raw path even for non-control ancestors.
        var node = strip;
        for (int depth = 0; node != null && depth < 24; depth++)
        {
            var c = node.Current;
            bool atRoot = Automation.Compare(root, node);
            object ignored;
            Require(c.ProcessId == app.Id && c.IsEnabled && !c.IsPassword && !c.IsOffscreen &&
                    (depth == 0 ? c.ControlType == ControlType.Tab :
                        Container(c.ControlType) || (atRoot && c.ControlType == ControlType.Window)) &&
                    !node.TryGetCurrentPattern(ValuePattern.Pattern, out ignored) &&
                    !node.TryGetCurrentPattern(TextPattern.Pattern, out ignored), "protected");
            if (atRoot) return;
            node = TreeWalker.RawViewWalker.GetParent(node);
        }
        throw new InvalidOperationException("owner");
    }

    static bool Visible(AutomationElement node)
    {
        var box = node.Cached.BoundingRectangle;
        return !node.Cached.IsOffscreen && !box.IsEmpty && box.Width > 0 && box.Height > 0;
    }

    static void InspectHeader(View view, AutomationElement item, int index, string label, bool allowPainted)
    {
        // Read() already checked ownership, type, enabled, password and patterns.
        Require(Visible(item), "unverified");
        string header = item.Current.Name;
        if (allowPainted && String.IsNullOrWhiteSpace(header)) return;
        string key = Normalize(header);
        Require(key != "", "unverified");
        view.headers[index] = Fingerprint(header);
        if (key == label) view.namedTab = view.namedTab == 0 ? index + 1 : -1;
    }

    View Observe(View expected, EventWaitHandle stop, string label = null, bool allowPainted = false,
                 bool offerOnly = false)
    {
        CheckInput(stop);
        var state = Read(true, label, allowPainted || offerOnly || expected.pixels != null ? expected : null, stop, offerOnly);
        CheckOwner();
        CheckInput(stop);
        Require(expected.SameTabs(state), "stale");
        return state;
    }

    // Walk only through allowed, non-editable containers in the selected
    // TabItem or its verified native page. Never name an edit, document or menu.
    static string ReadIndicator(AutomationElement node, ControlType role)
    {
        if (role == ControlType.RadioButton)
        {
            object selected = node.GetCurrentPropertyValue(SelectionItemPattern.IsSelectedProperty, true);
            if (selected is bool) return (bool)selected ? "selected" : "unselected";
        }
        else if (role == ControlType.CheckBox)
        {
            object value = node.GetCurrentPropertyValue(TogglePattern.ToggleStateProperty, true);
            if (value is ToggleState)
                switch ((ToggleState)value)
                {
                    case ToggleState.On: return "checked";
                    case ToggleState.Off: return "unchecked";
                    case ToggleState.Indeterminate: return "mixed";
                }
        }
        return "unknown";
    }

    string[] Matches(View view, ControlType role, string label, EventWaitHandle stop, bool read, out bool empty)
    {
        empty = true;
        CheckInput(stop);
        var cache = new CacheRequest { TreeScope = TreeScope.Element };
        foreach (var prop in new[] { AutomationElement.ProcessIdProperty, AutomationElement.IsEnabledProperty,
            AutomationElement.IsOffscreenProperty, AutomationElement.ControlTypeProperty,
            AutomationElement.IsPasswordProperty, AutomationElement.BoundingRectangleProperty,
            AutomationElement.IsValuePatternAvailableProperty, AutomationElement.IsTextPatternAvailableProperty })
            cache.Add(prop);
        if (view.pageHosts != null) cache.Add(AutomationElement.NativeWindowHandleProperty);
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(view.page);
        var matches = new List<string>();
        int budget = 256;
        while (queue.Count > 0)
        {
            CheckInput(stop);
            AutomationElementCollection children;
            var parent = queue.Dequeue();
            using (cache.Activate())
                children = parent.FindAll(TreeScope.Children, Condition.TrueCondition);
            budget -= children.Count;
            Require(budget >= 0, "unverified");
            foreach (AutomationElement child in children)
            {
                CheckInput(stop);
                var c = child.Cached;
                Require(c.ProcessId == app.Id, "owner");
                // WPF can expose the tab header or a loading caption as
                // children before the page contains any interactive controls.
                if (!Container(c.ControlType) && c.ControlType != ControlType.Text &&
                    c.ControlType != ControlType.Image && Visible(child)) empty = false;
                if ((c.ControlType != role && !Container(c.ControlType)) ||
                    !c.IsEnabled || !Visible(child) || c.IsPassword ||
                    !NoPattern(child, AutomationElement.IsValuePatternAvailableProperty, ValuePattern.Pattern) ||
                    !NoPattern(child, AutomationElement.IsTextPatternAvailableProperty, TextPattern.Pattern)) continue;
                if (view.pageHosts != null) CheckPageControl(view, parent, child);
                if (c.ControlType != role) { queue.Enqueue(child); continue; }
                string name = child.Current.Name;
                string normalized = Normalize(name);
                // The internal prefix cannot be supplied as a literal label.
                if (label.StartsWith("@", StringComparison.Ordinal))
                {
                    if (Regex.Replace(normalized, @"\A(?:SHOW|DISPLAY|ENABLE) ", "") != label.Substring(1)) continue;
                }
                else if (normalized != label) continue;
                var id = child.GetRuntimeId();
                Require(id != null && id.Length > 0, "identity");
                matches.Add(String.Join(",", id) + "|" + Fingerprint(name) +
                            (read ? "|" + ReadIndicator(child, role) : ""));
            }
        }
        CheckOwner();
        CheckInput(stop);
        return matches.ToArray();
    }

    // Only a newly selected page can earn a loading grace period. An empty
    // page, explicit destination or verified hint may still be populating.
    // Never retry a selection or accept a changed positive observation.
    string[] InspectPage(View state, ControlType role, string label, EventWaitHandle stop, bool read,
                         bool moved, bool targeted)
    {
        var age = Stopwatch.StartNew();
        bool empty;
        var matches = Matches(state, role, label, stop, read, out empty);
        bool settling = moved && (targeted || empty);
        for (;;)
        {
            Require(!stop.WaitOne(55), "cancelled");
            var fresh = Observe(state, stop);
            Require(fresh.current == state.current, "stale");
            var next = Matches(fresh, role, label, stop, read, out empty);
            if (settling && matches.Length == 0 && (next.Length > 0 ||
                ((targeted || empty) && age.ElapsedMilliseconds < 350)))
            {
                matches = next;
                continue;
            }
            Require(matches.SequenceEqual(next) && Observe(state, stop).current == state.current, "stale");
            return matches;
        }
    }

    View SeekMove(View state, int destination, int origin, EventWaitHandle stop,
                  ControlType role, string label, string[] evidence, bool read = false, bool shortcut = false)
    {
        CheckInput(stop);
        Require(destination != state.current && destination >= 1 && destination <= state.selectors.Length, "range");
        Console.WriteLine((shortcut ? "jump " : "step ") + destination);
        Console.Out.Flush();
        Require(Console.ReadLine() == "continue", "cancelled");
        var age = Stopwatch.StartNew();
        var selection = PrepareTab(state, destination, stop);
        var fresh = Observe(state, stop);
        Require(fresh.current == state.current, "stale");
        if (role != ControlType.TabItem)
        {
            bool empty;
            Require(evidence.SequenceEqual(Matches(fresh, role, label, stop, read, out empty)), "stale");
            fresh = Observe(state, stop);
            Require(fresh.current == state.current, "stale");
        }
        Require(age.ElapsedMilliseconds < 5000, "cancelled");
        CheckInput(stop);
        SelectTab(fresh, destination, selection);
        CheckInput(stop);
        age.Restart();
        do
        {
            var after = Observe(state, stop);
            if (after.current == destination)
            {
                undoIndex = origin;
                undo = after.current == origin ? null : after;
                verified = after;
                return after;
            }
            Require(after.current == state.current, "stale_after");
            Require(!stop.WaitOne(15), "cancelled");
        } while (age.ElapsedMilliseconds < 750);
        throw new InvalidOperationException("postcondition");
    }

    static string SeekLabel(string token)
    {
        Require(Regex.IsMatch(token, @"\A[A-Za-z0-9+/=]{4,64}\z"), "range");
        var bytes = Convert.FromBase64String(token);
        string raw = Encoding.ASCII.GetString(bytes);
        Require(Convert.ToBase64String(bytes) == token && raw.Length >= 2 && raw.Length <= 48 &&
                Regex.IsMatch(raw, @"\A[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+)*\z"), "range");
        string label = Normalize(raw);
        Require(!Regex.IsMatch(label, @"\b(?:PASS(?:WORD|CODE|PHRASE)S?|PIN|2FA|MFA|OTP|CODES?|CREDENTIALS?|" +
                    @"TOKENS?|SECRETS?|LOGIN|LOG IN|SIGN IN|SECURITY KEY|API KEY|CREDIT CARD|CARD NUMBER)\b"), "protected");
        return label;
    }

    // A hint can change the order of a read-only search. It cannot
    // establish that the target control is still there.
    static string PageHint(View view, int index, string role, string label)
    {
        return Fingerprint(role + "|" + label + "|" + String.Join(",", view.ids[view.headers.Length]) +
                           "|" + String.Join(",", view.ids[index-1]) + "|" + view.headers[index-1]);
    }

    // Bind both headings before moving. Read the current page first if it
    // is requested, but always report results in the user's order.
    string ComparePages(ref View state, EventWaitHandle stop, ControlType role,
                        string label, string second, int max)
    {
        int origin = state.current;
        int firstIndex = state.namedTab;
        state = Observe(state, stop, second);
        Require(state.current == origin, "stale");
        int secondIndex = state.namedTab;
        if (firstIndex < 0 || secondIndex < 0) return "ambiguous";
        if (firstIndex == 0 || secondIndex == 0) return "missing";
        Require(firstIndex != secondIndex, "range");
        if (max < (origin == firstIndex || origin == secondIndex ? 2 : 3)) return "limit";
        Console.WriteLine("pair {0} {1}", firstIndex, secondIndex);
        Console.Out.Flush();
        Require(Console.ReadLine() == "continue", "cancelled");
        CheckInput(stop);
        var readings = new string[2];
        var targets = new[] { firstIndex, secondIndex };
        string failure = null;
        string[] evidence = null;
        foreach (int slot in (origin == secondIndex ? new[] { 1, 0 } : new[] { 0, 1 }))
        {
            bool moved = state.current != targets[slot];
            if (moved)
                state = SeekMove(state, targets[slot], origin, stop,
                                 evidence == null ? ControlType.TabItem : role, label, evidence, true);
            evidence = InspectPage(state, role, label, stop, true, moved, true);
            if (evidence.Length != 1) {
                failure = evidence.Length == 0 ? "missing" : "ambiguous";
                break;
            }
            readings[slot] = evidence[0].Split('|').Last();
            if (readings[slot] == "unknown") { failure = "unreadable"; break; }
        }
        if (state.current != origin)
            state = SeekMove(state, origin, origin, stop, role, label, evidence, true);
        return failure ?? ("compared " + readings[0] + " " + readings[1]);
    }

    // Preserve the full observation for SeekMove. Even a wrong-state
    // control must still be identical when we leave its page.
    static bool KeepLooking(string[] matches, string required)
    {
        if (matches.Length == 0) return true;
        if (matches.Length != 1 || required == null) return false;
        string value = matches[0].Split('|').Last();
        return value != "unknown" && value != required;
    }

    void Seek(string command)
    {
        var args = command.Split(' ');
        Require(canSelect && expectedHandle != IntPtr.Zero && pending != null, "disabled");
        var prior = pending;
        pending = verified = completedStart = null;
        completedPath = null;
        Require(args.Length >= 7, "range");
        bool painted = args[1].StartsWith("painted-", StringComparison.Ordinal);
        if (painted) args[1] = args[1].Substring("painted-".Length);
        bool compare = args[1] == "compare-checkbox" || args[1] == "compare-radio";
        Require(compare ? args.Length == 9 : (args.Length == 7 || args.Length == 8), "range");
        ControlType role;
        bool read = false;
        string indicator = "";
        string required = null;
        switch (args[1])
        {
            case "match-checked":
            case "match-unchecked":
            case "match-selected":
            case "match-unselected":
                Require(args.Length == 7, "range");
                required = args[1].Substring(6);
                role = required.EndsWith("checked",StringComparison.Ordinal) ? ControlType.CheckBox : ControlType.RadioButton;
                read = true;
                break;
            case "compare-checkbox":
            case "read-checkbox": role = ControlType.CheckBox; read = true; break;
            case "display": role = ControlType.CheckBox; read = true; break;
            case "compare-radio":
            case "read-radio": role = ControlType.RadioButton; read = true; break;
            case "tab": role = ControlType.TabItem; break;
            case "button": role = ControlType.Button; break;
            case "checkbox": role = ControlType.CheckBox; break;
            case "radio": role = ControlType.RadioButton; break;
            default: throw new InvalidOperationException("range");
        }
        string label = SeekLabel(args[2]);
        string tab = null, hint = null;
        int preferred = 0;
        if (compare) tab = SeekLabel(args[7]);
        else if (args.Length == 8)
        {
            Require(role != ControlType.TabItem, "range");
            if (args[7].StartsWith("@", StringComparison.Ordinal))
            {
                var route = Regex.Match(args[7], @"\A@([1-9][0-9]?):([A-Za-z0-9+/]{43}=)\z");
                Require(!read && route.Success, "range");
                preferred = Int32.Parse(route.Groups[1].Value);
                hint = route.Groups[2].Value;
            }
            else tab = SeekLabel(args[7]);
        }
        string second = compare ? SeekLabel(args[8]) : null;
        bool named = role == ControlType.TabItem || (tab != null && args[1] != "display");
        if (painted) {
            Require(named && hint == null && required == null, "range");
            CheckPaintedLabel(tab ?? label);
            if (second != null) CheckPaintedLabel(second);
        }
        if (args[1] == "display") label = "@" + label;
        int max;
        long handle;
        Require(Int32.TryParse(args[3], out max) && max >= 1 && max <= 16, "range");
        Require(Regex.IsMatch(args[4], @"\A[a-f0-9]{32}\z"), "input_unavailable");
        Require(UInt32.TryParse(args[5], out lastInput), "input_unavailable");
        Require(Int64.TryParse(args[6], out handle) && handle > 0, "input_unavailable");
        foreground = new IntPtr(handle);
        using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + args[4],
                                                       EventWaitHandleRights.Synchronize))
        {
            int origin = prior.current;
            var state = Observe(prior, stop, tab ?? label, painted, !painted && named);
            Require(state.current == origin, "stale");
            if (tab != null && state.pixels != null)
                BindPaintedPage(state, new IntPtr[state.items.Length]);
            if (compare)
            {
                string answer = ComparePages(ref state, stop, role, label, second, max);
                Require(state.current == origin && Observe(state, stop).current == origin, "stale_after");
                CheckInput(stop);
                verified = state;
                undo = null;
                Console.WriteLine(answer);
                return;
            }
            string result;
            if (role == ControlType.TabItem)
            {
                int target = state.namedTab;
                result = target < 0 ? "ambiguous" : target == 0 ? "missing" : "found";
                if (target > 0 && target != origin)
                    state = SeekMove(state, target, origin, stop, role, label, null);
            }
            else if (tab != null && state.namedTab <= 0)
                result = state.namedTab < 0 ? "ambiguous" : "missing";
            else if (tab != null && state.namedTab != origin && max < 2)
                result = "limit";
            else
            {
                // A named page is a hard boundary. Never inspect an unrelated
                // tab, even if it contains a control with the same name.
                int target = state.namedTab;
                if (tab != null && target != origin)
                    state = SeekMove(state, target, origin, stop, ControlType.TabItem, tab, null);
                var matches = InspectPage(state, role, label, stop, read, state.current != origin, tab != null);
                int count = tab == null ? state.selectors.Length : 0;
                bool jump = matches.Length == 0 && hint != null && preferred <= count &&
                            preferred != origin && max >= 2 &&
                            PageHint(state, preferred, args[1], label) == hint;
                // Even a shortcut must leave room for a verified return.
                if (KeepLooking(matches, required) && count > max && !jump) result = "limit";
                else
                {
                    if (jump)
                    {
                        state = SeekMove(state, preferred, origin, stop, role, label, matches, read, true);
                        matches = InspectPage(state, role, label, stop, read, moved: true, targeted: true);
                    }
                    for (int i = 1; count <= max && i <= count && KeepLooking(matches, required); ++i)
                    {
                        if (i == origin || (jump && i == preferred)) continue;
                        state = SeekMove(state, i, origin, stop, role, label, matches, read);
                        matches = InspectPage(state, role, label, stop, read, moved: true, targeted: false);
                    }
                    if (matches.Length > 1) result = "ambiguous";
                    else if (KeepLooking(matches, required)) result = count > max ? "limit" : "missing";
                    else if ((required != null || (read && tab != null && args[1] != "display")) &&
                             matches[0].EndsWith("|unknown", StringComparison.Ordinal))
                        result = "unreadable";
                    else result = "found";
                    if (!read && tab == null && matches.Length == 1)
                        indicator = " route " + PageHint(state, state.current, args[1], label);
                    if (result != "found" && state.current != origin)
                        state = SeekMove(state, origin, origin, stop, role, label, matches, read);
                    if (read && result == "found")
                    {
                        indicator = " " + matches[0].Split('|').Last();
                        Require(indicator != " unknown", "unverified");
                        if (args[1] == "display")
                        {
                            int index = state.current - 1;
                            string binding = matches[0].Split('|')[0] + "|" +
                                String.Join(",", state.ids[index]) + "|" + state.headers[index];
                            indicator += " " + Fingerprint(binding);
                        }
                    }
                }
            }
            Require(Observe(state, stop).current == state.current, "stale_after");
            CheckInput(stop);
            verified = state;
            Console.WriteLine(result + " " + state.current + indicator);
        }
    }
}
