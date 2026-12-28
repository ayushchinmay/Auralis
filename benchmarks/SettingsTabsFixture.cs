// Blank independent WPF test application. Report page and event counts
// as numbers only. No desktop data or user profile is needed.
using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Threading;
using System.Windows.Interop;
using System.Runtime.InteropServices;

static class SettingsTabsFixture
{
    [DllImport("user32.dll")] static extern IntPtr CreateMenu();
    [DllImport("user32.dll")] static extern IntPtr CreatePopupMenu();
    [DllImport("user32.dll")] static extern bool SetMenu(IntPtr handle, IntPtr menu);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool AppendMenu(
        IntPtr parent, uint flags, IntPtr child, string label);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool ModifyMenu(
        IntPtr parent, uint index, uint flags, IntPtr child, string label);

    static TabItem Page(string name, object content = null)
    {
        var tab = new TabItem { Header = name, Content = content };
        AutomationProperties.SetName(tab,name);
        return tab;
    }

    static TabControl Group(params TabItem[] pages)
    {
        var strip = new TabControl { Height = 210, Margin = new Thickness(8) };
        foreach (var item in pages) strip.Items.Add(item);
        strip.SelectedIndex = 0;
        return strip;
    }

    public static int Run(Application app, Window window, string mode, Func<bool> isolated)
    {
        var decoy = new Button { Content = "Buffer Size", Margin = new Thickness(8) };
        var edit = new TextBox { Text = "Synthetic value" };
        AutomationProperties.SetName(edit,"MIDI");
        var secret = new PasswordBox();
        AutomationProperties.SetName(secret,"Audio Devices");
        var general = new StackPanel();
        general.Children.Add(decoy);
        general.Children.Add(edit);
        general.Children.Add(secret);
        var display = Group(Page("Renderer"),Page("Colors"),Page("Colours"));
        var devices = Group(Page("Audio Devices"),Page("Audio Buffer Size"),Page("Mixer"));
        var slider = new Slider { Width = 180, Height = 30, Value = 5 };
        AutomationProperties.SetName(slider,"Sample Rate");
        var lazy = Page("Audio");
        var root = Group(Page("General",general), Page("Display",display), lazy, Page("Fonts"),
                         Page("Security",Group(Page("MIDI"))),Page("Hardware",slider));
        root.Height = 320;
        AutomationProperties.SetName(root,mode == "documents" ? "Open documents" : "Settings");
        var change = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(55) };
        change.Tick += delegate {
            if (!System.IO.File.Exists(System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"move.flag")))
                return;
            change.Stop();
            if (!isolated() || root.SelectedIndex != 2) return;
            var old = (TabItem)devices.Items[1];
            old.Header = "Routing";
            AutomationProperties.SetName(old,"Routing");
            AutomationProperties.SetName(slider,"Buffer Size");
            window.UpdateLayout();
            System.IO.File.WriteAllText(System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"moved.flag"),"");
        };
        change.Start();
        int selections = 0, actions = 0, outer = 0, inner = 0, security = 0, loaded = 0;
        Action report = delegate {
            int page = root.SelectedIndex + 1;
            if (page == 2) page = 20 + display.SelectedIndex + 1;
            if (page == 3 && lazy.Content != null) page = 30 + devices.SelectedIndex + 1;
            window.Title = "OCU tree " + String.Join(" ",page,selections,outer,inner,security,loaded,actions);
        };
        var host = window;
        if (mode.StartsWith("menu-",StringComparison.Ordinal)) {
            // Like a normal unowned main window, on the inactive desktop only.
            window.ShowInTaskbar = true;
            window.ShowActivated = true;
            host = new Window { Title = mode == "menu-wrong" ? "Document Options" : "Preferences",
                Width = 605, Height = 390, ShowInTaskbar = false, WindowStartupLocation = WindowStartupLocation.CenterOwner };
            int invoked = 0;
            var decoyButton = new Button { Content = "Preferences" };
            if (mode.StartsWith("menu-bar",StringComparison.Ordinal)) {
                var content = new StackPanel();
                var bar = new ToolBar();
                var settings = new Button { Content = "Preferences" };
                bar.Items.Add(settings);
                content.Children.Add(bar);
                content.Children.Add(decoyButton);
                window.Content = content;
                if (mode == "menu-bar-duplicate") {
                    var duplicate = new Button { Content = "Settings" };
                    duplicate.Click += delegate { ++actions; report(); };
                    bar.Items.Add(duplicate);
                }
                settings.Click += delegate {
                    if (!isolated() || invoked > 0 || mode != "menu-bar") {
                        ++actions; report(); return;
                    }
                    ++invoked;
                    host.Owner = window;
                    host.ShowDialog();
                };
            } else {
                window.Content = decoyButton;
            }
            window.SourceInitialized += delegate {
                if (mode.StartsWith("menu-bar",StringComparison.Ordinal)) return;
                var source = (HwndSource)PresentationSource.FromVisual(window);
                var tools = CreatePopupMenu();
                var editMenu = CreatePopupMenu();
                var bar = CreateMenu();
                if (!(AppendMenu(bar,0x10,editMenu,"&Edit") && AppendMenu(bar,0x10,tools,"&Tools") &&
                      AppendMenu(tools,0,new IntPtr(mode == "menu-collision" ? 100 : 101),"Reset Settings") &&
                      AppendMenu(editMenu,0,new IntPtr(102),"Save") &&
                      AppendMenu(editMenu,mode == "menu-toggle" ? 8u : 0u,new IntPtr(100),"&Preferences\u2026\tCtrl+,") &&
                      (mode != "menu-duplicate" || AppendMenu(tools,0,new IntPtr(103),"Options...")) &&
                      SetMenu(source.Handle,bar))) throw new InvalidOperationException();
                if (mode == "menu-stale") {
                    var rename = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                    rename.Tick += delegate {
                        var folder = AppDomain.CurrentDomain.BaseDirectory;
                        if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(folder,"rename.flag"))) return;
                        rename.Stop();
                        if (ModifyMenu(editMenu,1,0x400,new IntPtr(100),"Save As..."))
                            System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"renamed.flag"),"");
                    };
                    rename.Start();
                }
                source.AddHook(delegate(IntPtr h, int msg, IntPtr w, IntPtr l, ref bool handled) {
                    if (msg != 0x111) return IntPtr.Zero;
                    handled = true;
                    if (!isolated() || invoked > 0 || w.ToInt64() != 100 || l != IntPtr.Zero ||
                        (mode != "menu-pages" && mode != "menu-ai" && mode != "menu-wrong")) {
                        ++actions; report(); return IntPtr.Zero;
                    }
                    ++invoked;
                    host.Owner = window;
                    host.ShowDialog();
                    return IntPtr.Zero;
                });
            };
            decoyButton.Click += delegate { ++actions; report(); };
            window.Loaded += delegate { report(); };
        }
        host.Content = root;
        host.Loaded += delegate {
            root.UpdateLayout();
            decoy.Click += delegate { ++actions; report(); };
            edit.TextChanged += delegate { ++actions; report(); };
            secret.PasswordChanged += delegate { ++actions; report(); };
            slider.ValueChanged += delegate { ++actions; report(); };
            root.SelectionChanged += delegate(object sender, SelectionChangedEventArgs e) {
                ++selections;
                if (e.OriginalSource == root) {
                    ++outer;
                    if (root.SelectedIndex == 4) ++security;
                    if (root.SelectedIndex == 2 && lazy.Content == null) {
                        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(95) };
                        timer.Tick += delegate {
                            timer.Stop();
                            lazy.Content = devices;
                            ++loaded;
                            report();
                        };
                        timer.Start();
                    }
                } else ++inner;
                report();
            };
            report();
        };
        return app.Run(window);
    }
}
