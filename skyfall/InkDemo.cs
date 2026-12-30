// Lab-only synthetic animation. All strokes go through the live vector renderer.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Windows.Media.Imaging;
using Media = System.Windows.Media;

internal static class InkDemo
{
    static readonly Rectangle Bounds = new Rectangle(0, 0, 1024, 466);

    internal static void AddFrame(Stream file, Bitmap frame, ushort delay, int left = 0, int top = 0, bool menu = false)
    {
        var bits = frame.LockBits(new Rectangle(Point.Empty, frame.Size), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        try
        {
            var src = BitmapSource.Create(frame.Width, frame.Height, 96, 96, Media.PixelFormats.Bgra32,
                null, bits.Scan0, bits.Stride * frame.Height, bits.Stride);
            var palette = new BitmapPalette(src, menu ? 252 : 256);
            if (menu) {
                // Give every patch the same exact background colors. Otherwise
                // local palette dithering leaves rectangles behind the dart.
                var colors = new System.Collections.Generic.List<Media.Color>(palette.Colors);
                colors.InsertRange(0, new[] { Media.Color.FromRgb(16, 21, 29), Media.Color.FromRgb(37, 44, 56),
                                              Media.Color.FromRgb(49, 80, 90), Media.Color.FromRgb(17, 30, 46) });
                palette = new BitmapPalette(colors);
            }
            BitmapSource indexed = new FormatConvertedBitmap(src, Media.PixelFormats.Indexed8, palette, 0);
            if (menu) {
                // WPF diffuses quantization error into adjacent flat areas even
                // when their exact colors are available in the palette.
                var pixels = new byte[frame.Width * frame.Height];
                indexed.CopyPixels(pixels, frame.Width, 0);
                var row = new int[frame.Width];
                for (int y = 0; y < frame.Height; y++) {
                    System.Runtime.InteropServices.Marshal.Copy(bits.Scan0 + y * bits.Stride, row, 0, row.Length);
                    for (int x = 0; x < row.Length; x++) {
                        int i = y * frame.Width + x;
                        switch (row[x] & 0xffffff) {
                            case 0x10151d: pixels[i] = 0; break;
                            case 0x252c38: pixels[i] = 1; break;
                            case 0x31505a: pixels[i] = 2; break;
                            case 0x111e2e: pixels[i] = 3; break;
                        }
                    }
                }
                indexed = BitmapSource.Create(frame.Width, frame.Height, 96, 96, Media.PixelFormats.Indexed8,
                                              palette, pixels, frame.Width);
            }
            var single = new GifBitmapEncoder();
            single.Frames.Add(BitmapFrame.Create(indexed));
            using (var encoded = new MemoryStream())
            {
                single.Save(encoded);
                byte[] frameData = encoded.ToArray();
                // The framework writes local palettes but silently drops frame delay metadata.
                if ((frameData[10] & 128) != 0 || frameData[13] != 44 || (frameData[22] & 128) == 0 ||
                    frameData[frameData.Length - 1] != 59) throw new InvalidDataException();
                if (file.Position == 0)
                {
                    file.Write(frameData, 0, 13);
                    var loop = new byte[] { 33, 255, 11, 78, 69, 84, 83, 67, 65, 80, 69, 50, 46, 48, 3, 1, 0, 0, 0 };
                    file.Write(loop, 0, loop.Length);
                }
                var control = new byte[] { 33, 249, 4, 4, (byte)delay, (byte)(delay >> 8), 0, 0 };
                // Offset the local image descriptor within the first frame's canvas.
                frameData[14] = (byte)left;
                frameData[15] = (byte)(left >> 8);
                frameData[16] = (byte)top;
                frameData[17] = (byte)(top >> 8);
                file.Write(control, 0, control.Length);
                file.Write(frameData, 13, frameData.Length - 14);
            }
        }
        finally { frame.UnlockBits(bits); }
    }

#if !CHROME_MOTION_LAB
    // A close-up of the actual navigation surface on a synthetic drawing
    // toolbar. Return to the starting tool so the GIF loops without a cut.
    static void CursorDetail()
    {
        const float scale = 2;
        const double speed = 1.5;
        var area = new Rectangle(0, 0, 480, 186);
        var tools = new[] { new Point(145, 92), new Point(249, 92), new Point(353, 92) };
        PointF from = tools[0];
        using (var file = File.Open("cursor-detail.gif", FileMode.CreateNew))
        using (var surface = new InkLayer.CursorSurface())
        using (var bar = new Pen(Color.FromArgb(37, 44, 56), 74))
        using (var line = new Pen(Color.White, 2.5f))
        {
            bar.StartCap = bar.EndCap = line.StartCap = line.EndCap = System.Drawing.Drawing2D.LineCap.Round;
            line.LineJoin = System.Drawing.Drawing2D.LineJoin.Round;
            foreach (int tool in new[] { 1, 2, 0 }) {
                var move = new NavigationPointer.Move { Scale = scale, Screen = area,
                    Mark = new Ink("point", Color.White, "", tools[tool]) };
                double duration = move.Duration(from, speed), pulseMs = move.PulseDuration(speed);
                int count = (int)Math.Ceiling((duration + pulseMs) / 20);
                for (int n = 0; n <= count; ++n) {
                    double t = Math.Min(1, n * 20 / duration);
                    var tip = move.Position(from, t);
                    var frame = surface.Draw(area, g => {
                        g.Clear(Color.FromArgb(16, 21, 29));
                        g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                        g.DrawLine(bar, 126, 83, 354, 83);
                        foreach (var center in tools) {
                            int alpha = (int)(255 * Ink.Ease(1 - Math.Abs(center.X - tip.X) / 45));
                            using (var active = new SolidBrush(Color.FromArgb(alpha, 49, 80, 90)))
                                g.FillEllipse(active, center.X - 38, 54, 58, 58);
                        }
                        g.DrawEllipse(line, 122, 69, 28, 28);
                        g.DrawLine(line, 229, 94, 251, 72);
                        g.DrawLines(line, new[] { new Point(234, 72), new Point(251, 72), new Point(251, 89) });
                        g.DrawLine(line, 332, 71, 356, 71);
                        g.DrawLine(line, 344, 71, 344, 95);
                        g.DrawLine(line, 339, 95, 349, 95);
                        move.Draw(g, from, tip, t, false, (n * 20 - duration) / pulseMs);
                    });
                    if (tool == 1 && n == count) frame.Save("detail.png", ImageFormat.Png);
                    AddFrame(file, frame, (ushort)(n == count ? 45 : 2), menu: true);
                }
                from = move.End;
            }
            file.WriteByte(59);
        }
    }

    // The menu frames are opaque. Store just the changed rectangle, including
    // the old pointer footprint, so the README need not reload a whole canvas
    // for every tick of the landing pulse.
    static void MenuFrame(Stream file, Bitmap frame, ushort delay, int[] previous)
    {
        var bits = frame.LockBits(Bounds, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        int left = Bounds.Width, top = Bounds.Height, right = 0, bottom = 0;
        try {
            var row = new int[Bounds.Width];
            for (int y = 0; y < Bounds.Height; y++) {
                System.Runtime.InteropServices.Marshal.Copy(bits.Scan0 + y * bits.Stride, row, 0, row.Length);
                for (int x = 0; x < row.Length; x++) {
                    int index = y * row.Length + x;
                    if (previous[index] == row[x]) continue;
                    previous[index] = row[x];
                    left = Math.Min(left, x); right = Math.Max(right, x + 1);
                    top = Math.Min(top, y); bottom = y + 1;
                }
            }
        } finally { frame.UnlockBits(bits); }
        if (file.Position == 0) { AddFrame(file, frame, delay, menu: true); return; }
        var box = right == 0 ? new Rectangle(0, 0, 1, 1) : Rectangle.FromLTRB(left, top, right, bottom);
        using (var patch = frame.Clone(box, PixelFormat.Format32bppArgb))
            AddFrame(file, patch, delay, box.X, box.Y, menu: true);
    }

    static void MenuMotion(bool redirect, bool realtime = false)
    {
        var canvas = new int[Bounds.Width * Bounds.Height];
        var targets = new[] { new Rectangle(968, 70, 46, 32), new Rectangle(704, 244, 300, 42),
                              new Rectangle(398, 289, 290, 42) };
        var labels = new[] { "Browser menu", "More tools", "Task manager" };
        using (var file = File.Open(realtime ? "cursor-live.gif" : redirect ? "menu-redirect.gif" : "menu-motion.gif", FileMode.CreateNew))
        using (var frame = new Bitmap(Bounds.Width, Bounds.Height))
        using (var title = new Font("Segoe UI", 24, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var body = new Font("Segoe UI", 18, GraphicsUnit.Pixel))
        using (var card = new SolidBrush(Color.FromArgb(37, 44, 56)))
        using (var active = new SolidBrush(Color.FromArgb(49, 80, 90)))
        using (var mint = new SolidBrush(Color.FromArgb(114, 226, 207)))
        using (var muted = new SolidBrush(Color.FromArgb(177, 192, 211)))
        {
            PointF start = PointF.Empty;
            NavigationPointer.Move prior = null;
            PointF priorStart = start;
            double priorFraction = 0, busy = -1;
            for (int i = 0; i < targets.Length; ++i)
            {
                // The redirect sample demonstrates an ordinary moving target.
                // The paced menu pauses between commands and shows a shortcut.
                var ink = Ink.ForControl("point", targets[i], Bounds, labels[i], closesMenu: i == 2 && !redirect);
                var move = new NavigationPointer.Move { Screen = Bounds, Mark = ink, Scale = 1.35f,
                    Bounds = InkLayer.DrawingBounds(ink, Bounds, 1.35f) };
                double redirectedAt = redirect && i == 2 ? priorFraction * prior.Duration(priorStart, 1) : Double.PositiveInfinity;
                double duration = i == 0 ? 0 : move.Duration(start, 1, redirectedAt);
                int frames = (int)Math.Ceiling(duration / 10);
                if (redirect && i == 2) {
                    move.ContinueFrom(prior, priorStart, priorFraction);
                    move.RedirectFrom(prior, priorStart, priorFraction, prior.Duration(priorStart, 1), duration);
                }
                if (busy >= 0) move.ContinueFrom(prior, priorStart, priorFraction, busy: busy);
                bool turn = redirect && i == 1;
                int pulseFrames = (int)Math.Ceiling(move.PulseDuration(1) / 10);
                // Leave the first target at peak brightness to show the
                // wait-to-glide transition, then demonstrate a short caption.
                bool wait = realtime && i == 0;
                move.TemporaryCaption = realtime && i == 1;
                int end = wait ? 90 : turn ? frames / 2 : move.TemporaryCaption ? 60 : frames + pulseFrames;
                PointF tip = start;
                for (int n = 0; n <= end; ++n)
                {
                    double t = frames == 0 ? 1 : Math.Min(1, (double)n / frames);
                    tip = move.Position(start, t);
                    using (var g = Graphics.FromImage(frame))
                    {
                        g.Clear(Color.FromArgb(16, 21, 29));
                        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                        g.DrawString("Open Computer Use", title, Brushes.White, 50, 50);
                        if (realtime) g.DrawString("Menu navigation   /   normal speed", body, mint, 51, 93);
                        else g.DrawString((redirect ? "Mid-flight turn" : "Menu motion") + "   /   4\u00d7 slower", body, mint, 51, 93);
                        g.FillRectangle(card, 692, 60, 332, 54);
                        g.FillRectangle(active, targets[0]);
                        for (int k = 0; k < 3; k++) g.FillEllipse(Brushes.White, 989, 76 + 8*k, 4, 4);
                        if (i > 0) {
                            g.FillRectangle(card, 692, 126, 324, 172);
                            g.FillRectangle(active, targets[1]);
                            g.DrawString("Downloads", body, muted, 720, 146);
                            g.DrawString("Extensions", body, muted, 720, 198);
                            g.DrawString(labels[1], body, Brushes.White, 720, 252);
                            g.DrawString("\u2039", body, mint, 972, 252);
                        }
                        if (i > 1) {
                            g.FillRectangle(card, 386, 224, 314, 119);
                            g.FillRectangle(active, targets[2]);
                            g.DrawString("Reading mode", body, muted, 414, 244);
                            g.DrawString(labels[2], body, Brushes.White, 414, 297);
                            if (!redirect) g.DrawString("Shift+Esc", body, muted, 601, 297);
                        }
                        busy = wait ? move.WaitPhase(n * 10, 1) : -1;
                        double opacity = move.CaptionOpacity(n * 10, 1, i == 0);
                        if (frames > 0) opacity = Math.Min(opacity, move.ApproachOpacity(start, tip, n * 10, 1));
                        move.Draw(g, start, tip, t, true, pulseFrames == 0 ? 1 : (double)(n - frames) / pulseFrames,
                                  busy: busy, opacity: opacity);
                    }
                    if (!redirect && !realtime && n == frames / 2) frame.Save("glide-" + i + ".png", ImageFormat.Png);
                    if (!redirect && !realtime && n == end) frame.Save("menu-" + i + ".png", ImageFormat.Png);
                    if (!realtime || n % 2 == 0 || n == end)
                        MenuFrame(file, frame, (ushort)(!turn && !wait && n == end ? (move.TemporaryCaption ? 18 : 110) :
                            realtime ? 2 : 4), canvas);
                }
                prior = move;
                priorStart = start;
                priorFraction = frames == 0 ? 1 : Math.Min(1, (double)end / frames);
                start = tip;
            }
            file.WriteByte(59);
        }
    }

    // One continuous pass through the same timeline as the Windows overlay.
    // Only this synthetic audio panel is composited behind the transparent ink.
    static void GuideTravel()
    {
        var screen = new Rectangle(0, 0, 792, 336);
        var fields = new[] { new Rectangle(38, 135, 202, 48), new Rectangle(284, 135, 202, 48),
                             new Rectangle(530, 135, 202, 48) };
        string[] labels = { "Output", "Sample rate", "Buffer size" };
        string[] values = { "Speakers", "48,000 Hz", "256 samples" };
        var first = Ink.ForControl("point", fields[0], screen, labels[0]);
        var motion = new InkLayer.GuideMotion(first, screen, 1.55f, 1);
        using (var file = File.Open("guide-travel.gif", FileMode.CreateNew))
        using (var surface = new InkLayer.CursorSurface())
        using (var frame = new Bitmap(screen.Width, screen.Height))
        using (var panel = new Bitmap(screen.Width, screen.Height))
        using (var title = new Font("Segoe UI", 24, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var body = new Font("Segoe UI", 18, GraphicsUnit.Pixel))
        using (var muted = new SolidBrush(Color.FromArgb(174, 192, 211)))
        using (var card = new SolidBrush(Color.FromArgb(37, 44, 56)))
        using (var border = new Pen(Color.FromArgb(67, 80, 98)))
        using (var mark = new Pen(Color.FromArgb(118, 219, 193), 3))
        using (var chevron = new Pen(Color.White, 1.7f)) {
            using (var g = Graphics.FromImage(panel)) {
                g.Clear(Color.FromArgb(16, 21, 29));
                g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                mark.StartCap = mark.EndCap = System.Drawing.Drawing2D.LineCap.Round;
                int[] heights = { 4, 9, 14, 6, 10, 4 };
                for (int i = 0; i < heights.Length; ++i)
                    g.DrawLine(mark, 41+i*6, 48-heights[i], 41+i*6, 48+heights[i]);
                g.DrawString("Audio settings", title, Brushes.White, 84, 31);
                for (int i = 0; i < fields.Length; ++i) {
                    var box = fields[i];
                    g.DrawString(labels[i], body, muted, box.Left-3, 96);
                    using (var path = VoiceBadge.Round(box.X, box.Y, box.Width, box.Height, 9)) {
                        g.FillPath(card, path);
                        g.DrawPath(border, path);
                    }
                    g.DrawString(values[i], body, Brushes.White, box.Left+13, 146);
                    int x = box.Right-24;
                    g.DrawLines(chevron, new[] { new Point(x-6, 156), new Point(x, 162), new Point(x+6, 156) });
                }
            }
            int ms = 300;
            foreach (int index in new[] { 0, 2, 1, 0 }) {
                if (ms > 300) motion.Redirect(index == 0 ? first :
                    Ink.ForControl(index == 2 ? "ring" : "pen", fields[index], screen, labels[index]), ms);
                do {
                    var box = motion.Advance(ms);
                    var ink = surface.Draw(box, motion.Draw);
                    using (var g = Graphics.FromImage(frame)) {
                        g.DrawImageUnscaled(panel, 0, 0);
                        g.DrawImageUnscaled(ink, box.Location);
                    }
                    if (index != 0 && motion.Finished) frame.Save("travel-" + index + ".png", ImageFormat.Png);
                    int hold = motion.Finished ? (index == 0 ? 35 : 74) : 2;
                    AddFrame(file, frame, (ushort)hold, menu: true);
                    ms += 10 * hold;
                } while (!motion.Finished);
            }
            file.WriteByte(59);
        }
    }

    // A short loop at normal speed, with the control close enough to
    // the right edge to exercise the orientation of the full stroke.
    static void EdgeMotion()
    {
        var screen = new Rectangle(0, 0, 520, 208);
        var target = new Rectangle(351, 67, 150, 42);
        var ring = Ink.ForControl("ring", target, screen, "Buffer size");
        using (var file = File.Open("edge-motion.gif", FileMode.CreateNew))
        using (var frame = new Bitmap(screen.Width, screen.Height))
        using (var title = new Font("Segoe UI", 18, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var body = new Font("Segoe UI", 15, GraphicsUnit.Pixel))
        using (var muted = new SolidBrush(Color.FromArgb(170, 189, 209)))
        using (var field = new SolidBrush(Color.FromArgb(49, 60, 76)))
        using (var arrow = new Pen(Color.White, 1.5f))
        using (var box = VoiceBadge.Round(target.X, target.Y, target.Width, target.Height, 8)) {
            int steps = (int)(ring.MotionMs / 20);
            for (int n = -1; n <= steps; ++n) {
                using (var g = Graphics.FromImage(frame)) {
                    g.Clear(Color.FromArgb(19, 24, 34));
                    g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                    g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                    g.DrawString("Audio settings", title, Brushes.White, 23, 16);
                    g.DrawString("Buffer size", body, Brushes.White, 23, 68);
                    g.DrawString("Samples per block", body, muted, 23, 91);
                    g.FillPath(field, box);
                    g.DrawString("256 samples", body, Brushes.White, 362, 77);
                    g.DrawLines(arrow, new[] { new Point(473, 86), new Point(478, 91), new Point(483, 86) });
                    if (n >= 0) ring.Paint(g, screen, 1.4f, (double)n / steps);
                }
                if (n == steps) frame.Save("edge-rest.png", ImageFormat.Png);
                AddFrame(file, frame, (ushort)(n < 0 ? 45 : n == steps ? 135 : 2));
            }
            file.WriteByte(59);
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "sprites") {
            // Transparent, tip-aligned frames for Tk. No desktop, fonts or screenshots.
            foreach (int dpi in new[] { 96, 120, 144, 168, 192 }) {
                float scale = dpi / 96f;
                int inset = (int)Math.Ceiling(14 * scale);
                int size = inset + (int)Math.Ceiling(40 * scale);
                for (int index = 0; index <= 14; ++index)
                    using (var frame = new Bitmap(size, size))
                    using (var g = Graphics.FromImage(frame)) {
                        g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                        float press = Math.Max(0, index - 6) / 8f;
                        Ink.Pointer(g, new PointF(inset, inset), scale, 0,
                                    shine: index <= 6 ? index / 6.0 : 0, press: press);
                        frame.Save("dart-" + dpi + "-" + index + ".png", ImageFormat.Png);
                    }
            }
            return;
        }
        using (var preview = new Bitmap(520, 172))
        using (var g = Graphics.FromImage(preview))
        {
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            g.Clear(Color.FromArgb(19, 24, 34));
            g.FillRectangle(Brushes.White, 260, 0, 260, 172);
            foreach (int x in new[] { 58, 318 }) {
                Ink.Pointer(g, new PointF(x, 77), 1, 0);
                Ink.Pointer(g, new PointF(x + 96, 68), 2, 0, shine: 1);
            }
            preview.Save("mint-halo.png", ImageFormat.Png);
        }
        using (var file = File.Open("activity.gif", FileMode.CreateNew))
        using (var frame = new Bitmap(500, 260)) {
            var badge = new Rectangle(48, 34, 404, 192);
            for (int n = 0; n < 288; n++) {
                using (var g = Graphics.FromImage(frame)) {
                    g.Clear(Color.FromArgb(16, 21, 29));
                    int phase = VoiceBadge.Phase(n * 20, 1);
                    if (n < 72)
                        VoiceBadge.Paint(g, badge, 2, false, (float)(2 - 2 * Math.Cos(n * Math.PI / 16)), false, phase);
                    else
                        Annotations.PaintTask(g, badge, 2, n < 234 ? 1 : 2, 2, n < 124 ? "recognizing" : n < 180 ? "thinking" : "running",
                                              n < 234 ? "Chrome" : "Explorer", phase);
                }
                AddFrame(file, frame, 2, menu: true);
            }
            file.WriteByte(59);
        }
        using (var file = File.Open("task-motion.gif", FileMode.CreateNew))
        using (var frame = new Bitmap(500, 260)) {
            var badge = new Rectangle(48, 34, 404, 192);
            int start = VoiceBadge.Phase(1700, 1);
            for (int ms = 0; ms <= 3900; ms += 20) {
                var state = ms < 800 ? "thinking" : ms < 1700 ? "running" : "verified";
                int elapsed = ms - 1700;
                using (var g = Graphics.FromImage(frame)) {
                    g.Clear(Color.FromArgb(16, 21, 29));
                    Annotations.PaintTask(g, badge, 2, 1, 1, state, "PowerToys",
                        Annotations.TaskFrame(state, elapsed < 0 ? ms : elapsed, 1),
                        elapsed < 0 ? -1 : Annotations.SettlePhase(start, elapsed, 1));
                    using (var fade = new SolidBrush(Color.FromArgb(255 - Annotations.TaskOpacity(3900-ms, 1), 16, 21, 29)))
                        g.FillRectangle(fade, 0, 0, frame.Width, frame.Height);
                }
                // The caption is completely still between settling and fading.
                AddFrame(file, frame, (ushort)(elapsed == 320 ? 172 : ms == 3900 ? 35 : 2), menu: true);
                if (elapsed == 320) ms += 1700;
            }
            file.WriteByte(59);
        }
        CursorDetail();
        GuideTravel();
        EdgeMotion();
        MenuMotion(false);
        MenuMotion(true);
        MenuMotion(false, true);
        using (var file = File.Open("result.gif", FileMode.CreateNew))
        using (var frame = new Bitmap(Bounds.Width, Bounds.Height)) {
            foreach (var mark in new[] {
                Annotations.ResultMark("Browser Task Manager", true, Bounds, 1.6f),
                Annotations.ResultMark("48000 44100 100", true, Bounds, 1.6f, false, true)
            }) {
                var area = InkLayer.DrawingBounds(mark, Bounds, 1.6f);
                for (int n = 0; n <= 15; n++) {
                    using (var g = Graphics.FromImage(frame)) {
                        g.Clear(Color.FromArgb(33, 37, 46));
                        mark.Paint(g, area, 1.6f, n / 15.0);
                    }
                    AddFrame(file, frame, (ushort)(n == 15 ? mark.ReadMs / 10 : 2));
                }
            }
            file.WriteByte(59);
        }
        var blue = Color.FromArgb(30, 112, 252);
        var strokes = new[] {
            new Ink("ring", blue, "Step 1 of 3\nOpen the timeline", new Point(206, 100), new Point(332, 161))
                { Target = new Rectangle(206, 100, 126, 61) },
            new Ink("arrow", Color.FromArgb(233, 74, 89), "Step 2 of 3\nCheck the date",
                new Point(658, 300), new Point(303, 276)),
            new Ink("pen", blue, "Step 3 of 3\nFriday at ten", new Point(81, 334), new Point(109, 332),
                new Point(155, 331), new Point(203, 332), new Point(176, 336), new Point(123, 339)),
        };
        var scales = new[] { 1.35f, 1.28f, 1.10f };
        foreach (var ink in strokes) ink.Follow = true;
        PointF previous = strokes[2].Path[strokes[2].Path.Length - 1];
        using (var file = File.Open("guide.gif", FileMode.CreateNew))
        using (var frame = new Bitmap(Bounds.Width, Bounds.Height))
        {
            for (int i = 0; i < strokes.Length; i++)
            {
                var current = strokes[i];
                int glide = 10;
                int steps = glide + (int)Math.Ceiling(current.MotionMs * .72 / 40);
                for (int n = 0; n <= steps; n++)
                {
                    using (var g = Graphics.FromImage(frame))
                    {
                        Annotations.SampleBackground(g, Bounds.Bottom - 34);
                        for (int prior = 0; prior < i; prior++)
                            strokes[prior].Paint(g, Bounds, scales[prior], 1, false);
                        double t = n < glide ? .28 * n / glide : .28 + .72 * (n - glide) / (steps - glide);
                        var tip = current.Paint(g, Bounds, scales[i], t, true, previous);
                        if (n == steps) previous = tip;
                    }
                    if (n == steps) frame.Save("pose-" + i + ".png", ImageFormat.Png);
                    AddFrame(file, frame, (ushort)(n == steps ? 130 : 4));
                }
            }
            file.WriteByte(59);
        }
    }
#endif
}
