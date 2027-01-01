using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Forms;

// The window gets only field headings and option labels. No goal or answer key.
class GuestChoices : Form {
    string[] fields;
    List<string> log = new List<string>();
    GuestChoices(string[] args) {
        fields=args;
        Text="Studio preferences";
        FormBorderStyle=FormBorderStyle.None;
        StartPosition=FormStartPosition.Manual;
        SetBounds(24,120,350,376);
        TopMost=true;
        RenderField();
        Shown+=delegate { Activate(); Record("ready"); };
    }
    static void Record(string line) {
        Console.WriteLine(line);
        Console.Out.Flush();
    }
    void RenderField() {
        Controls.Clear();
        if(log.Count>0)
            Controls.Add(new Label {Left=20,Top=16,Width=320,Text="Selected "+String.Join(", ",log)});
        if(log.Count==fields.Length) return;
        var field=fields[log.Count].Split('|');
        Controls.Add(new Label {Left=20,Top=54,Width=310,Text=field[0]});
        int y=86;
        foreach(string label in field.Skip(1)) {
            var b=new Button {Text=label,Left=20,Top=y,Width=300,Height=44};
            b.Click+=delegate {
                Record(b.Text);
                log.Add(b.Text);
                RenderField();
            };
            Controls.Add(b);
            y+=54;
        }
    }
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles();
        Application.Run(new GuestChoices(args));
    }
}
