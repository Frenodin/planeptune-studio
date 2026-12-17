"""Ninja Wars PC · format boundaries independent of the installed game."""
import io
import struct
import unittest
from action_u import directory
from ninja_wars import connection,catalog
from ninja_mesh import decode,facial,labels,portrait_draws
from ninja_textures import image


class NinjaWarsTests(unittest.TestCase):
    def test_portrait_options_keep_original_order_and_positions(self):
        import numpy as np
        data=bytearray(232)
        struct.pack_into("<I",data,18*4,208)
        struct.pack_into("<I",data,34*4,3)
        struct.pack_into("<6I",data,208,2,0,2,2,2,4)
        xy=np.array([[0,0,0],[0,20,0],[10,20,0],[10,0,0]],float)
        xyz=np.vstack([xy,xy+(1,0,0),xy+(0,70,0)])
        faces=np.vstack([np.array([[0,1,2],[0,2,3]])+k for k in (0,4,8)])
        view=dict(vertices=xyz.copy(),parts={4:faces.copy()})
        slot,parts=portrait_draws(data,view)
        self.assertEqual(slot,4)
        self.assertEqual([k for k,_ in parts],[1,1,2])
        self.assertEqual([k for k,_ in portrait_draws(data,view,mouth=True)[1]],[1,1,1])
        np.testing.assert_array_equal(np.concatenate([t for _,t in parts]),faces)
        np.testing.assert_array_equal(view["vertices"],xyz)
        # Eye sprites share a top edge and differ in height by 32 pixels.
        xy=np.array([[0,0,0],[0,112,0],[256,112,0],[256,0,0]],float)
        taller=xy.copy()
        taller[[0,3],1]-=32
        view["vertices"]=np.vstack([xy,taller,xy+(0,56,0)])
        self.assertEqual([k for k,_ in portrait_draws(data,view)[1]],[1,1,2])
        struct.pack_into("<I",data,224,3)
        with self.assertRaises(ValueError):portrait_draws(data,view)
        struct.pack_into("<I",data,34*4,129)
        with self.assertRaises(ValueError):portrait_draws(data,view)

    @staticmethod
    def large_pack():
        w,h=4100,132
        block=bytes([0x40])+bytes(range(1,16))
        data=block*(w*128//16)+(b"\x40"+b"\xfa"*15)*(w//4)
        buf=bytearray(16+148)+data
        struct.pack_into("<4I4sI",buf,0,16,1,len(buf),0,b"DDS ",124)
        struct.pack_into("<2I",buf,16+12,h,w)
        struct.pack_into("<I",buf,16+28,1)
        struct.pack_into("<4s",buf,16+84,b"DX10")
        struct.pack_into("<4I",buf,16+128,98,3,0,1)
        return buf

    def test_strips_include_last_block_row(self):
        from PIL import Image
        pack=self.large_pack()
        reference=Image.frombytes("RGBA",(4100,132),bytes(pack[164:]),"bcn",(7,"BC7")).reduce(4)
        actual=image(bytes(pack),0)
        self.assertEqual(actual.size,(1025,33))
        self.assertNotEqual(actual.getpixel((0,31)),actual.getpixel((0,32)))
        self.assertEqual(actual.tobytes(),reference.tobytes())

    def test_bad_bc7_cannot_read_adjacent_entry(self):
        b=self.large_pack()
        b[16:16]=bytes(4)
        struct.pack_into("<5I",b,0,20,2,len(b),0,len(b)-21)
        with self.assertRaises(ValueError):image(b,0)
        with self.assertRaises(ValueError):image(b,1)
        with self.assertRaises(ValueError):image(b,-1)

    def test_reject_bad_atlas_header(self):
        for at,value in [(16,16388),(12,5000),(12,130),(28,2),(84,0),(128,99),(140,2)]:
            with self.subTest(offset=at):
                b=self.large_pack()
                struct.pack_into("<I",b,16+at,value)
                with self.assertRaises(ValueError):image(b,0)

    def test_reject_unknown_tmd_vertex_stride(self):
        header=bytearray(208)
        struct.pack_into("<4s3I",header,0,b"tmd0",0x34960000,0x02050000,0xffff0028)
        with self.assertRaisesRegex(ValueError,"vertex format"):decode(header,preview=True)
        struct.pack_into("<I",header,4,0x34970000)
        struct.pack_into("<I",header,39*4,1)
        with self.assertRaisesRegex(ValueError,"vertex range"):decode(header,preview=True)

    def test_cat_alignment_scoped_to_profile(self):
        blob=bytearray(768)
        struct.pack_into("<7I",blob,0,1,1,0,256,512,6,1)
        struct.pack_into("<7I",blob,256,0,1,6,256,0,256,128)
        self.assertEqual(list(directory(io.BytesIO(blob),len(blob),ninja=True)),[(6,0,512,128)])
        with self.assertRaises(ValueError):list(directory(io.BytesIO(blob),len(blob)))
        struct.pack_into("<I",blob,280,257)
        with self.assertRaises(ValueError):list(directory(io.BytesIO(blob),len(blob),ninja=True))

    def test_empty_cat(self):
        b=bytearray(284)
        struct.pack_into("<7I",b,0,1,1,0,256,256,5,1)
        struct.pack_into("<7I",b,256,0,1,5,256,0,256,0)
        self.assertEqual(list(directory(io.BytesIO(b),len(b),ninja=True)),[])
        b[-4]=1
        with self.assertRaises(ValueError):list(directory(io.BytesIO(b),len(b),ninja=True))

    def test_adf(self):
        a=struct.pack("<5I4s4I",1,1,9,10,4,b"path",21,1,2,9)
        self.assertEqual(catalog(a)["path"][0],dict(ref=9,offset=20,row=0))
        for bad in [a[:-1],a+b"x",b""]:
            with self.assertRaises(ValueError):catalog(bad)

    def test_link(self):
        b=bytearray(992)
        struct.pack_into("<4I",b,0,34,1,5,0)
        for i,(piece,slot) in enumerate([(b"cos",b"body"),(b"face",b"head"),(b"hair",b"hair")]):
            struct.pack_into("<32s32sI32s",b,412+116*i,b"pl000_"+piece+b"00_00",b"character_"+slot,0,b"head")
        self.assertEqual(connection(b)["head"]["offset"],528)
        b[416]=49
        with self.assertRaises(ValueError):connection(b)

    def test_facial_table(self):
        b=bytearray(112)
        struct.pack_into("<4sII",b,0,b"tmo1",16,1)
        struct.pack_into("<I",b,20,80)
        struct.pack_into("<5I",b,40,64,0,96,0,100)
        struct.pack_into("<2I",b,64,21,32)
        self.assertEqual(facial(b,[21,32])["matches"],2)
        with self.assertRaises(ValueError):facial(b,[32,21])

    def test_bad_mesh(self):
        for raw in [b"tmd0",b"tmd0"+bytes(500)]:
            with self.assertRaises(ValueError):decode(raw)
        with self.assertRaises(ValueError):labels([0]*132)
