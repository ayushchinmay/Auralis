#if LOCAL_OCR
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;

// In-memory Windows OCR shared by reviewed canvas hints and named tab reads.
internal static class LocalOcr
{
    internal static OcrResult Read(OcrEngine engine, Bitmap image, Action check = null)
    {
        var area = new Rectangle(Point.Empty, image.Size);
        var rgba = new byte[checked(image.Width * image.Height * 4)];
        var data = image.LockBits(area, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        try {
            if (data.Stride != image.Width * 4) throw new InvalidOperationException("ocr");
            Marshal.Copy(data.Scan0, rgba, 0, rgba.Length);
        } finally { image.UnlockBits(data); }
        IBuffer buffer;
        using (var writer = new DataWriter()) {
            writer.WriteBytes(rgba);
            buffer = writer.DetachBuffer();
        }
        using (var pixels = SoftwareBitmap.CreateCopyFromBuffer(buffer, BitmapPixelFormat.Bgra8,
                image.Width, image.Height, BitmapAlphaMode.Ignore)) {
            var operation = engine.RecognizeAsync(pixels);
            var timer = Stopwatch.StartNew();
            try {
                while (operation.Status == Windows.Foundation.AsyncStatus.Started) {
                    if (check != null) check();
                    if (timer.ElapsedMilliseconds > 2500) throw new InvalidOperationException("ocr");
                    Thread.Sleep(4);
                }
                return operation.GetResults();
            } catch {
                operation.Cancel();
                throw;
            }
        }
    }
}
#endif
