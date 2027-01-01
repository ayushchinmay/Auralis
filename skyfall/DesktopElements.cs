using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;

static partial class DesktopHost {
    sealed class TargetInfo {
        public AutomationElement Element;
        public string Role, Label, Runtime;
        public int Top, Left, Width, Height;
        public bool Focused, Content;
        public string Tab="", Link="";
        public bool Heading, Nav;
    }
    static List<TargetInfo> targets=new List<TargetInfo>();
    static string revision="";
    static IntPtr captured;
    static int capturedPid;
    static string Runtime(AutomationElement e) { return String.Join(".",e.GetRuntimeId()); }
    static bool TextRole(string role) { return role=="edit" || role=="document"; }
    static bool CanRead(AutomationElement e, bool cached=false) {
        var privacy=cached ? e.GetCachedPropertyValue(AutomationElement.IsPasswordProperty,true)
                           : e.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty,true);
        var info=cached ? e.Cached : e.Current;
        // Legacy providers may omit IsPassword on push buttons. Never infer it for input fields.
        var type=info.ControlType;
        bool legacy=(type==ControlType.Button || type==ControlType.TabItem || type==ControlType.CheckBox || type==ControlType.RadioButton)
            && !info.IsPassword && Object.ReferenceEquals(privacy,AutomationElement.NotSupported)
            && (type==ControlType.Button ||
                (Object.Equals(e.GetCurrentPropertyValue(AutomationElement.IsValuePatternAvailableProperty),false)
                 && Object.Equals(e.GetCurrentPropertyValue(AutomationElement.IsTextPatternAvailableProperty),false)));
        return (Object.Equals(privacy,false) || legacy) && info.IsEnabled && !info.IsOffscreen;
    }
    // A legacy static label may omit IsPassword. Only expose its visible name,
    // never its Value or TextPattern, and keep StillCurrent fail-closed for actions.
    static bool DisplayLabel(AutomationElement e) {
        return e.Current.ControlType==ControlType.Text && !e.Current.IsKeyboardFocusable &&
            !e.Current.IsPassword && !e.Current.IsOffscreen && e.Current.IsEnabled &&
            Object.ReferenceEquals(e.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty,true),
                                   AutomationElement.NotSupported) &&
            Object.Equals(e.GetCurrentPropertyValue(AutomationElement.IsValuePatternAvailableProperty),false);
    }
    // Some native drawing panes omit IsPassword. Admit only their name and geometry
    // for drawing, never a text/value provider or a generic input target.
    static bool LegacyCanvas(AutomationElement e) {
        return e.Current.ControlType==ControlType.Pane && !e.Current.IsPassword &&
            !e.Current.IsOffscreen && e.Current.IsEnabled &&
            (e.Current.Name??"").IndexOf("canvas",StringComparison.OrdinalIgnoreCase)>=0 &&
            Object.ReferenceEquals(e.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty,true),
                                   AutomationElement.NotSupported) &&
            Object.Equals(e.GetCurrentPropertyValue(AutomationElement.IsValuePatternAvailableProperty),false) &&
            Object.Equals(e.GetCurrentPropertyValue(AutomationElement.IsTextPatternAvailableProperty),false);
    }
    static string Read(AutomationElement e, int limit) {
        if (!CanRead(e)) return null;
        object p;
        if (e.TryGetCurrentPattern(ValuePattern.Pattern, out p)) {
            var v=(ValuePattern)p;
            if (!v.Current.IsReadOnly) return v.Current.Value;
        }
        if (e.TryGetCurrentPattern(TextPattern.Pattern, out p)) {
            var range=((TextPattern)p).DocumentRange;
            return range.GetText(limit).TrimEnd('\r','\n');
        }
        return null;
    }
    static string Destination(AutomationElement e) {
        object p;
        if (!e.TryGetCurrentPattern(ValuePattern.Pattern,out p)) return "";
        var v=((ValuePattern)p).Current;
        Uri uri;
        if (!v.IsReadOnly || !Uri.TryCreate(v.Value,UriKind.Absolute,out uri) ||
            (uri.Scheme!="https" && uri.Scheme!="http") || uri.UserInfo.Length!=0) return "";
        return uri.AbsoluteUri;
    }
    static bool HeadingLink(AutomationElement e) {
        var walker=TreeWalker.ControlViewWalker;
        try {
            var child=walker.GetFirstChild(e);
            var parent=walker.GetParent(e);
            return new[]{e,child,parent}.Any(node=>node!=null &&
                String.Equals(node.Current.LocalizedControlType,"heading",StringComparison.OrdinalIgnoreCase));
        } catch (ElementNotAvailableException) { return false; }
    }
    static bool InNav(AutomationElement e) {
        var walker=TreeWalker.ControlViewWalker;
        try {
            var node=e;
            for (int i=0; i<6; i++) {
                node=walker.GetParent(node);
                if (node==null || node.Current.ControlType==ControlType.Document) return false;
                if (String.Equals(node.Current.LocalizedControlType,"navigation",StringComparison.OrdinalIgnoreCase)) return true;
            }
        } catch (ElementNotAvailableException) {}
        return false;
    }
    static IEnumerable<TargetInfo> Scan(IntPtr h, bool browserRetry=false) {
        // Batch metadata per node. Action checks still read live properties.
        var cache=new CacheRequest();
        cache.Add(AutomationElement.ControlTypeProperty);
        cache.Add(AutomationElement.IsPasswordProperty);
        cache.Add(AutomationElement.IsEnabledProperty);
        cache.Add(AutomationElement.IsOffscreenProperty);
        cache.Add(AutomationElement.BoundingRectangleProperty);
        cache.Add(AutomationElement.HasKeyboardFocusProperty);
        cache.Add(AutomationElement.LocalizedControlTypeProperty);
        bool browserWindow=IsBrowserWindow(h);
        if (browserWindow) {
            cache.Add(SelectionItemPattern.IsSelectedProperty);
            cache.Add(TogglePattern.ToggleStateProperty);
            cache.Add(AutomationElement.NameProperty);
        }
        var results=new List<TargetInfo>();
        var root=AutomationElement.FromHandle(h);
        var walker=TreeWalker.ControlViewWalker;
        // Finish the native controls before entering a potentially unbounded document,
        // reserving budget so large toolbars cannot starve page results.
        var queue=new Queue<Tuple<AutomationElement,bool,string>>();
        var documents=new Queue<Tuple<AutomationElement,bool,string>>();
        int textCount=0;
        queue.Enqueue(Tuple.Create(root,false,""));
        var clock=Stopwatch.StartNew();
        int chromeBudget=650;
        int docBudget=650;
        int nativeMs=browserRetry ? 3200 : 1800;
        int documentMs=0;
        // Give small native forms time to finish the first sibling group
        // under CPU contention. Keep the original cap for large pages.
        while((queue.Count>0 || documents.Count>0) && results.Count<150 && (chromeBudget>0 || docBudget>0)) {
            bool fromDoc = queue.Count==0 || chromeBudget<=0 || clock.ElapsedMilliseconds>=nativeMs;
            if (fromDoc && (documents.Count==0 || docBudget<=0)) break;
            if (fromDoc && documentMs==0)
                documentMs=Math.Max(nativeMs,(int)clock.ElapsedMilliseconds+1000);
            if (fromDoc && clock.ElapsedMilliseconds>=documentMs) break;
            var branch=fromDoc ? documents.Dequeue() : queue.Dequeue();
            AutomationElement parent=branch.Item1;
            try {
                var e=walker.GetFirstChild(parent,cache);
                while(e!=null && results.Count<150 && clock.ElapsedMilliseconds<
                      (fromDoc ? documentMs : parent==root && results.Count<16 ? 3600 : nativeMs)) {
                    if (fromDoc) { if (--docBudget<=0) break; }
                    else { if (--chromeBudget<=0) break; }
                    if (e.Cached.IsPassword) { protectedContent=true; e=walker.GetNextSibling(e,cache); continue; }
                    var control=e.Cached.ControlType;
                    string role=control==null ? "custom" : control.ProgrammaticName.Substring(12).ToLowerInvariant();
                    bool isDoc = role=="document";
                    // A hidden renderer must not contribute controls to the visible tab.
                    if (browserWindow && isDoc && e.Cached.IsOffscreen) {
                        e=walker.GetNextSibling(e,cache);
                        continue;
                    }
                    bool content=branch.Item2 || isDoc;
                    string tab=content ? "" : (role=="tabitem" ? Runtime(e) : branch.Item3);
                    // Animated or styled pages can expose one UIA Text node per glyph.
                    // Static fragments must not consume the budget for executable controls.
                    string label=content && role=="text" ? (browserWindow ? e.Cached.Name : e.Current.Name)??"" : null;
                    bool fragment=role=="tooltip" || (label!=null && (label.Length<=1 || ++textCount>52));
                    if (!fragment && (CanRead(e,true) || (!content && (DisplayLabel(e) || (role=="pane" && LegacyCanvas(e)))))) {
                        if (label==null) label=(browserWindow ? e.Cached.Name : e.Current.Name)??"";
                        var bounds=e.Cached.BoundingRectangle;
                        if (!bounds.IsEmpty && bounds.Width>0 && bounds.Height>0 &&
                            (label.Length>0 || TextRole(role))) {
                            bool isWebHyperlink = content && role=="hyperlink";
                            string dest = isWebHyperlink ? Destination(e) : "";
                            results.Add(new TargetInfo { Element=e, Role=role, Label=label, Runtime=Runtime(e),
                                Link=dest,
                                Heading=isWebHyperlink && dest.Length>0 && HeadingLink(e),
                                Nav=isWebHyperlink && InNav(e),
                                Content=content, Tab=tab, Focused=e.Cached.HasKeyboardFocus, Top=(int)bounds.Top, Left=(int)bounds.Left,
                                Width=(int)bounds.Width, Height=(int)bounds.Height });
                        }
                    }
                    bool isHeading = String.Equals(e.Cached.LocalizedControlType,"heading",StringComparison.OrdinalIgnoreCase);
                    if (role!="edit" && (role!="text" || isHeading))
                        ((content || isDoc) ? documents : queue).Enqueue(Tuple.Create(e,content,tab));
                    e=walker.GetNextSibling(e,cache);
                }
            } catch (ElementNotAvailableException) {}
        }
        // A breadth-first walk may exhaust its budget before reaching nested
        // fields. Ask the document provider for editable descendants in one call.
        if (browserWindow && !protectedContent && results.Count<150 &&
            !results.Any(t=>t.Content && (t.Role=="edit" || t.Role=="combobox"))) {
            var docs=results.Where(t=>t.Content && t.Role=="document").ToList();
            if (docs.Count==1) {
                var filter=new OrCondition(
                    new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
                    new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.ComboBox));
                using(cache.Activate()) {
                    var fields=docs[0].Element.FindAll(TreeScope.Descendants,filter);
                    if(fields.Count<=150-results.Count) foreach(AutomationElement field in fields) {
                        if(field.Cached.IsPassword) { protectedContent=true; continue; }
                        var rect=field.Cached.BoundingRectangle;
                        if(!CanRead(field,true) || rect.IsEmpty || rect.Width<=0 || rect.Height<=0) continue;
                        results.Add(new TargetInfo {Element=field,Content=true,Runtime=Runtime(field),
                            Role=field.Cached.ControlType==ControlType.Edit ? "edit" : "combobox",
                            Label=field.Cached.Name??"",Focused=field.Cached.HasKeyboardFocus,
                            Left=(int)rect.Left,Top=(int)rect.Top,Width=(int)rect.Width,Height=(int)rect.Height});
                    }
                }
            }
        }
        return results.OrderBy(t=>t.Role=="menuitem" ? 0 : 1).ThenBy(t=>t.Top).ThenBy(t=>t.Left);
    }
    static bool AddressMatches(string address, Uri expected) {
        if (String.IsNullOrEmpty(address)) return false;
        if (!address.Contains("://")) address="https://"+address;
        Uri actual;
        if (!Uri.TryCreate(address,UriKind.Absolute,out actual) ||
            actual.Scheme!=Uri.UriSchemeHttps || actual.UserInfo.Length>0 || !actual.IsDefaultPort)
            return false;
        if (!String.Equals(actual.IdnHost,expected.IdnHost,StringComparison.OrdinalIgnoreCase) &&
            !String.Equals(actual.IdnHost,"www."+expected.IdnHost,StringComparison.OrdinalIgnoreCase))
            return false;
        return actual.AbsolutePath.TrimEnd('/')==expected.AbsolutePath.TrimEnd('/');
    }

    // Inspect only browser chrome. Never accept a link or editable field inside page content.
    static object Address(string wanted) {
        Uri expected;
        if (!Uri.TryCreate(wanted,UriKind.Absolute,out expected) || expected.Scheme!=Uri.UriSchemeHttps)
            return Blocked("Expected an HTTPS address.");
        var h=GetForegroundWindow();
        var pending=new {status="pending"};
        if (!Visible(h) || IsIconic(h)) return pending;
        int pid=Pid(h);
        try {
            var walker=TreeWalker.ControlViewWalker;
            var queue=new Queue<Tuple<AutomationElement,bool>>();
            queue.Enqueue(Tuple.Create(AutomationElement.FromHandle(h),false));
            int left=300;
            var timer=Stopwatch.StartNew();
            while (queue.Count>0 && left>0 && timer.ElapsedMilliseconds<800) {
                var parent=queue.Dequeue();
                var e=walker.GetFirstChild(parent.Item1);
                while (e!=null && --left>0 && timer.ElapsedMilliseconds<800) {
                    var role=e.Current.ControlType;
                    if (role!=ControlType.Document && !e.Current.IsPassword) {
                        if (role==ControlType.Edit) {
                            if (parent.Item2 && CanRead(e) && !e.Current.HasKeyboardFocus &&
                                AddressMatches(Read(e,1024),expected) && GetForegroundWindow()==h && Pid(h)==pid)
                                return new {status="ok",hwnd=h.ToInt64()};
                        } else if (role!=ControlType.Text && role!=ControlType.Menu && role!=ControlType.List) {
                            queue.Enqueue(Tuple.Create(e,parent.Item2 || role==ControlType.ToolBar));
                        }
                    }
                    e=walker.GetNextSibling(e);
                }
            }
        } catch (ElementNotAvailableException) {}
          catch (InvalidOperationException) {}
        return pending;
    }

    static bool Swatch(TargetInfo t) {
        if (t.Content || t.Role!="listitem" || t.Width<12 || t.Width>90 ||
            Math.Abs(t.Width-t.Height)>4 || String.IsNullOrEmpty(t.Label)) return false;
        var color=System.Drawing.Color.FromName(t.Label.Replace(" ",""));
        return color.IsKnownColor && !color.IsSystemColor && color.A==255;
    }
    // Browser snapshots use the same observation for all state fields. Dispatch
    // still uses State() to check the live selection immediately before input.
    static string BrowserState(TargetInfo t) {
        if (t.Role=="tabitem" || t.Role=="listitem" || t.Role=="radiobutton" || t.Role=="treeitem") {
            var selected=t.Element.GetCachedPropertyValue(SelectionItemPattern.IsSelectedProperty,true);
            if (selected is bool) return (bool)selected ? "selected" : "not selected";
            if (t.Role=="tabitem") return State(t);
        }
        var toggle=t.Element.GetCachedPropertyValue(TogglePattern.ToggleStateProperty,true);
        return toggle is ToggleState ? toggle.ToString() : "";
    }
    static string State(TargetInfo t) {
        object p;
        try {
            if (t.Role=="radiobutton" && t.Element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out p))
                return ((SelectionItemPattern)p).Current.IsSelected ? "selected" : "not selected";
            if (t.Element.TryGetCurrentPattern(TogglePattern.Pattern,out p))
                return ((TogglePattern)p).Current.ToggleState.ToString();
            if (t.Role=="button" || t.Role=="listitem" || t.Role=="custom") {
                var children=t.Element.FindAll(TreeScope.Children,
                    new PropertyCondition(AutomationElement.IsTogglePatternAvailableProperty,true));
                if (children.Count==1 && CanRead(children[0]) &&
                    children[0].TryGetCurrentPattern(TogglePattern.Pattern,out p))
                    return ((TogglePattern)p).Current.ToggleState.ToString();
            }
            if ((t.Role=="tabitem" || t.Role=="listitem" || t.Role=="radiobutton" || t.Role=="treeitem") &&
                t.Element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out p))
                return ((SelectionItemPattern)p).Current.IsSelected ? "selected" : "not selected";
        } catch (ElementNotAvailableException) {}
        return "";
    }
    static bool readOnly, requireFront;

    static object Inspect(string app) {
        revision="";
        if (String.IsNullOrWhiteSpace(app)) return Snapshot(Zero,true);
        var apps=Find(app.Trim());
        if (apps.Count!=1) return Blocked("Use the full name of one installed app.");
        var windows=Windows().Where(h=>!IsIconic(h) && apps[0].Matches(h)).ToList();
        if (windows.Count==0) return Failed("Open the app in a visible window first.");
        if (windows.Count>1 && !windows.Contains(GetForegroundWindow()))
            return Blocked("Bring the window you mean to the front.");
        return Snapshot(windows.Count==1 ? windows[0] : GetForegroundWindow(),true);
    }

    static object Snapshot(bool links=false) {
        // Retry observation, including serialization of values from transient providers.
        // Never replay an input after an ambiguous COM failure.
        for (int i=0;i<3;i++) {
            try { return Snapshot(Zero,false,links); }
            catch (ElementNotAvailableException) {}
            catch (InvalidOperationException) {}
            catch (COMException) {}
            revision="";
            Thread.Sleep(100);
        }
        return Failed("Accessibility provider unavailable. Refresh the window.");
    }
    // Loaded document links can be below the fold. Never use these as click targets.
    // Keep evidence separate from numbered, dispatchable targets.
    static List<object> DocumentLinks() {
        var rows=new List<object>();
        var docs=targets.Where(t=>t.Content && t.Role=="document").ToList();
        if (protectedContent || docs.Count!=1 || !Browser()) return rows;
        var filter=new AndCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Hyperlink),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false));
        var cache=new CacheRequest();
        cache.Add(AutomationElement.NameProperty);
        cache.Add(AutomationElement.IsOffscreenProperty);
        cache.Add(AutomationElement.BoundingRectangleProperty);
        cache.Add(ValuePattern.ValueProperty);
        using(cache.Activate()) {
            foreach(AutomationElement e in docs[0].Element.FindAll(TreeScope.Descendants,filter)) {
                var rect=e.Cached.BoundingRectangle;
                string name=e.Cached.Name;
                var raw=e.GetCachedPropertyValue(ValuePattern.ValueProperty,true) as string;
                Uri uri;
                if (rect.IsEmpty || rect.Width<=0 || rect.Height<=0 || String.IsNullOrWhiteSpace(name) ||
                    !Uri.TryCreate(raw,UriKind.Absolute,out uri) || uri.UserInfo.Length!=0 ||
                    (uri.Scheme!="https" && uri.Scheme!="http")) continue;
                rows.Add(new {label=name.Substring(0,Math.Min(name.Length,160)),link=uri.AbsoluteUri,
                              offscreen=e.Cached.IsOffscreen});
                if(rows.Count==32) break;
            }
        }
        return rows;
    }
    static object Snapshot(IntPtr requested, bool inspect, bool links=false) {
        revision="";
        readOnly=inspect;
        requireFront=requested==Zero;
        captured=requireFront ? Target() : requested;
        if (captured==Zero || IsIconic(captured)) return Failed("No visible app in front.");
        capturedPid=Pid(captured);
        protectedContent=false;
        try { targets=Scan(captured).ToList(); }
        catch (ElementNotAvailableException) { Thread.Sleep(150); targets=Scan(captured).ToList(); }
        catch (InvalidOperationException) { Thread.Sleep(150); targets=Scan(captured).ToList(); }
        if (targets.Count<5) {
            Thread.Sleep(200);
            try { targets=Scan(captured).ToList(); } catch (ElementNotAvailableException) { targets=new List<TargetInfo>(); }
        }
        // Some browsers create the page provider asynchronously after the first UIA request.
        if (Browser() && !targets.Any(t=>t.Content)) {
            Thread.Sleep(200);
            targets=Scan(captured,true).ToList();
        }
        var evidence=links ? DocumentLinks() : null;
        if ((requireFront && Target()!=captured) || !Visible(captured) || IsIconic(captured) ||
            Pid(captured)!=capturedPid) return Failed("The active window changed.");
        var cls=new System.Text.StringBuilder(64);
        GetClassName(captured,cls,64);
        bool dialog=cls.ToString()=="#32770" && !protectedContent &&
            targets.Any(t=>t.Role=="edit" && t.Element.Current.AutomationId=="1001");
        bool browserWindow=IsBrowserWindow(captured);
        var rows=targets.Select((t,i)=>new {id=i+1, role=t.Role, runtime=t.Runtime,
            toolbar=t.Role=="edit" && !t.Content && InToolbar(t.Element),
            swatch=Swatch(t), fileName=dialog && t.Role=="edit" && t.Element.Current.AutomationId=="1001",
            label=t.Label.Substring(0,Math.Min(t.Label.Length,160)), focused=t.Focused, state=browserWindow ? BrowserState(t) : State(t),
            value=dialog && t.Role=="toolbar" && t.Label.Contains(": ") ? t.Label.Substring(t.Label.IndexOf(": ")+2) : TextRole(t.Role) || t.Role=="combobox" || t.Role=="custom" ? new string((Read(t.Element,650)??"").Take(650).ToArray()) : "",
            webLink=t.Link.Length>0, heading=t.Heading, nav=t.Nav, link=t.Link, content=t.Content, tab=t.Tab, surface=Surface(t), width=t.Width, height=t.Height, x=t.Left+t.Width/2, y=t.Top+t.Height/2}).ToArray();
        revision=Guid.NewGuid().ToString("N");
        return new {status="ok", revision=revision, hwnd=captured.ToInt64(), pid=capturedPid, window=Title(captured), elements=rows, evidence=evidence, fileDialog=dialog,
            localDrives=dialog ? System.IO.DriveInfo.GetDrives().Where(d=>d.DriveType==System.IO.DriveType.Fixed)
                .Select(d=>d.Name.Substring(0,2).ToLowerInvariant()).ToArray() : new string[0], browser=Browser(), protectedContent=protectedContent};
    }
    // A question yields live facts from one control. The model cannot send a click or free-form answer.
    static object Describe(int id,string token) {
        if (!readOnly || revision.Length==0 || token!=revision || id<1 || id>targets.Count)
            return Blocked("Take a fresh observation.");
        revision="";
        var t=targets[id-1];
        if (!Visible(captured) || IsIconic(captured) || (requireFront && GetForegroundWindow()!=captured)
            || Pid(captured)!=capturedPid || !CanRead(t.Element) || t.Element.Current.Name!=t.Label
            || Runtime(t.Element)!=t.Runtime ||
            t.Element.Current.ControlType.ProgrammaticName.Substring(12).ToLowerInvariant()!=t.Role)
            return Blocked("The app or control changed. Ask again.");
        var root=AutomationElement.FromHandle(captured);
        var frame=root.Current.BoundingRectangle;
        var box=t.Element.Current.BoundingRectangle;
        if (box.IsEmpty || frame.IsEmpty || !frame.IntersectsWith(box))
            return Blocked("The control is no longer visible.");
        double x=(box.Left+box.Width/2-frame.Left)/frame.Width, y=(box.Top+box.Height/2-frame.Top)/frame.Height;
        string location=(y<.333 ? "upper" : y>.667 ? "lower" : "middle")
                       +" "+(x<.333 ? "left" : x>.667 ? "right" : "center");
        string state="";
        object pattern;
        if (t.Element.TryGetCurrentPattern(TogglePattern.Pattern,out pattern))
            state=((TogglePattern)pattern).Current.ToggleState.ToString();
        else if (t.Element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out pattern))
            state=((SelectionItemPattern)pattern).Current.IsSelected ? "selected" : "not selected";
        else if (t.Element.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out pattern))
            state=((ExpandCollapsePattern)pattern).Current.ExpandCollapseState.ToString();
        return new {status="ok",label=t.Label.Substring(0,Math.Min(t.Label.Length,160)),
                    role=t.Role,location=location,state=state};
    }

    static bool StillCurrent(TargetInfo t) {
        return GetForegroundWindow()==captured && Pid(captured)==capturedPid && Visible(captured)
            && CanRead(t.Element) && t.Element.Current.Name==t.Label && Runtime(t.Element)==t.Runtime
            && (t.Link.Length==0 || Destination(t.Element)==t.Link);
    }

    // A Unicode key pair goes only to the verified focused editor. Never fall back to clipboard paste.
    [StructLayout(LayoutKind.Sequential)]
    struct Key { public ushort vk, scan; public uint flags, time; public UIntPtr tag; }
    [StructLayout(LayoutKind.Explicit, Size=32)]
    struct Payload { [FieldOffset(0)] public Key key; [FieldOffset(0)] public Mouse mouse; }
    [StructLayout(LayoutKind.Sequential)]
    struct Input { public uint type; public Payload payload; }
    [DllImport("user32")] static extern uint SendInput(uint count, Input[] events, int size);
    [DllImport("user32")] static extern short GetAsyncKeyState(int key);
    static Input Unicode(char c, bool release) {
        return new Input {type=1, payload=new Payload {key=new Key {scan=c, flags=release?6u:4u,tag=(UIntPtr)0x4f435531}}};
    }
    static bool Interrupted() {
        return GetAsyncKeyState(27)<0 || GetAsyncKeyState(17)<0 || GetAsyncKeyState(18)<0 ||
               GetAsyncKeyState(91)<0 || GetAsyncKeyState(92)<0 || GetAsyncKeyState(1)<0;
    }
    static object TypeText(TargetInfo t,string value) {
        if (!TextRole(t.Role) || value.Length==0 || value.Length>200 || value.Any(Char.IsControl))
            return Blocked("Choose a short plain text value and an editable field.");
        var e=t.Element;
        // Preserve existing strict empty-field contract for TypeText; TypeAny handles general edits.
        if (Read(e,2048)!="") return Blocked("This field is not empty or cannot be verified.");
        e.SetFocus();
        Thread.Sleep(60);
        if (!StillCurrent(t) || !e.Current.HasKeyboardFocus || Read(e,2048)!="")
            return Blocked("The editor changed before typing.");
        foreach(char c in value) {
            if (Interrupted() || !StillCurrent(t) || !e.Current.HasKeyboardFocus)
                return Blocked("Typing paused. Check the partial text.");
            if (SendInput(2,new[]{Unicode(c,false),Unicode(c,true)},Marshal.SizeOf(typeof(Input)))!=2)
                return Failed("Windows refused text input.");
            Thread.Sleep(15);
        }
        for(int i=0;i<10;++i) {
            if (!StillCurrent(t)) break;
            if (Read(e,2048)==value) {
                typedPid=capturedPid;
                typedRuntime=t.Runtime;
                typedValue=value;
                return new {status="ok", verified=true, length=value.Length};
            }
            Thread.Sleep(50);
        }
        return Failed("Could not confirm the text. It will not be sent again.");
    }

    static int typedPid;
    static string typedRuntime, typedValue;

    static Input Virtual(ushort key, bool release) {
        return new Input {type=1, payload=new Payload {key=new Key {vk=key, flags=release?2u:0u,tag=(UIntPtr)0x4f435531}}};
    }
    static object UndoTyping(TargetInfo t) {
        if (typedPid!=capturedPid || typedRuntime!=t.Runtime || typedValue==null ||
            !t.Element.Current.HasKeyboardFocus || Read(t.Element,2048)!=typedValue ||
            !StillCurrent(t) || Interrupted()) return Blocked("The editor has changed.");
        typedValue=null;
        var pair = new[]{Virtual(17,false),Virtual(90,false),Virtual(90,true),Virtual(17,true)};
        if (SendInput(4,pair,Marshal.SizeOf(typeof(Input)))!=4) return Failed("Undo failed.");
        Thread.Sleep(220);
        if (!StillCurrent(t) || Read(t.Element,2048)!="") return Failed("Could not verify undo.");
        return new {status="ok",verified=true};
    }
    static object Press(TargetInfo t) {
        object p;
        if (t.Label.Length==0) return Blocked("An unnamed control cannot be verified.");
        if (t.Element.TryGetCurrentPattern(InvokePattern.Pattern,out p)) ((InvokePattern)p).Invoke();
        else if (t.Element.TryGetCurrentPattern(TogglePattern.Pattern,out p)) ((TogglePattern)p).Toggle();
        else if (t.Element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out p)) ((SelectionItemPattern)p).Select();
        else if (t.Element.TryGetCurrentPattern(ExpandCollapsePattern.Pattern,out p)) {
            var x=(ExpandCollapsePattern)p;
            if(x.Current.ExpandCollapseState==ExpandCollapseState.Collapsed) x.Expand();
            else x.Collapse();
        } else {
            // Safe physical-click fallback for visible controls without UIA Invoke (e.g. YouTube cards, WinUI/custom buttons).
            if (!StillCurrent(t) || t.Width<=0 || t.Height<=0)
                return Blocked("The control is no longer visible or current.");
            var center = new System.Drawing.Point(t.Left+t.Width/2, t.Top+t.Height/2);
            var cover = GetAncestor(WindowFromPoint(center), 2);
            if (cover != captured) {
                // If only our own floating bar overlaps an edit box, focus it via UIA without clicking our bar.
                if (Pid(cover) == owner && t.Role == "edit") {
                    try { t.Element.SetFocus(); return new {status="dispatched", verified=false, method="focus", link=t.Link}; }
                    catch (Exception) {}
                }
                return Blocked("The control is covered by another window.");
            }
            if (!Move(center, 0)) return Failed("Windows refused cursor movement.");
            Thread.Sleep(25);
            if (!StillCurrent(t) || GetAncestor(WindowFromPoint(center), 2) != captured)
                return Blocked("The target changed before clicking.");
            if (!Move(center, 2)) return Failed("Windows refused mouse press.");
            Thread.Sleep(20);
            Move(center, 4);
            return new {status="dispatched", verified=false, method="click", link=t.Link};
        }
        // A successful Invoke only acknowledges delivery. The caller verifies the requested outcome.
        return new {status="dispatched", verified=false, link=t.Link};
    }
    static object Act(string cmd,int id,string value,string token) {
        if (readOnly || revision.Length==0 || token!=revision || id<1 || id>targets.Count)
            return Blocked("Take a new snapshot.");
        revision="";
        var t=targets[id-1];
        if (Interrupted() || !StillCurrent(t)) return Blocked("The window or control changed.");
        if (cmd=="setCheck") {
            object pattern;
            if (protectedContent || t.Content || t.Role!="checkbox" || (value!="On" && value!="Off") ||
                !t.Element.TryGetCurrentPattern(TogglePattern.Pattern,out pattern))
                return Blocked("Cannot verify a native checkbox.");
            var check=(TogglePattern)pattern;
            var prior=check.Current.ToggleState;
            if (prior==ToggleState.Indeterminate || prior.ToString()==value || Interrupted() || !StillCurrent(t))
                return Blocked("Checkbox changed before dispatch.");
            check.Toggle();
            return new {status="dispatched",verified=false};
        }
        if (cmd=="equals" && TextRole(t.Role))
            return new {status="ok",matches=Read(t.Element,2048)==value};
        if (cmd=="undoTyping" && TextRole(t.Role)) return UndoTyping(t);
        if (cmd=="select") {
            object selection,toggle;
            if (protectedContent || t.Content || (t.Role!="listitem" && t.Role!="tabitem" && t.Role!="treeitem" && t.Role!="radiobutton")
                || (t.Role!="radiobutton" && t.Element.TryGetCurrentPattern(TogglePattern.Pattern,out toggle))
                || !t.Element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out selection)
                || ((SelectionItemPattern)selection).Current.IsSelected)
                return Blocked("Only unselected navigation items can be selected.");
            ((SelectionItemPattern)selection).Select();
            return new {status="dispatched",verified=false};
        }
        if (cmd=="press") return Press(t);
        if (cmd=="type") return TypeText(t,value);
        return Blocked("Unsupported control.");
    }
}
