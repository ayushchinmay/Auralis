// Explicit one-stroke annotation mode. All finished drawings are passive, temporary windows.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using UITimer = System.Windows.Forms.Timer;

internal sealed class StrokeWindow : InkLayer
{
    readonly List<Point> points = new List<Point>();
    readonly string tool, caption;
    readonly Color color;
    readonly UITimer timer = new UITimer { Interval = 32 };
    readonly System.Diagnostics.Stopwatch life = System.Diagnostics.Stopwatch.StartNew();
    bool dirty = true, closing;
    public Ink Result;

    public StrokeWindow(Rectangle bounds, string tool, Color color, string caption) : base(bounds, true)
    {
        this.tool = tool;
        this.color = color;
        this.caption = caption;
        Cursor = Cursors.Cross;
        KeyPreview = true;
        timer.Tick += delegate {
            if (life.ElapsedMilliseconds > 15000) { Close(); return; }
            if (!dirty) return;
            try { DrawFrame(); }
            catch (Exception) { Close(); }
        };
        FormClosed += delegate { timer.Dispose(); };
        FormClosing += delegate { closing = true; };
        Deactivate += delegate { if (!closing && !IsDisposed) Close(); };
        KeyDown += delegate(object sender, KeyEventArgs e) { if (e.KeyCode == Keys.Escape) Close(); };
    }

    void DrawFrame()
    {
        dirty = false;
        Render(g => {
            // A faint tint marks the explicit drawing surface. It reads no underlying pixels.
            g.Clear(Color.FromArgb(16, 21, 44, 75));
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            if (points.Count > 0)
                new Ink(tool, color, caption, points.ToArray()).Paint(g, Bounds, 1, 1);
            else
                Ink.Pill(g, (tool == "point" || tool == "text" ? "Click to place" : "Drag to draw") +
                    "   ·   Esc or right-click cancels", new Point(Left + Width / 2 - 195, Top - 5), Bounds, color, 1);
        });
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        try
        {
            TopMost = true;
            DrawFrame();
            timer.Start();
        }
        catch (Exception) { Close(); }
    }
    Point Bound(Point p)
    {
        return new Point(Left + Math.Min(Width - 1, Math.Max(0, p.X)),
                         Top + Math.Min(Height - 1, Math.Max(0, p.Y)));
    }
    protected override void OnMouseDown(MouseEventArgs e)
    {
        if (e.Button != MouseButtons.Left) { Close(); return; }
        Capture = true;
        points.Add(Bound(e.Location));
        dirty = true;
    }
    protected override void OnMouseMove(MouseEventArgs e)
    {
        if (points.Count == 0 || e.Button != MouseButtons.Left) return;
        Extend(e.Location);
    }
    void Extend(Point location)
    {
        Point p = Bound(location);
        if (tool == "pen")
        {
            if (points.Count < 3000 && p != points[points.Count - 1]) points.Add(p);
        }
        else if (points.Count == 1) points.Add(p);
        else points[1] = p;
        dirty = true;
    }
    protected override void OnMouseUp(MouseEventArgs e)
    {
        if (e.Button != MouseButtons.Left || points.Count == 0) { Close(); return; }
        Capture = false;
        points.Add(Bound(e.Location));
        Result = new Ink(tool, color, caption, points.ToArray());
        Close();
    }

    // Exercise coordinate conversion and paint without showing a drawing surface or taking capture.
    internal void TestStroke()
    {
        points.Add(Bound(new Point(5, 5)));
        Extend(new Point(100, 33));
        Extend(new Point(123, 120));
        Extend(new Point(Width + 99, Height));
        if (points.Count != (tool == "pen" ? 4 : 2) ||
            points[points.Count - 1] != new Point(Right - 1, Bottom - 1)) throw new InvalidOperationException();
        DrawFrame();
        if (tool == "ring") OnKeyDown(new KeyEventArgs(Keys.Escape));
        else if (tool == "arrow") OnMouseDown(new MouseEventArgs(MouseButtons.Right, 1, 0, 0, 0));
        else OnMouseUp(new MouseEventArgs(MouseButtons.Left, 1, 80, 60, 0));
        if (!IsDisposed || (Result == null) != (tool == "ring" || tool == "arrow"))
            throw new InvalidOperationException();
    }
}

internal sealed class Annotations : ApplicationContext
{
    readonly Control pump = new Control();
    readonly List<InkLayer> marks = new List<InkLayer>();
    readonly uint owner;
    InkLayer practice;
    StrokeWindow active;
    static readonly Color Blue = Color.FromArgb(30, 112, 252);

    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    // Lab only. Simulate a busy queue which never services low priority WM_TIMER.
    sealed class SkipTimer : IMessageFilter
    {
        public bool PreFilterMessage(ref Message message) { return message.Msg == 0x113; }
    }

    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr window, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr window, int index);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr window, int which);
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LastInput info);
    [StructLayout(LayoutKind.Sequential)]
    struct LastInput { public uint size, tick; }
    [DllImport("user32.dll")] static extern IntPtr GetFocus();
    [DllImport("user32.dll")] static extern IntPtr GetActiveWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Edges rect);
    [StructLayout(LayoutKind.Sequential)]
    struct Edges { public int left, top, right, bottom; }

    Annotations(uint owner) { this.owner = owner; }

    bool Owns(IntPtr handle)
    {
        uint pid;
        return handle != IntPtr.Zero && GetWindowThreadProcessId(handle, out pid) != 0 && pid == owner;
    }

    void HidePractice()
    {
        if (practice != null && !practice.IsDisposed) practice.Close();
        practice = null;
    }

    static string SwitchLine(string key, string value)
    {
        if (value != "on" && value != "off") throw new InvalidOperationException();
        string name;
        switch (key) {
            case "readmemory": name = "Memory Saver"; break;
            case "readenergy": name = "Energy Saver"; break;
            case "readalerts": name = "Performance issue alerts"; break;
            case "readinactive": name = "Inactive tabs appearance"; break;
            case "readgraphics": name = "Graphics acceleration"; break;
            case "readbackground": name = "Background apps"; break;
            case "readtips": name = "Feature notifications"; break;
            case "readprompt": name = "Download prompt"; break;
            case "readdownloads": name = "Show completed downloads"; break;
            case "readhome": name = "Home button"; break;
            case "readtabsearch": name = "Tab search button"; break;
            case "readgroups": name = "Tab groups in bookmarks bar"; break;
            case "readrecent": name = "Recent tab switching"; break;
            default: throw new InvalidOperationException();
        }
        return name + (value == "on" ? "   On" : "   Off");
    }

    internal static Ink ResultMark(string label, bool opened, Rectangle area, float scale,
                                   bool devices = false, bool timing = false, bool switches = false)
    {
        var at = new Point(area.Left + (int)(34 * scale), area.Bottom - (int)(135 * scale));
        var detail = label == "Browser tab" ? (opened ? "Selected" : "Already selected") :
                     (opened ? "Opened" : "Already open");
        if (switches) {
            var fields = label.Split(' ');
            if (fields.Length != 2 && (fields.Length != 4 || fields[0] == fields[2]))
                throw new InvalidOperationException();
            var first = SwitchLine(fields[0],fields[1]);
            label = fields.Length == 2 ? "Chrome settings" : first;
            detail = fields.Length == 2 ? first : SwitchLine(fields[2],fields[3]);
        } else if (timing) {
            if (!System.Text.RegularExpressions.Regex.IsMatch(label, @"\A[1-9][0-9]{3,5} [1-9][0-9]{3,5} [1-9][0-9]{0,3}\z"))
                throw new InvalidOperationException();
            var values = label.Split(' ');
            if (values.Take(2).Any(v => Int32.Parse(v) < 8000 || Int32.Parse(v) > 768000))
                throw new InvalidOperationException();
            label = "Buffer length   " + values[2] + " ms";
            detail = String.Format(System.Globalization.CultureInfo.InvariantCulture,
                "Project {0:N0} Hz   /   Default {1:N0} Hz", Int32.Parse(values[0]), Int32.Parse(values[1]));
        } else if (devices) {
            var states = label.Split(' ');
            if (states.Length != 2 && states.Length != 4) throw new InvalidOperationException();
            var names = new[] { "Camera", "Microphone", "Location", "Notification" };
            for (int i = 0; i < states.Length; i += 2) {
                bool content = states.Length == 2 && (states[i] == "JavaScript" ||
                    states[i] == "Images" || states[i] == "Pop-ups");
                if ((!content && !names.Contains(states[i])) ||
                    (states[i+1] != (content ? "allow" : "ask") && states[i+1] != "block"))
                    throw new InvalidOperationException();
            }
            if (states.Length == 4 && states[0] == states[2]) throw new InvalidOperationException();
            detail = states.Length == 2 ? label :
                states[0] + " " + states[1] + "   /   " + states[2] + " " + states[3];
            label = "Chrome defaults";
        }
        return new Ink("point", Color.FromArgb(59, 220, 166), label + "\n" + detail, at) { Verified = true };
    }

    static Ink LookupMark(string state, Rectangle area, float scale)
    {
        string caption;
        switch (state) {
            case "notab": caption = "No matching tab\nTry a word from its title"; break;
            case "manytabs": caption = "Several tabs match\nAdd more title words"; break;
            case "notext": caption = "No matching text\nTry a shorter phrase"; break;
            case "manyheadings": caption = "Several headings match\nType Under + parent heading"; break;
            case "first": caption = "No earlier match\nTry Find next match"; break;
            case "last": caption = "No later match\nTry Find previous match"; break;
            case "expired": caption = "Search expired\nEnter the phrase again"; break;
            case "changed": caption = "The page or tabs changed\nCheck before retrying"; break;
            case "limited": caption = "Search limit reached\nTry a specific phrase"; break;
            case "unavailable": caption = "Search unavailable\nCheck the browser window"; break;
            case "gamehandoff": caption = "Rule 10 reached\nYour turn to verify"; break;
            case "gamecheck": caption = "Opening paused\nCheck the game editor"; break;
            default: throw new InvalidOperationException();
        }
        var at = new Point(area.Left + (int)(34 * scale), area.Bottom - (int)(135 * scale));
        return new Ink("point", Color.FromArgb(148, 200, 255), caption, at);
    }

    static InkLayer Confirmation(string label, bool opened, Rectangle area, float scale, Func<bool> valid,
                                 bool devices = false, bool timing = false, bool switches = false)
    {
        var ink = ResultMark(label, opened, area, scale, devices, timing, switches);
        return InkLayer.Present(ink, area, scale, ink.ReadMs, valid, true);
    }

    bool Confirm(string command)
    {
        string[] args = command.Split(new[] {' '}, 6);
        uint pid, tick, ownerId;
        long id;
        if (args.Length != 6 || !UInt32.TryParse(args[1], out pid) || pid == 0 ||
            !Int64.TryParse(args[2], out id) || id < 1 || !UInt32.TryParse(args[3], out tick) ||
            (args[4] != "opened" && args[4] != "present" && args[4] != "devices" &&
               args[4] != "timing" && args[4] != "switches" && args[4] != "lookup") ||
            (!System.Text.RegularExpressions.Regex.IsMatch(args[5], @"\A[A-Za-z0-9 ]{2,40}\z") &&
             !(args[4] == "devices" && (args[5] == "Pop-ups allow" || args[5] == "Pop-ups block"))))
            throw new InvalidOperationException();
        IntPtr root = new IntPtr(id), target = GetForegroundWindow();
        uint thread = GetWindowThreadProcessId(root, out ownerId);
        Edges box;
        if (active != null || thread == 0 || ownerId != pid || target == IntPtr.Zero ||
            (args[4] == "lookup" && target != root) ||
            (target != root && GetWindow(target, 4) != root) || !GetWindowRect(target, out box)) return false;
        Func<bool> valid = delegate {
            Edges fresh;
            uint process;
            var input = new LastInput { size = 8 };
            return GetLastInputInfo(ref input) && input.tick == tick && GetForegroundWindow() == target &&
                IsWindowVisible(target) && GetWindowThreadProcessId(target, out process) == thread && process == pid &&
                GetWindowThreadProcessId(root, out process) == thread && process == pid &&
                GetWindowRect(target, out fresh) && fresh.Equals(box);
        };
        if (!valid()) return false;
        var rect = Rectangle.FromLTRB(box.left, box.top, box.right, box.bottom);
        var area = Rectangle.Intersect(rect, Screen.FromRectangle(rect).WorkingArea);
        float scale = Math.Min(2f, Math.Max(1f, GetDpiForWindow(target) / 96f));
        if (area.Width < 340 * scale || area.Height < 185 * scale) return false;
        HidePractice();
        if (args[4] == "lookup") {
            var mark = LookupMark(args[5], area, scale);
            practice = InkLayer.Present(mark, area, scale, Math.Max(2200, mark.ReadMs), valid, true);
        } else {
            practice = Confirmation(args[5], args[4] == "opened", area, scale, valid,
                                    args[4] == "devices", args[4] == "timing", args[4] == "switches");
        }
        return !practice.IsDisposed;
    }

    static bool MemoryText(string data, out string heading, out string detail)
    {
        heading = detail = null;
        if (!System.Text.RegularExpressions.Regex.IsMatch(data,
            @"\A([1-9][0-9]?|100) [1-9][0-9]{0,11} ([1-9][0-9]?|100) [01]\z")) return false;
        var fields = data.Split(' ');
        bool tied = fields[3] == "1";
        if (tied && fields[2] == "1") return false;
        double amount = Int64.Parse(fields[1]) / 1024.0;
        string unit = "MiB";
        if (amount >= 1024) { amount /= 1024; unit = "GiB"; }
        if (amount >= 1024) { amount /= 1024; unit = "TiB"; }
        heading = "Row " + fields[0] + "  \u00b7  " +
                  amount.ToString("N1", System.Globalization.CultureInfo.InvariantCulture) + " " + unit;
        detail = fields[2] == "1" ? "Only visible tab" :
                 (tied ? "Tied for highest" : "Highest") + " of " + fields[2] + " visible tabs";
        return true;
    }

    static bool CpuText(string data, out string heading, out string detail)
    {
        heading = detail = null;
        if (!System.Text.RegularExpressions.Regex.IsMatch(data,
            @"\A([1-9][0-9]?|100) (0|[1-9][0-9]{0,4}) ([1-9][0-9]?|100) [01] (0|[1-9][0-9]?)\z")) return false;
        var fields = data.Split(' ');
        bool tied = fields[3] == "1";
        int count = Int32.Parse(fields[2]), missing = Int32.Parse(fields[4]);
        if ((tied && count == 1) || count + missing > 100) return false;
        heading = "Row " + fields[0] + "  \u00b7  " +
                  (Int32.Parse(fields[1]) / 10.0).ToString("F1", System.Globalization.CultureInfo.InvariantCulture) + "% CPU";
        detail = missing > 0 ? (tied ? "Tied" : count == 1 ? "1 reading" : "Highest of " + count) +
                               "  \u00b7  " + missing + " unavailable" :
                 count == 1 ? "Only visible tab" :
                 (tied ? "Tied for highest" : "Highest") + " of " + count + " visible tabs";
        return true;
    }

    static bool BothText(string data, out string heading, out string detail)
    {
        heading = detail = null;
        var parts = data.Split(' ');
        string ignored;
        if (parts.Length != 9 ||
            !CpuText(String.Join(" ", parts, 0, 5), out heading, out ignored) ||
            !MemoryText(String.Join(" ", parts, 5, 4), out detail, out ignored) ||
            Int32.Parse(parts[2]) + Int32.Parse(parts[4]) != Int32.Parse(parts[7])) return false;
        if (parts[3] == "1") heading += " (tie)";
        if (parts[8] == "1") detail += " (tie)";
        if (parts[4] != "0") heading += " (partial)";
        return true;
    }

    static bool CapacityText(string data, out string heading, out string detail)
    {
        heading = detail = null;
        if (!System.Text.RegularExpressions.Regex.IsMatch(data,
            @"\A[1-9][0-9]{0,18} (ram|disk|vram) [0-9]{1,7} [1-9][0-9]{0,6} [0-9]{1,7}\z")) return false;
        var parts = data.Split(' ');
        int free = Int32.Parse(parts[2]), total = Int32.Parse(parts[3]), installed = Int32.Parse(parts[4]);
        bool ram = parts[1] == "ram";
        if (free > total || (installed != 0 && (!ram || installed < total))) return false;
        var culture = System.Globalization.CultureInfo.InvariantCulture;
        heading = (ram ? "RAM   " : parts[1] == "vram" ? "VRAM   " : "Windows drive   ") +
                  ((installed > 0 ? installed : total) / 10.0).ToString("F1", culture) + " GiB";
        detail = (free / 10.0).ToString("F1", culture) + " GiB available";
        if (ram && installed == 0) heading = "Usable " + heading;
        return true;
    }

    static bool Busy(string state)
    {
        return state == "recognizing" || state == "thinking" || state == "running";
    }

    static bool CursorResult(string state)
    {
        return state == "verified" || state == "check" || state == "stopped";
    }

    // Carry the live glint through the handoff. Slow it to a stop over
    // 320 ms, then leave the native layer untouched until the final fade.
    internal static int SettlePhase(int start, long ms, double speed)
    {
        if (speed <= 0 || start < 0) return -1;
        double t = Math.Min(1, ms / (320 * speed));
        return (start + (int)Math.Round(10 * t * (2 - t))) % 120;
    }

    internal static byte TaskOpacity(long remaining, double speed)
    {
        return speed <= 0 ? (byte)255 : (byte)Math.Round(255 * Ink.Ease(remaining / (160 * speed)));
    }

    static bool VoicePrompt(string state)
    {
        return state == "missed" || state == "review" || state == "choose" || state == "reuse" || state == "scope";
    }

    // Use elapsed time so a busy UI thread skips missed frames instead of queuing them.
    internal static int TaskFrame(string state, long ms, double speed)
    {
        if (speed <= 0) return -1;
        int frame = (int)(ms / (16 * speed));
        if (Busy(state)) return VoiceBadge.Phase(ms, speed);
        if (state == "verified" || state == "cpu" || state == "memory" || state == "both" || state == "capacity")
            return Math.Min(12, frame);
        return -1;
    }

    internal static void PaintTask(Graphics g, Rectangle bounds, float scale, int step, int total,
                                   string state, string app, int frame = -1, int phase = -1, int seconds = 0)
    {
        g.TranslateTransform(bounds.Left, bounds.Top);
        g.ScaleTransform(scale, scale);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        if (Busy(state) || CursorResult(state)) {
            VoiceBadge.Activity(g, state, app, step, total, Busy(state) ? frame : phase, mark: frame, seconds: seconds);
            return;
        }
        Color accent = Color.FromArgb(112, 223, 204);
        string heading = "", detail = "";
        bool prompt = VoicePrompt(state);
        if (prompt) {
            accent = Color.FromArgb(148, 200, 255);
            switch (state) {
                case "missed":
                    heading = "No clear command";
                    detail = "Try again or type in Ask";
                    accent = Color.FromArgb(255, 185, 134);
                    break;
                case "scope":
                    heading = "Check the request";
                    detail = "See Ask for the next step";
                    break;
                case "choose":
                    heading = "Review the options";
                    detail = "Choose Open with AI in Ask";
                    accent = Color.FromArgb(185, 165, 255);
                    break;
                case "reuse":
                    heading = "Saved views ready";
                    detail = "Choose Reuse views in Ask";
                    break;
                default:
                    heading = "Review what I heard";
                    detail = "Check your request in the panel";
                    break;
            }
        }
        if (state == "memory" && !MemoryText(app, out heading, out detail)) return;
        if (state == "capacity" && !CapacityText(app, out heading, out detail)) return;
        if (state == "both" && !BothText(app, out heading, out detail)) return;
        if (state == "cpu" && !CpuText(app, out heading, out detail)) return;
        using (var body = VoiceBadge.Round(2, 2, 268, 62, 17))
        using (var bg = new SolidBrush(Color.FromArgb(249, 17, 23, 35)))
        using (var border = new Pen(Color.FromArgb(68, 82, 104)))
        using (var track = new Pen(Color.FromArgb(61, 76, 97), 3))
        using (var line = new Pen(accent, 3) { StartCap = LineCap.Round, EndCap = LineCap.Round })
        using (var muted = new SolidBrush(Color.FromArgb(187, 201, 221)))
        using (var color = new SolidBrush(accent))
        using (var title = new Font("Segoe UI", (state == "both" || state == "capacity") ? (heading.Length > 30 ? 11 : 13) : 15, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var small = new Font("Segoe UI", 12, FontStyle.Regular, GraphicsUnit.Pixel))
        {
            g.FillPath(bg, body);
            g.DrawPath(border, body);
            if (!prompt) g.DrawEllipse(track, 17, 18, 30, 30);
            if (prompt) {
                // A speech bubble keeps review prompts distinct from verified results.
                using (var bubble = VoiceBadge.Round(17, 19, 30, 25, 8)) {
                    g.FillPath(bg, bubble);
                    g.DrawPath(line, bubble);
                }
                g.DrawLines(line, new[] {new Point(24, 44), new Point(23, 49), new Point(31, 44)});
                for (int i = 0; i < 3; i++) g.FillEllipse(color, 23 + 7*i, 30, 4, 4);
            } else {
                g.DrawEllipse(line, 17, 18, 30, 30);
                float t = frame < 0 ? 1 : (float)Ink.Ease(frame / 12.0);
                float down = Math.Min(1, 3*t), up = Math.Max(0, (3*t - 1)/2);
                if (up > 0)
                    g.DrawLines(line, new[] { new PointF(25, 33), new PointF(30, 38),
                                              new PointF(30 + 9*up, 38 - 10*up) });
                else if (down > 0) g.DrawLine(line, 25f, 33f, 25 + 5*down, 33 + 5*down);
            }
            g.DrawString(heading, title, Brushes.White, 59, 11);
            g.DrawString(detail, small, muted, 60, 34);
        }
    }

    static InkLayer TaskLayer(Rectangle bounds, float scale, int step, int total, string state, string app,
                              Func<bool> valid)
    {
        if (bounds.IsEmpty || !valid()) return null;
        var layer = new InkLayer(bounds);
        try {
            bool busy = Busy(state), result = CursorResult(state);
            int lifetime = state == "thinking" ? 120000 : busy ? 10000 : result ? 2200 : VoicePrompt(state) ? 3500 : 4500;
            double speed = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION"));
            int frame = busy ? VoiceBadge.ActivityFrame(speed) : TaskFrame(state, 0, speed);
            int start = result ? VoiceBadge.ActivityFrame(speed) : -1, phase = start;
            byte opacity = 255;
            int seconds = 0;
            Action draw = () => layer.Render(g => PaintTask(g, bounds, scale, step, total, state, app, frame, phase, seconds), opacity);
            draw();
            if (!valid()) { layer.Dispose(); return null; }
            var clock = System.Diagnostics.Stopwatch.StartNew();
            var timer = new UITimer { Interval = speed > 0 ? 15 : 32 };
            timer.Tick += delegate {
                long ms = clock.ElapsedMilliseconds;
                if (!valid() || ms >= lifetime) {
                    layer.Close();
                    return;
                }
                int next = busy ? VoiceBadge.ActivityFrame(speed) : TaskFrame(state, ms, speed);
                int glint = SettlePhase(start, ms, speed);
                byte alpha = result ? TaskOpacity(lifetime - ms, speed) : (byte)255;
                int elapsed = state == "thinking" ? (int)(ms / 1000) : 0;
                if (frame != next || phase != glint || opacity != alpha || elapsed != seconds) {
                    seconds = elapsed;
                    frame = next;
                    phase = glint;
                    opacity = alpha;
                    try { draw(); } catch (Exception) { layer.Close(); }
                }
            };
            layer.Disposed += delegate { timer.Dispose(); };
            layer.ShowPassive();
            timer.Start();
            return layer;
        } catch { layer.Dispose(); throw; }
    }

    bool TaskStatus(string line)
    {
        string[] parts = line.Split(new[] {' '}, 6);
        IntPtr window = GetForegroundWindow();
        long expected;
        uint tick;
        int step, total;
        string heading, detail;
        if (parts.Length != 6 || !UInt32.TryParse(parts[1], out tick) ||
            !Int32.TryParse(parts[2], out step) || !Int32.TryParse(parts[3], out total) ||
            step < 1 || total < step || total > 16 ||
            (!VoicePrompt(parts[4]) && !new[] {"thinking", "recognizing", "running", "verified", "stopped", "check", "memory", "cpu", "both", "capacity"}.Contains(parts[4])) ||
            ((VoicePrompt(parts[4]) || parts[4] == "recognizing") && !Owns(window)) ||
            ((parts[4] == "verified" || parts[4] == "memory" || parts[4] == "cpu" || parts[4] == "both") && step != total) ||
            (parts[4] == "thinking" || parts[4] == "recognizing" || VoicePrompt(parts[4]) ? (total != 1 || !Int64.TryParse(parts[5], out expected) ||
                                      expected <= 0 || expected != window.ToInt64()) :
             parts[4] == "capacity" ? (total != 1 || !Owns(window) ||
                !CapacityText(parts[5], out heading, out detail) ||
                !Int64.TryParse(parts[5].Split(' ')[0], out expected) || expected != window.ToInt64()) :
             parts[4] == "both" ? !BothText(parts[5], out heading, out detail) :
             parts[4] == "cpu" ? !CpuText(parts[5], out heading, out detail) :
             parts[4] == "memory" ? !MemoryText(parts[5], out heading, out detail) :
            !System.Text.RegularExpressions.Regex.IsMatch(parts[5], @"\A[A-Za-z0-9 ]{2,28}\z"))) return false;
        Func<bool> valid = delegate {
            var input = new LastInput { size = 8 };
            return active == null && window != IntPtr.Zero && GetLastInputInfo(ref input) && input.tick == tick &&
                   (parts[4] == "running" || window == GetForegroundWindow());
        };
        if (!valid()) { HidePractice(); return false; }
        var point = Cursor.Position;
        float scale = Math.Min(2f, Math.Max(1f, GetDpiForWindow(window) / 96f));
        var area = Screen.FromPoint(point).WorkingArea;
        var bounds = Busy(parts[4]) || CursorResult(parts[4])
            ? VoiceBadge.Place(area, point, scale) : VoiceBadge.Place(area, point, scale, 272, 67);
        // Populate the replacement before retiring the previous layer, so
        // the desktop cannot flash through between adjacent task states.
        var previous = practice;
        try { practice = TaskLayer(bounds, scale, step, total, parts[4], parts[5], valid); }
        finally { if (previous != null && !previous.IsDisposed) previous.Close(); }
        return practice != null;
    }

    bool Guide(string command)
    {
        HidePractice();
        string[] args = command.Split(' ');
        long id;
        int index;
        if (args.Length != 4 || !Int64.TryParse(args[1], out id) || !Int32.TryParse(args[2], out index)
            || index < 1 || index > 5) throw new InvalidOperationException();
        var label = new IntPtr(id);
        Edges box;
        if (!Owns(label) || !GetWindowRect(label, out box) || !Owns(GetForegroundWindow()) ||
            !IsWindowVisible(label) || box.right <= box.left || box.bottom <= box.top ||
            box.right - box.left > 460 || box.bottom - box.top > 180) return false;
        var rect = Rectangle.FromLTRB(box.left, box.top, box.right, box.bottom);
        var screen = Screen.FromRectangle(rect).Bounds;
        if (!screen.Contains(rect)) return false;
        var ink = Ink.ForTab(args[3], rect, screen, index);
        practice = InkLayer.Present(ink, screen, 1.12f, 2450, () => {
            Edges fresh;
            return Owns(GetForegroundWindow()) && Owns(label) && IsWindowVisible(label) &&
                GetWindowRect(label, out fresh) && fresh.Equals(box);
        });
        return !practice.IsDisposed;
    }

    void Clear()
    {
        HidePractice();
        if (active != null) active.Close();
        foreach (var layer in marks.ToArray()) layer.Close();
    }
    void Add(Ink ink, Rectangle bounds)
    {
        if (ink == null) return;
        // Cap persistent alpha surfaces and expire unattended annotations.
        var layer = InkLayer.Present(ink, bounds, 1.12f, 90000, () => true);
        marks.Add(layer);
        layer.FormClosed += delegate { marks.Remove(layer); };
        while (marks.Count > 12 || marks.Sum(x => (long)x.Width * x.Height) > 12000000)
            marks[0].Close();
    }

    void Undo()
    {
        if (active != null) active.Close();
        else if (marks.Count > 0) marks[marks.Count - 1].Close();
    }

    void Command(string line)
    {
        if (line == null || line == "quit") { Clear(); ExitThread(); return; }
        try
        {
            if (line == "clear") Clear();
            else if (line == "dismiss") HidePractice();
            else if (line.StartsWith("task "))
            {
                Console.WriteLine(TaskStatus(line) ? "ok" : "skipped");
                return;
            }
            else if (line.StartsWith("confirm "))
            {
                Console.WriteLine(Confirm(line) ? "ok" : "skipped");
                return;
            }
            else if (line.StartsWith("guide "))
            {
                Console.WriteLine(Guide(line) ? "ok" : "skipped");
                return;
            }
            else if (line == "undo") Undo();
            else
            {
                var args = line.Split(' ');
                if (args.Length != 3 || active != null || !Owns(GetForegroundWindow()) ||
                    !new string[] { "blue", "coral", "mint" }.Contains(args[1]) ||
                    !new string[] { "point", "ring", "arrow", "pen", "text" }.Contains(args[0]))
                    throw new InvalidOperationException();
                var color = args[1] == "coral" ? Color.FromArgb(247, 73, 75) :
                            args[1] == "mint" ? Color.FromArgb(0, 180, 132) : Blue;
                string caption = args[2] == "-" ? "" : Encoding.UTF8.GetString(Convert.FromBase64String(args[2]));
                if (caption.Length > 120 || caption.Any(Char.IsControl) ||
                    (args[0] == "text" && String.IsNullOrWhiteSpace(caption))) throw new InvalidOperationException();
                var screen = Screen.FromPoint(Cursor.Position).Bounds;
                if ((long)screen.Width * screen.Height > 11000000) throw new InvalidOperationException();
                var stroke = new StrokeWindow(screen, args[0], color, caption);
                active = stroke;
                stroke.FormClosed += delegate {
                    active = null;
                    if (stroke.Result == null) return;
                    try { Add(stroke.Result, screen); }
                    catch (Exception) { Clear(); }
                };
                stroke.Show();
                stroke.Activate();
                if (!stroke.ContainsFocus) throw new InvalidOperationException();
            }
            Console.WriteLine("ok");
        }
        catch (Exception)
        {
            Clear();
            Console.WriteLine("error");
        }
    }

    void Start()
    {
        pump.CreateControl();
        var reader = new Thread(new ThreadStart(delegate {
            while (true)
            {
                string command = Console.ReadLine();
                try { pump.BeginInvoke((Action)delegate { Command(command); }); }
                catch (InvalidOperationException) { return; }
                if (command == null || command == "quit") return;
            }
        })) { IsBackground = true };
        reader.Start();
        Console.WriteLine("ready");
    }

    // A synthetic canvas for design review. No screenshots or host window observations.
    internal static void SampleBackground(Graphics g, int bottom = 384)
    {
        using (var title = new Font("Segoe UI", 22, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var body = new Font("Segoe UI", 18, GraphicsUnit.Pixel))
        using (var text = new SolidBrush(Color.FromArgb(35, 46, 65)))
        using (var muted = new SolidBrush(Color.FromArgb(91, 100, 120)))
        using (var lines = new Pen(Color.FromArgb(219, 225, 236)))
        {
            g.Clear(Color.FromArgb(241, 244, 249));
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.FillRectangle(Brushes.White, 40, 34, 944, bottom - 34);
            g.DrawString("Project notes", title, text, 78, 62);
            string[] labels = { "Overview", "Timeline", "Files", "People" };
            int[] x = { 78, 232, 384, 496 };
            for (int i = 0; i < 4; i++) g.DrawString(labels[i], body, muted, x[i], 120);
            g.DrawLine(lines, 78, 161, 946, 161);
            using (var line = new Pen(Blue, 3)) g.DrawLine(line, 78, 160, 161, 160);
            g.DrawString("Design review", title, text, 78, 222);
            g.DrawString("Confirm the release date.", body, muted, 78, 262);
            g.DrawString("Friday, 10 am", body, text, 78, 306);
        }
    }

    static bool BadgeLayerTest(Rectangle area, bool folder)
    {
        foreach (float scale in new[] { 1f, 1.25f, 1.5f, 1.75f, 2f })
            foreach (int x in new[] { area.Left, area.Right-1, area.Left+240 })
                foreach (int y in new[] { area.Top, area.Bottom-1, area.Top+120 }) {
                    var cursor = new Point(x, y);
                    var rect = VoiceBadge.Place(area, cursor, scale, folder);
                    if (rect.IsEmpty || !area.Contains(rect) || rect.Contains(cursor)) return false;
                }
        var badge = new VoiceBadge(folder);
        int count = 0;
        bool passive = true;
        var clock = System.Diagnostics.Stopwatch.StartNew();
        InkLayer shown = null;
        badge.Show(false, 1, () => count < 3 && clock.ElapsedMilliseconds < 2000,
            () => VoiceBadge.Place(area, new Point(area.Left + count*12, area.Top+10), 1, folder),
            delegate(InkLayer layer, int strength) {
                shown = layer;
                passive &= strength == (count == 1 ? 4 : 0) && layer.Left == area.Left + count*12 + 19 &&
                    GetActiveWindow() != layer.Handle && GetFocus() != layer.Handle &&
                    SendMessage(layer.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() == -1;
                var frame = new byte[640];
                if (count == 0) frame[639] = 128;
                badge.Meter(frame);
                count++;
            });
        return passive && count == 3 && shown.IsDisposed;
    }

    static bool TaskTest(Rectangle area)
    {
        area.Width = 600;
        foreach (float scale in new[] { 1f, 1.25f, 1.5f, 1.75f, 2f })
            foreach (var point in new[] { area.Location, new Point(area.Right-1, area.Bottom-1) }) {
                var box = VoiceBadge.Place(area, point, scale, 272, 67);
                if (box.IsEmpty || !area.Contains(box) || box.Contains(point)) return false;
            }
        var bounds = VoiceBadge.Place(area, area.Location, 1, 272, 67);
        foreach (var mode in new[] { "instant", "fast", "standard", "slow" }) {
            double speed = Ink.DurationScale(mode);
            long end = (long)(192 * speed);
            foreach (var state in new[] { "verified", "memory", "cpu", "both", "capacity" }) {
                if (TaskFrame(state, end, speed) != (speed == 0 ? -1 : 12) ||
                    TaskFrame(state, 3000, speed) != TaskFrame(state, end, speed) ||
                    (speed > 0 && TaskFrame(state, end/2, speed) != 6)) return false;
            }
            if (SettlePhase(117, 0, speed) != (speed == 0 ? -1 : 117) ||
                SettlePhase(117, (long)(320 * speed), speed) != (speed == 0 ? -1 : 7) ||
                SettlePhase(117, 2150, speed) != (speed == 0 ? -1 : 7) ||
                TaskOpacity(500, speed) != 255 || TaskOpacity(0, speed) != (speed == 0 ? 255 : 0) ||
                TaskOpacity((long)(80 * speed), speed) != (speed == 0 ? 255 : 128)) return false;
            foreach (var state in new[] { "running", "thinking", "recognizing" })
                if (TaskFrame(state, (long)(240 * speed), speed) != (speed == 0 ? -1 : 15) ||
                    TaskFrame(state, (long)(1920 * speed), speed) != (speed == 0 ? -1 : 0)) return false;
            if (TaskFrame("review", end, speed) != -1 || TaskFrame("stopped", end, speed) != -1) return false;
        }
        if (TaskLayer(bounds, 1, 1, 2, "running", "Chrome", () => false) != null) return false;
        foreach (string state in new[] {"thinking", "recognizing", "running", "missed", "review", "choose", "reuse", "scope"}) {
            bool valid = true;
            using (var busy = TaskLayer(Busy(state) ? VoiceBadge.Place(area, area.Location, 1) : bounds, 1, 1, 1, state, "Chrome", () => valid)) {
                var elapsed = System.Diagnostics.Stopwatch.StartNew();
                while (elapsed.ElapsedMilliseconds < 240) { Application.DoEvents(); Thread.Sleep(5); }
                if (busy == null || busy.IsDisposed || GetActiveWindow() == busy.Handle ||
                    SendMessage(busy.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return false;
                valid = false;
                while (!busy.IsDisposed && elapsed.ElapsedMilliseconds < 740) { Application.DoEvents(); Thread.Sleep(5); }
                if (!busy.IsDisposed) return false;
            }
        }
        string heading, detail;
        if (!CapacityText("123 ram 134 317 320", out heading, out detail) ||
            heading != "RAM   32.0 GiB" || detail != "13.4 GiB available" ||
            !CapacityText("123 disk 0 5120 0", out heading, out detail) ||
            heading != "Windows drive   512.0 GiB" ||
            !CapacityText("123 vram 54 60 0", out heading, out detail) ||
            heading != "VRAM   6.0 GiB" || detail != "5.4 GiB available" ||
            CapacityText("123 vram 1 60 70", out heading, out detail) ||
            CapacityText("123 disk 1 10 20", out heading, out detail) ||
            CapacityText("123 ram 42 20 0", out heading, out detail) ||
            CapacityText("123 ram 12 20 0 extra", out heading, out detail)) return false;
        if (BothText("4 232 1 0 1 8 32768 3 0", out heading, out detail) ||
            BothText("4 232 1 0 0 8 32768 1 0 private", out heading, out detail) ||
            !BothText("4 232 2 1 1 8 32768 3 0", out heading, out detail) ||
            heading != "Row 4  \u00b7  23.2% CPU (tie) (partial)" ||
            detail != "Row 8  \u00b7  32.0 MiB") return false;
        if (CpuText("4 232 1 1 0", out heading, out detail) ||
            CpuText("4 232 2 0 99", out heading, out detail) ||
            CpuText("4 232 2 0 0 private", out heading, out detail) ||
            !CpuText("4 232 3 0 1", out heading, out detail) ||
            heading != "Row 4  \u00b7  23.2% CPU" || detail != "Highest of 3  \u00b7  1 unavailable") return false;
        if (MemoryText("1 234 1 1", out heading, out detail) ||
            MemoryText("1 234 2 0 private", out heading, out detail) ||
            !MemoryText("4 32768 2 0", out heading, out detail) ||
            heading != "Row 4  \u00b7  32.0 MiB" || detail != "Highest of 2 visible tabs") return false;
        if (!MemoryText("100 999999999999 100 1", out heading, out detail) ||
            heading != "Row 100  \u00b7  931.3 TiB") return false;
        using (var layer = TaskLayer(bounds, 1, 2, 2, "memory", "4 32768 2 0", () => true))
        using (var preview = new Bitmap(1160, 170))
        using (var canvas = Graphics.FromImage(preview)) {
            if (layer == null || GetActiveWindow() == layer.Handle ||
                SendMessage(layer.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return false;
            canvas.Clear(Color.FromArgb(32, 42, 60));
            PaintTask(canvas, new Rectangle(24, 18, 544, 134), 2, 1, 1, "capacity", "123 ram 145 317 320");
            canvas.ResetTransform();
            PaintTask(canvas, new Rectangle(592, 18, 544, 134), 2, 1, 1, "capacity", "123 disk 2105 5120 0");
            using (var output = System.IO.File.Open("task-capacity.png", System.IO.FileMode.CreateNew))
                preview.Save(output, ImageFormat.Png);
            canvas.ResetTransform();
            canvas.Clear(Color.FromArgb(32, 42, 60));
            PaintTask(canvas, new Rectangle(24, 18, 544, 134), 2, 2, 2, "memory", "4 348672 6 0");
            canvas.ResetTransform();
            PaintTask(canvas, new Rectangle(592, 18, 544, 134), 2, 2, 2, "memory", "10 1310720 12 1");
            using (var output = System.IO.File.Open("task-memory.png", System.IO.FileMode.CreateNew))
                preview.Save(output, ImageFormat.Png);
            canvas.ResetTransform();
            canvas.Clear(Color.FromArgb(32, 42, 60));
            PaintTask(canvas, new Rectangle(24, 18, 544, 134), 2, 1, 1, "cpu", "4 232 6 0 0");
            canvas.ResetTransform();
            PaintTask(canvas, new Rectangle(592, 18, 544, 134), 2, 1, 1, "cpu", "10 175 3 0 1");
            using (var output = System.IO.File.Open("task-cpu.png", System.IO.FileMode.CreateNew))
                preview.Save(output, ImageFormat.Png);
            canvas.ResetTransform();
            canvas.Clear(Color.FromArgb(32, 42, 60));
            PaintTask(canvas, new Rectangle(24, 18, 544, 134), 2, 1, 1, "both", "4 232 6 0 0 7 348672 6 0");
            canvas.ResetTransform();
            PaintTask(canvas, new Rectangle(592, 18, 544, 134), 2, 1, 1, "both", "10 175 3 1 1 9 1310720 4 0");
            using (var output = System.IO.File.Open("task-both.png", System.IO.FileMode.CreateNew))
                preview.Save(output, ImageFormat.Png);
        }
        using (var image = new Bitmap(1160, 324))
        using (var g = Graphics.FromImage(image)) {
            g.Clear(Color.FromArgb(24, 31, 46));
            string[] prompts = { "review", "choose", "reuse", "missed" };
            for (int i = 0; i < prompts.Length; ++i) {
                g.ResetTransform();
                PaintTask(g, new Rectangle(24 + (i%2)*568, 18 + (i/2)*154, 544, 134),
                          2, 1, 1, prompts[i], "12345");
            }
            using (var output = System.IO.File.Open("voice-review.png", System.IO.FileMode.CreateNew))
                image.Save(output, ImageFormat.Png);
        }
        using (var image = new Bitmap(808, 192))
        using (var g = Graphics.FromImage(image)) {
            g.Clear(Color.FromArgb(32, 42, 60));
            PaintTask(g, new Rectangle(0, 0, 404, 192), 2, 1, 1, "thinking", "0");
            g.ResetTransform();
            PaintTask(g, new Rectangle(404, 0, 404, 192), 2, 1, 1, "thinking", "0", seconds: 119);
            using (var output = System.IO.File.Open("model-wait.png", System.IO.FileMode.CreateNew))
                image.Save(output, ImageFormat.Png);
        }
        string[] states = { "running", "verified", "check", "stopped" };
        using (var image = new Bitmap(1160, 444))
        using (var g = Graphics.FromImage(image)) {
            g.Clear(Color.FromArgb(32, 42, 60));
            for (int i = 0; i < states.Length; i++) {
                bool held = true;
                int index = i == 0 ? 1 : 2;
                using (var layer = TaskLayer(VoiceBadge.Place(area, area.Location, 1), 1, index, 2, states[i], "Chrome", () => held)) {
                    if (layer == null || GetActiveWindow() == layer.Handle || GetFocus() == layer.Handle ||
                        SendMessage(layer.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return false;
                    held = false;
                    var clock = System.Diagnostics.Stopwatch.StartNew();
                    while (!layer.IsDisposed && clock.ElapsedMilliseconds < 500) {
                        Application.DoEvents();
                        Thread.Sleep(1);
                    }
                    if (!layer.IsDisposed) return false;
                }
                g.ResetTransform();
                PaintTask(g, new Rectangle(94 + (i%2)*568, 18 + (i/2)*214, 404, 192),
                          2, index, 2, states[i], "Chrome");
            }
            using (var output = System.IO.File.Open("task-progress.png", System.IO.FileMode.CreateNew))
                image.Save(output, ImageFormat.Png);
        }
        return true;
    }

    // At the same phase and energy, the entire pointer above the caption
    // must stay pixel aligned across independently rendered helper windows.
    static bool HandoffTest(Rectangle area)
    {
        foreach (float scale in new[] { 1f, 1.25f, 1.5f, 1.75f, 2f }) {
            var bounds = VoiceBadge.Place(area, new Point(area.Right-1, area.Bottom-1), scale);
            if (bounds.IsEmpty || !area.Contains(bounds)) return false;
            bounds.Location = Point.Empty;
            using (var voice = new Bitmap(bounds.Width, bounds.Height))
            using (var task = new Bitmap(bounds.Width, bounds.Height))
            using (var mic = Graphics.FromImage(voice))
            using (var g = Graphics.FromImage(task)) {
                VoiceBadge.Paint(mic, bounds, scale, false, 0, false, 0);
                if (voice.GetPixel((int)(100*scale), (int)(28*scale)).A < 240) return false;
                foreach (string state in new[] { "thinking", "running", "verified", "check", "stopped" }) {
                    g.ResetTransform();
                    g.Clear(Color.Transparent);
                    PaintTask(g, bounds, scale, 1, 1, state, "Windows Settings", 0, 0);
                    for (int y = 0; y < 52*scale; y++)
                        for (int x = (int)(68*scale); x < 134*scale; x++)
                            if (voice.GetPixel(x, y) != task.GetPixel(x, y)) return false;
                }
            }
        }
        return true;
    }

    static bool BadgeTest(Rectangle area)
    {
        area.Height = 400;
        if (!HandoffTest(area) || !TaskTest(area)) return false;
        if (!BadgeLayerTest(area, false) || !BadgeLayerTest(area, true)) return false;
        if (!VoiceBadge.Place(new Rectangle(0, 0, 220, 220), new Point(10, 20), 1, true).IsEmpty) return false;
        using (var image = new Bitmap(1440, 208))
        using (var g = Graphics.FromImage(image)) {
            g.Clear(Color.FromArgb(32, 42, 60));
            VoiceBadge.Paint(g, new Rectangle(24, 48, 436, 112), 2, true, 0);
            g.ResetTransform();
            VoiceBadge.Paint(g, new Rectangle(500, 8, 404, 192), 2, false, 4);
            g.ResetTransform();
            VoiceBadge.Paint(g, new Rectangle(944, 28, 472, 152), 2, false, 2, true);
            using (var output = System.IO.File.Open("voice-badge.png", System.IO.FileMode.CreateNew))
                image.Save(output, ImageFormat.Png);
        }
        return true;
    }

    static void Sample(string path)
    {
        using (var bitmap = new Bitmap(1024, 420))
        using (var g = Graphics.FromImage(bitmap))
        {
            SampleBackground(g);
            Rectangle area = new Rectangle(0, 0, bitmap.Width, bitmap.Height);
            new Ink("ring", Blue, "Open the timeline", new Point(206, 100), new Point(332, 161))
                .Paint(g, area, 1.35f, 1);
            new Ink("arrow", Color.FromArgb(233, 74, 89), "", new Point(658, 300), new Point(494, 276))
                .Paint(g, area, 1.36f, 1);
            new Ink("pen", Blue, "", new Point(80, 338), new Point(103, 335),
                new Point(154, 333), new Point(207, 334), new Point(166, 339), new Point(119, 343))
                .Paint(g, area, 1.08f, 1);
            using (var output = System.IO.File.Open(path, System.IO.FileMode.CreateNew))
                bitmap.Save(output, ImageFormat.Png);
        }
    }

    static bool BurstTest(Rectangle area)
    {
        using (var stop = new ManualResetEvent(false))
        using (var arrived = new ManualResetEvent(false))
        using (var pointer = new NavigationPointer(stop))
        {
            var first = Ink.ForControl("point", new Rectangle(area.Left + 20, 65, 60, 24), area, "Menu");
            var last = Ink.ForControl("point", new Rectangle(area.Right - 85, 135, 60, 24), area, "Action");
            bool instant = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION")) == 0;
            int frames = 0;
            PointF initial = PointF.Empty;
            IntPtr handle = IntPtr.Zero;
            pointer.Painted = (h, tip, done) => {
                if (handle == IntPtr.Zero) {
                    handle = h;
                    initial = tip;
                }
                if (!done) frames++;
                if (done && tip == (PointF)last.Path[0]) arrived.Set();
            };
            // No waiting between posts. Both can arrive during handle creation.
            pointer.Post(first, area, 1);
            pointer.Post(last, area, 1);
            if (!arrived.WaitOne(2000) || !IsWindowVisible(handle)) return false;
            if (instant ? frames != 0 : frames == 0 || Math.Abs(initial.X - first.Path[0].X) > 2) return false;
            stop.Set();
            return SpinWait.SpinUntil(() => !pointer.Running, 500) && !IsWindowVisible(handle);
        }
    }

    // Like a rapid sequence of cell writes, change the destination before
    // every frame. The cursor must travel while updates are still arriving.
    static bool StreamTest(Rectangle area)
    {
        var desktop = Rectangle.FromLTRB(area.Left - 250, area.Top, area.Right, area.Bottom);
        using (var stop = new ManualResetEvent(false))
        using (var arrived = new ManualResetEvent(false))
        using (var pointer = new NavigationPointer(stop))
        {
            var first = Ink.ForControl("point", new Rectangle(area.Left + 24, 112, 32, 32), area, "Start");
            var top = Ink.ForControl("point", new Rectangle(area.Right - 64, 72, 32, 32), area, "Cell A");
            var bottom = Ink.ForControl("point", new Rectangle(area.Right - 64, 144, 32, 32), area, "Cell B");
            first.Batch = new Ink.BatchProgress { WorkArea = area, Title = "Solving Sudoku", Total = 13 };
            var box = first.Batch.Place(desktop, 1);
            if (box.IsEmpty || !desktop.Contains(box) || box.IntersectsWith(area) ||
                !first.Batch.Place(area, 1).IsEmpty) return false;
            int updates = 0;
            float progress = 0;
            pointer.Painted = (h, tip, done) => {
                if (updates < 12) {
                    progress = Math.Max(progress, tip.X - first.Path[0].X);
                    var next = ++updates % 2 == 0 ? bottom : top;
                    next.Batch = new Ink.BatchProgress {
                        WorkArea = area, Title = "Solving Sudoku", Total = 13, Completed = updates
                    };
                    pointer.Post(next, desktop, 1);
                } else if (done && tip == (PointF)bottom.Path[0]) arrived.Set();
            };
            pointer.Post(first, desktop, 1);
            if (!arrived.WaitOne(2500) || progress <= 8) return false;
            stop.Set();
            return SpinWait.SpinUntil(() => !pointer.Running, 500);
        }
    }

    static bool EdgeStrokeTest()
    {
        // The glint must stay on the same side of the tip for the whole
        // stroke, even as the trace repeatedly crosses the edge threshold.
        foreach (float scale in new[] { 1f, 1.25f, 1.5f, 2f }) {
            var screen = new Rectangle(-900, 0, 900, 520);
            using (var frame = new Bitmap(screen.Width, screen.Height))
            using (var g = Graphics.FromImage(frame)) {
                g.TranslateTransform(-screen.Left, -screen.Top);
                foreach (int edge in new[] { 1, 2, 3 }) {
                    bool right = (edge & 1) != 0, bottom = (edge & 2) != 0;
                    var target = new Rectangle((right ? screen.Right : -260) - (int)(134 * scale),
                        (bottom ? screen.Bottom : 300) - (int)(56 * scale), (int)(120 * scale), (int)(40 * scale));
                    var ring = Ink.ForControl("ring", target, screen, "");
                    float angle = right ? (bottom ? 180 : 90) : -90;
                    if (ring.StrokeAngle(screen, scale) != angle) return false;
                    double radians = angle * Math.PI / 180;
                    for (int i = 0; i <= 24; ++i) {
                        g.Clear(Color.Transparent);
                        var tip = ring.Paint(g, screen, scale, .28 + .62 * i / 24);
                        int x = (int)Math.Round(tip.X - screen.Left + scale * (21*Math.Cos(radians) + .65*Math.Sin(radians)));
                        int y = (int)Math.Round(tip.Y - screen.Top + scale * (21*Math.Sin(radians) - .65*Math.Cos(radians)));
                        var spark = frame.GetPixel(x, y);
                        if (spark.A < 180 || spark.G < 160 || spark.G <= spark.B || spark.B <= spark.R) return false;
                    }
                }
            }
        }
        return Ink.Turn(180, -90, .5) == 225 && Ink.Turn(-90, 180, .5) == -135;
    }

    static bool LongStrokeTest()
    {
        // A single bitmap for the start and destination would exceed the
        // animation budget. Fly across the monitor, then draw at the far end.
        var screen = new Rectangle(-3840, 0, 3840, 2160);
        foreach (float scale in new[] { 1f, 1.25f, 1.5f, 1.75f, 2f })
        foreach (string tool in new[] { "ring", "arrow", "pen" })
        using (var surface = new InkLayer.CursorSurface()) {
            var first = Ink.ForControl(tool, new Rectangle(-3640, 105, 120, 44), screen, "First");
            var next = Ink.ForControl(tool, new Rectangle(-150, 2000, 130, 44), screen, "Last");
            var motion = new InkLayer.GuideMotion(first, screen, scale, 1);
            surface.Draw(motion.Advance(300), motion.Draw);
            if (!motion.Finished) return false;
            var start = motion.Tip;
            motion.Redirect(next, 320);
            var at = motion.Advance(320);
            if (!motion.InFlight || motion.Tip != start || at.Width > 94 * scale + 2) return false;
            surface.Draw(at, motion.Draw);
            var end = next.PenDown(motion.Bounds, scale);
            var middle = motion.Advance(320 + NavigationPointer.Move.MaxTravelMs / 2);
            if (!motion.InFlight || motion.Finished || middle.Height > 94 * scale + 2 ||
                motion.Tip.X <= start.X + 1000 || motion.Tip.X >= end.X - 1000) return false;
            surface.Draw(middle, motion.Draw);
            surface.Draw(motion.Advance(320 + NavigationPointer.Move.MaxTravelMs), motion.Draw);
            if (motion.InFlight || motion.Finished || motion.Tip != end) return false;
            surface.Draw(motion.Advance(800), motion.Draw);
            if (!motion.Finished || motion.Tip == end) return false;
            // Reverse direction again during the approach. The new curve
            // starts at the displayed position, without replaying a label.
            motion.Redirect(first, 810);
            surface.Draw(motion.Advance(900), motion.Draw);
            var turning = motion.Tip;
            motion.Redirect(next, 900);
            surface.Draw(motion.Advance(900), motion.Draw);
            if (!motion.InFlight || motion.Tip != turning) return false;
            surface.Draw(motion.Advance(1450), motion.Draw);
            if (!motion.Finished) return false;

            // Interrupt both the first approach and the stroke. Carry
            // motion across turns, except after a display stall.
            foreach (var source in new[] { first, Ink.ForControl("point", first.Target, screen, "Start") })
            foreach (double phase in source.Follow ? new[] { .14, .56 } : new[] { .45 })
            foreach (int gap in new[] { 8, 80 }) {
                motion = new InkLayer.GuideMotion(source, screen, scale, 1);
                double now = Math.Round(source.MotionMs * phase);
                surface.Draw(motion.Advance(now - 8), motion.Draw);
                var before = motion.Tip;
                surface.Draw(motion.Advance(now), motion.Draw);
                var corner = motion.Tip;
                motion.Redirect(next, now + gap);
                surface.Draw(motion.Advance(now + gap), motion.Draw);
                var exit = motion.Tip;
                if (gap == 80 && exit != corner) return false;
                if (gap == 8 && (exit.X - corner.X) * (corner.X - before.X) +
                    (exit.Y - corner.Y) * (corner.Y - before.Y) <= 0) return false;
                surface.Draw(motion.Advance(now + (gap == 8 ? 0 : gap) + NavigationPointer.Move.MaxTravelMs), motion.Draw);
                if (motion.InFlight || motion.Tip != end) return false;
            }
        }
        return true;
    }

    static bool SurfaceTest(Rectangle area)
    {
        using (var surface = new InkLayer.CursorSurface()) {
            // Exercise a wide label, a moving cursor, then the wide view
            // again. Even pixels outside the middle frame must be clear.
            var wide = new Rectangle(area.X, area.Y, 311, 123);
            var small = new Rectangle(area.X + 17, area.Y + 21, 95, 94);
            if (surface.Draw(wide, g => g.Clear(Color.White)) == null) return false;
            for (int i = 0; i < 30; ++i) {
                small.Offset(2, 1);
                var frame = surface.Draw(small, g => {
                    g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                    Ink.Pointer(g, new PointF(small.X + 31, small.Y + 29), 1.5f, 0, shine: i / 30.0);
                });
                if (frame.Size != small.Size || frame.GetPixel(35, 33).A != 255 ||
                    frame.GetPixel(0, 0).A != 0 || frame.GetPixel(94, 93).A != 0) return false;
            }
            var empty = surface.Draw(wide, g => { });
            for (int y = 0; y < wide.Height; ++y)
                for (int x = 0; x < wide.Width; ++x)
                    if (empty.GetPixel(x, y).A != 0) return false;
            if (surface.Allocations != 1 || surface.Draw(new Rectangle(0, 0, 2049, 10),
                    g => { throw new InvalidOperationException(); }) != null) return false;
            return surface.Draw(area, g => { }).Size == area.Size && surface.Allocations == 2;
        }
    }

    static bool PointerTest(Rectangle area)
    {
        using (var stop = new ManualResetEvent(false))
        using (var drawn = new AutoResetEvent(false))
        using (var pointer = new NavigationPointer(stop))
        {
            foreach (string invalid in new[] { "quit", "draw pen blue QQ==", "point 0 0 0 9 96 QQ==",
                        "point 0 0 9 9 300 QQ==", "point 0 0 9 9 96 AA==", "point 0 0 9 9 96 ???",
                        "point 0 0 9 9 96 QQ== extra", "point 2147483647 0 9 9 96 QQ==" })
                if (pointer.Receive(invalid) || pointer.Running) return false;
            var left = Ink.ForControl("point", new Rectangle(area.Left + 20, 75, 70, 24), area, "First");
            var right = Ink.ForControl("point", new Rectangle(area.Right - 90, 145, 70, 24), area, "Second");
            var last = Ink.ForControl("point", new Rectangle(area.Left + 180, 95, 70, 24), area, "Last");
            var turn = new NavigationPointer.Move { Mark = left, Screen = area, Scale = 1 };
            var start = new PointF(area.Left + 200, 100);
            var corner = new PointF(area.Right - 4, area.Bottom - 4);
            var glide = new NavigationPointer.Move { Mark = last, Screen = area, Scale = 1 };
            if (glide.Facing(corner, 0) != 180 || glide.Facing(corner, .5) != 90 ||
                glide.Facing(corner, 1) != 0 || glide.Shine(0) != 0 || glide.Shine(.4) != 1 ||
                Math.Abs(glide.Shine(1)) > .001) return false;
            // Match the midpoint of the Settings preview and slow down near arrival.
            if (Math.Abs(Ink.Glide(.5) - 7.0/12) > .0001 || Ink.Glide(.01) >= .0001 ||
                Ink.Glide(.99) < .999) return false;
            // The peak frame displacement over a fixed duration stays below
            // 1.67 times the mean, including both transitions into the cruise.
            for (int i = 1; i <= 100; ++i) {
                double step = Ink.Glide(i/100.0) - Ink.Glide((i-1)/100.0);
                if (step < 0 || step > .0167) return false;
            }
            // The shadow may clip at a toolbar edge without spinning the pointer.
            if (glide.RestAngle(new PointF(area.Right - 24, 100)) != 0 ||
                glide.RestAngle(new PointF(area.Right - 8, 100)) != 90) return false;
            // Only an interrupted glide is shortened. Preserve instant and slow modes.
            var shortHop = new PointF(glide.End.X - 48, glide.End.Y);
            if (glide.Duration(shortHop, 1, 22) != 80 || glide.Duration(shortHop, .5, 22) != 40 ||
                glide.Duration(corner, 0, 22) != 0 || glide.Duration(corner, 1.5, 22) != glide.Duration(corner, 1.5) ||
                glide.Duration(corner, 1, 250) != glide.Duration(corner, 1)) return false;
            foreach (float zoom in new[] { 1f, 1.25f, 1.5f, 2f }) {
                var distant = new NavigationPointer.Move { Mark = last, Screen = new Rectangle(
                    area.Left - 4000, area.Top, area.Width + 4000, area.Height), Scale = zoom };
                double prior = 0;
                foreach (int distance in new[] { 50, 250, 540, 1200 }) {
                    var from = new PointF(distant.End.X - distance * zoom, distant.End.Y);
                    double ms = distant.Duration(from, 1, 18);
                    if (ms <= prior || ms > distant.Duration(from, 1) ||
                        distant.Duration(from, .5, 9) != ms / 2 || distant.Duration(from, 0, 18) != 0) return false;
                    prior = ms;
                }
                if (prior != 224) return false;
            }
            var item = new Rectangle(area.Left + 12, 145, 310, 34);
            var leaf = new NavigationPointer.Move { Screen = area, Scale = 1,
                Mark = Ink.ForControl("point", item, area, "Task manager", closesMenu: true) };
            if (leaf.End.X <= item.Left + item.Width / 2 || leaf.End.X + 26 >= item.Right - 100) return false;
            if (leaf.Duration(start, 1, 17) != 24 || leaf.Duration(start, .5, 17) != 12 ||
                leaf.Duration(start, 1.5, 17) != leaf.Duration(start, 1.5) ||
                leaf.Duration(start, 0, 17) != 0 || leaf.Duration(start, 1) <= 80) return false;
            glide.Bounds = InkLayer.DrawingBounds(last, area, 1);
            if (glide.PulseDuration(0) != 0 || glide.PulseDuration(1) != 260) return false;
            if (glide.WaitPhase(399, 1) >= 0 || glide.WaitPhase(900, 0) >= 0 ||
                glide.WaitPhase(900, 1) != .5 || glide.WaitPhase(1150, 1.5) != .5) return false;
            if (glide.Lift(0) != 1 || Math.Abs(glide.Lift(.42) - 1.025f) > .001 ||
                glide.Lift(.85) >= glide.Lift(.42) || glide.Lift(1) != 1) return false;
            glide.TemporaryCaption = true;
            if (glide.WaitPhase(900, 1) >= 0) return false;
            foreach (double speed in new[] { .5, 1, 1.5 }) {
                if (glide.CaptionOpacity(0, speed, true) != 0 ||
                    glide.CaptionOpacity(95 * speed, speed, true) != 1 ||
                    glide.CaptionOpacity(0, speed, false) != 1 ||
                    Math.Abs(glide.CaptionOpacity(600 - 60 * speed, speed, false) - .5) > .001 ||
                    glide.CaptionOpacity(600, speed, false) != 0 ||
                    glide.CaptionDelay(598, speed) != 2 || glide.CaptionDelay(600, speed) != 0) return false;
            }
            if (glide.CaptionOpacity(0, 0, true) != 1 || glide.CaptionOpacity(599, 0, false) != 1 ||
                glide.CaptionOpacity(600, 0, false) != 0) return false;
            glide.TemporaryCaption = false;
            if (glide.CaptionOpacity(800, 1, false) != 1 || glide.CaptionDelay(800, 1) != 200) return false;
            // The stars remain legible. The small backlight falls away well
            // before the next control, including on mirrored poses.
            using (var sample = new Bitmap(192, 192))
            using (var g = Graphics.FromImage(sample)) {
                Color restingLight = Color.Transparent;
                foreach (float zoom in new[] { 1f, 1.25f, 1.5f, 1.75f, 2f })
                    foreach (int sign in new[] { -1, 1 })
                    foreach (int active in new[] { 0, 1 }) {
                        g.Clear(Color.Transparent);
                        g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                        Ink.Pointer(g, new PointF(96, 96), zoom, 0, sign < 0, sign < 0, active);
                        foreach (var center in new[] { new Point(21, -1), new Point(14, -4 - active) }) {
                            var spark = sample.GetPixel(96 + (int)Math.Round(center.X * sign * zoom),
                                                        96 + (int)Math.Round(center.Y * sign * zoom));
                            if (spark.A < 200 || spark.G < 190 || spark.G <= spark.B || spark.B <= spark.R) return false;
                        }
                        int y = 96 + (int)(8 * sign * zoom);
                        var nearLight = sample.GetPixel(96 - (int)(3 * sign * zoom), y);
                        if (active == 0) restingLight = nearLight;
                        else if (nearLight != restingLight) return false;
                        var farLight = sample.GetPixel(96 - (int)(8 * sign * zoom), y);
                        if (nearLight.A < 1 || nearLight.A > 10 || nearLight.G <= nearLight.R ||
                            farLight.A >= nearLight.A || farLight.A > 4 ||
                            sample.GetPixel(96 - (int)(11 * sign * zoom), y).A != 0 ||
                            sample.GetPixel(96 + (int)(26 * sign * zoom), 96 + (int)(2 * sign * zoom)).A != 0 ||
                            sample.GetPixel(96 - (int)(26 * sign * zoom), 96).A != 0) return false;
                    }
            }
            // The landing press shrinks the body while the tip stays put.
            using (var probe = new Bitmap(64, 64))
            using (var g = Graphics.FromImage(probe)) {
                g.TranslateTransform(32 - glide.End.X, 32 - glide.End.Y);
                foreach (double phase in new[] { 0.0, .32, 1.0 }) {
                    g.Clear(Color.Transparent);
                    glide.Draw(g, start, glide.End, 1, false, phase);
                    var shoulder = probe.GetPixel(51, 40);
                    // The arrow stays solid and its tip remains fixed throughout contact.
                    var glint = probe.GetPixel(53, 31);
                    if (glint.A < 200 || glint.G < 190 || probe.GetPixel(35, 35).R > 55) return false;
                    if (probe.GetPixel(35, 35).A < 240 || probe.GetPixel(32, 14).A != 0 ||
                        (shoulder.A > 200 && shoulder.R < 64) != (phase != .32)) return false;
                }
            }
            var near = new PointF(glide.End.X - 32, glide.End.Y);
            if (glide.Reveal(corner, .8) != 0 || glide.Reveal(near, 0) != 0 ||
                glide.Reveal(near, .15) <= 0 || glide.Reveal(near, .15) >= 1 ||
                glide.Reveal(near, .35) != 1) return false;
            // A quick submenu may redirect halfway through a short glide.
            // Verify its caption is already legible, even at high DPI.
            foreach (float zoom in new[] { 1f, 1.5f, 2f }) {
                var desktop = new Rectangle((int)(-1200 * zoom), 0, (int)(1200 * zoom), (int)(800 * zoom));
                var target = new Rectangle((int)(-800 * zoom), (int)(400 * zoom), (int)(240 * zoom), (int)(32 * zoom));
                var menu = Ink.ForControl("point", target, desktop, "More tools");
                var hop = new NavigationPointer.Move { Mark = menu, Screen = desktop, Scale = zoom };
                if (!target.Contains(Point.Round(hop.End)) || hop.End.X <= target.Left + target.Width / 2 ||
                    hop.End.Y > target.Bottom - 6 * zoom) return false;
                hop.Bounds = InkLayer.DrawingBounds(menu, desktop, zoom);
                var from = new PointF(hop.End.X + 180 * zoom, hop.End.Y);
                if (hop.Reveal(hop.Position(from, .5), .5) != 1 ||
                    hop.Reveal(new PointF(hop.End.X + 256 * zoom, hop.End.Y), .7) != 0 ||
                    hop.Reveal(new PointF(hop.End.X, hop.End.Y + 192 * zoom), .7) != 0) return false;
                // A delayed tick can take the pointer all the way from
                // outside the reveal zone to the target. Only the caption
                // should continue its approach after the tip has landed.
                var far = new PointF(hop.End.X + 420 * zoom, hop.End.Y);
                if (hop.ApproachOpacity(from, hop.End, 0, 1) != 1 ||
                    hop.ApproachOpacity(far, hop.End, 0, 0) != 1 ||
                    hop.ApproachOpacity(far, far, 120, 1) != 0 ||
                    hop.ApproachOpacity(far, hop.End, 202, 1) != 0 ||
                    hop.ApproachOpacity(far, hop.End, 236, 1) != .5 ||
                    hop.ApproachOpacity(far, hop.End, 270, 1) != 1 ||
                    leaf.ApproachOpacity(far, leaf.End, 0, 1) != 1) return false;
            }
            // Compare the actual label pixels before and after arrival,
            // excluding the arrow and stars at both tips.
            using (var approach = new Bitmap(area.Width, area.Height))
            using (var landed = new Bitmap(area.Width, area.Height)) {
                using (var g = Graphics.FromImage(approach)) {
                    g.TranslateTransform(-area.Left, -area.Top);
                    glide.Draw(g, start, near, .35);
                }
                using (var g = Graphics.FromImage(landed)) {
                    g.TranslateTransform(-area.Left, -area.Top);
                    glide.Draw(g, start, glide.End, 1);
                }
                int pixels = 0;
                for (int y = (int)glide.End.Y + 45 - area.Top; y < area.Height; y += 2)
                    for (int x = 0; x < area.Width; x += 2) {
                        var pixel = landed.GetPixel(x, y);
                        if (pixel != approach.GetPixel(x, y)) return false;
                        if (pixel.A > 200) pixels++;
                    }
                if (pixels < 100) return false;
                // Half a cycle animates just the sparkles and the waiting dot.
                foreach (var frame in new[] { approach, landed })
                    using (var g = Graphics.FromImage(frame)) {
                        g.Clear(Color.Transparent);
                        g.TranslateTransform(-area.Left, -area.Top);
                        glide.Draw(g, start, glide.End, 1, busy: frame == approach ? 0 : .5);
                    }
                Rectangle diff = Rectangle.Empty;
                var halo = Ink.CursorBounds(glide.End, area, 1);
                int changed = 0;
                for (int y = 0; y < area.Height; y++)
                    for (int x = 0; x < area.Width; x++)
                        if (approach.GetPixel(x,y) != landed.GetPixel(x,y)) {
                            if (halo.Contains(x + area.Left, y + area.Top)) { changed++; continue; }
                            var pixel = new Rectangle(x,y,1,1);
                            diff = diff.IsEmpty ? pixel : Rectangle.Union(diff, pixel);
                        }
                if (changed < 8 || changed > 120 || diff.IsEmpty || diff.Width > 18 || diff.Height > 18) return false;
                // At any waiting phase the first outbound frame must retain
                // exactly the same tip and both glints.
                foreach (double phase in new[] { .0, .25, .5, .82 }) {
                    var depart = new NavigationPointer.Move { Mark = left, Screen = area, Scale = 1 };
                    depart.ContinueFrom(glide, start, 1, busy: phase);
                    foreach (var frame in new[] { landed, approach })
                        using (var g = Graphics.FromImage(frame)) {
                            g.Clear(Color.Transparent);
                            g.TranslateTransform(-area.Left, -area.Top);
                            if (frame == landed) glide.Draw(g, start, glide.End, 1, busy: phase, opacity: 0);
                            else depart.Draw(g, glide.End, glide.End, 0, caption: false);
                        }
                    var box = Rectangle.Intersect(area, Rectangle.Ceiling(halo));
                    for (int y = box.Top - area.Top; y < box.Bottom - area.Top; ++y)
                        for (int x = box.Left - area.Left; x < box.Right - area.Left; ++x)
                            if (landed.GetPixel(x,y) != approach.GetPixel(x,y)) return false;
                    var next = new NavigationPointer.Move { Mark = right, Screen = area, Scale = 1 };
                    next.ContinueFrom(depart, glide.End, .12);
                    if (next.Shine(0) != depart.Shine(.12) || next.Activity(0) != depart.Activity(.12) ||
                        next.Activity(.36) != 0 || Math.Abs(next.Shine(1)) > .001) return false;
                }
            }
            // A fast submenu can open while the first press is still down.
            var follow = new NavigationPointer.Move { Mark = left, Screen = area, Scale = 1 };
            follow.ContinueFrom(glide, start, 1, .32);
            var refresh = new NavigationPointer.Move { Mark = Ink.ForControl("point",
                new Rectangle(area.Left + 20, 75, 70, 24), area, "Updated"), Screen = area, Scale = 1 };
            refresh.Bounds = InkLayer.DrawingBounds(refresh.Mark, area, 1);
            if (follow.Refresh(glide) || !follow.Refresh(refresh) || follow.Mark.Caption != "Updated" ||
                follow.Bounds != refresh.Bounds || follow.Lift(0) != glide.Lift(1) ||
                follow.Lift(.3) <= follow.Lift(0) || follow.Lift(.6) <= 1 || follow.Lift(1) != 1) return false;
            var redirected = new NavigationPointer.Move { Mark = left, Screen = area, Scale = 1 };
            redirected.ContinueFrom(follow, glide.End, .2);
            if (glide.Press(1, 0) != 0 || glide.Press(1, .32) != 1 || glide.Press(1, 1) != 0 ||
                follow.Press(0, 1) != 1 || redirected.Press(0, 1) != follow.Press(.2, 1)) return false;
            if (redirected.Lift(0) != follow.Lift(.2)) return false;
            redirected.ContinueFrom(glide, corner, .6);
            if (redirected.Facing(start, 0) != glide.Facing(corner, .6) ||
                redirected.Shine(0) != glide.Shine(.6) || redirected.Facing(start, 1) != 0) return false;
            // An interrupted glide carries its lean even if velocity cannot
            // be estimated, and settles back to neutral at the exact target.
            var sweep = new NavigationPointer.Move { Mark = right, Screen = area, Scale = 1 };
            var along = new PointF(area.Left + 40, sweep.End.Y);
            if (sweep.Tilt(along, 0) != 0 || sweep.Tilt(along, .42) != 2.75f ||
                sweep.Tilt(along, 1) != 0 || glide.Tilt(corner, .42) != 0 ||
                leaf.Tilt(start, .42) != 0) return false;
            turn.ContinueFrom(sweep, along, .42);
            turn.Redirect(start, 100, 0);
            if (turn.Position(start, 0) != start || turn.Position(start, .01).X <= start.X ||
                turn.Position(start, 1) != turn.End || turn.Tilt(start, 0) != sweep.Tilt(along, .42) ||
                turn.Tilt(start, .42) >= 0 || turn.Tilt(start, 1) != 0)
                return false;
            for (int i = 0; i <= 100; ++i) {
                var point = turn.Position(start, i / 100.0);
                if (point.X > start.X + 18 || !area.Contains(Point.Round(point)) ||
                    Math.Abs(turn.Tilt(start, i / 100.0)) > 2.75f) return false;
            }
            // A slightly late frame still lands on the next time boundary.
            // A missed frame is skipped and never painted as a catch-up burst.
            foreach (double tick in new[] { 1000.0 / 120, 1000.0 / 60, 30 }) {
                if (NavigationPointer.NextFrame(tick + 1, tick) != 2*tick ||
                    NavigationPointer.NextFrame(1.6*tick, tick) != 2*tick ||
                    NavigationPointer.NextFrame(2.9*tick, tick) != 4*tick) return false;
                double at = 0;
                for (int i = 0; i < 120; ++i) at = NavigationPointer.NextFrame(at, tick) + 1;
                if (Math.Abs(at - 120*tick - 1) > .001) return false;
            }
            // Continue a fast horizontal sweep without slamming on the brakes
            // when a more distant destination arrives during a glide.
            // A redirect one millisecond into a new hop keeps the speed
            // of the prior curve, both at cruise and just before landing.
            var source = new PointF(glide.End.X - 144, glide.End.Y);
            foreach (double fraction in new[] { .4, .95 }) {
                var onward = new NavigationPointer.Move { Mark = right, Screen = area, Scale = 1 };
                var here = glide.Position(source, fraction);
                onward.RedirectFrom(glide, source, fraction, 160, 150);
                float step = onward.Position(here, 1.0 / 150).X - here.X;
                double expected = 1.5 * (fraction == .4 ? 1 : Ink.Ease(.1));
                if (Math.Abs(step - expected) > .01 || onward.Position(here, 1) != right.Path[0]) return false;
            }
            sweep.Redirect(along, 512, 0);
            if (sweep.Position(along, .01).X < along.X + 4.8) return false;
            // The next 16 ms should preserve the incoming sweep instead of
            // briefly slowing down and accelerating again.
            if (sweep.Position(along, .10).X < along.X + 50) return false;
            float priorX = along.X;
            for (int i = 1; i <= 100; ++i) {
                float x = sweep.Position(along, i / 100.0).X;
                if (x < priorX || x > sweep.End.X) return false;
                priorX = x;
            }
            if (priorX != sweep.End.X) return false;
            bool instant = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION")) == 0;
            IntPtr handle = IntPtr.Zero;
            bool valid = true;
            var update = Ink.ForControl("point", new Rectangle(area.Left + 180, 95, 70, 24), area, "Updated");
            int intermediate = 0, arrivals = 0;
            pointer.Painted = (h, tip, arrived) => {
                if (handle == IntPtr.Zero) handle = h;
                valid &= handle == h && IsWindowVisible(h) && GetFocus() != h &&
                    SendMessage(h, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() == -1 && area.Contains(Point.Round(tip));
                if (!arrived) {
                    intermediate++;
                    if (intermediate == 2) pointer.Post(last, area, 1);
                    // Keep refreshing the same target every frame. Resetting the
                    // glide on each post would prevent the final arrival.
                    if (intermediate > 2) {
                        Thread.Sleep(6);
                        pointer.Post(intermediate % 2 == 0 ? last : update, area, 1);
                    }
                    return;
                }
                valid &= tip == (PointF)(arrivals++ == 0 ? left : instant ? right : last).Path[0];
                drawn.Set();
            };
            pointer.Post(left, area, 1);
            if (!drawn.WaitOne(2000)) return false;
            pointer.Post(right, area, 1);
            if (!drawn.WaitOne(2000) || !valid || arrivals != 2 || (instant ? intermediate != 0 : intermediate < 2))
                return false;
            // Landing and wait frames must never announce another arrival.
            if (drawn.WaitOne(750)) return false;
            stop.Set();
            if (!SpinWait.SpinUntil(() => !pointer.Running, 500) || IsWindowVisible(handle)) return false;
            pointer.Post(right, area, 1);
            return !pointer.Running && arrivals == 2;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }
        catch (EntryPointNotFoundException) { }
        Application.EnableVisualStyles();
        if (args.Length == 2 && args[0] == "pointer" &&
            System.Text.RegularExpressions.Regex.IsMatch(args[1], @"\A[a-f0-9]{32}\z"))
        {
            try {
                using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + args[1],
                    System.Security.AccessControl.EventWaitHandleRights.Synchronize))
                using (var pointer = new NavigationPointer(stop)) {
                    pointer.Prepare();
                    string line;
                    while (!stop.WaitOne(0) && (line = Console.ReadLine()) != null) {
                        if (!pointer.Receive(line)) break;
                    }
                }
                return 0;
            } catch (Exception) { return 2; }
        }
        if (args.Length == 1 && args[0] == "motion-test")
        {
            var area = new Rectangle(SystemInformation.VirtualScreen.Left - 2000, 10, 480, 240);
            if (SystemInformation.VirtualScreen.IntersectsWith(area)) return 23;
            if (!SurfaceTest(area)) return 47;
            if (!BurstTest(area)) return 38;
            if (!StreamTest(area)) return 40;
            if (!PointerTest(area)) return 37;
            if (!EdgeStrokeTest()) return 46;
            if (!LongStrokeTest()) return 48;
            foreach (int zoom in new[] { 1, 2 })
                foreach (int side in new[] { -1, 1 }) {
                    var monitor = new Rectangle(-1600 * zoom, 0, 1600 * zoom, 900 * zoom);
                    var row = new Rectangle((side < 0 ? -320 : -1580) * zoom, 860 * zoom, 300 * zoom, 38 * zoom);
                    var mark = Ink.ForControl("point", row, monitor, "Task manager");
                    var crop = InkLayer.DrawingBounds(mark, monitor, zoom);
                    var label = Ink.CaptionBounds(mark.Path[0], crop, row, 150 * zoom, 36 * zoom, zoom, mark.CaptionSide);
                    if (label.IsEmpty || !((RectangleF)crop).Contains(label) ||
                        (side < 0 ? label.Right >= row.Left : label.Left <= row.Right)) return 39;
                    // Keep a clear gap on either side of the menu, including during the fade.
                    var fallback = Ink.CaptionBounds(mark.Path[0], crop, row, 150 * zoom, 36 * zoom, zoom, -side);
                    if (fallback != label) return 39;
                    using (var sample = new Bitmap(crop.Width, crop.Height))
                    using (var g = Graphics.FromImage(sample)) {
                        g.TranslateTransform(-crop.Left, -crop.Top);
                        int firstWidth = 0;
                        foreach (double reveal in new[] { .5, 1.0 }) {
                            g.Clear(Color.Transparent);
                            Ink.Pill(g, mark.Caption, mark.Path[0], crop, mark.Color, zoom, row, reveal, side: -side);
                            int edge = (side < 0 ? row.Left : row.Right) - crop.Left;
                            int mid = (int)(label.Top + label.Height / 2) - crop.Top;
                            // The whole label should be visible even halfway through
                            // its fade, with no horizontal text clipping or reflow.
                            int visibleWidth = 0;
                            for (int x = 0; x < sample.Width; x++)
                                if (sample.GetPixel(x, mid).A >= 100) visibleWidth++;
                            if (firstWidth == 0) firstWidth = visibleWidth;
                            if (firstWidth < 90 * zoom || Math.Abs(firstWidth - visibleWidth) > 4 * zoom) return 39;
                            int inside = edge + side * 18 * zoom;
                            if (sample.GetPixel(inside, mid).A < 100 ||
                                sample.GetPixel(edge + side * 9 * zoom, mid).A > 80 ||
                                sample.GetPixel(edge - side * zoom, mid).A != 0) return 39;
                        }
                    }
                }
            foreach (int x in new[] { area.Left, area.Right - 90, area.Left + 170 })
                foreach (int y in new[] { area.Top, area.Bottom - 26, area.Top + 90 })
                {
                    var target = new Rectangle(x, y, 90, 26);
                    var caption = Ink.CaptionBounds(new PointF(x + 45, y + 25), area, target, 214, 58, 1);
                    if (caption.IsEmpty || !((RectangleF)area).Contains(caption) ||
                        caption.IntersectsWith(target)) return 29;
                }
            // Exercise live redirects on the same passive HWND, including a
            // second change before the first glide or stroke has finished.
            bool instant = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION")) == 0;
            foreach (var tool in new[] { "point", "ring", "arrow", "pen" }) {
                var first = Ink.ForControl(tool, new Rectangle(area.Left + 20, 35, 80, 24), area, "View");
                var second = Ink.ForControl(tool, new Rectangle(area.Right - 120, 185, 90, 24), area, "Zoom");
                var third = Ink.ForControl(tool, new Rectangle(area.Left + 130, 112, 85, 24), area, "Zoom in");
                Ink live = first;
                int samples = 0;
                using (var layer = InkLayer.Present(first, area, 1, 4000, () => true, true,
                    follow: () => { samples++; return live; })) {
                    var handle = layer.Handle;
                    var watch = System.Diagnostics.Stopwatch.StartNew();
                    Func<Func<bool>, bool> until = test => {
                        while (!layer.IsDisposed && watch.ElapsedMilliseconds < 2500) {
                            Application.DoEvents();
                            if (!layer.IsDisposed && test()) return true;
                            Thread.Sleep(1);
                        }
                        return false;
                    };
                    if (!until(() => layer.Finished)) return 41;
                    live = second;
                    int prior = samples;
                    if (!until(() => samples > prior) || layer.Finished != instant) return 42;
                    Edges frame;
                    if (!instant && tool == "point" && (!GetWindowRect(handle, out frame) ||
                        frame.right - frame.left != 94)) return 43;
                    live = third;
                    prior = samples;
                    if (!until(() => samples > prior && layer.Finished) || layer.Handle != handle ||
                        !GetWindowRect(handle, out frame) ||
                        Rectangle.FromLTRB(frame.left, frame.top, frame.right, frame.bottom) != InkLayer.DrawingBounds(third, area, 1) ||
                        SendMessage(handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return 44;
                    live = null;
                    until(() => layer.IsDisposed);
                    if (!layer.IsDisposed) return 45;
                }
            }
            var box = new Rectangle(area.Left + 120, area.Top + 55, 90, 24);
            var ink = Ink.ForControl("ring", box, area, "Example");
            for (int i = 0; i < 3; i++)
            {
                bool valid = true;
                var clock = System.Diagnostics.Stopwatch.StartNew();
                using (var layer = InkLayer.Present(ink, area, 1.12f, 3000, () => valid, true))
                {
                    int events = 0;
                    bool initial = layer.Finished;
                    layer.FinishedDrawing += () => events++;
                    while (!layer.Finished && !layer.IsDisposed && clock.ElapsedMilliseconds < 2000)
                    {
                        Application.DoEvents();
                        Thread.Sleep(1);
                    }
                    if (!layer.Finished || events != (initial ? 0 : 1) || layer.IsDisposed ||
                        SendMessage(layer.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return 27;
                    long elapsed = clock.ElapsedMilliseconds;
                    valid = false;
                    clock.Restart();
                    var filter = i == 2 ? new SkipTimer() : null;
                    if (filter != null) Application.AddMessageFilter(filter);
                    try
                    {
                        while (!layer.IsDisposed && clock.ElapsedMilliseconds < 500)
                        {
                            Application.DoEvents();
                            Thread.Sleep(1);
                        }
                    }
                    finally { if (filter != null) Application.RemoveMessageFilter(filter); }
                    if (!layer.IsDisposed) return filter == null ? 28 : 38;
                    Console.WriteLine("{0} {1} {2}", initial ? 1 : 0, elapsed, clock.ElapsedMilliseconds);
                }
            }
            return 0;
        }
        if (args.Length == 1 && args[0] == "test")
        {
            Sample("guide.png");
            var area = new Rectangle(SystemInformation.VirtualScreen.Left - 2000, 10, 480, 340);
            if (SystemInformation.VirtualScreen.IntersectsWith(area)) return 23;
            if (!BadgeTest(area)) return 36;
            using (var image = new Bitmap(area.Width, area.Height))
            using (var g = Graphics.FromImage(image))
            {
                g.TranslateTransform(-area.Left, -area.Top);
                // Compare opaque dart pixels against the same dart away from an edge.
                foreach (float scale in new[] { 1f, 1.5f, 2f })
                {
                    int reference = 0;
                    foreach (int x in new[] { area.Left + 240, area.Left, area.Right - 1 })
                        foreach (int y in new[] { area.Top + 120, area.Top, area.Bottom - 1 })
                        {
                            g.Clear(Color.Transparent);
                            var dart = new Ink("point", Blue, "", new Point(x, y));
                            var tip = dart.Paint(g, area, scale, 1);
                            int pixels = 0;
                            for (int i = 0; i < image.Width; i++)
                                for (int j = 0; j < image.Height; j++)
                                    if (image.GetPixel(i, j).A >= 200) pixels++;
                            if (reference == 0) reference = pixels;
                            if (pixels < 200 || pixels < reference * .95 ||
                                Math.Abs(tip.X - x) > 3 * scale || Math.Abs(tip.Y - y) > 3 * scale) {
                                Console.Error.WriteLine("Edge {0},{1} at {2}x: {3} of {4} pixels", x - area.Left, y - area.Top, scale, pixels, reference);
                                return 30;
                            }
                            var label = Ink.CaptionBounds(tip, area, Rectangle.Empty, 150 * scale, 36 * scale, scale);
                            if (label.IsEmpty) return 31;
                            for (int i = (int)label.Left; i < label.Right; i++)
                                for (int j = (int)label.Top; j < label.Bottom; j++)
                                    if (image.GetPixel(i-area.Left, j-area.Top).A > 0) return 32;
                        }
                }
                foreach (string tool in new[] { "ring", "arrow", "pen" })
                {
                    var target = new Rectangle(area.Left + 120, area.Top + 55, 90, 24);
                    var guide = Ink.ForControl(tool, target, area, "Example");
                    var start = guide.Paint(g, area, 1, .28);
                    var mid = guide.Paint(g, area, 1, .59);
                    var end = guide.Paint(g, area, 1, 1);
                    if (!guide.Follow || start == mid || mid == end ||
                        !area.Contains(Point.Round(mid)) || !area.Contains(Point.Round(end))) return 24;
                    if (tool != "ring" && Point.Round(end) != guide.Path.Last()) return 25;
                }
            }
            foreach (string tool in new string[] { "point", "pen", "ring", "arrow", "text" })
                using (var stroke = new StrokeWindow(area, tool, Blue, "Test")) stroke.TestStroke();
            using (var layer = new InkLayer(area))
            {
                IntPtr handle = layer.Handle;
                if (GetFocus() == handle) return 17;
                layer.Render(g => Ink.Pointer(g, new PointF(area.X + 100, 90), 1.25f, 0));
                if (GetFocus() == handle) return 18;
                layer.ShowPassive();
                if (GetFocus() == handle) return 19;
                int flags = 0x08000000 | 0x80000 | 0x20 | 0x08;
                if ((GetWindowLong(layer.Handle, -20) & flags) != flags) return 11;
                if ((GetWindowLong(layer.Handle, -16) & 0x08000000) == 0) return 10;
                if (SendMessage(layer.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return 12;
                if (GetForegroundWindow() == layer.Handle) return 13;
                if (GetFocus() == layer.Handle) return 15;
                if (GetActiveWindow() == layer.Handle) return 16;
                if (!IsWindowVisible(layer.Handle)) return 14;
            }
            var ring = new Ink("ring", Blue, "Tab 2", new Point(area.X + 60, 90), new Point(area.X + 160, 130));
            var preempted = new HintDismissal();
            preempted.Cancel();
            using (var layer = InkLayer.Present(ring, area, 1.15f, 3000, () => true, dismissal: preempted))
                if (!layer.IsDisposed) return 30;
            var previous = new HintDismissal();
            var current = new HintDismissal();
            using (var old = InkLayer.Present(ring, area, 1.15f, 3000, () => true, dismissal: previous))
            using (var fresh = InkLayer.Present(ring, area, 1.15f, 3000, () => true, dismissal: current))
            {
                var worker = new Thread(new ThreadStart(previous.Cancel));
                worker.Start();
                if (!worker.Join(500)) return 31;
                Application.DoEvents();
                previous.Cancel();
                Application.DoEvents();
                if (!old.IsDisposed || fresh.IsDisposed || !IsWindowVisible(fresh.Handle)) return 32;
                current.Cancel();
                Application.DoEvents();
                if (!fresh.IsDisposed) return 33;
            }
            using (var layer = InkLayer.Present(ring, area, 1.15f, 750, () => true))
            {
                var watch = System.Diagnostics.Stopwatch.StartNew();
                while (!layer.IsDisposed && watch.ElapsedMilliseconds < 2000)
                {
                    Application.DoEvents();
                    Thread.Sleep(5);
                }
                if (!layer.IsDisposed || watch.ElapsedMilliseconds < 600) return 2;
            }
            using (var test = new Annotations(0))
            {
                bool keep = true;
                foreach (string state in new[] { "notab", "manytabs", "notext", "manyheadings", "first",
                                                "last", "expired", "changed", "limited", "unavailable",
                                                "gamehandoff", "gamecheck" }) {
                    var notice = LookupMark(state, area, 1);
                    if (notice.Verified || notice.Caption.Split('\n').Length != 2) return 2;
                }
                try { LookupMark("unknown", area, 1); return 2; }
                catch (InvalidOperationException) { }
                if (ResultMark("readmemory off readgraphics on",false,area,1,switches:true).Caption !=
                    "Memory Saver   Off\nGraphics acceleration   On" ||
                    ResultMark("readhome on",false,area,1,switches:true).Caption !=
                    "Chrome settings\nHome button   On") return 2;
                foreach (string bad in new[] { "readmemory ask", "readmemory on readmemory off", "other on" }) {
                    try { ResultMark(bad,false,area,1,switches:true); return 2; }
                    catch (InvalidOperationException) { }
                }
                if (ResultMark("Pop-ups block", false, area, 1, true).Caption != "Chrome defaults\nPop-ups block" ||
                    ResultMark("Images allow", false, area, 1, true).Caption != "Chrome defaults\nImages allow" ||
                    ResultMark("JavaScript allow", false, area, 1, true).Caption != "Chrome defaults\nJavaScript allow" ||
                    ResultMark("Location ask Notification block", false, area, 1, true).Caption !=
                    "Chrome defaults\nLocation ask   /   Notification block" ||
                    ResultMark("Location ask", false, area, 1, true).Caption != "Chrome defaults\nLocation ask" ||
                    ResultMark("Notification block", false, area, 1, true).Caption != "Chrome defaults\nNotification block" ||
                    ResultMark("Camera ask", false, area, 1, true).Caption != "Chrome defaults\nCamera ask" ||
                    ResultMark("Microphone block", false, area, 1, true).Caption != "Chrome defaults\nMicrophone block")
                    return 41;
                var brief = ResultMark("Task Manager", true, area, 1);
                var longer = ResultMark("48000 44100 100", true, area, 1, false, true);
                if (!brief.Verified || !longer.Verified || brief.ReadMs != 2200 ||
                    longer.ReadMs <= brief.ReadMs || longer.ReadMs > 4600) return 41;
                using (var result = Confirmation("Task Manager", true, area, 1, () => keep)) {
                    var wait = System.Diagnostics.Stopwatch.StartNew();
                    while (!result.IsDisposed && !result.Finished && wait.ElapsedMilliseconds < 1500) {
                        Application.DoEvents();
                        Thread.Sleep(5);
                    }
                    if (result.IsDisposed || !result.Finished) return 42;
                    wait.Restart();
                    while (!result.IsDisposed && wait.ElapsedMilliseconds < brief.ReadMs + 1000) {
                        Application.DoEvents();
                        Thread.Sleep(5);
                    }
                    if (!result.IsDisposed || wait.ElapsedMilliseconds < brief.ReadMs - 40) return 43;
                }
                using (var timing = Confirmation("48000 44100 100", true, area, 1, () => keep, false, true)) {
                    if (!IsWindowVisible(timing.Handle) ||
                        SendMessage(timing.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return 40;
                }
                using (var defaults = Confirmation("Camera ask Microphone block", true, area, 1, () => keep, true)) {
                    if (!IsWindowVisible(defaults.Handle) ||
                        SendMessage(defaults.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return 39;
                }
                using (var confirmation = Confirmation("Electrical Rules Checker", true, area, 1, () => keep)) {
                    if (!IsWindowVisible(confirmation.Handle) ||
                        SendMessage(confirmation.Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1) return 34;
                    keep = false;
                    var timeout = System.Diagnostics.Stopwatch.StartNew();
                    while (!confirmation.IsDisposed && timeout.ElapsedMilliseconds < 500) {
                        Application.DoEvents();
                        Thread.Sleep(5);
                    }
                    if (!confirmation.IsDisposed) return 35;
                }
                var box = new Rectangle(area.Left + 100, area.Top + 50, 90, 25);
                var tools = new string[] { "point", "ring", "arrow", "pen" };
                for (int i = 0; i < 13; i++) test.Add(Ink.ForTab(tools[i % 4], box, area, 3), area);
                if (test.marks.Count != 12) return 20;
                var last = test.marks.Last();
                test.Undo();
                if (test.marks.Count != 11 || !last.IsDisposed) return 21;
                test.Clear();
                if (test.marks.Count != 0) return 22;
            }
            Console.WriteLine("pass");
            return 0;
        }
        uint parent;
        if (args.Length != 1 || !UInt32.TryParse(args[0], out parent) || parent == 0) return 2;
        using (var context = new Annotations(parent))
        {
            context.Start();
            Application.Run(context);
        }
        return 0;
    }
}
