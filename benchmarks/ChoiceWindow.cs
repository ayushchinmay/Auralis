// Two disposable, independently logged Windows processes for desktop regression tests.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class ChoiceWindow : Form {
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out int pid);
    readonly List<string> picks = new List<string>();
    readonly FlowLayoutPanel panel = new FlowLayoutPanel {
        FlowDirection = FlowDirection.TopDown, Dock = DockStyle.Fill, Padding = new Padding(20)
    };
    readonly string[][] fields;
    readonly string log;
    IntPtr next;
    int nextPid;
    string receipt = "";
    bool transitioning;

    protected override bool ShowWithoutActivation { get { return nextPid==0; } }

    ChoiceWindow(string[] args) {
        next = new IntPtr(long.Parse(args[0]));
        nextPid = int.Parse(args[1]);
        log = nextPid == 0 ? "finish" : "start";
        fields = File.ReadAllLines(log+".fields").Select(s => s.Split('|')).ToArray();
        Text = "Auralis Lab " + log;
        Size = new Size(780,460);
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Segoe UI", 12);
        Controls.Add(panel);
        if (nextPid==0) Activated += (s,e) => {
            if(receipt=="" && File.Exists("transfer")) {
                receipt=File.ReadAllText("transfer");
                Render();
            }
        };
        Shown += (s,e) => {
            Render();
            if (nextPid!=0) Activate();
            Console.WriteLine(Handle.ToInt64());
            Console.Out.Flush();
            new System.Threading.Thread(()=> {
                if (nextPid!=0) {
                    var pair=Console.ReadLine();
                    if(pair!=null) {
                        string[] parts=pair.Split(' ');
                        Invoke(new Action(()=>{
                            next=new IntPtr(long.Parse(parts[0]));
                            nextPid=int.Parse(parts[1]);
                        }));
                        Console.WriteLine("ready");
                        Console.Out.Flush();
                    }
                }
                Console.ReadLine();
                if (!IsDisposed) BeginInvoke(new Action(Close));
            }) {IsBackground=true}.Start();
        };
    }

    void Render() {
        while(panel.Controls.Count>0) panel.Controls[0].Dispose();
        panel.Controls.Add(new Label {AutoSize=true, MaximumSize=new Size(700,0),
            Text="Selections   " + receipt + " " + string.Join(" / ",picks)});
        if (picks.Count==fields.Length) return;
        var field=fields[picks.Count];
        panel.Controls.Add(new Label {AutoSize=true,Text=field[0]});
        foreach(string option in field.Skip(1)) {
            var b=new Button {Text=option,Width=400,Height=46};
            b.Click+=(s,e)=>{
                if (transitioning) return;
                transitioning=true;
                File.AppendAllText(log,option+Environment.NewLine);
                picks.Add(option);
                BeginInvoke(new Action(()=>{
                    Render();
                    transitioning=false;
                    if(picks.Count==fields.Length && nextPid!=0) {
                        int actual;
                        GetWindowThreadProcessId(next,out actual);
                        if(actual!=nextPid || GetForegroundWindow()!=Handle) return;
                        var values=picks.ToArray();
                        if(File.Exists("reverse")) Array.Reverse(values);
                        if(!File.Exists("missing"))
                            File.WriteAllText("transfer",string.Join(" / ",values));
                        SetForegroundWindow(next);
                    }
                }));
            };
            panel.Controls.Add(b);
        }
    }

    [STAThread] static void Main(string[] args) {
        Application.ThreadException += (s,e) => {
            File.WriteAllText("failure",e.Exception.ToString());
            Application.Exit();
        };
        Application.EnableVisualStyles();
        Application.Run(new ChoiceWindow(args));
    }
}