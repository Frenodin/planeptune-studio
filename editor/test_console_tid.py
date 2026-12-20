"""Synthetic fixtures. No game files are required."""
import struct
import unittest

import console_tid
import megadimension
import rebirth_tid


def file(tag, w, h, payload, levels=1, four=b"", *, faces=1, start=128):
    header = bytearray(start)
    header[:4] = b"TID" + bytes([tag])
    order = ">" if tag & 1 else "<"
    base = 64 if tag & 128 else 48
    total = start + len(payload)//faces
    struct.pack_into(order+"3I",header,4,total,start,1)
    struct.pack_into(order+"4I2H3I",header,base,64,w,h,0 if four else 32,1,levels,0,len(payload),start)
    if four:
        header[base+36:base+40] = four[::-1] if tag & 1 else four
    return bytes(header)+payload


def block(color):
    return struct.pack("<HHI",color,0,0)


class ConsoleTextures(unittest.TestCase):
    def test_reverse_large_linear_atlases(self):
        def header(w,h,tag=0x10):
            data=bytearray(file(tag,w,h,b""))
            struct.pack_into("<I",data,4,128+w*h*4)
            struct.pack_into("<I",data,(64 if tag&128 else 48)+24,w*h*4)
            return data
        for w,h in [(4096,5120),(7696,4362),(10000,2804)]:
            data=header(w,h)
            size=128+w*h*4
            self.assertEqual(console_tid.descriptor(data,17,size)[1:3],(w,h))
            with self.assertRaises(ValueError):console_tid.descriptor(data,16,size)
            with self.assertRaises(ValueError):console_tid.descriptor(data,17,size-4)
        self.assertEqual(console_tid.descriptor(header(6000,4000,0x92),17,96000128)[6],"ARGB")
        with self.assertRaises(ValueError):
            console_tid.descriptor(header(10000,4096),17,128+10000*4096*4)

    def test_indexed_cl3_big_endian_and_exact_palette(self):
        from donor_cl3_image import effect
        data = bytearray(file(0x93,2,2,bytes([0,1,1,0]),start=1152))
        struct.pack_into(">I",data,64,96)
        struct.pack_into(">I",data,76,8)
        struct.pack_into(">I",data,84,1024)
        data[128:136]=bytes((100,1,2,3,200,4,5,6))
        tex = effect(data,15,"effect.tid",0,{})
        self.assertEqual(tex.getpixel((1,0)),(4,5,6,200))
        self.assertEqual(tex.getpixel((1,1)),(1,2,3,100))
        data[84]=1
        with self.assertRaises(ValueError):effect(data,15,"effect.tid",0,{})

    def test_cl3_extra_mips_and_padding(self):
        from donor_cl3_image import effect
        data = bytearray(file(0x90,2,2,bytes((4,5,6,7))*5))
        struct.pack_into("<I",data,4,144)
        self.assertEqual(effect(bytes(data),17,"small.tid",1,{}).getpixel((0,0)),(4,5,6,7))
        with self.assertRaises(ValueError):console_tid.texture(bytes(data),17)
        data = bytearray(file(0x94,16,16,block(0xf800)*16+b"X"*56+bytes(584),four=b"DXT1"))
        struct.pack_into("<I",data,64,96)
        struct.pack_into("<I",data,76,24)
        struct.pack_into("<I",data,88,184)
        self.assertEqual(effect(bytes(data),17,"beam.tid",0,{}).getpixel((4,4)),(255,0,0,255))
        with self.assertRaises(ValueError):effect(bytes(data),17,"beam.tid",1,{})

    def test_big_endian_argb_and_short_header(self):
        for tag in [0x93,0x13]:
            buf = file(tag,2,1,bytes([56,1,2,3,111,12,23,34]))
            self.assertEqual(console_tid.texture(buf,15).getpixel((1,0)),(12,23,34,111))
            if tag==0x93:
                self.assertEqual(rebirth_tid.texture(buf).getpixel((0,0)),(1,2,3,56))
                self.assertEqual(megadimension.tid(buf).getpixel((0,0)),(1,2,3,56))

    def test_rgba_and_cube_faces(self):
        data = b"".join(bytes((i,8,7,6))*4 for i in range(6))
        buf = file(0x90,2,2,data,faces=6,start=256)
        meta = {}
        self.assertEqual(console_tid.texture(buf,17,layer=5,info=meta).getpixel((0,0)),(5,8,7,6))
        self.assertEqual(meta,dict(levels=1,faces=6,face=5,codec="RGBA"))
        for bad in (-1,6,1.0,True):
            with self.assertRaises(ValueError):
                console_tid.texture(buf,17,layer=bad)

    def test_full_mip_tail_and_invalid_extents(self):
        raw = block(0xf800)*4 + block(0x07e0) + block(0x001f) + block(0xffff)
        buf = file(0x99,8,8,raw,2,b"DXT1")
        meta = {}
        self.assertEqual(console_tid.texture(buf,16,level=2,info=meta).getpixel((1,1)),(0,0,255,255))
        self.assertEqual(meta["levels"],4)
        self.assertEqual(console_tid.texture(buf,15,level=3).size,(1,1))
        for bad in (buf[:-1],buf+b"X",file(0x99,8,8,raw[:-1],2,b"DXT1"),
                    file(0x80,8193,16,raw),file(0x80,8192,8192,raw),file(0x99,8,8,raw,5,b"DXT1")):
            with self.assertRaises(ValueError):
                console_tid.texture(bad,15)
        with self.assertRaises(ValueError):
            console_tid.texture(buf,15,level=4)

    def test_morton_order_depends_on_pixel_format(self):
        pixels = b"".join(bytes((200,i,2,3)) for i in range(16))
        tex = console_tid.texture(file(0x87,4,4,pixels),15)
        self.assertEqual(tex.getpixel((1,2)),(9,2,3,200))
        raw = b"".join(block(c) for c in [0xf800,0x07e0,0x001f,0xffff])
        tex = console_tid.texture(file(0x95,8,8,raw,1,b"DXT1"),16)
        self.assertEqual(tex.getpixel((1,4)),(0,255,0,255))
        self.assertEqual(tex.getpixel((4,1)),(0,0,255,255))
        with self.assertRaises(ValueError):
            console_tid.texture(file(0x87,3,3,pixels[:36]),16)

    def test_pc_full_levels_and_strip(self):
        raw = bytes([255,1,2,3])*4+bytes([4,3,2,1])
        mip = file(0x9a,2,2,raw,2)
        self.assertEqual(megadimension.tid(mip,level=1).getpixel((0,0)),(3,2,1,4))
        with self.assertRaises(ValueError):
            megadimension.tid(file(0x9a,2,2,raw[:-1],2))
        for width,height,declared,size,actual in [(256,8,5,1472,4),(32,32,5,696,6)]:
            data = file(0x98,width,height,b"\0"*size,declared,b"DXT1")
            meta = {}
            megadimension.tid(data,level=actual-1,info=meta)
            self.assertEqual(meta["levels"],actual)
            with self.assertRaises(ValueError):
                megadimension.tid(data,level=actual)
            with self.assertRaises(ValueError):
                megadimension.tid(file(0x98,width,height,b"\0"*(size-2),declared,b"DXT1"))


if __name__=="__main__":
    unittest.main()
