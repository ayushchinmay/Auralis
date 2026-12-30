// Offline Windows integration fixture. No desktop enumeration or global input hooks.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

internal sealed class Marker : Form
{
    const int Styles = 0x08000000 | 0x80000 | 0x80 | 0x20; // no activate, layered, tool, transparent
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams
    {
        get { var p = base.CreateParams; p.ExStyle |= Styles; return p; }
    }
    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 0x84) { m.Result = new IntPtr(-1); return; } // HTTRANSPARENT
        base.WndProc(ref m);
    }
    public Marker()
    {
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        BackColor = TransparencyKey = Color.Fuchsia;
    }
    protected override void OnPaint(PaintEventArgs e)
    {
        using (var pen = new Pen(Color.DeepSkyBlue, 3))
            e.Graphics.DrawRectangle(pen, 2, 2, Width - 5, Height - 5);
    }
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr hwnd, int index);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int msg, IntPtr w, IntPtr l);
    public void Highlight(Form owner, Rectangle bounds)
    {
        bounds.Inflate(4, 4);
        Bounds = bounds;
        Show(owner);
        Update();
        if ((GetWindowLong(Handle, -20) & Styles) != Styles || ContainsFocus ||
            SendMessage(Handle, 0x84, IntPtr.Zero, IntPtr.Zero).ToInt64() != -1)
            throw new InvalidOperationException("overlay");
    }
}

// Receives messages only from this thread's fixture windows. No key data is recorded.
internal sealed class InputGate : IMessageFilter
{
    readonly int gap;
    long first = -1;
    public volatile bool Stopped;
    public InputGate(int milliseconds) { gap = milliseconds; }
    public bool PreFilterMessage(ref Message m)
    {
        if (m.Msg == 0x100 || m.Msg == 0x104) // WM_KEYDOWN or WM_SYSKEYDOWN
        {
            if (m.WParam.ToInt32() != 27) Stopped = true;
            else if ((m.LParam.ToInt64() & (1L << 30)) == 0)
            {
                long now = Stopwatch.GetTimestamp();
                if (first >= 0 && (now - first) * 1000 <= gap * Stopwatch.Frequency)
                    Stopped = true;
                first = now;
            }
        }
        if (m.Msg >= 0x200 && m.Msg <= 0x20e) Stopped = true; // mouse move/buttons/wheel
        return false;
    }
}

internal sealed class Viewer : Form
{
    readonly Button[] buttons = new Button[3];
    readonly TextBox password = new TextBox { UseSystemPasswordChar = true };
    readonly Label counter = new Label { AutoSize = false };
    readonly Marker marker = new Marker();
    readonly AutoResetEvent changed = new AutoResetEvent(false);
    readonly AutoResetEvent barrier = new AutoResetEvent(false);
    readonly int cycles, gap, interruptions;
    readonly int pid = Process.GetCurrentProcess().Id;
    readonly IntPtr[] handles = new IntPtr[3];
    readonly AutomationElement[] targets = new AutomationElement[3];
    AutomationElement passwordElement, pageElement;
    IntPtr root, secret, label;
    InputGate gate;
    int page = 1, revision = 0, armed = -1;
    int exitCode = 1;
    const int CheckQueue = 0x8001;

    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hwnd, int msg, IntPtr w, IntPtr l);
    protected override bool ShowWithoutActivation { get { return true; } }

    Viewer(int cycles, int gap, int interruptions = 0)
    {
        this.cycles = cycles;
        this.gap = gap;
        this.interruptions = interruptions;
        gate = new InputGate(gap);
        Text = "SkyFall private UIA fixture";
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        ClientSize = new Size(390, 150);
        Location = new Point(SystemInformation.VirtualScreen.Left - 850, 0);
        counter.SetBounds(20, 12, 250, 24);
        counter.Text = "Page 1";
        Controls.Add(counter);
        string[] titles = { "Next", "Previous", "Home" };
        for (int i = 0; i < buttons.Length; i++)
        {
            int index = i;
            var button = new Button { Text = titles[i] };
            button.SetBounds(20 + i * 120, 44, 110, 36);
            button.Click += delegate { Apply(index); };
            buttons[i] = button;
            Controls.Add(button);
        }
        password.SetBounds(20, 100, 220, 24);
        Controls.Add(password);
    }

    void Apply(int index)
    {
        // Recheck the latch in the handler, even for an already queued invocation.
        if (gate.Stopped || armed != index) return;
        armed = -1;
        page = index == 0 ? page + 1 : index == 1 ? Math.Max(1, page - 1) : 1;
        counter.Text = "Page " + page;
        revision++;
        changed.Set();
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        root = Handle;
        secret = password.Handle;
        label = counter.Handle;
        for (int i = 0; i < buttons.Length; i++) handles[i] = buttons[i].Handle;
        Application.AddMessageFilter(gate);
        var worker = new Thread(Run) { IsBackground = true };
        worker.SetApartmentState(ApartmentState.MTA);
        worker.Start();
    }

    static void Require(bool ok, string reason)
    {
        if (!ok) throw new InvalidOperationException(reason);
    }

    void BindControls()
    {
        var window = AutomationElement.FromHandle(root);
        Require(window.Current.ProcessId == pid, "owner");
        // Retain element references only for this immutable set of fixture controls.
        foreach (AutomationElement item in window.FindAll(TreeScope.Children, Condition.TrueCondition))
        {
            if (item.Current.ProcessId != pid) continue;
            IntPtr handle = new IntPtr(item.Current.NativeWindowHandle);
            if (handle == secret) passwordElement = item;
            if (handle == label) pageElement = item;
            int slot = Array.IndexOf(handles, handle);
            if (slot < 0) continue;
            Require(targets[slot] == null, "grounding");
            targets[slot] = item;
        }
        Require(passwordElement != null && pageElement != null && Array.IndexOf(targets, null) < 0,
                "grounding");
    }

    AutomationElement FindControl(int index)
    {
        if (pageElement == null) BindControls();
        Require(Object.Equals(passwordElement.GetCurrentPropertyValue(
                    AutomationElement.IsPasswordProperty, true), true), "password");
        var target = targets[index];
        Require(target.Current.ProcessId == pid &&
                new IntPtr(target.Current.NativeWindowHandle) == handles[index] &&
                target.Current.IsEnabled && target.Current.ControlType == ControlType.Button, "target");
        object flag = target.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty, true);
        // WinForms omits IsPassword on buttons. Only our own pre-registered,
        // non-editable Button instance can supply the independent attestation.
        Require(Object.Equals(flag, false) || (flag == AutomationElement.NotSupported &&
                buttons[index].GetType() == typeof(Button)), "unverified");
        return target;
    }

    void Navigate(int index, int expectedRevision, int expectedPage)
    {
        Stopwatch watch = Stopwatch.StartNew();
        Require(!gate.Stopped, "cancelled");
        AutomationElement target = FindControl(index);
        var pattern = (InvokePattern)target.GetCurrentPattern(InvokePattern.Pattern);
        var box = target.Current.BoundingRectangle;
        Require(!box.IsEmpty && box.Width > 0 && box.Height > 0, "bounds");
        double treeMs = watch.Elapsed.TotalMilliseconds;
        Invoke((Action)delegate {
            Require(revision == expectedRevision && !gate.Stopped && armed == -1 &&
                    root == Handle && Controls.Count == 5 && password.Handle == secret &&
                    password.UseSystemPasswordChar && counter.Handle == label &&
                    buttons[index].Parent == this && buttons[index].Handle == handles[index] &&
                    buttons[index].Enabled, "stale");
            marker.Highlight(this, new Rectangle((int)box.Left, (int)box.Top, (int)box.Width, (int)box.Height));
            armed = index;
        });
        try
        {
            Require(!gate.Stopped, "cancelled");
            pattern.Invoke();
            Require(changed.WaitOne(2000), "invoke");
            Require(pageElement.Current.ProcessId == pid && pageElement.Current.Name == "Page " + expectedPage
                    && revision == expectedRevision + 1 && !gate.Stopped, "postcondition");
        }
        finally { Invoke((Action)delegate { armed = -1; marker.Hide(); }); }
        Console.WriteLine(String.Format(CultureInfo.InvariantCulture, "step {0} {1:F3} {2:F3}",
                                        index, treeMs, watch.Elapsed.TotalMilliseconds));
    }

    // Probe actual window-message ordering with fixture-local synthetic messages.
    protected override void WndProc(ref Message m)
    {
        if (m.Msg == CheckQueue)
        {
            if (m.WParam != IntPtr.Zero) Apply(0);
            barrier.Set();
            return;
        }
        base.WndProc(ref m);
    }
    void Post(int kind, int key, int flags)
    {
        Require(PostMessage(root, kind, new IntPtr(key), new IntPtr(flags)), "post");
    }
    double CheckCancellation(bool escape)
    {
        int before = revision;
        Invoke((Action)delegate {
            Application.RemoveMessageFilter(gate);
            gate = new InputGate(gap);
            Application.AddMessageFilter(gate);
            armed = 0;
        });
        if (escape)
        {
            Post(0x100, 27, 1);
            Post(0x100, 27, (1 << 30) | 1);
            Post(CheckQueue, 0, 0);
            Require(barrier.WaitOne(1000) && !gate.Stopped, "repeat");
            Post(0x101, 27, 0);
        }
        // Start at the cancelling input, excluding the interval between Esc presses.
        var watch = Stopwatch.StartNew();
        if (escape) Post(0x100, 27, 1);
        else Post(0x201, 0, 0);
        Post(CheckQueue, 1, 0);
        Require(barrier.WaitOne(1000) && gate.Stopped && revision == before, "barge_in");
        return watch.Elapsed.TotalMilliseconds;
    }

    void Run()
    {
        try
        {
            int step = 0;
            if (interruptions > 0)
            {
                for (int i = 1; i <= interruptions; i++)
                {
                    double esc = CheckCancellation(true);
                    double mouse = CheckCancellation(false);
                    Console.WriteLine(String.Format(CultureInfo.InvariantCulture, "stop {0} {1:F6} {2:F6}", i, esc, mouse));
                }
                exitCode = 0;
                return;
            }
            if (cycles == 0)
            {
                // The private pipe accepts only the three fixture button indices.
                Console.WriteLine("ready");
                int expected = 1;
                string line;
                while ((line = Console.ReadLine()) != null)
                {
                    Require(step < 20 && (line == "0" || line == "1" || line == "2"), "protocol");
                    int index = line[0] - '0';
                    expected = index == 0 ? expected + 1 : index == 1 ? Math.Max(1, expected - 1) : 1;
                    Navigate(index, step++, expected);
                }
            }
            for (int i = 0; i < cycles; i++)
            {
                Navigate(0, step++, 2);
                Navigate(1, step++, 1);
                Navigate(0, step++, 2);
                Navigate(2, step++, 1);
            }
            CheckCancellation(true);
            CheckCancellation(false);
            Console.WriteLine("guards ok");
            exitCode = 0;
        }
        catch (Exception ex) { Console.Error.WriteLine(ex.GetBaseException().Message); }
        finally { BeginInvoke((Action)delegate { Close(); }); }
    }

    [STAThread]
    static int Main(string[] args)
    {
        int cycles, gap;
        bool stopTest = args.Length == 3 && args[2] == "interrupt";
        if ((!stopTest && args.Length != 2) || !Int32.TryParse(args[0], out cycles) ||
            cycles < (stopTest ? 1 : 0) || cycles > 100 ||
            !Int32.TryParse(args[1], out gap) || gap < 100 || gap > 1000) return 2;
        Application.EnableVisualStyles();
        using (var form = new Viewer(cycles, gap, stopTest ? cycles : 0))
        {
            Application.Run(form);
            Application.RemoveMessageFilter(form.gate);
            return form.exitCode;
        }
    }
}
