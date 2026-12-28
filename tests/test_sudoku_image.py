import struct
from threading import Event
import unittest
from unittest.mock import patch
import zlib

from skyfall import sudoku
from skyfall.sudoku_image import PNG, resolve, unpack


def chunk(kind, body=b""):
    return struct.pack(">I", len(body))+kind+body+struct.pack(">I", zlib.crc32(kind+body))


def picture(rows, *, extra=b"", side=225, tail=b""):
    header = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    return PNG+chunk(b"IHDR", header)+extra+chunk(b"IDAT", zlib.compress(rows)+tail)+chunk(b"IEND")


class ClueReview(unittest.TestCase):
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

    def test_corrupt_or_unsupported(self):
        rows = bytes(226*225)
        png = picture(rows)
        for invalid in [png[:-1], png+b"tail", png[:-1]+b"x", picture(rows[1:]), picture(rows+b"x"),
                        picture(rows, side=1801), picture(rows, extra=chunk(b"acTL")),
                        picture(rows, tail=zlib.compress(rows)), picture(b"\x05"+rows[1:]),
                        picture(rows, extra=chunk(b"ABCD"))]:
            with self.assertRaises(ValueError):
                unpack(invalid)
