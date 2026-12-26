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

    static void AddFrame(Stream file, Bitmap frame, ushort delay)
    {
        var bits = frame.LockBits(Bounds, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        try
        {
            var src = BitmapSource.Create(frame.Width, frame.Height, 96, 96, Media.PixelFormats.Bgra32,
                null, bits.Scan0, bits.Stride * frame.Height, bits.Stride);
            var indexed = new FormatConvertedBitmap(src, Media.PixelFormats.Indexed8,
                new BitmapPalette(src, 256), 0);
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
                file.Write(control, 0, control.Length);
                file.Write(frameData, 13, frameData.Length - 14);
            }
        }
        finally { frame.UnlockBits(bits); }
    }

    [STAThread]
    static void Main()
    {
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
}
