// Lab only. An owned ribbon and observer on a private non-input desktop.
using System;
using System.Diagnostics;
using System.IO.MemoryMappedFiles;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Ribbon;
using System.Windows.Interop;
using System.Windows.Threading;

static partial class ViewVisibility
{
    static int RunRibbon(string desk)
    {
        using (var times = MemoryMappedFile.CreateNew(@"Local\" + desk + "-times", 128))
        using (var worker = Start(desk, "observe-ribbon"))
        {
            if (!worker.WaitForExit(31000)) return 11;
            if (worker.ExitCode != 0) return worker.ExitCode;
            using (var data = times.CreateViewAccessor())
                for (int i = 0; i < 13; i++) Console.WriteLine(data.ReadInt32(i*4));
            return 0;
        }
    }

    static int RibbonFixture(string name)
    {
        using (var ready = EventWaitHandle.OpenExisting(@"Local\" + name + "-ready"))
        using (var change = EventWaitHandle.OpenExisting(@"Local\" + name + "-change"))
        using (var done = EventWaitHandle.OpenExisting(@"Local\" + name + "-done"))
        {
            var options = new HwndSourceParameters("Ribbon fixture", 740, 230);
            options.WindowStyle = unchecked((int)0x80000000);
            options.ExtendedWindowStyle = 0x08000080;
            options.SetPosition(50, 60);
            using (var host = new HwndSource(options))
            {
                var ribbon = new Ribbon();
                var home = new RibbonTab { Header = "Home" };
                var clipboard = new RibbonGroup { Header = "Clipboard" };
                var editing = new RibbonGroup { Header = "Editing" };
                var copy = new RibbonButton { Label = "Copy" };
                AutomationProperties.SetAutomationId(copy, "ExpectedHomeCopy");
                var other = new RibbonButton { Label = "Copy" };
                var paste = new RibbonButton { Label = "Paste" };
                bool clicked = false;
                foreach (var button in new[] { copy, other, paste })
                {
                    AutomationProperties.SetName(button, button.Label);
                    button.Click += delegate { clicked = true; };
                }
                clipboard.Items.Add(copy);
                clipboard.Items.Add(paste);
                editing.Items.Add(other);
                var grid = new RibbonCheckBox { Label = "Grid" };
                var snap = new RibbonRadioButton { Label = "Snap" };
                AutomationProperties.SetName(grid, "Grid");
                AutomationProperties.SetName(snap, "Snap");
                grid.Click += delegate { clicked = true; };
                snap.Click += delegate { clicked = true; };
                editing.Items.Add(grid);
                editing.Items.Add(snap);
                home.Items.Add(clipboard);
                home.Items.Add(editing);
                ribbon.Items.Add(home);
                ribbon.Items.Add(new RibbonTab { Header = "Insert" });
                ribbon.SelectedIndex = 0;
                var panel = new StackPanel();
                panel.Children.Add(ribbon);
                var bar = new ToolBar { Height = 40 };
                AutomationProperties.SetName(bar, "Formatting");
                var align = new Button { Content = "Align", Width = 80 };
                align.Click += delegate { clicked = true; };
                var decoy = new PasswordBox { Width = 98 };
                AutomationProperties.SetName(decoy, "Align");
                bar.Items.Add(align);
                bar.Items.Add(decoy);
                panel.Children.Add(bar);
                // Same group and button labels outside the ribbon. Group-only
                // lookup must abstain. A selected-tab constraint can distinguish them.
                var external = new Button { Content = "Copy", Width = 80, Height = 25 };
                external.Click += delegate { clicked = true; };
                var box = new GroupBox { Header = "Clipboard", Content = external };
                AutomationProperties.SetName(box, "Clipboard");
                panel.Children.Add(box);
                host.RootVisual = panel;
                if (!Isolated(name)) return 12;
                ShowWindow(host.Handle, 4);
                int step = 0;
                var clock = Stopwatch.StartNew();
                var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(15) };
                timer.Tick += delegate {
                    if (done.WaitOne(0) || clock.ElapsedMilliseconds > 28000 || !Isolated(name))
                    {
                        timer.Stop();
                        host.Dispatcher.InvokeShutdown();
                        return;
                    }
                    if (!change.WaitOne(0)) return;
                    step++;
                    if (step == 1) clipboard.Header = "Archive";
                    if (step == 2) editing.Header = "Archive";
                    if (step == 3) editing.Header = "Editing";
                    if (step == 4) clipboard.IsEnabled = false;
                    if (step == 5) { clipboard.IsEnabled = true; home.Header = "Main"; }
                    if (step == 6) ribbon.SelectedIndex = 1;
                    if (step == 7) ribbon.SelectedIndex = 0;
                    ribbon.UpdateLayout();
                    ready.Set();
                };
                timer.Start();
                host.Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, (Action)delegate { ready.Set(); });
                Dispatcher.Run();
                return !clicked && step == 7 && ribbon.SelectedIndex == 0 ? 0 : 13;
            }
        }
    }

    static int ObserveRibbon(string name)
    {
        using (var times = MemoryMappedFile.OpenExisting(@"Local\" + name + "-times"))
        using (var data = times.CreateViewAccessor())
        using (var ready = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\" + name + "-ready"))
        using (var change = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\" + name + "-change"))
        using (var done = new EventWaitHandle(false, EventResetMode.ManualReset, @"Local\" + name + "-done"))
        using (var fixture = Start(name, "ribbon"))
        {
            try
            {
                if (!ready.WaitOne(5000) || !Isolated(name) || fixture.WaitForExit(0)) return 101;
                int result = ControlBridge.CheckRibbon(fixture.Id, Layer, change, ready, data);
                if (result != 0) return result;
                done.Set();
                return fixture.WaitForExit(3000) && fixture.ExitCode == 0 ? 0 : 102;
            }
            finally { done.Set(); }
        }
    }
}

sealed partial class ControlBridge
{
    public static int CheckRibbon(int pid, Func<bool> visible, EventWaitHandle change, EventWaitHandle ready,
                                  MemoryMappedViewAccessor data)
    {
        var bridge = new ControlBridge(pid, IntPtr.Zero, true);
        Func<string,string> encode = text => Convert.ToBase64String(Encoding.UTF8.GetBytes(text));
        Func<string,string,string> lookup = (label, group) => bridge.Respond(
            "within button " + encode(label) + " group " + encode(group));
        Func<string,string,string> nested = (group, tab) => bridge.Respond(
            "within button " + encode("Copy") + " group " + encode(group) + " tab " + encode(tab));
        Func<bool> advance = delegate { change.Set(); return ready.WaitOne(2000); };
        if (bridge.Respond(Lookup("Copy")) != "ambiguous") return 103;
        if (lookup("Copy", "Clipboard") != "ambiguous") return 133;
        if (!bridge.Respond("within button " + encode("Align") + " toolbar " + encode("Formatting"))
                .StartsWith("found button ")) return 121;
        if (bridge.Respond("within button " + encode("Paste") + " toolbar " + encode("Formatting")) != "missing")
            return 122;
        if (!bridge.Respond("within button " + encode("Paste") + " tab " + encode("Home"))
                .StartsWith("found button ")) return 118;
        if (bridge.Respond("within button " + encode("Paste") + " tab " + encode("Insert")) != "missing")
            return 119;
        if (nested("Clipboard", "Insert") != "missing" || nested("Wrong", "Home") != "missing") return 123;
        if (nested("Clipboard", "Password") != "invalid") return 124;
        var editScope = " group " + encode("Editing") + " tab " + encode("Home");
        if (!bridge.Respond("within checkbox " + encode("Grid") + editScope).StartsWith("found checkbox "))
            return 135;
        if (!bridge.Respond("within radio " + encode("Snap") + editScope).StartsWith("found radio "))
            return 136;
        if (bridge.Respond("within link " + encode("Grid") + editScope) != "missing") return 137;
        if (bridge.Respond("within button " + encode("Snap") + editScope) != "missing") return 138;
        var timer = Stopwatch.StartNew();
        for (int i = 0; i < 11; i++)
        {
            timer.Restart();
            if (!nested("Clipboard", "Home").StartsWith("found button ")) return 104;
            data.Write(i*4, (int)(timer.Elapsed.TotalMilliseconds*1000));
            if (bridge.pending.element.Current.AutomationId != "ExpectedHomeCopy") return 134;
        }
        int x = bridge.pending.rect.X;
        if (!lookup("Copy", "Editing").StartsWith("found button ") || bridge.pending.rect.X <= x) return 105;
        if (lookup("Paste", "Editing") != "missing") return 106;
        if (!nested("Clipboard", "Home").StartsWith("found button ")) return 107;
        if (bridge.Respond("show ring") != "scheduled") return 108;
        timer.Restart();
        while (!visible() && timer.ElapsedMilliseconds < 1500) Thread.Sleep(10);
        if (!CompletedHint(bridge, visible)) return 109;
        if (bridge.lastHint == null || !bridge.lastHint.Contains("Copy")) return 120;
        timer.Restart();
        if (!advance()) return 110;
        while (visible() && timer.ElapsedMilliseconds < 650) Thread.Sleep(10);
        if (visible()) return 111;
        data.Write(44, (int)(timer.Elapsed.TotalMilliseconds*1000));
        if (nested("Clipboard", "Home") != "missing" || !lookup("Copy", "Clipboard").StartsWith("found button "))
            return 112;
        if (!lookup("Copy", "Archive").StartsWith("found button ")) return 113;
        if (!advance() || bridge.Respond("show point") != "stale") return 114;
        if (lookup("Paste", "Archive") != "ambiguous") return 115;
        if (nested("Archive", "Home") != "ambiguous") return 125;
        if (!advance() || !lookup("Paste", "Archive").StartsWith("found button ")) return 116;
        if (!advance() || lookup("Paste", "Archive") != "missing" || visible()) return 117;
        if (nested("Archive", "Home") != "missing") return 126;
        if (!advance() || nested("Archive", "Home") != "missing" ||
            !nested("Archive", "Main").StartsWith("found button ")) return 127;
        if (bridge.Respond("show ring") != "scheduled") return 128;
        timer.Restart();
        while (!visible() && timer.ElapsedMilliseconds < 1500) Thread.Sleep(10);
        if (!CompletedHint(bridge, visible)) return 132;
        if (!advance()) return 129;
        timer.Restart();
        while (visible() && timer.ElapsedMilliseconds < 650) Thread.Sleep(10);
        data.Write(48, (int)(timer.Elapsed.TotalMilliseconds*1000));
        if (visible() || nested("Archive", "Main") != "missing") return 130;
        if (!advance() || !nested("Archive", "Main").StartsWith("found button ")) return 131;
        return 0;
    }
}
