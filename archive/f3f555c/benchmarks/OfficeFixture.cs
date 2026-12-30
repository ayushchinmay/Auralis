// Test only, on an offline, non-input desktop. It owns every control that it drives.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Controls.Ribbon;
using System.Windows.Interop;
using System.Windows.Threading;

static class OfficeFixture
{
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint id);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool GetUserObjectInformationW(
        IntPtr h, int kind, StringBuilder s, int bytes, out int length);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW")] static extern bool ReadInputFlag(
        IntPtr h, int kind, out int input, int bytes, out int length);
    static IntPtr desktop, handle;
    static string desk;
    static Ribbon ribbon;
    static readonly List<RibbonMenuButton> menus = new List<RibbonMenuButton>();
    // Fixed cases independent of the catalog embedded in the actual helper.
    // A Quick bar selection supplies only an app and route ID, never a label.
    static readonly string[][] tools = {
        new[]{"winword", "menutopofpage", "Insert", "Header & Footer", "Page Number", "Top of Page"},
        new[]{"excel", "menuhighlightcellsrules", "Home", "Styles", "Conditional Formatting", "Highlight Cells Rules"},
        new[]{"powerpnt", "menualign", "Home", "Drawing", "Arrange", "Align"},
    };
    static string[] tool;
    // A spoken choice may only expand one of these existing fixture menus.
    static readonly string[][] spoken = {
        new[]{"winword", "menumargins", "Layout", "Margins"},
        new[]{"excel", "menufreezepanes", "View", "Freeze Panes"},
        new[]{"powerpnt", "menuslidesize", "Design", "Slide Size"},
    };
    static string[] approved;
    static int clicks;
    static readonly Stopwatch timer = Stopwatch.StartNew();

    static void Require(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }

    static void Check()
    {
        var name = new StringBuilder(128);
        int input, bytes;
        Require(GetUserObjectInformationW(desktop, 2, name, 256, out bytes) && name.ToString() == desk &&
                ReadInputFlag(desktop, 6, out input, 4, out bytes) && input == 0 && timer.ElapsedMilliseconds < 35000,
                "isolation");
    }

    // Use an inline flyout on the non-input desktop. Normal WPF child
    // popups lose mouse capture here. The UIA pattern drives real layout.
    sealed class Flyout : Expander
    {
        sealed class Peer : ExpanderAutomationPeer
        {
            public Peer(Flyout owner) : base(owner) {}
            protected override AutomationControlType GetAutomationControlTypeCore()
            {
                return AutomationControlType.MenuItem;
            }
        }
        protected override AutomationPeer OnCreateAutomationPeer() { return new Peer(this); }
    }

    sealed class MenuHost : RibbonMenuButton
    {
        sealed class Peer : RibbonMenuButtonAutomationPeer
        {
            public Peer(MenuHost owner) : base(owner) {}
            protected override string GetClassNameCore() { return "RibbonMenuButton"; }
        }
        protected override AutomationPeer OnCreateAutomationPeer() { return new Peer(this); }
        protected override bool IsItemItsOwnContainerOverride(object item)
        {
            return item is Flyout || base.IsItemItsOwnContainerOverride(item);
        }
    }

    static void Fill(string tab, string group, string label)
    {
        bool quick = tool != null && tab == tool[2];
        if (quick) { group = tool[3]; label = tool[4]; }
        var page = new RibbonTab {Header = tab};
        var section = new RibbonGroup {Header = group};
        RibbonMenuButton button = quick || (label == "Conditional Formatting" && nested) ?
            new MenuHost {Label = label} : new RibbonMenuButton {Label = label};
        AutomationProperties.SetName(button, label);
        var item = new RibbonMenuItem {Header = "Never choose"};
        item.Click += delegate { clicks++; };
        button.Items.Add(item);
        if (button is MenuHost) {
            foreach (string name in quick ? new[]{tool[5]} :
                     new[]{"Highlight Cells Rules","Color Scales","Color Scales","Data Bars","Icon Sets"}) {
                if (name == "Data Bars") {
                    var command = new RibbonMenuItem {Header = name};
                    AutomationProperties.SetName(command, name);
                    command.Click += delegate { clicks++; };
                    button.Items.Add(command);
                    continue;
                }
                var sub = new Flyout {Header = name, IsEnabled = name != "Icon Sets"};
                AutomationProperties.SetName(sub, name);
                var leaf = new Button {Content = "Never apply"};
                leaf.Click += delegate { clicks++; };
                sub.Content = leaf;
                button.Items.Add(sub);
            }
        }
        section.Items.Add(button);
        page.Items.Add(section);
        ribbon.Items.Add(page);
        menus.Add(button);
    }

    static string Exercise(string task)
    {
        Check();
        var root = AutomationElement.FromHandle(handle);
        int pid = Process.GetCurrentProcess().Id;
        var points = new List<string>();
        Action<AutomationElement,string> point = (node, caption) => {
            Check();
            Require(!node.Current.IsPassword && !node.Current.IsOffscreen && node.Current.Name == caption, "point");
            points.Add(caption);
        };
        var word = new OfficeRibbon(root, pid, "winword", Check, point);
        var excel = new OfficeRibbon(root, pid, "excel", Check, point);
        var slides = new OfficeRibbon(root, pid, "powerpnt", Check, point);
        Action<int,bool> observe = (selected, opened) => ribbon.Dispatcher.Invoke(new Action(() => {
            Require(ribbon.SelectedIndex == selected && clicks == 0, "selection");
            for (int i=0; i<menus.Count; i++)
                Require(menus[i].IsDropDownOpen == (i == selected && opened), "dropdown");
        }));
        Action close = () => ribbon.Dispatcher.Invoke(new Action(() => {
            menus[ribbon.SelectedIndex].IsDropDownOpen = false;
        }));
        Action<Action> refuse = action => {
            try { action(); }
            catch (InvalidOperationException) { return; }
            throw new Exception("not refused");
        };
        if (task == "tools") {
            int index = tool[2] == "Home" ? 0 : 1;
            observe(1-index, false);
            var target = new OfficeRibbon(root, pid, tool[0], Check, point);
            Action<bool> submenu = expanded => ribbon.Dispatcher.Invoke(new Action(() => {
                var sub = menus[index].Items.OfType<Flyout>().Single();
                Require(sub.IsExpanded == expanded && ((Button)sub.Content).IsVisible == expanded, "submenu");
            }));
            Require(target.Navigate(tool[1], null) == "opened", "open");
            observe(index, true);
            submenu(true);
            Require(target.Navigate(tool[1], null) == "present", "repeat");
            Require(points.SequenceEqual(new[]{tool[2],tool[4],tool[5]}), "unexpected ribbon path");
            ribbon.Dispatcher.Invoke(DispatcherPriority.ApplicationIdle, new Action(() => {
                menus[index].Items.OfType<Flyout>().Single().IsExpanded = false;
            }));
            close();
            bool cancelled = false;
            var stop = new OfficeRibbon(root, pid, tool[0], () => { Check(); Require(!cancelled, "stop"); },
                (node, caption) => { cancelled = caption == tool[5]; });
            refuse(() => stop.Navigate(tool[1], null));
            Require(cancelled, "missing stop");
            observe(index, true);
            submenu(false);
            return "ok " + tool[1];
        }
        observe(0, false);
        if (task == "voice-here") {
            int index = approved[0] == "winword" ? 2 : approved[0] == "excel" ? 5 : 3;
            var target = new OfficeRibbon(root, pid, approved[0], Check, point);
            Require(target.Navigate(approved[1], null) == "opened", "voice open");
            observe(index, true);
            Require(target.Navigate(approved[1], null) == "present", "voice repeat");
            observe(index, true);
            Require(root.Current.ProcessId == pid && root.Current.NativeWindowHandle == handle.ToInt32()
                    && points.SequenceEqual(new[]{approved[2],approved[3]}), "wrong voice destination");
            return "ok " + approved[1];
        }
        if (task == "tabs") {
            Require(word.Navigate("tabhome", null) == "present", "home");
            Require(word.Navigate("tabinsert", "tabhome") == "opened", "insert");
            observe(1, false);
            Require(word.Navigate("tablayout", "tabhome") == "changed", "stale");
            observe(1, false);
            Require(word.Navigate("tablayout", "tabinsert") == "opened", "layout");
            observe(2, false);
            Require(points.SequenceEqual(new[]{"Insert", "Layout"}), "wrong tabs");
        } else if (task == "menus") {
            Require(word.Navigate("menumargins", null) == "opened", "margins");
            observe(2, true);
            Require(word.Navigate("menumargins", null) == "present", "already open");
            close();
            Require(excel.Navigate("menuconditionalformatting", null) == "opened", "format");
            observe(0, true);
            close();
            Require(slides.Navigate("menuslidesize", null) == "opened", "slide size");
            observe(3, true);
            Require(points.SequenceEqual(new[]{"Layout","Margins","Home","Conditional Formatting",
                                               "Design","Slide Size"}), "wrong menu");
        } else if (task == "nested") {
            Require(excel.Navigate("tabinsert", null) == "opened", "start");
            string result = excel.Navigate("menuhighlightcellsrules", null);
            Require(result == "opened", "nested " + result);
            observe(0, true);
            ribbon.Dispatcher.Invoke(new Action(() => {
                var sub = (Flyout)menus[0].Items[1];
                Require(sub.IsExpanded && ((Button)sub.Content).IsVisible, "submenu closed");
            }));
            Require(excel.Navigate("menuhighlightcellsrules", null) == "present", "repeat");
            Require(points.SequenceEqual(new[]{"Insert","Home","Conditional Formatting","Highlight Cells Rules"}), "path");
            ribbon.Dispatcher.Invoke(DispatcherPriority.ApplicationIdle, new Action(() => {
                ((Flyout)menus[0].Items[1]).IsExpanded = false;
            }));
            close();
            bool cancelled = false;
            var stop = new OfficeRibbon(root, pid, "excel", () => { Check(); Require(!cancelled, "stop"); },
                (node, caption) => { cancelled = caption == "Highlight Cells Rules"; });
            refuse(() => stop.Navigate("menuhighlightcellsrules", null));
            Require(cancelled, "missing stop");
            refuse(() => excel.Navigate("menucolorscales", null));
            refuse(() => excel.Navigate("menudatabars", null));
            refuse(() => excel.Navigate("menuiconsets", null));
            observe(0, true);
            ribbon.Dispatcher.Invoke(new Action(() => {
                Require(!menus[0].Items.OfType<Flyout>().Any(i => i.IsExpanded), "unexpected expansion");
            }));
        } else if (task == "guards") {
            refuse(() => word.Navigate("menuconditionalformatting", null));
            refuse(() => word.Navigate("tabfile", null));
            refuse(() => excel.Navigate("menudelete", null));
            refuse(() => word.Navigate("tabinsert", "menumargins"));
            Require(points.Count == 0, "invalid pointer");
            bool cancelled = false;
            Action verify = () => { Check(); Require(!cancelled, "cancelled"); };
            var stop = new OfficeRibbon(root, pid, "excel", verify, (node, caption) => { cancelled = true; });
            refuse(() => stop.Navigate("menuconditionalformatting", null));
            Require(cancelled, "never reached menu");
            observe(0, false);
            var moved = new OfficeRibbon(root, pid, "excel", Check, (node, caption) => {
                ribbon.Dispatcher.Invoke(new Action(() => { ribbon.SelectedIndex = 1; }));
            });
            Require(moved.Navigate("menuconditionalformatting", null) == "changed", "changed while pointing");
            observe(1, false);
            ribbon.Dispatcher.Invoke(new Action(() => { ribbon.SelectedIndex = 0; }));
            ribbon.Dispatcher.Invoke(new Action(() => { menus[0].IsEnabled = false; }));
            refuse(() => excel.Navigate("menuconditionalformatting", null));
            ribbon.Dispatcher.Invoke(new Action(() => { Fill("Insert", "Illustrations", "Shapes"); }));
            refuse(() => word.Navigate("menushapes", null));
            observe(0, false);
        } else throw new Exception("invalid task");
        return "ok " + task + " verified, zero item clicks";
    }

    static bool nested;
    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length < 2 || !Regex.IsMatch(args[0],@"\AOCU-[a-f0-9]{32}\z") ||
            new DirectoryInfo(Environment.CurrentDirectory).Name != args[0]) return 1;
        if (args[1] == "tools") {
            if (args.Length != 4) return 1;
            tool = tools.SingleOrDefault(t => t[0] == args[2] && t[1] == args[3]);
            if (tool == null) return 1;
        } else if (args[1] == "voice-here") {
            if (args.Length != 4) return 1;
            approved = spoken.SingleOrDefault(t => t[0] == args[2] && t[1] == args[3]);
            if (approved == null) return 1;
        } else if (args.Length != 2) return 1;
        desk = args[0];
        desktop = GetThreadDesktop(GetCurrentThreadId());
        Check();
        ribbon = new Ribbon();
        nested = args[1] == "nested";
        Fill("Home", "Styles", "Conditional Formatting");
        Fill("Insert", "Illustrations", "Shapes");
        Fill("Layout", "Page Setup", "Margins");
        Fill("Design", "Customize", "Slide Size");
        Fill("Review", "Comments", "Show");
        Fill("View", "Window", "Freeze Panes");
        ribbon.SelectedIndex = tool != null && tool[2] == "Home" ? 1 : 0;
        var panel = new StackPanel();
        panel.Children.Add(ribbon);
        var password = new PasswordBox();
        string decoy = approved != null ? approved[3] : tool == null ? "Shapes" : tool[5];
        AutomationProperties.SetName(password, decoy);
        password.PasswordChanged += delegate { clicks++; };
        panel.Children.Add(password);
        var outside = new Button { Content = decoy };
        outside.Click += delegate { clicks++; };
        panel.Children.Add(outside);
        var window = new Window {Width=1050, Height=340, Left=45, Top=40, Content=panel, ShowActivated=false};
        window.Show();
        handle = new WindowInteropHelper(window).Handle;
        var ui = Dispatcher.CurrentDispatcher;
        var worker = new Thread(delegate() {
            string text;
            try {
                Thread.Sleep(360);
                text = Exercise(args[1]);
                Require(clicks == 0, "unexpected click");
            } catch (Exception e) { text = e.GetType().Name+" "+e.Message; }
            string report = approved != null ? approved[0]+".txt" : tool == null ? "result.txt" : tool[0]+".txt";
            using (var f = new FileStream(report, FileMode.CreateNew))
            using (var w = new StreamWriter(f)) w.Write(text);
            ui.BeginInvokeShutdown(DispatcherPriority.Normal);
        });
        worker.IsBackground = true;
        worker.Start();
        Dispatcher.Run();
        return 0;
    }
}
