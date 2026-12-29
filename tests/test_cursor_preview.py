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
            self.assertEqual(len(frames), 15)
            self.assertEqual(len(set(frames)), 15)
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
        preview.images = tuple(range(15))
        preview.inset = 14
        for pulse in (0, .16, .32, .66, 1):
            preview.draw(80, 55, False, pulse)
        calls = preview.canvas.create_image.call_args_list
        self.assertEqual([call.kwargs["image"] for call in calls], [0, 10, 14, 10, 0])
        self.assertEqual({call.args for call in calls}, {(66, 41)})

    def test_practice_fades_the_backlight_before_contact(self):
        preview = object.__new__(Preview)
        preview.canvas = Mock()
        preview.canvas.winfo_width.return_value = 320
        preview.canvas.winfo_height.return_value = 120
        preview.scale, preview.inset = 1, 14
        preview.images = tuple(range(15))
        preview.play = lambda _, paint: [paint(i/100) for i in range(75)]
        preview.practice("standard")
        levels = [call.kwargs["image"] for call in preview.canvas.create_image.call_args_list]
        self.assertEqual(set(levels), set(range(7)))
        self.assertEqual((levels[0], levels[-1]), (0, 0))
        self.assertTrue(all(abs(a-b) <= 1 for a, b in zip(levels, levels[1:])))
