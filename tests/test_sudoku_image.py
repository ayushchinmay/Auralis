import struct
from threading import Event
import unittest
from unittest.mock import patch
import zlib

from skyfall import sudoku, sudoku_image
from skyfall.sudoku_image import PNG, located, resolve, unpack


def chunk(kind, body=b""):
    return struct.pack(">I", len(body))+kind+body+struct.pack(">I", zlib.crc32(kind+body))


def picture(rows, *, extra=b"", side=225, tail=b""):
    header = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    return PNG+chunk(b"IHDR", header)+extra+chunk(b"IDAT", zlib.compress(rows)+tail)+chunk(b"IEND")


class ClueReview(unittest.TestCase):
    def test_image_requests_keep_the_source_explicit(self):
        from skyfall.voice import vocabulary
        phrases = vocabulary(False, ask=True, browser="named")
        for text, action in sudoku_image.SOURCES.items():
            self.assertEqual(phrases[text.lower()], text)
            self.assertEqual(sudoku_image.request("Please " + text + "."), action)
        for text in ("Solve Sudoku", "Solve Sudoku here", "Solve Sudoku from Downloads",
                     "Paste and solve Sudoku then open Edge", "Solve Sudoku from my screenshot folder",
                     "Solve Sudoku from the clipboard in Chrome"):
            self.assertIsNone(sudoku_image.request(text))

    puzzle = sudoku.PRACTICE.translate(str.maketrans("123456789", "567891234"))

    def scan(self, readings, stop=None):
        reply = " ".join(readings.get(i, digit) for i, digit in enumerate(self.puzzle))
        return resolve(b"image", (reply + "\r\n").encode("ascii"), stop or Event())

    def test_resolve_joint_readings_even_when_removing_them_is_ambiguous(self):
        positions = (20, 27, 39, 76)
        partial = "".join("0" if i in positions else d for i, d in enumerate(self.puzzle))
        self.assertEqual(sudoku.solve(partial)[0], "ambiguous")
        board = self.scan(dict.fromkeys(positions, "83"))
        self.assertEqual(board.grid, self.puzzle)
        self.assertEqual(board.inferred, positions)
        self.assertEqual(board.png, b"image")

    def test_never_infer_from_weak_or_ambiguous_evidence(self):
        self.assertEqual(self.scan({20: "?"}).grid[20], "?")
        for readings in (dict.fromkeys((20, 27, 39, 61, 76), "83"), {20: "45"}):
            board = self.scan(readings)
            self.assertFalse(board.inferred)
            self.assertTrue(all(board.grid[i] == "?" for i in readings))
        with patch("skyfall.sudoku._search", return_value=([self.puzzle], True)):
            self.assertEqual(self.scan({20: "83"}).grid[20], "?")

    def test_screenshot_crop_requires_verified_bounds_and_clues(self):
        raster = struct.pack("<HHB", 1920, 1080, 4)
        clues = " ".join(self.puzzle).encode()
        def read(header, suffix=clues, stop=None):
            return located(b"png", raster, header + b"\r\n" + suffix, stop or Event())
        header = b"339 186 825 672"
        board = read(header)
        self.assertEqual(board.grid, self.puzzle)
        self.assertEqual(board.bounds, (339, 186, 825, 672))
        for bad in (b"0 0 0 0", b"0 0 201 899", b"1440 186 1926 672", b"339 600 825 1086",
                    b"-1 186 485 672", b"825 186 339 672", b"339 186 825", header+b" 1"):
            self.assertIsNone(read(bad), bad)
        self.assertIsNone(read(header, clues+b" 1"))
        stop = Event()
        stop.set()
        self.assertIsNone(read(header, stop=stop))

    def test_paste_keeps_only_bounded_grayscale_grid(self):
        clues = " ".join(self.puzzle).encode()
        rows = (b"\0" + b"\x81"*225)*225
        reply = struct.pack("<HH", 225, 225) + clues + b"\n" + rows
        board = sudoku_image.pasted_board(reply, Event())
        self.assertEqual(board.grid, self.puzzle)
        self.assertEqual(unpack(board.png)[1], struct.pack("<HHB", 225, 225, 1) + rows)
        for bad in (b"unreadable", reply[:-1], reply + b"extra", reply.replace(rows, b"\1" + rows[1:]),
                    struct.pack("<HH", 224, 225) + reply[4:], reply.replace(clues, b"invalid")):
            self.assertIsNone(sudoku_image.pasted_board(bad, Event()))
        stop = Event()
        stop.set()
        self.assertIsNone(sudoku_image.pasted_board(reply, stop))

    def test_invalid_or_cancelled_paste_never_launches_reader(self):
        with patch.object(sudoku_image, "compiled_helper") as helper:
            for version in (None, True, 0, -1, 2**32, "123"):
                self.assertIsNone(sudoku_image.read_paste(None, version, Event(), "WinSta0"))
            for name in ("", None, 0, "name\n", "a"*128, "a/b", "a b"):
                self.assertIsNone(sudoku_image.read_paste(None, 123, Event(), name))
            stop = Event()
            stop.set()
            self.assertIsNone(sudoku_image.read_paste(None, 123, stop, "WinSta0"))
            helper.assert_not_called()

    def test_cancelled_or_invalid_recognition(self):
        for token in ("00", "0?", "10", "22", "234", "x", "", "8 3"):
            self.assertIsNone(self.scan({20: token}))
        stop = Event()
        stop.set()
        self.assertIsNone(self.scan({20: "83"}, stop))
        with patch("skyfall.sudoku._search", side_effect=InterruptedError):
            self.assertIsNone(self.scan({20: "83"}))


class ImageInput(unittest.TestCase):
    def test_metadata_stripped(self):
        rows = bytes(226*225)
        png, raster = unpack(picture(rows, extra=chunk(b"tEXt", b"private")))
        self.assertEqual(png, picture(rows))
        self.assertEqual(raster, struct.pack("<HHB", 225, 225, 1)+rows)

    def test_screenshot_budget_before_inflation(self):
        valid = ((1920, 1080), (1440, 2560), (3840, 2160), (2160, 3840))
        for w, h in valid + ((3841, 600), (3840, 2161), (1920, 224)):
            rows = bytes((w+1)*h)
            header = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
            png = PNG+chunk(b"IHDR", header)+chunk(b"IDAT", zlib.compress(rows))+chunk(b"IEND")
            if (w, h) in valid:
                self.assertEqual(unpack(png)[1], struct.pack("<HHB", w, h, 1)+rows)
            else:
                with self.assertRaises(ValueError):
                    unpack(png)

    def test_corrupt_or_unsupported(self):
        rows = bytes(226*225)
        png = picture(rows)
        for invalid in [png[:-1], png+b"tail", png[:-1]+b"x", picture(rows[1:]), picture(rows+b"x"),
                        picture(rows, side=2561), picture(rows, extra=chunk(b"acTL")),
                        picture(rows, tail=zlib.compress(rows)), picture(b"\x05"+rows[1:]),
                        picture(rows, extra=chunk(b"ABCD"))]:
            with self.assertRaises(ValueError):
                unpack(invalid)
