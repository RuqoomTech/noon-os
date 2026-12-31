"""Tests of snm.py. Run: py -3 -m unittest discover -s symbian/buildtools/resources"""

import unittest

import snm


class SnmTest(unittest.TestCase):
    def test_a_character_set(self) -> None:
        data = snm.convert('CharacterSet 0x1000582d # note\n\tStandardName "UTF-8"\n\tMibEnum 106\n\tMibEnum 2252\n')
        self.assertEqual(data[:12].hex(), "9b5800100000000000000000")
        self.assertEqual(data[16:], b"\x2d\x58\x00\x10\x01\x02\x05UTF-8\x6a\x88\xcc")

    def test_mistakes(self) -> None:
        for text, message in (("MibEnum 3", "line 1: unexpected"), ("CharacterSet 0x1\nName x", "line 2: unexpected")):
            with self.assertRaisesRegex(ValueError, message):
                snm.convert(text)
        with self.assertRaisesRegex(ValueError, "too large"):
            snm.compact(0x8000, 15)


if __name__ == "__main__":
    unittest.main()
