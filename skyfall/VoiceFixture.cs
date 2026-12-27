// Compiled instead of the user32 and winmm imports for the closed-loop lab.
// Synthesize one request into the same unmanaged buffers a device would fill.
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Speech.AudioFormat;
using System.Speech.Synthesis;
using System.Threading;

static partial class VoiceInput
{
    static byte[] source;
    static int position, queued;
    static bool started;

    // 1 = retain focus, 2 = lose focus early, all other handles are refused.
    static bool Focus(uint pid, IntPtr expected)
    {
        return expected.ToInt64() == 1 || (expected.ToInt64() == 2 && Volatile.Read(ref queued) < 14);
    }

    static uint waveInOpen(out IntPtr device, uint input, ref Format format, IntPtr callback,
                           IntPtr instance, uint flags)
    {
        device = new IntPtr(1);
        if (format.type != 1 || format.channels != 1 || format.bits != 16 || format.rate != 16000 ||
            format.bytesPerSecond != 32000 || format.alignment != 2 || Marshal.SizeOf(format) != 18)
            return 1;
        using (var voice = new SpeechSynthesizer())
        using (var stream = new MemoryStream())
        {
            voice.SelectVoice("Microsoft Zira Desktop");
            voice.SetOutputToAudioStream(stream, new SpeechAudioFormatInfo(
                16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono));
            voice.Speak("circle tab three");
            voice.SetOutputToNull();
            source = new byte[Bytes * MaxFrames];
            stream.ToArray().CopyTo(source, 6400);
        }
        return 0;
    }

    static uint waveInAddBuffer(IntPtr device, IntPtr ptr, int size)
    {
        var block = (Header)Marshal.PtrToStructure(ptr, typeof(Header));
        if (block.length != Bytes || size != (IntPtr.Size == 8 ? 48 : 32)) return 1;
        if (started) Thread.Sleep(20);
        if (position + Bytes <= source.Length)
            Marshal.Copy(source, position, block.data, Bytes);
        position += Bytes;
        block.flags = 1;
        block.recorded = Bytes;
        Marshal.StructureToPtr(block, ptr, false);
        Interlocked.Increment(ref queued);
        return 0;
    }

    static uint waveInStart(IntPtr device) { started = true; return 0; }
    static uint waveInReset(IntPtr device) { started = false; return 0; }
    static uint waveInClose(IntPtr device) { return 0; }
    static uint waveInPrepareHeader(IntPtr device, IntPtr block, int size) { return 0; }
    static uint waveInUnprepareHeader(IntPtr device, IntPtr block, int size) { return 0; }
}
