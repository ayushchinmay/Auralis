// Independent WPF tab model for the Windows lab. No application input or focus.
using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using Forms = System.Windows.Forms;
using Drawing = System.Drawing;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class TabExploreFixture
{
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int mode);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Rect box);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int left, top, right, bottom; }

    static int selections, actions;

    // A standard owner-drawn Win32 strip with no captions in its item
    // records. The visible names exist only in the WM_DRAWITEM handler.
    sealed class PaintedHost : Forms.Form
    {
        [DllImport("user32.dll", CharSet=CharSet.Unicode)]
        static extern IntPtr CreateWindowEx(int flags, string type, string title, int style, int left, int top,
            int width, int height, IntPtr parent, IntPtr id, IntPtr module, IntPtr param);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)]
        static extern IntPtr SendMessage(IntPtr window, int msg, int index, ref TabItemData item);
        [DllImport("user32.dll")]
        static extern IntPtr SendMessage(IntPtr window, int msg, int index, int value);
        [DllImport("user32.dll")] static extern bool InvalidateRect(IntPtr h, IntPtr area, bool erase);
        [DllImport("user32.dll")] static extern IntPtr SetParent(IntPtr child, IntPtr parent);
        [DllImport("comctl32.dll")] static extern bool InitCommonControlsEx(ref Init init);
        [StructLayout(LayoutKind.Sequential)] struct Init { public int size, classes; }
        [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
        struct TabItemData {
            public int mask, state, stateMask;
            public string text;
            public int length, image;
            public IntPtr param;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct DrawItem {
            public int type, id, index, action, state;
            public IntPtr target, dc;
            public Rect box;
            public IntPtr data;
        }
        readonly string[] names = { "General", "Playback", "Recording", "Advanced" };
        readonly Forms.Panel[] pages = new Forms.Panel[4];
        bool freeze;
        IntPtr strip;
        int draws;

        static void AddButton(Forms.Panel page, string label, int y)
        {
            var button = new Forms.Button { Text = label, Left = 20, Top = y, Width = 145, Height = 28 };
            button.Click += delegate { ++actions; };
            page.Controls.Add(button);
        }

        void ShowPage()
        {
            if (freeze) return;
            int current = SendMessage(strip, 0x130b, 0, 0).ToInt32();
            for (int i = 0; i < pages.Length; ++i)
                if (pages[i] != null) ShowWindow(pages[i].Handle, i == current ? 8 : 0);
        }

        void AddPages()
        {
            for (int i = 0; i < pages.Length; ++i) {
                var page = pages[i] = new Forms.Panel { Bounds = new Drawing.Rectangle(5, 43, 550, 192) };
                AddButton(page, i == 1 ? "Monitor" : "Refresh", 14);
                var mute = new Forms.CheckBox { Text = "Mute", Left = 20, Top = 53, Checked = i == 2 };
                mute.CheckedChanged += delegate { ++actions; };
                page.Controls.Add(mute);
                var modes = new Forms.GroupBox { Text = "Mode", Left = 184, Top = 14, Width = 210, Height = 90 };
                var radio = new Forms.RadioButton { Text = "Stereo", Left = 20, Top = 25, Checked = i == 1 };
                radio.CheckedChanged += delegate { ++actions; };
                modes.Controls.Add(radio);
                page.Controls.Add(modes);
                // This input shares a queryable name but must never be read.
                var entry = new Forms.TextBox { AccessibleName = "Monitor", UseSystemPasswordChar = true,
                                                Left = 20, Top = 88, Width = 130 };
                entry.TextChanged += delegate { ++actions; };
                page.Controls.Add(entry);
                Controls.Add(page);
                if (SetParent(page.Handle, strip) == IntPtr.Zero) throw new InvalidOperationException();
            }
            ShowPage();
        }
        protected override void WndProc(ref Forms.Message m)
        {
            if (m.Msg == 0x2b && m.WParam.ToInt32() == 100) {
                ++draws;
                var item = (DrawItem)Marshal.PtrToStructure(m.LParam, typeof(DrawItem));
                var r = item.box;
                using (var g = Drawing.Graphics.FromHdc(item.dc))
                using (var font = new Drawing.Font("Segoe UI", 18, Drawing.GraphicsUnit.Pixel)) {
                    var area = Drawing.Rectangle.FromLTRB(r.left, r.top, r.right, r.bottom);
                    g.FillRectangle(Drawing.Brushes.White, area);
                    Forms.TextRenderer.DrawText(g, names[item.index], font, area, Drawing.Color.Black,
                        Forms.TextFormatFlags.HorizontalCenter | Forms.TextFormatFlags.VerticalCenter);
                }
                m.Result = new IntPtr(1);
                return;
            }
            if (m.Msg == 0x4e && m.WParam.ToInt32() == 100 &&
                Marshal.ReadInt32(m.LParam, 2 * IntPtr.Size) == -551) {
                ++selections;
                ShowPage();
            }
            base.WndProc(ref m);
        }
        protected override void OnShown(EventArgs args)
        {
            base.OnShown(args);
            var init = new Init { size = 8, classes = 8 };
            if (!InitCommonControlsEx(ref init)) { Close(); return; }
            strip = CreateWindowEx(0, "SysTabControl32", "", 0x50002400, 0, 0, 560, 240,
                                   Handle, new IntPtr(100), IntPtr.Zero, IntPtr.Zero);
            if (strip == IntPtr.Zero) { Close(); return; }
            SendMessage(strip, 0x1329, 0, 128 + (36 << 16));
            for (int i = 0; i < names.Length; ++i) {
                var tab = new TabItemData { mask = 1, text = "" };
                if (SendMessage(strip, 0x133e, i, ref tab).ToInt32() != i) { Close(); return; }
            }
            AddPages();
            Refresh();
            Console.WriteLine("ready " + Handle.ToInt64());
            new Thread(new ThreadStart(delegate {
                string line;
                while ((line = Console.ReadLine()) != null)
                    Invoke((Action)delegate {
                        switch (line) {
                            case "renders": Console.WriteLine(draws); return;
                            case "state":
                                Console.WriteLine("state {0} {1} {2}", SendMessage(strip, 0x130b, 0, 0).ToInt32() + 1,
                                                  selections, actions);
                                return;
                            case "duplicate": names[2] = "Playback"; break;
                            case "rename": names[1] = "Output"; break;
                            case "blank": names[1] = ""; break;
                            case "duplicatecontrol": AddButton(pages[1], "Monitor", 120); break;
                            case "twopages": ShowWindow(pages[2].Handle, 8); break;
                            case "freeze": freeze = true; break;
                            case "protected":
                                CreateWindowEx(0, "Edit", "", 0x50000020, 140, 4, 68, 20, strip,
                                               new IntPtr(101), IntPtr.Zero, IntPtr.Zero);
                                break;
                            default: Console.WriteLine("invalid"); return;
                        }
                        InvalidateRect(strip, IntPtr.Zero, true);
                        Refresh();
                        Console.WriteLine("ok");
                    });
                BeginInvoke((Action)Close);
            })) { IsBackground = true }.Start();
        }
    }

    static int Painted()
    {
        Forms.Application.EnableVisualStyles();
        using (var host = new PaintedHost { Text = "Open Computer Use painted tab lab",
                 ClientSize = new Drawing.Size(560, 240) })
            Forms.Application.Run(host);
        return 0;
    }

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
        if (args.Length == 1 && args[0] == "painted") return Painted();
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
