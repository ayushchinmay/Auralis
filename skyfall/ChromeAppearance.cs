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

    sealed class Setting {
        public AutomationElement control;
        public string identity;
        public int value;
    }

    static bool UsableGroup(AutomationElement node)
    {
        var c = node.Cached;
        return c.ControlType == ControlType.Group && c.ProcessId == pid && !c.IsPassword && !c.IsOffscreen && c.IsEnabled;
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
        var control = rows.SingleOrDefault(n => n.Cached.ControlType == type && MenuControl(n, type, label));
        if (control == null && loading) {
            return null;
        }
        Require(control != null);
        Require(control.Current.AutomationId == (key == "bar" ? "dropdownMenu" : "control"));
        var identity = Digest(String.Join(",", doc.GetRuntimeId()) + "|" + key + "|" +
                              String.Join(",", control.GetRuntimeId()));
        return new Setting { control = control, identity = identity, value = ValueOf(control, key) };
    }

    static void SetBar(Setting before, int target)
    {
        var menu = (ExpandCollapsePattern)before.control.GetCurrentPattern(ExpandCollapsePattern.Pattern);
        var open = DefaultAction(before.control);
        Require(menu.Current.ExpandCollapseState == ExpandCollapseState.Collapsed);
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
        Require(current.identity == before.identity && current.value == before.value &&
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

    static void ChangeSetting()
    {
        stage = "invalid";
        Require(!edge);
        var fields = Console.ReadLine().Split(' ');
        bool undo = fields[0] == "undo";
        Require((undo && fields.Length == 5) || (fields[0] == "set" && fields.Length == 3));
        string key = fields[1], label = OptionLabel(key);
        string allowed = key == "bar" ? @"\A[012]\z" : @"\A[01]\z";
        Require(Regex.IsMatch(fields[2], allowed));
        int target = int.Parse(fields[2]);
        if (undo) {
            Require(Regex.IsMatch(fields[3], allowed) && fields[2] != fields[3] &&
                    Regex.IsMatch(fields[4], @"\A[0-9a-f]{64}\z"));
            stage = "stale";
            Require(AtPage("appearance"));
        } else {
            string outcome = Navigate("appearance", null);
            Require(outcome == "opened" || outcome == "present");
            stage = "control";
        }
        // The narrow Settings drawer can still cover the controls when
        // the page address changes. Wait only for the first observation.
        long ready = timer.ElapsedMilliseconds + 1400;
        Setting before;
        do {
            before = ReadSetting(key, loading: !undo);
            if (before != null) break;
            Require(timer.ElapsedMilliseconds < ready);
            Thread.Sleep(40);
        } while (true);
        if (undo) Require(before.identity == fields[4] && before.value == int.Parse(fields[3]));
        if (before.value == target) {
            Console.WriteLine("present");
            return;
        }
        PointAt(before.control, label);
        var current = ReadSetting(key);
        stage = "stale";
        Require(before.identity == current.identity && before.value == current.value);
        // Send the original state only over the private pipe, before mutation.
        Console.WriteLine("ready " + before.identity + " " + before.value);
        Console.Out.Flush();
        stage = "uncertain";
        if (key == "bar") SetBar(current, target);
        else {
            var toggle = (TogglePattern)current.control.GetCurrentPattern(TogglePattern.Pattern);
            Require(ValueOf(current.control, key) == before.value);
            Check();
            toggle.Toggle();
        }
        long until = timer.ElapsedMilliseconds + 2200;
        do {
            Thread.Sleep(55);
            var after = ReadSetting(key);
            Require(after.identity == before.identity);
            if (after.value == target) {
                Console.WriteLine("verified");
                return;
            }
        } while (timer.ElapsedMilliseconds < until);
        throw new InvalidOperationException();
    }
}
