// Encode the four owned Chrome surfaces and captured layered-window frames.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;

static class ChromeReplay
{
    [STAThread]
    static void Main()
    {
        using (var gif = File.Open("chrome-motion.gif", FileMode.CreateNew)) {
            for (int scene = 1; scene <= 4; scene++) {
                var paths = Directory.GetFiles(".", "ink_" + scene + "_*.png").OrderBy(p => p).ToArray();
                if (scene < 4 && paths.Length < 2) throw new InvalidDataException();
                using (var page = new Bitmap("page" + scene + ".png"))
                using (var full = new Bitmap(page.Width, page.Height))
                using (var g = Graphics.FromImage(full)) {
                    int width = Math.Min(1280, page.Width);
                    int height = page.Height * width / page.Width;
                    using (var frame = new Bitmap(width,height))
                    using (var view = Graphics.FromImage(frame)) {
                        view.InterpolationMode = InterpolationMode.HighQualityBicubic;
                        for (int i = 0; i < Math.Max(1,paths.Length); i++) {
                            // Explicit pixel dimensions avoid GDI+ scaling PNGs by their DPI metadata.
                            g.CompositingMode = CompositingMode.SourceCopy;
                            g.DrawImage(page,0,0,page.Width,page.Height);
                            g.CompositingMode = CompositingMode.SourceOver;
                            if (scene < 4) {
                                var fields = Path.GetFileNameWithoutExtension(paths[i]).Split('_');
                                using (var ink = new Bitmap(paths[i]))
                                    g.DrawImage(ink,int.Parse(fields[3]),int.Parse(fields[4]),ink.Width,ink.Height);
                            }
                            view.DrawImage(full,new Rectangle(0,0,width,height));
                            bool last = i+1 >= paths.Length;
                            if (last)
                                using (var file = File.Open("step" + scene + ".png",FileMode.CreateNew))
                                    full.Save(file,ImageFormat.Png);
                            InkDemo.AddFrame(gif,frame,(ushort)(scene == 4 ? 200 : last ? 100 : 6));
                        }
                    }
                }
            }
            gif.WriteByte(59);
        }
    }
}
