// Non-shipping host for the exact VLC component built into EditorNav.
// The target must be the signed copy in this disposable lab directory.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Threading;

static class VlcFixture {
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);

    static int Main(string[] args) {
        if (args.Length != 5 || args[2] != "vlc" || !SetProcessDpiAwarenessContext(new IntPtr(-4))) return 2;
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        int pid = int.Parse(args[0]);
        if (!Directory.Exists(Path.Combine(folder,"portable")) ||
            !String.Equals(Process.GetProcessById(pid).MainModule.FileName,Path.Combine(folder,"vlc.exe"),
                           StringComparison.OrdinalIgnoreCase)) return 3;
        using (var stop = EventWaitHandle.OpenExisting(@"Local\SkyFall-"+args[4],
                EventWaitHandleRights.Synchronize | EventWaitHandleRights.Modify)) {
            int marks = 0;
            var tools = new VlcTools(new IntPtr(long.Parse(args[1])),pid,stop,(box,caption) => {
                bool video = args[3] == "vlcvideo" && caption == "Video Effects";
                bool nested = args[3] == "vlcequalizer" || args[3] == "vlccompressor" ||
                    args[3] == "vlcspatializer" || args[3] == "vlcwidener" || args[3] == "vlcaudioadvanced" ||
                    args[3] == "vlcessential" || args[3] == "vlccrop" || args[3] == "vlccolors" ||
                    args[3] == "vlcgeometry" || args[3] == "vlcoverlay" || args[3] == "vlcvideoadvanced";
                if (++marks > (nested ? 3 : video ? 2 : 1) || box.Width<=0 || box.Height<=0 ||
                    (!video && !nested && !caption.StartsWith("Tools"))) throw new Exception();
                if (caption == "Geometry" && File.Exists(Path.Combine(folder,"stop-before-page"))) stop.Set();
                if (video && File.Exists(Path.Combine(folder,"stop-before-tab"))) stop.Set();
                if (File.Exists(Path.Combine(folder,"stop-before-action"))) stop.Set();
            });
            string result = tools.Open(args[3]);
            Console.WriteLine(result);
            bool existing = File.Exists(Path.Combine(folder,"existing-dialog"));
            int expected = existing ? 1 : args[3] == "vlcvideo" ? 2 : args[3] == "vlcgeometry" ? 3 : 1;
            if (existing && args[3] == "vlcessential" && marks == 2) expected = 2;
            return marks != (result == "opened" || result == "changed" ? expected : 0) ? 4 : 0;
        }
    }
}
