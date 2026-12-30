// A separate, offscreen process for the control guide lab. No external window handles.
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

sealed class ControlFixture : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    readonly Button print, other;
    readonly GroupBox group;
    int presses;
    int expansions;
    MenuItem zoom, extra, mixer;
    Panel appearance, minimap, duplicateMenu, viewItem;

    Panel Item(Control parent, string label, int x, int y, int width, int height)
    {
        var item = new Panel { AccessibleRole = AccessibleRole.MenuItem, AccessibleName = label,
            Bounds = new Rectangle(x, y, width, height) };
        item.Click += delegate { presses++; };
        parent.Controls.Add(item);
        return item;
    }

    void AddAccessibleMenus()
    {
        group.Visible = false;
        var bar = new Panel { AccessibleRole = AccessibleRole.MenuBar, AccessibleName = "Main",
            Bounds = new Rectangle(5, 5, 820, 235) };
        Controls.Add(bar);
        viewItem = Item(bar, "View", 5, 5, 500, 215);
        appearance = Item(viewItem, "Appearance", 120, 60, 350, 130);
        minimap = Item(appearance, "Minimap", 165, 62, 150, 45);
        duplicateMenu = Item(appearance, "Minimap", 5, 62, 130, 45);
        var otherBranch = Item(bar, "Tools", 520, 5, 270, 215);
        Item(otherBranch, "Minimap", 12, 30, 150, 45);
        duplicateMenu.Visible = minimap.Visible = appearance.Visible = false;
    }

    [DllImport("user32.dll")] static extern bool TrackPopupMenuEx(IntPtr menu, uint flags, int x, int y,
                                                                 IntPtr owner, IntPtr unused);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint id);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool GetUserObjectInformation(IntPtr obj, int index, out int value, int size, out int count);

    void OpenFixtureMenu(int index)
    {
        int active, length;
        if (!GetUserObjectInformation(GetThreadDesktop(GetCurrentThreadId()), 6, out active, 4, out length)
                || active != 0 || length != 4 || Menu == null) return;
        // TPM_RETURNCMD | TPM_NONOTIFY. Ignore all results.
        TrackPopupMenuEx(Menu.MenuItems[index].Handle, 0x180, 178, 255, Handle, IntPtr.Zero);
    }

    void AddMenus()
    {
        zoom = new MenuItem("&Zoom", new[] {
            new MenuItem("Zoom &In", delegate { presses++; }, Shortcut.CtrlI),
            new MenuItem("Zoom &Out", delegate { presses++; }),
            new MenuItem("Unavailable") { Enabled = false } });
        extra = new MenuItem("Other");
        mixer = new MenuItem("Mixer", delegate { presses++; }, Shortcut.F9);
        var view = new MenuItem("&View", new[] { zoom, new MenuItem("Reset"), extra, mixer,
            new MenuItem("Channel rack", delegate { presses++; }, Shortcut.F6),
            new MenuItem("Piano roll", delegate { presses++; }, Shortcut.F7) });
        var tools = new MenuItem("&Tools", new[] { new MenuItem("Reset"), new MenuItem("Password"),
            new MenuItem("Mixer", delegate { presses++; }, Shortcut.F2) });
        EventHandler count = delegate { presses++; };
        foreach (var title in new[] { "Browser", "Plugin picker", "Tempo tapper", "Plugin performance monitor" })
            view.MenuItems.Add(new MenuItem(title, count));
        var options = new MenuItem("Options");
        foreach (var title in new[] { "MIDI settings", "Audio settings", "File settings",
                                     "Manage plugins", "Metronome", "Recording precount" })
            options.MenuItems.Add(new MenuItem(title, count));
        var export = new MenuItem("Export", new[] { new MenuItem("Wave file...", count, Shortcut.CtrlF4),
            new MenuItem("mp3 file...", count), new MenuItem("MIDI file...", count) });
        var file = new MenuItem("File", new[] { export });
        tools.MenuItems.Add(new MenuItem("Wave file...", count, Shortcut.F3));
        foreach (var menu in new[] { view, zoom, tools, file, options, export })
            menu.Popup += delegate { expansions++; };
        Menu = new MainMenu(new[] { view, tools, options, file });
    }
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

    ControlFixture(bool studio, bool audio)
    {
        StartPosition = FormStartPosition.Manual;
        Location = new Point(SystemInformation.VirtualScreen.Left - 1320, 0);
        ClientSize = new Size(850, 420);
        Text = "Synthetic control lab";
        group = new GroupBox { Text = "Page", Bounds = new Rectangle(24, 20, 800, 230) };
        Controls.Add(group);
        if (studio || audio)
        {
            group.Height = 350;
            var labels = audio ? new[] {
                "Favorite Plugins", "Audio Settings", "Reverse Audio", "Export Preview", "Render Preview",
                "Freeze Track", "Video Settings", "Playback Settings", "Normalize Audio", "Track Volume",
                "Master Volume", "Master Voices", "Save", "Export Mix", "Settings", "Assign",
                "Audio", "Password Settings", "Snap to Beat", "Snap to Grid"
            } : new[] { "Custom Color", "Light Green", "Snap to Grid", "Normalize Audio",
                "Playback Speed", "Resize Image", "Split Clip", "Freeze Track", "Loop Region", "Invert Selection",
                "Page Layout", "Adjust Brightness", "Rotate Left", "Rotate Right", "Full Screen", "Color Balance",
                "Crop Image", "Mix Audio", "Track Volume", "Text Alignment", "Very Light Green", "Light Blue",
                "Color Balance", "Settings" };
            foreach (string title in labels)
            {
                int slot = group.Controls.Count;
                Control item = new Button();
                if (studio && (slot == 1 || slot == 20 || slot == 21)) item = new RadioButton();
                if (audio ? slot >= 18 : slot == 2) item = new CheckBox();
                item.Text = item.AccessibleName = title;
                item.Bounds = new Rectangle(12 + 184 * (slot % 4), 24 + 50 * (slot / 4), 160, 32);
                item.Click += delegate { presses++; };
                group.Controls.Add(item);
            }
            return;
        }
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
            for (int i = 0; i < group.Controls.Count; i++) group.Controls[i].Enabled = print == null || i != 12;
        }
        else if (line == "move") print.Left += 9;
        else if (line == "duplicate") other.Text = other.AccessibleName = "Print";
        else if (line == "restore") other.Text = other.AccessibleName = "Help";
        else if (line == "disable") print.Enabled = false;
        else if (line == "enable") print.Enabled = true;
        else if (line == "count") { Console.WriteLine(presses); return; }
        else if (line == "opened") { Console.WriteLine(expansions); return; }
        else if (line == "remap-mixer") mixer.Shortcut = Shortcut.F8;
        else if (line == "disable-menu") zoom.Enabled = false;
        else if (line == "enable-menu") zoom.Enabled = true;
        else if (line == "rename-menu") zoom.Text = "Magnification";
        else if (line == "duplicate-menu") extra.Text = "Zoom In";
        else if (line == "fixture-view") OpenFixtureMenu(0);
        else if (line == "fixture-tools") OpenFixtureMenu(1);
        else if (line == "show-appearance") appearance.Visible = true;
        else if (line == "stall-menu" && viewItem != null)
        {
            Console.WriteLine("blocked");
            Thread.Sleep(1000);
            Console.WriteLine("resumed");
            return;
        }
        else if (line == "item-handles")
        {
            Console.WriteLine("{0} {1} {2}", viewItem.Handle, appearance.Handle, minimap.Handle);
            return;
        }
        else if (line == "show-minimap") minimap.Visible = true;
        else if (line == "hide-appearance") appearance.Visible = false;
        else if (line == "duplicate-minimap") duplicateMenu.Visible = true;
        else if (line == "hide-view") viewItem.Visible = false;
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
    static void Main(string[] args)
    {
        bool scaled = args.Length == 1 && args[0] == "menus-dpi";
        if (scaled && !SetProcessDpiAwarenessContext(new IntPtr(-4))) return;
        Application.EnableVisualStyles();
        using (var app = new ControlFixture(args.Length == 1 && args[0] == "studio",
                                            args.Length == 1 && args[0] == "audio"))
        {
            if (scaled || (args.Length == 1 && args[0] == "menus")) app.AddMenus();
            if (args.Length == 1 && args[0] == "accessible") app.AddAccessibleMenus();
            Application.Run(app);
        }
    }
}
