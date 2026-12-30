// Two unprivileged launchers. Only Setup carries a compressed runtime.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

[assembly: AssemblyTitle("Open Computer Use")]
[assembly: AssemblyProduct("Open Computer Use")]
[assembly: AssemblyDescription("Open Computer Use for Windows")]

static class WindowsHost
{
    static readonly Assembly Self = Assembly.GetExecutingAssembly();

    static void Check(bool condition)
    {
        if (!condition) throw new InvalidDataException();
    }

    static void NoLink(string path)
    {
        Check((File.GetAttributes(path) & FileAttributes.ReparsePoint) == 0);
    }

    static string Digest(Stream input)
    {
        using (var hash = SHA256.Create())
            return BitConverter.ToString(hash.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
    }

#if SETUP
    sealed class Scratch : IDisposable
    {
        public readonly string Root = Path.Combine(Path.GetTempPath(), "OCU-" + Guid.NewGuid().ToString("N"));
        readonly List<string> files = new List<string>();
        readonly List<string> folders = new List<string>();

        void Folder(string path)
        {
            if (Directory.Exists(path)) { NoLink(path); return; }
            if (path != Root) Folder(Path.GetDirectoryName(path));
            Directory.CreateDirectory(path);
            NoLink(path);
            folders.Add(path);
        }

        public void Extract()
        {
            Check(!Directory.Exists(Root));
            Folder(Root);
            using (var stream = Self.GetManifestResourceStream("payload"))
            {
                using (var reader = new StreamReader(Self.GetManifestResourceStream("checksum")))
                    Check(Digest(stream) == reader.ReadToEnd());
                stream.Position = 0;
                using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
                foreach (var entry in archive.Entries)
                {
                    var name = entry.FullName;
                    Check(name == "Setup.pyw" || name == "Open Computer Use.exe" || name.StartsWith("runtime/", StringComparison.Ordinal));
                    Check(name.IndexOfAny(new char[] { '\\', ':' }) == -1 && !name.Contains(".."));
                    var file = Path.GetFullPath(Path.Combine(Root, name));
                    Check(file.StartsWith(Root + "\\", StringComparison.OrdinalIgnoreCase));
                    Folder(Path.GetDirectoryName(file));
                    using (var input = entry.Open())
                    using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    {
                        files.Add(file);
                        input.CopyTo(output);
                    }
                }
            }
        }

        public void Dispose()
        {
            // Only clean up files created by this process. Never recursively delete a tree.
            try
            {
                foreach (var dir in folders) NoLink(dir);
                foreach (var file in files) File.Delete(file);
                for (int i = folders.Count - 1; i >= 0; i--) Directory.Delete(folders[i], false);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }
#else
    static void Verify(string root)
    {
        NoLink(root);
        Check(Path.GetFileName(root) == "app" && File.Exists(Path.Combine(root, "release.json")));
        var expected = new Dictionary<string, string>(StringComparer.Ordinal);
        var allowed = new HashSet<string>(StringComparer.Ordinal);
        using (var reader = new StreamReader(Self.GetManifestResourceStream("manifest")))
        {
            string line;
            while ((line = reader.ReadLine()) != null)
            {
                string name = line.Substring(65).Replace('/', '\\');
                expected.Add(name, line.Substring(0, 64));
                for (string dir = Path.GetDirectoryName(name); !String.IsNullOrEmpty(dir); dir = Path.GetDirectoryName(dir))
                    allowed.Add(dir);
            }
        }
        var directories = new Stack<string>();
        directories.Push(root);
        while (directories.Count > 0)
        {
            foreach (string item in Directory.GetFileSystemEntries(directories.Pop()))
            {
                NoLink(item);
                var relative = item.Substring(root.Length + 1);
                if (Directory.Exists(item)) { Check(allowed.Contains(relative)); directories.Push(item); continue; }
                if (relative == "release.json" || relative == "Open Computer Use.exe") continue;
                string digest;
                Check(expected.TryGetValue(relative, out digest));
                using (var file = File.OpenRead(item)) Check(Digest(file) == digest);
                expected.Remove(relative);
            }
        }
        Check(expected.Count == 0);
    }
#endif

    static int Run(string root, string script, string option)
    {
        string binary = option == "" ? "pythonw.exe" : "python.exe";
        var start = new ProcessStartInfo(Path.Combine(root, "runtime", binary), "-I -B -S \"" + script + "\" " + option);
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.WorkingDirectory = root;
        foreach (var key in new [] { "TCL_LIBRARY", "TK_LIBRARY", "TCLLIBPATH" })
            start.EnvironmentVariables.Remove(key);
        using (var child = Process.Start(start))
        {
            child.WaitForExit();
            return child.ExitCode;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try
        {
            Check(args.Length <= 1);
            string option = args.Length == 0 ? "" : args[0];
#if SETUP
            Check(Array.IndexOf(new [] { "", "status", "install", "update", "uninstall" }, option) >= 0);
            using (var temp = new Scratch())
            {
                temp.Extract();
                return Run(temp.Root, "Setup.pyw", option);
            }
#else
            Check(option == "" || option == "doctor");
            var root = Path.GetDirectoryName(Self.Location);
            Verify(root);
            return Run(root, "Open Computer Use.pyw", option);
#endif
        }
        catch (Exception)
        {
            if (args.Length == 0)
                MessageBox.Show("Open Computer Use could not start. Verify your download, temporary folder access and free disk space.",
                                "Open Computer Use", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
    }
}
