from base64 import b64decode
from math import ceil
from struct import unpack
from unittest import TestCase

from skyfall.cursor_frames import FRAMES
from skyfall.cursor_preview import glide


class CursorPreviewTests(TestCase):
    def test_tip_aligned_frames(self):
        self.assertEqual(set(FRAMES), {96, 120, 144, 168, 192})
        for dpi, frames in FRAMES.items():
            self.assertEqual(len(frames), 10)
            self.assertEqual(len(set(frames)), 10)
            size = ceil(14*dpi/96) + ceil(40*dpi/96)
            for frame in frames:
                data = b64decode(frame, validate=True)
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(unpack(">IIBB", data[16:26]), (size, size, 8, 6))

    def test_glide_brakes_at_destination_without_overshoot(self):
        positions = [glide(i/100) for i in range(-1, 102)]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(positions[:2], [0, 0])
        self.assertEqual(positions[-2:], [1, 1])
        self.assertLess(glide(.01), .0001)
        self.assertAlmostEqual(glide(.5), .64746, places=4)
        self.assertLess(glide(.5), .7)
        self.assertLess(1-glide(.99), .001)
