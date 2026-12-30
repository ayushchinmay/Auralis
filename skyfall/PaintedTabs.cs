// Only explicit header OCR and its reviewed undo can render a tab.
// No desktop DC, saved images, model input, pointer moves or coordinate clicks.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;
#if LOCAL_OCR
using Windows.Media.Ocr;
#endif

sealed partial class TabBridge
{
    static void CheckPaintedLabel(string label)
    {
        Require(label.Length >= 3 && label.Length <= 32 &&
                Regex.IsMatch(label, @"\A[A-Z]+(?: [A-Z]+){0,3}\z") &&
                !Regex.IsMatch(label, @"\b(?:OCR|ACCOUNTS?|SECURITY|PRIVACY|PAYMENT|SIGN IN|AND|THEN)\b"), "protected");
    }

    // A native tab item is often a leaf. Only accept one visible page
    // directly inside the strip, below the headers, with its own HWND.
    // Never search the surrounding dialog or infer ownership by proximity.
    void BindPaintedPage(View view, IntPtr[] known)
    {
#if LOCAL_OCR
        Require(view.pixels != null && known.Length == view.items.Length, "stale");
        var strip = view.stripHandle;
        var client = TabClient(strip);
        int count = 0;
        IntPtr page = IntPtr.Zero;
        for (var child = GetWindow(strip, 5); child != IntPtr.Zero; child = GetWindow(child, 2)) {
            Require(++count <= 64, "protected");
            if (!IsWindowVisible(child)) continue;
            Require(page == IntPtr.Zero, "protected");
            page = child;
        }
        uint pid;
        Edges rect;
        Require(page != IntPtr.Zero && GetAncestor(page, 1) == strip && IsWindowEnabled(page) &&
                GetWindowThreadProcessId(page, out pid) != 0 && pid == app.Id, "protected");
        Require(GetWindowRect(page, out rect), "stale");
        var bounds = Rectangle.FromLTRB(rect.left, rect.top, rect.right, rect.bottom);
        double headerBottom = view.items.Max(item => item.Cached.BoundingRectangle.Bottom);
        Require(bounds.Width > 0 && bounds.Height > 0 && client.Contains(bounds) &&
                rect.top >= headerBottom - 2 && rect.top <= headerBottom + 24 &&
                rect.left - client.Left <= 24 && client.Right - rect.right <= 24 &&
                client.Bottom - rect.bottom <= 24, "protected");
        int index = view.current - 1;
        Require(known[index] == IntPtr.Zero ? !known.Contains(page) : known[index] == page, "stale");
        var root = AutomationElement.FromHandle(page);
        var c = root.Current;
        object ignored;
        Require(c.ProcessId == app.Id && new IntPtr(c.NativeWindowHandle) == page && c.IsEnabled &&
                !c.IsPassword && !c.IsOffscreen &&
                (c.ControlType == ControlType.Pane || c.ControlType == ControlType.Group ||
                 c.ControlType == ControlType.Window) &&
                !root.TryGetCurrentPattern(ValuePattern.Pattern, out ignored) &&
                !root.TryGetCurrentPattern(TextPattern.Pattern, out ignored), "protected");
        view.pageHosts = (IntPtr[])known.Clone();
        view.pageHosts[index] = page;
        view.page = root;
#else
        throw new InvalidOperationException("ocr");
#endif
    }

    void CheckPageControl(View view, AutomationElement parent, AutomationElement control)
    {
#if LOCAL_OCR
        // Every edge of the accessible path, including nested non-editable
        // groups, must be a real parent-child link on the selected page.
        var host = parent == view.page ? view.pageHosts[view.current - 1] : new IntPtr(parent.Cached.NativeWindowHandle);
        var handle = new IntPtr(control.Cached.NativeWindowHandle);
        uint pid;
        Require(handle != IntPtr.Zero && GetWindowThreadProcessId(handle, out pid) != 0 && pid == app.Id &&
                IsWindowVisible(handle) && IsWindowEnabled(handle) &&
                view.page.Current.BoundingRectangle.Contains(control.Cached.BoundingRectangle), "protected");
        Require(GetAncestor(handle, 1) == host, "owner");
#else
        throw new InvalidOperationException("ocr");
#endif
    }

#if LOCAL_OCR
    [StructLayout(LayoutKind.Sequential)]
    struct Edges { public int left, top, right, bottom; }
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, out Edges rect);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Edges rect);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref Point origin);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint flags);
    [DllImport("user32.dll")] static extern int GetWindowLongW(IntPtr h, int index);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    static extern int GetClassName(IntPtr h, StringBuilder name, int size);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint flag);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
    [DllImport("gdi32.dll")] static extern bool SetViewportOrgEx(IntPtr dc, int x, int y, IntPtr previous);

    Rectangle TabClient(IntPtr h)
    {
        CheckOwner();
        uint pid;
        var name = new StringBuilder(256);
        Require(pixelCoordinates && h != IntPtr.Zero && GetAncestor(h, 2) == window &&
                GetWindowThreadProcessId(h, out pid) != 0 && pid == app.Id &&
                IsWindowVisible(h) && IsWindowEnabled(h) && IsWindowVisible(window) &&
                IsWindowEnabled(window) && !IsIconic(window), "owner");
        // Native top-row TCS_OWNERDRAWFIXED only. Reject bottom, vertical,
        // button, multiline and right-to-left layouts.
        Require(GetClassName(h, name, name.Capacity) > 0 &&
                Regex.IsMatch(name.ToString(), @"\A(?:SysTabControl32|WindowsForms10\.SysTabControl32\.app\..+)\z",
                              RegexOptions.IgnoreCase | RegexOptions.CultureInvariant) &&
                (GetWindowLongW(h, -16) & 0x2382) == 0x2000 &&
                (GetWindowLongW(h, -20) & 0x400000) == 0, "ocr");
        Edges rect;
        var origin = Point.Empty;
        Require(GetClientRect(h, out rect) && ClientToScreen(h, ref origin) &&
                rect.right > 0 && rect.bottom > 0, "ocr");
        return new Rectangle(origin.X, origin.Y, rect.right, rect.bottom);
    }

    static void ClearHeader(IntPtr h, Rectangle area)
    {
        int count = 0;
        for (var child = GetWindow(h, 5); child != IntPtr.Zero; child = GetWindow(child, 2)) {
            Require(++count <= 64, "protected");
            if (!IsWindowVisible(child)) continue;
            Edges rect;
            Require(GetWindowRect(child, out rect) &&
                    !area.IntersectsWith(Rectangle.FromLTRB(rect.left, rect.top, rect.right, rect.bottom)), "protected");
        }
    }

    // Print only into a bitmap the size of this header, never a whole page.
    string TabImage(IntPtr h, Rectangle client, Rectangle area, Bitmap image)
    {
        Require(TabClient(h) == client, "stale");
        ClearHeader(h, area);
        using (var g = Graphics.FromImage(image)) {
            g.Clear(Color.Black);
            var dc = g.GetHdc();
            try {
                Require(SetViewportOrgEx(dc, client.X - area.X, client.Y - area.Y, IntPtr.Zero) &&
                        PrintWindow(h, dc, 1), "ocr");
            } finally { g.ReleaseHdc(dc); }
        }
        var data = image.LockBits(new Rectangle(Point.Empty, image.Size), ImageLockMode.ReadOnly, image.PixelFormat);
        try {
            var bytes = new byte[data.Stride * data.Height];
            Marshal.Copy(data.Scan0, bytes, 0, bytes.Length);
            using (var hash = SHA256.Create())
                return Convert.ToBase64String(hash.ComputeHash(bytes));
        } finally { image.UnlockBits(data); }
    }

    static string PrintedName(OcrEngine engine, Bitmap image, Action check)
    {
        using (var large = new Bitmap(image, image.Width * 2, image.Height * 2)) {
            var result = LocalOcr.Read(engine, large, check);
            Require(result.Lines.Count == 1, "ocr");
            var line = result.Lines[0];
            Require(line.Words.Count >= 1 && line.Words.Count <= 4 &&
                    Regex.IsMatch(line.Text, @"\A[A-Za-z]+(?: [A-Za-z]+){0,3}\z"), "ocr");
            foreach (var word in line.Words)
                Require(word.BoundingRect.Left >= 2 && word.BoundingRect.Top >= 2 &&
                        word.BoundingRect.Right <= large.Width - 2 && word.BoundingRect.Bottom <= large.Height - 2, "ocr");
            return SeekLabel(Convert.ToBase64String(Encoding.ASCII.GetBytes(line.Text)));
        }
    }
#endif

    void ReadPainted(AutomationElement strip, View view, View prior, string label, EventWaitHandle stop, bool offerOnly)
    {
#if LOCAL_OCR
        int count = view.items.Length;
        Require(count >= 2 && count <= 8 && view.ids.Length == prior.ids.Length &&
                view.ids.Zip(prior.ids, (a,b) => a.SequenceEqual(b)).All(same => same), "stale");
        var h = new IntPtr(strip.Current.NativeWindowHandle);
        var client = TabClient(h);
        Require(prior.pixels == null || h == prior.stripHandle, "stale");
        view.stripHandle = h;
        var areas = new Rectangle[count];
        for (int i = 0; i < count; ++i) {
            var box = view.items[i].Cached.BoundingRectangle;
            Require(box.Width >= 36 && box.Width <= 280 && box.Height >= 16 && box.Height <= 64 &&
                    box.Top >= client.Top - 2 && box.Bottom <= client.Top + 66, "ocr");
            var area = Rectangle.FromLTRB((int)Math.Ceiling(box.Left) + 3, (int)Math.Ceiling(box.Top) + 2,
                                          (int)Math.Floor(box.Right) - 3, (int)Math.Floor(box.Bottom) - 2);
            Require(client.Contains(area) && (i == 0 || (area.Left >= areas[i-1].Right &&
                    Math.Abs(area.Top - areas[0].Top) <= 4 && Math.Abs(area.Bottom - areas[0].Bottom) <= 4)), "ocr");
            areas[i] = area;
            if (view.headers[i] == null) ClearHeader(h, area);
            if (prior.pixels != null)
                Require((view.headers[i] == null) == (prior.pixels[i] != null), "stale");
        }
        // An ordinary named request may offer the button. Never render a
        // single pixel until a separate, explicit request is received.
        Require(!offerOnly, "unnamed");
        view.pixels = new string[count];
        string sought = label == null ? null : Fingerprint("painted\0" + label);
        OcrEngine engine = null;
        var timer = Stopwatch.StartNew();
        Action check = delegate {
            if (stop != null) CheckInput(stop);
            Require(timer.ElapsedMilliseconds < 3500, "ocr");
        };
        for (int i = 0; i < count; ++i) {
            if (view.headers[i] != null) continue;
            check();
            var area = areas[i];
            using (var image = new Bitmap(area.Width, area.Height, PixelFormat.Format32bppRgb)) {
                var digest = view.pixels[i] = TabImage(h, client, area, image);
                if (prior.pixels != null) {
                    if (prior.pixels[i] == digest) {
                        view.headers[i] = prior.headers[i];
                        if (view.headers[i] == sought) view.namedTab = view.namedTab == 0 ? i + 1 : -1;
                        continue;
                    }
                    // Only the old and new active tabs may change their paint
                    // on selection. Re-read both and require the same labels.
                    Require(stop != null && prior.current != view.current &&
                            (i + 1 == prior.current || i + 1 == view.current), "stale");
                }
                Require(stop != null, "stale");
                if (engine == null) engine = OcrEngine.TryCreateFromUserProfileLanguages();
                Require(engine != null, "ocr");
                string key = PrintedName(engine, image, check);
                view.headers[i] = Fingerprint("painted\0" + key);
                if (key == label) view.namedTab = view.namedTab == 0 ? i + 1 : -1;
            }
        }
        check();
        Require(TabClient(h) == client, "stale");
#else
        throw new InvalidOperationException("ocr");
#endif
    }
}
