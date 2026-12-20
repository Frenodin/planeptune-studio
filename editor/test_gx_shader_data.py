"""Only synthetic metadata fixtures. No shader code or game resources."""
from io import BytesIO
from types import SimpleNamespace
import struct
import unittest

from gx_effect_data import archive_rows,directory
from gx_shader_data import data_rows


def words(*v):
    return struct.pack(f"<{len(v)}I",*v)


def text(value):
    return words(len(value))+value.encode("ascii")


def effect():
    head=b"SiGfxShaderEffectPackage"+bytes(8)+words(1,0,0,0,2,0,0,2,4,3,5,0,0,1,1,0,0,0)
    passes=words(1,1)+text("Colour")+words(7,1)+b"\1"+words(0)
    params=words(0)+text("MODE")+words(7,2,0,1,0,0,0,0)
    values=text("Off")+words(5,0)+text("")+words(3,1)+words(1,0,0,1,0)
    return head+text("Example")+passes+params+values


def spk():
    dependency=text("../label.gxsh")
    header=words(16+len(dependency),0,0,1)+dependency
    labels=b"Mode\0Example\0On\0Enabled\0"
    counts=words(1,0,0,0,1,1,1,1,0,0,0,0,len(labels),0,0)
    flags=struct.pack("<5Q",0,5,0,1,0)
    return header+counts+labels+bytes(128)+flags+struct.pack("<QQ",13,16)


class GxShaderTests(unittest.TestCase):
    def test_only_effect_directory_is_read(self):
        raw=effect()
        stream=BytesIO(raw+b"unread")
        rows=directory(stream,len(raw)+6)
        self.assertEqual(stream.tell(),len(raw))
        self.assertEqual([r["kind"]for r in rows],["SiGfx","FX_PASS","FX_OPTION","FX_VALUE","FX_VALUE"])
        self.assertEqual(rows[1]["text"],"Colour")
        self.assertIn("Off",rows[3]["text"])
        self.assertIn("#1",rows[4]["text"])

    def test_malformed_effect(self):
        raw=effect()
        for bad in (raw[:-1],raw[:-4]+words(5),raw[:104]+words(512)+raw[108:]):
            with self.assertRaises(ValueError):directory(BytesIO(bad),len(bad)+1)

    def test_catalogue_only_entries_never_request_content(self):
        for kind,fmt in (("key",0x121783d5),("olf",0x42ee97bd)):
            source=SimpleNamespace(game=21,table=lambda i:("arc",[(20,10,kind,3,fmt)]),
                                   name=lambda i,j:"item."+kind)
            row,=archive_rows(source,51,0,kind)
            self.assertEqual((row["kind"],row["offset"]),("GDAT",20))
            self.assertIn("10 B",row["fields"])

    def test_spk_dependencies_are_plain_text(self):
        rows=data_rows(spk(),"spk")
        self.assertEqual(rows[0]["text"],"../label.gxsh")
        self.assertNotIn("link",rows[0])
        self.assertEqual(rows[-1]["text"],"On")
        self.assertIn("Enabled",rows[-1]["fields"])
        self.assertEqual(rows[-2]["text"],"Mode")

    def test_bad_name_reference_and_truncation(self):
        raw=spk()
        for bad in (raw[:-1],raw+b"\0",raw[:-8]+words(17,0),raw[:12]+words(20)+raw[16:]):
            with self.assertRaises(ValueError):data_rows(bad,"spk")
        with self.assertRaises(ValueError):data_rows(bytes(64),"psb")


if __name__=="__main__":
    unittest.main()
