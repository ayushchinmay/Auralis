// Lab-only WPF controls, independent state counters and the three-step search adapter.
using System;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using Forms = System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

sealed partial class FilterBridge
{
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Bounds rect);
    [StructLayout(LayoutKind.Sequential)]
    struct Bounds { public int left, top, right, bottom; }
    public static bool OutsideDesktop(IntPtr window)
    {
        Bounds box;
        return GetWindowRect(window, out box) && box.right < Forms.SystemInformation.VirtualScreen.Left;
    }

    AutomationElement Named(AutomationElement root, string id, ControlType type)
    {
        var element = One(root, new PropertyCondition(AutomationElement.AutomationIdProperty, id));
        CheckControl(element, type);
        return element;
    }

    void ReadSearch(AutomationElement root, Snapshot view)
    {
        var searchButton = Named(root, "search-button", ControlType.Button);
        Require(searchButton.Current.Name == "Search", "control");
        var result = Named(root, "result-label", ControlType.Text);
        var opened = Named(root, "opened-label", ControlType.Text);
        view.message = result.Current.Name;
        view.opened = opened.Current.Name;
        view.containerId = Id(searchButton) + "/" + Id(result) + "/" + Id(opened);
        var buttons = root.FindAll(TreeScope.Descendants, Role(ControlType.Button));
        Require(buttons.Count == 1 || buttons.Count == 4, "count");
        view.ids = new string[buttons.Count - 1];
        view.labels = new string[buttons.Count - 1];
        var choice = searchButton;
        for (int i = 0; i < view.labels.Length; i++)
        {
            var link = Named(root, "result-" + (i + 1), ControlType.Button);
            view.labels[i] = link.Current.Name;
            view.ids[i] = Id(link);
            if (i == index - 1) choice = link;
        }
        view.press = ((InvokePattern)choice.GetCurrentPattern(InvokePattern.Pattern)).Invoke;
    }

    bool SearchAfter(Snapshot state)
    {
        if (state.text != query) return false;
        if (next == 0) return origin.message == state.message && origin.opened == state.opened &&
                              state.labels.Length == 0;
        if (state.message != "Results for " + query || state.labels.Length != 3) return false;
        for (int i = 0; i < 3; i++)
            Require(state.labels[i] == query + " result " + (i + 1), "stale");
        if (next == 1) return state.opened == origin.opened;
        Require(state.ids.SequenceEqual(pending.ids), "stale");
        return state.opened == "Opened " + target;
    }
}

static class SearchFixture
{
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int mode);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();

    static T Register<T>(Panel root, T control, string id) where T : System.Windows.FrameworkElement
    {
        AutomationProperties.SetAutomationId(control, id);
        root.Children.Add(control);
        return control;
    }

    static void Create(bool search)
    {
        var options = new HwndSourceParameters("SkyFall local search", 600, 420);
        options.WindowStyle = unchecked((int)0x80000000);
        options.ExtendedWindowStyle = 0x08000080;
        options.SetPosition(Forms.SystemInformation.VirtualScreen.Left - 2200, 0);
        using (var host = new HwndSource(options))
        {
            var root = new StackPanel();
            var edit = Register(root, new TextBox(), "search-field");
            AutomationProperties.SetName(edit, search ? "Search" : "Filter list");
            var items = new ListBox { SelectionMode = SelectionMode.Single, Height = 300 };
            string[] all = { "Notes", "Lake sunrise", "Forest", "Lake shore", "Lake trail", "Desert" };
            var searchButton = new Button { Content = "Search" };
            var result = new TextBlock();
            var opened = new TextBlock();
            var links = new StackPanel();
            int edits = 0, searches = 0, openings = 0, changes = 0;
            if (search)
            {
                Register(root, searchButton, "search-button");
                Register(root, result, "result-label");
                Register(root, links, "links");
                Register(root, opened, "opened-label");
            }
            else
            {
                Register(root, items, "list");
                items.SelectionChanged += delegate { if (items.SelectedIndex >= 0) ++changes; };
            }
            Action refresh = delegate {
                items.Items.Clear();
                foreach (string name in all)
                    if (name.IndexOf(edit.Text, StringComparison.OrdinalIgnoreCase) >= 0) items.Items.Add(name);
            };
            Action reset = delegate {
                edit.Text = "";
                if (!search) { refresh(); items.SelectedIndex = 0; }
                result.Text = "No search yet";
                opened.Text = "Nothing opened";
                links.Children.Clear();
                edits = searches = openings = changes = 0;
            };
            edit.TextChanged += delegate { edits++; if (!search) refresh(); };
            searchButton.Click += delegate {
                searches++;
                result.Text = "Results for " + edit.Text;
                links.Children.Clear();
                for (int i = 1; i <= 3; i++)
                {
                    string label = edit.Text + " result " + i;
                    var option = Register(links, new Button { Content = label }, "result-" + i);
                    option.Click += delegate { openings++; opened.Text = "Opened " + label; };
                }
            };
            reset();
            host.RootVisual = root;
            ShowWindow(host.Handle, 4);
            var dispatcher = host.Dispatcher;
            dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, (Action)delegate {
                if (!FilterBridge.OutsideDesktop(host.Handle) || GetForegroundWindow() == host.Handle)
                {
                    dispatcher.InvokeShutdown();
                    return;
                }
                Console.WriteLine("ready");
                new Thread(new ThreadStart(delegate {
                    string line;
                    while ((line = Console.ReadLine()) != null)
                    {
                        dispatcher.Invoke((Action)delegate {
                            switch (line)
                            {
                                case "state":
                                    Console.WriteLine("state {0} {1} {2} {3} |{4}|{5}|{6}|{7}", edits, searches,
                                        openings, changes, edit.Text, items.SelectedItem, result.Text, opened.Text);
                                    return;
                                case "reset": reset(); break;
                                case "duplicate": items.Items.Add("Lake trail"); break;
                                case "replace": items.Items[1] = "Lake cove"; break;
                                case "stale": ((Button)links.Children[1]).Content = "Replaced"; break;
                                case "occupied": edit.Text = "Lake"; break;
                                case "protected":
                                    root.Children.Remove(edit);
                                    AutomationProperties.SetName(Register(root, new PasswordBox(), "search-field"),
                                                                 "Filter list");
                                    break;
                                default: Console.WriteLine("invalid"); return;
                            }
                            root.UpdateLayout();
                            Console.WriteLine("ok");
                        });
                    }
                    dispatcher.BeginInvoke((Action)dispatcher.InvokeShutdown);
                })) { IsBackground = true }.Start();
            });
            Dispatcher.Run();
        }
    }

    public static int Run(string mode)
    {
        if (mode != "filter" && mode != "search") return 2;
        var thread = new Thread(new ThreadStart(delegate { Create(mode == "search"); }));
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        return 0;
    }
}
