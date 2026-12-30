// Lab-only synthetic command source. Audio stays in a memory stream and a private pipe.
using System;
using System.IO;
using System.Linq;
using System.Speech.AudioFormat;
using System.Speech.Synthesis;
using System.Text.RegularExpressions;

static class SpeechSample
{
    static int Main(string[] args)
    {
        if (args.Length != 2 || !Regex.IsMatch(args[0], @"\A[a-z ]{2,80}\z") ||
            (args[1] != "Zira" && args[1] != "David")) return 2;
        try
        {
            using (var voice = new SpeechSynthesizer())
            using (var output = new MemoryStream())
            {
                var speaker = voice.GetInstalledVoices().FirstOrDefault(v => v.Enabled &&
                    v.VoiceInfo.Name == "Microsoft " + args[1] + " Desktop");
                if (speaker == null) return 3;
                voice.SelectVoice(speaker.VoiceInfo.Name);
                var format = new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono);
                voice.SetOutputToAudioStream(output, format);
                voice.Speak(args[0]);
                voice.SetOutputToNull();
                output.WriteTo(Console.OpenStandardOutput());
            }
            return 0;
        }
        catch (Exception) { return 1; }
    }
}
