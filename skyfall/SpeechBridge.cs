// Input is a private mono PCM pipe, never a default audio device. Reply with one
// vocabulary index and a confidence, or abstain. No dictation, speech files or actions.
using System;
using System.IO;
using System.Linq;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Speech.Recognition.SrgsGrammar;
using System.Text.RegularExpressions;
using System.Threading;

static class SpeechBridge
{
    // SAPI asks for a length before reading. Bound the pipe to seven seconds.
    // Short writes from the producer are frames, not the end of the utterance.
    sealed class AudioPipe : Stream
    {
        readonly Stream pipe;
        public AudioPipe(Stream source) { pipe = source; }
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
        if (args.Length != 0) return 2;
        try
        {
            // Read exactly the grammar frame before SAPI sees any audio.
            using (var pipe = Console.OpenStandardInput())
            using (var reader = new BinaryReader(pipe))
            {
                int size = reader.ReadInt32();
                if (size < 5 || size > 65536) return 2;
                byte[] bytes = reader.ReadBytes(size);
                if (bytes.Length != size) return 2;
                var words = System.Text.Encoding.ASCII.GetString(bytes).Split('|');
                if (words.Length < 2 || words.Length > 2048 ||
                    words.Any(s => String.IsNullOrWhiteSpace(s) || !Regex.IsMatch(s, @"\A[a-z ]{2,80}\z")) ||
                    words.Distinct().Count() != words.Length) return 2;
                return Recognize(words, pipe);
            }
        }
        catch (EndOfStreamException) { return 2; }
        catch (Exception)
        {
            Console.WriteLine("failed");
            return 0;
        }
    }

    static SrgsRule Commands(string[] words)
    {
        var choices = new SrgsOneOf();
        var phrases = new System.Collections.Generic.HashSet<string>(words);
        // Factor only pairs already present in the whitelist. Grouping on
        // both the verb and the app prevents cross-app command combinations.
        var question = new Regex(@"^(where (?:is|are)) the (.+) (in .+)$");
        var paired = words.Select(word => question.Match(word)).Where(m => m.Success)
            .Select(m => new { Full = m.Value, Head = m.Groups[1].Value, Name = m.Groups[2].Value,
                               Tail = m.Groups[3].Value })
            .Where(q => phrases.Contains(q.Head + " " + q.Name + " " + q.Tail));
        foreach (var group in paired.GroupBy(q => new { q.Head, q.Tail }))
        {
            var names = new SrgsOneOf();
            foreach (var q in group)
            {
                names.Add(new SrgsItem(q.Name));
                phrases.Remove(q.Full);
                phrases.Remove(q.Head + " " + q.Name + " " + q.Tail);
            }
            choices.Add(new SrgsItem(new SrgsText(group.Key.Head), new SrgsItem(0, 1, "the"),
                                     names, new SrgsText(group.Key.Tail)));
        }
        foreach (string word in words)
            if (phrases.Contains(word)) choices.Add(new SrgsItem(word));
        return new SrgsRule("commands", choices);
    }

    static int Recognize(string[] words, Stream pipe)
    {
        var info = SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(
            r => r.Culture.Name == "en-US" && r.Id == "MS-1033-80-DESK");
        if (info == null) { Console.WriteLine("unavailable"); return 0; }
        using (var engine = new SpeechRecognitionEngine(info))
        using (var input = new AudioPipe(pipe))
        using (var done = new ManualResetEvent(false))
        {
            var rule = Commands(words);
            var grammar = new SrgsDocument(rule) { Culture = info.Culture };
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
}
