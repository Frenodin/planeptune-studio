"""Synthesized Gx parameter, section and image fixtures without game files."""
import struct
import unittest
from types import SimpleNamespace
from gx_material_data import materials, data_rows
from gx_sskk import tree, rows
from gx_sskk_image import ImageSet,linear


def mdc(path=b"MODEL/fabric"):
    names=b"fabric\0"
    strings=b"GxShader/Test\0gMaterialColor\0gColorMapSampler\0"
    binding=len(strings) if path else 0xffffffff
    strings+=path+b"\0"
    params=bytes(28)+struct.pack("<HHIIHHII",15,24,14,0,32,40,29,1)
    params+=struct.pack("<4f3I",1,.5,0,.25,binding,4,0)
    header=struct.pack("<4I32x",len(names),1,len(params),len(strings))
    return header+names+struct.pack("<20x3I20x",2<<16,0,len(params)-28)+params+strings


def archive(data,tag=bytes(32)):
    marker=b"SSKKArchive\0".ljust(64,b"\0")
    size=256+len(data)+32
    marker+=struct.pack("<24I",1,16,0,0,0,0,160,0,2,0,0,1,size,0,1,0,160,0,size-32,0,1,0,0,0)
    return marker+tag+struct.pack("<8Q",96,len(data),len(data),256,0,0,0,0)+data+tag


def image():
    desc=bytearray(144)
    struct.pack_into("<I",desc,0,2)
    struct.pack_into("<8I",desc,32,34,34,0,0,2,1,2,2)
    struct.pack_into("<5I",desc,96,0,0,0,2,20)
    pixels=struct.pack("<10e12x",1,0,0,.5,-2,2,.75,.25,.5,1)
    levels=struct.pack("<QQIIQQII",0,16,8,8,16,4,4,4)
    return archive(desc+pixels+levels,bytes.fromhex("beb61393")+bytes(28))


class MaterialTests(unittest.TestCase):
    def test_float_sampler_and_missing(self):
        src=SimpleNamespace(game=21,find=lambda *a:None)
        slot,rgba,sampler=materials(src,55,mdc())
        self.assertEqual(slot["text"],"fabric")
        self.assertEqual(rgba["kind"],"MDC_FLOAT4")
        self.assertIn("0.5",rgba["text"])
        self.assertEqual(sampler["kind"],"MDC_TEXTURE")
        self.assertIn("MODEL/fabric",sampler["text"])
        self.assertNotIn("link",sampler)
        self.assertIn("∅",list(materials(src,55,mdc(b"")))[2]["text"])
        with self.assertRaises(ValueError):
            list(materials(src,55,mdc(b"MODEL/../fabric")))

    def test_bad_material_spans_and_vectors(self):
        for pos,fmt,val in ((8,"I",0),(135,"H",7),(149,"H",51),(159,"f",float("nan"))):
            raw=bytearray(mdc())
            struct.pack_into("<"+fmt,raw,pos,val)
            with self.subTest(pos=pos),self.assertRaises(ValueError):
                list(materials(SimpleNamespace(game=21),55,raw))

    def test_material_section_and_node_boundaries(self):
        raw=archive(bytes(36))
        data=struct.pack("<I",len(raw))+raw
        source=SimpleNamespace(game=12,read=lambda *a:data,table=lambda i:(None,[(0x3322f6e4,)]))
        node,=data_rows(source,1,0,"bin")
        self.assertEqual((node["kind"],node["offset"]),("SSKK",260))
        with self.assertRaises(ValueError):list(rows(source,1,data[:-1]))
        for pos in (64,112,136,160,192,200,208,216,224,232,240,248):
            altered=bytearray(raw)
            altered[pos]^=1
            with self.subTest(pos=pos),self.assertRaises(ValueError):list(tree(altered))

    def test_surface_and_mip_directory(self):
        data=image()
        texture=ImageSet(data)
        info={}
        self.assertEqual(texture.image(0,0,info).getpixel((1,0)),(0,128,0,255))
        self.assertEqual(info["layers"],2)
        self.assertEqual(texture.image(0,1,info).getpixel((0,0)),(0,255,0,255))
        self.assertEqual(texture.image(1,0,info).size,(1,1))
        self.assertEqual(info["layers"],1)
        self.assertEqual(info["depthByLevel"],[row[4] for row in texture.levels])
        self.assertEqual(len(list(texture.rows())),2)
        with self.assertRaises(ValueError):texture.surface(1,1)
        for pos in (160,296,300,352,368,432,456,472):
            altered=bytearray(data)
            altered[pos]^=1
            with self.subTest(pos=pos),self.assertRaises(ValueError):ImageSet(altered)

    def test_texture_tiles_and_volume(self):
        data=bytes(range(256))
        self.assertEqual(linear(data[:64],1,3,2,1,13),bytes((0,1,4,2,3,6)))
        self.assertEqual(linear(data,1,2,2,2,19),bytes((0,1,2,3,8,9,10,11)))
        self.assertEqual(len(set(linear(data,1,8,8,4,19))),256)
        with self.assertRaises(ValueError):linear(data,1,4,2,2,13)
        with self.assertRaises(ValueError):linear(data[:-1],1,4,2,2,19)


if __name__=="__main__":
    unittest.main()
