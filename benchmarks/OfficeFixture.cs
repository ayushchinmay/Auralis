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

    static void Fill(string tab, string group, string label)
    {
        var page = new RibbonTab {Header = tab};
        var section = new RibbonGroup {Header = group};
        var button = new RibbonMenuButton {Label = label};
        AutomationProperties.SetName(button, label);
        var item = new RibbonMenuItem {Header = "Never choose"};
        item.Click += delegate { clicks++; };
        button.Items.Add(item);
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
        observe(0, false);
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

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length != 2 || !Regex.IsMatch(args[0],@"\AOCU-[a-f0-9]{32}\z") ||
            new DirectoryInfo(Environment.CurrentDirectory).Name != args[0]) return 1;
        desk = args[0];
        desktop = GetThreadDesktop(GetCurrentThreadId());
        Check();
        ribbon = new Ribbon();
        Fill("Home", "Styles", "Conditional Formatting");
        Fill("Insert", "Illustrations", "Shapes");
        Fill("Layout", "Page Setup", "Margins");
        Fill("Design", "Customize", "Slide Size");
        Fill("Review", "Comments", "Show");
        Fill("View", "Window", "Freeze Panes");
        ribbon.SelectedIndex = 0;
        var panel = new StackPanel();
        panel.Children.Add(ribbon);
        var password = new PasswordBox();
        AutomationProperties.SetName(password, "Shapes");
        panel.Children.Add(password);
        var outside = new Button { Content = "Shapes" };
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
            using (var f = new FileStream("result.txt", FileMode.CreateNew))
            using (var w = new StreamWriter(f)) w.Write(text);
            ui.BeginInvokeShutdown(DispatcherPriority.Normal);
        });
        worker.IsBackground = true;
        worker.Start();
        Dispatcher.Run();
        return 0;
    }
}
