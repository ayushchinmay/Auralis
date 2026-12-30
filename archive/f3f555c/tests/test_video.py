import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from skyfall.ollama import ProbeError
from skyfall.video import TASK, decode, snapshot, unpack
from skyfall.video_reader import dimensions, dominates, scan


class VideoTests(unittest.TestCase):
    def test_prompt(self):
        for text in ("In QuickTime, go to the frame where the screen turns red.",
                     "Show the first frame where the video turns green!", "Find frame where screen turns blue"):
            self.assertTrue(TASK.fullmatch(text))
            self.assertFalse(TASK.fullmatch(text+" and upload it"))
        self.assertFalse(TASK.fullmatch("Find the frame where the screen turns yellow."))

    def test_colors(self):
        for i, color in enumerate(("blue", "green", "red")):
            pixel = bytearray(4)
            pixel[i] = 155
            self.assertTrue(dominates(pixel*308+bytes(76*4), 24, 16, color))
            self.assertFalse(dominates(pixel*307+bytes(77*4), 24, 16, color))
            self.assertFalse(dominates(bytes([160]*4)*384, 24, 16, color))
            pixel[(i+1)%3] = 96
            self.assertFalse(dominates(pixel*384, 24, 16, color))

    def test_scan(self):
        red = b"\0\0\xff\0"*1024
        data = red[128:]+bytes([255]*128)
        frames = [(67, bytes(4096), 32, 32, True), (100.3, data, 32, 32, True)]
        result = scan(frames, "red")
        self.assertEqual(result, scan(frames, "1"))
        self.assertEqual(result[:4], (1, 33, 32, 32))
        self.assertEqual(result[4][:3], b"\xff"*3)
        self.assertEqual(result[4][-3:], b"\xff\0\0")
        self.assertIsNone(scan(frames, "blue"))
        self.assertIsNone(scan(frames, "2"))
        self.assertIsNone(scan([frames[0], (60068, data, 32, 32, False)], "red"))
        with self.assertRaises(ValueError):
            scan(frames[::-1], "blue")

    def test_protocol(self):
        frame = unpack(b"360 12000 1 1\nabc")
        self.assertEqual(frame.timecode, "00:12.000")
        self.assertEqual(frame.ppm, b"P6\n1 1\n255\nabc")
        for header in (b"360 12000 2 1", b"1800 17 1 1", b"0 60001 1 1", b"0 0 0 1",
                       b"0 0 481 1", b"0 0 1 271", b"0 -1 1 1", b"invalid"):
            with self.assertRaises(ProbeError):
                unpack(header+b"\nabc")
        with self.assertRaises(ValueError):
            dimensions(1920, 1081)

    @patch("skyfall.video.subprocess.Popen")
    def test_no_dispatch(self, launch):
        stop = Event()
        for query in (-1, 1800, True, "12", "auto", "red"):
            with self.assertRaises(ProbeError):
                decode(b"invalid", query, stop)
        stop.set()
        with self.assertRaisesRegex(ProbeError, "video_cancelled"):
            decode(b"", "red", stop)
        launch.assert_not_called()

    def test_source(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)/"private"
            root.mkdir(mode=0o700)
            clip = root/"clip.mp4"
            raw = b"1234ftypavc1"+bytes.fromhex("0000001c6472656600000000000000010000000c75726c2000000001")
            clip.write_bytes(raw)
            self.assertEqual(snapshot(clip), raw)
            clip.write_bytes(raw+b"dref")
            with self.assertRaisesRegex(ProbeError, "video_format"):
                snapshot(clip)
            clip.write_bytes(raw)
            if os.name == "nt":
                Path(str(clip)+":Zone.Identifier").write_bytes(b"[ZoneTransfer]\r\nZoneId=3")
                with self.assertRaisesRegex(ProbeError, "chart_source"):
                    snapshot(clip)
            else:
                link = root/"link.mp4"
                link.symlink_to(clip)
                with self.assertRaises((OSError, ProbeError)):
                    snapshot(link)
