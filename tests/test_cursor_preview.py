from base64 import b64decode
from math import ceil
from struct import unpack
from unittest import TestCase
from unittest.mock import Mock, patch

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
        preview.canvas.create_image.assert_called_once_with(66, 41, anchor="nw", image=0, tags="assistant")
        self.assertEqual([call.kwargs["image"] for call in preview.canvas.itemconfigure.call_args_list], [10, 14, 10, 0])
        self.assertEqual({call.args[1:] for call in preview.canvas.coords.call_args_list}, {(66, 41)})

    def test_toolbar_two_hops_return_and_late_frame(self):
        sample = object.__new__(Preview)
        sample.canvas = Mock()
        sample.scale = 1
        sample.canvas.winfo_width.return_value = 480
        sample.canvas.winfo_height.return_value = 154
        sample.draw = Mock()
        sample.play = Mock()
        sample.toolbar("standard", "Segoe UI")
        duration, paint = sample.play.call_args.args
        for ms in (0, 285, 425, 1000, 1300):
            paint(ms / (duration*1000))
        paint(1)
        start, flight, middle, right, back, end = [call.args for call in sample.draw.call_args_list]
        self.assertEqual(start[:3], end[:3])
        self.assertLess(start[0], flight[0])
        self.assertLess(flight[0], middle[0])
        self.assertLess(flight[1], start[1])
        self.assertGreater(flight[2], 0)
        self.assertLess(middle[0], right[0])
        self.assertEqual(right[0], back[0])
        self.assertLess(0, middle[3])
        self.assertLess(middle[3], 1)
        sample.toolbar("instant", "Segoe UI")
        self.assertEqual(sample.play.call_args.args[0], 0)

    def test_late_frame_preserves_cadence_and_stop_cancels_repaint(self):
        preview = object.__new__(Preview)
        preview.canvas, preview.timer = Mock(), None
        with patch("skyfall.cursor_preview.monotonic", side_effect=[0, .031, .032]):
            preview.play(1, Mock())
        # The next 60 Hz deadline is 50 ms. Painting finished at 32 ms.
        self.assertEqual(preview.canvas.after.call_args.args[0], 18)
        preview.stop()
        preview.canvas.after_cancel.assert_called_once_with(preview.canvas.after.return_value)

    def test_flight_budget_includes_paint_time_and_skips_missed_ticks(self):
        preview = object.__new__(Preview)
        preview.canvas, preview.timer = Mock(), None
        preview.inset, preview.images = 14, tuple(range(15))
        for rendered, shine, expected in ((.005, 1, 4), (.019, 1, 6), (.009, 0, 8)):
            with patch("skyfall.cursor_preview.monotonic", side_effect=[0, 0, rendered]):
                preview.play(1, lambda _: preview.draw(40, 40, shine))
            self.assertEqual(preview.canvas.after.call_args.args[0], expected)
            preview.stop()

    def test_short_stall_does_not_drop_next_flight_frame(self):
        preview = object.__new__(Preview)
        preview.canvas, preview.timer = Mock(), None
        preview.inset, preview.images = 14, tuple(range(15))
        with patch("skyfall.cursor_preview.monotonic", side_effect=[0, .0134, .014]):
            preview.play(1, lambda _: preview.draw(40, 40, 1))
        self.assertEqual(preview.canvas.after.call_args.args[0], 3)

    def test_practice_fades_the_travel_sparkle_before_contact(self):
        preview = object.__new__(Preview)
        preview.canvas = Mock()
        preview.canvas.winfo_width.return_value = 320
        preview.canvas.winfo_height.return_value = 120
        preview.scale, preview.inset = 1, 14
        preview.images = tuple(range(15))
        preview.play = lambda _, paint: [paint(i/100) for i in range(75)]
        preview.practice("standard")
        self.assertEqual(preview.canvas.create_image.call_count, 1)
        levels = [preview.canvas.create_image.call_args.kwargs["image"]]
        levels.extend(call.kwargs["image"] for call in preview.canvas.itemconfigure.call_args_list)
        self.assertEqual(set(levels), set(range(7)))
        self.assertEqual((levels[0], levels[-1]), (0, 0))
        self.assertTrue(all(abs(a-b) <= 1 for a, b in zip(levels, levels[1:])))
