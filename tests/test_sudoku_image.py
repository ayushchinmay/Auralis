import struct
import unittest
import zlib

from skyfall.sudoku_image import PNG, unpack


def chunk(kind, body=b""):
    return struct.pack(">I", len(body))+kind+body+struct.pack(">I", zlib.crc32(kind+body))


def picture(rows, *, extra=b"", side=225, tail=b""):
    header = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    return PNG+chunk(b"IHDR", header)+extra+chunk(b"IDAT", zlib.compress(rows)+tail)+chunk(b"IEND")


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
