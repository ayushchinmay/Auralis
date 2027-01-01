using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;

static partial class DesktopHost {
    static bool protectedContent;
    static bool Surface(TargetInfo t) {
        return (t.Role=="group" || t.Role=="pane" || t.Role=="custom" || t.Role=="image")
            && t.Width>=180 && t.Height>=160;
    }
    static bool Current(string token) {
        return !readOnly && token.Length>0 && token==revision && Visible(captured) && !IsIconic(captured)
            && Pid(captured)==capturedPid && GetForegroundWindow()==captured && !Interrupted();
    }
    static object Refocus(string token) {
        if (token!=revision || readOnly || token.Length==0 || !Visible(captured) ||
            Pid(captured)!=capturedPid || IsIconic(captured)) return Blocked("The window changed.");
        if (Pid(GetForegroundWindow())==owner && !Interrupted()) Focus(captured);
        if (!Current(token)) return Blocked("The active window changed. Bring the target forward.");
        return new {status="ok"};
    }
    [DllImport("user32")] static extern bool PostMessage(IntPtr h,uint msg,IntPtr w,IntPtr l);
    [DllImport("user32")] static extern bool IsWindow(IntPtr h);
    static object CloseTarget(string token,string app) {
        var matches=Find(app);
        if (matches.Count!=1 || !matches[0].Matches(captured) || !Current(token))
            return Blocked("The named app is not in front.");
        revision="";
        if (!PostMessage(captured,0x10,Zero,Zero)) return Failed("Windows refused the close request.");
        for(int i=0;i<25;i++) {
            Thread.Sleep(70);
            if (!IsWindow(captured) || !IsWindowVisible(captured))
                return new {status="ok",verified=true};
        }
        return Blocked("Window still open. Check for a save prompt.");
    }
    static object ScrollTarget(string token,string direction) {
        if ((direction!="up" && direction!="down") || !Current(token))
            return Blocked("No verified scroll target.");
        var condition=new AndCondition(new PropertyCondition(AutomationElement.IsScrollPatternAvailableProperty,true),
            new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false));
        var root=AutomationElement.FromHandle(captured);
        var regions=root.FindAll(TreeScope.Descendants,condition).Cast<AutomationElement>()
            .OrderByDescending(e=>e.Current.BoundingRectangle.Width*e.Current.BoundingRectangle.Height);
        foreach (var e in regions) {
            object obj;
            if(!CanRead(e) || !e.TryGetCurrentPattern(ScrollPattern.Pattern,out obj))continue;
            var scroll=(ScrollPattern)obj;
            var before=scroll.Current.VerticalScrollPercent;
            if (!scroll.Current.VerticallyScrollable || before<0) continue;
            if (!Current(token))return Blocked("Window changed.");
            revision="";
            scroll.Scroll(ScrollAmount.NoAmount,direction=="down"?ScrollAmount.LargeIncrement:ScrollAmount.LargeDecrement);
            for(int i=0;i<12 && GetForegroundWindow()==captured;i++) {
                Thread.Sleep(50);
                var after=scroll.Current.VerticalScrollPercent;
                if (after>=0 && (direction=="down"?after>before:after<before))
                    return new {status="ok",verified=true};
            }
            return Failed("No verified scroll change.");
        }
        return Blocked("No scrollable region exposed.");
    }

    static bool InToolbar(AutomationElement e) {
        var walker=TreeWalker.ControlViewWalker;
        for(int i=0;i<12;i++) {
            e=walker.GetParent(e);
            if (e==null || e.Current.ControlType==ControlType.Document) return false;
            if (e.Current.ControlType==ControlType.ToolBar) return true;
        }
        return false;
    }
    static bool Browser() {
        try {
            return targets.Any(t=>t.Role=="tabitem" && !t.Content) &&
                   targets.Any(t=>t.Role=="edit" && InToolbar(t.Element));
        } catch (ElementNotAvailableException) { return false; }
    }
    static bool TabMatch(TargetInfo item,string tab) {
        return item.Role=="tabitem" && !item.Content && item.Runtime==tab && State(item)=="selected";
    }
    static object TabAction(string token,int id,string verb,string app) {
        if (!Current(token) || !Browser() || id<1 || id>targets.Count)
            return Blocked("No active browser tab to act on.");
        if (app.Length>0) {
            var matches=Find(app);
            if(matches.Count!=1 || !matches[0].Matches(captured)) return Blocked("That browser is not in front.");
        }
        var item=targets[id-1];
        var tabs=targets.Where(t=>t.Role=="tabitem" && !t.Content).ToList();
        var active=tabs.Where(t=>State(t)=="selected").ToList();
        if (active.Count!=1 || item.Content || item.Tab.Length==0)
            return Blocked("I can’t identify the active tab.");
        var selected=active[0].Runtime;
        bool closing=verb=="close";
        if (closing && tabs.Count<2) return Blocked("That’s the last tab. I left the window open.");
        if (closing) {
            if (item.Role!="button" || item.Tab!=selected ||
                !new[]{"Close","Close tab"}.Contains(item.Label,StringComparer.OrdinalIgnoreCase))
                return Blocked("This button does not belong to the active tab.");
        } else if (verb!="select" || item.Role!="tabitem") return Blocked("Not a tab action.");
        // Re-read ownership and selection after the animated approach. Never send a window
        // shortcut or WM_CLOSE if the tab provider is missing or changes under us.
        var fresh=Scan(captured).ToList();
        if (!fresh.Any(t=>TabMatch(t,selected)) ||
            !fresh.Any(t=>t.Runtime==item.Runtime && t.Tab==item.Tab && !t.Content) ||
            !fresh.Where(t=>t.Role=="tabitem" && !t.Content).Select(t=>t.Runtime)
                .SequenceEqual(tabs.Select(t=>t.Runtime)) || !Current(token) ||
            !StillCurrent(item) || !TabMatch(active[0],selected))
            return Blocked("The tabs changed before I could act.");
        object pattern;
        revision="";
        if (closing && item.Element.TryGetCurrentPattern(InvokePattern.Pattern,out pattern)) {
            ((InvokePattern)pattern).Invoke();
        } else if (!closing && item.Element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out pattern)) {
            ((SelectionItemPattern)pattern).Select();
        } else return Blocked("The browser did not expose this tab action.");
        var expected=tabs.Where(t=>!closing || t.Runtime!=selected).Select(t=>t.Runtime).ToArray();
        for (int i=0;i<12;i++) {
            Thread.Sleep(95);
            if (GetForegroundWindow()!=captured || Pid(captured)!=capturedPid) break;
            var remaining=Scan(captured).Where(t=>t.Role=="tabitem" && !t.Content).ToList();
            if (expected.SequenceEqual(remaining.Select(t=>t.Runtime)) &&
                remaining.Any(t=>State(t)=="selected" && (closing || t.Runtime==item.Runtime)))
                return new {status="ok", verified=true, count=remaining.Count};
        }
        return Failed("Tab change not verified. I won’t repeat it.");
    }
    static bool KeyPair(ushort key, bool ctrl) {
        var keys=ctrl ? new[]{Virtual(17,false),Virtual(key,false),Virtual(key,true),Virtual(17,true)}
                      : new[]{Virtual(key,false),Virtual(key,true)};
        return SendInput((uint)keys.Length,keys,Marshal.SizeOf(typeof(Input)))==keys.Length;
    }
    static bool SearchResult(string address,string query) {
        if(String.IsNullOrEmpty(address))return false;
        if(!address.Contains("://"))address="https://"+address;
        Uri u;
        if (!Uri.TryCreate(address,UriKind.Absolute,out u) || u.Scheme!="https" ||
            u.UserInfo.Length>0 || u.Query.Length==0) return false;
        return u.Query.Substring(1).Split('&').Any(part=>{
            int i=part.IndexOf('=');
            return i>0 && String.Equals(Uri.UnescapeDataString(part.Substring(i+1).Replace('+',' ')),
                                        query,StringComparison.OrdinalIgnoreCase);
        });
    }
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW")]
    static extern IntPtr SendHistory(IntPtr hwnd,uint message,IntPtr source,IntPtr command,
                                     uint flags,uint timeout,out IntPtr result);
    static object PageHistory(string token,string direction,string address,string tab) {
        if (!Current(token) || protectedContent || !Browser() || tab.Length==0 || address.Length==0 ||
            (direction!="back" && direction!="forward")) return Blocked("No verified browser history action.");
        var buttons=targets.Where(t=>!t.Content && t.Role=="button" &&
            String.Equals(t.Label,direction,StringComparison.OrdinalIgnoreCase) && InToolbar(t.Element)).ToList();
        object pattern=null;
        if (buttons.Count>1 || (buttons.Count==1 && (!buttons[0].Element.Current.IsEnabled ||
            !buttons[0].Element.TryGetCurrentPattern(InvokePattern.Pattern,out pattern))))
            return Blocked("Browser history button unavailable.");
        if (targets.Count(t=>!t.Content && t.Role=="edit" && InToolbar(t.Element) &&
                !t.Element.Current.HasKeyboardFocus && Read(t.Element,2048)==address)!=1 ||
            !targets.Any(t=>TabMatch(t,tab)) || (buttons.Count==1 && !StillCurrent(buttons[0])) ||
            !Current(token) || !Browser() || Pid(captured)!=capturedPid)
            return Blocked("Browser page changed before navigation.");
        revision="";
        if (buttons.Count==1) ((InvokePattern)pattern).Invoke();
        else {
            // Hidden toolbar control. Send one WM_APPCOMMAND to the verified window only.
            IntPtr result;
            if (SendHistory(captured,0x0319,captured,new IntPtr((direction=="back"?1:2)<<16),
                            2,1500,out result)==IntPtr.Zero)
                return Blocked("History command unconfirmed.");
        }
        return new {status="dispatched"};
    }
    static object PageLink(string token,int id,string destination,string address,string tab) {
        if (!Current(token) || protectedContent || !Browser() || id<1 || id>targets.Count ||
            tab.Length==0 || address.Length==0 || destination.Length==0)
            return Blocked("No verified page.");
        var item=targets[id-1];
        object pattern;
        if (item.Role!="hyperlink" || !item.Content || item.Link!=destination || item.Runtime.Length==0 ||
            !item.Element.TryGetCurrentPattern(InvokePattern.Pattern,out pattern))
            return Blocked("No directly invokable link.");
        if (!PageHit(item) || !targets.Any(t=>TabMatch(t,tab)) ||
            !targets.Any(t=>!t.Content && t.Role=="edit" && InToolbar(t.Element)
                && !t.Element.Current.HasKeyboardFocus && Read(t.Element,2048)==address) ||
            !StillCurrent(item) || !Current(token))
            return Blocked("The page or link changed or is covered.");
        revision="";
        ((InvokePattern)pattern).Invoke();
        return new {status="dispatched",verified=false,link=destination};
    }
    static bool PageHit(TargetInfo item) {
        if (!item.Content || item.Runtime.Length==0) return false;
        var rect=item.Element.Current.BoundingRectangle;
        if(rect.IsEmpty || rect.Width<=0 || rect.Height<=0) return false;
        var pt=new Point((int)(rect.Left+rect.Width/2),(int)(rect.Top+rect.Height/2));
        if (GetAncestor(WindowFromPoint(pt),2)!=captured) return false;
        var node=AutomationElement.FromPoint(new System.Windows.Point(pt.X,pt.Y));
        for(int depth=0;node!=null && depth<8;depth++) {
            if(node.Current.IsPassword) break;
            if(Runtime(node)==item.Runtime) return true;
            if(node.Current.ControlType==ControlType.Document) break;
            node=TreeWalker.RawViewWalker.GetParent(node);
        }
        return false;
    }
    // A keyboard action is bound to the live focused editor. A point hit
    // can come from a different UIA provider than the document scan.
    static bool EditorAt(TargetInfo field,AutomationElement node) {
        if(node==null || !CanRead(node) || field.Runtime.Length==0) return false;
        var a=field.Element.Current;
        var b=node.Current;
        var rect=a.BoundingRectangle;
        return !rect.IsEmpty && rect.Width>0 && rect.Height>0 &&
            a.ProcessId!=0 && a.ProcessId==b.ProcessId && a.ControlType==b.ControlType &&
            field.Label.Length>0 && b.Name==field.Label && rect==b.BoundingRectangle &&
            GetAncestor(WindowFromPoint(new Point((int)(rect.Left+rect.Width/2),
                (int)(rect.Top+rect.Height/2))),2)==captured;
    }
    static bool SearchFocus(TargetInfo field) {
        if (!field.Element.Current.HasKeyboardFocus) return false;
        var focus=AutomationElement.FocusedElement;
        if (!EditorAt(field,focus) || !focus.Current.HasKeyboardFocus) return false;
        if (Runtime(focus)==field.Runtime) return true;
        var rect=focus.Current.BoundingRectangle;
        var hit=AutomationElement.FromPoint(new System.Windows.Point(rect.Left+rect.Width/2,rect.Top+rect.Height/2));
        return hit!=null && Runtime(hit)==Runtime(focus) && field.Element.Current.HasKeyboardFocus;
    }
    static Func<string,object> pendingSearch;
    static object PageSearch(string token,int id,string query,string address,string tab) {
        if (!Current(token) || !Browser() || protectedContent || query.Length<1 || query.Length>160 ||
            query.Any(Char.IsControl) || id<1 || id>targets.Count || tab.Length==0 || address.Length==0)
            return Blocked("Search context unavailable.");
        var field=targets[id-1];
        var bars=targets.Where(t=>!t.Content && t.Role=="edit" && InToolbar(t.Element)
            && Read(t.Element,2048)==address).ToList();
        var selected=targets.Where(t=>TabMatch(t,tab)).ToList();
        if (bars.Count!=1) return Blocked("Search page address changed or unavailable.");
        if (selected.Count!=1) return Blocked("Search tab changed.");
        if (!field.Content || (field.Role!="edit" && field.Role!="combobox") || !StillCurrent(field))
            return Blocked("Search field identity changed.");
        if (!PageHit(field)) {
            var rect=field.Element.Current.BoundingRectangle;
            if(rect.IsEmpty) return Blocked("Search field no longer visible.");
            var hit=AutomationElement.FromPoint(new System.Windows.Point(rect.Left+rect.Width/2,rect.Top+rect.Height/2));
            if(!EditorAt(field,hit)) return Blocked("Search field geometry, owner or label changed.");
        }
        var initial=Read(field.Element,512);
        if (!String.IsNullOrEmpty(initial)) return Blocked("Search field already contains text.");
        // Some providers expose a value only after focus. Require an actual
        // empty string after focus, before either write path can run.
        if (!Current(token)) return Blocked("Search window changed.");
        Func<bool> same=()=>Current(token) && StillCurrent(field) && TabMatch(selected[0],tab)
            && Read(bars[0].Element,2048)==address && SearchFocus(field) && Current(token);
        field.Element.SetFocus();
        Thread.Sleep(80);
        if (!same()) return Blocked("Search field focus or tab changed.");
        var focusedValue=Read(field.Element,512);
        if (focusedValue==null) return Blocked("Cannot read the focused search "+field.Role+".");
        if (focusedValue!="") return Blocked("Focused search field already contains text.");
        object writer;
        if (field.Element.TryGetCurrentPattern(ValuePattern.Pattern,out writer) &&
            !((ValuePattern)writer).Current.IsReadOnly) {
            var edit=(ValuePattern)writer;
            if (!same() || edit.Current.Value!="") return Blocked("Search field changed.");
            edit.SetValue(query);
        } else {
            foreach(char c in query) {
                if (!same() ||
                    SendInput(2,new[]{Unicode(c,false),Unicode(c,true)},Marshal.SizeOf(typeof(Input)))!=2)
                    return Blocked("Typing interrupted.");
                Thread.Sleep(18);
            }
        }
        // The browser may publish accessibility values after the input queue drains.
        // Wait only for an exact prefix to catch up. Never repeat the input.
        for (int attempt=0;attempt<12;attempt++) {
            Thread.Sleep(100);
            if (!same()) return Blocked("Page or focus changed. Nothing submitted.");
            string typed=Read(field.Element,512);
            if (typed==query) break;
            if (typed==null || !query.StartsWith(typed,StringComparison.Ordinal))
                return Blocked("Search text differed. Nothing submitted.");
            if (attempt==11) return Blocked("Search text incomplete. Nothing submitted.");
        }
        // Only the immediately following request can submit this field and text.
        string grant=Guid.NewGuid().ToString("N");
        pendingSearch=key=>key==grant && Current(token) && TabMatch(selected[0],tab)
            ? SubmitSearch(token,field,query,same)
            : Blocked("Search context changed. Nothing submitted.");
        return new {status="ready",grant=grant};
    }
    static object SubmitSearch(string token,TargetInfo field,string query,Func<bool> same) {
        if (!same() || Read(field.Element,512)!=query)
            return Blocked("Search field changed. Nothing submitted.");
        var buttons=targets.Where(t=>t.Content && t.Role=="button" &&
            (String.Equals(t.Label,"Search",StringComparison.OrdinalIgnoreCase) ||
             String.Equals(t.Label,"Find",StringComparison.OrdinalIgnoreCase)) &&
            Math.Abs(t.Top+t.Height/2-field.Top-field.Height/2)<field.Height/2 &&
            Math.Abs(t.Left-field.Left-field.Width)<=field.Height).ToList();
        object submit;
        if (buttons.Count>1) return Blocked("Ambiguous search buttons. Nothing submitted.");
        if (buttons.Count==1 && buttons[0].Element.TryGetCurrentPattern(InvokePattern.Pattern,out submit)) {
            var button=buttons[0];
            if (!StillCurrent(button) || !PageHit(button) || !same() ||
                Read(field.Element,512)!=query || !Current(token))
                return Blocked("Search controls changed. Nothing submitted.");
            revision="";
            ((InvokePattern)submit).Invoke();
        } else if (Read(field.Element,512)!=query || !same() || !KeyPair(13,false))
            return Blocked("Could not verify search submission.");
        revision="";
        return new {status="dispatched"};
    }
    static object Search(string token,string query) {
        if (query.Length<1 || query.Length>160 || query.Any(Char.IsControl) ||
            !Browser() || !Current(token)) return Blocked("A browser toolbar must be in front.");
        int count=targets.Count(t=>t.Role=="tabitem" && !t.Content);
        if (!Current(token) || !KeyPair(84,true)) return Failed("Could not open a new tab.");
        // Toolbar providers can be replaced during navigation. Retry observation only.
        TargetInfo field=null;
        int tabs=0;
        for (int i=0;i<3 && Current(token);i++) {
            Thread.Sleep(180);
            try {
                var fresh=Scan(captured).ToList();
                tabs=fresh.Count(t=>t.Role=="tabitem" && !t.Content);
                var candidate=fresh.FirstOrDefault(t=>!t.Content && t.Role=="edit" && InToolbar(t.Element)
                    && t.Element.Current.HasKeyboardFocus);
                if (tabs==count+1 && candidate!=null && Read(candidate.Element,512)=="") {
                    field=candidate;
                    break;
                }
            } catch (ElementNotAvailableException) {}
        }
        if (field==null || !Current(token) || protectedContent)
            return Blocked("Could not verify an empty new tab ("+count+" to "+tabs+" tabs).");
        // Use the browser's search mode so text is never interpreted as a command or URL.
        if(!KeyPair(75,true))return Blocked("Search shortcut failed.");
        Thread.Sleep(120);
        if (!Current(token) || !CanRead(field.Element) || !field.Element.Current.HasKeyboardFocus)
            return Blocked("The search field changed.");
        string prefix=Read(field.Element,512);
        if(prefix!="" && prefix!="?" && prefix!="? ")return Blocked("Search field is not empty.");
        foreach(char c in query) {
            if (!Current(token) || !field.Element.Current.HasKeyboardFocus || !CanRead(field.Element)
                || SendInput(2,new[]{Unicode(c,false),Unicode(c,true)},Marshal.SizeOf(typeof(Input)))!=2)
                return Blocked("Typing stopped before submission.");
            Thread.Sleep(18);
        }
        Thread.Sleep(100);
        string entered=Read(field.Element,512);
        if ((entered!=prefix+query && entered!=query) || !field.Element.Current.HasKeyboardFocus ||
            !InToolbar(field.Element) || !Current(token) || !KeyPair(13,false))
            return Blocked("Search text could not be verified. Nothing submitted.");
        revision="";
        for(int i=0;i<45 && GetForegroundWindow()==captured;i++) {
            Thread.Sleep(120);
            if (CanRead(field.Element) && !field.Element.Current.HasKeyboardFocus &&
                InToolbar(field.Element) && SearchResult(Read(field.Element,2048),query))
                return new {status="ok", verified=true,
                    offline=!System.Net.NetworkInformation.NetworkInterface.GetIsNetworkAvailable()};
        }
        return Failed("Search sent once. Could not confirm the results address.");
    }
    [DllImport("user32")] static extern bool PrintWindow(IntPtr hwnd,IntPtr dc,uint flags);
    static Rectangle Frame() {
        var b=AutomationElement.FromHandle(captured).Current.BoundingRectangle;
        return new Rectangle((int)b.Left,(int)b.Top,(int)b.Width,(int)b.Height);
    }
    static Rectangle imageFrame;
    static string imageRevision;
    static object CheckControl(string token,int id) {
        if (!Current(token) || protectedContent || id<1 || id>targets.Count)
            return Blocked("The window changed.");
        var t=targets[id-1];
        if (!StillCurrent(t) || t.Label.Length==0 || t.Role!="button")
            return Blocked("The control changed.");
        var pos=new System.Windows.Point(t.Left+t.Width/2,t.Top+t.Height/2);
        if (!t.Element.Current.BoundingRectangle.Contains(pos))
            return Blocked("The target moved.");
        var e=AutomationElement.FromPoint(pos);
        for (int depth=0;depth<6 && e!=null;depth++) {
            if(e.Current.IsPassword) break;
            if (Runtime(e)==t.Runtime && e.Current.Name==t.Label && Current(token))
                return new {status="ok",id=id,label=t.Label};
            if (e.Current.ControlType==ControlType.Button || e.Current.ControlType==ControlType.Hyperlink)
                return Blocked("A different control is under the pointer. Nothing pressed.");
            e=TreeWalker.ControlViewWalker.GetParent(e);
        }
        return Blocked("I can’t read that control. Please select it yourself.");
    }
    static bool Observing(string token) {
        var front=GetForegroundWindow();
        return token.Length>0 && token==revision && requireFront && !protectedContent &&
            (front==captured || (Pid(front)==owner && Target()==captured)) &&
            Visible(captured) && !IsIconic(captured) && Pid(captured)==capturedPid;
    }
    static object Capture(string token,bool contentOnly=false,bool observe=false,int? zone=null,bool overview=false) {
        if (observe) readOnly=true;
        if (!(observe ? Observing(token) : Current(token)) || protectedContent)
            return Blocked("The window is unavailable or protected.");
        var root=AutomationElement.FromHandle(captured);
        if(root.FindFirst(TreeScope.Descendants, new PropertyCondition(
                AutomationElement.IsPasswordProperty,true))!=null)
            return Blocked("Visual lookup disabled on windows with password fields.");
        var b=Frame();
        if(zone.HasValue && (zone.Value<0 || zone.Value>=48 || token!=imageRevision || b!=imageFrame))
            return Blocked("Zone unavailable or window moved.");
        if(b.Width<100 || b.Height<70 || b.Width>6000 || b.Height>4000) return Blocked("Resize this window first.");
        // Print only this window into memory. Never capture the whole desktop or overlay.
        using(var pixels=new Bitmap(b.Width,b.Height))
        using(var g=Graphics.FromImage(pixels)) {
            IntPtr dc=g.GetHdc();
            bool ok;
            try { ok=PrintWindow(captured,dc,2); } finally { g.ReleaseHdc(dc); }
            if(!ok || !(observe ? Observing(token) : Current(token)) || Frame()!=b) return Blocked("Window capture failed.");
            var crop=new Rectangle(0,0,b.Width,b.Height);
            if(zone.HasValue) {
                // 8 by 6 cells. Include one adjacent cell on each side so
                // controls crossing a boundary keep their surrounding context.
                int col=zone.Value%8, row=zone.Value/8;
                crop=Rectangle.FromLTRB(Math.Max(0,col-1)*b.Width/8,Math.Max(0,row-1)*b.Height/6,
                    Math.Min(8,col+2)*b.Width/8,Math.Min(6,row+2)*b.Height/6);
            }
            if (contentOnly) {
                var doc=targets.Where(t=>t.Content && t.Role=="document")
                               .OrderByDescending(t=>(long)t.Width*t.Height).FirstOrDefault();
                if(doc==null || !StillCurrent(doc)) return Blocked("Document not visible.");
                crop.Intersect(new Rectangle(doc.Left-b.Left,doc.Top-b.Top,doc.Width,doc.Height));
                if(crop.Width<100 || crop.Height<70) return Blocked("Document too small.");
            }
            double scale=Math.Min(1,(overview?448.0:contentOnly?1050.0:1500.0)/Math.Max(crop.Width,crop.Height));
            using(var source=pixels.Clone(crop,pixels.PixelFormat))
            using(var scaled=new Bitmap(source,(int)(crop.Width*scale),(int)(crop.Height*scale)))
            using(var stream=new MemoryStream()) {
                scaled.Save(stream,ImageFormat.Jpeg);
                if (stream.Length>700000) return Blocked("Image too large.");
                imageFrame=b;
                imageRevision=contentOnly || observe ? null : token;
                return new {status="ok", image=Convert.ToBase64String(stream.ToArray()),
                    size=new[]{b.Width,b.Height}, origin=new[]{b.Left,b.Top},
                    crop=new[]{crop.X,crop.Y,crop.Width,crop.Height}};
            }
        }
    }
    static object PointLabel(string token,string point) {
        if(!Current(token) || protectedContent || imageFrame.IsEmpty || Frame()!=imageFrame)
            return Blocked("The window changed.");
        int[] xy=Json.Deserialize<int[]>(point);
        if (xy.Length!=2 || xy.Any(x=>x<0 || x>=1000)) return Blocked("Invalid point.");
        var e=AutomationElement.FromPoint(new System.Windows.Point(
            imageFrame.Left+xy[0]*imageFrame.Width/1000,imageFrame.Top+xy[1]*imageFrame.Height/1000));
        for(int i=0;i<6 && e!=null;i++) {
            if (e.Current.IsPassword) break;
            if(!String.IsNullOrWhiteSpace(e.Current.Name)) {
                int idx=targets.FindIndex(t=>t.Runtime==Runtime(e));
                if(idx<0 && e.Current.ControlType==ControlType.Button && CanRead(e)) {
                    var parent=e;
                    var root=Runtime(AutomationElement.FromHandle(captured));
                    for(int depth=0;parent!=null && depth<35;depth++) {
                        if(Runtime(parent)==root) {
                            targets.Add(new TargetInfo {Element=e,Runtime=Runtime(e),Label=e.Current.Name,Role="button"});
                            idx=targets.Count-1;
                            break;
                        }
                        parent=TreeWalker.ControlViewWalker.GetParent(parent);
                    }
                }
                if(idx<0 || !StillCurrent(targets[idx]) || targets[idx].Role!="button") break;
                return new {status="ok",label=e.Current.Name,id=idx+1,role="button",focused=e.Current.HasKeyboardFocus,
                    x=imageFrame.Left+xy[0]*imageFrame.Width/1000, y=imageFrame.Top+xy[1]*imageFrame.Height/1000};
            }
            e=TreeWalker.ControlViewWalker.GetParent(e);
        }
        return Blocked("I cannot read that point. Please select the control yourself.");
    }
    static object PointerControl(string token) {
        if (!Observing(token) || protectedContent)
            return Blocked("The window is unavailable or protected.");
        Point pt;
        if (!GetCursorPos(out pt)) return Blocked("Cursor position unavailable.");
        if (GetAncestor(WindowFromPoint(pt), 2) != captured)
            return Blocked("Pointer is not over the observed window.");
        AutomationElement e = null;
        try { e = AutomationElement.FromPoint(new System.Windows.Point(pt.X, pt.Y)); }
        catch (ElementNotAvailableException) { return Blocked("Control unavailable."); }
        object fallback = null;
        for (int i = 0; i < 8 && e != null; i++) {
            try {
                if (e.Current.IsPassword) return Blocked("Protected control.");
                var ct = e.Current.ControlType;
                string role = ct == null ? "custom" : ct.ProgrammaticName.Substring(12).ToLowerInvariant();
                string name = (e.Current.Name ?? "").Trim();
                bool interactive = role == "button" || role == "hyperlink" || role == "menuitem" ||
                    role == "tabitem" || role == "checkbox" || role == "radiobutton" ||
                    role == "combobox" || role == "slider" || role == "togglebutton" ||
                    role == "splitbutton" || role == "edit";
                if (name.Length > 0 && role != "window" && role != "pane" && role != "group" &&
                    (CanRead(e) || DisplayLabel(e))) {
                    var info = new {status="ok", label=name.Substring(0, Math.Min(name.Length, 160)),
                        role=role, runtime=Runtime(e), x=pt.X, y=pt.Y};
                    if (interactive) return info;
                    if (fallback == null) fallback = info;
                }
                e = TreeWalker.ControlViewWalker.GetParent(e);
            } catch (ElementNotAvailableException) { break; }
        }
        return fallback ?? Blocked("No readable control under pointer.");
    }
    static object ClickPoint(string token, string point) {
        if (!Current(token) || protectedContent || imageFrame.IsEmpty || Frame() != imageFrame)
            return Blocked("The window changed.");
        var root = AutomationElement.FromHandle(captured);
        if (root.FindFirst(TreeScope.Descendants, new PropertyCondition(
                AutomationElement.IsPasswordProperty, true)) != null)
            return Blocked("Visual click disabled on windows with password fields.");
        int[] xy = Json.Deserialize<int[]>(point);
        if (xy == null || xy.Length != 2 || xy.Any(v => v < 0 || v >= 1000))
            return Blocked("Invalid point.");
        Point pt = new Point(
            imageFrame.Left + xy[0] * imageFrame.Width / 1000,
            imageFrame.Top + xy[1] * imageFrame.Height / 1000);
        if (GetAncestor(WindowFromPoint(pt), 2) != captured)
            return Blocked("Point is covered by another window.");
        var hit = AutomationElement.FromPoint(new System.Windows.Point(pt.X, pt.Y));
        if (hit != null) {
            if (hit.Current.IsPassword || InToolbar(hit))
                return Blocked("Visual click is limited to page or canvas surfaces.");
            var ct = hit.Current.ControlType;
            if ((ct == ControlType.Button || ct == ControlType.Hyperlink || ct == ControlType.MenuItem)
                && !String.IsNullOrWhiteSpace(hit.Current.Name))
                return Blocked("Point is a named UI control; use accessible press instead.");
        }
        Rectangle patch = Rectangle.Intersect(imageFrame, new Rectangle(pt.X - 18, pt.Y - 18, 36, 36));
        if (patch.Width < 12 || patch.Height < 12) return Blocked("Point near window boundary.");
        using (var before = Crop(patch)) {
            if (!Move(pt, 0)) return Failed("Windows refused cursor movement.");
            Thread.Sleep(25);
            if (!Current(token) || Frame() != imageFrame || GetAncestor(WindowFromPoint(pt), 2) != captured)
                return Blocked("The target changed before clicking.");
            revision = "";
            if (!Move(pt, 2)) return Failed("Windows refused mouse press.");
            Thread.Sleep(25);
            Move(pt, 4);
            Thread.Sleep(280);
            int changed = 0, sampled = 0;
            using (var after = Crop(patch)) {
                for (int y = 0; y < patch.Height; y += 3) {
                    for (int x = 0; x < patch.Width; x += 3) {
                        sampled++;
                        if (before.GetPixel(x, y) != after.GetPixel(x, y)) changed++;
                    }
                }
            }
            return new {status="ok", verified=changed >= 8, changed=changed, sampled=sampled, x=pt.X, y=pt.Y};
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    struct Mouse { public int x,y; public uint data,flags,time; public UIntPtr tag; }
    [DllImport("user32")] static extern int GetSystemMetrics(int what);
    [DllImport("user32")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32")] static extern IntPtr GetAncestor(IntPtr hwnd,uint flags);
    [DllImport("user32")] static extern bool GetCursorPos(out Point point);
    static bool Move(Point point,uint flags) {
        var m=new Mouse { flags=0xc001|flags,tag=(UIntPtr)0x4f435531,
            x=(int)Math.Round((point.X-GetSystemMetrics(76))*65535.0/(GetSystemMetrics(78)-1)),
            y=(int)Math.Round((point.Y-GetSystemMetrics(77))*65535.0/(GetSystemMetrics(79)-1)) };
        return SendInput(1,new[]{new Input {type=0,payload=new Payload {mouse=m}}},Marshal.SizeOf(typeof(Input)))==1;
    }
    static bool Over(TargetInfo target, Point p) {
        if(GetAncestor(WindowFromPoint(p),2)!=captured) return false;
        var e=AutomationElement.FromPoint(new System.Windows.Point(p.X,p.Y));
        // Some providers return only the hosting pane for every point. In that case
        // validate the labeled surface under that pane and rule out competing controls.
        if(e!=null && e.Current.ControlType==ControlType.Pane && !e.Current.IsPassword &&
           target.Element.Current.BoundingRectangle.Contains(new System.Windows.Point(p.X,p.Y))) {
            var child=target.Element;
            for(int i=0;child!=null && i<12;i++) {
                if(Runtime(child)==Runtime(e)) {
                    return !targets.Any(other=>other!=target && other.Role!="group" && other.Role!="pane"
                        && other.Left<=p.X && other.Top<=p.Y && other.Left+other.Width>p.X && other.Top+other.Height>p.Y);
                }
                child=TreeWalker.ControlViewWalker.GetParent(child);
            }
        }
        for(int i=0;i<5 && e!=null;i++) {
            if(e.Current.IsPassword) return false;
            if(Runtime(e)==target.Runtime)return true;
            if(e.Current.ControlType!=ControlType.Pane && e.Current.ControlType!=ControlType.Custom &&
               e.Current.ControlType!=ControlType.Image) break;
            e=TreeWalker.ControlViewWalker.GetParent(e);
        }
        return false;
    }
    static List<Point> PathPoints(Rectangle area,int[][] coords) {
        var trail=new List<Point>();
        foreach(int[] xy in coords) {
            if(xy.Length!=2 || xy.Any(v=>v<0 || v>1000))return null;
            Point p=new Point(area.X+xy[0]*area.Width/1000,area.Y+xy[1]*area.Height/1000);
            if(trail.Count>0) {
                Point a=trail.Last();
                int n=Math.Max(Math.Abs(a.X-p.X),Math.Abs(a.Y-p.Y))/9+1;
                for(int i=1;i<n;i++)trail.Add(new Point(a.X+(p.X-a.X)*i/n,a.Y+(p.Y-a.Y)*i/n));
            }
            trail.Add(p);
        }
        return trail;
    }
    static Bitmap Crop(Rectangle b) {
        var image=new Bitmap(b.Width,b.Height);
        using(var g=Graphics.FromImage(image))g.CopyFromScreen(b.Location,Point.Empty,b.Size);
        return image;
    }
    static bool CurrentSurface(TargetInfo t) {
        return StillCurrent(t) || (!t.Content && t.Role=="pane" && GetForegroundWindow()==captured &&
            Pid(captured)==capturedPid && Visible(captured) && LegacyCanvas(t.Element) &&
            t.Element.Current.Name==t.Label && Runtime(t.Element)==t.Runtime);
    }
    static Rectangle SketchArea(TargetInfo t) {
        var bounds=t.Element.Current.BoundingRectangle;
        var b=Rectangle.Intersect(Frame(),new Rectangle((int)bounds.Left,(int)bounds.Top,(int)bounds.Width,(int)bounds.Height));
        if (b.Width<180 || b.Height<160 || b.Width>6000 || b.Height>4000) return Rectangle.Empty;
        // Legacy panes can include a workspace margin around the drawable sheet.
        int extent=Math.Min(b.Width,b.Height);
        int side=Math.Min(800,LegacyCanvas(t.Element) ? extent*2/3 : extent*4/5);
        return new Rectangle(b.X+(b.Width-side)/2,b.Y+(b.Height-side)/2,side,side);
    }

    static object BlankSurface(string token,int id) {
        if (!Current(token) || protectedContent || id<1 || id>targets.Count)
            return Blocked("The drawing surface changed.");
        var t=targets[id-1];
        if (!Surface(t) || !CurrentSurface(t) || t.Label.IndexOf("canvas",StringComparison.OrdinalIgnoreCase)<0)
            return Blocked("I couldn’t verify a drawing canvas.");
        var area=SketchArea(t);
        if (area.IsEmpty || !Over(t,new Point(area.Left+area.Width/2,area.Top+area.Height/2)))
            return Blocked("The canvas is covered.");
        // Distinguish a verified nonempty canvas from an unverified target.
        bool blank=true;
        Color background;
        using(var pixels=Crop(area)) {
            var data=pixels.LockBits(new Rectangle(Point.Empty,pixels.Size),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
            try {
                int color=Marshal.ReadInt32(data.Scan0);
                background=Color.FromArgb(color);
                int[] row=new int[pixels.Width];
                for(int i=0;i<pixels.Height;i++) {
                    Marshal.Copy(IntPtr.Add(data.Scan0,i*data.Stride),row,0,row.Length);
                    if(row.Any(p=>p!=color)) { blank=false; break; }
                }
            } finally { pixels.UnlockBits(data); }
        }
        if(!Current(token) || !CurrentSurface(t) || area!=SketchArea(t))
            return Blocked("The drawing surface changed.");
        var lowContrast=targets.Where(Swatch).Where(sw=>{
            var ink=Color.FromName(sw.Label.Replace(" ",""));
            return Math.Abs(background.R-ink.R)+Math.Abs(background.G-ink.G)+Math.Abs(background.B-ink.B)<120;
        }).Select(sw=>sw.Label).ToArray();
        return new {status="ok",blank=blank,lowContrast=lowContrast};
    }

    static object Stroke(string token,int id,string value) {
        if (!Current(token) || protectedContent || id<1 || id>targets.Count) return Blocked("The drawing surface changed.");
        var t=targets[id-1];
        if (!Surface(t) || !CurrentSurface(t)) return Blocked("No drawing surface in front.");
        var bounds=t.Element.Current.BoundingRectangle;
        Rectangle b=SketchArea(t);
        if (b.IsEmpty) return Blocked("No visible drawing surface.");
        var coords=Json.Deserialize<int[][]>(value);
        if (coords.Length<2 || coords.Length>32) return Blocked("Invalid path.");
        var trail=PathPoints(b,coords);
        if (trail==null || trail.Count<5 || trail.Count>650) return Blocked("Path outside drawing limits.");
        foreach (var p in trail.Where((pt,i)=>i%15==0).Concat(new[]{trail.Last()}))
            if(!Over(t,p)) return Blocked("The canvas is covered. Clear the drawing area first.");
        if (!Current(token) || !CurrentSurface(t))return Blocked("The drawing surface changed.");
        b.Inflate(4,4);
        using (var before=Crop(b)) {
            Point last=trail[0], pos;
            if(!Move(last,0))return Failed("Windows refused cursor movement.");
            Thread.Sleep(30);
            if(!Current(token) || !Over(t,last) || !Move(last,2))return Blocked("Cannot start a stroke here.");
            try {
                revision="";
                foreach(var p in trail) {
                    if (GetForegroundWindow()!=captured || GetAsyncKeyState(27)<0 ||
                        GetAsyncKeyState(17)<0 || GetAsyncKeyState(18)<0 || Takeover() ||
                        !GetCursorPos(out pos) || Math.Abs(pos.X-last.X)>4 || Math.Abs(pos.Y-last.Y)>4 ||
                        GetAncestor(WindowFromPoint(p),2)!=captured || !Move(p,0))
                        return Blocked("Stroke interrupted. Check the canvas.");
                    last=p;
                    Thread.Sleep(5);
                }
            } finally {
                var up=new Input {type=0,payload=new Payload {mouse=new Mouse {flags=4,tag=(UIntPtr)0x4f435531}}};
                SendInput(1,new[]{up},Marshal.SizeOf(typeof(Input)));
            }
            Thread.Sleep(175);
            if(!CurrentSurface(t) || bounds!=t.Element.Current.BoundingRectangle) return Failed("Canvas moved.");
            using(var after=Crop(b)) {
                int changed=trail.Count(p=>Enumerable.Range(-2,5).Any(dx=>
                    Enumerable.Range(-2,5).Any(dy=>before.GetPixel(p.X-b.Left+dx,p.Y-b.Top+dy)!=
                                                   after.GetPixel(p.X-b.Left+dx,p.Y-b.Top+dy))));
                if (changed<trail.Count/3) return Failed("Could not verify the stroke. Check the canvas.");
                return new {status="ok",verified=true,changed=changed,sampled=trail.Count};
            }
        }
    }
    static EventWaitHandle cancel;
    static bool Takeover() { return cancel!=null && cancel.WaitOne(0); }

    static ushort MapKey(string part) {
        switch(part) {
            case "ctrl": case "control": return 0x11;
            case "alt": return 0x12;
            case "shift": return 0x10;
            case "win": case "meta": return 0x5B;
            case "enter": case "return": return 0x0D;
            case "tab": return 0x09;
            case "esc": case "escape": return 0x1B;
            case "space": return 0x20;
            case "backspace": case "back": return 0x08;
            case "delete": case "del": return 0x2E;
            case "home": return 0x24;
            case "end": return 0x23;
            case "pageup": return 0x21;
            case "pagedown": return 0x22;
            case "left": return 0x25;
            case "up": return 0x26;
            case "right": return 0x27;
            case "down": return 0x28;
            case "f4": return 0x73;
            case "f5": return 0x74;
            case "f6": return 0x75;
            case "f11": return 0x7A;
            case "printscreen": case "prtsc": case "prtscn": return 0x2C;
            case "volmute": case "mute": return 0xAD;
            case "voldown": return 0xAE;
            case "volup": return 0xAF;
            case "plus": case "=": return 0xBB;
            case "minus": case "-": return 0xBD;
            default:
                if (part.Length==1 && ((part[0]>='a' && part[0]<='z') || (part[0]>='0' && part[0]<='9')))
                    return (ushort)Char.ToUpperInvariant(part[0]);
                return 0;
        }
    }
    static bool IsGlobalShortcut(string combo) {
        switch (combo) {
            case "win+shift+s": case "printscreen": case "prtsc": case "prtscn":
            case "volup": case "voldown": case "volmute": case "mute": case "win+a":
                return true;
            default: return false;
        }
    }
    static object SendKeysCombo(string token, string combo) {
        string norm = (combo ?? "").Trim().ToLowerInvariant();
        bool isGlobal = IsGlobalShortcut(norm);
        if ((!isGlobal && !Current(token)) || String.IsNullOrWhiteSpace(norm) || norm.Length>48)
            return Blocked("No active window for key shortcut.");
        var parts = norm.Split(new[]{'+'}, StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length==0 || parts.Length>4) return Blocked("Unsupported key combination.");
        var codes = new List<ushort>();
        foreach (var part in parts) {
            ushort vk = MapKey(part.Trim());
            if (vk==0) return Blocked("Unknown key: " + part);
            codes.Add(vk);
        }
        var inputs = new List<Input>();
        foreach (var vk in codes) {
            uint ext = (vk>=0x21 && vk<=0x2E) ? 1u : 0u;
            inputs.Add(new Input {type=1, payload=new Payload {key=new Key {vk=vk, flags=ext, tag=(UIntPtr)0x4f435531}}});
        }
        for (int i=codes.Count-1; i>=0; i--) {
            ushort vk = codes[i];
            uint ext = (vk>=0x21 && vk<=0x2E) ? 1u : 0u;
            inputs.Add(new Input {type=1, payload=new Payload {key=new Key {vk=vk, flags=2u|ext, tag=(UIntPtr)0x4f435531}}});
        }
        revision="";
        if (SendInput((uint)inputs.Count, inputs.ToArray(), Marshal.SizeOf(typeof(Input))) != inputs.Count)
            return Failed("Windows refused the key combination.");
        return new {status="dispatched", verified=false};
    }
    static object TypeAny(string token, int id, string value) {
        try {
            return TypeAnyInner(token, id, value);
        } catch (InvalidOperationException) {
            return Blocked("Target changed before typing.");
        }
    }
    static object TypeAnyInner(string token, int id, string value) {
        if (!Current(token) || id<1 || id>targets.Count) return Blocked("The window changed.");
        var t = targets[id-1];
        if (t.Role=="custom" && !protectedContent && StillCurrent(t)) {
            object pattern;
            string initial=Read(t.Element,32);
            if (!String.IsNullOrEmpty(initial) && initial.All(Char.IsDigit) &&
                value.Length>0 && value.Length<=initial.Length && value.All(Char.IsDigit) &&
                t.Element.TryGetCurrentPattern(ValuePattern.Pattern,out pattern) &&
                !((ValuePattern)pattern).Current.IsReadOnly && !Takeover()) {
                revision="";
                ((ValuePattern)pattern).SetValue(value);
                Thread.Sleep(150);
                string actual=Read(t.Element,32);
                if (StillCurrent(t) && actual==value)
                    return new {status="ok", verified=true, value=actual, runtime=t.Runtime, label=t.Label};
                return Failed("Numeric field did not acknowledge the new value.");
            }
        }
        if (!TextRole(t.Role) && t.Role!="combobox") return Blocked("Target is not an editable field.");
        if (protectedContent) return Blocked("Protected target.");
        if (!StillCurrent(t)) return Blocked("Target changed before typing.");
        if (!t.Element.Current.HasKeyboardFocus) {
            t.Element.SetFocus();
            Thread.Sleep(60);
        }
        if (!StillCurrent(t) || !t.Element.Current.HasKeyboardFocus)
            return Blocked("Could not focus the text field.");
        return TypeFocused(token,value);
    }

    [DllImport("user32", CharSet=CharSet.Unicode)]
    static extern IntPtr SendMessageTimeout(IntPtr hwnd,uint msg,IntPtr undo,string text,
                                           uint flags,uint timeout,out UIntPtr result);
    static bool NativeEdit(AutomationElement editor, out IntPtr hwnd) {
        hwnd=new IntPtr(editor.Current.NativeWindowHandle);
        if (hwnd==IntPtr.Zero || GetAncestor(hwnd,2)!=captured || Pid(hwnd)!=capturedPid)
            return false;
        var cls=new System.Text.StringBuilder(128);
        GetClassName(hwnd,cls,cls.Capacity);
        return cls.ToString().StartsWith("RichEdit",StringComparison.OrdinalIgnoreCase);
    }

    static string Lines(string text) {
        return text==null ? null : text.Replace("\r\n","\n").Replace('\r','\n');
    }
    static object TypeFocused(string token, string value) {
        try {
            return TypeFocusedInner(token, value);
        } catch (InvalidOperationException) {
            return Blocked("Target changed before typing.");
        }
    }
    static object TypeFocusedInner(string token, string value) {
        value=Lines(value);
        if (!Current(token) || protectedContent || value.Length==0 || value.Length>600 ||
            value.Any(c=>c<' ' && c!='\n'))
            return Blocked("Invalid focused text or window changed.");
        var root=AutomationElement.FromHandle(captured);
        if (root.FindFirst(TreeScope.Descendants,new PropertyCondition(AutomationElement.IsPasswordProperty,true))!=null)
            return Blocked("Focused typing disabled on windows with password fields.");
        var e=AutomationElement.FocusedElement;
        if (e==null || e.Current.IsPassword || !e.Current.HasKeyboardFocus)
            return Blocked("Cannot verify focus.");
        bool editor=e.Current.ControlType==ControlType.Document || e.Current.ControlType==ControlType.Edit;
        if (!editor && e.Current.ControlType==ControlType.ComboBox) {
            object vp;
            if (e.TryGetCurrentPattern(ValuePattern.Pattern, out vp) && !((ValuePattern)vp).Current.IsReadOnly)
                editor=true;
        }
        if (value.Contains("\n") && e.Current.ControlType!=ControlType.Document)
            return Blocked("Newlines require a document editor.");
        string before=editor ? Lines(Read(e,32768)) : null;
        if (editor && (before==null || before.Length>=32000))
            return Blocked("Cannot verify this editor.");
        IntPtr edit;
        if (editor && e.Current.ControlType==ControlType.Document && NativeEdit(e,out edit)) {
            // Standard RichEdit EM_REPLACESEL inserts a single undoable edit without
            // keystroke autocorrection, clipboard access or an implicit submit.
            if (!Current(token) || Takeover() || !e.Current.HasKeyboardFocus || e.Current.IsPassword)
                return Blocked("Editor changed.");
            UIntPtr ignored;
            if (SendMessageTimeout(edit,0xC2,new IntPtr(1),value.Replace("\n","\r"),2,1500,out ignored)==IntPtr.Zero)
                return Failed("Editor did not acknowledge insertion. Check the document.");
        } else foreach (char c in value) {
            if (Takeover() || !Current(token) || !e.Current.HasKeyboardFocus || e.Current.IsPassword)
                return Blocked("Typing paused. Check partial input.");
            var pair=c=='\n' ? new[]{Virtual(13,false),Virtual(13,true)} : new[]{Unicode(c,false),Unicode(c,true)};
            if (SendInput(2,pair,Marshal.SizeOf(typeof(Input)))!=2)
                return Failed("Windows refused text input.");
            Thread.Sleep(18);
        }
        revision="";
        if (!editor) return new {status="dispatched",verified=false,length=value.Length};
        for (int i=0;i<10;i++) {
            Thread.Sleep(50);
            if (GetForegroundWindow()!=captured || !e.Current.HasKeyboardFocus) break;
            string after=Lines(Read(e,32768));
            if (after==value && before!=value)
                return new {status="ok",verified=true,replaced=true,beforeEmpty=before.Length==0,beforeLength=before.Length,
                            value=after,runtime=Runtime(e),label=e.Current.Name};
            if (after==null || after.Length!=before.Length+value.Length) continue;
            int at=after.IndexOf(value,StringComparison.Ordinal);
            while (at>=0) {
                if (after.Remove(at,value.Length)==before)
                    return new {status="ok",verified=true,replaced=false,beforeEmpty=before.Length==0,beforeLength=before.Length,
                                value=after.Length<=650 ? after : value,runtime=Runtime(e),label=e.Current.Name};
                at=after.IndexOf(value,at+1,StringComparison.Ordinal);
            }
        }
        return Failed("Exact insertion unconfirmed. Check the editor before retrying.");
    }
    static object DragPoints(string token, string value) {
        if (!Current(token) || protectedContent) return Blocked("No active unprotected window for drag.");
        var root = AutomationElement.FromHandle(captured);
        if (root.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.IsPasswordProperty, true)) != null)
            return Blocked("Drag disabled on windows with password fields.");
        int[] coords = Json.Deserialize<int[]>(value);
        if (coords == null || coords.Length != 4 || coords.Any(v => v < 0 || v > 1000))
            return Blocked("Expected [x1, y1, x2, y2] in 0-1000 window coordinates.");
        Rectangle frame = Frame();
        if (frame.IsEmpty || frame.Width < 50 || frame.Height < 50)
            return Blocked("Invalid window bounds.");
        Point start = new Point(frame.Left + coords[0] * frame.Width / 1000, frame.Top + coords[1] * frame.Height / 1000);
        Point end = new Point(frame.Left + coords[2] * frame.Width / 1000, frame.Top + coords[3] * frame.Height / 1000);
        if (GetAncestor(WindowFromPoint(start), 2) != captured)
            return Blocked("Drag start point is covered by another window.");
        int dx = end.X - start.X, dy = end.Y - start.Y;
        int steps = Math.Max(8, Math.Min(40, Math.Max(Math.Abs(dx), Math.Abs(dy)) / 14));
        Rectangle checkBox = Rectangle.Intersect(frame, new Rectangle(
            Math.Min(start.X, end.X) - 6, Math.Min(start.Y, end.Y) - 6,
            Math.Abs(dx) + 12, Math.Abs(dy) + 12));
        if (checkBox.Width < 12 || checkBox.Height < 12 || checkBox.Width > 3000 || checkBox.Height > 3000)
            return Blocked("Drag region out of bounds.");
        using (var before = Crop(checkBox)) {
            if (!Move(start, 0)) return Failed("Windows refused cursor movement.");
            Thread.Sleep(35);
            if (!Current(token) || !Move(start, 2)) return Blocked("Cannot start drag here.");
            Point last = start;
            try {
                revision = "";
                for (int i = 1; i <= steps; i++) {
                    // Do not call Interrupted() here because it checks VK_LBUTTON, which we intentionally hold.
                    if (GetForegroundWindow() != captured || GetAsyncKeyState(27) < 0 ||
                        GetAsyncKeyState(17) < 0 || GetAsyncKeyState(18) < 0 || Takeover())
                        return Blocked("Drag interrupted.");
                    Point pos;
                    if (!GetCursorPos(out pos) || Math.Abs(pos.X - last.X) > 10 || Math.Abs(pos.Y - last.Y) > 10)
                        return Blocked("Drag paused after physical mouse movement.");
                    Point p = new Point(start.X + dx * i / steps, start.Y + dy * i / steps);
                    if (!Move(p, 0)) return Failed("Windows refused drag move.");
                    last = p;
                    Thread.Sleep(10);
                }
            } finally {
                var up = new Input {type=0, payload=new Payload {mouse=new Mouse {flags=4, tag=(UIntPtr)0x4f435531}}};
                SendInput(1, new[]{up}, Marshal.SizeOf(typeof(Input)));
            }
            Thread.Sleep(160);
            int changed = 0;
            int sampled = 0;
            using (var after = Crop(checkBox)) {
                for (int i = 0; i <= 10; i++) {
                    int sx = Math.Max(0, Math.Min(checkBox.Width - 1, start.X + dx * i / 10 - checkBox.Left));
                    int sy = Math.Max(0, Math.Min(checkBox.Height - 1, start.Y + dy * i / 10 - checkBox.Top));
                    sampled++;
                    bool diff = false;
                    for (int ox = -2; ox <= 2 && !diff; ox++)
                        for (int oy = -2; oy <= 2 && !diff; oy++) {
                            int px = Math.Max(0, Math.Min(checkBox.Width - 1, sx + ox));
                            int py = Math.Max(0, Math.Min(checkBox.Height - 1, sy + oy));
                            if (before.GetPixel(px, py) != after.GetPixel(px, py)) diff = true;
                        }
                    if (diff) changed++;
                }
            }
            return new {status="ok", verified=changed >= 2, changed=changed, sampled=sampled,
                startX=start.X, startY=start.Y, endX=end.X, endY=end.Y};
        }
    }
    static bool IsBrowserWindow(IntPtr h) {
        IntPtr p = OpenProcess(0x1000, false, Pid(h));
        if (p == Zero) return false;
        try {
            var image = new System.Text.StringBuilder(2048);
            int count = image.Capacity;
            if (!QueryFullProcessImageName(p, 0, image, ref count)) return false;
            string name = Path.GetFileNameWithoutExtension(image.ToString()).ToLowerInvariant();
            return name == "chrome" || name == "msedge" || name == "firefox" ||
                   name == "brave" || name == "vivaldi" || name == "opera";
        } finally { CloseHandle(p); }
    }
    static object GotoUrl(string raw) {
        Uri uri;
        if (!Uri.TryCreate(raw, UriKind.Absolute, out uri) || (uri.Scheme!="https" && uri.Scheme!="http") || uri.UserInfo.Length>0)
            return Blocked("Expected a valid http or https URL.");
        try {
            IntPtr prior = GetForegroundWindow();
            var before = new Dictionary<IntPtr, string>();
            foreach (IntPtr h in Windows()) before[h] = Title(h);
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute=true });
            var timer = Stopwatch.StartNew();
            while (timer.ElapsedMilliseconds < 2500) {
                Thread.Sleep(150);
                IntPtr front = GetForegroundWindow();
                string ft;
                if (front != prior && Visible(front) && IsBrowserWindow(front) && (!before.TryGetValue(front, out ft) || ft != Title(front)))
                    break;
                foreach (IntPtr h in Windows()) {
                    string old;
                    if (IsBrowserWindow(h) && (!before.TryGetValue(h, out old) || old != Title(h)) && Title(h).Length > 0) {
                        Focus(h);
                        return new {status="dispatched", verified=false, url=uri.AbsoluteUri};
                    }
                }
            }
            return new {status="dispatched", verified=false, url=uri.AbsoluteUri};
        } catch (Exception) {
            return Failed("Windows could not open that URL.");
        }
    }
}
