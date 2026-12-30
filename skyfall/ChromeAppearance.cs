// Closed set of reversible appearance settings on the native Chrome Settings page.
using System;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

static partial class BrowserNav
{
    static readonly string[] BarChoices = { "Always show", "Only show on New Tab page", "Always hide" };

    static string OptionLabel(string key)
    {
        switch (key) {
            case "home": return "Show home button";
            case "groups": return "Show tab groups in bookmarks bar";
            case "recent": return "Switch between two most recently used tabs with Ctrl+Tab";
            case "bar": return "Bookmarks bar";
            default: throw new InvalidOperationException();
        }
    }

    static string OptionCaption(string key, int target)
    {
        switch (key) {
            case "home": return target == 1 ? "Show Home button" : "Hide Home button";
            case "groups": return target == 1 ? "Show tab groups" : "Hide tab groups";
            case "recent": return target == 1 ? "Recent tabs on" : "Recent tabs off";
            case "bar": return "Bookmarks bar";
            default: throw new InvalidOperationException();
        }
    }

    sealed class Setting {
        public AutomationElement control;
        public string identity;
        public int value;
    }

    static bool UsableGroup(AutomationElement node)
    {
        var c = node.Cached;
        return c.ControlType == ControlType.Group && c.ProcessId == pid && !c.IsPassword && c.IsEnabled;
    }

    static int ValueOf(AutomationElement node, string key)
    {
        if (key == "bar") {
            var value = ((ValuePattern)node.GetCurrentPattern(ValuePattern.Pattern)).Current;
            int index = Array.IndexOf(BarChoices, value.Value);
            Require(!value.IsReadOnly && index >= 0);
            return index;
        }
        var state = ((TogglePattern)node.GetCurrentPattern(TogglePattern.Pattern)).Current.ToggleState;
        Require(state == ToggleState.On || state == ToggleState.Off);
        return state == ToggleState.On ? 1 : 0;
    }

    static Setting ReadSetting(string key, IntPtr popup = default(IntPtr), bool loading = false)
    {
        Check();
        var owned = Windows(true);
        Require(popup == IntPtr.Zero ? owned.Count == 0 : owned.Count == 1 && owned[0] == popup);
        var doc = VisibleDocument();
        Require(doc != null && DocumentAddress(doc) == Address("appearance") && doc.Current.Name == "Settings - Appearance");
        string label = OptionLabel(key);
        var type = key == "bar" ? ControlType.ComboBox : ControlType.Button;
        // Inspect only direct Settings groups. Do not descend through frames,
        // nested documents or unknown containers, or use a title as authority.
        var rows = Children(doc).Where(UsableGroup).SelectMany(Children).ToArray();
        Require(rows.Length <= 240);
        if (key != "bar") rows = rows.Where(UsableGroup).SelectMany(Children).ToArray();
        Require(rows.Length <= 240);
        // Read offscreen state only inside this native page. Chrome can
        // move other settings below the fold after changing the toolbar.
        var control = rows.SingleOrDefault(n => n.Cached.ControlType == type && n.Cached.ProcessId == pid &&
            !n.Cached.IsPassword && n.Cached.IsEnabled && n.Current.Name == label);
        if (control == null && loading) {
            return null;
        }
        Require(control != null);
        Require(!control.Current.IsPassword && control.Current.IsEnabled && control.Current.ProcessId == pid);
        Require(control.Current.AutomationId == (key == "bar" ? "dropdownMenu" : "control"));
        var identity = Digest(String.Join(",", doc.GetRuntimeId()) + "|" + key + "|" +
                              String.Join(",", control.GetRuntimeId()));
        return new Setting { control = control, identity = identity, value = ValueOf(control, key) };
    }

    static void SetBar(Setting before, int target)
    {
        var menu = (ExpandCollapsePattern)before.control.GetCurrentPattern(ExpandCollapsePattern.Pattern);
        var open = DefaultAction(before.control);
        Require(!before.control.Current.IsOffscreen && menu.Current.ExpandCollapseState == ExpandCollapseState.Collapsed &&
                ValueOf(before.control, "bar") == before.value);
        Check();
        open.DoDefaultAction();
        // Expansion creates a native popup. Only accept that exact owned
        // popup while reading the original document and its dropdown again.
        var popup = Popup(IntPtr.Zero);
        AutomationElement[] choices;
        long until = timer.ElapsedMilliseconds + 1400;
        do {
            Check();
            choices = Children(before.control);
            if (choices.Length == BarChoices.Length) break;
            Thread.Sleep(35);
        } while (timer.ElapsedMilliseconds < until);
        Require(choices.Length == BarChoices.Length);
        for (int i = 0; i < choices.Length; i++) {
            var c = choices[i].Current;
            Require(c.ProcessId == pid && c.ControlType == ControlType.ListItem && !c.IsPassword &&
                    c.IsEnabled && !c.IsOffscreen && c.Name.Trim() == BarChoices[i]);
        }
        var item = choices[target];
        var invoke = (InvokePattern)item.GetCurrentPattern(InvokePattern.Pattern);
        PointAt(item, BarChoices[target]);
        var current = ReadSetting("bar", popup);
        Require(!current.control.Current.IsOffscreen && current.identity == before.identity && current.value == before.value &&
                menu.Current.ExpandCollapseState == ExpandCollapseState.Expanded &&
                item.Current.Name.Trim() == BarChoices[target] && !item.Current.IsOffscreen);
        Check();
        invoke.Invoke();
        // Chrome can apply a selection and leave its list expanded. Only
        // collapse our own list after rechecking its identity and new value.
        bool collapsed = false;
        long settle = timer.ElapsedMilliseconds + 250;
        until = settle + 1500;
        while (Windows(true).Contains(popup)) {
            Check();
            Require(timer.ElapsedMilliseconds < until);
            if (!collapsed && timer.ElapsedMilliseconds >= settle &&
                    menu.Current.ExpandCollapseState == ExpandCollapseState.Expanded) {
                var changed = ReadSetting("bar", popup);
                Require(changed.identity == before.identity && changed.value == target);
                Check();
                menu.Collapse();
                collapsed = true;
                until = timer.ElapsedMilliseconds + 1300;
            }
            Thread.Sleep(30);
        }
    }

    // All controls must be on the same original Appearance page. Re-read
    // unchanged targets too, so a sync event cannot silently change the plan.
    static Setting Recheck(string[] keys, Setting[] expected, int next)
    {
        Setting current = null;
        for (int offset = 1; offset <= keys.Length; ++offset) {
            int i = (next + offset) % keys.Length; // read the target last
            current = ReadSetting(keys[i]);
            Require(current.identity == expected[i].identity && current.value == expected[i].value);
        }
        Check();
        return current;
    }

    static void WriteOption(string key, Setting current, int target)
    {
        if (key == "bar") SetBar(current, target);
        else {
            var toggle = (TogglePattern)current.control.GetCurrentPattern(TogglePattern.Pattern);
            Require(!current.control.Current.IsOffscreen && ValueOf(current.control, key) == current.value);
            Check();
            toggle.Toggle();
        }
        long until = timer.ElapsedMilliseconds + 2200;
        do {
            Thread.Sleep(55);
            var after = ReadSetting(key);
            Require(after.identity == current.identity);
            if (after.value == target) {
                return;
            }
        } while (timer.ElapsedMilliseconds < until);
        throw new InvalidOperationException();
    }

    static void InspectSetting(string key, int budget)
    {
        string label = OptionLabel(key);
        Require(budget >= 4 && budget <= 16);
        string outcome = Navigate("appearance", null);
        Require(outcome == "opened" || outcome == "present");
        stage = "control";
        long deadline = timer.ElapsedMilliseconds + 1400;
        Setting first;
        while ((first = ReadSetting(key, loading: true)) == null)
            Require(timer.ElapsedMilliseconds < deadline && !cancel.WaitOne(40));
        if (!first.control.Current.IsOffscreen) {
            string name = key == "home" ? "Home button" : key == "groups" ? "Tab groups" : "Recent switching";
            PointAt(first.control, key == "bar" ? label : name + (first.value == 1 ? " on" : " off"));
        }
        Require(!cancel.WaitOne(200));
        var last = ReadSetting(key);
        Require(last.identity == first.identity && last.value == first.value);
        Check();
        Console.WriteLine("observed " + key + " " + last.value + " " + last.identity);
    }

    static void ChangeSetting(int budget)
    {
        stage = "invalid";
        Require(!edge);
        var fields = Console.ReadLine().Split(' ');
        if (fields[0] == "read") {
            Require(fields.Length == 2);
            InspectSetting(fields[1], budget);
            return;
        }
        bool undo = fields[0] == "undo";
        bool follow = fields[0] == "follow", bound = undo || follow;
        int stride = bound ? 4 : 2;
        int count = (fields.Length - 1) / stride;
        Require((bound || fields[0] == "set") && count >= 1 && count <= (follow ? 1 : 4) &&
                fields.Length == 1 + count * stride);
        var keys = new string[count];
        var targets = new int[count];
        for (int i = 0; i < count; ++i) {
            int at = 1 + i*stride;
            keys[i] = fields[at];
            OptionLabel(keys[i]);
            string allowed = keys[i] == "bar" ? @"\A[012]\z" : @"\A[01]\z";
            Require(Regex.IsMatch(fields[at+1], allowed));
            targets[i] = int.Parse(fields[at+1]);
            if (bound) Require(Regex.IsMatch(fields[at+2], allowed) && (!undo || fields[at+1] != fields[at+2]) &&
                              Regex.IsMatch(fields[at+3], @"\A[0-9a-f]{64}\z"));
        }
        Require(keys.Distinct().Count() == count && budget >= 1 && budget <= 16);
        int spare = budget - count - (keys.Contains("bar") ? 2 : 0) - (bound ? 0 : 4);
        Require(spare >= 0);
        if (bound) {
            stage = "stale";
            Require(AtPage("appearance"));
        } else {
            string outcome = Navigate("appearance", null);
            Require(outcome == "opened" || outcome == "present");
            if (outcome == "present") spare += 4;
            stage = "control";
        }
        // A narrow Settings drawer can briefly obscure the controls.
        // Resolve the whole plan before requesting even the first write.
        var expected = new Setting[count];
        long ready = timer.ElapsedMilliseconds + 1400;
        for (int i = 0; i < count; ++i) {
            do {
                expected[i] = ReadSetting(keys[i], loading: !bound);
                if (expected[i] != null) break;
                Require(timer.ElapsedMilliseconds < ready && !cancel.WaitOne(40));
            } while (true);
            int at = 1 + i*stride;
            if (bound) Require(expected[i].identity == fields[at+3] && expected[i].value == int.Parse(fields[at+2]));
        }
        int scrolls = 0, changes = 0;
        for (int i = 0; i < count; ++i) {
            if (expected[i].value == targets[i]) {
                spare += keys[i] == "bar" ? 3 : 1;
                continue;
            }
            ++changes;
            if (expected[i].control.Current.IsOffscreen) {
                ++scrolls;
                Require(expected[i].control.GetCurrentPattern(ScrollItemPattern.Pattern) != null);
            }
        }
        Require(scrolls <= spare);
        stage = "stale";
        Check();
        Console.WriteLine("ready " + String.Join(" ", expected.Select((s,i) => keys[i] + ":" + s.identity + ":" + s.value)));
        Console.Out.Flush();
        int changed = 0;
        for (int i = 0; i < count; ++i) {
            if (expected[i].value == targets[i]) continue;
            Require(Console.ReadLine() == "apply " + i);
            Check();
            var current = Recheck(keys, expected, i);
            if (current.control.Current.IsOffscreen) {
                Require(spare > 0);
                var scroll = (ScrollItemPattern)current.control.GetCurrentPattern(ScrollItemPattern.Pattern);
                Check();
                --spare;
                scroll.ScrollIntoView();
                long until = timer.ElapsedMilliseconds + 850;
                do {
                    Require(timer.ElapsedMilliseconds < until && !cancel.WaitOne(35));
                    current = Recheck(keys, expected, i);
                } while (current.control.Current.IsOffscreen);
            }
            string prefix = changes > 1 ? (changed+1) + "/" + changes + " \u00b7 " : "";
            PointAt(current.control, prefix + OptionCaption(keys[i], targets[i]));
            Check();
            stage = "uncertain";
            WriteOption(keys[i], current, targets[i]);
            expected[i].value = targets[i];
            ++changed;
            Check();
            Console.WriteLine("verified " + i);
            Console.Out.Flush();
            stage = "stale";
        }
        // An individual toggle can be visible just before Chrome rebuilds
        // the page. Only the full, same-document readback completes a batch.
        // Keep the fixed reason separate from a refusal before dispatch.
        stage = "confirm";
        try { Recheck(keys, expected, count - 1); }
        catch (ElementNotAvailableException) { stage = "refresh"; throw; }
        Console.WriteLine("complete");
    }
}
