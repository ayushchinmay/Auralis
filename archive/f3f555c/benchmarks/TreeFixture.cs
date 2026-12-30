// WPF settings fixture. Only numeric state, never editable text, enters the window title.
using System;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class TreeFixture
{
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern bool DesktopName(IntPtr desk, int key, StringBuilder text, int bytes, out int needed);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW", ExactSpelling=true)]
    static extern bool InputDesktop(IntPtr desk, int key, out int flag, int bytes, out int needed);

    static bool Isolated(string name)
    {
        IntPtr desk = GetThreadDesktop(GetCurrentThreadId());
        var actual = new StringBuilder(128);
        int needed, active;
        return Regex.IsMatch(name, @"\AOCU-[0-9a-f]{32}\z") &&
            DesktopName(desk, 2, actual, 256, out needed) && actual.ToString() == name &&
            InputDesktop(desk, 6, out active, 4, out needed) && needed == 4 && active == 0;
    }

    static TreeViewItem Page(int id, string name, params TreeViewItem[] children)
    {
        var item = new TreeViewItem { Header = name, Tag = id };
        AutomationProperties.SetName(item, name);
        foreach (var child in children) item.Items.Add(child);
        return item;
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool stalled = args.Length == 2 && args[1] == "stalled";
        bool discover = stalled || (args.Length == 2 && args[1] == "discover");
        bool tabs = args.Length == 2 && (args[1] == "sheets" || args[1] == "documents" || args[1] == "standalone" ||
            args[1].StartsWith("menu-",StringComparison.Ordinal) || args[1].StartsWith("sidebar",StringComparison.Ordinal));
        if ((!discover && !tabs && args.Length != 1) || !Isolated(args[0])) return 2;
        var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
        var window = new Window {
            Width = 600, Height = 480, Left = 20, Top = 20,
            ShowActivated = false, ShowInTaskbar = false,
            WindowStartupLocation = WindowStartupLocation.Manual
        };
        if (tabs) return SettingsTabsFixture.Run(app,window,args[1],() => Isolated(args[0]));
        var tree = new TreeView { Height = 350, FontSize = 15 };
        AutomationProperties.SetName(tree, "Settings");
        VirtualizingPanel.SetIsVirtualizing(tree, false);
        var overview = Page(1, "Overview");
        var nested = Page(5, "Display", Page(0, "Loading"));
        var audio = Page(7, "Audio", Page(8, "Channels"));
        if (!discover) audio.Items.Add(Page(9, "Channels"));
        var branches = new[] {
            Page(2, "Display", Page(3, "Colors")),
            Page(4, "Preferences", nested),
            nested,
            audio,
            Page(10, "Advanced", Page(11, "Quality")),
            Page(12, "Tools", Page(13, "Fonts"))
        };
        tree.Items.Add(overview);
        foreach (var item in branches) if (item != nested) tree.Items.Add(item);

        // An app upgrade moves Units to another branch and renames it.
        // The observer only creates this marker inside the test profile.
        if (discover) {
            var change = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromMilliseconds(90) };
            change.Tick += delegate {
                if (!System.IO.File.Exists(System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"relocate.flag")))
                    return;
                change.Stop();
                if (!Isolated(args[0]) || tree.SelectedItem == null ||
                    (int)((TreeViewItem)tree.SelectedItem).Tag != 6) return;
                overview.IsSelected = true;
                nested.Items.RemoveAt(0);
                nested.Items.Insert(0,Page(15,"Rulers"));
                branches[0].Items.Add(Page(16,"Measurement units"));
                tree.UpdateLayout();
            };
            change.Start();
        }

        int selections = 0, expansions = 0, collapses = 0, loaded = 0, actions = 0;
        Action report = delegate {
            var selected = tree.SelectedItem as TreeViewItem;
            int mask = 0;
            for (int i = 0; i < branches.Length; i++)
                if (branches[i].IsExpanded) mask |= 1 << i;
            window.Title = String.Format(CultureInfo.InvariantCulture, "OCU tree {0} {1} {2} {3} {4} {5} {6}",
                selected == null ? -1 : (int)selected.Tag, selections, mask, expansions, collapses, loaded, actions);
        };
        nested.Expanded += delegate(object sender, RoutedEventArgs e) {
            if (e.OriginalSource != nested || loaded != 0 || stalled) return;
            var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromMilliseconds(1450) };
            timer.Tick += delegate {
                timer.Stop();
                nested.Items.Clear();
                nested.Items.Add(Page(6, "Units"));
                if (discover) nested.Items.Add(Page(14, "Colors"));
                ++loaded;
                report();
            };
            timer.Start();
        };
        var panel = new StackPanel { Margin = new Thickness(12) };
        var button = new Button { Content = "Colors", Height = 26 };
        button.Click += delegate { ++actions; report(); };
        var edit = new TextBox { Height = 26, Text = "Fixture text" };
        AutomationProperties.SetName(edit, "Missing");
        edit.TextChanged += delegate { ++actions; report(); };
        panel.Children.Add(button);
        panel.Children.Add(edit);
        panel.Children.Add(tree);
        window.Content = panel;
        window.Loaded += delegate {
            overview.IsSelected = true;
            tree.UpdateLayout();
            tree.SelectedItemChanged += delegate { ++selections; report(); };
            tree.AddHandler(TreeViewItem.ExpandedEvent, new RoutedEventHandler(delegate { ++expansions; report(); }));
            tree.AddHandler(TreeViewItem.CollapsedEvent, new RoutedEventHandler(delegate { ++collapses; report(); }));
            report();
        };
        return app.Run(window);
    }
}
