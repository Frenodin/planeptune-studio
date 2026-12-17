import base64
import struct
import unittest
from unittest.mock import Mock

from donor_image import inspect_level, material_maps
from rebirth import Record
from rebirth_tid import texture


class ImportInspector(unittest.TestCase):
    def test_level_offsets_and_stored_pixels(self):
        # Four 4x4 blocks at level 0, one at each smaller level.
        data=bytearray(128)
        for word,repeats in ((0xf800,4),(0x07e0,1),(0x001f,1),(0xffff,1)):
            data+=struct.pack("<HHI",word,0,0)*repeats
        struct.pack_into("<3sB3I",data,0,b"TID",0x94,128,128,1)
        struct.pack_into("<3I2H",data,68,8,8,0,1,1)
        struct.pack_into("<II",data,88,len(data)-128,128)
        data[100:104]=b"DXT1"
        for level,rgb in enumerate(((255,0,0),(0,255,0),(0,0,255),(255,255,255))):
            meta={}
            image=texture(bytes(data),level=level,info=meta)
            self.assertEqual(meta,dict(levels=4,codec="DXT1"))
            self.assertEqual(image.size,(8>>level,)*2)
            self.assertEqual(image.getpixel((0,0)),rgb+(255,))
        for level in (-1,4):
            with self.assertRaises(ValueError):texture(bytes(data),level=level)
        struct.pack_into("<I",data,88,len(data)-136)
        with self.assertRaises(ValueError):texture(bytes(data[:-8]),level=1)

    def test_straight_alpha_keeps_hidden_colour(self):
        data=bytearray(128)+bytes([0,5,20,90,173,45,63,160])
        struct.pack_into("<3sB3I",data,0,b"TID",0x92,len(data),128,1)
        struct.pack_into("<3I2H",data,68,2,1,32,1,1)
        struct.pack_into("<II",data,88,8,128)
        source=Mock(game=2)
        source.choose.return_value=Record("data/a.pac",1,"image.tid",0,len(data),0)
        source.read.return_value=bytes(data)
        result=inspect_level(source,2,"data/a.pac","image.tid",1,0)
        self.assertEqual((result["alphaMin"],result["alphaMax"]),(0,173))
        self.assertEqual(base64.b64decode(result["pixels"]),bytes([90,20,5,0,160,63,45,173]))
        with self.assertRaises(ValueError):inspect_level(source,2,"data/a.pac","image.tid",2,0)

    def test_no_unrelated_dlc_in_material(self):
        path="folder/tex_c.tid"
        src=Mock(game=2,entries={path:[Record("data/a",1,path,0,0,0),Record("DLC/b",2,path,0,0,0)],
                 "folder/toon_shadow.tid":[Record("DLC/c",3,"folder/toon_shadow.tid",0,0,0)]})
        refs=material_maps(src,"DLC/b",path,["tex_c.dds","normal.dds"])
        self.assertEqual([r["role"] for r in refs],["colour","missing"])
        self.assertEqual(refs[0]["index"],2)
        self.assertEqual(refs[1]["path"],"folder/normal.tid")
        self.assertEqual(material_maps(src,"DLC/c",path)[0]["index"],1)
