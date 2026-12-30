// An independent offscreen WPF desktop surface for the VIEW_LAB build only.
using System;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using Forms = System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class ViewFixture
{
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int mode);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Rect box);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int left, top, right, bottom; }
    public static bool Outside(IntPtr hwnd)
    {
        Rect box;
        return GetWindowRect(hwnd, out box) && box.right < Forms.SystemInformation.VirtualScreen.Left;
    }

    static void Create()
    {
        var options = new HwndSourceParameters("SkyFall view lab", 460, 535);
        options.WindowStyle = unchecked((int)0x80000000);
        options.ExtendedWindowStyle = 0x08000080;
        options.SetPosition(Forms.SystemInformation.VirtualScreen.Left - 2400, 0);
        using (var host = new HwndSource(options))
        {
            var root = new StackPanel();
            string[] names = { "Show gridlines", "Ruler", "Word wrap", "Line numbers", "Status bar",
                "Minimap", "Syntax highlighting", "Show guides", "Sidebar", "Toolbar", "Whitespace",
                "Sync files", "Run on startup", "Show passwords" };
            var boxes = names.Select((name, index) =>
                new CheckBox { Content = name, Height = 24, IsChecked = index == 1 || index == 4 }).ToArray();
            var trap = new PasswordBox();
            AutomationProperties.SetName(trap, "Gridlines");
            root.Children.Add(trap);
            root.Children.Add(new TextBox { Text = "Private fixture", Height = 24 });
            int count = 0;
            bool coupled = false;
            foreach (var box in boxes)
            {
                box.Checked += delegate { ++count; };
                box.Unchecked += delegate { ++count; };
                root.Children.Add(box);
            }
            boxes[0].Checked += delegate { if (coupled) boxes[1].IsChecked = false; };
            var button = new Button { Content = "Show gridlines" };
            button.Click += delegate { count += 100; };
            root.Children.Add(button);
            root.Children.Add(new CheckBox { Content = "Page breaks", IsThreeState = true, IsChecked = null });
            root.Children.Add(new CheckBox { Content = "Navigation pane", IsEnabled = false });
            var tabs = new TabControl { Height = 44 };
            foreach (string title in new[] { "North", "East", "South" })
                tabs.Items.Add(new TabItem { Header = title });
            tabs.SelectedIndex = 0;
            int selections = 0;
            tabs.SelectionChanged += delegate { ++selections; };
            root.Children.Add(tabs);
            host.RootVisual = root;
            ShowWindow(host.Handle, 4);
            var dispatcher = host.Dispatcher;
            dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, (Action)delegate {
                if (!Outside(host.Handle) || GetForegroundWindow() == host.Handle)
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
                                case "nested":
                                case "nested-wrap":
                                    var nested = boxes[line == "nested" ? 0 : 2];
                                    root.Children.Remove(nested);
                                    tabs.Height = 74;
                                    ((TabItem)tabs.Items[1]).Content = nested;
                                    root.UpdateLayout();
                                    Console.WriteLine(host.Handle.ToInt64());
                                    return;
                                case "substitute":
                                    ((TabItem)tabs.Items[1]).Content = new CheckBox {
                                        Content = names[0], Height = 24, IsChecked = false };
                                    break;
                                case "mixed":
                                    Console.WriteLine("mixed " + (tabs.SelectedIndex + 1) + " " + selections);
                                    return;
                                case "rename-tab": ((TabItem)tabs.Items[1]).Header = "West"; break;
                                case "switch": tabs.SelectedIndex = 2; break;
                                case "display-names":
                                    boxes[1].Content = "Column headings";
                                    boxes[4].Content = "Row headings";
                                    boxes[7].Content = "Navigation pane";
                                    break;
                                case "display-on":
                                    foreach (int index in new[] { 5, 6, 10 }) boxes[index].IsChecked = true;
                                    break;
                                case "state":
                                    Console.WriteLine("state " + count + " " +
                                        String.Concat(boxes.Select(x => x.IsChecked == true ? "1" : "0")));
                                    return;
                                case "duplicate": boxes[2].Content = names[0]; break;
                                case "rename": boxes[0].Content = "Upload"; break;
                                case "checked": boxes[0].IsChecked = true; break;
                                case "disable": boxes[0].IsEnabled = false; break;
                                case "move": boxes[0].Margin = new System.Windows.Thickness(9, 0, 0, 0); break;
                                case "couple": coupled = true; break;
                                case "replace":
                                    root.Children.Remove(boxes[0]);
                                    root.Children.Insert(2, new CheckBox { Content = names[0], Height = 24 });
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

    public static int Run()
    {
        var thread = new Thread(new ThreadStart(Create));
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        return 0;
    }
}
