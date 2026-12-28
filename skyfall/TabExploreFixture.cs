// Independent WPF tab model for the Windows lab. No application input or focus.
using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using Forms = System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class TabExploreFixture
{
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int mode);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Rect box);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int left, top, right, bottom; }

    static int selections, actions;

    static bool Outside(IntPtr window)
    {
        Rect box;
        return GetForegroundWindow() != window && GetWindowRect(window, out box) &&
            box.right < Forms.SystemInformation.VirtualScreen.Left;
    }

    static Button ActionButton(string title)
    {
        var button = new Button { Content = title, Height = 26 };
        button.Click += delegate { ++actions; };
        return button;
    }

    static TabItem Page(string title, params Control[] items)
    {
        var panel = new StackPanel();
        foreach (var item in items) panel.Children.Add(item);
        return new TabItem { Header = title, Content = panel };
    }

    static TabItem Playback(bool? initial = false)
    {
        var mute = new CheckBox { Content = "Mute", Height = 26, IsChecked = initial };
        mute.Checked += delegate { ++actions; };
        mute.Unchecked += delegate { ++actions; };
        mute.Indeterminate += delegate { ++actions; };
        return Page("Playback", mute);
    }

    static TabControl MakeTabs()
    {
        var password = new PasswordBox { Height = 26 };
        AutomationProperties.SetName(password, "Balance");
        password.PasswordChanged += delegate { ++actions; };
        var edit = new TextBox { Text = "Synthetic entry", Height = 26 };
        AutomationProperties.SetName(edit, "Width");
        edit.TextChanged += delegate { ++actions; };
        var disabled = ActionButton("Dormant");
        disabled.IsEnabled = false;
        var landscape = new RadioButton { Content = "Landscape", Height = 26 };
        landscape.Checked += delegate { ++actions; };
        var tabs = new TabControl();
        // This same-label button must not mask the checkbox on the second page.
        tabs.Items.Add(Page("General", ActionButton("Mute")));
        tabs.Items.Add(Playback());
        tabs.Items.Add(Page("Recording", ActionButton("Monitor"), landscape));
        tabs.Items.Add(Page("Advanced", ActionButton("Zoom in"), ActionButton("Channels"),
                            ActionButton("Channels"), password, edit, disabled));
        tabs.SelectedIndex = 0;
        tabs.SelectionChanged += delegate { ++selections; };
        return tabs;
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length != 1 || args[0] != "fixture") return 2;
        var options = new HwndSourceParameters("Open Computer Use tab lab", 1400, 1000);
        options.WindowStyle = unchecked((int)0x80000000); // Initially hidden popup.
        options.ExtendedWindowStyle = 0x08000080; // WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        options.SetPosition(Forms.SystemInformation.VirtualScreen.Left - 3400, 0);
        using (var host = new HwndSource(options))
        {
            if (!Outside(host.Handle)) return 3;
            var tabs = MakeTabs();
            host.RootVisual = tabs;
            ShowWindow(host.Handle, 4); // SW_SHOWNOACTIVATE
            var dispatcher = host.Dispatcher;
            dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, (Action)delegate {
                if (!Outside(host.Handle)) { dispatcher.InvokeShutdown(); return; }
                Console.WriteLine("ready " + host.Handle.ToInt64());
                new Thread(new ThreadStart(delegate {
                    string line;
                    while ((line = Console.ReadLine()) != null)
                    {
                        dispatcher.Invoke((Action)delegate {
                            if (!Outside(host.Handle)) { Console.WriteLine("unsafe"); return; }
                            switch (line)
                            {
                                case "state":
                                    Console.WriteLine("state {0} {1} {2}", tabs.SelectedIndex + 1, selections, actions);
                                    return;
                                case "delayed":
                                case "delayedduplicate":
                                case "delayedempty":
                                    var recording = (StackPanel)((TabItem)tabs.Items[2]).Content;
                                    bool duplicate = line == "delayedduplicate";
                                    if (line == "delayedempty") recording.Children.Clear();
                                    else recording.Children.RemoveAt(0);
                                    var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(205) };
                                    timer.Tick += delegate {
                                        timer.Stop();
                                        recording.Children.Add(ActionButton("Monitor"));
                                        if (duplicate) recording.Children.Add(ActionButton("Monitor"));
                                    };
                                    bool pending = true;
                                    tabs.SelectionChanged += delegate {
                                        if (pending && tabs.SelectedIndex == 2) {
                                            pending = false;
                                            timer.Start();
                                        }
                                    };
                                    break;
                                case "secondmute":
                                    var second = new CheckBox { Content = "Mute", Height = 26, IsChecked = true };
                                    second.Checked += delegate { ++actions; };
                                    second.Unchecked += delegate { ++actions; };
                                    ((StackPanel)((TabItem)tabs.Items[2]).Content).Children.Add(second);
                                    break;
                                case "duplicate": ((TabItem)tabs.Items[2]).Header = "Playback"; break;
                                case "rename": ((TabItem)tabs.Items[1]).Header = "Output"; break;
                                case "replace": tabs.Items[1] = Playback(); break;
                                case "checked":
                                case "mixed":
                                    var page = Playback(line == "checked" ? (bool?)true : null);
                                    var content = page.Content;
                                    page.Content = null;
                                    ((TabItem)tabs.Items[1]).Content = content;
                                    break;
                                case "movezoom":
                                    var advanced = (StackPanel)((TabItem)tabs.Items[3]).Content;
                                    var playback = (StackPanel)((TabItem)tabs.Items[1]).Content;
                                    advanced.Children.RemoveAt(0);
                                    playback.Children.Add(ActionButton("Zoom in"));
                                    break;
                                case "renameadvanced": ((TabItem)tabs.Items[3]).Header = "Extras"; break;
                                case "reorder":
                                    var last = tabs.Items[3];
                                    tabs.Items.RemoveAt(3);
                                    tabs.Items.Insert(1, last);
                                    break;
                                default: Console.WriteLine("invalid"); return;
                            }
                            tabs.UpdateLayout();
                            Console.WriteLine("ok");
                        });
                    }
                    dispatcher.BeginInvoke((Action)dispatcher.InvokeShutdown);
                })) { IsBackground = true }.Start();
            });
            Dispatcher.Run();
        }
        return 0;
    }
}
