// Private single-use handoff. Only a folder or one direct child can be
// selected. Never invoke a file's associated verb or send simulated keys.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Windows.Foundation;
using StorageFolder = Windows.Storage.StorageFolder;
using Windows.System;

static class FolderNav
{
    [StructLayout(LayoutKind.Sequential)]
    struct Input { public uint size, tick; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref Input info);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("shell32.dll", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern IntPtr ILCreateFromPathW(string path);
    [DllImport("shell32.dll", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern bool SHGetPathFromIDListW(IntPtr item, StringBuilder path);
    [DllImport("shell32.dll", ExactSpelling=true)]
    static extern int SHOpenFolderAndSelectItems(IntPtr item, uint count, IntPtr children, uint flags);

    static bool Approved(string line, out uint tick)
    {
        tick = 0;
        if (line == null || !Regex.IsMatch(line,@"\Ago [0-9]{1,10} [1-9][0-9]{0,18}\z")) return false;
        var fields = line.Split(' ');
        long hwnd;
        if (!uint.TryParse(fields[1],out tick) || !long.TryParse(fields[2],out hwnd)) return false;
        var window = new IntPtr(hwnd);
        var info = new Input { size = (uint)Marshal.SizeOf(typeof(Input)) };
        return IsWindowVisible(window) && !IsIconic(window) && GetForegroundWindow() == window &&
            GetLastInputInfo(ref info) && info.tick == tick;
    }

    static bool FileName(string value)
    {
        if (value.Length > 80 ||
            !Regex.IsMatch(value,@"\A[A-Za-z0-9]+(?:(?:[ _-]| - )[A-Za-z0-9]+){0,11}(?: \([1-9][0-9]{0,3}\))?\.[A-Za-z0-9_]+\z") ||
            Regex.IsMatch(value,@"\A(?i:con|prn|aux|nul|clock|(?:com|lpt)[0-9])(?: \([1-9][0-9]{0,3}\))?\.")) return false;
        string suffix = Path.GetExtension(value).ToLowerInvariant();
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("explorer.extensions"))
        using (var reader = new StreamReader(stream,Encoding.ASCII,false)) {
            string line;
            while ((line = reader.ReadLine()) != null)
                if (suffix == line) return true;
        }
        return false;
    }

    static bool Local(string folder, string file)
    {
        if (folder.Length > 180 || folder.EndsWith(@"\") || folder.Contains(".{") ||
            !FolderView.Matches(folder,file,folder,new[] {file}) ||
            Path.GetFullPath(folder) != folder || folder.Split('\\').Length < 3 ||
            new DriveInfo(folder.Substring(0,3)).DriveType != DriveType.Fixed) return false;
        const FileAttributes unsafeFlags = (FileAttributes)0x441406;
        string dir = folder.Substring(0,3);
        foreach (string part in folder.Substring(3).Split('\\')) {
            dir = Path.Combine(dir,part);
            var attrs = File.GetAttributes(dir);
            if ((attrs & (FileAttributes.Directory | FileAttributes.ReparsePoint | FileAttributes.Offline)) !=
                    FileAttributes.Directory) return false;
        }
        if ((File.GetAttributes(folder) & unsafeFlags) != 0) return false;
        return file == null || (file.Length < 260 &&
            (File.GetAttributes(file) & (unsafeFlags | FileAttributes.Directory)) == 0);
    }

    static T Result<T>(IAsyncOperation<T> operation)
    {
        var watch = Stopwatch.StartNew();
        while (operation.Status == AsyncStatus.Started) {
            if (watch.ElapsedMilliseconds > 3000) {
                operation.Cancel();
                throw new TimeoutException();
            }
            Application.DoEvents();
            Thread.Sleep(10);
        }
        return operation.GetResults();
    }

    static string Decode(string value)
    {
        return new UTF8Encoding(false,true).GetString(Convert.FromBase64String(value));
    }

    static string Run()
    {
        string request = Console.ReadLine();
        if (request == null || request.Length > 1024) return "unavailable";
        var parts = request.Split(' ');
        if (parts.Length != 2) return "unavailable";
        string folder = Decode(parts[0]);
        string name = parts[1] == "-" ? null : Decode(parts[1]);
        if (name != null && !FileName(name)) return "unavailable";
        string file = name == null ? null : Path.Combine(folder,name);
        if (!Local(folder,file)) return "unavailable";
        StorageFolder location = null;
        IntPtr item = IntPtr.Zero;
        try {
            if (file == null) {
                location = Result(StorageFolder.GetFolderFromPathAsync(folder));
                if (!FolderView.Matches(folder,null,location.Path,null)) return "unavailable";
            } else {
                item = ILCreateFromPathW(file);
                var path = new StringBuilder(260);
                if (item == IntPtr.Zero || !SHGetPathFromIDListW(item,path) ||
                    !FolderView.Matches(folder,file,folder,new[] {path.ToString()})) return "unavailable";
            }
            Console.WriteLine("ready");
            Console.Out.Flush();
            string line = Console.ReadLine();
            uint tick;
            if (!Approved(line,out tick) || !Local(folder,file) || !Approved(line,out tick)) return "cancelled";
            try {
                // Passing exactly zero children selects the absolute item in
                // its parent. No edit flag, file launch, or default verb.
                bool accepted = file == null ? Result(Launcher.LaunchFolderAsync(location)) :
                    SHOpenFolderAndSelectItems(item,0,IntPtr.Zero,0) == 0;
                if (!accepted) return "failed";
            } catch (Exception) { return "uncertain"; }
            try { return FolderView.Confirm(folder,file,tick) ? "verified" : "accepted"; }
            catch (Exception) { return "accepted"; }
        } finally {
            if (item != IntPtr.Zero) Marshal.FreeCoTaskMem(item);
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        string reply = "unavailable";
        try { if (args.Length == 0 && Environment.Is64BitProcess) reply = Run(); }
        catch (Exception) { /* No path, exception text or file identity leaves this process. */ }
        Console.WriteLine(reply);
        return 0;
    }
}
