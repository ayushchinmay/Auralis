using System.Linq;
// One process per session. Commands arrive on private standard input, never over a socket.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;

[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
static partial class DesktopHost {
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 1024 * 1024 };
    static readonly IntPtr Zero = IntPtr.Zero;
    static int owner;
    static IntPtr previous;
    [DllImport("user32")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32")] static extern bool ShowWindowAsync(IntPtr h, int how);
    [DllImport("user32")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32")] static extern bool EnumChildWindows(IntPtr h,Visit fn,IntPtr data);
    [DllImport("user32", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder text, int size);
    [DllImport("user32")] static extern bool EnumWindows(Visit fn, IntPtr data);
    [DllImport("user32", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder text, int size);
    [DllImport("dwmapi")] static extern int DwmGetWindowAttribute(IntPtr h, int id, out int value, int size);
    [DllImport("kernel32")] static extern IntPtr OpenProcess(uint rights, bool inherit, int pid);
    [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern int GetApplicationUserModelId(IntPtr process, ref uint size, StringBuilder id);
    [DllImport("kernel32", CharSet=CharSet.Unicode)]
    static extern bool QueryFullProcessImageName(IntPtr process, int flags, StringBuilder file, ref int n);
    delegate bool Visit(IntPtr h, IntPtr data);
    static int Pid(IntPtr h) { int pid; GetWindowThreadProcessId(h, out pid); return pid; }
    static bool Visible(IntPtr h) {
        int hidden;
        return h != Zero && IsWindowVisible(h) && Pid(h) != owner &&
            (DwmGetWindowAttribute(h, 14, out hidden, 4) != 0 || hidden == 0);
    }
    static string Title(IntPtr h) {
        var b = new StringBuilder(256);
        GetWindowText(h,b,b.Capacity);
        return b.ToString();
    }
    static List<IntPtr> Windows() {
        var result = new List<IntPtr>();
        EnumWindows((h,p) => { if (Visible(h) && Title(h).Length > 0) result.Add(h); return true; }, Zero);
        return result;
    }
    [DllImport("user32")] static extern IntPtr GetWindow(IntPtr h,uint cmd);
    [DllImport("user32")] static extern int GetWindowLong(IntPtr h,int index);
    [DllImport("user32")] static extern IntPtr GetShellWindow();
    static object ListWindows() {
        var result=new List<string>();
        foreach (var h in Windows()) {
            // Omit owned popups, the desktop shell and utility windows.
            if (GetWindow(h,4)!=Zero || h==GetShellWindow() || (GetWindowLong(h,-20)&0x80)!=0) continue;
            result.Add(Title(h));
        }
        return new {status="ok",windows=result};
    }
    static IntPtr Target() {
        IntPtr h = GetForegroundWindow();
        if (Visible(h)) previous = h;
        return Visible(previous) ? previous : Zero;
    }
    static bool Focus(IntPtr h) {
        if (!Visible(h)) return false;
        if (GetForegroundWindow() == h && !IsIconic(h)) return true;
        if (IsIconic(h)) ShowWindowAsync(h,9);
        IntPtr before=GetForegroundWindow();
        SetForegroundWindow(h);
        Thread.Sleep(90);
        if (GetForegroundWindow()==h && !IsIconic(h)) return true;
        if (GetForegroundWindow()!=before || Interrupted()) return false;
        try {
            var window=AutomationElement.FromHandle(h);
            try { window.SetFocus(); }
            catch(InvalidOperationException) {}
            if (GetForegroundWindow()==before && !Interrupted()) {
                // A top-level provider may expose keyboard focus only on its children.
                var focusable = new AndCondition(
                    new PropertyCondition(AutomationElement.IsKeyboardFocusableProperty,true),
                    new PropertyCondition(AutomationElement.IsEnabledProperty,true),
                    new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
                    new PropertyCondition(AutomationElement.IsPasswordProperty,false));
                var target = window.FindFirst(TreeScope.Descendants, focusable);
                if (target!=null && GetForegroundWindow()==before && !Interrupted()) target.SetFocus();
            }
        } catch (InvalidOperationException) {}
          catch (ElementNotAvailableException) {}
        if (GetForegroundWindow()==before && !Interrupted()) SetForegroundWindow(h);
        for (int i=0; i<12; ++i) {
            if (GetForegroundWindow()==h && !IsIconic(h)) return true;
            Thread.Sleep(25);
        }
        return false;
    }
    static object Failed(string why) { return new { status="failed", reason=why }; }
    static object Blocked(string why) { return new { status="blocked", reason=why }; }

    sealed class App {
        public string Name, Id, File;
        public object Item;
        public bool Matches(IntPtr h) {
            if (!Visible(h) || (GetWindowLong(h,-20)&0x80)!=0 || GetWindow(h,4)!=Zero) return false;
            if (MatchesProcess(Pid(h))) return true;
            var cls=new StringBuilder(128);
            GetClassName(h,cls,cls.Capacity);
            // File Explorer folder windows run as CabinetWClass inside explorer.exe without an AUMID.
            if (cls.ToString()=="CabinetWClass" &&
                (String.Equals(Id,"Microsoft.Windows.Explorer",StringComparison.OrdinalIgnoreCase) ||
                 String.Equals(Name,"File Explorer",StringComparison.OrdinalIgnoreCase))) {
                IntPtr p=OpenProcess(0x1000,false,Pid(h));
                if (p!=Zero) {
                    try {
                        var image=new StringBuilder(2048);
                        int count=image.Capacity;
                        string explorer=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"explorer.exe");
                        if (QueryFullProcessImageName(p,0,image,ref count) &&
                            String.Equals(image.ToString(),explorer,StringComparison.OrdinalIgnoreCase)) return true;
                    } finally { CloseHandle(p); }
                }
            }
            // Packaged apps can own the content while the OS owns the top-level frame.
            if (cls.ToString()!="ApplicationFrameWindow") return false;
            bool match=false;
            EnumChildWindows(h,(child,unused)=>{
                if (IsWindowVisible(child) && Pid(child)!=Pid(h) && MatchesProcess(Pid(child))) match=true;
                return !match;
            },Zero);
            return match;
        }
        bool MatchesProcess(int pid) {
            IntPtr p = OpenProcess(0x1000, false, pid);
            if (p == Zero) return false;
            try {
                var id = new StringBuilder(1024);
                uint size = (uint)id.Capacity;
                if (Id.Length>0 && GetApplicationUserModelId(p, ref size, id)==0 &&
                    String.Equals(id.ToString(),Id,StringComparison.OrdinalIgnoreCase)) return true;
                var image = new StringBuilder(2048);
                int count = image.Capacity;
                return File.Length > 0 && QueryFullProcessImageName(p,0,image,ref count)
                    && String.Equals(image.ToString(),File,StringComparison.OrdinalIgnoreCase);
            } finally { CloseHandle(p); }
        }
    }
    static string Prop(dynamic item, string key) {
        try { return Convert.ToString(item.ExtendedProperty(key)) ?? ""; }
        catch (COMException) { return ""; }
    }
    static List<App> catalog;
    static List<App> Apps() {
        if (catalog!=null) return catalog;
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application"));
        dynamic folder = shell.NameSpace("shell:AppsFolder");
        var found = new List<App>();
        foreach (dynamic item in folder.Items()) {
            string name = Convert.ToString(item.Name).Trim();
            if (name.Length==0) continue;
            string id = Prop(item,"System.AppUserModel.ID");
            string file = Environment.ExpandEnvironmentVariables(Prop(item,"System.Link.TargetParsingPath"));
            string path = Convert.ToString(item.Path);
            if (id.Length==0) id=path;
            if (file.Length==0 && Path.IsPathRooted(path)) file=path;
            if (!file.EndsWith(".exe",StringComparison.OrdinalIgnoreCase)) file="";
            found.Add(new App { Item=item, Name=name, Id=id, File=file });
        }
        return catalog=found;
    }
    static List<App> Find(string query) {
        var exact=new List<App>();
        var primary=new List<App>();
        var partial=new List<App>();
        if (query.Length==0 || query.Length>120) return exact;
        foreach (App a in Apps()) {
            if (String.Equals(a.Name,query,StringComparison.OrdinalIgnoreCase)) exact.Add(a);
            else if (a.File.Length>0 && a.Name.EndsWith(" "+query,StringComparison.OrdinalIgnoreCase)
                     && String.Equals(Path.GetFileNameWithoutExtension(a.File),query,StringComparison.OrdinalIgnoreCase))
                primary.Add(a);
            else if (query.Length>=3 && (" "+a.Name+" ").IndexOf(" "+query+" ",StringComparison.OrdinalIgnoreCase)>=0)
                partial.Add(a);
        }
        return exact.Count>0 ? exact : primary.Count>0 ? primary : partial;
    }
    static object SwitchExisting(string query, string expectedWindow=null) {
        var matches=Find(query.Trim());
        if (matches.Count!=1) return Blocked("Please specify one installed app.");
        var app=matches[0];
        var windows=Windows().FindAll(h=>app.Matches(h) && GetWindow(h,4)==Zero && (GetWindowLong(h,-20)&0x80)==0);
        if (expectedWindow!=null) windows.RemoveAll(h=>h.ToInt64().ToString()!=expectedWindow);
        if (windows.Count==0) return Blocked("No running window found. Nothing was opened.");
        var hTarget=windows[0];
        if (windows.Count>1 && !windows.Contains(Target()))
            return Blocked("Several windows match. Bring the one you mean forward.");
        if (windows.Count>1) hTarget=Target();
        if (Interrupted() || !Focus(hTarget) || !app.Matches(hTarget) || GetForegroundWindow()!=hTarget)
            return Blocked("I could not verify the selected window in front.");
        return new {status="ok",hwnd=hTarget.ToInt64(),app=app.Name};
    }

    static object Open(string query, bool check, int onlyPid=0) {
        List<App> candidates=Find(query.Trim());
        if (candidates.Count==0) return Failed("No matching installed app.");
        if (candidates.Count>1) return Blocked("Several apps match. Use the full name.");
        var app=candidates[0];
        if (check) return new {status="ok", app=app.Name, hasId=app.Id.Length>0, hasFile=app.File.Length>0};
        foreach (IntPtr h in Windows()) {
            if (onlyPid!=0 && Pid(h)!=onlyPid) continue;
            if (!app.Matches(h)) continue;
            if (!Focus(h)) return Failed("The app is open, but Windows kept another window in front.");
            return new {status="ok", app=app.Name, focused=true, launched=false, hwnd=h.ToInt64()};
        }
        if (onlyPid!=0) return Failed("That instance is no longer available.");
        // Only invoke the resolved AppsFolder item. No user-supplied path, arguments or command string.
        var prior=GetForegroundWindow();
        ((dynamic)app.Item).InvokeVerb();
        bool retried=false;
        var timer=Stopwatch.StartNew();
        while (timer.ElapsedMilliseconds<9000) {
            IntPtr h=GetForegroundWindow();
            if (app.Matches(h) && !IsIconic(h) && Title(h).Length>0) {
                Thread.Sleep(160);
                if (GetForegroundWindow()==h && app.Matches(h))
                    return new {status="ok",app=app.Name,focused=true,launched=true,hwnd=h.ToInt64()};
            }
            if (!retried && timer.ElapsedMilliseconds>550 && GetForegroundWindow()==prior && !Interrupted()) {
                foreach (IntPtr candidate in Windows()) {
                    if (!app.Matches(candidate)) continue;
                    retried=true;
                    Focus(candidate);
                    break;
                }
            }
            Thread.Sleep(75);
        }
        return Failed("Windows did not confirm the requested app in front.");
    }

    static object ExplorerPath(string token) {
        if (!Current(token))
            return Blocked("Window changed.");
        var cls = new StringBuilder(64);
        GetClassName(captured, cls, cls.Capacity);
        if (cls.ToString() != "CabinetWClass")
            return Blocked("Not a File Explorer window.");
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application"));
        foreach (dynamic win in shell.Windows()) {
            try {
                if (Convert.ToInt64(win.HWND) == captured.ToInt64()) {
                    string p = Convert.ToString(win.Document.Folder.Self.Path) ?? "";
                    if (p.Length > 0 && Path.IsPathRooted(p) && Current(token))
                        return new { status = "ok", path = p };
                }
            } catch (COMException) {}
              catch (InvalidCastException) {}
        }
        return Blocked("Folder path unavailable.");
    }
    static object Run(Dictionary<string,string> data) {
        var submit=pendingSearch;
        pendingSearch=null;
        string cmd=data["op"];
        string value=data.ContainsKey("value") ? data["value"] : "";
        switch(cmd) {
            case "catalog": return new {status="ok", names=Apps().OrderByDescending(a=>a.Id.Contains("!")).Select(a=>a.Name).Distinct().ToArray()};
            case "prepare": return new {status="ok", count=Apps().Count};
            case "resolve": case "open": return Open(value,cmd=="resolve",data.ContainsKey("pid") ? Int32.Parse(data["pid"]) : 0);
            case "snapshot": return Snapshot(value=="links");
            case "tabAction": return TabAction(data["revision"],Int32.Parse(data["id"]),value,data["app"]);
            case "switch": return SwitchExisting(value,data.ContainsKey("hwnd") ? data["hwnd"] : null);
            case "scroll": return ScrollTarget(data["revision"],value);
            case "refocus": return Refocus(data["revision"]);
            case "close": return CloseTarget(data["revision"], value);
            case "search": return Search(data["revision"], value);
            case "pageSearch": return PageSearch(data["revision"],Int32.Parse(data["id"]),value,data["address"],data["tab"]);
            case "pageSubmit": return submit==null ? Blocked("No pending search.") : submit(value);
            case "pageLink": return PageLink(data["revision"],Int32.Parse(data["id"]),value,data["address"],data["tab"]);
            case "pageHistory": return PageHistory(data["revision"],value,data["address"],data["tab"]);
            case "content": return Capture(data["revision"],true);
            case "checkControl": return CheckControl(data["revision"],Int32.Parse(data["id"]));
            case "observe": return Capture(data["revision"],false,true);
            case "observing": return new {status="ok",current=Observing(data["revision"])};
            case "capture": return Capture(data["revision"]);
            case "overview": return Capture(data["revision"],overview:true);
            case "zone": return Capture(data["revision"],zone:Int32.Parse(value));
            case "pointLabel": return PointLabel(data["revision"],value);
            case "pointerControl": return PointerControl(data["revision"]);
            case "clickPoint": return ClickPoint(data["revision"],value);
            case "explorerPath": return ExplorerPath(data["revision"]);
            case "windowOpen": {
                long raw;
                if (!Int64.TryParse(value,out raw) || raw==0) return new {status="ok",open=false};
                return new {status="ok",open=Visible(new IntPtr(raw))};
            }
            case "blank": return BlankSurface(data["revision"],Int32.Parse(data["id"]));
            case "stroke": return Stroke(data["revision"],Int32.Parse(data["id"]),value);
            case "inspect": return Inspect(value);
            case "describe": return Describe(Int32.Parse(data["id"]),data["revision"]);
            case "address": return Address(value);
            case "windows": return ListWindows();
            case "setCheck":
            case "select": case "type": case "press": case "equals": case "undoTyping": return Act(cmd,Int32.Parse(data["id"]),value,data["revision"]);
            case "keys": return SendKeysCombo(data["revision"], value);
            case "typeAny": return TypeAny(data["revision"], Int32.Parse(data["id"]), value);
            case "typeFocused": return TypeFocused(data["revision"], value);
            case "drag": return DragPoints(data["revision"], value);
            case "goto": return GotoUrl(value);
            case "anchor": {
                var h=GetForegroundWindow();
                if (Visible(h) && !IsIconic(h)) {
                    var b=AutomationElement.FromHandle(h).Current.BoundingRectangle;
                    if (!b.IsEmpty) return new {status="ok",hwnd=h.ToInt64(),
                        x=(int)(b.Left+b.Width/3),y=(int)b.Top+34};
                }
                return Blocked("No active window.");
            }
            case "front": return new {status="ok", hwnd=GetForegroundWindow().ToInt64()};
            default: return Blocked("Unknown operation.");
        }
    }
    [STAThread] static int Main(string[] args) {
        if ((args.Length!=1 && args.Length!=2) || !Int32.TryParse(args[0],out owner)) return 2;
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Console.InputEncoding=new UTF8Encoding(false);
        Console.OutputEncoding=new UTF8Encoding(false);
        if(args.Length==2)cancel=EventWaitHandle.OpenExisting(args[1]);
        Target();
        // While the pill has focus retain the last real window. Never grant a write on that basis.
        using (var observer = new Timer(delegate(object unused) { Target(); }, null, 0, 100)) {
        string line;
        while ((line=Console.ReadLine())!=null) {
            try {
                if (line.Length>4096) throw new ArgumentException();
                var data=Json.Deserialize<Dictionary<string,string>>(line);
                Console.WriteLine(Json.Serialize(Run(data)));
            } catch (ElementNotAvailableException) {
                revision="";
                Console.WriteLine(Json.Serialize(new {status="uncertain", reason="The control disappeared. Input may have been delivered."}));
            } catch (COMException) {
                revision="";
                Console.WriteLine(Json.Serialize(new {status="uncertain", reason="The provider disconnected. Check the last action."}));
            } catch (Exception ex) {
                Console.WriteLine(Json.Serialize(Failed("Windows operation failed ("+ex.GetType().Name+").")));
            }
        }
        }
        return 0;
    }
}
