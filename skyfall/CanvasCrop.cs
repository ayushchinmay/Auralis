// Optional, one-use, window-owned GDI render. No desktop DC, clipboard, input or file output.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;
#if LOCAL_OCR
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;
#endif

sealed partial class ControlBridge
{
    [StructLayout(LayoutKind.Sequential)]
    struct ClientBounds { public int left, top, right, bottom; }
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr handle, out ClientBounds box);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr handle, ref Point origin);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr handle, IntPtr target, uint flags);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr handle);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr handle);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr handle, uint option);
    [DllImport("gdi32.dll")] static extern bool SetViewportOrgEx(IntPtr dc, int x, int y, IntPtr old);

    sealed class Crop
    {
        internal IntPtr surface;
        internal Rectangle client, area;
        internal int[] id;
        internal byte[] digest;
        internal bool checkedOnce;
        internal Stopwatch clock = Stopwatch.StartNew();
    }
    bool allowCrop;
    Crop reviewedCrop;

    static Rectangle Client(IntPtr handle)
    {
        ClientBounds bounds;
        var origin = Point.Empty;
        if (!GetClientRect(handle, out bounds) || !ClientToScreen(handle, ref origin) ||
            bounds.right < 48 || bounds.bottom < 32 || bounds.right > 16384 || bounds.bottom > 16384)
            return Rectangle.Empty;
        return new Rectangle(origin.X, origin.Y, bounds.right, bounds.bottom);
    }

    bool OwnedSurface(IntPtr handle)
    {
        uint pid;
        return handle != IntPtr.Zero && GetAncestor(handle, 2) == window &&
            GetWindowThreadProcessId(handle, out pid) != 0 && pid == app.Id &&
            IsWindowVisible(handle) && !IsIconic(window) && GetWindow(handle, 5) == IntPtr.Zero;
    }

    bool SafeCanvas(Crop c)
    {
        Owner();
        if (!aware || !OwnedSurface(c.surface) || Client(c.surface) != c.client ||
            !c.client.Contains(c.area) || c.area.Width < 48 || c.area.Height < 32 ||
            c.area.Width > 512 || c.area.Height > 512) return false;
        var item = AutomationElement.FromHandle(c.surface);
        var type = item.Current.ControlType;
        if (!(type == ControlType.Window || type == ControlType.Custom || type == ControlType.Pane ||
              type == ControlType.ToolBar || type == ControlType.Image || type == ControlType.Group) ||
            item.Current.ProcessId != app.Id || new IntPtr(item.Current.NativeWindowHandle) != c.surface ||
            !item.Current.IsEnabled || !Safe(item, false)) return false;
        var identity = item.GetRuntimeId();
        if (identity == null || identity.Length == 0 || (c.id != null && !identity.SequenceEqual(c.id))) return false;
        c.id = identity;
        // A composite provider can hide protected or editable descendants. Accept leaf surfaces only.
        var children = item.FindAll(TreeScope.Children, Condition.TrueCondition);
        foreach (AutomationElement child in children)
        {
            // Non-client window chrome is excluded by PW_CLIENTONLY.
            if (child.Current.ControlType != ControlType.TitleBar ||
                Bounds(child.Current.BoundingRectangle).IntersectsWith(c.area)) return false;
        }
        return OwnedSurface(c.surface) && Client(c.surface) == c.client;
    }

    byte[] Render(Crop c)
    {
        if (!SafeCanvas(c)) return null;
        using (var bitmap = new Bitmap(c.area.Width, c.area.Height, PixelFormat.Format24bppRgb))
        {
            using (var graphics = Graphics.FromImage(bitmap))
            {
                graphics.Clear(Color.Black);
                var dc = graphics.GetHdc();
                try
                {
                    if (!SetViewportOrgEx(dc, c.client.Left - c.area.Left, c.client.Top - c.area.Top, IntPtr.Zero)
                        || !PrintWindow(c.surface, dc, 1)) return null;
                }
                finally { graphics.ReleaseHdc(dc); }
            }
            if (!SafeCanvas(c)) return null;
            // Refuse blank/unsupported renders instead of trying a desktop capture.
            int first = bitmap.GetPixel(0, 0).ToArgb();
            bool varied = false;
            for (int y = 0; !varied && y < bitmap.Height; y += 4)
                for (int x = 0; x < bitmap.Width; x += 4)
                    if (bitmap.GetPixel(x, y).ToArgb() != first) { varied = true; break; }
            if (!varied) return null;
            using (var stream = new MemoryStream())
            {
                bitmap.Save(stream, ImageFormat.Png);
                return stream.ToArray();
            }
        }
    }

    string CaptureCanvas()
    {
        reviewedCrop = null;
        Owner();
        Hit current;
        if (Search(out current) != "missing") return "stale";
        if (!aware || IsIconic(window)) return "blocked";
        var target = window;
        var client = Client(window);
        if (client.IsEmpty) return "blocked";
        bool small = client.Width <= 512 && client.Height <= 512;
        var center = new Point(client.Left + client.Width / 2, client.Top + client.Height / 2);
        if (!small)
        {
            center = Cursor.Position;
            if (!client.Contains(center) || !Owned(center.X, center.Y)) return "blocked";
            target = WindowFromPoint(center);
            client = Client(target);
            if (!client.Contains(center)) return "blocked";
        }
        int width = Math.Min(512, client.Width);
        int height = Math.Min(512, client.Height);
        var area = new Rectangle(
            Math.Max(client.Left, Math.Min(center.X - width / 2, client.Right - width)),
            Math.Max(client.Top, Math.Min(center.Y - height / 2, client.Bottom - height)), width, height);
        var c = new Crop { surface = target, client = client, area = area };
        var image = Render(c);
        if (image == null) return "blocked";
        using (var sha = SHA256.Create()) c.digest = sha.ComputeHash(image);
        reviewedCrop = c;
        return String.Format("png {0} {1} {2}", width, height, Convert.ToBase64String(image));
    }

    byte[] Unchanged(Crop c)
    {
        Hit hit;
        if (c == null || c.clock.ElapsedMilliseconds > 120000 || Search(out hit) != "missing") return null;
        byte[] image = Render(c);
        if (image == null) return null;
        using (var sha = SHA256.Create())
            return sha.ComputeHash(image).SequenceEqual(c.digest) ? image : null;
    }

    string ReadCanvas(string encoded)
    {
        var c = reviewedCrop;
        reviewedCrop = null;
        if (c == null || c.checkedOnce || encoded.Length > 768) return "stale";
        var name = Normalize(new System.Text.UTF8Encoding(false, true).GetString(Convert.FromBase64String(encoded)));
        if (name.Length == 0) return "stale";
        var image = Unchanged(c);
        if (image == null) return "stale";
        c.checkedOnce = true;
        int scale;
        var boxes = ButtonBoxes(image, out scale);
        string result = "unavailable";
#if LOCAL_OCR
        try { result = Recognize(image, name, boxes, scale); }
        catch (Exception) { result = "unavailable"; }
#endif
        if (result == "missing" || result == "unavailable") result += ButtonGrid(boxes);
        if (result != "ambiguous") reviewedCrop = c;
        return result;
    }

    // Keep coordinates local even when a model is needed to read the labels.
    // Use the rectangular protocol only when every row has the same centers.
    static string ButtonGrid(Rectangle[] boxes)
    {
        if (boxes == null) return "";
        var centers = boxes.Select(b => (b.Left + b.Width / 2) + "," + (b.Top + b.Height / 2));
        var rows = boxes.GroupBy(b => b.Top).Select(row => row.Select(b => b.Left + b.Width / 2).ToArray()).ToArray();
        string shape = rows.All(row => row.SequenceEqual(rows[0])) ? rows[0].Length.ToString() : "rows";
        return " " + shape + " " + String.Join(" ", centers);
    }

    static Rectangle[] ButtonBoxes(byte[] image, out int scale)
    {
        scale = 1;
        using (var stream = new MemoryStream(image))
        using (var bitmap = new Bitmap(stream))
        {
            int w = bitmap.Width, h = bitmap.Height;
            var data = bitmap.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            var pixels = new int[w * h];
            try
            {
                if (data.Stride != w * 4) return null;
                Marshal.Copy(data.Scan0, pixels, 0, pixels.Length);
            }
            finally { bitmap.UnlockBits(data); }
            var visited = new bool[pixels.Length];
            var queue = new int[pixels.Length];
            var boxes = new List<Rectangle>();
            int compact = 0;
            int[] steps = { -w, w, -1, 1 };
            for (int p = 0; p < pixels.Length; p++)
            {
                if (visited[p]) continue;
                int left = w, right = 0, top = h, bottom = 0, tail = 1;
                queue[0] = p;
                visited[p] = true;
                for (int head = 0; head < tail; head++)
                {
                    int current = queue[head], x = current % w, y = current / w;
                    left = Math.Min(x, left);
                    right = Math.Max(x, right);
                    top = Math.Min(y, top);
                    bottom = Math.Max(y, bottom);
                    foreach (int step in steps)
                    {
                        int n = current + step;
                        if (n < 0 || n >= pixels.Length || visited[n] || pixels[n] != pixels[p] ||
                            (step == 1 && x == w - 1) || (step == -1 && x == 0)) continue;
                        visited[n] = true;
                        queue[tail++] = n;
                    }
                }
                int width = right - left + 1, height = bottom - top + 1;
                if (width < 36 || height < 20 || top == 0 || left == 0 || bottom == h - 1 || right == w - 1 ||
                    tail < width * height * .65 || tail == width * height) continue;
                boxes.Add(new Rectangle(left, top, width, height));
                if (boxes.Count > 16) return null;
                // Estimate ink height inside the flat fill, ignoring edge antialiasing.
                int first = bottom, last = top;
                for (int y = top + 2; y <= bottom - 2; y++)
                    for (int x = left + 2; x <= right - 2; x++)
                        if (pixels[y * w + x] != pixels[p])
                        {
                            first = Math.Min(first, y);
                            last = y;
                            break;
                        }
                if (last >= first && last - first < 11) compact++;
            }
            if (boxes.Count < 2) return null;
            // Toolbars can wrap or use different widths on each row. Each row
            // must still form a single band of non-overlapping controls.
            var ordered = boxes.OrderBy(b => b.Top).ThenBy(b => b.Left).ToArray();
            for (int i = 1; i < ordered.Length; i++) {
                var prev = ordered[i-1];
                var next = ordered[i];
                if (next.Top == prev.Top) {
                    if (next.Bottom != prev.Bottom || next.Left < prev.Right) return null;
                } else if (next.Top < prev.Bottom) return null;
            }
            if (compact * 2 >= boxes.Count) scale = 2;
            return ordered;
        }
    }

#if LOCAL_OCR
    // OCR may merge neighboring buttons into one line. Use pixel boundaries to
    // separate them and never accept a substring such as Save inside Save As.
    static string ReadButtons(OcrResult result, Rectangle[] boxes, string name, int scale)
    {
        var labels = boxes.Select(b => new List<string>()).ToArray();
        foreach (var line in result.Lines)
        foreach (var word in line.Words)
        {
            var rect = word.BoundingRect;
            for (int i = 0; i < boxes.Length; i++)
            {
                var cell = boxes[i];
                if (rect.Right <= cell.Left * scale || rect.Left >= cell.Right * scale ||
                    rect.Bottom <= cell.Top * scale || rect.Top >= cell.Bottom * scale) continue;
                if (rect.Left < cell.Left * scale || rect.Right > cell.Right * scale ||
                    rect.Top < cell.Top * scale || rect.Bottom > cell.Bottom * scale) return "missing";
                labels[i].Add(word.Text);
            }
        }
        string found = null;
        for (int i = 0; i < boxes.Length; i++)
        {
            if (Normalize(String.Join(" ", labels[i])) != name) continue;
            if (found != null) return "ambiguous";
            var b = boxes[i];
            found = String.Format("point {0} {1}", b.Left + b.Width / 2, b.Top + b.Height / 2);
        }
        if (labels.Any(label => label.Count == 0)) return "missing";
        return found ?? "missing";
    }

    static string Recognize(byte[] image, string name, Rectangle[] boxes, int scale)
    {
        var engine = OcrEngine.TryCreateFromUserProfileLanguages();
        if (engine == null) return "unavailable";
        using (var stream = new MemoryStream(image))
        using (var original = new Bitmap(stream))
        using (var enlarged = scale == 1 ? null : new Bitmap(original, original.Width * scale, original.Height * scale))
        {
            var bitmap = enlarged ?? original;
            var bounds = new Rectangle(0, 0, bitmap.Width, bitmap.Height);
            var data = bitmap.LockBits(bounds, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            byte[] rgba = new byte[bitmap.Width * bitmap.Height * 4];
            try
            {
                if (data.Stride != bitmap.Width * 4) return "unavailable";
                Marshal.Copy(data.Scan0, rgba, 0, rgba.Length);
            }
            finally { bitmap.UnlockBits(data); }
            IBuffer buffer;
            using (var writer = new DataWriter())
            {
                writer.WriteBytes(rgba);
                buffer = writer.DetachBuffer();
            }
            using (var pixels = SoftwareBitmap.CreateCopyFromBuffer(buffer, BitmapPixelFormat.Bgra8,
                bitmap.Width, bitmap.Height, BitmapAlphaMode.Ignore))
            {
                var operation = engine.RecognizeAsync(pixels);
                var timer = Stopwatch.StartNew();
                while (operation.Status == Windows.Foundation.AsyncStatus.Started)
                {
                    if (timer.ElapsedMilliseconds > 2500) { operation.Cancel(); return "unavailable"; }
                    Thread.Sleep(4);
                }
                var result = operation.GetResults();
                if (boxes != null) return ReadButtons(result, boxes, name, scale);
                string found = null;
                foreach (var line in result.Lines)
                {
                    if (line.Words.Count == 0 || line.Words.Count > 12 || Normalize(line.Text) != name) continue;
                    var box = line.Words[0].BoundingRect;
                    foreach (var word in line.Words.Skip(1))
                    {
                        if (word.BoundingRect.Left - box.Right > Math.Max(8, box.Height)) return "missing";
                        box.Union(word.BoundingRect);
                    }
                    if (found != null) return "ambiguous";
                    found = String.Format("point {0} {1}", (int)(box.X + box.Width / 2),
                                          (int)(box.Y + box.Height / 2));
                }
                return found ?? "missing";
            }
        }
    }
#endif

    string MarkCanvas(string[] args, int token)
    {
        var c = reviewedCrop;
        reviewedCrop = null;
        int x, y;
        if (c == null || !c.checkedOnce ||
            !new[] { "point", "ring", "arrow", "pen" }.Contains(args[1]) ||
            !Int32.TryParse(args[2], out x) || !Int32.TryParse(args[3], out y) ||
            x < 0 || x >= c.area.Width || y < 0 || y >= c.area.Height) return "stale";
        if (Unchanged(c) == null) return "stale";
        x += c.area.Left;
        y += c.area.Top;
        var screen = Screen.FromRectangle(c.area).Bounds;
        var box = new Rectangle(x - 18, y - 12, 36, 24);
        if (!screen.Contains(c.area) || !c.area.Contains(box) || !Visible(box)) return "hidden";
        var ink = Ink.ForControl(args[1], box, screen, "Vision estimate");
        var dismissal = activeHint = new HintDismissal();
        var thread = new Thread(new ThreadStart(delegate {
            try
            {
                using (var layer = InkLayer.Present(ink, screen, 1.12f, 2700, () =>
                    Volatile.Read(ref version) == token && OwnedSurface(c.surface) &&
                    Client(c.surface) == c.client && Visible(box), dismissal: dismissal))
                {
                    if (layer.IsDisposed) return;
                    layer.FormClosed += delegate { Application.ExitThread(); };
                    Application.Run();
                }
            }
            catch (Exception) { }
        })) { IsBackground = true };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        return "scheduled";
    }
}
