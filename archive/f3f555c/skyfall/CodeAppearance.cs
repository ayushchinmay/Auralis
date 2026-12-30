// A single reversible change through the stock VS Code View > Appearance
// menu. Never inspect the open document or synthesize keyboard/mouse input.
using System;
using System.Diagnostics;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;

static partial class EditorNav
{
    sealed class AppearanceMenu
    {
        readonly AutomationElement work;
        readonly string key, label;
        readonly long started;
        AutomationElement bar, view, menu, branch, nested, option;
        int actions;
        bool verifying;

        static long Started()
        {
            using (var process = Process.GetProcessById(pid))
                return process.StartTime.ToUniversalTime().Ticks;
        }

        static string Runtime(AutomationElement node)
        {
            int[] id = node.GetRuntimeId();
            Require(id != null && id.Length > 0);
            return String.Join(",", id);
        }

        AutomationElement Bar()
        {
            return Children(work,ControlType.MenuBar).Single(n => Visible(n) && Has(n,"menubar"));
        }

        AutomationElement View()
        {
            return Children(bar,ControlType.MenuItem).Single(n =>
                Visible(n) && Item(n,"View","menubar-menu-button"));
        }

        public AppearanceMenu(string key)
        {
            this.key = key;
            switch (key) {
                case "minimap": label = "Minimap"; break;
                case "breadcrumbs": label = "Breadcrumbs"; break;
                case "sticky": label = "Sticky Scroll"; break;
                case "sidebar": label = "Primary Side Bar"; break;
                case "panel": label = "Panel"; break;
                case "statusbar": label = "Status Bar"; break;
                default: throw new InvalidOperationException();
            }
            stage = "window";
            started = Started();
            work = WaitFor(Workbench,1700);
            stage = "layout";
            bar = Bar();
            view = View();
        }

        public string Fingerprint(bool layout = false)
        {
            // Only stable window and toolbar identities belong in the undo
            // receipt. VS Code recreates its popup elements on each opening.
            string identity = String.Join("|",app,pid,root.ToInt64(),started,Runtime(work),
                                          Runtime(bar),Runtime(view),layout ? "layout" : key);
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(identity)))
                    .Replace("-","").ToLowerInvariant();
        }

        static void NotEditable(AutomationElement item)
        {
            object unused;
            Require(!item.TryGetCurrentPattern(ValuePattern.Pattern,out unused));
            Require(!item.TryGetCurrentPattern(TextPattern.Pattern,out unused));
        }

        void CheckBar()
        {
            StillOn(work,null);
            Require(Started() == started && Automation.Compare(bar,Bar()) && Automation.Compare(view,View()));
            Require(!Children(bar,ControlType.MenuItem).Any(n => !Automation.Compare(n,view) && Popup(n) != null));
            NotEditable(view);
        }

        AutomationElement Branch()
        {
            return Children(menu,ControlType.MenuItem).SingleOrDefault(n =>
                Item(n,"Appearance","monaco-submenu-item"));
        }

        void CheckBranch()
        {
            CheckBar();
            Require(Automation.Compare(menu,Popup(view)) && Automation.Compare(branch,Branch()));
            NotEditable(branch);
            Bounds(branch);
        }

        bool Matches(string name, bool on)
        {
            string prefix = (on ? "\ueab2 " : "") + label;
            return name == prefix || (name.StartsWith(prefix, StringComparison.Ordinal) &&
                                      Binding.IsMatch(name.Substring(prefix.Length)));
        }

        AutomationElement Option()
        {
            return Children(nested,ControlType.CheckBox).SingleOrDefault(n => {
                if (!Has(n,"action-menu-item") || Has(n,"monaco-submenu-item")) return false;
                string name = n.Current.Name;
                return Matches(name, false) || Matches(name, true);
            });
        }

        bool Read()
        {
            CheckBranch();
            Require(Automation.Compare(nested,Popup(menu)) && Popup(nested) == null &&
                    Automation.Compare(option,Option()) && option.Current.IsEnabled &&
                    option.Current.ControlType == ControlType.CheckBox);
            // Electron also advertises ValuePattern on these menu
            // checkboxes. Never request that pattern or its value here.
            object unused;
            Require(!option.TryGetCurrentPattern(TextPattern.Pattern,out unused));
            var edit = new AndCondition(Automation.ControlViewCondition,new OrCondition(
                new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
                new PropertyCondition(AutomationElement.IsPasswordProperty,true)));
            Require(option.FindFirst(TreeScope.Descendants,edit) == null);
            Bounds(option);
            var toggle = (TogglePattern)option.GetCurrentPattern(TogglePattern.Pattern);
            ToggleState state = toggle.Current.ToggleState;
            bool on = state == ToggleState.On;
            // Require agreement between the provider, checked class and
            // VS Code's codicon. A missing pattern never implies off.
            Require((on || state == ToggleState.Off) && Has(option,"checked") == on &&
                    Matches(option.Current.Name, on));
            if (key == "sidebar" || key == "panel")
                Require(Has(work, key == "sidebar" ? "nosidebar" : "nopanel") != on);
            Check();
            return on;
        }

        void Act(AutomationElement item, string caption, Action recheck, bool expand)
        {
            Check();
            var invoke = DefaultAction(item);
            PointAt(Bounds(item),caption);
            recheck();
            if (expand) {
                var pattern = (ExpandCollapsePattern)item.GetCurrentPattern(ExpandCollapsePattern.Pattern);
                var state = pattern.Current.ExpandCollapseState;
                Require(state == ExpandCollapseState.Collapsed || state == ExpandCollapseState.LeafNode);
            }
            Require(++actions <= 7);
            Check();
            invoke.DoDefaultAction();
        }

        public bool Open()
        {
            if (!verifying) stage = "menu";
            Act(view,"View",() => {
                CheckBar();
                Require(Popup(view) == null);
            },true);
            menu = WaitFor(() => Popup(view),1400);
            Require(!cancel.WaitOne(230));
            if (!verifying) stage = "submenu";
            branch = WaitFor(Branch,1200);
            Act(branch,"Appearance",() => {
                CheckBranch();
                Require(Popup(menu) == null);
            },true);
            nested = WaitFor(() => Popup(menu),1400);
            Require(!cancel.WaitOne(230));
            if (!verifying) stage = "control";
            option = WaitFor(Option,1200);
            bool before = Read();
            Require(!cancel.WaitOne(65) && Read() == before);
            return before;
        }

        public void Close(bool current)
        {
            // Only collapse the precise popup pair we just opened. Never
            // send Escape, retry a click or dismiss a replacement popup.
            Act(view,"View",() => Require(Read() == current),false);
            WaitClosed(afterCollapse: true);
        }

        public string Inspect()
        {
            bool current = Open();
            PointAt(Bounds(option), label + (current ? " on" : " off"));
            Require(!cancel.WaitOne(220));
            stage = "close";
            Close(current);
            return "observed " + key + (current ? " 1 " : " 0 ") + Fingerprint();
        }

        void WaitClosed(bool afterCollapse = false)
        {
            // On collapse Electron can recreate the View item in the
            // original toolbar. Bind the receipt to the unique closed item.
            // Never rebind the workbench or the bar on this path.
            view = WaitFor(() => {
                var candidate = afterCollapse ? View() : view;
                return Popup(candidate) == null ? candidate : null;
            },1200);
            CheckBar();
            Require(!cancel.WaitOne(60) && Popup(view) == null);
            CheckBar();
        }

        public void Change(bool before)
        {
            stage = "stale";
            Require(!verifying);
            Console.WriteLine("ready " + Fingerprint() + (before ? " 1" : " 0"));
            Console.Out.Flush();
            Require(Console.ReadLine() == "continue");
            Toggle(before);
            Require(Open() != before);
            Close(!before);
        }

        void Toggle(bool before, int layout = -1)
        {
            Act(option,label,() => {
                Require(Read() == before);
                if (layout >= 0) Require(Visibility() == layout);
                verifying = true;
                stage = "verify";
            },false);
            // A preference change can rebuild the entire menubar. Only after
            // the one authorized toggle, bind a single fresh pair in the same
            // workbench for readback and the undo receipt. No second toggle.
            Require(!cancel.WaitOne(180));
            StillOn(work,null);
            Require(Started() == started);
            bar = Bar();
            view = View();
            WaitClosed();
        }

        int Visibility()
        {
            CheckBar();
            return LayoutState(work);
        }

        static int LayoutState(AutomationElement work)
        {
            string[] classes = work.Current.ClassName.Split(' ');
            Require(classes.Contains("monaco-workbench"));
            return (classes.Contains("nosidebar") ? 0 : 1) | (classes.Contains("nopanel") ? 0 : 2);
        }

        // Discover the layout toolbar by its sibling controls, independent of
        // menu visibility, button order, shortcut text and sidebar position.
        static AutomationElement LayoutButton(AutomationElement work, int bit)
        {
            var rows = Children(work, ControlType.ToolBar).Where(Visible)
                .Select(t => Children(t, ControlType.Button).Where(Visible).ToArray())
                .Where(row => row.Any(b => Has(b, "codicon-configure-layout-icon") ||
                                          b.Current.Name == "Customize Layout..."));
            return rows.SelectMany(row => row).SingleOrDefault(b => {
                string icon = bit == 1 ? @"codicon-panel-(left|right)" : "codicon-panel-layout-icon";
                string title = bit == 1 ? @"Toggle Primary Side ?Bar" : "Toggle Panel";
                return Regex.IsMatch(b.Current.ClassName, @"(?:^| )" + icon + @"(?:-off)?(?: |$)") ||
                       Regex.IsMatch(b.Current.Name, @"\A" + title + @"(?: \([^()]+\))?\z");
            });
        }

        static bool Agrees(AutomationElement button, int bit, int state)
        {
            object pattern;
            return button != null && button.TryGetCurrentPattern(TogglePattern.Pattern,out pattern) &&
                ((TogglePattern)pattern).Current.ToggleState == ((state & bit) != 0 ? ToggleState.On : ToggleState.Off);
        }

        public static string TryToolbar(string[] parts)
        {
            string key = parts[1];
            if (key != "layout" && key != "sidebar" && key != "panel") return null;
            stage = "layout";
            var work = WaitFor(Workbench,1700);
            int mask = key == "layout" ? 3 : key == "sidebar" ? 1 : 2;
            int shift = mask == 2 ? 1 : 0;
            long started = Started();
            string identity;
            using (var sha = SHA256.Create()) {
                string id = String.Join("|", app,pid,root.ToInt64(),started,Runtime(work),"toolbar",key);
                identity = BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(id)))
                    .Replace("-","").ToLowerInvariant();
            }
            Func<int> state = () => {
                StillOn(work,null);
                Require(Started() == started);
                return LayoutState(work);
            };
            int current = state(), initial = (current & mask) >> shift;
            foreach (int bit in new[] {1,2})
                if ((mask & bit) != 0 && !Agrees(LayoutButton(work,bit),bit,current)) return null;
            Require(!cancel.WaitOne(65) && state() == current);
            if (parts[0] == "read") {
                PointAt(Bounds(LayoutButton(work,mask)), mask == 1 ? "Primary Side Bar" : "Panel");
                Require(!cancel.WaitOne(180) && state() == current && Agrees(LayoutButton(work,mask),mask,current));
                return "observed " + key + " " + initial + " " + identity;
            }
            int desired = Int32.Parse(parts[2]);
            if (parts[0] != "set") {
                stage = "stale";
                Require(parts[4] == identity && initial == Int32.Parse(parts[3]));
            }
            if (initial == desired) return "present";
            Console.WriteLine("ready " + identity + " " + initial);
            Console.Out.Flush();
            Require(Console.ReadLine() == "continue");
            foreach (int bit in new[] {1,2}) {
                if ((((initial ^ desired) << shift) & bit) == 0) continue;
                stage = "control";
                var button = LayoutButton(work,bit);
                Require(button != null);
                var toggle = (TogglePattern)button.GetCurrentPattern(TogglePattern.Pattern);
                PointAt(Bounds(button), bit == 1 ? "Primary Side Bar" : "Panel");
                Require(state() == current && Automation.Compare(button,LayoutButton(work,bit)));
                Require(toggle.Current.ToggleState == ((current & bit) != 0 ? ToggleState.On : ToggleState.Off));
                Check();
                stage = "verify";
                toggle.Toggle();
                current ^= bit;
                WaitFor(() => state() == current && Agrees(LayoutButton(work,bit),bit,current) ? work : null, 1500);
                Require(!cancel.WaitOne(90) && state() == current && Agrees(LayoutButton(work,bit),bit,current));
            }
            Require(((current & mask) >> shift) == desired);
            return "verified " + identity;
        }

        public static string Layout(string[] parts)
        {
            int desired = Int32.Parse(parts[2]);
            var menu = new AppearanceMenu("sidebar");
            int initial = menu.Visibility();
            string identity = menu.Fingerprint(true);
            Require(Popup(menu.view) == null && !cancel.WaitOne(65) && menu.Visibility() == initial);
            if (parts[0] == "undo") {
                stage = "stale";
                Require(parts[4] == identity && initial == Int32.Parse(parts[3]) && desired != initial);
            }
            if (initial == desired) return "present";

            // Inspect the entire layout between steps. Each differing bit
            // costs exactly View, Appearance and one verified checkbox.
            int current = initial;
            foreach (int bit in new[] {1, 2}) {
                if (((desired ^ current) & bit) == 0) continue;
                if (bit == 2) menu = new AppearanceMenu("panel");
                Require(menu.Fingerprint(true) == identity && menu.Visibility() == current);
                bool before = menu.Open();
                Require(before == ((current & bit) != 0) && menu.Visibility() == current);
                if (current == initial) {
                    Console.WriteLine("ready " + identity + " " + initial);
                    Console.Out.Flush();
                    Require(Console.ReadLine() == "continue");
                }
                menu.Toggle(before, current);
                current ^= bit;
                Require(menu.Visibility() == current && !cancel.WaitOne(65) && menu.Visibility() == current);
                identity = menu.Fingerprint(true);
            }
            Require(current == desired);
            return "verified " + identity;
        }
    }

    static string CodeAppearance()
    {
        Check();
        stage = "control";
        string line = Console.ReadLine();
        if (line != null && Regex.IsMatch(line, @"\A(?:set layout [0-3]|undo layout [0-3] [0-3] [a-f0-9]{64})\z"))
            return AppearanceMenu.TryToolbar(line.Split(' ')) ?? AppearanceMenu.Layout(line.Split(' '));
        Require(line != null && Regex.IsMatch(line,
            @"\A(?:read [a-z]+|set [a-z]+ [01]|(?:undo|follow) [a-z]+ [01] [01] [a-f0-9]{64})\z"));
        string[] parts = line.Split(' ');
        Require(parts[1] != "layout");
        string toolbar = AppearanceMenu.TryToolbar(parts);
        if (toolbar != null) return toolbar;
        if (parts[0] == "read") return new AppearanceMenu(parts[1]).Inspect();
        bool bound = parts[0] != "set", requested = parts[2] == "1";
        Require(parts[0] != "undo" || parts[2] != parts[3]);
        var target = new AppearanceMenu(parts[1]);
        stage = "stale";
        Require(!bound || target.Fingerprint() == parts[4]);
        bool before = target.Open();
        if (bound && before != (parts[3] == "1")) {
            stage = "stale";
            target.Close(before);
            throw new InvalidOperationException();
        }
        if (before == requested) {
            target.Close(before);
            return "present";
        }
        target.Change(before);
        return "verified " + target.Fingerprint();
    }
}
