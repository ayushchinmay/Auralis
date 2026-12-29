// Isolated, disposable WPF window. UIA checks and one local navigation button.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Interop;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class SettingsFixture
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

    static int actions;

    static void Check(IntPtr window)
    {
        var api = Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9"),true));
        var helper = Assembly.LoadFrom(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"SettingsPage.exe"));
        var find = helper.GetType("SettingsPage",true).GetMethod("MatchHeading",BindingFlags.Static | BindingFlags.NonPublic);
        int pid = Process.GetCurrentProcess().Id;
        Func<int,string,int[]> match = (p,s) => (int[])find.Invoke(null,new object[] {api,window,p,s});
        int[] id = match(pid,"Sound");
        if (id == null || id.Length == 0 || String.Join(",",id) != String.Join(",",match(pid,"Sound")))
            throw new InvalidOperationException("missing heading");
        foreach (string label in new[] {"Advanced display","Display","Storage","Network","Volume mixer"})
            if (match(pid,label) != null) throw new InvalidOperationException("decoy");
        if (match(0,"Sound") != null) throw new InvalidOperationException("wrong owner");
        var type = helper.GetType("SettingsPage",true);
        const BindingFlags flags = BindingFlags.Static | BindingFlags.NonPublic;
        var module = type.GetMethod("PowerToysHeading",flags);
        Func<int,string,string> observe = (p,s) =>
            (string)module.Invoke(null,new object[] {api,window,p,s});
        if (observe(pid,"Sound") != null) throw new InvalidOperationException("competing headings");
        var link = type.GetMethod("Link",flags);
        Func<int,string,AutomationElement> get = (p,s) =>
            (AutomationElement)link.Invoke(null,new object[] {window,p,s});
        var first = get(pid,"Advanced display");
        if (first == null || get(pid,"Graphics") != null || get(pid,"Volume mixer") != null ||
            get(0,"Advanced display") != null || get(pid,"Storage") != null)
            throw new InvalidOperationException("navigation decoy");
        var invoke = type.GetMethod("InvokeLink",flags);
        Func<Rect,Func<bool>,bool> follow = (rect,valid) =>
            (bool)invoke.Invoke(null,new object[] {window,pid,"Advanced display",first,rect,valid});
        int checks = 0;
        var bounds = first.Current.BoundingRectangle;
        if (follow(Rect.Empty,() => true) || follow(bounds,() => ++checks == 1) || checks != 2 ||
            !follow(bounds,() => true)) throw new InvalidOperationException("guard");
        for (int i = 0; i < 40 && match(pid,"Advanced display") == null; i++) Thread.Sleep(50);
        if (match(pid,"Advanced display") == null || Volatile.Read(ref actions) != 1)
            throw new InvalidOperationException("destination actions=" + actions);
        if (observe(pid,"Advanced display") != null) throw new InvalidOperationException("missing module surface");
        var ui = Application.Current.Dispatcher;
        ui.Invoke(new Action(delegate {
            var panel = (StackPanel)Application.Current.MainWindow.Content;
            panel.Children.Clear();
            var heading = new TextBlock { Text = "Keyboard Manager" };
            AutomationProperties.SetHeadingLevel(heading,AutomationHeadingLevel.Level1);
            panel.Children.Add(heading);
            panel.Children.Add(new Button { Content = "FancyZones" });
            var body = new ScrollViewer { Content = new TextBlock { Text = "FancyZones" }, Height = 100 };
            AutomationProperties.SetAutomationId(body,"PageScrollViewer");
            panel.Children.Add(body);
            panel.UpdateLayout();
        }));
        string moduleId = observe(pid,"Keyboard Manager");
        if (moduleId == null || moduleId != observe(pid,"Keyboard Manager") ||
            observe(pid,"FancyZones") != null || observe(0,"Keyboard Manager") != null)
            throw new InvalidOperationException("module heading");
        ui.Invoke(new Action(delegate {
            var panel = (StackPanel)Application.Current.MainWindow.Content;
            var heading = new TextBlock { Text = "FancyZones" };
            AutomationProperties.SetHeadingLevel(heading,AutomationHeadingLevel.Level1);
            panel.Children.Add(heading);
            panel.UpdateLayout();
        }));
        if (observe(pid,"Keyboard Manager") != null) throw new InvalidOperationException("unstable module");
    }

    [STAThread]
    static int Main(string[] args)
    {
        // The native fixture only accepts the exact Keyboard Manager request.
        // Refuse to create a window unless both directory and desktop agree.
        string desktop = new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory).Name;
        if (args.Length != 1 || args[0] != "--open-settings=KBM" || !Isolated(desktop)) return 2;
        var app = new Application();
        var window = new Window { Width = 500, Height = 420, Left = 24, Top = 24,
            ShowActivated = false, ShowInTaskbar = false, Title = "Settings" };
        var panel = new StackPanel();
        panel.Children.Add(new Button { Content = "Sound" });
        panel.Children.Add(new TextBlock { Text = "Advanced display" });
        foreach (string label in new[] {"Sound","Display","Display","Storage","Network"}) {
            var heading = new TextBlock { Text = label, IsEnabled = label != "Storage" };
            AutomationProperties.SetHeadingLevel(heading,label == "Network"
                ? AutomationHeadingLevel.Level2 : AutomationHeadingLevel.Level1);
            panel.Children.Add(heading);
        }
        panel.Children.Add(new Button { Content = "Graphics" });
        panel.Children.Add(new Button { Content = "Graphics" });
        panel.Children.Add(new Button { Content = "Volume mixer", IsEnabled = false });
        var next = new Button { Content = "Advanced display" };
        next.Click += delegate {
            Interlocked.Increment(ref actions);
            var destination = new TextBlock { Text = "Advanced display" };
            AutomationProperties.SetHeadingLevel(destination,AutomationHeadingLevel.Level1);
            panel.Children.Clear();
            panel.Children.Add(destination);
        };
        panel.Children.Add(next);
        window.Content = panel;
        window.ContentRendered += delegate {
            var handle = new WindowInteropHelper(window).Handle;
            var thread = new Thread(new ThreadStart(delegate {
                string result = "ok";
                try {
                    if (!Isolated(desktop)) throw new InvalidOperationException("desktop");
                    Check(handle);
                } catch (Exception ex) {
                    result = ex.GetBaseException().GetType().Name + " " + ex.GetBaseException().Message;
                }
                File.WriteAllText("heading.txt",result);
                window.Dispatcher.BeginInvoke(new Action(window.Close));
            })) { IsBackground = true };
            thread.Start();
        };
        return app.Run(window);
    }
}
