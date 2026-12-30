// A passive microphone indicator. The rendering thread sees only a coarse
// input level and a fixed prompt mode. It never receives request text.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

internal sealed class VoiceBadge
{
    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);
    [DllImport("user32.dll")] static extern bool GetCursorPos(out Point position);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after,
        int x, int y, int width, int height, uint flags);

    readonly bool folder;
    internal VoiceBadge(bool folder = false) { this.folder = folder; }

    volatile int level;
    volatile bool ready;

    internal static VoiceBadge Prepare(string mode, IntPtr window, bool wake, Func<bool> allowed, bool folder = false)
    {
        if (mode != "meter" && mode != "still") return null;
        try {
            var badge = new VoiceBadge(folder);
            var worker = new Thread(new ThreadStart(delegate {
                try {
                    SetThreadDpiAwarenessContext(new IntPtr(-4));
                    float scale = Math.Max(1f, Math.Min(2f, GetDpiForWindow(window) / 96f));
                    while (!badge.ready && allowed()) Thread.Sleep(12);
                    if (badge.ready && allowed())
                        badge.Show(wake, scale, allowed, delegate {
                            Point position;
                            if (!GetCursorPos(out position)) return Rectangle.Empty;
                            return Place(Screen.FromPoint(position).WorkingArea, position, scale, folder, wake);
                        }, pulse: mode == "meter" && !wake);
                } catch (Exception) { /* Optional drawing must not affect capture. */ }
            })) { IsBackground = true };
            worker.SetApartmentState(ApartmentState.STA);
            worker.Start();
            return badge;
        } catch (Exception) { return null; }
    }

    internal void Ready() { ready = true; }

    internal void Meter(byte[] frame)
    {
        int peak = 0;
        for (int i = 0; i < frame.Length; i += 2)
            peak = Math.Max(peak, Math.Abs((int)(short)(frame[i] | frame[i+1] << 8)));
        level = peak < 160 ? 0 : peak < 512 ? 1 : peak < 1600 ? 2 : peak < 5000 ? 3 : 4;
    }

    internal static Rectangle Place(Rectangle area, Point cursor, float scale, bool folder = false, bool wake = false)
    {
        if (!folder && !wake) return Place(area, cursor, scale, 202, 96);
        return Place(area, cursor, scale, folder ? 236 : 218, folder ? 76 : 56);
    }

    internal static Rectangle Place(Rectangle area, Point cursor, float scale, int width, int height)
    {
        int w = (int)Math.Ceiling(width * scale);
        int h = (int)Math.Ceiling(height * scale);
        int gap = Math.Min((int)(19 * scale), area.Height / 2 - h);
        if (!area.Contains(cursor) || area.Width < w || gap < 1) return Rectangle.Empty;
        int x = Math.Max(area.Left, Math.Min(area.Right-w, cursor.X+gap));
        int y = cursor.Y+gap+h <= area.Bottom ? cursor.Y+gap : cursor.Y-gap-h;
        return new Rectangle(x, y, w, h);
    }

    internal static GraphicsPath Round(float x, float y, float w, float h, float radius)
    {
        var path = new GraphicsPath();
        float d = 2 * radius;
        path.AddArc(x, y, d, d, 180, 90);
        path.AddArc(x+w-d, y, d, d, 270, 90);
        path.AddArc(x+w-d, y+h-d, d, d, 0, 90);
        path.AddArc(x, y+h-d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    // QPC shares a timebase across the microphone and annotation processes.
    // Never persist voice data or keep a layer alive to bridge the two helpers.
    internal static int ActivityFrame(double speed)
    {
        long ticks = System.Diagnostics.Stopwatch.GetTimestamp();
        return Phase(ticks * 1000.0 / System.Diagnostics.Stopwatch.Frequency, speed);
    }

    internal static int Phase(double ms, double speed)
    {
        return speed <= 0 ? -1 : (int)(ms / (16 * speed) % 120);
    }

    internal static void Activity(Graphics g, string state, string app, int step, int total, int phase,
                                  float strength = 0, int mark = -1, int seconds = 0)
    {
        bool done = state == "verified" || state == "check" || state == "stopped";
        bool running = state == "running" || done, listening = state == "listening", speech = state == "recognizing";
        double cycle = phase < 0 ? 0 : phase / 120.0;
        double breath = .5 - .5 * Math.Cos(cycle * 2 * Math.PI);
        bool timed = state == "thinking" && seconds >= 2;
        float width = running ? 196 : speech ? 154 : 126;
        using (var pill = Round(101 - width/2, 54, width, 40, 18))
        using (var bg = new SolidBrush(Color.FromArgb(242, 21, 25, 37)))
        using (var rim = new Pen(Color.FromArgb(75, 223, 244, 255)))
        using (var text = new Font("Segoe UI", 14, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var small = new Font("Segoe UI", 12, FontStyle.Regular, GraphicsUnit.Pixel))
        using (var center = new StringFormat { Alignment = StringAlignment.Center,
                LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap,
                Trimming = StringTrimming.EllipsisCharacter }) {
            g.FillPath(bg, pill);
            g.DrawPath(rim, pill);
            if (listening) {
                g.DrawString("Listening", text, Brushes.White, 49, 64);
                g.DrawLine(rim, 122, 67, 122, 81);
                g.DrawString("Esc", small, Brushes.Gainsboro, 129, 66);
            } else {
                string detail = running ? "Move the mouse to stop" : speech ? "Microphone off" : "Using local AI";
                if (timed) detail = "Local AI · " + seconds + "s";
                if (running) {
                    g.DrawString(app, text, Brushes.White, new RectangleF(12, 56, 126, 19), center);
                    if (!done) {
                        g.DrawString(step + "/" + total, small, Brushes.Aquamarine,
                                     new RectangleF(138, 56, 49, 19), center);
                    } else if (state == "verified") {
                        detail = total == 1 && (app == "Windows Settings" || app == "PowerToys")
                            ? "Page confirmed" : total == 1 ? "1 step verified" : total + " steps verified";
                        using (var pen = new Pen(Color.Aquamarine, 2.5f) { StartCap = LineCap.Round,
                                   EndCap = LineCap.Round, LineJoin = LineJoin.Round }) {
                            float t = mark < 0 ? 1 : (float)Ink.Ease(mark / 12.0);
                            float down = Math.Min(1, 3*t), up = Math.Max(0, (3*t - 1)/2);
                            if (up > 0)
                                g.DrawLines(pen, new[] {new PointF(156, 65), new PointF(160, 69),
                                                       new PointF(160 + 9*up, 69 - 9*up)});
                            else if (down > 0) g.DrawLine(pen, 156, 65, 156 + 4*down, 65 + 4*down);
                        }
                    } else {
                        detail = state == "check" ? "Check the result in Ask" : "Stopped \u00b7 See Ask";
                        g.DrawString(step + "/" + total, small, Brushes.LightSalmon,
                                     new RectangleF(138, 56, 49, 19), center);
                    }
                } else g.DrawString(speech ? "Checking speech" : "Thinking", text, Brushes.White,
                                  new RectangleF(26, 56, 150, 19), center);
                g.DrawString(detail, small, Brushes.Gainsboro, new RectangleF(5, 74, 192, 16), center);
            }
        }
        Ink.Pointer(g, new PointF(90, 20), 1.36f, 0, phase: cycle,
                    activity: .66 + .055 * strength + (listening ? .12 : .32) * breath);
    }

    internal static void Paint(Graphics g, Rectangle bounds, float scale, bool wake, float strength, bool folder = false, int phase = -1)
    {
        g.TranslateTransform(bounds.Left, bounds.Top);
        g.ScaleTransform(scale, scale);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        if (!wake && !folder) {
            Activity(g, "listening", "", 0, 0, phase, strength);
            return;
        }
        var accent = wake ? Color.FromArgb(112, 223, 204) : Color.FromArgb(255, 157, 138);
        int mid = folder ? 37 : 27;
        int keyX = folder ? 183 : 165;
        using (var body = Round(2, 2, folder ? 232 : 214, folder ? 71 : 51, 17))
        using (var key = Round(keyX, mid-12, 38, 25, 7))
        using (var background = new SolidBrush(Color.FromArgb(249, 17, 23, 35)))
        using (var border = new Pen(Color.FromArgb(68, 82, 104)))
        using (var muted = new SolidBrush(Color.FromArgb(187, 201, 221)))
        using (var bars = new Pen(accent, 3) { StartCap = LineCap.Round, EndCap = LineCap.Round })
        using (var title = new Font("Segoe UI", 15, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var detail = new Font("Segoe UI", 12, FontStyle.Regular, GraphicsUnit.Pixel)) {
            g.FillPath(background, body);
            g.DrawPath(border, body);
            g.DrawPath(border, key);
            if (wake) {
                for (int i = 0; i < 5; i++) {
                    float dy = (3 - Math.Abs(2-i)) * 2.3f;
                    g.DrawLine(bars, 17 + 6*i, mid-dy, 17 + 6*i, mid+dy);
                }
            } else {
                double cycle = phase < 0 ? 0 : phase / 120.0;
                double breath = .5 - .5 * Math.Cos(cycle * 2 * Math.PI);
                float size = .81f + .025f * strength + (float)(.045 * breath);
                Ink.Pointer(g, new PointF(29 - 8*size, mid - 8*size), size, 0,
                            phase: cycle, activity: .69 + .05 * strength + .11 * breath);
            }
            if (folder) {
                using (var label = new Font("Segoe UI", 10, FontStyle.Bold, GraphicsUnit.Pixel))
                using (var color = new SolidBrush(accent))
                    g.DrawString("LISTENING", label, color, 53, 8);
                g.DrawString("Which folder?", title, Brushes.White, 52, 23);
                g.DrawString("Say \u201cin Documents\u201d", detail, muted, 53, 45);
            } else {
                g.DrawString(wake ? "Mic armed" : "Listening", title, Brushes.White, 52, 7);
                g.DrawString(wake ? "Say wake phrase" : "Pause to finish", detail, muted, 53, 28);
            }
            g.DrawString("Esc", detail, muted, keyX+8, mid-8);
        }
    }

    internal void Show(bool wake, float scale, Func<bool> allowed, Func<Rectangle> position,
                       Action<InkLayer, int> inspect = null, bool pulse = false)
    {
        var bounds = position();
        if (bounds.IsEmpty || !allowed()) return;
        using (var layer = new InkLayer(bounds)) {
            int previous = -1, previousPhase = -1;
            float envelope = 0;
            var meterClock = System.Diagnostics.Stopwatch.StartNew();
            double speed = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION"));
            while (allowed()) {
                var next = position();
                if (next.IsEmpty) return;
                if (next != bounds) {
                    if (!SetWindowPos(layer.Handle, IntPtr.Zero, next.X, next.Y, 0, 0, 0x15)) return;
                    bounds = next;
                }
                int strength = pulse || inspect != null ? level : 0;
                int phase = pulse ? ActivityFrame(speed) : -1;
                if (strength != previous || phase != previousPhase) {
                    previousPhase = phase;
                    // Smooth the five-level input so abrupt syllables do not pop.
                    double elapsed = meterClock.Elapsed.TotalMilliseconds;
                    meterClock.Restart();
                    envelope += (strength - envelope) * (float)(1 - Math.Exp(-elapsed / (strength > envelope ? 65 : 170)));
                    layer.Render(g => Paint(g, bounds, scale, wake, envelope, folder, phase));
                    if (!allowed()) return;
                    if (previous < 0) layer.ShowPassive();
                    previous = strength;
                    if (inspect != null) inspect(layer, strength);
                }
                Application.DoEvents();
                Thread.Sleep(wake ? 65 : pulse && speed > 0 ? 15 : 40);
            }
        }
    }
}
