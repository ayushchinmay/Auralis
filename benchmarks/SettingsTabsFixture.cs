// Blank independent WPF test application. Report page and event counts
// as numbers only. No desktop data or user profile is needed.
using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Threading;
using System.Windows.Interop;
using System.Runtime.InteropServices;

static class SettingsTabsFixture
{
    // An inactive desktop cannot capture the real mouse. Keep WPF
    // from immediately closing the submenu during opening. Nested
    // cases can hold all popups open. Leaves always use standard peers.
    sealed class PassiveHeading : MenuItem
    {
        bool opening;
        public bool keepOpen;
        public void DismissForTest()
        {
            opening = false;
            IsSubmenuOpen = false;
        }
        static PassiveHeading()
        {
            IsSubmenuOpenProperty.OverrideMetadata(typeof(PassiveHeading),
                new FrameworkPropertyMetadata(false,null,delegate(DependencyObject d, object value) {
                    var item = (PassiveHeading)d;
                    if ((bool)value) {
                        item.opening = true;
                        item.Dispatcher.BeginInvoke(new Action(() => item.opening = item.keepOpen));
                    }
                    return item.opening || (bool)value;
                }));
        }
    }
    [DllImport("user32.dll")] static extern IntPtr CreateMenu();
    [DllImport("user32.dll")] static extern IntPtr CreatePopupMenu();
    [DllImport("user32.dll")] static extern bool SetMenu(IntPtr handle, IntPtr menu);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool AppendMenu(
        IntPtr parent, uint flags, IntPtr child, string label);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool ModifyMenu(
        IntPtr parent, uint index, uint flags, IntPtr child, string label);

    static TabItem Page(string name, object content = null)
    {
        var tab = new TabItem { Header = name, Content = content };
        AutomationProperties.SetName(tab,name);
        return tab;
    }

    static TabControl Group(params TabItem[] pages)
    {
        var strip = new TabControl { Height = 210, Margin = new Thickness(8) };
        foreach (var item in pages) strip.Items.Add(item);
        strip.SelectedIndex = 0;
        return strip;
    }

    public static int Run(Application app, Window window, string mode, Func<bool> isolated)
    {
        var decoy = new Button { Content = "Buffer Size", Margin = new Thickness(8) };
        var edit = new TextBox { Text = "Synthetic value" };
        AutomationProperties.SetName(edit,"MIDI");
        var secret = new PasswordBox();
        AutomationProperties.SetName(secret,"Audio Devices");
        var general = new StackPanel();
        general.Children.Add(decoy);
        general.Children.Add(edit);
        general.Children.Add(secret);
        var display = Group(Page("Renderer"),Page("Colors"),Page("Colours"));
        var devices = Group(Page("Audio Devices"),Page("Audio Buffer Size"),Page("Mixer"));
        var slider = new Slider { Width = 180, Height = 30, Value = 5 };
        AutomationProperties.SetName(slider,"Sample Rate");
        var lazy = Page("Audio");
        var root = Group(Page("General",general), Page("Display",display), lazy, Page("Fonts"),
                         Page("Security",Group(Page("MIDI"))),Page("Hardware",slider));
        root.Height = 320;
        AutomationProperties.SetName(root,mode == "documents" ? "Open documents" : "Settings");
        var change = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(55) };
        change.Tick += delegate {
            if (!System.IO.File.Exists(System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"move.flag")))
                return;
            change.Stop();
            if (!isolated() || root.SelectedIndex != 2) return;
            var old = (TabItem)devices.Items[1];
            old.Header = "Routing";
            AutomationProperties.SetName(old,"Routing");
            AutomationProperties.SetName(slider,"Buffer Size");
            window.UpdateLayout();
            System.IO.File.WriteAllText(System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"moved.flag"),"");
        };
        change.Start();
        int selections = 0, actions = 0, outer = 0, inner = 0, security = 0, loaded = 0;
        Action report = delegate {
            int page = root.SelectedIndex + 1;
            if (page == 2) page = 20 + display.SelectedIndex + 1;
            if (page == 3 && lazy.Content != null) page = 30 + devices.SelectedIndex + 1;
            window.Title = "OCU tree " + String.Join(" ",page,selections,outer,inner,security,loaded,actions);
        };
        var host = window;
        if (mode.StartsWith("menu-",StringComparison.Ordinal)) {
            // Like a normal unowned main window, on the inactive desktop only.
            window.ShowInTaskbar = true;
            window.ShowActivated = true;
            string qualified = mode == "menu-qualified" ? "Program Options" :
                mode == "menu-uia-qualified" ? "Application Preferences" :
                mode == "menu-bar-qualified" ? "Application Settings" : null;
            host = new Window { Title = qualified != null ? qualified : mode == "menu-wrong" || mode == "menu-native-wrong" ? "Document Options" : mode.StartsWith("menu-nested",StringComparison.Ordinal) ? "Settings" : "Preferences",
                Width = 605, Height = 390, ShowInTaskbar = false, WindowStartupLocation = WindowStartupLocation.CenterOwner };
            int invoked = 0;
            bool scan = mode.StartsWith("menu-uia-scan",StringComparison.Ordinal);
            var decoyButton = new Button { Content = "Preferences" };
            if (mode.StartsWith("menu-uia",StringComparison.Ordinal)) {
                var content = new StackPanel();
                var menu = new Menu();
                TextBox example = null;
                var tools = new PassiveHeading { Header = "_Tools" };
                if (mode == "menu-uia-busy") {
                    tools.SubmenuOpened += delegate {
                        if (!isolated()) return;
                        string dir = AppDomain.CurrentDomain.BaseDirectory;
                        System.IO.File.WriteAllText(System.IO.Path.Combine(dir,"busy.flag"),"");
                        System.Threading.Thread.Sleep(1500);
                        System.IO.File.WriteAllText(System.IO.Path.Combine(dir,"released.flag"),"");
                    };
                }
                var editMenu = new PassiveHeading { Header = "_Edit" };
                var reset = new MenuItem { Header = "_Reset Application Settings" };
                var save = new MenuItem { Header = "Sa_ve As..." };
                var prefs = new MenuItem { Header = "_Preferences\u2026", IsCheckable = mode == "menu-uia-toggle" };
                if (qualified != null) prefs.Header = qualified + "...";
                var other = new MenuItem { Header = "Options..." };
                if (mode == "menu-uia-qualified-duplicate") other.Header = "Program Preferences";
                menu.Items.Add(editMenu);
                menu.Items.Add(tools);
                if (mode == "menu-uia-forms") {
                    var strip = new System.Windows.Forms.MenuStrip();
                    var winTools = new System.Windows.Forms.ToolStripMenuItem("&Tools");
                    // This provider exposes an unchecked toggle as an ordinary Invoke.
                    var hidden = new System.Windows.Forms.ToolStripMenuItem("&Preferences...") { CheckOnClick=true };
                    hidden.Click += delegate { ++actions; report(); };
                    winTools.DropDownOpened += delegate { ++actions; report(); };
                    winTools.DropDownItems.Add(hidden);
                    strip.Items.Add(winTools);
                    content.Children.Add(new System.Windows.Forms.Integration.WindowsFormsHost { Child = strip, Height = 34 });
                }
                PassiveHeading outerMenu = null;
                PassiveHeading empty = null;
                editMenu.Items.Add(save);
                tools.Items.Add(reset);
                if (mode.StartsWith("menu-uia-path", StringComparison.Ordinal)) {
                    bool miss = mode == "menu-uia-path-find-miss";
                    bool option = mode.StartsWith("menu-uia-path-option", StringComparison.Ordinal);
                    var view = new PassiveHeading { Header = "_View", keepOpen = !miss && mode != "menu-uia-path-find-budget" };
                    var appearance = new PassiveHeading { Header = "_Appearance", keepOpen = true };
                    var themes = new PassiveHeading { Header = "Color _Themes", keepOpen = true };
                    var night = new MenuItem { Header = option ? "_Dark Mode" : "Night Sky" };
                    bool purpose = mode.Contains("-intent-");
                    if (purpose) night.Header = "_Soft Wrap";
                    if (mode.EndsWith("-uncatalogued")) night.Header = "_Line Spacing";
                    if (mode.Contains("-alias-")) night.Header = "_Word Wrap";
                    if (mode.Contains("-wording-")) night.Header = "Show Phase-_Correlation Meter";
                    bool natural = mode.Contains("-edit-natural-");
                    if (natural) night.Header = "Show _Line Numbers";
                    if (mode.EndsWith("-natural-sidebar")) night.Header = "Show _Side Bar";
                    if (mode.Contains("-mark-") && !mode.EndsWith("-plain")) {
                        night.IsCheckable = true;
                        bool wrapping = mode.EndsWith("-wrap");
                        night.IsChecked = !wrapping;
                        if (mode.Contains("-edit-panel")) {
                            night.Header = "Show _Layers";
                            if (mode.EndsWith("-bare")) night.Header = "_Layers";
                            if (mode.EndsWith("-renamed-panel")) night.Header = "Show _Layers Pane";
                            if (mode.Contains("-custom-")) night.Header = "Show Spectrum _Analyzer Pane";
                            if (mode.Contains("-custom-group") || mode.EndsWith("-custom-outside")) {
                                if (!mode.EndsWith("-custom-outside"))
                                    themes.Header = mode.EndsWith("-show") ? "_Tool Windows" : "_Panels";
                                night.Header = mode.EndsWith("-show") ? "Show Spectrum _Analyzer" : "Spectrum _Analyzer";
                            }
                            night.IsChecked = false;
                            example = new TextBox { Text = "Layers", Visibility = Visibility.Collapsed };
                            example.IsVisibleChanged += delegate {
                                if (isolated()) System.IO.File.AppendAllText(System.IO.Path.Combine(
                                    AppDomain.CurrentDomain.BaseDirectory,"panel.txt"),example.IsVisible ? "1" : "0");
                            };
                            night.Checked += delegate { example.Visibility = Visibility.Visible; };
                            night.Unchecked += delegate { example.Visibility = Visibility.Collapsed; };
                        }
                        if (wrapping) {
                            night.Header = natural ? "_Soft Wrap" : "_Word Wrap";
                            if (mode.EndsWith("-renamed-wrap")) night.Header = "_Wrap Lines";
                            example = new TextBox {
                                Width = 190, Height = 120, IsReadOnly = true, FontSize = 16,
                                Text = "The editor should wrap this long sentence across several lines inside its narrow text area."
                            };
                            // Observe the actual layout separately from the checkmark.
                            Action measure = delegate {
                                example.UpdateLayout();
                                if (isolated()) System.IO.File.AppendAllText(System.IO.Path.Combine(
                                    AppDomain.CurrentDomain.BaseDirectory,"lines.txt"),example.LineCount + "\n");
                            };
                            example.Loaded += delegate { measure(); };
                            night.Checked += delegate { example.TextWrapping = TextWrapping.Wrap; measure(); };
                            night.Unchecked += delegate { example.TextWrapping = TextWrapping.NoWrap; measure(); };
                        }
                        if (mode.Contains("-mark-edit-")) {
                            string events = System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"mark-events.txt");
                            night.Unchecked += delegate { if (isolated()) System.IO.File.AppendAllText(events,"0"); };
                            night.Checked += delegate { if (isolated()) System.IO.File.AppendAllText(events,"1"); };
                        }
                        var flip = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(15) };
                        bool delayFlip = mode.EndsWith("-drift");
                        flip.Tick += delegate {
                            var dir = AppDomain.CurrentDomain.BaseDirectory;
                            if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(dir,"flip-check.flag"))) return;
                            if (delayFlip) {
                                delayFlip = false;
                                flip.Interval = TimeSpan.FromMilliseconds(300);
                                return;
                            }
                            flip.Stop();
                            if (mode.EndsWith("-alias-change")) night.Header = "_Soft Wrap";
                            if (mode.EndsWith("-wording-change")) night.Header = "Display Phase Correlation _Meter";
                            night.IsChecked = false;
                            System.IO.File.WriteAllText(System.IO.Path.Combine(dir,"flipped.flag"),"");
                        };
                        flip.Start();
                    }
                    var decoyItem = new MenuItem { Header = "Appearance" };
                    var toggle = new MenuItem { Header = "Grid Lines", IsCheckable = true };
                    foreach (var item in new[] { night, decoyItem, toggle })
                        item.Click += delegate { ++actions; report(); };
                    themes.Items.Add(night);
                    if (option && mode.EndsWith("-disabled")) night.IsEnabled = false;
                    if (option && mode.EndsWith("-duplicate")) {
                        decoyItem.Header = natural ? "_Line Numbers" : purpose ? "Wrap _Lines" : "Dark Mode";
                        if (mode.EndsWith("-alias-duplicate")) decoyItem.Header = "_Soft Wrap";
                        if (mode.EndsWith("-wording-duplicate")) decoyItem.Header = "Phase Correlation Meter";
                        if (mode.Contains("-panel-custom-")) decoyItem.Header = "Spectrum Analyzer Panel";
                        themes.Items.Add(decoyItem);
                    }
                    if (option && mode.EndsWith("-replace")) {
                        themes.SubmenuOpened += delegate {
                            var replace = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(15) };
                            replace.Tick += delegate {
                                var dir = AppDomain.CurrentDomain.BaseDirectory;
                                if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(dir,"swap.flag"))) return;
                                replace.Stop();
                                decoyItem.Header = night.Header;
                                themes.Items[0] = decoyItem;
                                window.UpdateLayout();
                                System.IO.File.WriteAllText(System.IO.Path.Combine(dir,"swapped.flag"),"");
                            };
                            replace.Start();
                        };
                    }
                    appearance.Items.Add(themes);
                    if (mode.Contains("-edit-dismiss-")) {
                        // Model an editor that closes every menu after a
                        // setting change, even on the inactive test desktop.
                        RoutedEventHandler dismiss = delegate {
                            themes.DismissForTest();
                            appearance.DismissForTest();
                            view.DismissForTest();
                            if (mode.EndsWith("-rebuilt")) {
                                themes.Items[0] = new MenuItem { Header = night.Header, IsCheckable = true,
                                                                 IsChecked = night.IsChecked };
                            }
                            window.UpdateLayout();
                        };
                        night.Checked += dismiss;
                        night.Unchecked += dismiss;
                    }
                    if (mode == "menu-uia-path-find-custom") themes.Header = "Wave _Palette";
                    if (!miss) view.Items.Add(appearance);
                    view.Items.Add(toggle);
                    if (mode == "menu-uia-path-find-leaf") {
                        decoyItem.Header = "Full Screen";
                        view.Items.Add(decoyItem);
                    }
                    if (!option && mode.EndsWith("-duplicate")) view.Items.Add(decoyItem);
                    if (mode.EndsWith("-moved") || mode.EndsWith("-back")) {
                        view.Header = "_Window";
                        appearance.Header = "_Layout";
                        if (mode.EndsWith("-back")) {
                            var deadEnd = new PassiveHeading { Header = "_View" };
                            var command = new MenuItem { Header = "_Full Screen" };
                            command.Click += delegate { ++actions; report(); };
                            deadEnd.Items.Add(command);
                            deadEnd.SubmenuOpened += delegate { outer |= 8; ++inner; report(); };
                            deadEnd.SubmenuClosed += delegate { outer &= ~8; report(); };
                            menu.Items.Add(deadEnd);
                        }
                    }
                    if (mode.Contains("-unknown")) {
                        view.Header = "_Studio";
                        if (mode.EndsWith("-crowded")) {
                            // The usual View menu still exists, but the requested
                            // tools moved to a different top-level branch.
                            var old = new PassiveHeading { Header = "_View" };
                            old.SubmenuOpened += (s,e) => {
                                if (e.OriginalSource == old) { outer |= 8; ++inner; report(); }
                            };
                            old.SubmenuClosed += (s,e) => {
                                if (e.OriginalSource == old) { outer &= ~8; report(); }
                            };
                            foreach (string caption in new[] { "Canvas", "Panels", "Windows" }) {
                                var group = new PassiveHeading { Header = caption };
                                var command = new MenuItem { Header = "Full Screen" };
                                command.Click += delegate { ++actions; report(); };
                                group.Items.Add(command);
                                group.SubmenuOpened += delegate { outer |= 16; ++inner; report(); };
                                group.SubmenuClosed += delegate { outer &= ~16; report(); };
                                old.Items.Add(group);
                            }
                            menu.Items.Add(old);
                        }
                        if (mode.EndsWith("-budget")) view.keepOpen = false;
                        appearance.Header = "Canvas _Styling";
                        if (option) themes.Header = "Pigment _Library";
                        // These share the exact same expandable WPF role. Neither
                        // disabled, checkable nor private branches may be visited.
                        foreach (string name in new[] { "Recent Projects", "Account", "PasswordManager", "Delete All",
                                                       "Release 1234", "Grid Options", "Turntable" }) {
                            var avoid = new PassiveHeading { Header = name, IsEnabled = name != "Turntable",
                                                             IsCheckable = name == "Grid Options" };
                            avoid.Items.Add(new MenuItem { Header = option ? "Dark Mode" : "Color Themes" });
                            avoid.SubmenuOpened += delegate { ++actions; report(); };
                            menu.Items.Add(avoid);
                        }
                    }
                    menu.Items.Add(view);
                    foreach (var item in new[] { view, appearance, themes }) {
                        var target = item;
                        int bit = item == view ? 1 : item == appearance ? 2 : 4;
                        target.SubmenuOpened += (sender, e) => {
                            if (e.OriginalSource != target) return;
                            outer |= bit;
                            ++inner;
                            report();
                        };
                        target.SubmenuClosed += (sender, e) => {
                            if (e.OriginalSource != target) return;
                            outer &= ~bit;
                            report();
                        };
                    }
                    if (mode.EndsWith("-voice") || mode.EndsWith("-back") || mode.EndsWith("-renamed") ||
                            mode.EndsWith("-crowded") || mode.Contains("-mark-edit-")) {
                        var dismissPath = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                        dismissPath.Tick += delegate {
                            if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(
                                AppDomain.CurrentDomain.BaseDirectory, "dismiss-path.flag"))) return;
                            dismissPath.Stop();
                            themes.DismissForTest();
                            appearance.DismissForTest();
                            view.DismissForTest();
                            if (mode.EndsWith("-renamed")) view.Header = "_Workshop";
                            window.UpdateLayout();
                        };
                        dismissPath.Start();
                    }
                    if (mode.EndsWith("-stale") || mode.EndsWith("-becomes-command") ||
                        mode.EndsWith("-becomes-toggle")) {
                        var rename = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(15) };
                        rename.Tick += delegate {
                            var folder = AppDomain.CurrentDomain.BaseDirectory;
                            if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(folder,"rename.flag"))) return;
                            rename.Stop();
                            // Keep the same MenuItem and caption. Only the role
                            // changes after the third expansion is proposed.
                            if (mode.EndsWith("-stale")) appearance.Header = "Something else";
                            else {
                                themes.Click += delegate { ++actions; report(); };
                                if (mode.EndsWith("-becomes-command")) themes.Items.Clear();
                                else themes.IsCheckable = true;
                                themes.UpdateLayout();
                            }
                            menu.UpdateLayout();
                            System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"renamed.flag"),"");
                        };
                        rename.Start();
                    }
                }
                else if (scan) {
                    menu.Items.Clear();
                    foreach (string label in new[] { "Recent Projects", "Password Manager", "Erase All",
                                                     "Grid Options", "Personal", "Turntable" }) {
                        var avoid = new PassiveHeading { Header=label, IsCheckable=label == "Grid Options",
                                                         IsEnabled=label != "Turntable" };
                        avoid.Items.Add(new MenuItem { Header="Application Preferences" });
                        avoid.SubmenuOpened += delegate { ++actions; report(); };
                        menu.Items.Add(avoid);
                    }
                    if (mode.EndsWith("-back") || mode.StartsWith("menu-uia-scan-return-",StringComparison.Ordinal)) {
                        empty = new PassiveHeading { Header="_Palette" };
                        empty.Items.Add(other); // bare Options is not permission to open a dialog
                        empty.Click += (sender, e) => { if (e.OriginalSource == empty) { ++actions; report(); } };
                        empty.SubmenuOpened += delegate { if (isolated()) System.IO.File.WriteAllText(
                            System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"visited.flag"),""); };
                        empty.SubmenuClosed += delegate { if (isolated()) System.IO.File.WriteAllText(
                            System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"returned.flag"),""); };
                        menu.Items.Add(empty);
                    }
                    bool hold = !mode.EndsWith("-budget") && !mode.EndsWith("-generic");
                    tools.keepOpen = hold;
                    tools.Header = mode.EndsWith("-known") ? "_Tools" : "_Studio";
                    menu.Items.Add(tools);
                    var workbench = new PassiveHeading { Header="_Workbench", keepOpen=hold };
                    outerMenu = workbench;
                    if (mode.EndsWith("-generic")) tools.Items.Add(other);
                    else {
                        tools.Items.Add(workbench);
                        prefs.Header = "Application _Preferences...";
                        workbench.Items.Add(prefs);
                        if (mode.EndsWith("-duplicate")) {
                            other.Header = "Program Options";
                            workbench.Items.Add(other);
                        }
                    }
                }
                else if (mode == "menu-uia-late") editMenu.Items.Add(prefs);
                else if (mode.StartsWith("menu-uia-deep",StringComparison.Ordinal)) {
                    // The inactive desktop cannot sustain WPF capture across two popups.
                    tools.keepOpen = mode != "menu-uia-deep-budget";
                    var branch = new PassiveHeading { Header = "_Options", keepOpen = tools.keepOpen };
                    tools.Items.Add(branch);
                    outerMenu = branch;
                    if (mode.StartsWith("menu-uia-deeper",StringComparison.Ordinal)) {
                        var innerMenu = new PassiveHeading { Header = "_Settings", keepOpen = true };
                        branch.Items.Add(innerMenu);
                        branch = innerMenu;
                    }
                    branch.Items.Add(prefs);
                    if (mode == "menu-uia-deep-duplicate") branch.Items.Add(other);
                }
                else if (mode != "menu-uia-missing") tools.Items.Add(prefs);
                if (mode == "menu-uia-duplicate" || mode == "menu-uia-qualified-duplicate") tools.Items.Add(other);
                if (mode == "menu-uia-disabled") prefs.IsEnabled = false;
                if (mode != "menu-uia-forms") content.Children.Add(menu);
                if (example != null) content.Children.Add(example);
                content.Children.Add(decoyButton);
                window.Content = content;
                foreach (var item in new[] { save, reset, other })
                    item.Click += delegate { ++actions; report(); };
                prefs.Click += delegate {
                    if (!isolated() || invoked >= (mode == "menu-uia-late" || mode == "menu-uia-scan-back" ? 3 : 1) ||
                        (mode != "menu-uia-scan" && mode != "menu-uia-scan-back" && mode != "menu-uia-scan-known" &&
                         mode != "menu-uia" && mode != "menu-uia-qualified" && mode != "menu-uia-deep" && mode != "menu-uia-deeper" && mode != "menu-uia-late" && mode != "menu-uia-voice" &&
                         mode != "menu-uia-sidebar" && mode != "menu-uia-sidebar-lettering" && mode != "menu-uia-sidebar-routing" &&
                         mode != "menu-uia-sidebar-routing-control-neutral" && mode != "menu-uia-sidebar-routing-control-neutral-duo" &&
                         mode != "menu-uia-sidebar-routing-control" && mode != "menu-uia-sidebar-routing-control-pair" &&
                         mode != "menu-uia-sidebar-routing-control-pair-aliases-read")) {
                        ++actions; report(); return;
                    }
                    ++invoked;
                    host.Owner = window;
                    host.ShowDialog();
                };
                if (mode == "menu-uia-late" || mode == "menu-uia-scan-back") {
                    var dismiss = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                    dismiss.Tick += delegate {
                        if (!host.IsVisible || !isolated() || invoked < 1 || invoked > 2) return;
                        string marker = System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"dismiss"+invoked+".flag");
                        if (!System.IO.File.Exists(marker)) return;
                        host.Hide();
                        if (scan) {
                            outerMenu.DismissForTest();
                            tools.DismissForTest();
                            if (invoked == 2) {
                                // An unqualified Options replaces the verified
                                // branch. The real command has moved elsewhere.
                                tools.keepOpen = false;
                                empty.keepOpen = true;
                                outerMenu.Items.Remove(prefs);
                                tools.Items.Remove(outerMenu);
                                empty.Items.Remove(other);
                                tools.Items.Add(other);
                                empty.Items.Add(prefs);
                                dismiss.Stop();
                            }
                        } else tools.IsSubmenuOpen = editMenu.IsSubmenuOpen = false;
                        if (!scan && invoked == 2) {
                            editMenu.Items.Remove(prefs);
                            tools.Items.Add(prefs);
                            dismiss.Stop();
                        }
                        window.UpdateLayout();
                        System.IO.File.WriteAllText(marker+".done","");
                    };
                    dismiss.Start();
                }
                if (mode == "menu-uia-stale" || mode == "menu-uia-deep-stale" || mode == "menu-uia-deeper-stale" ||
                    mode == "menu-uia-deeper-toggle" || mode == "menu-uia-scan-stale" || mode == "menu-uia-scan-toggle" ||
                    mode == "menu-uia-scan-return-command" || mode == "menu-uia-scan-return-toggle") {
                    var rename = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                    rename.Tick += delegate {
                        var folder = AppDomain.CurrentDomain.BaseDirectory;
                        if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(folder,"rename.flag"))) return;
                        rename.Stop();
                        if (mode == "menu-uia-scan-return-command") empty.Items.Clear();
                        else if (mode == "menu-uia-scan-return-toggle") empty.IsCheckable = true;
                        else if (mode == "menu-uia-deeper-stale" || mode == "menu-uia-scan-stale") outerMenu.Header = "Export";
                        else if (mode == "menu-uia-deeper-toggle" || mode == "menu-uia-scan-toggle") prefs.IsCheckable = true;
                        else prefs.Header = "Save As...";
                        menu.UpdateLayout();
                        System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"renamed.flag"),"");
                    };
                    rename.Start();
                }
            } else if (mode.StartsWith("menu-bar",StringComparison.Ordinal)) {
                var content = new StackPanel();
                var bar = new ToolBar();
                bool gear = mode.StartsWith("menu-bar-gear",StringComparison.Ordinal);
                System.Windows.Controls.Primitives.ButtonBase settings = new Button();
                if (mode == "menu-bar-gear-toggle") settings = new System.Windows.Controls.Primitives.ToggleButton();
                settings.Content = qualified ?? "Preferences";
                if (gear) {
                    settings.Width = 44;
                    settings.Height = 30;
                    settings.Content = mode == "menu-bar-gear-natural" ? "" : mode == "menu-bar-gear-label" ? "Save" : "\u2699";
                    if (mode == "menu-bar-gear-nested") {
                        AutomationProperties.SetName(settings, "\u2699");
                        settings.Content = new PasswordBox();
                    }
                    AutomationProperties.SetAutomationId(settings,mode == "menu-bar-gear-id" ? "SaveButton" : "PreferencesButton");
                    AutomationProperties.SetHelpText(settings,mode == "menu-bar-gear-conflict" ? "Open Settings" :
                        mode == "menu-bar-gear-extra" ? "Open Preferences and reset" :
                        mode == "menu-bar-gear-blank" ? "" : "Open application preferences\u2026");
                }
                if (mode == "menu-bar-qualified-stale" || mode == "menu-bar-gear-stale") {
                    // Keep runtime identity, geometry and canonical command
                    // unchanged while switching the full accessible name.
                    if (!gear) AutomationProperties.SetName(settings, "Program Preferences");
                    var rename = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                    rename.Tick += delegate {
                        var folder = AppDomain.CurrentDomain.BaseDirectory;
                        if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(folder,"rename.flag"))) return;
                        rename.Stop();
                        if (gear) AutomationProperties.SetHelpText(settings, "Open preferences");
                        else AutomationProperties.SetName(settings, "Application Preferences");
                        System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"renamed.flag"),"");
                    };
                    rename.Start();
                }
                bar.Items.Add(settings);
                content.Children.Add(bar);
                content.Children.Add(decoyButton);
                window.Content = content;
                if (mode == "menu-bar-duplicate" || mode == "menu-bar-gear-duplicate") {
                    var duplicate = new Button { Content = "Settings" };
                    duplicate.Click += delegate { ++actions; report(); };
                    bar.Items.Add(duplicate);
                }
                settings.Click += delegate {
                    if (!isolated() || invoked > 0 || (mode != "menu-bar" && mode != "menu-bar-qualified" && mode != "menu-bar-natural" &&
                            mode != "menu-bar-gear" && mode != "menu-bar-gear-natural")) {
                        ++actions; report(); return;
                    }
                    ++invoked;
                    host.Owner = window;
                    host.ShowDialog();
                };
            } else {
                window.Content = decoyButton;
            }
            window.SourceInitialized += delegate {
                if (mode.StartsWith("menu-bar",StringComparison.Ordinal) ||
                    mode.StartsWith("menu-uia",StringComparison.Ordinal)) return;
                var source = (HwndSource)PresentationSource.FromVisual(window);
                var tools = CreatePopupMenu();
                var editMenu = CreatePopupMenu();
                var bar = CreateMenu();
                bool custom = mode.StartsWith("menu-native-",StringComparison.Ordinal);
                bool nested = mode.StartsWith("menu-nested",StringComparison.Ordinal);
                bool deep = mode.StartsWith("menu-nested-deep",StringComparison.Ordinal);
                var category = nested ? CreatePopupMenu() : IntPtr.Zero;
                var innerMenu = deep ? CreatePopupMenu() : category;
                if (deep && !AppendMenu(category,mode == "menu-nested-deep-disabled" ? 0x13u : 0x10u,
                        innerMenu,mode == "menu-nested-deep-repeat" ? "&Preferences" : "&Options"))
                    throw new InvalidOperationException();
                if (custom) {
                    // The same command ID and handles survive an ancestor rename.
                    // The generic Options leaf must never be invoked.
                    category = CreatePopupMenu();
                    innerMenu = CreatePopupMenu();
                    var group = CreatePopupMenu();
                    if (!(AppendMenu(bar,0x10,editMenu,"&Studio") &&
                          AppendMenu(bar,0x10,tools,"&Tools") &&
                          AppendMenu(tools,0,new IntPtr(mode == "menu-native-collision" ? 100 : 101),
                                     mode == "menu-native-duplicate" ? "Settings..." : "Reset Settings") &&
                          AppendMenu(editMenu,0,new IntPtr(102),"Options...") &&
                          AppendMenu(editMenu,0x10,category,"&Workbench") &&
                          AppendMenu(category,mode == "menu-native-disabled" ? 0x13u : 0x10u,
                                     innerMenu,mode == "menu-native-private" ? "Recent Projects" : "Layout") &&
                          AppendMenu(innerMenu,0x10,group,"Tuning") &&
                          AppendMenu(group,mode == "menu-native-checked" ? 8u : 0u,new IntPtr(100),
                                     mode == "menu-native-generic" ? "Preferences..." : "Application &Preferences\u2026\tCtrl+,") &&
                          SetMenu(source.Handle,bar))) throw new InvalidOperationException();
                } else if (!(AppendMenu(bar,0x10,editMenu,nested ? "&File" : "&Edit") && AppendMenu(bar,0x10,tools,"&Tools") &&
                      AppendMenu(tools,0,new IntPtr(mode == "menu-collision" ? 100 : 101),"Reset Settings") &&
                      AppendMenu(editMenu,0,new IntPtr(102),"Save") &&
                      (nested ? AppendMenu(editMenu,mode == "menu-nested-disabled" ? 0x13u : 0x10u,category,"&Preferences") &&
                          AppendMenu(innerMenu,0,new IntPtr(100),"&Settings...") &&
                          (mode != "menu-nested-deep-duplicate" || AppendMenu(category,0,new IntPtr(104),"Preferences...")) &&
                          (mode != "menu-nested-duplicate" || AppendMenu(tools,0,new IntPtr(103),"Options...")) :
                          AppendMenu(editMenu,mode == "menu-toggle" ? 8u : 0u,new IntPtr(100),
                              qualified == null ? "&Preferences\u2026\tCtrl+," : "Program &Options\u2026\tCtrl+,")) &&
                      (mode != "menu-duplicate" || AppendMenu(tools,0,new IntPtr(103),"Options...")) &&
                      SetMenu(source.Handle,bar))) throw new InvalidOperationException();
                if (mode == "menu-stale" || mode == "menu-nested-stale" || mode == "menu-nested-deep-stale" ||
                    mode == "menu-native-stale") {
                    var rename = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(25) };
                    rename.Tick += delegate {
                        var folder = AppDomain.CurrentDomain.BaseDirectory;
                        if (!isolated() || !System.IO.File.Exists(System.IO.Path.Combine(folder,"rename.flag"))) return;
                        rename.Stop();
                        if (custom ? ModifyMenu(category,0,0x410,innerMenu,"Palette") :
                            deep ? ModifyMenu(category,0,0x410,innerMenu,"Settings") :
                            nested ? ModifyMenu(editMenu,1,0x410,category,"Document") :
                            ModifyMenu(editMenu,1,0x400,new IntPtr(100),"Save As..."))
                            System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"renamed.flag"),"");
                    };
                    rename.Start();
                }
                source.AddHook(delegate(IntPtr h, int msg, IntPtr w, IntPtr l, ref bool handled) {
                    if (msg != 0x111) return IntPtr.Zero;
                    handled = true;
                    if (!isolated() || invoked > 0 || w.ToInt64() != 100 || l != IntPtr.Zero ||
                        (mode != "menu-native-page" && mode != "menu-native-dialog" && mode != "menu-native-natural" &&
                         mode != "menu-native-wrong" && mode != "menu-qualified" && mode != "menu-nested" &&
                         mode != "menu-nested-deep" && mode != "menu-pages" && mode != "menu-path" &&
                         mode != "menu-ai" && mode != "menu-wrong" && mode != "menu-natural")) {
                        ++actions; report(); return IntPtr.Zero;
                    }
                    ++invoked;
                    host.Owner = window;
                    host.ShowDialog();
                    return IntPtr.Zero;
                });
            };
            decoyButton.Click += delegate { ++actions; report(); };
            window.Loaded += delegate { report(); };
        }
        if (mode == "menu-path") {
            var tree = new TreeView { Height = 320 };
            AutomationProperties.SetName(tree,"Settings");
            var displayNode = new TreeViewItem { Header = "Display" };
            var colors = new TreeViewItem { Header = "Colors" };
            displayNode.Items.Add(colors);
            var printer = new TreeViewItem { Header = "Printer" };
            printer.Items.Add(new TreeViewItem { Header = "Colors" });
            var overview = new TreeViewItem { Header = "Overview" };
            tree.Items.Add(overview);
            tree.Items.Add(printer);
            tree.Items.Add(displayNode);
            host.Loaded += delegate {
                overview.IsSelected = true;
                tree.UpdateLayout();
                tree.SelectedItemChanged += delegate {
                    // WPF selects Display while expanding it, then Colors.
                    if (tree.SelectedItem != (selections == 0 ? displayNode : colors)) ++actions;
                    if (tree.SelectedItem == colors) ++inner;
                    ++selections;
                    report();
                };
            };
            displayNode.Expanded += delegate { ++outer; report(); };
            printer.Expanded += delegate { ++actions; report(); };
            host.Content = tree;
            return app.Run(window);
        }
        if (mode.Contains("sidebar")) return Sidebar(app,window,host,mode,isolated);
        if (mode == "standalone") {
            // This unowned window already exposes settings. Opening a
            // similarly labeled command would leave the correct surface.
            window.ShowInTaskbar = true;
            var existing = new StackPanel();
            var shortcut = new Button { Content = "Preferences" };
            shortcut.Click += delegate { ++actions; report(); };
            var toolbar = new ToolBar();
            toolbar.Items.Add(shortcut);
            existing.Children.Add(toolbar);
            existing.Children.Add(root);
            window.Content = existing;
        } else host.Content = root;
        bool initialized = false;
        host.Loaded += delegate {
            if (initialized) return;
            initialized = true;
            root.UpdateLayout();
            decoy.Click += delegate { ++actions; report(); };
            edit.TextChanged += delegate { ++actions; report(); };
            secret.PasswordChanged += delegate { ++actions; report(); };
            slider.ValueChanged += delegate { ++actions; report(); };
            root.SelectionChanged += delegate(object sender, SelectionChangedEventArgs e) {
                ++selections;
                if (e.OriginalSource == root) {
                    ++outer;
                    if (root.SelectedIndex == 4) ++security;
                    if (root.SelectedIndex == 2 && lazy.Content == null) {
                        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(95) };
                        timer.Tick += delegate {
                            timer.Stop();
                            lazy.Content = devices;
                            ++loaded;
                            report();
                        };
                        timer.Start();
                    }
                } else ++inner;
                report();
            };
            report();
        };
        return app.Run(window);
    }

    static int Sidebar(Application app, Window window, Window host, string mode, Func<bool> isolated)
    {
        int selections = 0, outer = 0, inner = 0, privatePages = 0, loads = 0, changes = 0;
        var frame = new DockPanel { Margin = new Thickness(10) };
        var list = new ListBox { Width = 138, FontSize = 16 };
        VirtualizingPanel.SetIsVirtualizing(list,false);
        AutomationProperties.SetName(list,mode == "sidebar-values" ? "Output devices" : "Settings categories");
        var pane = new GroupBox { Margin = new Thickness(10) };
        var audio = Group(Page("Audio Devices"),Page("Audio Buffer Size"),Page("Mixer"));
        bool routing = mode.Contains("sidebar-routing");
        var output = new ComboBox { Width = 190, Margin = new Thickness(8) };
        var input = new ComboBox { Width = 190, Margin = new Thickness(8) };
        var button = new Button { Content = "Output device" };
        var protectedEdit = new PasswordBox();
        var player = new StackPanel();
        var devices = new StackPanel();
        if (routing) {
            bool exact = mode.Contains("routing-control");
            bool aliases = mode.Contains("-aliases");
            if (exact) button.Content = "Playback offset";
            foreach (var device in new[] { output, input }) {
                device.Items.Add("Synthetic value");
                device.Items.Add("Unused");
                device.SelectedIndex = 0;
                AutomationProperties.SetName(device,device == output ? (exact ? "Playback offset" : "Output device") : "Recording device");
            }
            if (mode.Contains("-neutral")) {
                AutomationProperties.SetName(output,"Lookahead");
                button.Content = "Lookahead";
            }
            if (aliases) {
                AutomationProperties.SetName(output,"Audio buffer length");
                button.Content = "Buffer size";
            }
            audio = Group(Page("General"), Page("Recording",input), Page("Security"), Page("Playback",player));
            if (mode.EndsWith("-replay")) {
                devices.Children.Add(output);
                audio.Items.Add(Page("Devices",devices));
            }
            bool loading = mode.Contains("-loading");
            if (loading) {
                player.Children.Add(new ProgressBar { Height = 16, Width = 160, IsIndeterminate = true });
                if (mode.EndsWith("-stuck")) player.Children.Add(output);
            }
            var delay = new DispatcherTimer {
                Interval = TimeSpan.FromMilliseconds(loading ? 830 : mode.EndsWith("-late") ? 290 : 125)
            };
            delay.Tick += delegate {
                delay.Stop();
                if (!isolated() || audio.SelectedIndex != 3 || mode.EndsWith("-stuck")) return;
                if (loading && player.Children.Count == 1 && player.Children[0] is ProgressBar)
                    player.Children.RemoveAt(0);
                if (player.Children.Count != 0) return;
                player.Children.Add(button);
                AutomationProperties.SetName(protectedEdit,aliases ? "Sample rate" : exact ? "Playback offset" : "Audio output");
                if (mode.Contains("-neutral")) AutomationProperties.SetName(protectedEdit,"Lookahead");
                player.Children.Add(protectedEdit);
                if (mode.Contains("-rows")) {
                    // The provider exposes one flat group of caption/selector pairs.
                    var rows = new StackPanel();
                    var first = new Slider { Height = 24, Width = 180, Maximum = 192, Value = 48 };
                    first.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                    rows.Children.Add(new TextBlock { Text = aliases ? "Sampling frequency (kHz):" : "Playback volume (dB):", Height = 19 });
                    rows.Children.Add(first);
                    var label = new TextBlock { Text = aliases ? "Audio buffer length (samples):" : "Playback offset (ms):", Height = 19 };
                    if (mode.Contains("-overlap")) label.Margin = new Thickness(0,-12,0,0);
                    rows.Children.Add(label);
                    if (aliases) {
                        var second = new Slider { Height = 24, Width = 180, Maximum = 4096, Value = 256 };
                        second.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                        rows.Children.Add(second);
                    } else {
                        AutomationProperties.SetName(output,"");
                        rows.Children.Add(output);
                    }
                    if (mode.EndsWith("-duplicate") || mode.Contains("-edit")) {
                        rows.Children.Add(new TextBlock { Text = "Playback offset", Height = 19 });
                        if (mode.Contains("-edit")) rows.Children.Add(new PasswordBox { Height = 22 });
                        else rows.Children.Add(new Slider { Height = 22 });
                    }
                    player.Children.Add(new GroupBox { Content = rows });
                    return;
                }
                if (mode.EndsWith("-read")) {
                    var buffer = new Slider { Height = 24, Width = 180, Maximum = 4096, Value = 256 };
                    buffer.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                    AutomationProperties.SetName(buffer,"Audio buffer length (samples)");
                    player.Children.Add(buffer);
                } else if (mode.Contains("-selector")) {
                    var row = new StackPanel();
                    row.Children.Add(new TextBlock { Text = aliases ? "Audio buffer length (samples):" : "Playback offset (ms):", Height = 19 });
                    if (mode.EndsWith("-toggle") || mode.EndsWith("-radio")) {
                        var toggle = mode.EndsWith("-toggle") ?
                            (System.Windows.Controls.Primitives.ToggleButton)new CheckBox() : new RadioButton();
                        toggle.Width = 30;
                        toggle.Height = 18;
                        toggle.Click += delegate { ++changes; window.Title = "changed"; };
                        row.Children.Add(toggle);
                    } else {
                        AutomationProperties.SetName(output,mode.EndsWith("-conflict") ? "Unrelated" : "");
                        output.IsEditable = mode.EndsWith("-editable");
                        row.Children.Add(output);
                    }
                    if (mode.EndsWith("-crowded")) row.Children.Add(new RadioButton());
                    player.Children.Add(new GroupBox { Content = row });
                } else if (mode.Contains("-caption")) {
                    var level = new Slider { Height = 24, Width = 210, Value = 3 };
                    level.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                    var row = new StackPanel();
                    var caption = new TextBlock { Text = "Playback offset (ms):", Height = 19 };
                    if (mode.EndsWith("-unit")) AutomationProperties.SetName(level,"Playback offset (ms)");
                    else if (mode.EndsWith("-extra")) AutomationProperties.SetName(level,"Playback offset (ms) reset");
                    else row.Children.Add(caption);
                    row.Children.Add(level);
                    if (mode.EndsWith("-crowded")) row.Children.Add(new Slider { Height = 22 });
                    player.Children.Add(new GroupBox { Content = row });
                    if (mode.EndsWith("-duplicate")) player.Children.Add(output);
                } else if (mode != "sidebar-routing-missing" && !mode.EndsWith("-replay"))
                    player.Children.Add(output);
                if ((mode.Contains("-pair") || mode.Contains("-duo")) && !mode.EndsWith("-split") && !mode.EndsWith("-pair-direct")) {
                    var volume = new Slider { Height = 24, Width = 180, Maximum = mode.Contains("-aliases-") ? 192 : 10,
                                              Value = mode.EndsWith("-read") || mode.EndsWith("-unreadable") ? 48 : 4 };
                    volume.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                    AutomationProperties.SetName(volume,mode.Contains("-duo") ? "Threshold (dB)" : aliases ? "Sampling frequency (kHz):" : "Playback volume (dB)");
                    player.Children.Add(volume);
                }
                if (mode.EndsWith("-duo-duplicate") || mode.EndsWith("-aliases-duplicate") || mode.EndsWith("-pair-duplicate") || mode == "sidebar-routing-duplicate" || mode == "sidebar-routing-control-duplicate" || mode == "sidebar-routing-control-tree-duplicate") {
                    var other = new Slider { Height = 28, Width = 110 };
                    AutomationProperties.SetName(other,mode.Contains("-duo") ? "Threshold" : aliases ? "Buffer size" : exact ? "Playback offset" : "Playback device");
                    player.Children.Add(other);
                }
            };
            audio.SelectionChanged += delegate {
                if (audio.SelectedIndex == 2) ++privatePages;
                if (audio.SelectedIndex == 3) delay.Start();
            };
        }
        var display = Group(Page("Renderer"),Page("Colors"),Page("Colours"));
        var slider = new Slider { Width = 180, Height = 32, Value = 15 };
        AutomationProperties.SetName(slider,"Sample Rate");
        var move = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(45) };
        move.Tick += delegate {
            var folder = AppDomain.CurrentDomain.BaseDirectory;
            if (!System.IO.File.Exists(System.IO.Path.Combine(folder,"move.flag"))) return;
            move.Stop();
            if (!isolated()) return;
            if (mode.EndsWith("-read") && list.SelectedIndex == 2 && audio.SelectedIndex == 3) {
                var replacement = new Slider { Height = 24, Width = 180, Maximum = 4096, Value = 512 };
                replacement.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                if (mode.Contains("-rows")) {
                    var rows = (StackPanel)((GroupBox)player.Children[2]).Content;
                    rows.Children.RemoveAt(3);
                    rows.Children.Insert(3,replacement);
                } else {
                    AutomationProperties.SetName(replacement,"Audio buffer length (samples)");
                    player.Children.RemoveAt(2);
                    player.Children.Insert(2,replacement);
                }
            } else if (mode.EndsWith("-replay") && list.SelectedIndex == 2 && audio.SelectedIndex == 1) {
                devices.Children.Remove(output);
                player.Children.Add(output);
            } else if (mode == "sidebar-routing-stale" && list.SelectedIndex == 2) {
                var tab = (TabItem)audio.Items[3];
                tab.Header = "Security";
                AutomationProperties.SetName(tab,"Security");
            } else if (mode == "sidebar-stale" && list.SelectedIndex == 0) {
                var row = (ListBoxItem)list.Items[2];
                row.Content = "Security";
                AutomationProperties.SetName(row,"Security");
            } else {
                if (list.SelectedIndex != 2) return;
                var old = (TabItem)audio.Items[1];
                old.Header = "Routing";
                AutomationProperties.SetName(old,"Routing");
                AutomationProperties.SetName(slider,"Buffer Size");
            }
            host.UpdateLayout();
            System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"moved.flag"),"");
        };
        move.Start();
        var titles = new[] { "General","Display","Audio","Fonts","Security","Hardware" };
        if (routing) titles[5] = "Appearance";
        if (mode.Contains("sidebar-lettering")) {
            titles[1] = "Appearance";
            titles[3] = "Printing";
            var fields = new StackPanel();
            var command = new Button { Content = "Font Size" };
            command.Click += delegate { ++changes; window.Title = "changed"; };
            fields.Children.Add(command);
            var secret = new PasswordBox();
            AutomationProperties.SetName(secret,"Font Size");
            secret.PasswordChanged += delegate { ++changes; window.Title = "changed"; };
            fields.Children.Add(secret);
            if (!mode.EndsWith("-missing")) {
                foreach (var label in mode.EndsWith("-duplicate") ?
                         new[]{"Text Size (px)", "Font Size"} : new[]{"Text Size (px)"}) {
                    var size = new Slider { Width = 180, Height = 26, Minimum = 8, Maximum = 60, Value = 14 };
                    AutomationProperties.SetName(size,label);
                    size.ValueChanged += delegate { ++changes; window.Title = "changed"; };
                    fields.Children.Add(size);
                }
            }
            display = Group(Page("General"), Page("Fonts",fields), Page("Font Size"));
        }
        if (mode.StartsWith("sidebar-graphics",StringComparison.Ordinal)) {
            titles[2] = "Graphics";
            var render = new StackPanel();
            foreach (var caption in new[] { "GPU acceleration", "V-Sync" }) {
                var toggle = new CheckBox { Content = caption, Height = 26 };
                toggle.Checked += delegate { ++changes; window.Title = "changed"; };
                render.Children.Add(toggle);
            }
            var rate = new Slider { Width = 160, Height = 26 };
            AutomationProperties.SetName(rate,"Frames per second (fps)");
            rate.ValueChanged += delegate { ++changes; window.Title = "changed"; };
            render.Children.Add(rate);
            var decoyField = new PasswordBox();
            AutomationProperties.SetName(decoyField,"Hardware acceleration");
            decoyField.PasswordChanged += delegate { ++changes; window.Title = "changed"; };
            render.Children.Add(decoyField);
            if (mode.EndsWith("-duplicate"))
                render.Children.Add(new CheckBox { Content = "Hardware graphics acceleration" });
            audio = Group(Page("General"), Page("Security"), Page("Renderer",render));
        }
        bool dedicated = mode.Contains("-dedicated-");
        if (dedicated) titles[5] = mode.EndsWith("-input") ? "Recording" : "Playback";
        bool direct = mode.EndsWith("-pair-direct");
        bool partialPage = mode.EndsWith("-pair-partial");
        if (direct || partialPage) titles[5] = "Playback";
        foreach (string name in titles) {
            var item = new ListBoxItem { Content = name };
            AutomationProperties.SetName(item,name);
            if (mode == "sidebar-toggle" && name == "Audio") item.Content = new CheckBox { Content = name };
            list.Items.Add(item);
        }
        list.SelectedIndex = 0;
        if (mode == "sidebar-multiple") list.SelectionMode = SelectionMode.Multiple;
        var start = new StackPanel();
        if (mode.Contains("-pair") || mode.Contains("-duo")) {
            var partial = new Slider { Height = 24, Width = 180, Value = 2 };
            AutomationProperties.SetName(partial,mode.Contains("-duo") ? "Threshold" : "Playback volume");
            partial.ValueChanged += delegate { ++changes; window.Title = "changed"; };
            start.Children.Add(partial);
        }
        var decoy = new Button { Content = "Buffer Size" };
        start.Children.Add(decoy);
        var password = new PasswordBox();
        AutomationProperties.SetName(password,"Audio Devices");
        start.Children.Add(password);
        if (host == window) {
            window.ShowInTaskbar = true;
            if (mode == "sidebar") {
                var bar = new ToolBar();
                var shortcut = new Button { Content = "Preferences" };
                shortcut.Click += delegate { ++changes; };
                bar.Items.Add(shortcut);
                DockPanel.SetDock(bar,Dock.Top);
                frame.Children.Add(bar);
            }
        }
        if (mode.Contains("-tree")) {
            // Feed the same independent page observer from a real WPF tree.
            var categories = new TreeView { Width = 155, FontSize = 14 };
            VirtualizingPanel.SetIsVirtualizing(categories,false);
            AutomationProperties.SetName(categories,mode.EndsWith("-values") ? "Output devices" : "Settings categories");
            var sound = new TreeViewItem { Header = "Multimedia", IsExpanded = true };
            for (int i = 0; i < titles.Length; ++i) {
                var row = new TreeViewItem { Header = titles[i], Tag = i };
                if (i == 2) {
                    if (mode.EndsWith("-toggle")) row.Header = new CheckBox { Content = titles[i] };
                    sound.Items.Add(row);
                    categories.Items.Add(sound);
                } else categories.Items.Add(row);
            }
            host.Loaded += delegate {
                ((TreeViewItem)categories.Items[0]).IsSelected = true;
                categories.UpdateLayout();
                categories.SelectedItemChanged += delegate {
                    var row = categories.SelectedItem as TreeViewItem;
                    if (row == null || !(row.Tag is int)) { ++changes; return; }
                    list.SelectedIndex = (int)row.Tag;
                };
            };
            frame.Children.Add(categories);
        } else frame.Children.Add(list);
        frame.Children.Add(pane);
        host.Content = frame;
        Action report = delegate {
            int page = list.SelectedIndex+1;
            if (page == 2) page = 21 + display.SelectedIndex;
            if (page == 3 && pane.Content == audio) page = 31 + audio.SelectedIndex;
            window.Title = "OCU tree " + String.Join(" ",page,selections,outer,inner,privatePages,loads,changes);
        };
        // Swap the complete pair between the dedicated Playback page
        // and the related Audio tab. A section title alone is not proof.
        var playback = new StackPanel();
        if (dedicated) {
            var choice = new ComboBox { Width = 180, Height = 24 };
            AutomationProperties.SetName(choice,mode.EndsWith("-input") ? "Recording device" :
                mode.EndsWith("-miss") ? "Other" : "Playback device");
            choice.DropDownOpened += delegate { ++changes; report(); };
            playback.Children.Add(choice);
        }
        if (direct || partialPage) {
            foreach (string label in new[] { "Playback volume", "Playback offset" }) {
                if (partialPage && label == "Playback offset") continue;
                var level = new Slider { Height = 24, Width = 190, Value = 5 };
                AutomationProperties.SetName(level,label);
                level.ValueChanged += delegate { ++changes; report(); };
                playback.Children.Add(level);
            }
        }
        Action show = delegate {
            int n = list.SelectedIndex;
            pane.Header = mode.EndsWith("-wrong") ? "Unrelated" : titles[n];
            AutomationProperties.SetName(pane,(string)pane.Header);
            pane.Content = new object[] { start, display, audio, null, Group(Page("MIDI")), slider }[n];
            if ((direct || partialPage || dedicated) && n == 5) pane.Content = playback;
            report();
        };
        show();
        list.SelectionChanged += delegate {
            ++selections; ++outer;
            if (list.SelectedIndex == 4) ++privatePages;
            if (list.SelectedIndex != 2 || loads > 0) { show(); return; }
            report();
            var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(170) };
            timer.Tick += delegate {
                timer.Stop();
                if (!isolated() || list.SelectedIndex != 2 || mode == "sidebar-stalled") return;
                ++loads; show();
            };
            timer.Start();
        };
        foreach (var tabs in new[] { audio, display })
            tabs.SelectionChanged += delegate { ++selections; ++inner; report(); };
        decoy.Click += delegate { ++changes; report(); };
        slider.ValueChanged += delegate { ++changes; report(); };
        button.Click += delegate { ++changes; report(); };
        protectedEdit.PasswordChanged += delegate { ++changes; report(); };
        foreach (var device in new[] { input, output }) {
            device.SelectionChanged += delegate { ++changes; report(); };
            device.DropDownOpened += delegate { ++changes; report(); };
        }
        password.PasswordChanged += delegate { ++changes; report(); };
        host.Loaded += delegate { report(); };
        return app.Run(window);
    }
}
