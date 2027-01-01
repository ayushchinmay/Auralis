using System;
using System.Diagnostics;
using System.IO;
using System.Management;
using System.Speech.AudioFormat;
using System.Speech.Synthesis;

class Lab {
    static bool IsLab() {
        var vm = new Guid("12437360-4f7f-4077-8dc0-862eeab66b29");
        // SMBIOS can expose the first three fields in network byte order.
        var bytes = vm.ToByteArray();
        Array.Reverse(bytes, 0, 4);
        Array.Reverse(bytes, 4, 2);
        Array.Reverse(bytes, 6, 2);
        using (var query = new ManagementObjectSearcher("SELECT UUID,Name FROM Win32_ComputerSystemProduct")) {
            foreach (ManagementObject product in query.Get()) {
                var id = new Guid((string)product["UUID"]);
                if ((string)product["Name"] == "VirtualBox" && (id == vm || id == new Guid(bytes)))
                    return true;
            }
        }
        return false;
    }

    static int Main(string[] args) {
        var drive = new DriveInfo(Path.GetPathRoot(typeof(Lab).Assembly.Location));
        if (drive.DriveType != DriveType.CDRom || drive.VolumeLabel != "AURALIS" || !IsLab())
            return 2;
        if (args.Length == 2 && args[0] == "--pcm") {
            using (var pcm = new MemoryStream())
            using (var voice = new SpeechSynthesizer()) {
                var format = new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono);
                voice.SetOutputToAudioStream(pcm, format);
                voice.Speak(args[1]);
                pcm.WriteTo(Console.OpenStandardOutput());
            }
            return 0;
        }
        Console.WriteLine("\n\n\n\n\n\n\nGuest routing probe");
        var dir = drive.Name;
        var child = new ProcessStartInfo(Path.Combine(dir, "python.exe"), "-I -B -S check.py") {
            UseShellExecute = false, WorkingDirectory = dir
        };
        child.EnvironmentVariables["AURALIS_GUEST_PROBE"] = "1";
        using (var process = Process.Start(child)) {
            process.WaitForExit();
            Console.WriteLine("Exit code {0}.", process.ExitCode);
            System.Threading.Thread.Sleep(2500);
            return process.ExitCode;
        }
    }
}
