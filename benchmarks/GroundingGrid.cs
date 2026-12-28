// Synthetic WinForms grid. Runs only on a named, inactive lab desktop.
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

class GroundingGrid
{
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW", ExactSpelling=true, CharSet=CharSet.Unicode)]
    static extern bool DesktopName(IntPtr desk, int key, StringBuilder text, int bytes, out int needed);
    [DllImport("user32.dll", EntryPoint="GetUserObjectInformationW", ExactSpelling=true)]
    static extern bool DesktopActive(IntPtr desk, int key, out int flag, int bytes, out int needed);

    [STAThread]
    static int Main(string[] args)
    {
        var desk = GetThreadDesktop(GetCurrentThreadId());
        var name = new StringBuilder(128);
        int active, needed;
        if (args.Length != 11 || !System.Text.RegularExpressions.Regex.IsMatch(args[0], @"\AOCU-[a-f0-9]{32}\z") ||
            !DesktopName(desk, 2, name, 256, out needed) || args[0] != name.ToString() ||
            !DesktopActive(desk, 6, out active, 4, out needed) || active != 0 ||
            !SetProcessDpiAwarenessContext(new IntPtr(-4))) return 2;
        var screen = Screen.PrimaryScreen.Bounds;
        using (var form = new Form { FormBorderStyle = FormBorderStyle.None, AutoScaleMode = AutoScaleMode.None,
                                    StartPosition = FormStartPosition.Manual, Bounds = screen }) {
            var cells = new Control[9];
            int actions = 0;
            foreach (char code in args[1]) {
                int i = code - '0';
                Control c = i == 4 || i == 7 ? (Control)new CheckBox() : new Button();
                c.Text = c.AccessibleName = args[i+2];
                c.AutoSize = false;
                c.Bounds = new Rectangle(screen.Width/2 - 87 + (i%3-1)*191,
                                         screen.Height/2 - 23 + (i/3-1)*64, 175, 46);
                c.Click += delegate { ++actions; };
                c.TabIndex = form.Controls.Count;
                form.Controls.Add(c);
                cells[i] = c;
            }
            form.Shown += delegate {
                foreach (var cell in cells) {
                    var pt = cell.PointToScreen(new Point(cell.Width/2,cell.Height/2));
                    Console.WriteLine("{0} {1}", pt.X, pt.Y);
                }
                new Thread(new ThreadStart(delegate {
                    if (Console.ReadLine() == "count")
                        form.Invoke((Action)delegate { Console.WriteLine(actions); });
                    form.BeginInvoke((Action)form.Close);
                })) { IsBackground = true }.Start();
            };
            Application.Run(form);
        }
        return 0;
    }
}
