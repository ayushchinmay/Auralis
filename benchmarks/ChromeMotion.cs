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
            lock (sync) Save(page, "page" + (++scene));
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
            if (scene < 1 || scene > 3 || sample >= 100) return;
            Save(bitmap, String.Join("_", "ink", scene, (++sample).ToString("D3"),
                rect.X-area.X, rect.Y-area.Y, timer.ElapsedMilliseconds));
        }
    }
    static void FinishFrames(IntPtr task)
    {
        Require(scene == 3 && sample >= 3);
        Capture(new[] {root, task});
    }
}
