#!/usr/bin/env python3
"""Tests for features.py. Run: py -3 -m unittest discover symbian/buildtools/resources"""

import struct
import unittest

import features

CATALOGUE = b"""<FeatureCatalog>
<FeatureSpecification><FeatureName>__PEN</FeatureName><UniqueRuntimeId>410</UniqueRuntimeId></FeatureSpecification>
<FeatureSpecification><FeatureName>RD_OFF</FeatureName><UniqueRuntimeId>12</UniqueRuntimeId></FeatureSpecification>
<FeatureSpecification><FeatureName>RD_ZERO</FeatureName><UniqueRuntimeId>13</UniqueRuntimeId></FeatureSpecification>
<FeatureSpecification><FeatureName>NO_NUMBER</FeatureName></FeatureSpecification>
<FeatureSpecification><FeatureName>__PEN_OLD</FeatureName><UniqueRuntimeId>410</UniqueRuntimeId></FeatureSpecification>
</FeatureCatalog>"""


class Features(unittest.TestCase):
    def test_a_feature_is_on_when_its_macro_is(self) -> None:
        macros = features.macros_in("#define __PEN\n#define RD_ZERO 0\n#define NO_NUMBER 1\n")
        self.assertEqual(macros, {"__PEN": "", "RD_ZERO": "0", "NO_NUMBER": "1"})
        made = features.convert(CATALOGUE, macros)
        self.assertEqual(made[:16], b"feat" + struct.pack("<HHII", 1, 0, 3, 1))
        self.assertEqual(made[16:], struct.pack("<11I", 12, 0, 0, 13, 0, 0, 410, 1, 0, 0x10279806, 0x10281805))


if __name__ == "__main__":
    unittest.main()
