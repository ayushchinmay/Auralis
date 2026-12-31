// Offline lab only. The editor is a disposable guest document, never a user-selected file.
using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Diagnostics;
using System.Management;
using System.Threading;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Text;

partial class Practice : Form {
    static readonly Random rng = new Random();
    static readonly string home = Path.Combine(Environment.GetFolderPath(
        Environment.SpecialFolder.LocalApplicationData), "AuralisLab");
    static readonly string sessionId=Guid.NewGuid().ToString("N");
    static string token = "Practice-" + Guid.NewGuid().ToString("N").Substring(0,10);
    static string path = Path.Combine(home, token + ".txt");
    static readonly string history = Path.Combine(home, "experience-v2.tsv");
    static readonly string stop = Path.Combine(home, "STOP");
    static IntPtr editor;
    static int pid;
    static volatile bool closing;
    static Label status = new Label();
    static int first, verified, tasks, retries, moves, typed, loaded, records;
    static string last = "", previous = "No previous session", phase = "initializing";
    static bool ready, evaluation;
    static int tested, passed, unaided, saveRetries;
    static readonly string events = Path.Combine(home, "sessions.tsv");

    static void Log(string outcome) {
        if (!ready) return;
        File.AppendAllText(events,String.Join("\t",DateTime.UtcNow.ToString("o"),sessionId,
            tasks.ToString(),evaluation?"test":"practice",phase,outcome,verified.ToString(),
            first.ToString(),retries.ToString(),typed.ToString(),saveRetries.ToString())+"\r\n");
    }

    static void Restore() {
        string session=null;
        int successes=0, immediate=0, attempts=0;
        if (File.Exists(history)) foreach (string line in File.ReadLines(history)) {
            var f=line.Split('\t');
            if (f.Length!=7 || !actions.ContainsKey(f[2]) || (f[3]!="1" && f[3]!="0")) continue;
            Learn(f[1],f[2],f[3]=="1");
            if (session!=f[4]) { session=f[4]; successes=immediate=attempts=0; }
            attempts++;
            if (f[3]=="1") { successes++; if(f[6]=="0") immediate++; }
        }
        loaded=records;
        if (session!=null) previous=String.Format("Last training log: {0} saves, {1} first, {2} attempts",
            successes,immediate,attempts);
    }

    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint flags);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int process);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int v);
    [DllImport("user32.dll")] static extern int GetWindowText(IntPtr h, StringBuilder s, int max);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern uint SendInput(uint count, Input[] input, int size);
    [StructLayout(LayoutKind.Sequential)]
    struct Input {
        public uint kind, padding; // x64 union alignment
        public int a, b;
        public uint c, d, e;
        public IntPtr extra;
    }
    static bool IsGuest() {
        string root = Path.GetPathRoot(Application.ExecutablePath);
        DriveInfo disc = new DriveInfo(root);
        if (disc.DriveType != DriveType.CDRom || disc.VolumeLabel != "AURALIS") return false;
        Guid expected = Guid.Parse(File.ReadAllText(Path.Combine(root,"guest.id")).Trim());
        byte[] bytes = expected.ToByteArray();
        Array.Reverse(bytes,0,4); Array.Reverse(bytes,4,2); Array.Reverse(bytes,6,2);
        using (var q = new ManagementObjectSearcher("SELECT UUID,Name FROM Win32_ComputerSystemProduct"))
            foreach (ManagementObject p in q.Get()) {
                Guid id = Guid.Parse((string)p["UUID"]);
                return (string)p["Name"] == "VirtualBox" && (id == expected || id == new Guid(bytes));
            }
        return false;
    }
    static bool Bound(IntPtr h) {
        int id;
        GetWindowThreadProcessId(h, out id);
        var name = new StringBuilder(512);
        GetWindowText(h,name,name.Capacity);
        return h != IntPtr.Zero && name.ToString().Contains(token) &&
            (pid == 0 ? Process.GetProcessById(id).ProcessName.Equals("notepad",
                StringComparison.OrdinalIgnoreCase) : id == pid);
    }
    static void Guard() {
        if (closing || File.Exists(stop) || GetAsyncKeyState(27)<0 ||
            GetForegroundWindow()!=editor || !Bound(editor))
            throw new Exception("Stopped - focus, document or stop signal");
        foreach (int k in new[]{16,17,18,91,92,1,2})
            if (GetAsyncKeyState(k)<0) throw new Exception("Stopped - external input");
    }
    static void Send(params Input[] batch) {
        Guard();
        if (SendInput((uint)batch.Length,batch,Marshal.SizeOf(typeof(Input)))!=batch.Length)
            throw new Exception("Input refused");
        Thread.Sleep(200);
    }
    static void Chord(int key) {
        Document();
        Send(new Input{kind=1,a=17},new Input{kind=1,a=key},
             new Input{kind=1,a=key,b=2},new Input{kind=1,a=17,b=2});
    }
    static void SendText(string text) {
        var list = new List<Input>();
        foreach (char ch in text) {
            int code = ch=='\n' ? 13 : ch<<16;
            int flag = ch=='\n' ? 0 : 4;
            list.Add(new Input{kind=1,a=code,b=flag});
            list.Add(new Input{kind=1,a=code,b=flag|2});
        }
        Document();
        Send(list.ToArray());
    }
    static int checkedBatches;
    // A successful SendInput only acknowledges queuing. Require the exact
    // intermediate document and a compatible insertion range before continuing.
    static string TypeChecked(string before,string target,string delta,int start,bool slow,string original) {
        int offset=0;
        while(offset<delta.Length) {
            string remaining;
            int caret;
            if (Read()!=before || !PlanInsertion(before,target,out remaining,out caret) ||
                caret!=start+offset || remaining!=delta.Substring(offset))
                throw new Exception("Selection changed before input");
            int n=1;
            if (!slow && offset>0 && remaining[0]!='\n')
                while(n<remaining.Length && n<12 && remaining[n]!='\n') n++;
            string batch=remaining.Substring(0,n);
            string expected=target.Remove(start+offset+n,remaining.Length-n);
            SendText(batch);
            string observed=Read();
            for(int wait=0;observed!=expected && wait<20;wait++) {
                Thread.Sleep(150);
                observed=Read();
            }
            if(observed!=expected) {
                int match=0;
                while(match<Math.Min(expected.Length,observed.Length) &&
                      observed[match]==expected[match]) match++;
                Log(String.Format("batch mismatch offset={0} length={1} expected={2} actual={3} prefix={4}",
                    offset,n,expected.Length,observed.Length,match));
                // Only an isolated synthetic buffer can be replanned. Both
                // unchanged sides must be intact. Account for each typed unit.
                string head=expected.Substring(0,start+offset);
                string tail=expected.Substring(start+offset+n);
                int length=observed.Length-head.Length-tail.Length;
                if(!slow && length>0 && length<=n && observed!=before &&
                    observed.StartsWith(head,StringComparison.Ordinal) &&
                    observed.EndsWith(tail,StringComparison.Ordinal) &&
                    Read()==observed && Normalize(File.ReadAllText(path))==original) {
                    var sent=batch.ToList();
                    if(observed.Substring(head.Length,length).All(c=>sent.Remove(c)))
                        return observed;
                }
                throw new Exception("Batch mismatch at "+offset+", matched "+match);
            }
            checkedBatches++;
            before=expected;
            offset+=n;
        }
        typed++;
        return null;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Gui {
        public int size,flags;
        public IntPtr active,focus,capture,menu,move,caret;
        public int left,top,right,bottom;
    }
    [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint tid,ref Gui info);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder s,int n);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(
        IntPtr h,uint msg,IntPtr length,StringBuilder text,uint flags,uint timeout,out IntPtr result);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out Rect r);
    struct Rect { public int Left,Top,Right,Bottom; }
    static IntPtr Document() {
        Guard();
        var info = new Gui{size=Marshal.SizeOf(typeof(Gui))};
        var cls = new StringBuilder(128);
        int process;
        if (!GetGUIThreadInfo(0,ref info) || GetAncestor(info.focus,2)!=editor)
            throw new Exception("No focused editor");
        GetWindowThreadProcessId(info.focus,out process);
        GetClassName(info.focus,cls,cls.Capacity);
        if (process!=pid || cls.ToString().IndexOf("Edit",StringComparison.OrdinalIgnoreCase)<0)
            throw new Exception("Focus is not editable: "+cls);
        return info.focus;
    }
    static string Normalize(string value) {
        return value.Replace("\r\n","\n").Replace('\r','\n');
    }
    static string Read() {
        var value=new StringBuilder(2048);
        IntPtr result;
        if (SendMessageTimeout(Document(),13,(IntPtr)value.Capacity,value,2,1500,out result)==IntPtr.Zero)
            throw new Exception("Read timeout");
        return Normalize(value.ToString());
    }
    static int repositioned;
    static bool ClearPoint(IntPtr doc,Point pt) {
        for(int dx=-2;dx<=2;dx+=2) for(int dy=-2;dy<=2;dy+=2)
            if(WindowFromPoint(new Point(pt.X+dx,pt.Y+dy))!=doc) return false;
        return true;
    }
    // Only for placing focus in a scratch editor. Position-sensitive actions
    // must never substitute another location for a covered target.
    static void PointClick(double u,double v) {
        var doc=Document();
        var screen=Screen.PrimaryScreen.Bounds;
        for(int attempt=0;attempt<12;attempt++) {
            Rect box;
            if(Document()!=doc || !GetWindowRect(doc,out box)) throw new Exception("Editor changed");
            var area=Rectangle.Intersect(screen,Rectangle.FromLTRB(box.Left,box.Top,box.Right,box.Bottom));
            area.Inflate(-4,-4);
            if(area.Width<8 || area.Height<8) throw new Exception("No visible editor");
            var pt=new Point(area.X+(int)(area.Width*u),area.Y+(int)(area.Height*v));
            if(ClearPoint(doc,pt)) {
                Thread.Sleep(100);
                Rect current;
                if(Document()!=doc) throw new Exception("Editor changed before click");
                if(GetWindowRect(doc,out current) && current.Equals(box) && ClearPoint(doc,pt)) {
                    Send(new Input{a=(int)((pt.X+.5)*65536/screen.Width),
                        b=(int)((pt.Y+.5)*65536/screen.Height),d=0x8001},
                        new Input{d=2},new Input{d=4});
                    moves++;
                    if(Document()!=doc) throw new Exception("Editor changed after click");
                    if(attempt>0) { repositioned++; Log("alternate visible point "+attempt); }
                    return;
                }
            }
            Thread.Sleep(120);
            u=rng.NextDouble();
            v=rng.NextDouble();
        }
        throw new Exception("No stable unobstructed editor point");
    }

    // A fixed-size optical record. No strings, paths, commands or file data.
    // Paint an immutable copy on the UI thread. Evaluation never updates Route.
    static readonly Panel strip=new Panel();
    static byte[] packet=new byte[0];
    static byte[] Metrics(bool halted) {
        var values=new List<int>{0x314c5241,halted?1:0,episodes,completed,clean,
            testRuns,testWins,tasks,verified,checkedBatches,repositioned,pairs,baselineKeys,learnedKeys};
        for(int i=0;i<3;i++) foreach(string direction in new[]{"F","R"})
            values.AddRange(Route(i+direction));
        uint hash=2166136261;
        foreach(byte b in values.SelectMany(n=>BitConverter.GetBytes(n))) hash=unchecked((hash^b)*16777619);
        values.Add(unchecked((int)hash));
        return values.SelectMany(n=>BitConverter.GetBytes(n)).ToArray();
    }
    static void PaintMetrics(object sender,PaintEventArgs e) {
        if(strip.Width<864) return;
        for(int bit=0;bit<packet.Length*8;bit++) {
            var brush=(packet[bit/8]&(1<<(bit%8)))==0?Brushes.Navy:Brushes.Gold;
            e.Graphics.FillRectangle(brush,3*(bit%288),3*(bit/288),3,3);
        }
    }

    // Only the goal generator and scorer know trial boundaries. The learner gets two strings.
    static readonly Dictionary<string,int[]> stats = new Dictionary<string,int[]>();
    static int[] Stat(string key) {
        if (!stats.ContainsKey(key)) stats[key]=new int[2];
        return stats[key];
    }
    static void Learn(string context,string action,bool ok) {
        var s = Stat(context+"|"+action);
        s[0]++;
        if (ok) s[1]++;
        records++;
    }
    static double Score(string context,string action) {
        var s = Stat(context+"|"+action);
        if (evaluation) return (s[1]+1.0)/(s[0]+2);
        return (s[1]+1.0)/(s[0]+2)+Math.Sqrt(Math.Log(records+2)/(s[0]+1)) + rng.NextDouble()*0.01;
    }
    static readonly Dictionary<string,Action> actions = new Dictionary<string,Action>{
        {"select",SelectDocument}, {"begin",()=>Chord(36)}, {"end",()=>Chord(35)},
        {"point",()=>PointClick(.65,.60)}
    };
    static string Sample() {
        return Guid.NewGuid().ToString("N").Substring(0,rng.Next(4,11));
    }
    static void Report(string state) {
        string info = String.Format("Auralis    {0}    |    saved {1}/{2}    first {3}    retries {4}    mouse {5}    keyboard {6}    memory {7} (+{8} loaded)\n{9}",
            state,verified,tasks,first,retries,moves,typed,records-loaded,loaded,last);
        info+="\n"+(folderScore==""?previous:folderScore)+"    |    Batches "+checkedBatches+"  Save retries "+saveRetries;
        var next=Metrics(state=="halted");
        status.BeginInvoke(new Action(()=>{ status.Text=info; packet=next; strip.Invalidate(); }));
    }
    // Inspect the actual selection before mutating text. A rejected proposal is
    // useful negative feedback without appending another copy of the payload.
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW")]
    static extern IntPtr SelectionMessage(IntPtr h,uint msg,IntPtr x,IntPtr y,
        uint flags,uint timeout,out IntPtr result);
    // An unacknowledged modifier can turn a selection shortcut into text.
    // Use the editor selection interface already used for range readback.
    static void SelectDocument() {
        var doc=Document();
        string before=Read();
        IntPtr result;
        if(Document()!=doc || SelectionMessage(doc,0xB1,IntPtr.Zero,new IntPtr(-1),
            2,1500,out result)==IntPtr.Zero) throw new Exception("Selection request timed out");
        for(int i=0;i<10;i++) {
            if(Document()!=doc || Read()!=before) throw new Exception("Document changed on selection");
            if(SelectionMessage(doc,0xB0,IntPtr.Zero,IntPtr.Zero,2,1500,out result)==IntPtr.Zero)
                throw new Exception("Selection verification timed out");
            int left=(int)(result.ToInt64()&65535),right=(int)((result.ToInt64()>>16)&65535);
            if(left==0 && (right==before.Length || right==before.Replace("\n","\r\n").Length)) return;
            Thread.Sleep(100);
        }
        throw new Exception("Selection did not cover the document");
    }
    static bool PlanInsertion(string before,string target,out string insert,out int start) {
        start=0;
        insert=null;
        IntPtr result;
        if (SelectionMessage(Document(),0xB0,IntPtr.Zero,IntPtr.Zero,2,1500,out result)==IntPtr.Zero)
            throw new Exception("Selection timeout");
        int left=(int)(result.ToInt64()&65535);
        int right=(int)((result.ToInt64()>>16)&65535);
        // Standard Edit counts CRLF as two units. RichEdit counts one.
        if (right>before.Length && right==before.Replace("\n","\r\n").Length) {
            if (left==right) left=before.Length;
            right=before.Length;
        }
        if (left>right || right>before.Length || before!=Read()) return false;
        string head=before.Substring(0,left),tail=before.Substring(right);
        if (head.Length+tail.Length>=target.Length ||
            !target.StartsWith(head,StringComparison.Ordinal) ||
            !target.EndsWith(tail,StringComparison.Ordinal)) return false;
        start=left;
        insert=target.Substring(left,target.Length-head.Length-tail.Length);
        return true;
    }
    // Never replay input to settle a stale read. Require the same focused
    // document, unchanged disk contents and two consecutive exact readings.
    static void ConfirmBuffer(string expected,string disk) {
        var doc=Document();
        int stable=0, length=0;
        for(int i=0;i<16;i++) {
            if(Document()!=doc || Normalize(File.ReadAllText(path))!=disk)
                throw new Exception("Editor or file changed while settling");
            string actual=Read();
            length=actual.Length;
            stable=actual==expected ? stable+1 : 0;
            if(stable==2) {
                if(i>1) Log("delayed readback polls="+(i+1));
                return;
            }
            Thread.Sleep(125);
        }
        throw new Exception("Unstable readback, expected "+expected.Length+" got "+length);
    }
    static void Trial(string target) {
        var tried = new HashSet<string>();
        string original=Read();
        string partial=null;
        for (int i=0;i<6;i++) {
            string before=Read();
            if (before!=(partial??original)) throw new Exception("Unexpected change between attempts");
            if (before==target) throw new Exception("Unexpected prior match");
            bool prefix=target.StartsWith(before,StringComparison.Ordinal);
            bool suffix=target.EndsWith(before,StringComparison.Ordinal);
            string context=prefix?"prefix":suffix?"suffix":"different";
            string delta;
            string a=actions.Keys.Where(k=>!tried.Contains(context+k))
                .OrderByDescending(k=>Score(context,k)).FirstOrDefault();
            if (a==null) break;
            tried.Add(context+a);
            if (i>0) retries++;
            phase="selection "+a;
            Report((evaluation?"test ":"practice ")+(i+1));
            actions[a]();
            int start;
            bool allowed=PlanInsertion(before,target,out delta,out start);
            phase="input "+a;
            string mismatch=allowed ? TypeChecked(before,target,delta,start,partial!=null,original) : null;
            phase="readback "+a;
            ConfirmBuffer(allowed ? (mismatch??target) : before,original);
            bool ok=allowed && mismatch==null;
            if (ok) {
                phase="saving";
                if (Read()!=target || Normalize(File.ReadAllText(path))!=original)
                    throw new Exception("Editor or file changed before save");
                Chord(83);
                ok=false;
                for(int j=0;j<48;j++) {
                    Guard();
                    try {
                        string disk=Normalize(File.ReadAllText(path));
                        if (disk==target && Read()==target) { ok=true; break; }
                        if (j==23 && disk==original && Read()==target) {
                            saveRetries++;
                            Log("retry-save");
                            Chord(83);
                        }
                    } catch (IOException) {}
                    Thread.Sleep(200);
                }
                if (!ok) {
                    string disk=Normalize(File.ReadAllText(path));
                    throw new Exception(String.Format("Save mismatch. Goal {0}, edit {1}, disk {2} chars",
                        target.Length,Read().Length,disk.Length));
                }
            }
            if (!evaluation) {
                File.AppendAllText(history,String.Join("\t",DateTime.UtcNow.ToString("o"),
                    context,a,ok?"1":"0",sessionId,tasks.ToString(),i.ToString())+"\r\n");
                Learn(context,a,ok);
            }
            Log(ok?"accepted":allowed?"write-mismatch":"rejected-position");
            if (mismatch!=null) {
                partial=mismatch;
                tried.Clear();
                Log("partial write - replan with single-character checks");
            }
            if (ok) {
                verified++;
                if (i==0) first++;
                if (evaluation) { passed++; if (i==0) unaided++; }
                phase="verified";
                Log("saved");
                last="Verified UI + file   "+context+" / "+a+"    "+target.Replace("\n"," | ");
                Report(evaluation?"test saved":"active");
                return;
            }
        }
        throw new Exception("Retry budget reached");
    }
    [DllImport("kernel32.dll")] static extern uint SetThreadExecutionState(uint flags);
    static void Work() {
        try {
            Report("checking guest");
            if (!IsGuest()) throw new Exception("Wrong guest or media");
            Directory.CreateDirectory(home);
            if (File.Exists(stop)) throw new Exception("STOP present");
            ready=true;
            Restore();
            // Keep the guest dashboard observable only while this worker runs.
            // Windows drops the thread request on exit. No power plan changes.
            SetThreadExecutionState(0x80000002);
            try { LongPractice(); }
            finally { SetThreadExecutionState(0x80000000); }
        } catch (Exception ex) {
            if (!closing) {
                last=phase+" - "+ex.Message;
                try { Log("halt "+ex.GetType().Name+" "+ex.Message.Replace('\n',' ')); }
                catch (IOException) { last+=" (log unavailable)"; }
                Report("halted");
            }
        }
    }
    [STAThread] static void Main() {
        bool owner;
        using(var mutex=new Mutex(true,"AuralisLabPractice",out owner)) {
            if (!owner) return;
            SetProcessDPIAware();
            var form=new Practice{FormBorderStyle=FormBorderStyle.None,TopMost=true,
                StartPosition=FormStartPosition.Manual,Bounds=new Rectangle(0,0,Screen.PrimaryScreen.Bounds.Width,82)};
            status.Dock=DockStyle.Fill;
            status.Font=new Font("Segoe UI",11);
            status.BackColor=Color.MidnightBlue;
            status.ForeColor=Color.White;
            form.Controls.Add(status);
            strip.Dock=DockStyle.Bottom;
            strip.Height=9;
            strip.Paint+=PaintMetrics;
            form.Height+=strip.Height;
            form.Controls.Add(strip);
            var button=new Button{Text="Stop",Dock=DockStyle.Right,Width=80};
            button.Click+=(s,e)=>form.Close();
            form.Controls.Add(button);
            form.FormClosing+=(s,e)=>closing=true;
            form.Shown+=(s,e)=>new Thread(Work){IsBackground=true}.Start();
            Application.Run(form);
        }
    }
}
