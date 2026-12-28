// UI navigation for an explicitly picked editor. Arguments are fixed identifiers.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

static partial class EditorNav
{
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, int which);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);

    static IntPtr root;
    static uint thread;
    static int pid;
    static string app;
    static EventWaitHandle cancel;
    static readonly Stopwatch timer = Stopwatch.StartNew();
    static string stage = "window";
    static InkLayer pointer;
    static readonly Dictionary<string, string> OfficeClasses = new Dictionary<string, string> {
        {"winword", "OpusApp"}, {"excel", "XLMAIN"}, {"powerpnt", "PPTFrameClass"}
    };

    static void Require(bool ok) { if (!ok) throw new InvalidOperationException(); }

    static bool IsWindow(IntPtr h, string category)
    {
        int owner;
        var buffer = new StringBuilder(80);
        return GetWindowThreadProcessId(h, out owner) == thread && owner == pid &&
            GetClassName(h, buffer, buffer.Capacity) > 0 && buffer.ToString() == category &&
            IsWindowVisible(h) && !IsIconic(h);
    }

    static void Check()
    {
        Require(!cancel.WaitOne(0) && timer.ElapsedMilliseconds < 8500 &&
                IsWindow(root, OfficeClasses.ContainsKey(app) ? OfficeClasses[app] :
                         app == "code" ? "Chrome_WidgetWin_1" : "wxWindowNR") &&
                GetWindow(root, 4) == IntPtr.Zero && IsWindowEnabled(root));
    }

    static void PointAt(Rectangle box, string caption)
    {
        Require(box.Width > 0 && box.Height > 0 && box.Width < 4096 && box.Height < 512);
        var screen = System.Windows.Forms.Screen.FromRectangle(box).Bounds;
        Require(screen.Contains(box.Left + box.Width / 2, box.Top + box.Height / 2));
        var ink = Ink.ForControl("point", box, screen, caption);
        float scale = Math.Min(2f, Math.Max(1f, GetDpiForWindow(root) / 96f));
        var bounds = InkLayer.DrawingBounds(ink, screen, scale);
        if (pointer != null) pointer.Dispose();
        pointer = new InkLayer(bounds);
        pointer.Render(g => ink.Paint(g, bounds, scale, 1));
        pointer.ShowPassive();
    }

    static bool AllowedImage(string path)
    {
        if (app != "code" && app != "pcbnew" && app != "eeschema" && app != "vlc" && !OfficeClasses.ContainsKey(app)) return false;
        var roots = new List<string>();
        foreach (var id in new[] {Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86}) {
            string folder = Environment.GetFolderPath(id);
            if (Path.IsPathRooted(folder)) roots.Add(folder);
        }
        if (app == "code") {
            var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if (Path.IsPathRooted(local)) roots.Add(Path.Combine(local, "Programs"));
        }
        string relative = OfficeClasses.ContainsKey(app) ? @"Microsoft Office\root\Office16\" + app + ".exe" :
            app == "vlc" ? @"VideoLAN\VLC\vlc.exe" :
            app == "code" ? @"Microsoft VS Code\Code.exe" : @"KiCad\10.0\bin\" + app + ".exe";
        return roots.Any(folder => String.Equals(Path.Combine(folder, relative), path, StringComparison.OrdinalIgnoreCase));
    }

    static int Main(string[] args)
    {
        try {
            bool overflow = (args.Length == 6 || args.Length == 7) && args[2] == "code" &&
                args.Last() == "allow-overflow" && (Activity.ContainsKey(args[3]) || CodePaths.ContainsKey(args[3]));
            bool view = (args.Length == 6 || args.Length == 7) && args[2] == "code" &&
                args.Last() == "allow-view" && Activity.ContainsKey(args[3]);
            int count = args.Length - (view || overflow ? 1 : 0);
            Require((count == 5 || count == 6) && Regex.IsMatch(args[4], @"\A[a-f0-9]{32}\z"));
            Require(SetProcessDpiAwarenessContext(new IntPtr(-4)));
            pid = int.Parse(args[0]);
            root = new IntPtr(long.Parse(args[1]));
            app = args[2];
            int owner;
            thread = GetWindowThreadProcessId(root, out owner);
            Require(thread != 0 && owner == pid && AllowedImage(Process.GetProcessById(pid).MainModule.FileName));
            using (cancel = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + args[4], EventWaitHandleRights.Synchronize)) {
                Require(!cancel.WaitOne(0));
                if (app == "code" && args[3] == "codeoption") {
                    Require(args.Length == 5);
                    Console.WriteLine(CodeAppearance());
                } else if (app == "code")
                    Console.WriteLine(Code(args[3], count == 6 ? args[5] : null, view || overflow, overflow));
                else if (app == "vlc") {
                    Require(args.Length == 5);
                    Console.WriteLine(new VlcTools(root,pid,cancel,PointAt).Open(args[3]));
                } else if (OfficeClasses.ContainsKey(app)) {
                    Check();
                    stage = "section";
                    var ribbon = new OfficeRibbon(AutomationElement.FromHandle(root), pid, app, Check,
                        (node, caption) => {
                            var r = node.Current.BoundingRectangle;
                            PointAt(new Rectangle((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height), caption);
                        });
                    Console.WriteLine(ribbon.Navigate(args[3], args.Length == 6 ? args[5] : null));
                } else {
                    Require(args.Length == 5);
                    Console.WriteLine(KiCad(args[3]));
                }
            }
            return 0;
        } catch (Exception) { Console.WriteLine(stage); return 1; }
        finally { if (pointer != null) pointer.Dispose(); }
    }
}
