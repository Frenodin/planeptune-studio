"""Synthetic bank fixtures only. No game images are required."""
from struct import pack,pack_into
import io
import json
import unittest
from unittest.mock import patch
import zlib

from PIL import Image
from donor_legacy_image import bank,dds,noire,pssg,restore


def bc1(cube=False):
    data=bytearray(128)
    pack_into("<4sI",data,0,b"DDS ",124)
    pack_into("<5I",data,12,4,4,8,1,2)
    pack_into("<II4s",data,76,32,4,b"DXT1")
    if cube:pack_into("<I",data,112,0xfe00)
    return bytes(data)+b"".join(pack("<HHI",c,0,0)+bytes(8)
                               for c in ([0xf800,0x7e0,0x1f]*2 if cube else [0xf800]))


class DonorImageTests(unittest.TestCase):
    def test_scoped_inspector_protocol(self):
        from donor_image import levels, write_level
        out=io.BytesIO()
        request=dict(archive="cg",name="A",index=3,level=1,layer=2)
        cmd=json.dumps(request).encode("utf-8")
        src=object()
        meta={"width":1,"height":1,"levels":2}
        img=Image.new("RGBA",(1,1),(1,2,3,4))
        with patch("donor_image.level_image",side_effect=[(meta,img),ValueError("test"),(meta,img)]) as read:
            levels(src,14,[cmd,cmd,cmd],out)
            read.assert_called_with(src,14,"cg","A",3,1,2)
        frame=io.BytesIO()
        write_level(frame,meta,img)
        self.assertEqual(out.getvalue(),frame.getvalue()+b"TERR"+pack("<I",4)+b"test"+frame.getvalue())

    def test_tail_and_faces(self):
        meta={}
        raw=bc1(True)
        self.assertEqual(dds(raw,0,meta,2).getpixel((0,0)),(0,0,255,255))
        self.assertEqual((meta["levels"],meta["faces"]),(2,6))
        self.assertEqual(dds(raw,1,layer=5).size,(2,2))
        for args in ((raw,2,None,0),(raw,0,None,6),(raw[:-8],0,None,0)):
            with self.assertRaises(ValueError):dds(*args)

    def test_shared_slots_and_cubemap(self):
        meta={}
        first,second=bc1(),bc1(True)
        raw=pack("<6I",24,3,24+len(first)+len(second),0,0,len(first))+first+second
        self.assertEqual(bank(raw,layer=0).tobytes(),bank(raw,layer=1).tobytes())
        self.assertEqual(bank(raw,0,meta,3).getpixel((1,1)),(0,255,0,255))
        self.assertEqual(meta["layers"],8)
        with self.assertRaises(ValueError):bank(raw,layer=8)
        with self.assertRaises(ValueError):bank(raw[:16]+pack("<I",len(raw))+raw[20:])

    def test_interleaved_blocks(self):
        raw=pack("<14IHHI",0x545847,0x10000003,1,64,64,0,0,0,64,64,0xffffffff,0,0,0x87000000,8,8,1)
        raw+=b"".join(pack("<QHHI",255,c,0,0) for c in (0xf800,0x7e0,0x1f,0))
        data=bank(raw)
        self.assertEqual(data.getpixel((4,0)),(0,0,255,255))
        self.assertEqual(data.getpixel((0,4)),(0,255,0,255))
        with self.assertRaises(ValueError):bank(raw[:-1])

    def test_pssg_userdata_and_unaligned_size(self):
        data=bytes((201,12,32,255))*5
        props=dict(width=5,height=1,texelFormat="ui8x4",id="Map")
        block=("TEXTUREIMAGEBLOCK",dict(size=len(data)),b"",[("TEXTUREIMAGEBLOCKDATA",{},data,[])])
        node=("TEXTURE",props,b"",[("USERDATA",{},b"",[]),block])
        self.assertEqual(pssg(node).getpixel((4,0)),(32,12,201,255))
        block[1]["size"]+=1
        with self.assertRaises(ValueError):pssg(node)

    def test_noire_wrapped_and_inner(self):
        data=b"LZ77"+pack("<III",8,5,17)+b"\x08\x01\x02\x03\xff\x04\x01"
        inner=pack("<4I",0x81044000,len(data),2,1)+data
        wrapped=b"Texture "+pack("<I",len(inner)+12)+inner
        stream=zlib.compress(wrapped)
        compressed=b"ZLIB"+pack("<II",len(wrapped),len(stream))+stream
        for raw in (inner,wrapped,compressed):
            self.assertEqual(noire(raw).getpixel((1,0)),(3,2,1,255))
        for raw in (inner[:-1],compressed[:-1],wrapped[:-2]+b"\0\1"):
            with self.assertRaises(ValueError):noire(raw)

    def test_reassemble_padded_sheet(self):
        atlas=Image.new("RGBA",(4,4))
        atlas.putpixel((3,1),(255,0,0,255))
        raw=pack("<4s6HI5H",b"SPTX",0,3,2,4,2,2,1,1,0,3,0,1)
        image=restore(raw,atlas)
        self.assertEqual(image.size,(3,2))
        self.assertEqual(image.getpixel((1,1)),(255,0,0,255))
        self.assertEqual(image.getpixel((2,0)),(0,0,0,0))
        with self.assertRaises(ValueError):restore(raw[:-2]+pack("<H",2),atlas)


if __name__=="__main__":
    unittest.main()
