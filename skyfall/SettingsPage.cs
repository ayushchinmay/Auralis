// One catalog destination. An explicit route may follow one exact
// navigation link from a verified parent. Never modify a preference.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.AccessControl;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;
using Windows.Foundation;
using Windows.System;

static class SettingsPage
{
    const string Family = "windows.immersivecontrolpanel_cw5n1h2txyewy";
    const string DelegateId = "{4ed3a719-cea8-4bd9-910d-e252f997afc2}";
    [StructLayout(LayoutKind.Sequential)]
    struct InputInfo { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref InputInfo info);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out int pid);
    [DllImport("kernel32.dll")] static extern SafeProcessHandle OpenProcess(uint access,bool inherit,int pid);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int GetPackageFamilyName(SafeProcessHandle process,ref uint size,StringBuilder family);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]
    static extern bool QueryFullProcessImageName(SafeProcessHandle process,uint flags,StringBuilder path,ref uint size);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]
    static extern uint GetSystemWindowsDirectory(StringBuilder directory,uint size);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int GetPackagePathByFullName(string name,ref uint size,StringBuilder path);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int PackageFamilyNameFromFullName(string name,ref uint size,StringBuilder family);

    static string WindowsFolder()
    {
        var path = new StringBuilder(512);
        uint count = GetSystemWindowsDirectory(path,(uint)path.Capacity);
        if (count == 0 || count >= path.Capacity) throw new InvalidOperationException();
        return path.ToString();
    }

    static bool Installed(string package,string folder)
    {
        if (String.IsNullOrEmpty(package) || package.Length > 256) return false;
        var buffer = new StringBuilder(512);
        uint size = (uint)buffer.Capacity;
        if (PackageFamilyNameFromFullName(package,ref size,buffer) != 0 || buffer.ToString() != Family)
            return false;
        size = (uint)buffer.Capacity;
        return GetPackagePathByFullName(package,ref size,buffer) == 0 &&
               String.Equals(buffer.ToString(),folder,StringComparison.OrdinalIgnoreCase) &&
               File.Exists(Path.Combine(folder,"SystemSettings.exe"));
    }

    static bool NoOverrides(RegistryView view)
    {
        const string choice = @"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\ms-settings\";
        using (var user = RegistryKey.OpenBaseKey(RegistryHive.CurrentUser,view)) {
            foreach (string key in new[] { @"Software\Classes\ms-settings",
                @"Software\Classes\CLSID\" + DelegateId,choice + "UserChoice",choice + "UserChoiceLatest" }) {
                using (var entry = user.OpenSubKey(key,false))
                    if (entry != null) return false;
            }
        }
        return true;
    }

    static object Raw(RegistryKey key,string name)
    {
        return key.GetValue(name,null,RegistryValueOptions.DoNotExpandEnvironmentNames);
    }

    // Windows delegates this reserved protocol to a system component. A
    // package-specific protocol query alone rejects that arrangement. Pin
    // both the machine registration and its effective read-only view.
    static bool Registered(RegistryKey classes,string windows)
    {
        using (var scheme = classes.OpenSubKey("ms-settings",false))
        using (var shell = scheme.OpenSubKey("shell",false))
        using (var open = shell.OpenSubKey("open",false))
        using (var command = open.OpenSubKey("command",false))
        using (var server = classes.OpenSubKey(@"CLSID\" + DelegateId + @"\InProcServer32",false)) {
            string dll = Path.Combine(windows,@"System32\windows.system.launcher.dll");
            return Raw(scheme,"URL Protocol") != null &&
                (Raw(shell,"") == null || (string)Raw(shell,"") == "open") &&
                (string)Raw(open,"ContractId") == "Windows.Protocol" &&
                (string)Raw(open,"ActivatableClassId") == "microsoft.windows.immersivecontrolpanel" &&
                Raw(command,"") == null && String.Equals((string)Raw(command,"DelegateExecute"),
                    DelegateId,StringComparison.OrdinalIgnoreCase) &&
                String.Equals((string)Raw(server,""),dll,StringComparison.OrdinalIgnoreCase) &&
                File.Exists(dll) && Installed((string)Raw(open,"PackageId"),Path.Combine(windows,"ImmersiveControlPanel"));
        }
    }

    static bool TrustedHandler()
    {
        if (!Environment.Is64BitProcess || !NoOverrides(RegistryView.Registry64) ||
            !NoOverrides(RegistryView.Registry32)) return false;
        string windows = WindowsFolder();
        using (var machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine,RegistryView.Registry64))
        using (var classes = machine.OpenSubKey(@"Software\Classes",false))
        using (var effective = RegistryKey.OpenBaseKey(RegistryHive.ClassesRoot,RegistryView.Registry64))
            return Registered(classes,windows) && Registered(effective,windows);
    }

    static bool Allowed(string requested)
    {
        var pages = new HashSet<string>(StringComparer.Ordinal);
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("settings.pages")) {
            if (stream == null || stream.Length == 0 || stream.Length > 32768) return false;
            using (var reader = new StreamReader(stream,Encoding.ASCII,false)) {
                string line;
                while ((line = reader.ReadLine()) != null)
                    if (!Regex.IsMatch(line,@"\Ams-settings:[a-z0-9-]{0,80}\z") || !pages.Add(line))
                        return false;
            }
        }
        return pages.Contains(requested);
    }

    static T Result<T>(IAsyncOperation<T> operation, int timeout)
    {
        var timer = Stopwatch.StartNew();
        while (operation.Status == AsyncStatus.Started) {
            if (timer.ElapsedMilliseconds >= timeout) {
                operation.Cancel();
                throw new TimeoutException();
            }
            Thread.Sleep(10);
        }
        return operation.GetResults();
    }

    static bool Supported(Uri page)
    {
        return TrustedHandler() && Result(Launcher.QueryUriSupportAsync(page,LaunchQuerySupportType.Uri),1800)
            == LaunchQuerySupportStatus.Available;
    }

    static bool SameInput(uint tick)
    {
        var info = new InputInfo { size = (uint)Marshal.SizeOf(typeof(InputInfo)) };
        return GetLastInputInfo(ref info) && info.tick == tick;
    }

    static bool Approved(string line,out uint tick)
    {
        tick = 0;
        if (line == null || !Regex.IsMatch(line,@"\Ago [0-9]{1,10} [1-9][0-9]{0,18}\z")) return false;
        string[] fields = line.Split(' ');
        long hwnd;
        if (!uint.TryParse(fields[1],out tick) || !long.TryParse(fields[2],out hwnd)) return false;
        var window = new IntPtr(hwnd);
        return IsWindowVisible(window) && !IsIconic(window) && GetForegroundWindow() == window && SameInput(tick);
    }

    // The .NET Framework wrapper predates UIA_HeadingLevelPropertyId.
    // Project just the read-only UIAutomationClient.h calls needed to test
    // for a unique, visible level-one heading. A matching link, card,
    // navigation entry or ordinary text block cannot verify a destination.
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee")]
    interface IAutomation {
        void _VtblGap1_3();
        IElement ElementFromHandle(IntPtr window);
        void _VtblGap2_16();
        ICondition CreatePropertyCondition(int id,[MarshalAs(UnmanagedType.Struct)] object value);
        void _VtblGap3_1();
        ICondition CreateAndCondition(ICondition a,ICondition b);
    }
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("352ffba8-0973-437c-a61f-f64cafd81df9")]
    interface ICondition {}
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("d22108aa-8ac5-49a5-837b-37bbb3d7591e")]
    interface IElement {
        void _VtblGap1_1();
        [return: MarshalAs(UnmanagedType.SafeArray,SafeArraySubType=VarEnum.VT_I4)]
        int[] GetRuntimeId();
        void _VtblGap2_1();
        IElements FindAll(int scope,ICondition condition);
    }
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("14314595-b4bc-4055-95f2-58f2e42c9855")]
    interface IElements {
        int Length();
        IElement GetElement(int index);
    }

    static IElements Headings(IAutomation api,IntPtr window,int pid,string heading)
    {
        const int HeadingLevelProperty = 30173, LevelOne = 80051;
        var filter = api.CreatePropertyCondition(AutomationElement.ProcessIdProperty.Id,pid);
        foreach (var condition in new[] {
            api.CreatePropertyCondition(AutomationElement.IsPasswordProperty.Id,false),
            api.CreatePropertyCondition(AutomationElement.IsEnabledProperty.Id,true),
            api.CreatePropertyCondition(AutomationElement.IsOffscreenProperty.Id,false),
            api.CreatePropertyCondition(AutomationElement.ControlTypeProperty.Id,ControlType.Text.Id),
            api.CreatePropertyCondition(HeadingLevelProperty,LevelOne)
        }) filter = api.CreateAndCondition(filter,condition);
        if (heading != null) filter = api.CreateAndCondition(filter,
            api.CreatePropertyCondition(AutomationElement.NameProperty.Id,heading));
        return api.ElementFromHandle(window).FindAll((int)TreeScope.Descendants,filter);
    }

    static int[] MatchHeading(IAutomation api,IntPtr window,int pid,string heading)
    {
        var matches = Headings(api,window,pid,heading);
        return matches.Length() == 1 ? matches.GetElement(0).GetRuntimeId() : null;
    }

    static string Heading(IAutomation api,string heading)
    {
        IntPtr window = GetForegroundWindow();
        int pid;
        if (window == IntPtr.Zero || !IsWindowVisible(window) || IsIconic(window) ||
            GetWindowThreadProcessId(window,out pid) == 0) return null;
        using (var process = OpenProcess(0x1000,false,pid)) { // PROCESS_QUERY_LIMITED_INFORMATION
            var buffer = new StringBuilder(512);
            uint size = (uint)buffer.Capacity;
            if (process.IsInvalid || GetPackageFamilyName(process,ref size,buffer) != 0 ||
                buffer.ToString() != Family) return null;
            size = (uint)buffer.Capacity;
            if (!QueryFullProcessImageName(process,0,buffer,ref size) || !String.Equals(buffer.ToString(),
                Path.Combine(WindowsFolder(),@"ImmersiveControlPanel\SystemSettings.exe"),
                StringComparison.OrdinalIgnoreCase) || GetForegroundWindow() != window) return null;
            int[] id = MatchHeading(api,window,pid,heading);
            int owner;
            if (id == null || id.Length == 0 || GetForegroundWindow() != window ||
                GetWindowThreadProcessId(window,out owner) == 0 || owner != pid) return null;
            return pid + "|" + window.ToInt64() + "|" + String.Join(",",id);
        }
    }

    // Read-only PowerToys observer. The runner, not this process, opens
    // the module. A matching navigation item or search result is insufficient.
    static string PowerToysHeading(IAutomation api,IntPtr window,int pid,string heading)
    {
        if (Headings(api,window,pid,null).Length() != 1) return null;
        int[] id = MatchHeading(api,window,pid,heading);
        if (id == null || id.Length == 0) return null;
        var page = AutomationElement.FromHandle(window).FindAll(TreeScope.Descendants,
            new AndCondition(new PropertyCondition(AutomationElement.ProcessIdProperty,pid),
                new PropertyCondition(AutomationElement.IsPasswordProperty,false),
                new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
                new PropertyCondition(AutomationElement.AutomationIdProperty,"PageScrollViewer")));
        return page.Count == 1 ? String.Join(",",id)+"|"+String.Join(",",page[0].GetRuntimeId()) : null;
    }

    static string ObservePowerToys(string[] args)
    {
        int pid;
        long handle;
        uint tick;
        if (args.Length != 5 || !Int32.TryParse(args[1],out pid) || pid <= 0 ||
            !Int64.TryParse(args[2],out handle) || handle <= 0 || !UInt32.TryParse(args[3],out tick) ||
            !Regex.IsMatch(args[4],@"\A[A-Za-z][A-Za-z -]{1,39}\z")) return "unavailable";
        var window = new IntPtr(handle);
        using (var process = OpenProcess(0x1000,false,pid)) {
            var path = new StringBuilder(512);
            uint size = (uint)path.Capacity;
            var expected = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                                        @"PowerToys\WinUI3Apps\PowerToys.Settings.exe");
            if (process.IsInvalid || !QueryFullProcessImageName(process,0,path,ref size) ||
                !String.Equals(path.ToString(),expected,StringComparison.OrdinalIgnoreCase)) return "unavailable";
            var cls = Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9"),true);
            var api = (IAutomation)Activator.CreateInstance(cls);
            Func<bool> current = () => {
                int owner;
                return SameInput(tick) && GetForegroundWindow() == window && IsWindowVisible(window) &&
                       !IsIconic(window) && GetWindowThreadProcessId(window,out owner) != 0 && owner == pid;
            };
            var timer = Stopwatch.StartNew();
            string previous = null;
            while (timer.ElapsedMilliseconds < 3500 && current()) {
                string key = null;
                try { key = PowerToysHeading(api,window,pid,args[4]); }
                catch (ElementNotAvailableException) { }
                if (key != null && key == previous && current()) return "verified";
                previous = key;
                Thread.Sleep(110);
            }
        }
        return "uncertain";
    }

    static string ParentPage(string uri,string heading)
    {
        if (uri == "ms-settings:display-advanced" && heading == "Advanced display" ||
            uri == "ms-settings:display-advancedgraphics" && heading == "Graphics") return "Display";
        if (uri == "ms-settings:apps-volume" && heading == "Volume mixer" ||
            uri == "ms-settings:sound-devices" && heading == "All sound devices") return "Sound";
        return null;
    }

    static AutomationElement Link(IntPtr window,int pid,string heading)
    {
        var root = AutomationElement.FromHandle(window);
        var matches = root.FindAll(TreeScope.Descendants,new AndCondition(
            new PropertyCondition(AutomationElement.ProcessIdProperty,pid),
            new PropertyCondition(AutomationElement.NameProperty,heading),
            new OrCondition(new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Hyperlink),
                            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Button))));
        if (matches.Count != 1) return null;
        var item = matches[0];
        var c = item.Current;
        var bounds = c.BoundingRectangle;
        if (c.IsPassword || !c.IsEnabled || c.IsOffscreen || bounds.IsEmpty || bounds.Width < 2 ||
            bounds.Height < 2 || !root.Current.BoundingRectangle.Contains(bounds)) return null;
        object pattern;
        foreach (var kind in new[] {TogglePattern.Pattern,ExpandCollapsePattern.Pattern,
                                   SelectionItemPattern.Pattern,ValuePattern.Pattern,RangeValuePattern.Pattern})
            if (item.TryGetCurrentPattern(kind,out pattern)) return null;
        return item.TryGetCurrentPattern(InvokePattern.Pattern,out pattern) ? item : null;
    }

    static bool InvokeLink(IntPtr window,int pid,string heading,AutomationElement first,
                           System.Windows.Rect bounds,Func<bool> valid)
    {
        if (!valid()) return false;
        var current = Link(window,pid,heading);
        if (current == null || !Automation.Compare(first,current) ||
            current.Current.BoundingRectangle != bounds) return false;
        var action = (InvokePattern)current.GetCurrentPattern(InvokePattern.Pattern);
        if (!valid()) return false;
        action.Invoke();
        return true;
    }

    static bool Follow(IAutomation api,IntPtr window,int pid,string parent,string heading,uint tick)
    {
        string origin = Heading(api,parent);
        if (origin == null || !origin.StartsWith(pid + "|" + window.ToInt64() + "|",StringComparison.Ordinal) ||
            Headings(api,window,pid,null).Length() != 1 || !SameInput(tick)) return false;
        var first = Link(window,pid,heading);
        if (first == null) return false;
        var bounds = first.Current.BoundingRectangle;
        Console.WriteLine("parent " + window.ToInt64());
        Console.Out.Flush();
        string reply = Console.ReadLine();
        if (reply == null || !Regex.IsMatch(reply,@"\Afollow [0-9a-f]{32}\z")) return false;
        using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-" + reply.Substring(7),EventWaitHandleRights.Synchronize)) {
            Func<bool> valid = () => !stop.WaitOne(0) && SameInput(tick) &&
                Headings(api,window,pid,null).Length() == 1 && Heading(api,parent) == origin &&
                GetForegroundWindow() == window && SameInput(tick) && !stop.WaitOne(0);
            if (stop.WaitOne(80) || !InvokeLink(window,pid,heading,first,bounds,valid)) return false;
            return Verified(heading,tick,window) == true && !stop.WaitOne(0);
        }
    }

    static bool? Verified(string heading,uint tick,IntPtr required)
    {
        // Do not let an unresponsive provider delay an accepted handoff.
        bool? verified = null;
        var observer = new Thread(new ThreadStart(delegate {
            try {
                var timer = Stopwatch.StartNew();
                var cls = Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9"),true);
                var api = (IAutomation)Activator.CreateInstance(cls);
                string prior = null;
                bool sawTarget = false;
                while (timer.ElapsedMilliseconds < 3000 && SameInput(tick)) {
                    if (required != IntPtr.Zero && required != GetForegroundWindow()) return;
                    string current = Heading(api,heading);
                    if (current != null && current == prior && SameInput(tick) &&
                        (required == IntPtr.Zero || required == GetForegroundWindow())) {
                        verified = true;
                        return;
                    }
                    if (current != null) sawTarget = true;
                    prior = current;
                    Thread.Sleep(140);
                }
                // A fleeting match is ambiguous. Only a clean miss permits a second step.
                if (!sawTarget) verified = false;
            } catch (Exception) { /* No verification is safer than a guessed match. */ }
        })) { IsBackground = true };
        observer.Start();
        return observer.Join(3200) ? verified : null;
    }

    static string Run(string[] args)
    {
        if (args.Length > 0 && args[0] == "powertoys") return ObservePowerToys(args);
        bool probe = args.Length == 2 && args[0] == "probe";
        string parent = args.Length == 3 && args[0] == "route" ? ParentPage(args[1],args[2]) : null;
        if (!probe && (args.Length != 3 || (args[0] != "open" && parent == null) ||
            !Regex.IsMatch(args[2],@"\A[A-Za-z0-9][A-Za-z0-9 &'(),.+/-]{0,79}\z"))) return "unavailable";
        if (!Allowed(args[1])) return "unavailable";
        var page = new Uri(args[1],UriKind.Absolute);
        if (page.AbsoluteUri != args[1] || !Supported(page)) return "unavailable";
        if (probe) return "available";
        Console.WriteLine("ready");
        Console.Out.Flush();
        string approval = Console.ReadLine();
        uint tick;
        if (!Approved(approval,out tick)) return "cancelled";
        try {
            if (!Supported(page) || !TrustedHandler()) return "failed";
            if (!Approved(approval,out tick)) return "cancelled";
        } catch (Exception) { return "failed"; }
        try {
            if (!Result(Launcher.LaunchUriAsync(page),3000)) return "failed";
        } catch (Exception) { return "uncertain"; }
        try {
            var direct = Verified(args[2],tick,IntPtr.Zero);
            if (direct == true) return "verified";
            if (direct == null || parent == null || !SameInput(tick)) return "accepted";
            var window = GetForegroundWindow();
            int pid;
            if (GetWindowThreadProcessId(window,out pid) == 0) return "accepted";
            var cls = Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9"),true);
            var api = (IAutomation)Activator.CreateInstance(cls);
            return Follow(api,window,pid,parent,args[2],tick) ? "verified" : "accepted";
        }
        catch (Exception) { return "accepted"; }
    }

    [MTAThread]
    static int Main(string[] args)
    {
        string reply;
        try { reply = Run(args); }
        catch (Exception) { reply = "unavailable"; }
        Console.WriteLine(reply);
        Console.Out.Flush();
        return 0;
    }
}
