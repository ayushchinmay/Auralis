// Isolated, disposable WPF window. Exercise only the private read-only UIA matcher.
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
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length != 1 || !Isolated(args[0])) return 2;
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
        window.Content = panel;
        window.ContentRendered += delegate {
            var handle = new WindowInteropHelper(window).Handle;
            var thread = new Thread(new ThreadStart(delegate {
                string result = "ok";
                try {
                    if (!Isolated(args[0])) throw new InvalidOperationException("desktop");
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
