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
        readonly string key, label, menuName;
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
            menuName = label + (key == "panel" ? " Ctrl+J" : key == "sidebar" ? " Ctrl+B" : "");
            stage = "window";
            started = Started();
            work = WaitFor(Workbench,1700);
            stage = "layout";
            bar = Bar();
            view = View();
        }

        public string Fingerprint()
        {
            // Only stable window and toolbar identities belong in the undo
            // receipt. VS Code recreates its popup elements on each opening.
            string identity = String.Join("|",app,pid,root.ToInt64(),started,Runtime(work),
                                          Runtime(bar),Runtime(view),key);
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

        AutomationElement Option()
        {
            return Children(nested,ControlType.CheckBox).SingleOrDefault(n => {
                if (!Has(n,"action-menu-item") || Has(n,"monaco-submenu-item")) return false;
                string name = n.Current.Name;
                return name == menuName || name == "\ueab2 " + menuName;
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
                    option.Current.Name == (on ? "\ueab2 " : "") + menuName);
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
            Act(option,label,() => {
                Require(Read() == before);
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
            Require(Open() != before);
            Close(!before);
        }
    }

    static string CodeAppearance()
    {
        Check();
        stage = "control";
        string line = Console.ReadLine();
        Require(line != null && Regex.IsMatch(line,
            @"\A(?:read [a-z]+|set [a-z]+ [01]|(?:undo|follow) [a-z]+ [01] [01] [a-f0-9]{64})\z"));
        string[] parts = line.Split(' ');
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
