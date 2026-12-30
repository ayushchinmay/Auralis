// One bounded, foreground-only Paint gesture sequence. No file or clipboard access.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;

[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]

static class PaintCanvas {
    [DllImport("user32")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint id);
    [DllImport("user32")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32")] static extern IntPtr GetAncestor(IntPtr window, uint flags);
    [DllImport("user32")] static extern int GetSystemMetrics(int index);
    [DllImport("user32")] static extern bool GetCursorPos(out Point point);
    [DllImport("user32")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32")] static extern void mouse_event(uint flags, int x, int y, int data, UIntPtr extra);
    [DllImport("user32")] static extern IntPtr GetDC(IntPtr window);
    [DllImport("user32")] static extern int ReleaseDC(IntPtr window, IntPtr dc);
    [DllImport("gdi32")] static extern uint GetPixel(IntPtr dc, int x, int y);
    static IntPtr hwnd;
    static uint pid;
    static volatile bool cancelled;
    static Point last;
    static Rectangle canvas;
    static Rectangle screen;

    static bool Active() {
        uint owner;
        return !cancelled && GetForegroundWindow() == hwnd &&
               GetWindowThreadProcessId(hwnd, out owner) != 0 && owner == pid &&
               GetAsyncKeyState(27) >= 0 && GetAsyncKeyState(16) >= 0 &&
               GetAsyncKeyState(17) >= 0 && GetAsyncKeyState(18) >= 0 &&
               GetAsyncKeyState(2) >= 0;
    }

    static bool Move(Point next) {
        Point current;
        if (!Active() || !canvas.Contains(next) || !screen.Contains(next) ||
            GetAncestor(WindowFromPoint(next), 2) != hwnd || !GetCursorPos(out current) ||
            (Math.Abs(current.X-last.X)>1 || Math.Abs(current.Y-last.Y)>1)) return false;
        // WinUI Ink requires a real move packet, not a cursor position warp.
        int x = (int)((next.X-screen.Left+.5)*65536/screen.Width);
        int y = (int)((next.Y-screen.Top+.5)*65536/screen.Height);
        mouse_event(0xc001, x, y, 0, UIntPtr.Zero);
        last = next;
        return true;
    }

    static Rectangle Surface(AutomationElement root) {
        var element = root.FindFirst(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.AutomationIdProperty, "image"));
        if (element == null || element.Current.ProcessId != pid || element.Current.IsOffscreen)
            return Rectangle.Empty;
        var b = element.Current.BoundingRectangle;
        int side = (int)(Math.Min(b.Width, b.Height) * .76);
        if (side < 140 || side > 3000) return Rectangle.Empty;
        return new Rectangle((int)(b.X + (b.Width-side)/2), (int)(b.Y + (b.Height-side)/2), side, side);
    }

    static uint Pixel(Point p) {
        if (GetAncestor(WindowFromPoint(p), 2) != hwnd) return 0xffffffff;
        var dc = GetDC(IntPtr.Zero);
        try { return GetPixel(dc, p.X, p.Y); }
        finally { ReleaseDC(IntPtr.Zero, dc); }
    }

    static bool Ink(Point p) {
        if (GetAncestor(WindowFromPoint(p), 2) != hwnd) return false;
        var dc = GetDC(IntPtr.Zero);
        try {
            for (int y=-3; y<=3; y++) for (int x=-3; x<=3; x++)
                if (GetPixel(dc, p.X+x, p.Y+y) < 0xffffff) return true;
            return false;
        } finally { ReleaseDC(IntPtr.Zero, dc); }
    }

    static int Execute(string input) {
        if (!Active() || input == null || input.Length > 1200) return 4;
        screen = new Rectangle(GetSystemMetrics(76),GetSystemMetrics(77),GetSystemMetrics(78),GetSystemMetrics(79));
        var root = AutomationElement.FromHandle(hwnd);
        if (root.Current.ClassName != "MSPaintApp") return 3;
        for (int i=0; i<20; i++) {
            canvas = Surface(root);
            if (!canvas.IsEmpty) break;
            Thread.Sleep(70);
        }
        if (canvas.IsEmpty) return 3;
        var undo = root.FindFirst(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.NameProperty, "Undo"));
        if (undo != null && undo.Current.IsEnabled) return 7;
        var paths = new List<Point[]>();
        foreach (var path in input.Split(';')) {
            var values = Array.ConvertAll(path.Split(','), int.Parse);
            if (values.Length < 4 || values.Length > 30 || values.Length % 2 != 0 || paths.Count >= 14)
                return 3;
            var points = new Point[values.Length/2];
            for (int j=0; j<points.Length; j++) {
                int x = values[2*j], y = values[2*j+1];
                if (x<0 || x>100 || y<0 || y>100) return 3;
                points[j] = new Point(canvas.X+x*(canvas.Width-1)/100, canvas.Y+y*(canvas.Height-1)/100);
            }
            paths.Add(points);
        }
        if (!GetCursorPos(out last) || GetAsyncKeyState(1)<0) return 4;
        foreach (var path in paths)
            foreach (var pt in path)
                if (!Active() || Pixel(pt) != 0xffffff) return 5;
        var tool = root.FindFirst(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.AutomationIdProperty, "PencilTool"));
        if (tool == null) return 3;
        object obj;
        if (tool.TryGetCurrentPattern(TogglePattern.Pattern, out obj)) {
            var pencil = (TogglePattern)obj;
            if (pencil.Current.ToggleState != ToggleState.On) pencil.Toggle();
        } else if (tool.TryGetCurrentPattern(InvokePattern.Pattern, out obj)) {
            ((InvokePattern)obj).Invoke();
        } else return 3;
        Thread.Sleep(90);
        int verified = 0;
        foreach (var path in paths) {
            if (canvas != Surface(root) || GetAsyncKeyState(1)<0 || !Move(path[0])) return 4;
            Thread.Sleep(22);
            if (!Move(path[0])) return 4;
            try {
                mouse_event(2, 0, 0, 0, UIntPtr.Zero);
                Thread.Sleep(16);
                for (int i=1; i<path.Length; i++) {
                    var a=path[i-1]; var b=path[i];
                    int dx=b.X-a.X, dy=b.Y-a.Y;
                    int steps = Math.Max(1, (int)Math.Ceiling(Math.Sqrt(dx*dx+dy*dy)/14));
                    for (int j=1; j<=steps; j++) {
                        if (!Move(new Point(a.X+dx*j/steps, a.Y+dy*j/steps))) return 4;
                        Thread.Sleep(5);
                    }
                    Thread.Sleep(10);
                }
            } finally { mouse_event(4, 0, 0, 0, UIntPtr.Zero); }
            Thread.Sleep(40);
            if (!Active()) return 4;
            int hits = 0;
            for (int j=1; j<path.Length; j++) {
                Point a = path[j-1], b = path[j];
                if (Ink(new Point((a.X+b.X)/2, (a.Y+b.Y)/2))) hits++;
            }
            if (hits*4 >= (path.Length-1)*3) verified++;
            if (verified == 0) return 6;
        }
        return verified == paths.Count ? 0 : 6;
    }

    [MTAThread]
    static int Main(string[] args) {
        try {
            SetProcessDpiAwarenessContext(new IntPtr(-4));
            if (args.Length != 2) return 3;
            pid = uint.Parse(args[0]);
            hwnd = new IntPtr(long.Parse(args[1]));
            var input = Console.ReadLine();
            new Thread(new ThreadStart(delegate {
                try { Console.ReadLine(); }
                finally { cancelled = true; }
            })) { IsBackground = true }.Start();
            return Execute(input);
        } catch (Exception) { return 3; }
    }
}
