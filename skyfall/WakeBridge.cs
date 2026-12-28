// One explicitly armed, foreground-only Windows wake phrase. No transcripts leave this process.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Text.RegularExpressions;
using System.Threading;

[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
static class WakeBridge
{
#if !WAKE_SAMPLE
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
#endif

    static int Main(string[] args)
    {
        try
        {
            Func<bool> allowed;
            string phrase;
#if WAKE_SAMPLE
            if (args.Length != 1) return 2;
            phrase = args[0];
            allowed = () => true;
#else
            uint pid;
            long window;
            if ((args.Length != 2 && !(args.Length == 3 && args[2] == "still")) ||
                !UInt32.TryParse(args[0], out pid) || pid == 0 ||
                !Int64.TryParse(args[1], out window) || window <= 0) return 2;
            var handle = new IntPtr(window);
            string grant = Console.ReadLine();
            if (grant == null || !grant.StartsWith("arm ")) return 2;
            phrase = grant.Substring(4);
            var stop = new ManualResetEventSlim(false);
            var clock = Stopwatch.StartNew();
            allowed = () => {
                uint owner;
                return !stop.IsSet && clock.ElapsedMilliseconds < 120000 &&
                    GetForegroundWindow() == handle && GetWindowThreadProcessId(handle, out owner) != 0 && owner == pid;
            };
            new Thread(new ThreadStart(delegate {
                try { Console.ReadLine(); } catch (IOException) { }
                finally { stop.Set(); }
            })) { IsBackground = true }.Start();
            new Thread(new ThreadStart(delegate {
                while (allowed()) Thread.Sleep(10);
                stop.Set();
                Thread.Sleep(120);
                Environment.Exit(3);
            })) { IsBackground = true }.Start();
#endif
            if (!allowed() || phrase.Length > 36 || !Regex.IsMatch(phrase, @"\A[a-z]{2,16}( [a-z]{2,16}){1,3}\z"))
                return 2;
            var info = SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(
                r => r.Culture.Name == "en-US" && r.Id == "MS-1033-80-DESK");
            if (info == null) return 4;
            using (var engine = new SpeechRecognitionEngine(info))
            using (var done = new ManualResetEvent(false))
            {
                var grammar = new GrammarBuilder { Culture = info.Culture };
                grammar.Append(new Choices(phrase, "next tab", "open file", "send the email", "hello there",
                                           "do not listen", "hey computer", "close the window"));
                engine.LoadGrammar(new Grammar(grammar));
                engine.InitialSilenceTimeout = TimeSpan.Zero;
                engine.BabbleTimeout = TimeSpan.Zero;
                engine.EndSilenceTimeout = TimeSpan.FromMilliseconds(350);
                engine.EndSilenceTimeoutAmbiguous = TimeSpan.FromMilliseconds(500);
                bool heard = false;
                engine.SpeechRecognized += (s, e) => {
                    if (allowed() && e.Result.Confidence >= .80 &&
                        String.Equals(e.Result.Text, phrase, StringComparison.OrdinalIgnoreCase))
                    {
                        heard = true;
                        done.Set();
                    }
                };
                engine.RecognizeCompleted += (s, e) => done.Set();
#if WAKE_SAMPLE
                var source = new MemoryStream();
                Console.OpenStandardInput().CopyTo(source);
                source.Position = 0;
                engine.SetInputToAudioStream(source, new SpeechAudioFormatInfo(
                    16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono));
#else
                if (!allowed()) return 3;
                var badge = args.Length == 3 ? VoiceBadge.Prepare(args[2], handle, true, allowed) : null;
                engine.SetInputToDefaultAudioDevice();
#endif
                if (!allowed()) return 3;
                engine.RecognizeAsync(RecognizeMode.Multiple);
#if !WAKE_SAMPLE
                if (badge != null) badge.Ready();
#endif
                Console.WriteLine("armed");
                bool ready = done.WaitOne(118000);
                engine.RecognizeAsyncCancel();
                if (!allowed()) return 3;
                Console.WriteLine(ready && heard ? "awake" : "expired");
                return 0;
            }
        }
        catch (Exception) { return 4; }
    }
}
