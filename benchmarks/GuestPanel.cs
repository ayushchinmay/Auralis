using System;
using System.Linq;
using System.Windows.Forms;

class GuestPanel {
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        var form = new Form {Text="Layout options", Width=440, Height=480, StartPosition=FormStartPosition.CenterScreen};
        var modes = new[]{"Slate","Amber","Ocean","Fern","Pearl","Indigo"}.OrderBy(n=>Guid.NewGuid()).Take(3)
            .Select((name,i)=>new RadioButton {Text=name, Checked=i==0, Left=40, Top=295+i*40, Width=220}).ToArray();
        var boxes = new[]{"Rulers", "Margins", "Guides", "Grid lines"}.Select((label,i) =>
            new CheckBox {Text=label, Checked=i%2==1, Left=40, Width=300, Height=38}).ToArray();
        int y=25;
        foreach(var box in boxes.OrderBy(b=>Guid.NewGuid())){
            box.Top=y;
            y+=60;
            form.Controls.Add(box);
            box.CheckedChanged += delegate {
                Console.WriteLine(String.Concat(boxes.Select(b=>b.Checked ? "1":"0")));
                Console.Out.Flush();
                form.BeginInvoke((Action)delegate {
                    int old=boxes[0].Top;
                    boxes[0].Top=boxes[2].Top;
                    boxes[2].Top=old;
                });
            };
        }
        foreach(var mode in modes){
            form.Controls.Add(mode);
            mode.CheckedChanged += delegate {
                if(mode.Checked) {Console.WriteLine("mode="+mode.Text); Console.Out.Flush();}
            };
        }
        form.Shown += delegate {form.Activate(); Console.WriteLine("ready "+String.Join(" ",modes.Select(m=>m.Text)));};
        Application.Run(form);
    }
}
