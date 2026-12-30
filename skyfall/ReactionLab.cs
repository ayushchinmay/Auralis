// Compiled only for the isolated reaction test. The only target is a fresh copy of this executable.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

internal sealed class ReactionLab : Form
{
    readonly Random random = new Random();
    readonly Button[] pads = new Button[9];
    readonly Stopwatch elapsed = new Stopwatch();
    readonly System.Windows.Forms.Timer delay = new System.Windows.Forms.Timer();
    int target = -1, previous = -1, trial;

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

    ReactionLab()
    {
        Text = "SkyFall reaction fixture";
        StartPosition = FormStartPosition.Manual;
        Location = new Point(SystemInformation.VirtualScreen.Left - 950, 0);
        ClientSize = new Size(540, 350);
        for (int i = 0; i < pads.Length; i++)
        {
            int slot = i;
            var pad = new Button { Text = "Wait", TabStop = false, Bounds = new Rectangle(15 + (i % 3) * 174,
                15 + (i / 3) * 92, 153, 70) };
            pad.Click += delegate { Press(slot); };
            pads[i] = pad;
            Controls.Add(pad);
        }
        // Same accessible label on ineligible and protected controls.
        Controls.Add(new TextBox { AccessibleName = "Go", UseSystemPasswordChar = true, Left = 20, Top = 302 });
        Controls.Add(new Button { Text = "Go", Enabled = false, Left = 148, Top = 302 });
        delay.Tick += delegate {
            delay.Stop();
            do { target = random.Next(pads.Length); } while (target == previous);
            previous = target;
            var button = pads[target];
            // This process alone knows the delay, correct index, and both timestamps.
            elapsed.Restart();
            button.Text = "Go";
            button.BackColor = Color.PaleGreen;
            button.Refresh();
        };
        FormClosed += delegate { delay.Dispose(); };
    }

    void Press(int slot)
    {
        elapsed.Stop();
        if (slot != target || target < 0 || pads[slot].Text != "Go")
        {
            Console.WriteLine("wrong");
            Close();
            return;
        }
        pads[slot].Text = "Wait";
        pads[slot].BackColor = SystemColors.Control;
        target = -1;
        Console.WriteLine("ok {0} {1}", trial, elapsed.Elapsed.TotalMilliseconds.ToString("F3",
            CultureInfo.InvariantCulture));
    }

    void Command(string line)
    {
        long id;
        if (line != null && line.StartsWith("press ") && Int64.TryParse(line.Substring(6), out id))
        {
            // Only the app that created the button can press it. Never post anything to a foreign HWND.
            var pad = pads.SingleOrDefault(p => p.IsHandleCreated && p.Handle.ToInt64() == id);
            if (pad == null || pad.Parent != this || !pad.Enabled || target < 0)
            {
                Console.WriteLine("wrong");
                Close();
                return;
            }
            pad.PerformClick();
            return;
        }
        if (line != "next" || target >= 0 || delay.Enabled || trial >= 100)
        {
            Close();
            return;
        }
        trial++;
        delay.Interval = random.Next(70, 235);
        delay.Start();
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

    [MTAThread]
    static int Main(string[] args)
    {
        if (args.Length != 1) return 2;
        if (args[0] == "fixture")
        {
            var ui = new Thread(new ThreadStart(delegate {
                Application.EnableVisualStyles();
                using (var form = new ReactionLab()) Application.Run(form);
            }));
            ui.SetApartmentState(ApartmentState.STA);
            ui.Start();
            ui.Join();
            return 0;
        }
        int cycles;
        if (!Int32.TryParse(args[0], out cycles) || cycles < 1 || cycles > 100) return 2;
        try { return ControlBridge.Reaction(cycles); }
        catch (Exception) { return 1; }
    }
}

// The production ControlBridge compilation excludes this entire file.
sealed partial class ControlBridge
{
    [StructLayout(LayoutKind.Sequential)]
    struct Input { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref Input input);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();

    static uint Tick()
    {
        var input = new Input { size = (uint)Marshal.SizeOf(typeof(Input)) };
        if (!GetLastInputInfo(ref input)) throw new InvalidOperationException();
        return input.tick;
    }

    static string Receive(Process child)
    {
        var read = child.StandardOutput.ReadLineAsync();
        if (!read.Wait(5000)) throw new TimeoutException();
        return read.Result;
    }

    int CheckBoundary(uint tick, IntPtr foreground)
    {
        var current = GetForegroundWindow();
        if (current == window) return 13;
        if (current != foreground) return 12;
        return tick != Tick() ? 6 : 0;
    }

    internal static int Reaction(int cycles)
    {
        var start = new ProcessStartInfo(Assembly.GetExecutingAssembly().Location, "fixture") {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true
        };
        using (var child = Process.Start(start))
        {
            try
            {
                if (Receive(child) != "ready") return 3;
                child.Refresh();
                var controller = new ControlBridge(child.Id, child.MainWindowHandle, false);
                if (child.HasExited || controller.birth != child.StartTime.Ticks) return 4;
                controller.role = "button";
                controller.query = "GO";
                Hit hit;
                if (controller.Search(out hit) != "missing") return 5;
                uint tick = Tick();
                var foreground = GetForegroundWindow();
                for (int i = 1; i <= cycles; i++)
                {
                    int halt = controller.CheckBoundary(tick, foreground);
                    if (halt != 0) return halt;
                    child.StandardInput.WriteLine("next");
                    child.StandardInput.Flush();
                    var deadline = Stopwatch.StartNew();
                    int scans = 0;
                    do
                    {
                        if (deadline.ElapsedMilliseconds > 5000) return 7;
                        halt = controller.CheckBoundary(tick, foreground);
                        if (halt != 0) return halt;
                        scans++;
                        string state = controller.Search(out hit);
                        if (state == "found") break;
                        if (state != "missing") return 8;
                        Thread.Sleep(8);
                    } while (true);
                    // No raw mouse actions. Match PID, root HWND, ID, role, safety and live name.
                    var node = hit.element;
                    var handle = new IntPtr(node.Current.NativeWindowHandle);
                    uint pid;
                    controller.Owner();
                    if (child.HasExited || node.Current.ProcessId != child.Id ||
                        GetWindowThreadProcessId(handle, out pid) == 0 || pid != child.Id ||
                        GetAncestor(handle, 2) != controller.window ||
                        !hit.id.SequenceEqual(node.GetRuntimeId()) || node.Current.ControlType != ControlType.Button ||
                        !Safe(node, false) || !node.Current.IsEnabled || node.Current.Name != "Go") return 9;
                    // Cross-process UIA Invoke can change foreground focus on Windows.
                    // Submit the discovered handle over our child pipe and let its UI thread decide.
                    halt = controller.CheckBoundary(tick, foreground);
                    if (halt != 0) return halt;
                    child.StandardInput.WriteLine("press " + handle.ToInt64());
                    child.StandardInput.Flush();
                    string result = Receive(child);
                    if (result == null || !result.StartsWith("ok " + i + " ")) return 10;
                    Console.WriteLine("{0} {1}", result, scans);
                    halt = controller.CheckBoundary(tick, foreground);
                    if (halt != 0) return halt;
                }
                return 0;
            }
            finally
            {
                child.StandardInput.Close();
                if (!child.WaitForExit(2500)) child.Kill();
            }
        }
    }
}
