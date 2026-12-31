// Guest-only transfer test. The shell supplies observations. All actions are
// keyboard events and only synthetic fixtures may be opened.
using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Threading;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Text;

partial class Practice {
    static int inputs, episodes, completed, clean, testRuns, testWins, navigationSamples;
    static string fixture;
    static readonly Dictionary<string,string> contents=new Dictionary<string,string>();
    static readonly string costs=Path.Combine(home,"navigation-v1.tsv");
    static readonly Dictionary<string,int[]> routes=new Dictionary<string,int[]>();
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr hwnd,int command);
    static string folderScore = "";
    static dynamic ShellAt(string directory) {
        dynamic shell=Activator.CreateInstance(System.Type.GetTypeFromProgID("Shell.Application"));
        foreach(dynamic w in shell.Windows()) {
            try {
                if ((IntPtr)(long)w.HWND==GetForegroundWindow() &&
                    String.Equals((string)w.Document.Folder.Self.Path,directory,
                        StringComparison.OrdinalIgnoreCase)) return w;
            } catch (COMException) {}
        }
        return null;
    }
    static string CurrentFolder(dynamic window) {
        return (string)window.Document.Folder.Self.Path;
    }
    static string Selected(dynamic window) {
        dynamic selected=window.Document.SelectedItems();
        return selected.Count==1 ? (string)selected.Item(0).Path : "";
    }
    static void CheckView(dynamic window,string directory) {
        IntPtr h=GetForegroundWindow();
        int process;
        GetWindowThreadProcessId(h,out process);
        if (closing || File.Exists(stop) || h==IntPtr.Zero || h!=(IntPtr)(long)window.HWND ||
            Process.GetProcessById(process).ProcessName.ToLowerInvariant()!="explorer" ||
            !String.Equals((string)CurrentFolder(window),directory,StringComparison.OrdinalIgnoreCase))
            throw new Exception("Explorer focus or location changed");
        foreach (int v in new[]{1,2,16,17,18,27,91,92})
            if(GetAsyncKeyState(v)<0) throw new Exception("External input");
    }
    static void NavigateKey(dynamic window,string directory,int key,string child) {
        CheckView(window,directory);
        if (key==13) {
            if (child==null || Path.GetDirectoryName(child)!=directory ||
                (!Directory.Exists(child) && !(child==path && contents.ContainsKey(child) &&
                Normalize(File.ReadAllText(child))==contents[child])) || (File.GetAttributes(child)&FileAttributes.ReparsePoint)!=0 ||
                Selected(window)!=child || (string)window.Document.FocusedItem.Path!=child)
                throw new Exception("Unconfirmed folder");
            var info=new Gui{size=Marshal.SizeOf(typeof(Gui))};
            var name=new StringBuilder(100);
            if (!GetGUIThreadInfo(0,ref info) || GetAncestor(info.focus,2)!=GetForegroundWindow())
                throw new Exception("Missing folder focus");
            GetClassName(info.focus,name,name.Capacity);
            if (name.ToString()!="DirectUIHWND" && name.ToString()!="SysListView32")
                throw new Exception("Unexpected list focus "+name);
        } else if (key!=36 && key!=40 && key!=35 && key!=38 && key!=8) throw new Exception("Not a navigation key");
        int flag=key==13 || key==8 ? 0 : 1;
        var keys=new[]{new Input{kind=1,a=key,b=flag},new Input{kind=1,a=key,b=flag|2}};
        CheckView(window,directory);
        if (SendInput(2,keys,Marshal.SizeOf(typeof(Input)))!=2) throw new Exception("Input refused");
        inputs++;
        Thread.Sleep(240);
    }
    static int[] Route(string id) {
        if (!routes.ContainsKey(id)) routes[id]=new int[2];
        return routes[id];
    }
    static void ObserveCost(string id,int keys) {
        var r=Route(id);
        r[0]++;
        r[1]+=keys;
        navigationSamples++;
    }
    static double Estimate(string id) {
        var r=Route(id);
        if (r[0]==0) return evaluation?8:-100;
        double mean=(double)r[1]/r[0];
        return evaluation?mean:mean-2*Math.Sqrt(Math.Log(navigationSamples+2)/r[0]);
    }
    static int pairs, baselineKeys, learnedKeys, rescans;
    static string StartingRow(dynamic window,string dir,string goal) {
        if(Selected(window)=="") NavigateKey(window,dir,40,null);
        NavigateKey(window,dir,36,null);
        if(Selected(window)==goal) NavigateKey(window,dir,35,null);
        string anchor=Selected(window);
        if(anchor=="" || anchor==goal) throw new Exception("No independent starting row");
        return anchor;
    }
    static void Seek(dynamic window,string dir,string item) {
        if(!evaluation) {
            Scan(window,dir,item,false);
            return;
        }
        // Alternate which policy goes first. Do not count positioning the
        // test fixture in either cost. Only compare exact matching starts.
        bool baselineFirst=pairs%2==0;
        string anchor=StartingRow(window,dir,item);
        int begin=inputs;
        Scan(window,dir,item,baselineFirst);
        int one=inputs-begin;
        if(Selected(window)!=item || StartingRow(window,dir,item)!=anchor)
            throw new Exception("Different starts in paired trial");
        begin=inputs;
        Scan(window,dir,item,!baselineFirst);
        int two=inputs-begin;
        if(Selected(window)!=item) throw new Exception("Paired target mismatch");
        int original=baselineFirst?one:two;
        int learned=baselineFirst?two:one;
        Log("paired keys baseline="+original+" learned="+learned);
        baselineKeys+=original;
        learnedKeys+=learned;
        pairs++;
        Scoreboard();
        Report("comparison");
    }
    static void Scan(dynamic window,string dir,string item,bool baseline) {
        CheckView(window,dir);
        if (Selected(window)==item) return;
        // Estimate rank from names, without assuming that Shell sorts like the filesystem.
        var options=Directory.GetFileSystemEntries(dir).OrderByDescending(Directory.Exists)
            .ThenBy(s=>s,StringComparer.OrdinalIgnoreCase).ToArray();
        int rank=Array.IndexOf(options,item);
        if(rank<0) throw new Exception("Goal missing");
        string context=(rank*3/options.Length).ToString();
        bool reverse=!baseline && Estimate(context+"R")<Estimate(context+"F");
        string policy=context+(reverse?"R":"F");
        int start=inputs;
        for(int attempt=0;attempt<2;attempt++,reverse=!reverse) {
            if(attempt>0) rescans++;
            var seen=new HashSet<string>();
            if (Selected(window)=="") NavigateKey(window,dir,40,null);
            if (Selected(window)!=item) NavigateKey(window,dir,reverse?35:36,null);
            for(int step=0;step<=options.Length;step++) {
                CheckView(window,dir);
                string current=Selected(window);
                if (current==item) {
                    int cost=inputs-start;
                    if (!evaluation) {
                        File.AppendAllText(costs,policy+"\t"+cost+"\r\n");
                        ObserveCost(policy,cost);
                    }
                    return;
                }
                if (!seen.Add(current)) break;
                NavigateKey(window,dir,reverse?38:40,null);
                for(int wait=0;wait<8 && Selected(window)==current;wait++) Thread.Sleep(100);
            }
        }
        throw new Exception("Selection did not reach fixture item");
    }
    static List<string> Populate(string root,int depth) {
        var files=new List<string>();
        string level=root;
        Directory.CreateDirectory(level);
        for(int n=0;n<depth;n++) {
            var groups=Enumerable.Range(0,rng.Next(2,5)).Select(i=>Path.Combine(level,Sample())).ToArray();
            foreach(string group in groups) Directory.CreateDirectory(group);
            level=groups[rng.Next(groups.Length)];
        }
        int count=rng.Next(5,10);
        for(int i=0;i<count;i++) {
            string file=Path.Combine(level,"Practice-"+Guid.NewGuid().ToString("N").Substring(0,10)+".txt");
            contents.Add(file,Sample());
            using(var writer=new StreamWriter(new FileStream(file,FileMode.CreateNew,FileAccess.Write)))
                writer.Write(contents[file]);
            files.Add(file);
        }
        return files;
    }
    static void VerifyFiles() {
        foreach (var file in contents)
            if ((File.GetAttributes(file.Key)&FileAttributes.ReparsePoint)!=0 ||
                Normalize(File.ReadAllText(file.Key))!=file.Value)
                throw new Exception("Unexpected file state");
    }
    static void WaitForView(dynamic window,string next) {
        for(int j=0;j<40 && !closing;j++) {
            Thread.Sleep(250);
            try { if (CurrentFolder(window)==next) break; } catch(COMException) {}
        }
        CheckView(window,next);
        Thread.Sleep(350);
    }
    static void Scoreboard() {
        folderScore=String.Format("Runs {0}/{1}, clean {2}, held {3}/{4}, learned {5} vs base {6} keys ({7} pairs), samples {8}",
            completed,episodes,clean,testWins,testRuns,learnedKeys,baselineKeys,pairs,navigationSamples);
    }
    static void LongPractice() {
        if (File.Exists(costs)) foreach(string line in File.ReadLines(costs)) {
            var f=line.Split('\t');
            int value;
            if(f.Length==2 && int.TryParse(f[1],out value) && value>0 && value<80)
                ObserveCost(f[0],value);
        }
        phase="preparing folders";
        fixture=Path.Combine(home,"Tree-"+Guid.NewGuid().ToString("N").Substring(0,10));
        Directory.CreateDirectory(fixture);
        var train=new List<string>();
        for(int i=0;i<3;i++) train.AddRange(Populate(Path.Combine(fixture,Sample()),i+1));
        var test=Populate(Path.Combine(fixture,Sample()),4);
        phase="opening Explorer";
        Report("Explorer");
        Process.Start(new ProcessStartInfo(fixture){UseShellExecute=true});
        dynamic window=null;
        for(int i=0;i<100 && window==null && !closing;i++) {
            Thread.Sleep(400);
            try { window=ShellAt(fixture); } catch(COMException) {}
        }
        if (window==null) throw new Exception("No matching Shell window");
        string dir=fixture;
        while(!closing) {
            CheckView(window,dir);
            evaluation=++episodes%4==0;
            if (evaluation) testRuns++;
            var pool=evaluation?test:train;
            path=pool[rng.Next(pool.Count)];
            token=Path.GetFileNameWithoutExtension(path);
            int begin=inputs, initialRetries=retries+saveRetries+rescans;
            phase="locate";
            Scoreboard();
            last="Find "+path.Substring(fixture.Length+1);
            Report(evaluation?"holdout":"practice");
            Log("episode "+episodes);
            VerifyFiles();
            while(Path.GetDirectoryName(path)!=dir) {
                if(!path.StartsWith(dir+Path.DirectorySeparatorChar,StringComparison.Ordinal))
                    throw new Exception("Goal outside fixture");
                string child=Path.Combine(dir,path.Substring(dir.Length+1).Split(Path.DirectorySeparatorChar)[0]);
                Seek(window,dir,child);
                NavigateKey(window,dir,13,child);
                WaitForView(window,child);
                dir=child;
            }
            Seek(window,dir,path);
            phase="open document";
            NavigateKey(window,dir,13,path);
            pid=0;
            for(int i=0;i<100 && !closing;i++) {
                Thread.Sleep(350);
                editor=GetForegroundWindow();
                if(Bound(editor)) break;
            }
            if (!Bound(editor)) throw new Exception("Wrong document");
            GetWindowThreadProcessId(editor,out pid);
            Thread.Sleep(750);
            phase="edit";
            string state=Read();
            if(state!=contents[path]) throw new Exception("Unexpected document data");
            // Two dependent changes. Check the complete artifact after each save.
            string fragment=Sample()+"\n"+Sample();
            string draft=state.Length>60 ? fragment : rng.Next(2)==0 ? state+"\n"+fragment : fragment+"\n"+state;
            int cut=rng.Next(1,draft.Length-1);
            string final=draft.Insert(cut," \""+Sample()+"\"");
            foreach(string target in new[]{draft,final}) {
                tasks++;
                if(evaluation) tested++;
                phase="click";
                PointClick(.25+rng.NextDouble()*.5,.35+rng.NextDouble()*.4);
                if(Read()!=contents[path]) throw new Exception("Document changed");
                Trial(target);
                contents[path]=target;
                VerifyFiles();
            }
            phase="return to folder";
            Guard();
            if(!ShowWindowAsync(editor,6)) throw new Exception("Cannot minimize scratch");
            // Minimize is asynchronous. A transient null foreground handle
            // says nothing about whether the original shell view is ready.
            var expected=(IntPtr)(long)window.HWND;
            int stable=0;
            for(int i=0;i<40 && !closing;i++) {
                Thread.Sleep(200);
                if(File.Exists(stop) || GetAsyncKeyState(27)<0)
                    throw new Exception("Stopped while returning");
                IntPtr foreground=GetForegroundWindow();
                if (foreground==editor || foreground==IntPtr.Zero) { stable=0; continue; }
                if (foreground!=expected) throw new Exception("Different foreground after save");
                try {
                    CheckView(window,dir);
                    if (Selected(window)==path) {
                        if (++stable==2) break;
                    } else stable=0;
                } catch(COMException) { stable=0; }
            }
            if(stable!=2) throw new Exception("Original folder and selection did not settle");
            CheckView(window,dir);
            if(Selected(window)!=path) throw new Exception("Selection changed after save");
            while(dir!=fixture) {
                string parent=Path.GetDirectoryName(dir);
                if (!parent.StartsWith(fixture,StringComparison.Ordinal)) throw new Exception("Outside fixture");
                NavigateKey(window,dir,8,null);
                WaitForView(window,parent);
                dir=parent;
            }
            VerifyFiles();
            completed++;
            if(evaluation) testWins++;
            if(retries+saveRetries+rescans==initialRetries) clean++;
            Scoreboard();
            phase="complete";
            last=String.Format("Run {0} verified, {1} navigation keys, {2} files checked",
                episodes,inputs-begin,contents.Count);
            Log(last);
            Report("complete");
            for(int i=0;i<10;i++) {Thread.Sleep(500); CheckView(window,dir);}
        }
    }
}
