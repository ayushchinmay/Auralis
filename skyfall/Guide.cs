// Per-pixel alpha drawing shared by UIA hints and the desktop annotation tool.
// The DIB contains Open Computer Use's own ink only. No background image is acquired.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Win32.SafeHandles;
using Threads = System.Threading;

internal sealed class Ink
{
    public string Tool, Caption;
    public Color Color;
    public Point[] Path;
    public bool Follow;
    internal bool Verified;
    internal bool ClosesMenu;
    // For menu-shaped rows, keep the adjacent rows clear on approach and arrival.
    // Resolve the direction against the monitor, before cropping the DIB.
    internal int CaptionSide;
    internal int ReadMs { get { return Math.Max(2200, Math.Min(4600, 900 + 60 * Caption.Length)); } }
    public Rectangle Target;
    internal BatchProgress Batch;

    // A run of edits gets one stationary label outside the working area.
    // A small separate surface avoids repainting the space between the
    // moving tip and the label on every frame.
    internal sealed class BatchProgress
    {
        internal Rectangle WorkArea;
        internal string Title;
        internal int Completed, Total;

        internal Rectangle Place(Rectangle screen, float scale)
        {
            var safe = Rectangle.Inflate(screen, -8, -8);
            var size = new Size((int)Math.Ceiling(178 * scale), (int)Math.Ceiling(50 * scale));
            int gap = (int)Math.Ceiling(34 * scale);
            int x = WorkArea.Left + (WorkArea.Width - size.Width) / 2;
            int y = WorkArea.Top + (WorkArea.Height - size.Height) / 2;
            foreach (var p in new[] {
                new Point(WorkArea.Right + gap, y), new Point(WorkArea.Left - gap - size.Width, y),
                new Point(x, WorkArea.Top - gap - size.Height), new Point(x, WorkArea.Bottom + gap)
            }) {
                var box = new Rectangle(p, size);
                if (safe.Contains(box)) return box;
            }
            return Rectangle.Empty;
        }

        internal void Paint(Graphics g, Rectangle box, float scale)
        {
            var saved = g.Save();
            g.TranslateTransform(box.Left, box.Top);
            g.ScaleTransform(scale, scale);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            using (var path = Bubble(3, 3, 172, 44, 22))
            using (var bg = new SolidBrush(System.Drawing.Color.FromArgb(246, 20, 21, 25)))
            using (var edge = new Pen(System.Drawing.Color.FromArgb(58, 255, 255, 255)))
            using (var track = new Pen(System.Drawing.Color.FromArgb(69, 78, 84), 2.5f))
            using (var fill = new Pen(System.Drawing.Color.FromArgb(113, 240, 202), 2.5f)
                { StartCap = LineCap.Round, EndCap = LineCap.Round })
            using (var font = new Font("Segoe UI", 14, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var fmt = new StringFormat { LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.FillPath(bg, path);
                g.DrawPath(edge, path);
                g.DrawEllipse(track, 18, 16, 18, 18);
                if (Completed > 0) g.DrawArc(fill, 18, 16, 18, 18, -90, 360f * Completed / Total);
                g.DrawString(Title, font, Brushes.White, new RectangleF(45, 2, 125, 44), fmt);
            }
            g.Restore(saved);
        }
    }

    public static double DurationScale(string mode)
    {
        switch (mode)
        {
            case "instant": return 0;
            case "fast": return .5;
            case "slow": return 1.5;
            default: return 1;
        }
    }
    public double MotionMs { get { return Follow ? (Tool == "ring" ? 280 : 240) : 300; } }

    public Ink(string tool, Color color, string caption, params Point[] path)
    {
        Tool = tool;
        Color = color;
        Caption = caption;
        Path = path;
    }

    public static Ink ForTab(string tool, Rectangle box, Rectangle screen, int index)
    {
        return ForControl(tool, box, screen, "Tab " + index);
    }

    public static Ink ForControl(string tool, Rectangle box, Rectangle screen, string caption,
                                 bool closesMenu = false)
    {
        var blue = System.Drawing.Color.FromArgb(30, 112, 252);
        int mid = box.Left + box.Width / 2;
        int baseline = box.Bottom + 3;
        switch (tool)
        {
            case "ring":
                return new Ink("ring", blue, caption, new Point(box.Left - 4, box.Top - 3),
                    new Point(box.Right + 4, baseline)) { Follow = true, Target = box };
            case "point":
                // Land inside the row, clear of the usual left-aligned menu text.
                // Only the display anchor changes. UIA still invokes the control.
                int inset = Math.Min(box.Height / 3, 14);
                // Leave the sparkles clear of the shortcut on a command row.
                int offset = Math.Min(box.Width / 5, 72);
                int anchor = box.Width >= 4 * box.Height ? mid + (closesMenu ? offset / 3 : offset) : mid;
                return new Ink("point", blue, caption, new Point(anchor, box.Bottom - Math.Max(1, inset))) {
                    Target = box, ClosesMenu = closesMenu, CaptionSide = box.Width < 4 * box.Height ? 0 :
                        (mid - screen.Left > screen.Right - mid ? -1 : 1)
                };
            case "arrow":
                int dx = mid + 116 < screen.Right ? 108 : -108;
                bool above = box.Bottom + 125 > screen.Bottom;
                int end = above ? box.Top - 4 : baseline + 1;
                return new Ink("arrow", blue, caption, new Point(mid + dx, end + (above ? -82 : 82)),
                    new Point(mid, end)) { Follow = true, Target = box };
            case "pen":
                return new Ink("pen", blue, caption, new Point(box.Left, baseline + 3),
                    new Point(mid, baseline), new Point(box.Right, baseline + 1),
                    new Point(mid, baseline + 5)) { Follow = true, Target = box };
            default: throw new InvalidOperationException("tool");
        }
    }

    static GraphicsPath Bubble(float x, float y, float width, float height, float radius)
    {
        var p = new GraphicsPath();
        float d = radius * 2;
        p.AddArc(x, y, d, d, 180, 90);
        p.AddArc(x + width - d, y, d, d, 270, 90);
        p.AddArc(x + width - d, y + height - d, d, d, 0, 90);
        p.AddArc(x, y + height - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    static readonly PointF[] Arrow = {
        new PointF(.35f, 5.1f), new PointF(-.65f, 1.15f), new PointF(1.15f, -.65f), new PointF(5.1f, .35f),
        new PointF(9.3f, 1.42f), new PointF(13.3f, 2.85f), new PointF(17.2f, 4.4f),
        new PointF(21.7f, 6.2f), new PointF(21.1f, 11.1f), new PointF(17, 12.1f),
        new PointF(13.6f, 12.9f), new PointF(12.9f, 13.6f), new PointF(12.1f, 17),
        new PointF(11.1f, 21.1f), new PointF(6.2f, 21.7f), new PointF(4.4f, 17.2f),
        new PointF(2.85f, 13.3f), new PointF(1.42f, 9.3f), new PointF(.35f, 5.1f)
    };
    // Keep the mint highlights legible over white as well as dark surfaces.
    static void Spark(Graphics g, float x, float y, float radius, float shine)
    {
        var state = g.Save();
        g.TranslateTransform(x, y);
        g.ScaleTransform(radius * .86f, radius);
        using (var star = new GraphicsPath()) {
            for (int i = 0; i < 4; ++i) {
                float dx = i == 0 ? 1 : i == 2 ? -1 : 0;
                float dy = i == 1 ? 1 : i == 3 ? -1 : 0;
                star.AddBezier(dx, dy, dx*.33f, dy*.33f, -dy*.33f, dx*.33f, -dy, dx);
            }
            star.CloseFigure();
            using (var rim = new Pen(System.Drawing.Color.FromArgb(216, 8, 75, 66), 1.10f / radius)
                    { LineJoin = LineJoin.Round })
            using (var fill = new SolidBrush(System.Drawing.Color.FromArgb(
                        108 + (int)(80 * shine), 243 + (int)(12 * shine), 205 + (int)(31 * shine)))) {
                g.DrawPath(rim, star);
                g.FillPath(fill, star);
            }
        }
        g.Restore(state);
    }

    public static void Pointer(Graphics g, PointF tip, float scale, float rotation,
                               bool left = false, bool up = false, double shine = 0,
                               double activity = 0, float press = 0, double phase = 0,
                               float lift = 1)
    {
        var state = g.Save();
        g.TranslateTransform(tip.X, tip.Y);
        g.ScaleTransform(left ? -1 : 1, up ? -1 : 1);
        g.RotateTransform(rotation);
        g.ScaleTransform(scale, scale);
        float flight = (float)Math.Max(0, Math.Min(1, shine));
        float breath = (float)Math.Max(0, Math.Min(1, activity));
        float twinkle = (float)(.5 - .5 * Math.Cos(phase * 2 * Math.PI));
        // Keep a low, constant backlight under the body. Only the glints
        // change brightness, so a fast crossing never flashes the background.
        using (var pool = new GraphicsPath()) {
            pool.AddEllipse(-10, -10, 37, 37);
            using (var light = new PathGradientBrush(pool)) {
                light.CenterPoint = new PointF(8.5f, 8.5f);
                light.CenterColor = System.Drawing.Color.FromArgb(18, 71, 241, 193);
                light.SurroundColors = new[] { System.Drawing.Color.FromArgb(0, 71, 241, 193) };
                light.SetSigmaBellShape(1);
                g.FillPath(light, pool);
            }
        }
        // The smaller star catches the light in flight, the larger one on
        // contact. During a wait, ease the highlight between them.
        float primary = Math.Min(1, press + breath * twinkle);
        float secondary = Math.Min(1, flight + breath * (1 - twinkle));
        Spark(g, 21, -.65f - .5f * primary, 3.95f + .64f * primary, primary);
        Spark(g, 14.5f, -4 - .8f * secondary, 2.12f + .6f * secondary, .38f + .62f * secondary);
        float bodyScale = lift - .065f * press;
        g.ScaleTransform(bodyScale, bodyScale);
        using (var p = new GraphicsPath())
        {
            p.AddBeziers(Arrow);
            p.CloseFigure();
            g.TranslateTransform(0, 1);
            // A narrow shadow follows the silhouette, even during contact.
            using (var outer = new Pen(System.Drawing.Color.FromArgb(9, 4, 15, 22), 5f) { LineJoin = LineJoin.Round })
                g.DrawPath(outer, p);
            using (var shadow = new Pen(System.Drawing.Color.FromArgb(24, 4, 15, 22), 2.5f))
                g.DrawPath(shadow, p);
            g.TranslateTransform(0, -1);
            using (var body = new SolidBrush(System.Drawing.Color.FromArgb(255, 7, 10, 16)))
                g.FillPath(body, p);
            using (var edge = new Pen(System.Drawing.Color.FromArgb(250, 255, 255, 255), 1.38f) { LineJoin = LineJoin.Round })
                g.DrawPath(edge, p);
        }
        g.Restore(state);
    }

    internal static float RestAngle(PointF tip, Rectangle screen, float scale)
    {
        bool left = tip.X + 22 * scale > screen.Right;
        bool up = tip.Y + 24 * scale > screen.Bottom;
        return left ? (up ? 180 : 90) : (up ? -90 : 0);
    }

    internal static float Turn(float from, float to, double fraction)
    {
        float delta = (to - from) % 360;
        if (delta > 180) delta -= 360;
        if (delta < -180) delta += 360;
        return from + delta * (float)Ease(fraction);
    }

    // Choose a side for the complete stroke. Testing the moving tip on each
    // paint used to turn the arrow 90 degrees twice per ring at a screen edge.
    internal float StrokeAngle(Rectangle screen, float scale)
    {
        if (!Follow) return RestAngle(Path[Path.Length - 1], screen, scale);
        int right = Path[0].X, bottom = Path[0].Y;
        foreach (var point in Path) {
            right = Math.Max(right, point.X);
            bottom = Math.Max(bottom, point.Y);
        }
        // Allow for the hand-drawn curve extending past its control points.
        float pad = (Tool == "ring" ? 5 : Tool == "arrow" ? 24 : 3) * scale;
        return RestAngle(new PointF(right + pad, bottom + pad), screen, scale);
    }

    internal static RectangleF CursorBounds(PointF tip, Rectangle screen, float scale)
    {
        float reach = 33 * scale, rim = 15 * scale;
        // Keep the usual attitude when only the soft shadow crosses an edge.
        float angle = RestAngle(tip, screen, scale);
        float x = angle > 0 ? tip.X - reach : tip.X - rim;
        float y = angle == -90 || angle == 180 ? tip.Y - reach : tip.Y - rim;
        return new RectangleF(x, y, reach + rim, reach + rim);
    }

    internal static RectangleF CaptionBounds(PointF tip, Rectangle screen, Rectangle target,
                                            float width, float height, float scale, int side = 0)
    {
        var safe = RectangleF.Inflate(screen, -8, -8);
        if (width < 60 || height > safe.Height || width > safe.Width) return RectangleF.Empty;
        var cursor = CursorBounds(tip, screen, scale);
        var avoid = target.IsEmpty ? cursor : RectangleF.Inflate(target, 7 * scale, 7 * scale);
        float x = Math.Max(safe.Left, Math.Min(tip.X + 20 * scale, safe.Right - width));
        float y = Math.Max(safe.Top, Math.Min(tip.Y + 25 * scale, safe.Bottom - height));
        float gap = 6 * scale;
        if (side != 0) {
            float center = target.Top + (target.Height - height) / 2f;
            float top = Math.Max(safe.Top, Math.Min(center, safe.Bottom - height));
            float left = Math.Min(avoid.Left, cursor.Left) - gap - width;
            float right = Math.Max(avoid.Right, cursor.Right) + gap;
            var beside = new RectangleF(side < 0 ? left : right, top, width, height);
            if (safe.Contains(beside)) return beside;
            beside.X = side < 0 ? right : left;
            if (safe.Contains(beside)) return beside;
        }
        foreach (var pos in new[] {
            new PointF(x, Math.Max(avoid.Bottom, cursor.Bottom) + gap),
            new PointF(x, Math.Min(avoid.Top, cursor.Top) - gap - height),
            new PointF(Math.Max(avoid.Right, cursor.Right) + gap, y),
            new PointF(Math.Min(avoid.Left, cursor.Left) - gap - width, y),
            new PointF(x, avoid.Bottom + gap), new PointF(x, avoid.Top - gap - height)
        })
        {
            var box = new RectangleF(pos.X, pos.Y, width, height);
            if (safe.Contains(box) && !box.IntersectsWith(avoid) && !box.IntersectsWith(cursor)) return box;
        }
        return RectangleF.Empty;
    }

    public static void Pill(Graphics g, string text, PointF anchor, Rectangle bounds, Color ink, float scale,
                            Rectangle target = default(Rectangle), double visibility = 1, double check = -1, double busy = -1, int side = 0)
    {
        if (visibility <= 0 || String.IsNullOrWhiteSpace(text)) return;
        visibility = Math.Min(1, visibility);
        var lines = text.Split('\n');
        bool detail = lines.Length > 1;
        using (var font = new Font("Segoe UI", 14 * scale, FontStyle.Regular, GraphicsUnit.Pixel))
        using (var small = new Font("Segoe UI", 13 * scale, FontStyle.Regular, GraphicsUnit.Pixel))
        using (var fmt = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center,
            FormatFlags = StringFormatFlags.NoWrap, Trimming = StringTrimming.EllipsisCharacter })
        {
            float measured = Math.Max(g.MeasureString(lines[0], font).Width,
                detail ? g.MeasureString(lines[1], small).Width : 0);
            float width = Math.Min(bounds.Width - 16, Math.Min(390 * scale, measured + (check < 0 ? 40 : 48) * scale));
            float height = (detail ? 58 : 36) * scale;
            var box = CaptionBounds(anchor, bounds, target, width, height, scale, side);
            if (box.IsEmpty) return;
            float x = box.Left;
            float y = box.Top;
            // Fade the whole caption as one unit. Keep its final width so the
            // first and last letters are visible together on either side.
            float dotX = x + 15 * scale;
            if (check < 0) {
                float lift = (float)(4 * scale * (1 - visibility));
                // Approach from the control without leaving the safe rectangle.
                float offset = !target.IsEmpty && box.Top >= target.Bottom ? -lift : lift;
                y = Math.Max(bounds.Top + 8, Math.Min(bounds.Bottom - 8 - height, y + offset));
            }
            float radius = Math.Min(width / 2, (detail ? 14 : 18) * scale);
            if (check < 0 && ink.ToArgb() == System.Drawing.Color.FromArgb(30, 112, 252).ToArgb())
                ink = System.Drawing.Color.FromArgb(105, 238, 202);
            for (int n = 5; n >= 1; n--)
                using (var p = Bubble(x - n, y + 2 - n, width + n * 2, height + n * 2, radius + n))
                using (var shadow = new SolidBrush(System.Drawing.Color.FromArgb((int)(12 * visibility), 10, 15, 30)))
                    g.FillPath(shadow, p);
            using (var p = Bubble(x, y, width, height, radius))
            using (var bg = new LinearGradientBrush(new RectangleF(x, y - 1, width, height + 2),
                System.Drawing.Color.FromArgb((int)(242 * visibility), 26, 27, 30),
                System.Drawing.Color.FromArgb((int)(249 * visibility), 16, 17, 20), 90f))
            using (var edge = new Pen(System.Drawing.Color.FromArgb((int)(46 * visibility), 255, 255, 255), Math.Max(1, scale * .8f)))
            {
                g.FillPath(bg, p);
                g.DrawPath(edge, p);
            }
            if (check < 0) {
                // Keep the label still as the waiting dot breathes.
                double wave = WaitWave(busy);
                float r = (float)(3.5 + 1.5 * wave) * scale;
                using (var dot = new SolidBrush(System.Drawing.Color.FromArgb((int)(ink.A * visibility * (1 - .38 * wave)), ink)))
                    g.FillEllipse(dot, dotX - r, y + 18 * scale - r, 2*r, 2*r);
            } else if (check > 0) {
                using (var pen = new Pen(System.Drawing.Color.FromArgb((int)(ink.A * visibility), ink), 2.3f * scale)
                    { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                using (var mark = new GraphicsPath()) {
                    mark.AddLines(new[] { new PointF(x + 11 * scale, y + 18 * scale),
                                          new PointF(x + 15 * scale, y + 22 * scale),
                                          new PointF(x + 23 * scale, y + 13 * scale) });
                    Trace(mark, check);
                    g.DrawPath(pen, mark);
                }
            }
            float inset = (check < 0 ? 26 : 29) * scale;
            using (var title = new SolidBrush(System.Drawing.Color.FromArgb((int)(255 * visibility), 250, 251, 252)))
                g.DrawString(lines[0], font, title,
                new RectangleF(x + inset, y, width - inset - 11 * scale, 36 * scale), fmt);
            if (detail)
                using (var hint = new SolidBrush(System.Drawing.Color.FromArgb((int)(255 * visibility), 204, 210, 218)))
                    g.DrawString(lines[1], small, hint,
                        new RectangleF(x + inset, y + 26 * scale, width - inset - 11 * scale, 26 * scale), fmt);
        }
    }

    static void Stroke(Graphics g, GraphicsPath path, Color ink, float size)
    {
        using (var pen = new Pen(System.Drawing.Color.FromArgb(212, 255, 255, 255), size + 2.0f)
            { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
        {
            g.DrawPath(pen, path);
            pen.Width = size;
            pen.Color = ink;
            g.DrawPath(pen, path);
        }
    }

    internal static double WaitWave(double phase)
    {
        return phase < 0 ? 0 : .5 - .5 * Math.Cos(2 * Math.PI * phase);
    }

    internal const double WaitActivity = .62;

    internal static double Glide(double t)
    {
        t = Math.Max(0, Math.Min(1, t));
        // Integrate a smoothstep velocity ramp over the first 30% and
        // last 50%. The short cruise spreads travel across more frames
        // while keeping velocity and acceleration continuous at each join.
        if (t >= .30 && t <= .50) return (t - .15) / .60;
        double ramp = t < .30 ? .30 : .50;
        double u = (t < .30 ? t : 1 - t) / ramp;
        double travel = ramp * u*u*u * (1 - .5*u) / .60;
        return t < .30 ? travel : 1 - travel;
    }

    internal static double Ease(double fraction)
    {
        double t = Math.Max(0, Math.Min(1, fraction));
        return t * t * (3 - 2 * t);
    }

    // Reveal a curve by arc length. The pointer sits at the moving end even on uneven pen samples.
    static PointF Trace(GraphicsPath curve, double fraction)
    {
        if (curve.PointCount == 0) return PointF.Empty;
        if (fraction >= 1) return curve.GetLastPoint();
        // Flattening a Bezier can round its first pixel on negative-coordinate
        // monitors. Keep the exact arrival point until there is ink to draw.
        if (fraction <= 0) {
            var first = curve.PathPoints[0];
            curve.Reset();
            return first;
        }
        curve.Flatten(null, .33f);
        var points = curve.PathPoints;
        double total = 0;
        var lengths = new double[points.Length];
        for (int i = 1; i < points.Length; i++)
        {
            double x = points[i].X - points[i - 1].X, y = points[i].Y - points[i - 1].Y;
            total += lengths[i] = Math.Sqrt(x * x + y * y);
        }
        curve.Reset();
        double remaining = total * fraction;
        PointF tip = points[0];
        for (int i = 1; i < points.Length && remaining > 0; i++)
        {
            if (lengths[i] <= 0) continue;
            var origin = points[i - 1];
            float t = (float)Math.Min(1, remaining / lengths[i]);
            tip = new PointF(origin.X + t * (points[i].X - origin.X), origin.Y + t * (points[i].Y - origin.Y));
            curve.AddLine(origin, tip);
            remaining -= lengths[i];
        }
        return tip;
    }

    PointF RingPoint(int i, float scale)
    {
        var first = Path[0];
        var last = Path[Path.Length - 1];
        float rx = Math.Max(20 * scale, Math.Abs(last.X - first.X) / 2f);
        float ry = Math.Max(13 * scale, Math.Abs(last.Y - first.Y) / 2f);
        double a = (Follow ? .47 : -1.12) + 6.67 * i / 96;
        float x = (float)(rx * Math.Cos(a) + scale * 1.7 * Math.Sin(3 * a));
        float y = (float)(ry * Math.Sin(a) + scale * 1.2 * Math.Cos(4 * a) - x * .045);
        return new PointF((first.X + last.X) / 2f + x,
            (first.Y + last.Y) / 2f + y + (float)(i / 96.0 - .5) * scale * 3);
    }

    static PointF Constrain(PointF tip, Rectangle screen, float scale)
    {
        float inset = 3 * scale;
        return new PointF(Math.Max(screen.Left + inset, Math.Min(tip.X, screen.Right - inset)),
                          Math.Max(screen.Top + inset, Math.Min(tip.Y, screen.Bottom - inset)));
    }

    internal PointF PenDown(Rectangle screen, float scale)
    {
        return Constrain(Tool == "ring" ? RingPoint(0, scale) : (PointF)Path[0], screen, scale);
    }

    internal double StrokeShine(double progress)
    {
        return Follow ? Ease(progress / .18) * (1 - Ease((progress - .76) / .16)) : 0;
    }

    public PointF Paint(Graphics g, Rectangle screen, float scale, double progress, bool pointer = true,
                        PointF? approach = null, double busy = -1, float press = 0,
                        double captionOpacity = 1, float? facing = null)
    {
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        var first = Path[0];
        var last = Path[Path.Length - 1];
        PointF tip = last;
        double trace = Follow ? Ease((progress - .28) / .62) : progress;
        using (var p = new GraphicsPath())
        {
            if (Tool == "ring")
            {
                float cx = (first.X + last.X) / 2f, cy = (first.Y + last.Y) / 2f;
                float rx = Math.Max(20 * scale, Math.Abs(last.X - first.X) / 2f);
                float ry = Math.Max(13 * scale, Math.Abs(last.Y - first.Y) / 2f);
                var points = new PointF[97];
                for (int i = 0; i < points.Length; ++i) points[i] = RingPoint(i, scale);
                p.AddLines(points);
                PointF edge = Trace(p, trace);
                tip = Follow ? edge : new PointF(cx + rx * .64f, cy + ry * .73f);
            }
            else if (Tool == "arrow")
            {
                float dx = last.X - first.X, dy = last.Y - first.Y;
                float length = (float)Math.Sqrt(dx * dx + dy * dy);
                if (length > 5)
                {
                    float bend = Math.Min(.2f, 32 * scale / length);
                    p.AddBezier(first, new PointF(first.X + .3f * dx - dy * bend, first.Y + .3f * dy + dx * bend),
                        new PointF(first.X + .7f * dx - dy * bend, first.Y + .7f * dy + dx * bend), last);
                    if (Follow) tip = Trace(p, trace);
                    double angle = Math.Atan2(.3f * dy - dx * bend, .3f * dx + dy * bend);
                    double head = Follow ? Ease((progress - .88) / .12) : 1;
                    if (head > 0) foreach (double wing in new double[] { -.54, .54 })
                    {
                        double l = Math.Min(18 * scale, .32 * length) * head;
                        p.StartFigure();
                        p.AddLine(last.X, last.Y, (float)(last.X - l * Math.Cos(angle + wing)),
                            (float)(last.Y - l * Math.Sin(angle + wing)));
                    }
                }
            }
            else if (Tool == "pen")
            {
                if (Path.Length > 2) p.AddCurve(Path, .35f);
                else p.AddLine(first, new Point(last.X + 1, last.Y));
                if (Follow) tip = Trace(p, trace);
            }
            if (p.PointCount > 0) Stroke(g, p, Color, 3.6f * scale);
        }
        if (pointer && (Follow || Tool == "ring" || Tool == "point"))
        {
            double t = Follow ? 1 - Glide(progress / .28) : 1 - Glide(progress);
            float sx = tip.X + 130 * scale > screen.Right ? -1 : 1;
            float sy = tip.Y + 86 * scale > screen.Bottom ? -1 : 1;
            var origin = approach ?? new PointF(tip.X + sx * 108 * scale, tip.Y + sy * 62 * scale);
            tip.X += (float)((origin.X - tip.X) * t);
            tip.Y += (float)((origin.Y - tip.Y) * t - scale * 9 * Math.Sin(t * Math.PI));
            // Keep the tip near the stroke even when the stroke extends beyond the display.
            tip = Constrain(tip, screen, scale);
            double wave = WaitWave(busy);
            Pointer(g, tip, scale, facing ?? (StrokeAngle(screen, scale) - (float)(3 * t)),
                    shine: busy < 0 ? StrokeShine(progress) : 0,
                    press: press, phase: Math.Max(0, busy), activity: WaitActivity * wave);
        }
        if (Tool == "text") tip = new PointF(tip.X - 26 * scale, tip.Y - 29 * scale);
        if (pointer && Verified)
            Pill(g, Caption, last, screen, Color, scale, Target, Ease((progress - .25) / .45),
                 Ease((progress - .48) / .52));
        else if (pointer) {
            double reveal = Follow ? Ease((progress - .82) / .18) : Ease((progress - .67) / .33);
            // The cursor may still be rounding a corner during the fade.
            // Lay out the caption from the final tip so it cannot swap sides.
            var anchor = Follow ? Constrain(Tool == "ring" ? RingPoint(96, scale) : (PointF)last, screen, scale) : tip;
            Pill(g, Caption, anchor, screen, Color, scale, Target, reveal * captionOpacity, busy: busy, side: CaptionSide);
        }
        return tip;
    }
}

// One signal per drawing. A late watchdog can only dismiss its own layer.
internal sealed class HintDismissal
{
    readonly object gate = new object();
    InkLayer target;
    bool cancelled;

    // The rendering thread already created the handle for the first frame.
    internal bool Attach(InkLayer layer)
    {
        lock (gate)
        {
            if (cancelled) return false;
            target = layer;
            layer.Disposed += delegate { lock (gate) target = null; };
            return true;
        }
    }

    internal void Cancel()
    {
        InkLayer layer;
        lock (gate)
        {
            if (cancelled) return;
            cancelled = true;
            layer = target;
        }
        if (layer == null) return;
        try { layer.BeginInvoke(new Action(layer.Close)); }
        catch (InvalidOperationException) { } // Handle already destroyed.
    }
}

internal class InkLayer : Form
{
    internal bool Finished { get; private set; }
    internal event Action FinishedDrawing;
    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    struct Blend { public byte operation, flags, opacity, alpha; }
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr window, IntPtr dst,
        ref Point origin, ref Size size, IntPtr source, ref Point from, int key, ref Blend mix, int flags);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr source);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr bitmap);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr bitmap);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after,
        int x, int y, int width, int height, uint flags);
    readonly bool interactive;
    public InkLayer(Rectangle bounds, bool interactive = false)
    {
        this.interactive = interactive;
        FormBorderStyle = FormBorderStyle.None;
        AutoScaleMode = AutoScaleMode.None;
        Enabled = interactive;
        ShowInTaskbar = false;
        // WinForms TopMost=true can assign thread focus during handle creation.
        // Set the Z order only when showing the appropriate type of layer.
        StartPosition = FormStartPosition.Manual;
        Bounds = bounds;
    }
    protected override bool ShowWithoutActivation { get { return !interactive; } }
    public void ShowPassive()
    {
        // SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_NOMOVE | SWP_NOSIZE.
        if (interactive || !SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x53))
            throw new InvalidOperationException("show");
    }
    protected override CreateParams CreateParams
    {
        get
        {
            var p = base.CreateParams;
            p.ExStyle |= 0x80000 | 0x80;
            if (!interactive)
            {
                p.Style |= 0x08000000; // WS_DISABLED, no keyboard or mouse input
                p.ExStyle |= 0x08000000 | 0x20;
            }
            return p;
        }
    }
    protected override void WndProc(ref Message m)
    {
        if (!interactive && m.Msg == 0x84) { m.Result = new IntPtr(-1); return; }
        base.WndProc(ref m);
    }
    public void Render(Action<Graphics> paint, byte opacity = 255)
    {
        RenderAt(Bounds, paint, opacity);
    }

    // One top-down, premultiplied surface per navigation thread. Draw directly
    // into the pixels that Windows will composite. The bitmap view has the
    // exact current size even when a smaller frame reuses a larger allocation.
    internal sealed class CursorSurface : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Header
        {
            internal int size, width, height;
            internal ushort planes, depth;
            internal int compression, bytes, xRes, yRes, colors, important;
        }
        [DllImport("gdi32.dll")]
        static extern IntPtr CreateDIBSection(IntPtr dc, ref Header info, uint usage,
                                             out IntPtr bits, IntPtr section, uint offset);
        [DllImport("gdi32.dll")] static extern bool GdiFlush();
        IntPtr dc, pixels, original, bits;
        int width, height;
        Bitmap view;
        internal int Allocations { get; private set; }

        internal Bitmap Draw(Rectangle frame, Action<Graphics> paint)
        {
            // Large ink and unusually large UIA targets use the one-shot path.
            if (frame.Width <= 0 || frame.Height <= 0 || frame.Width > 2048 || frame.Height > 1024)
                return null;
            if (frame.Width > width || frame.Height > height) {
                int w = Math.Max(width, (frame.Width + 63) & ~63);
                int h = Math.Max(height, (frame.Height + 63) & ~63);
                Dispose();
                var info = new Header { size = Marshal.SizeOf(typeof(Header)), width = w,
                                        height = -h, planes = 1, depth = 32 };
                dc = CreateCompatibleDC(IntPtr.Zero);
                if (dc != IntPtr.Zero)
                    pixels = CreateDIBSection(dc, ref info, 0, out bits, IntPtr.Zero, 0);
                if (pixels != IntPtr.Zero && bits != IntPtr.Zero)
                    original = SelectObject(dc, pixels);
                if (original == IntPtr.Zero) { Dispose(); return null; }
                width = w;
                height = h;
                ++Allocations;
            } else {
                // Finish any queued GDI use before GDI+ writes the same bits.
                GdiFlush();
            }
            if (view == null || view.Size != frame.Size) {
                if (view != null) view.Dispose();
                view = new Bitmap(frame.Width, frame.Height, width * 4, PixelFormat.Format32bppPArgb, bits);
            }
            using (var g = Graphics.FromImage(view)) {
                g.Clear(System.Drawing.Color.Transparent);
                g.TranslateTransform(-frame.Left, -frame.Top);
                paint(g);
            }
            return view;
        }

        internal void Render(InkLayer layer, Rectangle frame, Action<Graphics> paint, byte opacity = 255)
        {
            var bitmap = Draw(frame, paint);
            if (bitmap == null) layer.RenderAt(frame, paint, opacity);
            else layer.PresentPixels(frame, dc, bitmap, opacity);
        }

        public void Dispose()
        {
            if (view != null) view.Dispose();
            view = null;
            if (original != IntPtr.Zero) SelectObject(dc, original);
            if (pixels != IntPtr.Zero) DeleteObject(pixels);
            if (dc != IntPtr.Zero) DeleteDC(dc);
            dc = pixels = original = bits = IntPtr.Zero;
            width = height = 0;
        }
    }

    void PresentPixels(Rectangle frame, IntPtr dc, Bitmap bitmap, byte opacity)
    {
        var mix = new Blend { opacity = opacity, alpha = 1 };
        var origin = frame.Location;
        var size = frame.Size;
        var blank = Point.Empty;
        if (!UpdateLayeredWindow(Handle, IntPtr.Zero, ref origin, ref size, dc, ref blank, 0, ref mix, 2))
            throw new InvalidOperationException("layer");
#if CHROME_MOTION_LAB
        BrowserNav.RecordInk(frame, bitmap);
#endif
    }

    internal void RenderAt(Rectangle frame, Action<Graphics> paint, byte opacity = 255)
    {
        using (var bitmap = new Bitmap(frame.Width, frame.Height, PixelFormat.Format32bppPArgb))
        {
            using (var g = Graphics.FromImage(bitmap))
            {
                g.TranslateTransform(-frame.Left, -frame.Top);
                paint(g);
            }
            var pixels = bitmap.GetHbitmap(System.Drawing.Color.FromArgb(0));
            var dc = CreateCompatibleDC(IntPtr.Zero);
            if (dc == IntPtr.Zero)
            {
                DeleteObject(pixels);
                throw new InvalidOperationException("dc");
            }
            var old = SelectObject(dc, pixels);
            try { PresentPixels(frame, dc, bitmap, opacity); }
            finally { SelectObject(dc, old); DeleteObject(pixels); DeleteDC(dc); }
        }
    }

    internal static Rectangle DrawingBounds(Ink ink, Rectangle screen, float scale)
    {
        int minX = ink.Path[0].X, minY = ink.Path[0].Y, maxX = minX, maxY = minY;
        foreach (var pt in ink.Path)
        {
            minX = Math.Min(minX, pt.X); maxX = Math.Max(maxX, pt.X);
            minY = Math.Min(minY, pt.Y); maxY = Math.Max(maxY, pt.Y);
        }
        if (!ink.Target.IsEmpty)
        {
            minY = Math.Min(minY, ink.Target.Top);
            maxY = Math.Max(maxY, ink.Target.Bottom);
        }
        int padX = (int)(Math.Min(560, 70 + ink.Caption.Length * 15) * scale);
        padX = Math.Max(padX, (int)(165 * scale));
        // Expand only toward the label, with a cap for very wide UIA controls.
        int extra = Math.Min(ink.Target.Width / 2, (int)(240 * scale));
        if (ink.CaptionSide < 0) minX -= extra;
        if (ink.CaptionSide > 0) maxX += extra;
        int padY = (int)(125 * scale);
        var bounds = Rectangle.Intersect(screen, Rectangle.FromLTRB(
            minX - padX, minY - padY, maxX + padX, maxY + padY));
        if (bounds.Width <= 0 || bounds.Height <= 0 || (long)bounds.Width * bounds.Height > 11000000)
            throw new InvalidOperationException("bounds");
        return bounds;
    }

    // A drawing and its approach share one tip. While in transit the layer
    // only covers the pointer, even on a diagonal across a large monitor.
    internal sealed class GuideMotion
    {
        readonly Rectangle screen;
        readonly float scale;
        readonly double speed;
        Ink ink;
        NavigationPointer.Move hop;
        PointF start, previousTip;
        double began, lastPaint, duration, travel, fraction, progress, sampleMs;
        float facing;
        internal PointF Tip { get; private set; }
        internal Rectangle Bounds { get; private set; }
        internal bool Finished { get { return progress >= 1; } }
        internal bool InFlight { get { return hop != null && fraction < 1; } }

        public GuideMotion(Ink first, Rectangle area, float zoom, double rate)
        {
            screen = area;
            scale = zoom;
            speed = rate;
            ink = first;
            Bounds = DrawingBounds(ink, screen, scale);
            facing = ink.StrokeAngle(screen, scale);
            if (CanAnimate && (ink.Follow || ink.Tool == "ring" || ink.Tool == "point"))
                duration = ink.MotionMs * speed;
        }

        bool CanAnimate { get { return speed > 0 && (long)Bounds.Width * Bounds.Height < 900000; } }

        // The first approach is drawn by Ink.Paint, before a Move exists.
        // Use its displayed tip velocity just as we do during a stroke.
        bool SamplingTip {
            get { return progress > 0 && (ink.Follow ? progress < .90 :
                (ink.Tool == "point" || ink.Tool == "ring") && progress < 1); }
        }

        internal void Redirect(Ink next, double ms)
        {
            var prior = hop;
            var priorStart = start;
            double priorTravel = travel;
            double shine = ink.StrokeShine(progress);
            bool movingTip = SamplingTip;
            ink = next;
            Bounds = DrawingBounds(ink, screen, scale);
            began = ms;
            start = Tip;
            hop = null;
            duration = travel = 0;
            if (CanAnimate && (ink.Tool == "point" || ink.Follow)) {
                hop = NavigationPointer.Move.ForGuide(ink, screen, Bounds, scale, facing, shine);
                travel = hop.Duration(start, speed);
                // The approach replaces the first 28% of a drawing. Preserve
                // the stroke's own pace and its exact first pixel.
                duration = travel + (ink.Follow ? .72 * ink.MotionMs * speed : 0);
                double gap = ms - lastPaint;
                if (travel > 0 && gap >= 0 && gap < 50) {
                    if (prior != null && fraction < 1) {
                        hop.ContinueFrom(prior, priorStart, fraction);
                        hop.RedirectFrom(prior, priorStart, fraction, priorTravel, travel);
                        began -= Math.Min(16, gap);
                    } else if (movingTip && sampleMs >= 1 && sampleMs < 50) {
                        // A new target can arrive mid-stroke. Estimate the tangent
                        // from the last two painted tips, then use the same speed
                        // and sideways limits as a mid-flight turn.
                        double ratio = travel / sampleMs;
                        hop.Redirect(start, (start.X - previousTip.X) * ratio,
                                     (start.Y - previousTip.Y) * ratio);
                        began -= Math.Min(16, gap);
                    }
                }
            }
            sampleMs = 0;
            progress = 0;
        }

        internal Rectangle Advance(double ms)
        {
            sampleMs = SamplingTip ? ms - lastPaint : 0;
            previousTip = Tip;
            lastPaint = ms;
            double elapsed = ms - began;
            fraction = elapsed >= travel ? 1 : elapsed / travel;
            if (InFlight) {
                progress = 0;
                Tip = hop.Position(start, fraction);
                facing = hop.Facing(start, fraction) + hop.Tilt(start, fraction);
                return hop.Frame(Tip, fraction, !ink.Follow);
            }
            progress = elapsed >= duration ? 1 : hop == null ? elapsed / duration :
                .28 + .72 * (elapsed - travel) / (duration - travel);
            facing = ink.StrokeAngle(screen, scale);
            return Bounds;
        }

        internal void Draw(Graphics g)
        {
            if (InFlight) hop.Draw(g, start, Tip, fraction, caption: !ink.Follow);
            else Tip = ink.Paint(g, Bounds, scale, progress, facing: facing);
        }
    }

    // A one-shot wake also works when input starves WM_TIMER. Idle
    // validity checks use a regular timer, never a busy or polling loop.
    sealed class GuideTimer
    {
        readonly NavigationPointer.FrameTimer timer;
        readonly Threads.RegisteredWaitHandle registration;
        readonly Threads.Timer ordinary;
        internal Action Frame;

        internal GuideTimer(InkLayer layer, bool animate)
        {
            Action post = delegate {
                try { layer.BeginInvoke(Frame); }
                catch (InvalidOperationException) { } // Handle destroyed during shutdown.
            };
            ordinary = new Threads.Timer(delegate { post(); }, null, -1, -1);
            timer = new NavigationPointer.FrameTimer(animate);
            layer.Disposed += delegate {
                if (registration != null) registration.Unregister(null);
                timer.Dispose();
                ordinary.Dispose();
            };
            if (timer.Available)
                registration = Threads.ThreadPool.RegisterWaitForSingleObject(
                    timer, delegate { post(); }, null, Threads.Timeout.Infinite, false);
        }

        internal void Arm(double ms, bool moving)
        {
            if (!moving || !timer.Arm(ms)) ordinary.Change((int)Math.Ceiling(ms), -1);
        }
    }

    public static InkLayer Present(Ink ink, Rectangle screen, float scale, int lifetime, Func<bool> valid,
                                   bool monitorInput = false, HintDismissal dismissal = null,
                                   Func<Ink> follow = null)
    {
        double speed = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION"));
        var motion = new GuideMotion(ink, screen, scale, speed);
        var layer = new InkLayer(motion.Bounds);
        var surface = new CursorSurface();
        layer.Disposed += delegate { surface.Dispose(); };
        var clock = Stopwatch.StartNew();
        bool animating = false;
        double lastFrame = 0;
        // Count reading time from the first complete frame, independent of motion speed.
        long expires = lifetime;
        Action update = delegate {
            double ms = clock.Elapsed.TotalMilliseconds;
            if (ms >= expires || !valid()) { layer.Close(); return; }
            if (follow != null)
            {
                var next = follow();
                if (next == null) { layer.Close(); return; }
                if (next != ink)
                {
                    ink = next;
                    motion.Redirect(next, ms);
                    layer.Finished = false;
                }
            }
            bool fading = speed > 0 && ms > expires - 220;
            animating = fading;
            if (layer.Finished && !fading) return;
            lastFrame = ms;
            byte opacity = fading ? (byte)(255 * (expires - ms) / 220) : (byte)255;
            var frame = motion.Advance(ms);
            surface.Render(layer, frame, motion.Draw, opacity);
            if (!layer.Finished && motion.Finished)
            {
                if (ink.Verified) expires = clock.ElapsedMilliseconds + ink.ReadMs + (speed > 0 ? 220 : 0);
                layer.Finished = true;
                if (layer.FinishedDrawing != null) layer.FinishedDrawing();
            }
            animating = !layer.Finished || fading;
        };
        try
        {
            update();
            if (!layer.IsDisposed)
            {
                if (dismissal != null && (!valid() || !dismissal.Attach(layer)))
                {
                    layer.Dispose();
                    return layer;
                }
                layer.ShowPassive();
                // Arm only after each paint. One wake-up can post at most one
                // frame, and only the window thread can validate or draw it.
                var ticker = new GuideTimer(layer, speed > 0);
                Action schedule = delegate {
                    double interval = 1000.0 / 120;
                    double now = clock.Elapsed.TotalMilliseconds;
                    double due = NavigationPointer.NextFrame(lastFrame, interval);
                    double idle = monitorInput ? 16 : follow != null ? 32 : 80;
                    if (speed > 0 && expires - now > 220)
                        idle = Math.Min(idle, expires - now - 220);
                    ticker.Arm(animating ? Math.Max(1, due - now) : Math.Max(1, Math.Min(idle, expires - now)), animating);
                };
                ticker.Frame = delegate {
                    if (layer.IsDisposed || layer.Disposing) return;
                    try {
                        update();
                        if (!layer.IsDisposed && !layer.Disposing) schedule();
                    } catch (Exception) { layer.Close(); }
                };
                schedule();
            }
        }
        catch
        {
            layer.Dispose();
            throw;
        }
        return layer;
    }
}

// A navigator owns one click-through surface. UIA posts only geometry and
// built-in captions. No automation objects cross to the rendering thread.
internal sealed class NavigationPointer : IDisposable
{
    // A private one-shot timer keeps a short glide off the coarse Windows
    // sleep tick. Do not change system timer resolution or spin between paints.
    internal sealed class FrameTimer : Threads.WaitHandle
    {
        [DllImport("kernel32.dll", ExactSpelling = true)]
        static extern SafeWaitHandle CreateWaitableTimerExW(IntPtr attributes, IntPtr name, uint flags, uint access);
        [DllImport("kernel32.dll")]
        static extern bool SetWaitableTimer(SafeWaitHandle timer, ref long due, int period,
                                             IntPtr callback, IntPtr state, bool resume);
        readonly Threads.WaitHandle[] ordinary, precise;

        internal bool Available { get; private set; }

        internal FrameTimer(bool animate)
        {
            if (!animate) return;
            // HIGH_RESOLUTION, SYNCHRONIZE | TIMER_MODIFY_STATE. Older
            // Windows versions can reject this flag. Keep the normal wait.
            SafeWaitHandle = CreateWaitableTimerExW(IntPtr.Zero, IntPtr.Zero, 2, 0x100002);
            Available = !SafeWaitHandle.IsInvalid;
        }

        internal FrameTimer(Threads.WaitHandle cancel, Threads.WaitHandle wake, bool animate) : this(animate)
        {
            ordinary = wake == null ? new[] { cancel } : new[] { cancel, wake };
            if (Available) precise = wake == null ? new Threads.WaitHandle[] { cancel, this } :
                                                    new Threads.WaitHandle[] { cancel, wake, this };
        }

        internal bool Arm(double ms)
        {
            if (!Available || ms <= 0) return false;
            long due = -(long)Math.Ceiling(ms * 10000);
            return SetWaitableTimer(SafeWaitHandle, ref due, 0, IntPtr.Zero, IntPtr.Zero, false);
        }

        internal int Wait(double ms, bool active)
        {
            if (active && Arm(ms)) return WaitAny(precise);
            return WaitAny(ordinary, (int)Math.Ceiling(ms));
        }
    }

    readonly object gate = new object();
    readonly Threads.WaitHandle cancel;
    readonly Threads.AutoResetEvent wake = new Threads.AutoResetEvent(false);
    internal Action<IntPtr, PointF, bool> Painted;
    internal bool Running { get { return worker != null && worker.IsAlive; } }
    readonly double speed = Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION"));
    Threads.Thread worker;
    volatile bool closed;
    Move pending, origin;

    internal sealed class Move
    {
        internal Ink Mark;
        internal Rectangle Screen, Bounds;
        internal float Scale;
        internal bool TemporaryCaption;
        PointF? penDown;
        float? strokeAngle;
        internal PointF End { get { return penDown ?? Mark.Path[0]; } }

        internal static Move ForGuide(Ink ink, Rectangle area, Rectangle bounds, float scale,
                                      float facing, double shine)
        {
            var move = new Move { Mark = ink, Screen = area, Bounds = bounds, Scale = scale,
                                  initialFacing = facing, initialShine = shine };
            if (ink.Follow) {
                move.penDown = ink.PenDown(bounds, scale);
                move.strokeAngle = ink.StrokeAngle(area, scale);
            }
            return move;
        }

        internal const int MaxTravelMs = 276;

        internal double Duration(PointF start, double speed, double redirectedAfterMs = Double.PositiveInfinity)
        {
            double dx = End.X - start.X, dy = End.Y - start.Y;
            double distance = Math.Sqrt(dx * dx + dy * dy) / Scale;
            if (distance < 4 || !Screen.Contains(Point.Round(start))) return 0;
            // Allow longer flights enough frames to be legible. This clock
            // belongs only to the overlay, never to the automation thread.
            double normal = speed * Math.Min(MaxTravelMs, 92 + 6.25 * Math.Sqrt(distance));
            // A submenu may open within a single refresh. Short hops can catch
            // up in 80 ms, but a cross-screen redirect needs more frames.
            if (speed > 1 || redirectedAfterMs >= normal) return normal;
            // Invoking a browser submenu item can dismiss the popup and
            // finish the navigator within two display refreshes. Give this
            // last turn a short deadline, without rushing ordinary updates.
            if (Mark.ClosesMenu) return Math.Min(normal, 24 * speed);
            double minimum = Math.Min(224, 80 + .16 * Math.Max(0, distance - 90)) * speed;
            return Math.Min(normal, Math.Max(minimum, redirectedAfterMs));
        }

        PointF tangent;
        double forwardWeight;
        float initialTilt;
        float? initialFacing;
        double initialShine, initialActivity, initialPhase;

        // The resting dart faces into the monitor. Turn through the short arc
        // instead of mirroring the whole bitmap when the tip crosses the rim.
        internal float RestAngle(PointF tip)
        {
            return Ink.RestAngle(tip, Screen, Scale);
        }

        internal float Facing(PointF start, double fraction)
        {
            return Ink.Turn(initialFacing ?? RestAngle(start), strokeAngle ?? RestAngle(End), fraction);
        }

        internal double Shine(double fraction)
        {
            return initialShine + (1 - initialShine) * Ink.Ease(fraction / .36)
                   - (penDown.HasValue ? 0 : Ink.Ease((fraction - .46) / .54));
        }

        internal double Activity(double fraction)
        {
            return initialActivity * (1 - Ink.Ease(fraction / .36));
        }

        float initialPress;
        internal float Press(double fraction, double pulse)
        {
            if (fraction < 1) return initialPress * (float)(1 - Ink.Ease(fraction / .42));
            if (pulse <= 0 || pulse >= 1) return 0;
            return (float)(Ink.Ease(pulse / .32) - Ink.Ease((pulse - .32) / .68));
        }

        float initialLift = 1;

        internal float Lift(double fraction)
        {
            if (fraction >= 1) return 1;
            float lifted = initialLift + (1.025f - initialLift) * (float)Ink.Ease(fraction / .42);
            return lifted - .025f * (float)Ink.Ease((fraction - .42) / .58);
        }

        internal bool Refresh(Move next)
        {
            if (Screen != next.Screen || Scale != next.Scale || End != next.End ||
                TemporaryCaption != next.TemporaryCaption) return false;
            Mark = next.Mark;
            Bounds = next.Bounds;
            return true;
        }

        internal void ContinueFrom(Move prior, PointF priorStart, double fraction, double pulse = 1, double busy = -1)
        {
            initialPress = prior.Press(fraction, pulse);
            initialLift = prior.Lift(fraction);
            initialFacing = prior.Facing(priorStart, fraction);
            initialTilt = prior.Tilt(priorStart, fraction);
            // Start from the last painted highlights, including a wait
            // pulse partway through its cycle or an interrupted departure.
            double wave = Ink.WaitWave(busy);
            initialShine = busy < 0 ? prior.Shine(fraction) : 0;
            initialActivity = busy < 0 ? prior.Activity(fraction) : Ink.WaitActivity * wave;
            initialPhase = busy < 0 ? prior.initialPhase : busy;
        }

        // Sample the old curve at the displayed tip, independent of refresh
        // rate. A delayed frame during braking must not revive an earlier,
        // much faster part of the glide. This runs only when changing targets.
        internal void RedirectFrom(Move prior, PointF origin, double fraction, double priorMs, double duration)
        {
            if (priorMs <= 0 || duration <= 0 || fraction <= 0 || fraction >= 1) return;
            double step = Math.Min(.5 / priorMs, Math.Min(fraction, 1 - fraction));
            var before = prior.Position(origin, fraction - step);
            var after = prior.Position(origin, fraction + step);
            double ratio = duration / (2 * step * priorMs);
            Redirect(prior.Position(origin, fraction), (after.X - before.X) * ratio,
                     (after.Y - before.Y) * ratio);
        }

        // Carry forward velocity through a moving target. Bound sideways and
        // reverse momentum separately so a fast turn cannot overshoot a row.
        internal void Redirect(PointF start, double vx, double vy)
        {
            double dx = End.X - start.X, dy = End.Y - start.Y;
            double distance2 = dx*dx + dy*dy;
            if (distance2 < 1) return;
            double forward = Math.Max(0, (vx*dx + vy*dy) / distance2);
            vx -= forward * dx;
            vy -= forward * dy;
            forwardWeight = Math.Min(forward / 2, 1);
            double limit = Math.Min(150 * Scale, 1.5 * Math.Sqrt(distance2));
            double factor = Math.Min(1, limit / Math.Max(.001, Math.Sqrt(vx*vx + vy*vy)));
            tangent = new PointF((float)(vx*factor), (float)(vy*factor));
        }

        // Lean gently into lateral travel, pivoting around the actual tip.
        // Don't add a second rotation during a turn at a screen edge or a
        // very short browser command. Blend from the last displayed angle.
        internal float Tilt(PointF start, double fraction)
        {
            if (fraction >= 1) return 0;
            double lean = 0;
            if (!Mark.ClosesMenu && Facing(start, 0) == RestAngle(End)) {
                double side = ((End.X - start.X) - (End.Y - start.Y)) / (180 * Scale);
                lean = 2.75 * Math.Max(-1, Math.Min(1, side));
            }
            return (float)((initialTilt + (lean - initialTilt) * Ink.Ease(fraction / .42)) *
                           (1 - Ink.Ease((fraction - .42) / .58)));
        }

        internal PointF Position(PointF start, double fraction)
        {
            if (fraction >= 1) return End;
            // A redirect can arrive at cruising speed. Blend in a braking
            // trajectory with initial slope 2, preserving forward velocity
            // without first slowing down and then starting over.
            double t = Ink.Glide(fraction);
            double coast = fraction * (2 - fraction*fraction * (2 - fraction));
            double along = t + forwardWeight * (coast - t);
            double dx = End.X - start.X, dy = End.Y - start.Y;
            double bend = 4 * t * (1 - t) * Math.Min(.018, 6 * Scale / Math.Max(1, Math.Sqrt(dx * dx + dy * dy)));
            // Carry sideways motion around the turn with zero starting
            // acceleration. The arc and the tangent both vanish at the tip.
            // Preserve the first few frames of crosswise travel, then blend
            // it out before braking. Peak lateral carry stays below 16 DIPs.
            double u = Math.Min(1, fraction / .65);
            double rest = 1 - u;
            double carry = fraction * (1 + 4*u) * rest*rest*rest*rest;
            return new PointF((float)Math.Max(Screen.Left, Math.Min(Screen.Right - 1, start.X + dx*along + dy*bend + tangent.X*carry)),
                              (float)Math.Max(Screen.Top, Math.Min(Screen.Bottom - 1, start.Y + dy*along - dx*bend + tangent.Y*carry)));
        }

        double Proximity(PointF tip)
        {
            double dx = Math.Abs(End.X - tip.X) / Scale, dy = Math.Abs(End.Y - tip.Y) / Scale;
            return Math.Min((256 - dx) / 128, (192 - dy) / 96);
        }

        // Anchor the label at the destination during approach. Limit the
        // extra drawing area even for a glide across an entire monitor.
        internal double Reveal(PointF tip, double fraction)
        {
            if (fraction >= 1) return 1;
            if (fraction <= 0 || Bounds.Height > 360 * Scale) return 0;
            // Start on the first moving tick for nearby menu items. Allow more
            // horizontal travel because the label frame is already wide.
            return Ink.Ease(Math.Min(fraction / .35, Proximity(tip)));
        }

        // On long jumps the tip can cross the entire reveal zone in a
        // single frame. Let the caption finish fading during the existing
        // landing pulse. Do not hold up a short-lived menu command.
        double enteredAt = -1;
        internal double ApproachOpacity(PointF start, PointF tip, double elapsed, double speed)
        {
            if (speed <= 0 || Mark.ClosesMenu || Bounds.Height > 360 * Scale ||
                Proximity(start) > 0) return 1;
            if (enteredAt < 0) {
                if (Proximity(tip) <= 0) return 0;
                enteredAt = elapsed;
            }
            return Ink.Ease((elapsed - enteredAt) / (68 * speed));
        }

        internal Rectangle Frame(PointF tip, double fraction, bool caption)
        {
            if (caption && fraction >= 1) return Bounds;
            int r = (int)Math.Ceiling(47 * Scale);
            var cursor = Rectangle.Intersect(Screen, new Rectangle((int)tip.X-r, (int)tip.Y-r, 2*r, 2*r));
            return caption && Reveal(tip, fraction) > 0 ? Rectangle.Union(cursor, Bounds) : cursor;
        }

        // A single focus pulse marks the target, independent of action success.
        internal double PulseDuration(double speed)
        {
            return Bounds.Height > 360 * Scale ? 0 : 260 * speed;
        }

        // No sleeps on the navigation thread. End temporary captions at the
        // same deadline even if rendering stalls or another target arrives.
        internal double CaptionOpacity(double elapsed, double speed, bool cold)
        {
            if (TemporaryCaption && elapsed >= 600) return 0;
            if (speed <= 0 || Bounds.Height > 360 * Scale) return 1;
            double enter = cold ? Ink.Ease(elapsed / (95 * speed)) : 1;
            double exit = TemporaryCaption ? Ink.Ease((600 - elapsed) / (120 * speed)) : 1;
            return Math.Min(enter, exit);
        }

        internal int CaptionDelay(double elapsed, double speed)
        {
            if (!TemporaryCaption) return 200;
            double remaining = 600 - elapsed;
            if (remaining <= 0) return 0;
            double fade = speed <= 0 || Bounds.Height > 360 * Scale ? 0 : 120 * speed;
            return (int)Math.Ceiling(remaining > fade ? Math.Min(200, remaining - fade) : Math.Min(16, remaining));
        }

        // Only a sustained wait at a live target merits activity. Relayed captions
        // expire between applications and must never imply the old app is still busy.
        internal double WaitPhase(double settledMs, double speed)
        {
            if (TemporaryCaption || speed <= 0 || settledMs < 400 || Bounds.Height > 360 * Scale) return -1;
            return ((settledMs - 400) / (1000 * Math.Max(1, speed))) % 1;
        }

        internal void Draw(Graphics g, PointF start, PointF tip, double fraction, bool caption = true,
                           double pulse = 1, double busy = -1, double opacity = 1)
        {
            // Press into the target and release without moving the hotspot,
            // changing caption metrics or claiming that an action succeeded.
            if (caption && fraction >= 1) {
                Mark.Paint(g, Bounds, Scale, 1, busy: busy, press: Press(fraction, pulse),
                           captionOpacity: opacity);
                return;
            }
            g.SmoothingMode = SmoothingMode.AntiAlias;
            if (caption && Reveal(tip, fraction) > 0) {
                g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                Ink.Pill(g, Mark.Caption, End, Bounds, Mark.Color, Scale, Mark.Target, Math.Min(Reveal(tip, fraction), opacity), side: Mark.CaptionSide);
            }
            float angle = Facing(start, fraction) + Tilt(start, fraction);
            Ink.Pointer(g, tip, Scale, angle, shine: Shine(fraction), press: Press(fraction, pulse), lift: Lift(fraction),
                        activity: Activity(fraction), phase: initialPhase);
        }
    }

    readonly bool relay;
    internal NavigationPointer(Threads.WaitHandle signal, string key = null)
    {
        cancel = signal;
        relay = key != null && Environment.GetEnvironmentVariable("OCU_POINTER_STREAM") == key;
    }

    // The stream is an inherited write-only pipe to the passive renderer.
    // It has no response channel and accepts no input or automation commands.
    static void Send(Ink ink, float scale)
    {
        var r = ink.Target;
        var label = Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(ink.Caption));
        if (label.Length > 384) return;
        try {
            Console.Error.WriteLine(String.Format(System.Globalization.CultureInfo.InvariantCulture,
                "point {0} {1} {2} {3} {4} {5}", r.Left, r.Top, r.Width, r.Height, (int)Math.Round(scale*96), label));
        } catch (System.IO.IOException) { }
    }

    internal bool Receive(string line)
    {
        if (line.Length > 480 || cancel.WaitOne(0)) return false;
        var args = line.Split(' ');
        if (args.Length != 7 || args[0] != "point" || args[6].Length > 384) return false;
        int[] values = new int[5];
        for (int i = 0; i < values.Length; ++i)
            if (!Int32.TryParse(args[i+1], System.Globalization.NumberStyles.AllowLeadingSign,
                System.Globalization.CultureInfo.InvariantCulture, out values[i])) return false;
        var box = new Rectangle(values[0], values[1], values[2], values[3]);
        if (box.X < -100000 || box.X > 100000 || box.Y < -100000 || box.Y > 100000 ||
            box.Width <= 0 || box.Width >= 4096 || box.Height <= 0 || box.Height >= 1024 ||
            values[4] < 96 || values[4] > 192) return false;
        string label;
        try { label = new System.Text.UTF8Encoding(false, true).GetString(Convert.FromBase64String(args[6])); }
        catch (FormatException) { return false; }
        catch (System.Text.DecoderFallbackException) { return false; }
        if (label.Length == 0 || label.Length > 128) return false;
        foreach (char c in label) if (Char.IsControl(c)) return false;
        var screen = Screen.FromRectangle(box).Bounds;
        var ink = Ink.ForControl("point", box, screen, label);
        if (!screen.Contains(ink.Path[0])) return false;
        Post(ink, screen, values[4] / 96f, true);
        return true;
    }

    // Create the hidden WinForms surface while the caller locates its first
    // target. A relayed action already has a separate renderer.
    internal void Prepare()
    {
        if (relay) return;
        lock (gate) {
            if (closed || worker != null || cancel.WaitOne(0)) return;
            worker = new Threads.Thread(Run) { IsBackground = true };
            worker.SetApartmentState(Threads.ApartmentState.STA);
            worker.Start();
        }
    }

    internal void Post(Ink ink, Rectangle screen, float scale, bool temporaryCaption = false)
    {
        if (relay) {
            if (!cancel.WaitOne(0)) Send(ink, scale);
            return;
        }
        var next = new Move { Mark = ink, Screen = screen, Scale = scale, TemporaryCaption = temporaryCaption,
                              Bounds = InkLayer.DrawingBounds(ink, screen, scale) };
        Prepare();
        lock (gate) {
            if (closed || cancel.WaitOne(0)) return;
            // Coalesce bursts, but retain the starting geometry for a cold
            // glide. Never queue old labels or replay an obsolete waypoint.
            // A queued update already owns the next frame. Repeated wakeups
            // must not turn a stream of UIA updates into a busy loop.
            if (pending == null) wake.Set();
            else if (origin == null) origin = pending;
            pending = next;
        }
    }

    // Schedule against the movement clock. A late timer tick should neither
    // shift every later frame nor trigger a burst of back-to-back paints.
    internal static double NextFrame(double last, double interval)
    {
        // Keep the upcoming tick if at least a quarter-frame remains.
        // Rounding to nearest used to turn a 5 ms stall into a missed tick.
        return (Math.Floor(last / interval + .25) + 1) * interval;
    }

    void Run()
    {
        InkLayer layer = null, meter = null;
        Ink.BatchProgress shown = null;
        try {
            if (cancel.WaitOne(0)) return;
            layer = new InkLayer(new Rectangle(0, 0, 1, 1));
            if (layer.Handle == IntPtr.Zero) return;
            bool first = true;
            Move move = null;
            PointF tip = PointF.Empty, start = PointF.Empty;
            double duration = 0, lastMs = 0, fraction = 1, leadMs = 0;
            var clock = new Stopwatch();
            bool moving = false, caption = true, firstLabel = false, pulsing = false, cold = false;
            double pulseMs = 0, pulse = 1, busy = -1;
            using (var surface = new InkLayer.CursorSurface())
            using (var timer = new FrameTimer(cancel, wake, speed > 0))
            while (true) {
                // Include composition time in each frame budget. Keep Stop
                // live during the wait, even if the next target is queued.
                double interval = moving ? 1000.0 / 120 : pulsing ? 1000.0 / 60 : busy >= 0 ? 30 : 0;
                double elapsed = clock.Elapsed.TotalMilliseconds;
                double due = interval > 0 ? NextFrame(lastMs, interval) : 0;
                double delay = firstLabel ? 0 : interval > 0 ?
                    Math.Max(0, due - elapsed) :
                    move != null && caption ? move.CaptionDelay(elapsed, speed) : 200;
                int signal = timer.Wait(delay, moving || pulsing);
                if (signal == 0 || closed) return;
                // During a glide, consume the newest target at the next frame
                // boundary. Cold starts and Instant mode still paint at once.
                if (moving && signal == 1 && clock.Elapsed.TotalMilliseconds < due) continue;
                Application.DoEvents();
                bool repaint = pulsing;
                lock (gate) {
                    if (closed || cancel.WaitOne(0)) return;
                    // Keep the motion clock through label updates, including
                    // a wait pulse. Renew an expired temporary caption normally.
                    if (pending != null && move != null && (moving || pulsing || !move.TemporaryCaption)
                            && move.Refresh(pending)) {
                        pending = origin = null;
                    } else if (pending != null) {
                        bool burst = origin != null && origin.Screen == pending.Screen;
                        if (move == null && burst) {
                            move = origin;
                            tip = origin.End;
                        }
                        origin = null;
                        if ((moving || pulsing || busy >= 0) && move.Screen == pending.Screen)
                            pending.ContinueFrom(move, start, fraction, pulse, busy);
                        var priorStart = start;
                        double priorDuration = duration;
                        start = tip;
                        double age = clock.Elapsed.TotalMilliseconds;
                        double gap = age - lastMs;
                        duration = move == null || move.Screen != pending.Screen ? 0 :
                            pending.Duration(start, speed, moving ? age :
                                burst && pending.Mark.ClosesMenu ? 0 : Double.PositiveInfinity);
                        // The visible starting point belongs to the last paint,
                        // not to the instant we receive this new destination.
                        // Spend that frame's travel time even on consecutive
                        // turns. Never extrapolate through a long display stall.
                        leadMs = 0;
                        if (moving && duration > 0 && gap < 50) {
                            leadMs = Math.Min(16, gap);
                            pending.RedirectFrom(move, priorStart, fraction, priorDuration, duration);
                        }
                        repaint = false;
                        cold = move == null || move.Screen != pending.Screen;
                        pulseMs = cold || duration > 0
                            ? pending.PulseDuration(speed) : 0;
                        move = pending;
                        pending = null;
                        lastMs = -leadMs;
                        caption = true;
                        clock.Restart();
                    } else if (!moving && !firstLabel && !pulsing) {
                        if (move == null || !caption) continue;
                        if (move.TemporaryCaption) {
                            if (clock.ElapsedMilliseconds >= 600) caption = false;
                            else if (move.CaptionOpacity(clock.Elapsed.TotalMilliseconds, speed, cold) >= 1) continue;
                        } else if (move.Mark.Batch != null ||
                                   move.WaitPhase(clock.Elapsed.TotalMilliseconds + leadMs - duration, speed) < 0) {
                            continue;
                        }
                        repaint = true;
                    }
                }
                double now = first ? 0 : clock.Elapsed.TotalMilliseconds;
                // On short turns count the previous frame's travel only once.
                double paintTime = now + (duration <= 32 ? Math.Max(leadMs, 6) : leadMs);
                double t = paintTime >= duration ? 1 : paintTime / duration;
                lastMs = now;
                fraction = t;
                moving = t < 1;
                tip = move.Position(start, t);
                // Paint the cold pointer before loading text rendering. If a new target
                // is pending, skip the obsolete label. Otherwise draw the text
                // immediately after showing the first frame, without a timer tick.
                firstLabel = first && !moving && speed > 0;
                if (cancel.WaitOne(0)) return;
                var batch = move.Mark.Batch;
                if (!firstLabel && batch != shown) {
                    var box = batch == null ? Rectangle.Empty : batch.Place(move.Screen, move.Scale);
                    if (box.IsEmpty) {
                        if (meter != null) meter.Dispose();
                        meter = null;
                    } else {
                        bool opening = meter == null;
                        if (opening) meter = new InkLayer(box);
                        meter.RenderAt(box, g => batch.Paint(g, box, move.Scale));
                        if (cancel.WaitOne(0) || closed) return;
                        if (opening) meter.ShowPassive();
                    }
                    shown = batch;
                }
                bool inline = batch == null && caption && !firstLabel;
                var frame = move.Frame(tip, t, inline);
                double settledMs = now + leadMs - duration;
                pulse = moving || pulseMs <= 0 ? 1 : settledMs / pulseMs;
                pulsing = !firstLabel && pulse < 1;
                busy = moving || !inline ? -1 : move.WaitPhase(settledMs, speed);
                double opacity = move.CaptionOpacity(now, speed, cold);
                if (inline && duration > 0 && (moving || pulsing))
                    opacity = Math.Min(opacity, move.ApproachOpacity(start, tip, now, speed));
                surface.Render(layer, frame, g => move.Draw(g, start, tip, t, inline, pulse, busy, opacity));
                if (first) {
                    // Never block a UIA post on a Windows display call.
                    if (closed || cancel.WaitOne(0)) return;
                    layer.ShowPassive();
                    first = false;
                }
                if (Painted != null && caption && !firstLabel && !repaint) Painted(layer.Handle, tip, !moving);
            }
        } catch (Exception) {
            // A lost display or cancelled request must never retry a UI action.
        } finally {
            if (meter != null) meter.Dispose();
            if (layer != null) layer.Dispose();
        }
    }

    public void Dispose()
    {
        lock (gate) {
            if (closed) return;
            closed = true;
            origin = pending = null;
            wake.Set();
        }
        if (worker == null || worker.Join(80)) wake.Dispose();
    }
}
