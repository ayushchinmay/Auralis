using System;
using System.Linq;
using System.Windows.Forms;

class GuestPanel {
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        var form = new Form {Text="Layout options", Width=440, Height=360, StartPosition=FormStartPosition.CenterScreen};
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
            };
        }
        form.Shown += delegate {form.Activate(); Console.WriteLine("ready");};
        Application.Run(form);
    }
}
