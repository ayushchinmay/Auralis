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
                // Match voice.MAX_GRAMMAR_BYTES before allocating the frame.
                if (size < 5 || size > 72 * 1024) return 2;
                byte[] bytes = reader.ReadBytes(size);
                if (bytes.Length != size || bytes.Any(b => b > 127)) return 2;
                var entries = System.Text.Encoding.ASCII.GetString(bytes).Split('|');
                if (entries.Length > 2560) return 2;
                var expanded = new System.Collections.Generic.List<string>(entries.Length);
                var apps = new[] { " in chrome", " in edge", " in key cad", " in key cad schematic" };
                foreach (var encoded in entries)
                {
                    string entry = encoded;
                    if (entry.Length == 0 || entry.Length > 80) return 2;
                    int appIndex = entry[entry.Length-1] - '0';
                    if (appIndex >= 0 && appIndex < apps.Length) {
                        if (entry.Length < 2) return 2;
                        entry = entry.Substring(0, entry.Length-1) + apps[appIndex];
                    }
                    // A paired entry always occupies two consecutive command
                    // indexes. Do not recursively decode or infer missing forms.
                    string suffix = entry.Substring(1);
                    switch (entry[0])
                    {
                        case '$': expanded.Add("where is the " + suffix); goto case '?';
                        case '%': expanded.Add("where are the " + suffix); goto case '@';
                        case '~': expanded.Add("where is the " + suffix); break;
                        case '^': expanded.Add("where are the " + suffix); break;
                        case '?': expanded.Add("where is " + suffix); break;
                        case '[': expanded.Add("open chrome " + suffix); break;
                        case ']': expanded.Add("open edge " + suffix); break;
                        case '!': expanded.Add("open " + suffix); break;
                        case '@': expanded.Add("where are " + suffix); break;
                        case '+':
                            var targets = suffix.Split(',');
                            if (targets.Length > 4 || targets.Any(String.IsNullOrWhiteSpace)) return 2;
                            foreach (string target in targets)
                                expanded.Add("switch to " + target.Replace(":", " then open "));
                            break;
                        case '>': expanded.Add("now open " + suffix); break;
                        case '<': expanded.Add("now show " + suffix); break;
                        case '=':
                            const string condition = "if free ram exceeds eight gigabytes run ";
                            if (!suffix.Contains(",")) {
                                expanded.Add(condition + suffix);
                                break;
                            }
                            const string divider = " otherwise ";
                            int split = suffix.IndexOf(divider, StringComparison.Ordinal);
                            if (split <= 0) return 2;
                            string stem = suffix.Substring(0, split + divider.Length);
                            var choices = suffix.Substring(stem.Length).Split(',');
                            if (choices.Length > 3 || choices.Any(String.IsNullOrWhiteSpace)) return 2;
                            foreach (string choice in choices) expanded.Add(condition + stem + choice);
                            break;
                        case '#': expanded.Add("if free ram exceeds " + suffix); break;
                        default: expanded.Add(entry); break;
                    }
                    if (expanded.Count > 4096) return 2;
                }
                if (expanded.Count < 2) return 2;
                var words = expanded.ToArray();
                if (words.Any(s => String.IsNullOrWhiteSpace(s) || !Regex.IsMatch(s, @"\A[a-z ]{2,80}\z")) ||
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
        // Let SAPI hear a mismatched menu branch instead of forcing the
        // nearest approved phrase. Only exact entries in words can yield
        // an index in Recognize. Invalid combinations always abstain.
        var menu = new Regex(@"^(where (?:is|are)) the (.+) in the (.+) (menu|submenu of (.+))$");
        var scoped = words.Select(word => menu.Match(word)).Where(m => m.Success &&
            phrases.Contains(m.Groups[1].Value + " " + m.Value.Substring(m.Groups[1].Length + 5))).ToArray();
        if (scoped.Length > 0)
        {
            var roots = scoped.Select(m => m.Groups[5].Success ? m.Groups[5].Value : m.Groups[3].Value)
                              .Distinct().ToArray();
            var parents = scoped.Where(m => m.Groups[5].Success).Select(m => m.Groups[3].Value)
                                .Distinct().ToArray();
            if (roots.Length > 32 || parents.Length > 32 || scoped.Length > 256)
                throw new InvalidDataException();
            foreach (var group in scoped.GroupBy(m => m.Groups[1].Value))
            {
                var names = new SrgsOneOf();
                foreach (var name in group.Select(m => m.Groups[2].Value).Distinct())
                    names.Add(new SrgsItem(name));
                var tails = new SrgsOneOf();
                foreach (string root in roots) tails.Add(new SrgsItem(root + " menu"));
                if (parents.Length > 0)
                    tails.Add(new SrgsItem(new SrgsOneOf(parents), new SrgsText("submenu of"),
                                           new SrgsOneOf(roots)));
                choices.Add(new SrgsItem(new SrgsText(group.Key), new SrgsItem(0, 1, "the"),
                                         names, new SrgsText("in the"), tails));
            }
            foreach (var m in scoped)
            {
                phrases.Remove(m.Value);
                phrases.Remove(m.Groups[1].Value + " " + m.Value.Substring(m.Groups[1].Length + 5));
            }
        }
        // Keep the app-specific question grammar grouped by verb and app.
        var question = new Regex(@"^(where (?:is|are)) the (.+) (in .+)$");
        var paired = words.Where(phrases.Contains).Select(word => question.Match(word)).Where(m => m.Success)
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
        // Give sensitive requests a rejection path. Without it a constrained
        // recognizer can force an unrelated command with a similar sound.
        // These phrases have no entry in the command index returned to Ask.
        var apps = words.Select(word => question.Match(word)).Where(m => m.Success)
                        .Select(m => m.Groups[3].Value).Distinct().ToArray();
        if (apps.Length > 0)
            choices.Add(new SrgsItem(new SrgsOneOf("where is", "where are"),
                         new SrgsItem(0, 1, new SrgsOneOf("the", "my")),
                         new SrgsOneOf("password", "passwords", "password field", "passcode",
                                       "login code", "security code", "recovery key", "credit card"),
                         new SrgsItem(0, 1, new SrgsOneOf(apps))));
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
