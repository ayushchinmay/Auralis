// A separate, offscreen process for the control guide lab. No external window handles.
using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;

sealed class ControlFixture : Form
{
    readonly Button print, other;
    readonly GroupBox group;
    int presses;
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

    ControlFixture()
    {
        StartPosition = FormStartPosition.Manual;
        Location = new Point(SystemInformation.VirtualScreen.Left - 1320, 0);
        ClientSize = new Size(850, 420);
        Text = "Synthetic control lab";
        group = new GroupBox { Text = "Page", Bounds = new Rectangle(24, 20, 800, 230) };
        Controls.Add(group);
        foreach (string name in new[] { "Print", "Save...", "Settings", "Export", "Export", "Undo",
                                       "Next", "Zoom in", "Copy", "Redo", "Help", "Search" })
        {
            int i = group.Controls.Count;
            var button = new Button { Text = name, AccessibleName = name,
                Bounds = new Rectangle(12 + 184 * (i % 4), 24 + 54 * (i / 4), 160, 34) };
            if (name == "Print") button.Text = "&Print";
            group.Controls.Add(button);
            button.Click += delegate { presses++; };
            if (name == "Print") print = button;
            if (name == "Help") other = button;
        }
        group.Controls.Add(new Button { Text = "Disabled", Enabled = false, Left = 12, Top = 185 });
        group.Controls.Add(new CheckBox { Text = "Grid", Left = 200, Top = 185 });
        group.Controls.Add(new RadioButton { Text = "Portrait", Left = 385, Top = 185 });
        group.Controls.Add(new CheckBox { Text = "Copy", Left = 568, Top = 185 });
        Controls.Add(new TextBox { AccessibleName = "Name", Text = "Fixture plain value", Left = 30, Top = 268 });
        Controls.Add(new TextBox { AccessibleName = "Password", Text = "Fixture private value",
                                   UseSystemPasswordChar = true, Left = 180, Top = 268 });
        Controls.Add(new ComboBox { AccessibleName = "Recipient", Text = "Fixture choice", Left = 340, Top = 268 });
        Controls.Add(new Button { Text = "Café", Left = 510, Top = 268 });
        Controls.Add(new Button { Text = "Hidden", Visible = false, Left = 660, Top = 268 });
        Controls.Add(new Label { Text = "Label only", Left = 30, Top = 335 });
    }

    void Command(string line)
    {
        if (line == null) { Close(); return; }
        int index;
        if (line.StartsWith("mute ") && Int32.TryParse(line.Substring(5), out index) &&
            index >= 0 && index < group.Controls.Count) group.Controls[index].Enabled = false;
        else if (line == "unmute")
        {
            for (int i = 0; i < group.Controls.Count; i++) group.Controls[i].Enabled = i != 12;
        }
        else if (line == "move") print.Left += 9;
        else if (line == "duplicate") other.Text = other.AccessibleName = "Print";
        else if (line == "restore") other.Text = other.AccessibleName = "Help";
        else if (line == "disable") print.Enabled = false;
        else if (line == "enable") print.Enabled = true;
        else if (line == "count") { Console.WriteLine(presses); return; }
        else { Console.WriteLine("error"); return; }
        Console.WriteLine("ok");
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        Console.WriteLine("ready");
        new Thread(new ThreadStart(delegate {
            while (true)
            {
                string line = Console.ReadLine();
                BeginInvoke((Action)delegate { Command(line); });
                if (line == null) return;
            }
        })) { IsBackground = true }.Start();
    }

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        using (var app = new ControlFixture()) Application.Run(app);
    }
}
