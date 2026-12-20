"""Synthetic checks of Gx tables, blend-shape packs and MPD routes."""
import base64
import struct
from types import SimpleNamespace
import unittest

from donor_mpd import Map
from gx_bsp import Pack
import gx_extra_data
from gx_object_data import data_rows,TYPES


def p(fmt,*values):
    return struct.pack("<"+fmt,*values)


def words(*v):
    return p(f"{len(v)}I",*v)


def text(value):
    b=value.encode("cp932")
    return words(len(b))+b


def node(code,number):
    return words(code,number,1)


def obj(kind,n):
    return words(110,TYPES[kind],n+1)


def bsp():
    return (words(1,60,2,2)+b"actor\0"+words(2)+b"eye\0jaw\0"+b"arm\0"+words(1)+b"roll\0"+
            b"pose\0"+words(2)+p("6f",0,.5,1,1,0,0)+b"pose\0"+words(1)+p("3f",1,0,-.5))


def mpd(curve):
    raw=bytearray(p("4sI2f5I",b"MPD\0",0,512,512,0,2,1,8,112 if curve else 0))
    for k in range(2):
        raw.extend(p("IBBHBHB2f2I",10+k*2,1,0,40,1,k,0,k*120,0,0,0))
    raw.extend(p("4HI",0,1,0,0,112 if curve else 0)+p("4H",1,0,0,0))
    if curve:
        raw.extend(words(1))
        # One segment. The last vector of every array and the last
        # length slot are unused padding, even when non-finite.
        for value in ((0,0,120,0),(120,0,0,0),(0,0,0,0),(0,0,0,0)):
            raw.extend(p("4f",*value)+b"\xff"*8)
        raw.extend(p("2f",120,120)+b"\xff"*4)
    return bytes(raw)


class ExtraDataTests(unittest.TestCase):
    def test_blend_shapes_and_independent_selection(self):
        pack=Pack(bsp())
        a,b=pack.clips
        self.assertNotEqual(a,b)
        self.assertEqual(len(list(pack.rows())),8)
        chart=pack.chart(a)
        self.assertEqual((chart["tracks"],chart["frames"],chart["step"]),(3,2,1/60))
        ch=chart["channels"][0]
        self.assertEqual(ch["axis"],13)
        self.assertEqual(base64.b64decode(ch["values"]),p("2f",0,.5))
        self.assertEqual(base64.b64decode(ch["keys"]),p("4f",0,0,1/60,.5))
        self.assertIn("arm",chart["channels"][2]["name"])
        self.assertEqual(pack.chart(b)["frames"],1)
        with self.assertRaises(ValueError):pack.chart("pose")

    def test_blend_shape_extents(self):
        raw=bsp()
        for bad in (raw[:-1],raw+b"\0",raw[:4]+words(0)+raw[8:],raw[:-4]+b"\xff"*4):
            with self.assertRaises(ValueError):Pack(bad)

    def test_mip_objects_and_strings(self):
        raw=(obj("mip",2)+node(0x5dd98d30,1)+p("3i3f",1,-1,-1,5,0,10)+words(0,1)+
             node(0xc9eec7e7,2)+text("idle")+words(2,10,20))
        docs=data_rows(raw,"mip",12)
        self.assertEqual(docs[-1]["text"],"idle")
        self.assertIn("10  20",docs[-1]["fields"])
        for bad in (raw[:-1],raw+b"\0",raw[:16]+words(2)+raw[20:],raw[:8]+words(2)+raw[12:]):
            with self.assertRaises(ValueError):data_rows(bad,"mip",12)

    def test_mik_arrays(self):
        raw=(obj("mik",2)+words(1,1)+node(0xe4e4dc91,1)+p("3IfI2f",0,1,3,.2,0,5,20)+
             words(1,1)+node(0xba2350ac,2)+p("2If",0,1,1)+p("2I4f",20,0,5,1,60,.2))
        self.assertEqual(len(data_rows(raw,"mik",21)),4)
        with self.assertRaises(ValueError):data_rows(raw[:16]+words(3)+raw[20:],"mik",21)

    def test_hfp_and_launcher_text(self):
        raw=(obj("hfp",2)+node(0xc304c3b0,1)+words(1)+node(0xc5f5e2e1,2)+text("カメラ")+words(7,1))
        self.assertEqual(data_rows(raw,"hfp",21)[1]["text"],"カメラ")
        with self.assertRaises(ValueError):data_rows(raw[:-4]+words(0),"hfp",21)
        raw=obj("config",1)+words(1)+node(0x198c4aed,1)+text("path")+text("表示名")
        self.assertIn("表示名",data_rows(raw,"config",12)[1]["fields"])

    def test_bls_matrix(self):
        def vector(i):
            return words(100)+p("100f",*(float(k==i)for k in range(100)))
        raw=(obj("BLS",102)+node(0xc304c3b0,1)+words(1)+node(0x6e982e65,2)+words(7,100)+
             b"".join(node(0xe00e0c53,3+k)for k in range(100))+
             b"".join(vector(k)for k in range(15))+words(1))
        docs=data_rows(raw,"BLS",12)
        self.assertEqual(len(docs),17)
        self.assertIn("[00…09]   1  0",docs[2]["fields"])
        with self.assertRaises(ValueError):data_rows(raw[:-8]+words(0),"BLS",12)

    def test_rsc_arrays(self):
        raw=(obj("RSC",5)+node(0xc304c3b0,1)+words(1)+node(0x8df94d5f,2)+
             p("5I2f",2,3,4,50,53,.1,.2)+b"".join(node(0xec4618e2,i)+p("3f",0,0,1)for i in (3,4,5))+
             words(0,1,0xffffffff,0,1))
        self.assertIn("50 / 53",data_rows(raw,"RSC",12)[1]["text"])
        with self.assertRaises(ValueError):data_rows(raw[:-4],"RSC",12)

    def test_rss_matching_lists(self):
        raw=(obj("RSS",4)+b"".join(node(0xc304c3b0,i)+words(0,0)for i in (1,2,3,4)))
        self.assertEqual(len(data_rows(raw,"RSS",21)),1)
        with self.assertRaises(ValueError):data_rows(raw[:-8]+words(1,1),"RSS",21)

    def test_xml_attributes_parents_and_no_declarations(self):
        rows=gx_extra_data.xml_rows(b'<class name="A"><s32 name="id" value="12"/></class>',"A")
        self.assertEqual(rows[1]["parent"],0)
        self.assertIn("value   =   12",rows[1]["fields"])
        for bad in (b"<b/>",b"<A>",b"<!DOCTYPE A><A/>",b'<!DOCTYPE A [<!ENTITY a "7">]><A>&a;</A>'):
            with self.assertRaises(ValueError):gx_extra_data.xml_rows(bad,"A")

    def test_routing_excludes_materials_and_collisions(self):
        for fmt in (0x150964aa,0xc457b87e,0x3322f6e4,0x6c786150):
            source=SimpleNamespace(table=lambda i:(None,[(0,1,"raw",0,fmt)]))
            self.assertFalse(gx_extra_data.handles(source,1,0,"raw"))

    def test_routes_and_unshaped_link(self):
        board=Map(mpd(True))
        self.assertEqual(list(board.path(0))[12],(60,0))
        self.assertEqual(len(list(board.rows())),5)
        self.assertEqual(board.render().size,(512,512))
        plain=Map(mpd(False))
        self.assertEqual(plain.curves,{})
        self.assertEqual(len(list(plain.rows())),4)
        self.assertEqual(plain.render().size,(512,512))

    def test_routes_reject_invalid_adjacency_and_coefficients(self):
        raw=mpd(True)
        for pos,value in ((104,0),(100,120),(116,1),(140,0),(212,0)):
            with self.subTest(pos=pos),self.assertRaises(ValueError):Map(raw[:pos]+words(value)+raw[pos+4:])
        with self.assertRaises(ValueError):Map(raw[:-1])


if __name__=="__main__":
    unittest.main()
