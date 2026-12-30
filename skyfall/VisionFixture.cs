// Painted controls with no accessible labels or editable content. Synthetic pixels only.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

sealed class VisionFixture : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    readonly string[] labels = { "Publish", "Open", "Cancel", "History", "Zoom", "Refresh" };
    int layout;
    readonly TextBox entry = new TextBox { UseSystemPasswordChar = true, Left = 15, Top = 48 };
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams
    {
        get
        {
            var p = base.CreateParams;
            p.ExStyle = (p.ExStyle & ~0x40000) | 0x80 | 0x08000000;
            return p;
        }
    }

    VisionFixture()
    {
        Text = "SkyFall paint fixture";
        StartPosition = FormStartPosition.Manual;
        Location = new Point(SystemInformation.VirtualScreen.Left - 1650, 10);
        FormBorderStyle = FormBorderStyle.None;
        AutoScaleMode = AutoScaleMode.None;
        ClientSize = new Size(480, 240);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.TranslateTransform((ClientSize.Width - 480) / 2, (ClientSize.Height - 240) / 2);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        g.Clear(Color.FromArgb(240, 244, 248));
        if (layout == 8) return;
        using (var fmt = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
        using (var title = new Font("Segoe UI", 17, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var label = new Font("Segoe UI", layout >= 18 ? 16 : layout == 17 ? 11 : layout >= 14 ? 10 : 18, GraphicsUnit.Pixel))
        using (var dark = new SolidBrush(Color.FromArgb(28, 43, 70)))
        using (var pen = new Pen(Color.FromArgb(166, 185, 207)))
        {
            g.DrawString("Canvas tools", title, dark, 17, 14);
            if (layout == 20 || layout == 21) {
                string[] strip = { "Trim", "Split", "Mixer", "Loop", "Snap", "Quantize", "Markers", "Tempo" };
                if (layout == 21) strip[3] = "+";
                for (int i = 0; i < strip.Length; ++i) {
                    var key = new Rectangle(12 + i % 4 * 116, 52 + i / 4 * 89, 106, 72);
                    g.FillRectangle(dark, key);
                    g.DrawRectangle(pen, key);
                    g.DrawString(strip[i], label, Brushes.White, key, fmt);
                }
                return;
            }
            string[] alternate = { "Browse", "Reset", "Options", "Format", "Layout", "Stop" };
            string[] pairs = { "Export", "Export All", "Solo", "Solo Safe", "Zoom", "Zoom In" };
            string[] longer = { "Load", "Save As", "Mute", "Mute Track", "Print", "Print Preview" };
            string[] mixer = { "Piano roll", "Channel rack", "Mixer", "Mixer track", "Mute", "Mute group" };
            string[] toolbar = { "New layer", "New", "Select all", "Deselect", "Crop", "Crop image" };
            bool inverted = layout >= 14 && layout <= 16;
            for (int i = 0; i < 6; i++)
            {
                var box = new Rectangle(18 + (i % 3) * 151, 52 + (i / 3) * 89, 140, 72);
                if (layout == 9) box = new Rectangle(31 + i % 2 * 218, 42 + i / 2 * 65, 201, 54);
                if (layout == 10) box = new Rectangle(128, 40 + i * 33, 224, 28);
                if (layout >= 11)
                    box = new Rectangle(i % 2 == 0 ? 16 : 166, new int[] {48, 102, 171}[i / 2],
                                        i % 2 == 0 ? 137 : 298, new int[] {43, 58, 52}[i / 2]);
                if (layout >= 18) {
                    int[] left = {16,125,316,16,242,16};
                    int[] width = {98,180,148,215,222,448};
                    box = new Rectangle(left[i],i < 3 ? 48 : i < 5 ? 106 : 170,width[i],46);
                }
                g.FillRectangle(inverted ? dark : layout >= 9 ? Brushes.LightCyan : Brushes.White, box);
                g.DrawRectangle(pen, box);
                string name = labels[(i + layout) % 6];
                if (layout >= 9) name = alternate[i];
                if (layout >= 11) name = layout == 12 ? longer[i] : pairs[i];
                if (layout == 13 && i == 5) name = "Export";
                if (inverted) name = mixer[(i + (layout == 15 ? 3 : 0)) % 6];
                if (layout == 16 && i == 1) name = "Mute";
                if (layout == 17) name = toolbar[i];
                if (layout >= 18) name = longer[i];
                if (layout == 19 && i == 5) name = "Mute";
                if (layout == 7 && i < 2) name = "Publish";
                g.DrawString(name, label, inverted ? Brushes.White : dark, box, fmt);
            }
        }
    }

    void Command(string line)
    {
        int next;
        if (line == null) { Close(); return; }
        if (line == "protect") Controls.Add(entry);
        else if (line == "unprotect") Controls.Remove(entry);
        else if (line == "move") Left -= 10;
        else if (Int32.TryParse(line, out next) && next >= 0 && next <= 21) layout = next;
        else { Console.WriteLine("invalid"); return; }
        Refresh();
        Console.WriteLine("ok");
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        if (SystemInformation.VirtualScreen.IntersectsWith(Bounds)) { Close(); return; }
        Console.WriteLine("ready");
        new Thread(new ThreadStart(delegate {
            while (true)
            {
                string line = Console.ReadLine();
                try { BeginInvoke((Action)delegate { Command(line); }); }
                catch (InvalidOperationException) { return; }
                if (line == null) return;
            }
        })) { IsBackground = true }.Start();
    }

    [STAThread]
    static void Main()
    {
        if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) return;
        Application.EnableVisualStyles();
        using (var form = new VisionFixture()) Application.Run(form);
    }
}
