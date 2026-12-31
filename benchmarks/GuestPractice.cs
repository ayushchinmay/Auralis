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
    static readonly string token = "Practice-" + Guid.NewGuid().ToString("N").Substring(0,10);
    static readonly string path = Path.Combine(home, token + ".txt");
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
        File.AppendAllText(events,String.Join("\t",DateTime.UtcNow.ToString("o"),token,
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
    static void Type(string text) {
        var list = new List<Input>();
        foreach (char ch in text) {
            int code = ch=='\n' ? 13 : ch<<16;
            int flag = ch=='\n' ? 0 : 4;
            list.Add(new Input{kind=1,a=code,b=flag});
            list.Add(new Input{kind=1,a=code,b=flag|2});
        }
        Document();
        for(int offset=0;offset<list.Count;offset+=32) {
            Document();
            Send(list.Skip(offset).Take(32).ToArray());
        }
        typed++;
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
    static void PointClick(double u,double v) {
        Rect box;
        if (!GetWindowRect(Document(),out box)) throw new Exception("Missing bounds");
        var pt = new Point((int)(box.Left+(box.Right-box.Left)*u),(int)(box.Top+(box.Bottom-box.Top)*v));
        var screen = Screen.PrimaryScreen.Bounds;
        if (!screen.Contains(pt) || WindowFromPoint(pt)!=Document())
            throw new Exception("Document covered");
        Send(new Input{a=pt.X*65536/screen.Width,b=pt.Y*65536/screen.Height,d=0x8001},
            new Input{d=2},new Input{d=4});
        moves++;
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
        {"select",()=>Chord(65)}, {"begin",()=>Chord(36)}, {"end",()=>Chord(35)},
        {"point",()=>PointClick(.65,.60)}
    };
    static string Sample() {
        return Guid.NewGuid().ToString("N").Substring(0,rng.Next(4,11));
    }
    static string Goal(string start) {
        if (evaluation) {
            // New interior replacements. Keep these outcomes out of the training table.
            int at=rng.Next(1,start.Length-1);
            int length=rng.Next(1,start.Length-at);
            return start.Substring(0,at)+" ("+Sample()+")\n"+start.Substring(at+length);
        }
        var part = Sample() + (rng.Next(2)==0 ? "\n" : " \"") + Sample();
        if (part.Contains('"')) part+="\"";
        switch (start.Length>90 ? 0 : rng.Next(3)) {
            case 1: return part+"\n"+start;
            case 2: return start+"\n"+part;
            default: return part;
        }
    }
    static void Report(string state) {
        string info = String.Format("Auralis    {0}    |    saved {1}/{2}    first {3}    retries {4}    mouse {5}    keyboard {6}    memory {7} (+{8} loaded)\n{9}",
            state,verified,tasks,first,retries,moves,typed,records-loaded,loaded,last);
        info+="\n"+(folderScore==""?previous:folderScore)+"    |    Tests: "+passed+"/"+tested+" verified, "+unaided+
            " first    |    Save retries: "+saveRetries;
        status.BeginInvoke(new Action(()=>status.Text=info));
    }
    // Inspect the actual selection before mutating text. A rejected proposal is
    // useful negative feedback without appending another copy of the payload.
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW")]
    static extern IntPtr SelectionMessage(IntPtr h,uint msg,IntPtr x,IntPtr y,
        uint flags,uint timeout,out IntPtr result);
    static bool PlanInsertion(string before,string target,out string insert) {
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
        insert=target.Substring(left,target.Length-head.Length-tail.Length);
        return true;
    }
    static void Trial(string target) {
        var tried = new HashSet<string>();
        for (int i=0;i<6;i++) {
            string before=Read();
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
            bool allowed=PlanInsertion(before,target,out delta);
            phase="input "+a;
            if (allowed) Type(delta);
            phase="readback "+a;
            string actual=Read();
            for(int j=0;allowed && j<12 && actual!=target;j++) {
                Thread.Sleep(180);
                string next=Read();
                // A busy editor can expose partial text for multiple reads.
                actual=next;
            }
            bool ok=allowed && actual==target;
            if (ok) {
                phase="saving";
                if (Read()!=target || Normalize(File.ReadAllText(path))!=before)
                    throw new Exception("Editor or file changed before save");
                Chord(83);
                ok=false;
                for(int j=0;j<48;j++) {
                    Guard();
                    try {
                        string disk=Normalize(File.ReadAllText(path));
                        if (disk==target && Read()==target) { ok=true; break; }
                        if (j==23 && disk==before && Read()==target) {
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
                    context,a,ok?"1":"0",token,tasks.ToString(),i.ToString())+"\r\n");
                Learn(context,a,ok);
            }
            Log(ok?"accepted":allowed?"write-mismatch":"rejected-position");
            if (!ok && actual!=before) throw new Exception(String.Format("Unexpected edit, wanted {0}, got {1} chars. Stopped.",target.Length,actual.Length));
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
    static void Work() {
        try {
            Report("checking guest");
            if (!IsGuest()) throw new Exception("Wrong guest or media");
            Directory.CreateDirectory(home);
            if (File.Exists(stop)) throw new Exception("STOP present");
            ready=true;
            Restore();
            ExplorerTest();
            phase="editor startup";
            Log("start");
            string seed=Sample();
            using(var stream=new FileStream(path,FileMode.CreateNew,FileAccess.Write))
            using(var writer=new StreamWriter(stream)) writer.Write(seed);
            Report("opening scratch");
            Process.Start(new ProcessStartInfo(path){UseShellExecute=true});
            for(int i=0;i<180 && !closing;i++) {
                Thread.Sleep(500);
                editor=GetForegroundWindow();
                if (Bound(editor)) break;
            }
            if (!Bound(editor)) throw new Exception("No foreground scratch in Notepad");
            GetWindowThreadProcessId(editor,out pid);
            Thread.Sleep(1200);
            if (Read()!=seed) throw new Exception("Initial editor readback mismatch");
            while (!closing) {
                Guard();
                var state=Read();
                if (state!=Normalize(File.ReadAllText(path))) throw new Exception("External edit");
                tasks++;
                evaluation=tasks%4==0;
                if (evaluation) tested++;
                phase="click";
                Log("begin");
                PointClick(.25+rng.NextDouble()*.5,.35+rng.NextDouble()*.4);
                Trial(Goal(state));
                phase="waiting";
                for(int tick=0;tick<24;tick++) { Thread.Sleep(250); Guard(); }
            }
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
            var button=new Button{Text="Stop",Dock=DockStyle.Right,Width=80};
            button.Click+=(s,e)=>form.Close();
            form.Controls.Add(button);
            form.FormClosing+=(s,e)=>closing=true;
            form.Shown+=(s,e)=>new Thread(Work){IsBackground=true}.Start();
            Application.Run(form);
        }
    }
}
