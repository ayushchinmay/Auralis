// Guest-only transfer test. The shell supplies observations. All actions are
// keyboard events and only fixture directories may be opened.
using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Threading;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Text;

partial class Practice {
    static int found, planned, inputs, descents;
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
                !Directory.Exists(child) || (File.GetAttributes(child)&FileAttributes.ReparsePoint)!=0 ||
                Selected(window)!=child || (string)window.Document.FocusedItem.Path!=child)
                throw new Exception("Unconfirmed folder");
            var info=new Gui{size=Marshal.SizeOf(typeof(Gui))};
            var name=new StringBuilder(100);
            if (!GetGUIThreadInfo(0,ref info) || GetAncestor(info.focus,2)!=GetForegroundWindow())
                throw new Exception("Missing folder focus");
            GetClassName(info.focus,name,name.Capacity);
            if (name.ToString()!="DirectUIHWND" && name.ToString()!="SysListView32")
                throw new Exception("Unexpected list focus "+name);
        } else if (key!=36 && key!=40) throw new Exception("Not a navigation key");
        int flag=key==13?0:1;
        var keys=new[]{new Input{kind=1,a=key,b=flag},new Input{kind=1,a=key,b=flag|2}};
        CheckView(window,directory);
        if (SendInput(2,keys,Marshal.SizeOf(typeof(Input)))!=2) throw new Exception("Input refused");
        inputs++;
        Thread.Sleep(240);
    }
    static void Seek(dynamic window,string dir,string item) {
        var seen=new HashSet<string>();
        bool started=false;
        for (int step=0;step<18;step++) {
            CheckView(window,dir);
            string current=Selected(window);
            if (current==item) return;
            // Home can leave the first row focused with zero selected items.
            // Establish selection before scanning and stop on repeated state.
            int key=current!="" && !started ? 36 : 40;
            if (key==36) started=true;
            else if (!seen.Add(current)) break;
            NavigateKey(window,dir,key,null);
            for(int wait=0;wait<8 && Selected(window)==current;wait++) Thread.Sleep(100);
        }
        throw new Exception("Selection did not reach "+Path.GetFileName(item));
    }
    static void ExplorerTest() {
        phase="creating fixture";
        string root=Path.Combine(home,"Tree-"+Guid.NewGuid().ToString("N").Substring(0,10));
        var goals=new List<string>();
        string level=root;
        for(int depth=0;depth<3;depth++) {
            Directory.CreateDirectory(level);
            string stem=Sample();
            var options=new List<string>();
            int count=rng.Next(6,10);
            for(int j=0;j<count;j++) {
                string file=Path.Combine(level,stem+" "+(j+1)+".txt");
                using(var writer=new StreamWriter(new FileStream(file,FileMode.CreateNew,FileAccess.Write)))
                    writer.Write(Sample());
                options.Add(file);
            }
            goals.AddRange(options.OrderBy(x=>rng.Next()).Take(3));
            if (depth<2) {
                var groups=Enumerable.Range(0,3).Select(i=>Path.Combine(level,Sample())).ToArray();
                foreach(string group in groups) Directory.CreateDirectory(group);
                level=groups[rng.Next(groups.Length)];
            }
        }
        planned=goals.Count;
        phase="opening Explorer";
        Report("Explorer");
        Process.Start(new ProcessStartInfo(root){UseShellExecute=true});
        dynamic window=null;
        for (int i=0;i<100 && window==null && !closing;i++) {
            Thread.Sleep(400);
            try { window=ShellAt(root); } catch(COMException) {}
        }
        if (window==null) throw new Exception("No matching Shell window");
        string dir=root;
        foreach(string goal in goals) {
            phase="Explorer "+(found+1);
            last="Find "+goal.Substring(root.Length+1);
            Report("Explorer");
            while (Path.GetDirectoryName(goal)!=dir) {
                if (!goal.StartsWith(dir+Path.DirectorySeparatorChar,StringComparison.Ordinal))
                    throw new Exception("Goal outside current subtree");
                string child=Path.Combine(dir,goal.Substring(dir.Length+1).Split(Path.DirectorySeparatorChar)[0]);
                Seek(window,dir,child);
                NavigateKey(window,dir,13,child);
                for(int j=0;j<40;j++) {
                    Thread.Sleep(250);
                    try { if (CurrentFolder(window)==child) break; } catch(COMException) {}
                }
                CheckView(window,child);
                descents++;
                dir=child;
                Thread.Sleep(600);
            }
            Seek(window,dir,goal);
            Thread.Sleep(300);
            CheckView(window,dir);
            if (!File.Exists(goal) || (string)Selected(window)!=goal ||
                (string)CurrentFolder(window)!=Path.GetDirectoryName(goal))
                throw new Exception("Shell verification failed");
            found++;
            folderScore=String.Format("Explorer {0}/{1}, {2} descents, {3} keys",found,planned,descents,inputs);
            Log(folderScore);
            Report("Explorer");
        }
        Thread.Sleep(1500);
        CheckView(window,dir);
    }
}
