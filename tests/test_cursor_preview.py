from base64 import b64decode
from math import ceil
from struct import unpack
from unittest import TestCase
from unittest.mock import Mock

from skyfall.cursor_frames import FRAMES
from skyfall.cursor_preview import Preview, glide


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
        self.assertAlmostEqual(glide(.5), 7/12)
        self.assertAlmostEqual(glide(.3), .25)
        steps = [b-a for a, b in zip(positions, positions[1:])]
        self.assertLess(max(steps), .0167)
        for i in range(31, 51):
            self.assertAlmostEqual(steps[i], 1/60)
        self.assertLess(1-glide(.99), .001)

    def test_preview_matches_native_press_and_keeps_the_tip_fixed(self):
        preview = object.__new__(Preview)
        preview.canvas = Mock()
        preview.images = tuple(range(10))
        preview.inset = 14
        for pulse in (0, .16, .32, .66, 1):
            preview.draw(80, 55, False, pulse)
        calls = preview.canvas.create_image.call_args_list
        self.assertEqual([call.kwargs["image"] for call in calls], [0, 5, 9, 5, 0])
        self.assertEqual({call.args for call in calls}, {(66, 41)})
