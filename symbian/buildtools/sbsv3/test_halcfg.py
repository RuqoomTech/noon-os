"""Tests for halcfg.py. Run: py -3 -m unittest discover -s symbian/buildtools/sbsv3"""

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import halcfg  # noqa: E402

HAL = HERE.parents[1] / "kernelhwsrv/halservices/hal"
BOARDS = (HERE.parents[1] / "qemu/baseport/virt/hal",
          HERE.parents[1] / "kernelhwsrv/bsptemplate/asspandvariant/template_variant/hal")
HEADER = """class HALData
    {
public:
    enum TAttribute
        {
        EModel,      /* a comment, with
                        two lines */
        ESpeed,
        EKeys = 2,   // the same number
        ENumHalAttributes
        };
    enum TAttributeProperty { EValid=0x1, ESettable=0x2, };
    enum TModel { EModel_One, EModel_Ten=0xA, EModel_Eleven, };
    bitmask TKeys { EKeys_Full=0x1, EKeys_Pad=0x2, EKeys_Padded=0x4 };
    };
"""


class HalCfgTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enums = halcfg.read_enums(HEADER)

    def value(self, line: str) -> str:
        (setting,) = halcfg.read_settings(line, self.enums, False).values()
        return setting.value

    def test_enums(self) -> None:
        self.assertEqual(self.enums["TModel"], {"EModel_One": 0, "EModel_Ten": 10, "EModel_Eleven": 11})
        self.assertEqual(halcfg.attributes(self.enums), ["EModel", "ESpeed", "EKeys"])

    def test_values(self) -> None:
        for line, value in (("EModel=ten", "10"), ("EModel=3", "3"), ("ESpeed=-0x10", "-16"), ("ESpeed=0xffffffff", "-1"),
                            ("EKeys=full+padded // x", "5"), ("EKeys = pad+padded" , None), ("EKeys=none", "0")):
            if value is None:
                self.assertRaisesRegex(halcfg.SettingsError, "ambiguous", self.value, line)
            else:
                self.assertEqual(self.value(line), value, line)

    def test_errors(self) -> None:
        for text, message in (("EOther=1", "line 1: unknown attribute"), ("\n\nEModel", "line 3: cannot read"),
                              ("EModel=1\nEModel=2", "line 2: EModel is named twice"), ("ESpeed=fast", "not a number"),
                              ("ESpeed=0x100000000", "not a number"), ("ESpeed : set = 1", "belong in config.hcf"),
                              ("EModel=twelve", "unknown")):
            with self.assertRaisesRegex(halcfg.SettingsError, message):
                halcfg.read_settings(text, self.enums, False)
        with self.assertRaisesRegex(halcfg.SettingsError, "not a function"):
            halcfg.read_settings("EModel=1", self.enums, True)

    def test_config(self) -> None:
        config = halcfg.read_settings("EModel=0\nEKeys : set = Hal::Keys", self.enums, True)
        text = halcfg.config_cpp(halcfg.attributes(self.enums), config, "x")
        self.assertIn("GLREF_C TInt Hal::Keys(TInt, TInt, TBool, TAny*);", text)
        self.assertIn("\tHAL::EValid,\t\t// EModel\n\t0,\t\t// ESpeed\n\tHAL::EValid|HAL::ESettable,\t\t// EKeys\n", text)
        self.assertIn("\tNULL,\t\t// EModel\n\tNULL,\t\t// ESpeed\n\tHal::Keys,\t\t// EKeys\n", text)
        self.assertEqual(halcfg.missing_values(config, {}), ["EModel"])

    def test_the_boards(self) -> None:
        """Every function that a board names is in userhal.cpp, and every fixed value is given."""
        enums = halcfg.read_enums((HAL / "inc/hal_data.h").read_text(encoding="latin-1"))
        defined = set(re.findall(r"^TInt (\w+)\(", (HAL / "src/userhal.cpp").read_text(encoding="latin-1"), re.M))
        for board in BOARDS:
            config = halcfg.read_settings((board / "config.hcf").read_text(encoding="latin-1"), enums, True)
            values = halcfg.read_settings((board / "values.hda").read_text(encoding="latin-1"), enums, False)
            self.assertEqual({s.value for s in config.values()} - {"0"} - defined, set())
            self.assertGreater(len(config), 90)
            self.assertEqual(halcfg.missing_values(config, values), [])


if __name__ == "__main__":
    unittest.main()
