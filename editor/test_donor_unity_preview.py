"""Asset-free regression tests for Unity object identity, pixels and viewer protocol."""
import io
import json
from pathlib import Path
from struct import pack
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import donor_unity_preview as view


def _texture(fmt,width,height,data,levels=1,platform=19,blob=b""):
    tex = NS(m_MipCount=levels,m_Width=width,m_Height=height,m_TextureFormat=fmt,
             image_data=data,m_PlatformBlob=blob,m_CompleteImageSize=len(data),m_StreamData=None)
    return NS(type=NS(name="Texture2D"),read=lambda:tex,platform=platform,version=(2022,3,1,1))


def _tile(linear):
    # A single 64 x 8-byte sector in Switch block-linear order.
    return b"".join(linear[y*64+x*16:y*64+x*16+16]
                    for xx in (0,2) for yy in (0,2,4,6)
                    for x in (xx,xx+1) for y in (yy,yy+1))


class Pixels(unittest.TestCase):
    def test_isolated_compressed_tail(self):
        from UnityPy.enums import TextureFormat
        raw = b"".join(pack("<HHI",rgb,0,0) for rgb in (0xf800,0x07e0,0x001f))
        tex = _texture(TextureFormat.DXT1,4,4,raw,levels=3)
        info = {}
        for level,rgb in enumerate(((255,0,0),(0,255,0),(0,0,255))):
            pic = view._texture(tex,level,info)
            self.assertEqual(pic.size,(4>>level,4>>level))
            self.assertEqual(pic.getpixel((0,0))[:3],rgb)
        self.assertEqual(info,dict(levels=3,codec="DXT1"))
        with self.assertRaises(ValueError):
            view._texture(tex,3,{})

    def test_switch_partial_row_and_last_level(self):
        from UnityPy.enums import TextureFormat,BuildTarget
        a = b"".join(bytes((y,x,0,255)) for y in range(8) for x in range(16))
        b = b"".join(bytes((y,x,1,255)) for y in range(8) for x in range(16))
        blob = bytes(16)+pack("<II",0,512)
        tex = _texture(TextureFormat.RGBA32,5,4,_tile(a)+_tile(b),2,BuildTarget.Switch,blob)
        for level in (0,1):
            pic = view._texture(tex,level,{})
            self.assertEqual(pic.size,(5>>level,4>>level))
            for y in range(pic.height):
                for x in range(pic.width):
                    self.assertEqual(pic.getpixel((x,y)),(pic.height-1-y,x,level,255))

    def test_float_vector_display(self):
        from UnityPy.enums import TextureFormat
        for fmt,dtype in ((TextureFormat.RGBAHalf,"<f2"),(TextureFormat.RGBAFloat,"<f4")):
            raw = np.array([-.5,0.,.5,0.],dtype=dtype).tobytes()
            info = {}
            pic = view._texture(_texture(fmt,1,1,raw),0,info)
            self.assertEqual(pic.getpixel((0,0)),(64,128,191,255))
            self.assertIn("W=0",info["codec"])

    def test_reject_foreign_stream(self):
        from UnityPy.streams import EndianBinaryReader
        root = "CAB-"+"a"*32
        name = "CAB-"+"b"*32+".sharedAssets"
        file = NS(name=name,parent=NS(files={root:object(),name+".resS":EndianBinaryReader(b"zero")}))
        obj = NS(assets_file=file)
        stream = NS(offset=1,size=2,path="archive:/"+root+"/"+name+".resS")
        self.assertEqual(view._stream(obj,stream),b"er")
        stream.offset = 3
        with self.assertRaises(ValueError):
            view._stream(obj,stream)
        stream.offset = 0
        stream.path = "../"+name+".resS"
        with self.assertRaises(ValueError):
            view._stream(obj,stream)

    def test_sprite_crop_orientation(self):
        atlas = Image.new("RGBA",(4,3))
        atlas.putpixel((1,2),(255,0,0,255))
        atlas.putpixel((2,2),(0,255,0,255))
        region = NS(textureRect=NS(x=1,y=0,width=2,height=1),texture=True,alphaTexture=None,settingsRaw=7)
        catalog = NS(resolve=lambda obj,ptr:ptr,texture=lambda *args:atlas,atlas=lambda obj,s:(obj,region))
        pic = view._sprite(catalog,NS(read=lambda:object()),0,None)
        self.assertEqual(pic.size,(2,1))
        self.assertEqual(pic.getpixel((0,0)),(0,255,0,255))
        self.assertEqual(pic.getpixel((1,0)),(255,0,0,255))


class Catalog(unittest.TestCase):
    def setUp(self):
        from game_maker import PREFIX
        self.src = NS(game=6,names=[PREFIX+"test.bundle"],packs={0:Path("test.bundle")},extra=[])
        self.args = (self.src,"test.bundle","test.bundle",0)
        f = NS(name="demo")
        obj = _texture(4,1,1,bytes([10,20,30,255]))
        obj.path_id = -123456789012
        obj.serialized_type = NS(node=None)
        obj.assets_file = f
        obj.byte_size = 100
        obj.byte_start = 16
        obj.peek_name = lambda:"A\tB#Лист"
        f.objects = {obj.path_id:obj}
        self.env = NS(assets=[f])

    def test_ordinal_and_name_are_both_checked(self):
        with patch.object(view,"_load",return_value=self.env):
            row, = view.entries(*self.args)
            self.assertEqual(row[1],"unity/0/0/-123456789012/Texture2D/A_B_Лист.png")
            self.assertEqual(view.image(self.src,row[2],row[1],0).getpixel((0,0)),(10,20,30,255))
            for name in (row[1]+"x",row[1].replace("/0/0/","/1/0/"),row[1].replace("Texture2D","Mesh")):
                with self.assertRaises(ValueError):
                    view.image(self.src,row[2],name,0)
            with self.assertRaises(ValueError):
                list(view.entries(self.src,"wrong","test.bundle",0))

    def test_stream_keeps_the_bundle_open(self):
        out = io.StringIO()
        with patch.object(view,"_load",return_value=self.env) as load:
            row, = view.entries(*self.args)
            commands = [b"Texture2D\n",b"Wrong\n",b"\xff\n",("#DATA\t"+row[1]+"\r\n").encode("utf8")]
            view.serve(*self.args,commands,out)
            load.assert_called_once()
        parts = out.getvalue().split("#END\n")
        self.assertEqual(parts[0],"#TYPE\tTexture2D\t1\n")
        self.assertEqual(len(parts[1].rstrip().split("\t")),6)
        self.assertTrue(parts[2].startswith("#ERROR\t"))
        self.assertTrue(parts[3].startswith("#ERROR\t"))
        self.assertEqual(json.loads(parts[4])[0]["kind"],"Texture2D")

    def test_optional_pc_data_preserves_every_original_index(self):
        from game_maker import GameMaker,PREFIX
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = GameMaker.__new__(GameMaker)
            src.root = src.data = root
            src.names = [PREFIX+"test.bundle","Assets/Example.png"]
            src.packs = {0:root/"test.bundle"}
            src.sizes = {"test.bundle":12}
            src.links = {0:[],1:[0]}
            src.extra = []
            initial = list(src.index())
            self.assertEqual(len(initial),2)
            (root/"data.unity3d").write_bytes(b"fixture")
            self.assertEqual(list(src.index())[:-1],initial)
            self.assertEqual(list(src.index())[-1][:3],(2,"data.unity3d","data.unity3d"))
            (root/"Resources").mkdir()
            (root/"Resources"/"unity_builtin_extra").write_bytes(b"fixture")
            self.assertEqual(list(src.index())[-1][:3],(4,view._BUILTIN[1],view._BUILTIN[1]))
            (root/"Resources"/"unity default resources").write_bytes(b"default")
            self.assertEqual([r[0] for r in src.index()],[0,1,2,3,4])
            src.game=7
            self.assertEqual(view._identity(src,view._BUILTIN[0],3),(view._BUILTIN[0],)*2)
            with self.assertRaises(ValueError):
                view._identity(src,view._BUILTIN[0],4)

    def test_prefab_addresses_exclude_loaded_dependencies(self):
        main=NS(is_dependency=False,container={"source":21})
        dependency=NS(is_dependency=True,container={"dependency":2})
        self.assertEqual(list(view.local_addresses(NS(files=[main,dependency]))),[("source",21)])


if __name__=="__main__":
    unittest.main()
