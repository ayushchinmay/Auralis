// Blank independent WPF test application. Report page and event counts
// as numbers only. No desktop data or user profile is needed.
using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Threading;

static class SettingsTabsFixture
{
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
        window.Content = root;
        window.Loaded += delegate {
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
