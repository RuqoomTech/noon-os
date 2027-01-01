"""Tests of crml.py. The .txt that it makes has the form of Symbian's own, such as 101F876F.txt."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import crml  # noqa: E402

REPOSITORY = b"""<?xml version="1.0" encoding="UTF-8"?>
<repository xmlns="http://www.s60.com/xml/cenrep/1" uidValue="0x1" owner="0x2" backup="true">
  <access type="R" capabilities="AlwaysPass"/>
  <access type="W" sid="0x10" capabilities="WriteDeviceData, ReadDeviceData"/>
  <key ref="Ui/Level" int="0x1" type="int" backup="true"/>
  <key ref="Ui/Name" int="16" type="string" readOnly="true"/>
  <key ref="Ui/Nobody" int="0x3" type="int"/>
  <key int="0x4" type="int"><bit ref="Ui/On">0</bit><bit ref="Ui/Off">1</bit><bit ref="Ui/On">3</bit></key>
  <keyRange firstInt="0x100" lastInt="0x1FF" backup="true"><access type="R" capabilities="ReadUserData"/></keyRange>
</repository>"""
VALUES = b"""<configuration xmlns="http://www.s60.com/xml/confml/2"><data>
  <Ui><Level>true</Level><Name>Z:\\\\Data "b"</Name><On>true</On><Off>false</Off></Ui></data></configuration>"""
WRITE = "sid_wr=0x10 cap_wr=WriteDeviceData,ReadDeviceData"


class Crml(unittest.TestCase):
    def test_the_whole_file(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "keys.crml").write_bytes(REPOSITORY)
            (folder / "keys.confml").write_bytes(VALUES)
            data = crml.read(folder / "keys.crml")
        self.assertEqual(data[:2], b"\xff\xfe")
        self.assertEqual(data[2:].decode("utf-16-le").split("\r\n"), [
            "cenrep", "version 1", "[owner]", "0x2",
            "[defaultmeta]", " 16777216", " 0x100 0x1ff 16777216",
            "[platsec]", f" cap_rd=alwayspass {WRITE}", f" 0x100 0x1ff cap_rd=ReadUserData {WRITE}",
            "[Main]",
            f"0x1 int 1 16777216 cap_rd=alwayspass {WRITE}",
            '0x10 string "Z:\\\\Data \\"b\\"" 0 cap_rd=alwayspass cap_wr=alwaysfail',
            f"0x4 int 9 0 cap_rd=alwayspass {WRITE}",
            ""])  # and not key 3, which has no value

    def test_nobody_may_touch_what_has_no_rules(self) -> None:
        text = crml.convert(b'<repository><key ref="A/B" int="1"/></repository>', {"A/B": "0x10"})
        self.assertIn("0x1 int 16 0 cap_rd=alwaysfail cap_wr=alwaysfail", text)


if __name__ == "__main__":
    unittest.main()
