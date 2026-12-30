// Built only inside the private Chrome lab, with a pinned browser PID and desktop.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;

static partial class BrowserNav
{
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out EdgesMotion r);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint tid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode, ExactSpelling=true)] static extern bool GetUserObjectInformationW(IntPtr desk, int index,
        StringBuilder value, int bytes, out int used);
    [DllImport("user32.dll", CharSet=CharSet.Unicode, ExactSpelling=true)] static extern bool GetUserObjectInformationW(IntPtr desk, int index,
        out int active, int bytes, out int used);
    [StructLayout(LayoutKind.Sequential)] struct EdgesMotion { public int l,t,r,b; }
    static Rectangle area;
    static int scene, sample;
    static readonly object sync = new object();
    static string Output(string file)
    {
        return Path.Combine(Directory.GetParent(AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\')).FullName, file);
    }
    static void Pin(IntPtr window)
    {
        Check();
        Require(pid == LabPid && !edge && BrowserWindow(window));
        var desktop = GetThreadDesktop(thread);
        var name = new StringBuilder(100);
        int used, active;
        Require(GetUserObjectInformationW(desktop, 2, name, 200, out used) && name.ToString() == LabDesktop &&
            GetUserObjectInformationW(desktop, 6, out active, 4, out used) && active == 0);
    }
#if CHROME_TRACE_LAB
    // Collect only lab coordinates. Keep disk I/O out of the measured interval.
    static readonly System.Collections.Generic.List<Tuple<long, int, Point>> trace =
        new System.Collections.Generic.List<Tuple<long, int, Point>>(256);
    static void RecordExpansion(bool finished)
    {
        lock (sync) trace.Add(Tuple.Create(timer.ElapsedMilliseconds, finished ? 5 : 4, Point.Empty));
    }
    static void RecordTarget(Point point)
    {
        if (pointer.Painted == null) {
            Require(pid == LabPid && !edge);
            pointer.Painted = (handle, tip, arrived) => {
                lock (sync) if (trace.Count < 512)
                    trace.Add(Tuple.Create(timer.ElapsedMilliseconds, arrived ? 2 : 1, Point.Round(tip)));
            };
        }
        lock (sync) trace.Add(Tuple.Create(timer.ElapsedMilliseconds, 0, point));
    }
    static void WriteTrace()
    {
        Tuple<long, int, Point>[] rows;
        long end;
        lock (sync) {
            end = timer.ElapsedMilliseconds;
            rows = trace.ToArray();
        }
        Pin(root);
        using (var file = File.Open(Output("motion.txt"), FileMode.CreateNew))
        using (var writer = new StreamWriter(file)) {
            foreach (var row in rows)
                writer.WriteLine("{0} {1} {2} {3}", row.Item1, row.Item2, row.Item3.X, row.Item3.Y);
            writer.WriteLine("{0} 3 0 0", end);
        }
    }
#else
    static void Save(Bitmap image, string name)
    {
        using (var file = File.Open(Output(name + ".png"), FileMode.CreateNew))
            image.Save(file, ImageFormat.Png);
    }
    static void Window(Graphics sceneGraphics, IntPtr window)
    {
        Pin(window);
        EdgesMotion rect;
        Require(GetWindowRect(window, out rect));
        int w = rect.r - rect.l, h = rect.b - rect.t;
        Require(w > 0 && h > 0 && w <= 4096 && h <= 3072);
        using (var bits = new Bitmap(w,h,PixelFormat.Format24bppRgb)) {
            using (var g = Graphics.FromImage(bits)) {
                var dc = g.GetHdc();
                try { Require(PrintWindow(window, dc, 2)); }
                finally { g.ReleaseHdc(dc); }
            }
            Pin(window);
            sceneGraphics.DrawImage(bits,rect.l-area.X,rect.t-area.Y,w,h);
        }
    }
    static void Capture(IntPtr[] windows)
    {
        using (var page = new Bitmap(area.Width, area.Height))
        using (var g = Graphics.FromImage(page)) {
            g.Clear(Color.FromArgb(23,29,40));
            foreach (var window in windows) Window(g, window);
            lock (sync) {
                Save(page, "page" + (++scene));
                // Reserve a separate frame budget for each popup. A slow
                // toolbar expansion can spend the entire run on wait pulses.
                sample = 0;
            }
        }
    }
    static void BeginFrame(Rectangle screen)
    {
        Require(screen.Width <= 4096 && screen.Height <= 3072 && !cancel.WaitOne(150));
        area = screen;
        var popups = Windows(true);
        Require(popups.Count == scene);
        Capture(new[] {root}.Concat(popups.AsEnumerable().Reverse()).ToArray());
    }
    internal static void RecordInk(Rectangle rect, Bitmap bitmap)
    {
        lock (sync) {
            if (scene < 1 || scene > 3 || sample >= (scene == 1 ? 18 : 41)) return;
            Save(bitmap, String.Join("_", "ink", scene, (++sample).ToString("D3"),
                rect.X-area.X, rect.Y-area.Y, timer.ElapsedMilliseconds));
        }
    }
    static void FinishFrames(IntPtr task)
    {
        Require(scene == 3 && sample >= 2);
        Capture(new[] {root, task});
    }
#endif
}
