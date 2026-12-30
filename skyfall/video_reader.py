"""Private child process. Decode only in-memory, user-selected MP4 video. No audio."""
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import UUID

MAX_FRAMES = 1800
MAX_MS = 60000


def check(ok):
    if not ok:
        raise ValueError("unsupported video")


def dimensions(w, h):
    check(32 <= w <= 1920 and 32 <= h <= 1920 and w*h <= 1920*1080)
    factor = max(w/480, h/270, 1)
    return int(w/factor), int(h/factor)


def windows(raw):
    """Synchronous Media Foundation Source Reader. SDK slots from mfobjects.h and mfreadwrite.h."""
    ptr, out, u32, u64 = c.c_void_p, c.byref, c.c_uint32, c.c_uint64
    guid = lambda value: UUID(value).bytes_le

    def method(obj, index, *args):
        check(obj.value)
        addr = c.cast(obj, c.POINTER(c.POINTER(ptr)))[0][index]
        fn = c.WINFUNCTYPE(c.c_int32, ptr, *[u32 if isinstance(arg, int) else ptr for arg in args])(addr)
        result = fn(obj, *args)
        if result < 0 and index != 2:
            raise OSError(result)

    platform = c.OleDLL("mfplat")
    c.OleDLL("ole32").CoInitializeEx(None, 0)
    platform.MFStartup(0x20070, 1)
    stream = c.WinDLL("shlwapi").SHCreateMemStream
    stream.restype = ptr
    stream.argtypes = [ptr, u32]
    memory = ptr(stream(raw, len(raw)))
    check(memory.value)
    data, options, reader, fmt, actual = (ptr() for _ in range(5))
    platform.MFCreateMFByteStreamOnStream(memory, out(data))
    platform.MFCreateAttributes(out(options), 2)
    method(options, 21, guid("aa456cfd-3943-4a1e-a77d-1838c0ea2e35"), 1)  # disable DXVA
    method(options, 21, guid("fb394f3d-ccf1-42ee-bbb3-f9b845d5681d"), 1)  # software color conversion
    c.OleDLL("mfreadwrite").MFCreateSourceReaderFromByteStream(data, options, out(reader))
    video = 0xfffffffc
    method(reader, 4, 0xfffffffe, 0)  # deselect every stream
    method(reader, 4, video, 1)
    native, codec = ptr(), c.create_string_buffer(16)
    method(reader, 5, video, 0, out(native))
    method(native, 10, guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5"), codec)
    method(native, 2)
    check(codec.raw == guid("34363248-0000-0010-8000-00aa00389b71"))
    platform.MFCreateMediaType(out(fmt))
    method(fmt, 24, guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f"), guid("73646976-0000-0010-8000-00aa00389b71"))
    method(fmt, 24, guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5"), guid("00000016-0000-0010-8000-00aa00389b71"))
    method(reader, 7, video, None, fmt)
    method(reader, 6, video, out(actual))
    size = u64()
    method(actual, 8, guid("1652c33d-d6b2-4012-b834-72030849a37d"), out(size))
    w, h = size.value >> 32, size.value & 0xffffffff
    dimensions(w, h)
    stride = c.c_int32()
    try:
        method(actual, 7, guid("644b4e48-1e02-4516-b0eb-c01ca9d49ac6"), out(stride))
    except OSError:
        stride.value = -4*w
    surface_w, surface_h = w, h
    try:
        for attempt in range(MAX_FRAMES+16):
            sample, flags, stamp = ptr(), u32(), c.c_int64()
            method(reader, 9, video, 0, None, out(flags), out(stamp), out(sample))
            check(not flags.value & 0x15)
            if flags.value & 0x20:
                # The H.264 decoder can align its first surface to whole macroblocks.
                # Keep the original visible area, refuse later format changes.
                check(attempt == 0)
                method(actual, 2)
                actual = ptr()
                method(reader, 6, video, out(actual))
                subtype = c.create_string_buffer(16)
                method(actual, 10, guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5"), subtype)
                check(subtype.raw == guid("00000016-0000-0010-8000-00aa00389b71"))
                method(actual, 8, guid("1652c33d-d6b2-4012-b834-72030849a37d"), out(size))
                surface_w, surface_h = size.value >> 32, size.value & 0xffffffff
                check(w <= surface_w < w+32 and h <= surface_h < h+32)
                method(actual, 7, guid("644b4e48-1e02-4516-b0eb-c01ca9d49ac6"), out(stride))
            check(abs(stride.value) == 4*surface_w)
            if flags.value & 2:
                return
            if not sample.value:
                continue
            buf, address, length = ptr(), ptr(), u32()
            try:
                method(sample, 41, out(buf))
                method(buf, 3, out(address), None, out(length))
                try:
                    check(address.value and length.value == 4*surface_w*surface_h)
                    offset = (surface_h-h)*surface_w*4 if stride.value < 0 else 0
                    pixels = c.string_at(address.value+offset, surface_w*h*4)
                    if surface_w != w:
                        pixels = b"".join(pixels[y:y+w*4] for y in range(0, len(pixels), surface_w*4))
                    yield stamp.value/10000, pixels, w, h, stride.value < 0
                finally:
                    method(buf, 4)
            finally:
                if buf.value:
                    method(buf, 2)
                method(sample, 2)
    finally:
        for obj in (actual, fmt, reader, options, data, memory):
            method(obj, 2)
        platform.MFShutdown()
        c.OleDLL("ole32").CoUninitialize()


def linux(raw):
    """Seekable memory-only input. Disable external movie references and hardware acceleration."""
    with os.fdopen(os.memfd_create("ocu-frame"), "wb") as file:
        file.write(raw)
        file.flush()
        fd = file.fileno()
        path = f"/proc/self/fd/{fd}"
        args = ["-v", "error", "-threads", "1", "-max_alloc", "67108864", "-protocol_whitelist", "file", "-f", "mov",
                "-enable_drefs", "0", "-use_absolute_path", "0"]
        opts = dict(pass_fds=(fd,), env={"LANG": "C"}, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        probe = subprocess.run(["/usr/bin/ffprobe", *args, "-select_streams", "v:0", "-read_intervals",
                                "%+#1801", "-show_entries",
                                "stream=codec_name,width,height:frame=best_effort_timestamp_time", "-of", "json", path],
                               check=True, **opts)
        meta = json.loads(probe.stdout)
        stream, = meta["streams"]
        check(stream["codec_name"] == "h264")
        w, h = dimensions(stream["width"], stream["height"])
        command = ["/usr/bin/ffmpeg", "-nostdin", *args, "-hwaccel", "none", "-i", path,
                   "-map", "0:v:0", "-an", "-sn", "-dn", "-filter_threads", "1",
                   "-vf", f"scale={w}:{h}", "-threads", "1", "-fps_mode", "passthrough",
                   "-pix_fmt", "bgra", "-f", "rawvideo", "pipe:1"]
        with subprocess.Popen(command, **opts) as decoder:
            try:
                for frame in meta["frames"][:MAX_FRAMES]:
                    data = decoder.stdout.read(w*h*4)
                    check(len(data) == w*h*4)
                    yield float(frame["best_effort_timestamp_time"])*1000, data, w, h, False
            finally:
                if decoder.poll() is None:
                    decoder.kill()


def dominates(data, w, h, color):
    # Uniform 24 x 16 cell centers. Avoid reacting to a small icon or logo.
    channel = {"blue": 0, "green": 1, "red": 2}[color]
    matches = 0
    for j in range(16):
        row = ((2*j+1)*h//32)*w
        for i in range(24):
            p = (row+(2*i+1)*w//48)*4
            value = data[p+channel]
            if value >= 96 and value-max(data[p+(channel+1)%3], data[p+(channel+2)%3]) >= 60:
                matches += 1
    return matches*5 >= 384*4


def preview(data, w, h, reverse):
    # Linux has already validated and scaled the input, including panoramic clips.
    width, height = (w, h) if w <= 480 and h <= 270 else dimensions(w, h)
    image = bytearray()
    for j in range(height):
        y = j*h//height
        if reverse:
            y = h-1-y
        row = data[y*w*4:(y+1)*w*4]
        if width != w:
            row = b"".join(row[x:x+4] for x in ((i*w//width)*4 for i in range(width)))
        rgb = bytearray(3*width)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
        image.extend(rgb)
    return width, height, image


def scan(frames, query):
    wanted = int(query) if query.isdecimal() else None
    prior = -1
    for index, (stamp, data, w, h, reverse) in enumerate(frames):
        if index == 0:
            start = stamp
        stamp = round(stamp-start)
        if index >= MAX_FRAMES or stamp > MAX_MS:
            return None
        check(prior <= stamp)
        prior = stamp
        if (index == wanted if wanted is not None else dominates(data, w, h, query)):
            return index, stamp, *preview(data, w, h, reverse)
    return None


def main():
    if os.name == "nt":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from pdf_reader import cap_windows
        cap_windows()
    else:
        import resource
        for key, value in ((resource.RLIMIT_AS, 1024 << 20), (resource.RLIMIT_CPU, 10), (resource.RLIMIT_CORE, 0)):
            resource.setrlimit(key, (value, value))
    raw = sys.stdin.buffer.read((8 << 20)+1)
    check(32 <= len(raw) <= 8 << 20 and raw[4:8] == b"ftyp")
    frames = (windows if os.name == "nt" else linux)(raw)
    try:
        result = scan(frames, sys.argv[1])
    finally:
        frames.close()
    if result:
        *header, pixels = result
        sys.stdout.buffer.write((" ".join(map(str, header))+"\n").encode()+pixels)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)
