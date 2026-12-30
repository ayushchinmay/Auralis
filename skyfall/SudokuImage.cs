// Offline reader. Only an explicit paste grant permits one Windows bitmap read.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;

static partial class SudokuImage
{
    const int N = 24;
    static readonly List<Tuple<int,bool[]>> examples = new List<Tuple<int,bool[]>>();

    static int Paeth(int a, int b, int c)
    {
        int p = a+b-c, x = Math.Abs(p-a), y = Math.Abs(p-b), z = Math.Abs(p-c);
        return x <= y && x <= z ? a : y <= z ? b : c;
    }

    static int[,] Read(BinaryReader input)
    {
        int w = input.ReadUInt16(), h = input.ReadUInt16(), channels = input.ReadByte();
        if (!ScreenSize(w,h) || channels < 1 || channels > 4)
            throw new InvalidDataException();
        var image = new int[h,w];
        var prev = new byte[w*channels];
        for (int y = 0; y < h; y++) {
            int filter = input.ReadByte();
            var row = input.ReadBytes(prev.Length);
            if (filter > 4 || row.Length != prev.Length) throw new InvalidDataException();
            for (int i = 0; i < row.Length; i++) {
                int a = i < channels ? 0 : row[i-channels], b = prev[i], c = i < channels ? 0 : prev[i-channels];
                int prediction = filter == 0 ? 0 : filter == 1 ? a : filter == 2 ? b :
                                 filter == 3 ? (a+b)/2 : Paeth(a,b,c);
                row[i] = unchecked((byte)(row[i]+prediction));
            }
            for (int x = 0; x < w; x++) {
                int i = x*channels;
                int v = channels < 3 ? row[i] : (row[i]*3+row[i+1]*6+row[i+2])/10;
                int alpha = channels % 2 == 0 ? row[i+channels-1] : 255;
                image[y,x] = (v*alpha+255*(255-alpha))/255;
            }
            prev = row;
        }
        return image;
    }

    // Require eight regular internal dividers along each axis. Estimate
    // the outer edges from those dividers so a missing border is harmless.
    static int[] Lines(int[,] image, bool vertical, int background)
    {
        int length = image.GetLength(vertical ? 1 : 0), span = image.GetLength(vertical ? 0 : 1);
        var axis = new int[10];
        for (int i = 1; i <= 8; i++) {
            int peak = 0;
            for (int j = i*length/9-length/26; j <= i*length/9+length/26; j++) {
                int score = 0, hits = 0;
                for (int k = 0; k < span; k++) {
                    int d = Math.Abs((vertical ? image[k,j] : image[j,k])-background);
                    if (d >= 20) { hits++; score += Math.Min(140,d); }
                }
                if (hits*5 >= span*4 && score > peak) { axis[i] = j; peak = score; }
            }
            if (peak == 0) throw new InvalidDataException();
        }
        double pitch = (axis[8]-axis[1])/7.0;
        if (pitch < length/10.0 || pitch > length/8.5 ||
            Enumerable.Range(1,8).Any(i => Math.Abs(axis[i]-axis[1]-(i-1)*pitch) > pitch*.1))
            throw new InvalidDataException();
        axis[0] = Math.Max(0,axis[1]-(int)Math.Round(pitch));
        axis[9] = Math.Min(length,axis[8]+(int)Math.Round(pitch));
        return axis;
    }

    // A screenshot can have a different background outside the puzzle.
    // Count thin, high-contrast dividers with similar pixels on both sides.
    static bool Stripe(int[,] data, bool vertical, int j, int k)
    {
        int v = vertical ? data[k,j] : data[j,k];
        int a = vertical ? data[k,j-6] : data[j-6,k];
        int b = vertical ? data[k,j+6] : data[j+6,k];
        return (v-Math.Max(a,b) >= 20 || Math.Min(a,b)-v >= 20);
    }

    static List<int[]> Spans(int[,] data, bool vertical)
    {
        int length = data.GetLength(vertical ? 1 : 0), span = data.GetLength(vertical ? 0 : 1);
        var peaks = new List<int>();
        int start = -1;
        for (int j = 6; j < length-6; ++j) {
            int hits = 0;
            for (int k = 0; k < span; k++)
                if (Stripe(data,vertical,j,k)) hits++;
            if (hits >= 160) {
                if (start < 0) start = j;
            } else if (start >= 0) {
                if (j-start <= 9) peaks.Add((start+j-1)/2);
                start = -1;
            }
        }
        var result = new List<int[]>();
        // A sidebar or toolbar can project extra peaks between the real
        // dividers. Fit all eight lines to a lattice, then check their
        // actual overlap in Crosses. Bound the work on dense spreadsheets.
        if (peaks.Count > 256) throw new InvalidDataException();
        for (int i = 0; i+7 < peaks.Count; i++)
        for (int last = i+7; last < peaks.Count; last++) {
            double pitch = (peaks[last]-peaks[i])/7.0;
            if (pitch > 200) break;
            if (pitch < 24.8) continue;
            int lo = (int)Math.Round(peaks[i]-pitch), hi = (int)Math.Round(peaks[last]+pitch);
            if (lo < -2 || hi > length+2) continue;
            var lines = new int[10];
            lines[0] = Math.Max(0,lo);
            lines[1] = peaks[i];
            lines[8] = peaks[last];
            lines[9] = Math.Min(length,hi);
            int n = 1;
            for (; n <= 6; ++n) {
                double expected = peaks[i]+n*pitch, tolerance = pitch*.08;
                int at = peaks.BinarySearch((int)Math.Ceiling(expected-tolerance));
                if (at < 0) at = ~at;
                if (at >= last || peaks[at] > expected+tolerance ||
                    peaks[at+1] <= expected+tolerance) break;
                lines[n+1] = peaks[at];
            }
            if (n <= 6) continue;
            result.Add(lines);
            if (result.Count > 24) throw new InvalidDataException();
        }
        return result;
    }

    static bool Crosses(int[,] data, bool vertical, int[] lines, int[] cross)
    {
        int length = data.GetLength(vertical ? 0 : 1);
        int size = cross[9]-cross[0], margin = size/12;
        for (int i = 1; i <= 8; i++) {
            int hits = 0, outside = 0;
            for (int k = cross[0]; k < cross[9]; k++)
                if (Stripe(data,vertical,lines[i],k)) hits++;
            if (hits*10 < size*7) return false;
            // Reject a shifted eight-line subset of a larger grid.
            for (int k = 5; k < margin; k++) {
                if (cross[0]-k >= 0 && Stripe(data,vertical,lines[i],cross[0]-k)) outside++;
                if (cross[9]+k < length && Stripe(data,vertical,lines[i],cross[9]+k)) outside++;
            }
            if (outside > margin/2) return false;
        }
        return true;
    }

    static void Locate(int[,] data, out int[] cols, out int[] rows)
    {
        cols = rows = null;
        var xs = Spans(data,true);
        if (xs.Count == 0) throw new InvalidDataException();
        var ys = Spans(data,false);
        foreach (var x in xs) foreach (var y in ys) {
            int width = x[9]-x[0], height = y[9]-y[0];
            if (Math.Min(width,height) < 223 || Math.Abs(width-height) > .05*Math.Max(width,height) ||
                !Crosses(data,true,x,y) || !Crosses(data,false,y,x)) continue;
            if (cols != null) throw new InvalidDataException();
            cols = x;
            rows = y;
        }
        if (cols == null) throw new InvalidDataException();
    }

    static bool[] Glyph(int[,] image, Rectangle box, int bg)
    {
        int left = box.Right, top = box.Bottom, right = -1, bottom = -1, peak = 0;
        for (int y = box.Top; y < box.Bottom; y++)
            for (int x = box.Left; x < box.Right; x++)
                peak = Math.Max(peak,Math.Abs(image[y,x]-bg));
        if (peak < 33) return null;
        int threshold = Math.Max(30,peak*44/100);
        for (int y = box.Top; y < box.Bottom; y++)
            for (int x = box.Left; x < box.Right; x++)
                if (Math.Abs(image[y,x]-bg) >= threshold) {
                    left = Math.Min(left,x); right = Math.Max(right,x);
                    top = Math.Min(top,y); bottom = Math.Max(bottom,y);
                }
        int w = right-left+1, h = bottom-top+1;
        if (h < box.Height*.32 || w < 2 || w > h*1.12) return new bool[0];
        var mask = new bool[N*N];
        for (int y = 0; y < N; y++)
            for (int x = 0; x < N; x++)
                mask[y*N+x] = Math.Abs(image[top+(2*y+1)*h/(2*N), left+(2*x+1)*w/(2*N)]-bg) >= threshold;
        return mask;
    }

    static void Templates()
    {
        using (var bmp = new Bitmap(64,64))
        using (var g = Graphics.FromImage(bmp))
        using (var format = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center }) {
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            foreach (var family in new[]{"Segoe UI","Arial","Calibri","Times New Roman","Consolas"})
            foreach (var style in new[]{FontStyle.Regular,FontStyle.Bold})
            using (var font = new Font(family,44,style,GraphicsUnit.Pixel)) {
                for (int digit = 1; digit <= 9; digit++) {
                    g.Clear(Color.White);
                    g.DrawString(digit.ToString(),font,Brushes.Black,new RectangleF(0,0,64,64),format);
                    var image = new int[64,64];
                    for (int y = 0; y < 64; y++)
                        for (int x = 0; x < 64; x++) image[y,x] = bmp.GetPixel(x,y).R;
                    var mask = Glyph(image,new Rectangle(0,0,64,64),255);
                    if (mask != null && mask.Length > 0) examples.Add(Tuple.Create(digit,mask));
                }
            }
        }
    }

    static string Recognize(bool[] mask)
    {
        if (mask == null) return "0";
        if (mask.Length == 0) return "?";
        var scores = new double[10];
        foreach (var pair in examples) {
            int common = 0, total = 0;
            for (int i = 0; i < mask.Length; i++) {
                if (mask[i] && pair.Item2[i]) common++;
                if (mask[i] || pair.Item2[i]) total++;
            }
            scores[pair.Item1] = Math.Max(scores[pair.Item1],(double)common/total);
        }
        var ranks = Enumerable.Range(1,9).OrderByDescending(i => scores[i]).ToArray();
        double best = scores[ranks[0]];
        if (best < .58) return "?";
        string first = ranks[0].ToString();
        if (best-scores[ranks[1]] >= .065) return first;
        // Supply two supported readings only when no third digit is close.
        if (best-scores[ranks[2]] < .065) return "?";
        return first + ranks[1].ToString();
    }

    [DllImport("user32.dll")] static extern IntPtr GetProcessWindowStation();
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    static extern bool GetUserObjectInformationW(IntPtr handle, int index, System.Text.StringBuilder buffer,
                                                  int size, out int needed);
#if !PASTE_LAB
    [DllImport("user32.dll")] static extern bool OpenClipboard(IntPtr owner);
    [DllImport("user32.dll")] static extern bool CloseClipboard();
    [DllImport("user32.dll")] static extern uint GetClipboardSequenceNumber();
    [DllImport("user32.dll")] static extern IntPtr GetClipboardData(uint format);
#endif
    [DllImport("kernel32.dll")] static extern UIntPtr GlobalSize(IntPtr handle);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr handle);
    [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr handle);

    // Copy before decoding. Never hold the shared clipboard during analysis.
    static byte[] Paste(uint sequence, string station)
    {
        // Clipboard sequence numbers are local to a window station.
        int needed;
        var name = new System.Text.StringBuilder(128);
        if (sequence == 0 || station.Length == 0 ||
            !GetUserObjectInformationW(GetProcessWindowStation(), 2, name, 256, out needed) ||
            name.ToString() != station || !OpenClipboard(IntPtr.Zero)) throw new InvalidDataException();
        try {
            if (sequence != GetClipboardSequenceNumber()) throw new InvalidDataException();
            IntPtr block = GetClipboardData(8); // CF_DIB only
            if (block == IntPtr.Zero || sequence != GetClipboardSequenceNumber()) throw new InvalidDataException();
            ulong size = GlobalSize(block).ToUInt64();
            if (size < 40 || size > 32 * 1024 * 1024) throw new InvalidDataException();
            IntPtr pointer = GlobalLock(block);
            if (pointer == IntPtr.Zero) throw new InvalidDataException();
            try {
                var bytes = new byte[(int)size];
                Marshal.Copy(pointer, bytes, 0, bytes.Length);
                return bytes;
            } finally { GlobalUnlock(block); }
        } finally { CloseClipboard(); }
    }

    static bool ScreenSize(int w, int h)
    {
        return w >= 225 && h >= 225 && w <= 3840 && h <= 3840 && w*h <= 3840*2160;
    }

    // Accept only uncompressed BGR/BGRX. No codecs, profiles or palettes.
    static int[,] BitmapPixels(BinaryReader input)
    {
        if (input.ReadInt32() != 40) throw new InvalidDataException();
        int w = input.ReadInt32(), signed = input.ReadInt32();
        int h = Math.Abs(signed);
        if (!ScreenSize(w,h) ||
            input.ReadUInt16() != 1) throw new InvalidDataException();
        int bits = input.ReadUInt16();
        if ((bits != 24 && bits != 32) || input.ReadInt32() != 0) throw new InvalidDataException();
        int stride = (w*(bits/8)+3) & ~3;
        int length = input.ReadInt32();
        input.ReadInt64(); // pixels per metre
        if ((length != 0 && length != stride*h) || input.ReadInt64() != 0) throw new InvalidDataException();
        var image = new int[h,w];
        for (int row = 0; row < h; ++row) {
            int y = signed < 0 ? row : h-1-row;
            var pixels = input.ReadBytes(stride);
            if (pixels.Length != stride) throw new InvalidDataException();
            for (int x = 0, i = 0; x < w; ++x, i += bits/8)
                image[y,x] = (pixels[i]+6*pixels[i+1]+3*pixels[i+2])/10;
        }
        return image;
    }

    static void Main(string[] args)
    {
        try {
            var input = new BinaryReader(Console.OpenStandardInput());
            uint sequence;
            bool crop = args.Length == 1 && args[0] == "crop";
            if (args.Length == 3 && args[0] == "paste" && uint.TryParse(args[1], out sequence))
                input = new BinaryReader(new MemoryStream(Paste(sequence, args[2])));
            else if (!crop && args.Length != 0 && !(args.Length == 1 && args[0] == "dib")) return;
            var data = args.Length == 0 || crop ? Read(input) : BitmapPixels(input);
            int h = data.GetLength(0), w = data.GetLength(1);
            int[] cols, rows;
            try {
                if (Math.Min(w,h) < .85*Math.Max(w,h) || Math.Max(w,h) > 1800)
                    throw new InvalidDataException();
                var samples = new List<int>();
                for (int y = 0; y < h; y += 3)
                    for (int x = 0; x < w; x += 3) samples.Add(data[y,x]);
                samples.Sort();
                int bg = samples[samples.Count/2];
                cols = Lines(data,true,bg);
                rows = Lines(data,false,bg);
            } catch (InvalidDataException) {
                Locate(data,out cols,out rows);
            }
            Templates();
            var reply = new string[81];
            for (int i = 0; i < 81; i++) {
                int r = i/9, c = i%9;
                var cell = Rectangle.FromLTRB(cols[c],rows[r],cols[c+1],rows[r+1]);
                cell.Inflate(-Math.Max(3,cell.Width/9),-Math.Max(3,cell.Height/9));
                var pixels = new List<int>();
                for (int y = cell.Top; y < cell.Bottom; y += 2)
                    for (int x = cell.Left; x < cell.Right; x += 2) pixels.Add(data[y,x]);
                pixels.Sort();
                reply[i] = Recognize(Glyph(data,cell,pixels[pixels.Count/2]));
            }
            if (args.Length != 0) {
                // Only return the detected board, never the surrounding image.
                using (var output = new BinaryWriter(Console.OpenStandardOutput())) {
                    output.Write((ushort)(cols[9]-cols[0]));
                    output.Write((ushort)(rows[9]-rows[0]));
                    output.Write(String.Join(" ",reply).Select(c => (byte)c).ToArray());
                    output.Write((byte)10);
                    var row = new byte[1+cols[9]-cols[0]];
                    for (int y = rows[0]; y < rows[9]; ++y) {
                        for (int x = cols[0]; x < cols[9]; ++x) row[1+x-cols[0]] = (byte)data[y,x];
                        output.Write(row);
                    }
                }
                return;
            }
            Console.WriteLine("{0} {1} {2} {3}",cols[0],rows[0],cols[9],rows[9]);
            Console.WriteLine(String.Join(" ",reply));
        } catch (Exception) { Console.WriteLine("unreadable"); }
    }
}
