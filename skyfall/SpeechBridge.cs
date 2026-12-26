// Input is a private mono PCM pipe, never a default audio device. Reply with one
// vocabulary index and a confidence, or abstain. No dictation, speech files or actions.
using System;
using System.IO;
using System.Linq;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Text.RegularExpressions;
using System.Threading;

static class SpeechBridge
{
    // SAPI asks for a length before reading. Bound the pipe to seven seconds.
    // Short writes from the producer are frames, not the end of the utterance.
    sealed class AudioPipe : Stream
    {
        readonly Stream pipe = Console.OpenStandardInput();
        long consumed;
        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return false; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return 7 * 32000; } }
        public override long Position
        {
            get { return consumed; }
            set { if (value != consumed) throw new NotSupportedException(); }
        }
        public override long Seek(long offset, SeekOrigin origin)
        {
            if ((origin == SeekOrigin.Current && offset == 0) ||
                (origin == SeekOrigin.Begin && offset == consumed)) return consumed;
            throw new NotSupportedException();
        }
        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] b, int o, int n) { throw new NotSupportedException(); }
        public override void Flush() { }
        public override int Read(byte[] b, int offset, int count)
        {
            int total = 0;
            count = (int)Math.Min(count, Length - consumed);
            while (total < count)
            {
                int size = pipe.Read(b, offset + total, count - total);
                if (size == 0) break;
                total += size;
            }
            consumed += total;
            return total;
        }
        protected override void Dispose(bool disposing)
        {
            if (disposing) pipe.Dispose();
            base.Dispose(disposing);
        }
    }

    static int Main(string[] args)
    {
        if (args.Length != 1) return 2;
        try
        {
            var words = args[0].Split('|');
            if (words.Length < 2 || words.Length > 600 ||
                words.Any(s => !Regex.IsMatch(s, @"\A[a-z ]{2,80}\z"))) return 2;
            var info = SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(
                r => r.Culture.Name == "en-US" && r.Id == "MS-1033-80-DESK");
            if (info == null) { Console.WriteLine("unavailable"); return 0; }
            using (var engine = new SpeechRecognitionEngine(info))
            using (var input = new AudioPipe())
            using (var done = new ManualResetEvent(false))
            {
                var grammar = new GrammarBuilder { Culture = info.Culture };
                grammar.Append(new Choices(words));
                engine.LoadGrammar(new Grammar(grammar));
                engine.InitialSilenceTimeout = TimeSpan.Zero;
                engine.BabbleTimeout = TimeSpan.Zero;
                engine.EndSilenceTimeout = TimeSpan.FromMilliseconds(550);
                engine.EndSilenceTimeoutAmbiguous = TimeSpan.FromMilliseconds(750);
                var format = new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono);
                engine.SetInputToAudioStream(input, format);
                int count = 0, match = -1, confidence = 0;
                bool error = false, rejected = false;
                engine.SpeechDetected += delegate { Console.WriteLine("speech"); };
                engine.SpeechRecognitionRejected += delegate { rejected = true; };
                engine.SpeechRecognized += (sender, ev) => {
                    count++;
                    match = Array.FindIndex(words, s => String.Equals(s, ev.Result.Text,
                        StringComparison.OrdinalIgnoreCase));
                    confidence = (int)Math.Floor(ev.Result.Confidence * 100);
                };
                engine.RecognizeCompleted += (sender, ev) => {
                    error = ev.Error != null || ev.Cancelled;
                    done.Set();
                };
                engine.RecognizeAsync(RecognizeMode.Multiple);
                Console.WriteLine("ready");
                if (!done.WaitOne(12000) || error) Console.WriteLine("failed");
                else if (rejected || count != 1 || match < 0) Console.WriteLine("abstain");
                else Console.WriteLine("match {0} {1}", match, confidence);
            }
            return 0;
        }
        catch (Exception)
        {
            Console.WriteLine("failed");
            return 0;
        }
    }
}
