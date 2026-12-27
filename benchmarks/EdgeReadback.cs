// Synthetic Edge lab only. Never enumerate the desktop or inspect an edit control.
using System;
using System.Collections.Generic;
using System.Text;
using System.Windows.Automation;
using System.Runtime.InteropServices;

class EdgeReadback {
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);

    static string Read(AutomationElement node) {
        if (node.Current.IsOffscreen || node.Current.IsPassword || node.Current.BoundingRectangle.IsEmpty)
            throw new InvalidOperationException();
        return node.Current.Name;
    }

    static int Main(string[] args) {
        try {
            Console.InputEncoding = new UTF8Encoding(false);
            IntPtr hwnd = new IntPtr(long.Parse(args[0]));
            uint pid;
            if (GetWindowThreadProcessId(hwnd, out pid) == 0 || pid != uint.Parse(args[1])) return 2;
            AutomationElement window = AutomationElement.FromHandle(hwnd);
            if (window.Current.ProcessId != pid) return 2;
            var docs = window.FindAll(TreeScope.Descendants,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Document));
            if (docs.Count != 1) return 3;
            var doc = docs[0];
            string uri = Console.ReadLine();
            Read(doc);
            var value = (ValuePattern)doc.GetCurrentPattern(ValuePattern.Pattern);
            if (!value.Current.IsReadOnly || value.Current.Value != uri) return 4;
            var nodes = doc.FindAll(TreeScope.Descendants, Automation.ControlViewCondition);
            var lines = new List<string>();
            int lists = 0, headings = 0;
            foreach (AutomationElement node in nodes) {
                var kind = node.Current.ControlType;
                if (node.Current.IsPassword || kind == ControlType.Edit) return 5;
                if (kind == ControlType.Text && lists == 0) {
                    ++headings;
                    lines.Add(Read(node));
                } else if (kind == ControlType.List) {
                    ++lists;
                    Read(node);
                    foreach (AutomationElement item in node.FindAll(TreeScope.Children,
                            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem))) {
                        lines.Add(Read(item));
                    }
                }
            }
            if (headings != 1 || lists != 1 || lines.Count < 2) return 6;
            foreach (string line in lines) if (line != Console.ReadLine()) return 7;
            if (Console.ReadLine() != null || value.Current.Value != uri) return 8;
            return 0;
        } catch (Exception) { return 9; }
    }
}
