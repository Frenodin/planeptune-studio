"""Small synthetic CL3 and STCM2B records with different sorted and source IDs."""
from pathlib import Path
from types import SimpleNamespace
import struct
import unittest
from donor_image import level_image
from donor_inner_pssg import Set, maya, payload, rows
from donor_data import decode


def word(value):
    return struct.pack(">I",value)


def string(value):
    return word(len(value))+value


def texture():
    schema = [(b"PSSGDATABASE",[]),(b"TEXTURE",[b"id",b"texelFormat",b"width",b"height"]),
              (b"TEXTUREIMAGEBLOCK",[b"size"]),(b"TEXTUREIMAGEBLOCKDATA",[])]
    fields = word(5)+word(len(schema))
    attr = 0
    for i,(tag,names) in enumerate(schema,1):
        fields += word(i)+string(tag)+word(len(names))
        for name in names:
            attr += 1
            fields += word(attr)+string(name)
    def node(code,values,body):
        args = b"".join(word(k)+string(v) for k,v in values)
        return word(code)+string(string(args)+body)
    block = node(3,[(5,word(4))],node(4,[],b"\x07\x80\xaa\xff"))
    image = node(2,[(1,string(b"image")),(2,string(b"u8x2")),(3,word(2)),(4,word(1))],block)
    return b"PSSG"+string(fields+node(1,[],image))


def cl3(data):
    raw=bytearray(144+560)
    struct.pack_into(">4s4I",raw,0,b"CL3B",0,1,1,64)
    struct.pack_into(">32s3I",raw,64,b"FILE_COLLECTION",1,560+len(data),144)
    struct.pack_into(">512s5I",raw,144,b"nested.PP2D",0,560,len(data),0,0)
    return bytes(raw)+data


def stcm(data):
    head=bytearray(96)
    head[:6]=b"STCM2B"
    head[80:92]=b"GLOBAL_DATA\0"
    padded=data+bytes(len(data)%4)
    head.extend(struct.pack(">4I",0,1,1,len(padded))+padded)
    head.extend(b"CODE_START_\0EXPORT_DATA\0")
    struct.pack_into(">II",head,32,len(head),1)
    return bytes(head)+struct.pack(">I32sI",1,b"MAP_OBJECT_A",96)


def install(key,data):
    table={key:(43,39,0,len(data),len(data))}
    return SimpleNamespace(game=14,archives={"object":Path("object.cpk")},
                           table=lambda arc:table,read=lambda arc,path:data)


class InnerPssgTests(unittest.TestCase):
    def test_exact_identity_and_real_rg_components(self):
        for key,data,member in (("fx/main.CL3",cl3(texture()),0),
                                ("3D/Battle/0200/Object/main.DAT",stcm(texture()),96)):
            s=install(key,data)
            row,=[r for r in decode(data,key+"#43",14) if r["kind"]=="PS3_IMAGE"]
            self.assertEqual(row["key"],f"{member}.0")
            name=key+"#43@image/"+row["key"]+".dds"
            meta,image=level_image(s,14,"object.cpk",name,39,0)
            self.assertIn("RG8",meta["codec"])
            self.assertEqual(image.getpixel((0,0)),(7,128,0,255))
            self.assertEqual(image.getpixel((1,0)),(170,255,0,255))
            for bad,index in ((name.replace("#43","#39"),39),(name,43),
                              (name.replace("#43","#043"),39),("else/"+name,39),
                              (name.replace("@image/","@image/1"),39),
                              (name.replace(".0.dds",".1.dds"),39)):
                with self.assertRaises(ValueError):
                    level_image(s,14,"object.cpk",bad,index,0)
            with self.assertRaises(ValueError):
                level_image(s,14,"system.cpk",name,39,0)
            with self.assertRaises(ValueError):
                level_image(s,14,"object.cpk",name,39,1)
            with self.assertRaises(ValueError):
                level_image(s,14,"object.cpk",name,39,0,1)

    def test_material_identity_of_neighbouring_library(self):
        key="3D/Battle/0200/Object/main.DAT"
        s=install(key,stcm(texture()))
        path="3D/Battle/0200/Tex001.PSSG"
        s.table("object")[path]=(44,22,0,32,32)
        group=Set(s,"object.cpk",key+"#43",39,96)
        self.assertEqual(group.image_link("inner/tex001.pssg#44@texture/0.dds"),
                         (path+"#44@texture/0.dds",22))
        self.assertEqual(group.image_link("inner/model.pssg#96@texture/0.dds"),
                         (key+"#43@image/96.0.dds",39))
        with self.assertRaises(ValueError):
            group.image_link("inner/tex001.pssg#22@texture/0.dds")

    def test_padding_and_truncation(self):
        for n in range(16,20):
            buf=b"PSSG"+word(n-8)+bytes(n-8)
            self.assertEqual(payload(buf+bytes(n%4),True),buf)
            with self.assertRaises(ValueError):
                payload(buf+bytes(n%4)+b"x",True)
            with self.assertRaises(ValueError):
                payload(buf[:-1])
        with self.assertRaises(ValueError):
            list(rows(texture()+b"X",0,"item",0))

    def test_maya_camera_and_locator_records(self):
        def chunk(tag,value):
            return tag+string(value)+bytes(-len(value)%4)
        node=chunk(b"CREA",b"\x05eyeShape\0eye\0")+chunk(b"DBLE",b"fl\0$"+struct.pack(">d",35))
        data=chunk(b"FOR4",b"Maya"+chunk(b"FOR4",b"DCAM"+node)+chunk(b"FOR4",b"SCRPskip"))
        row,=maya(data,120,0)
        self.assertEqual((row["kind"],row["offset"],row["text"]),("Maya",132,"DCAM   eyeShape"))
        self.assertIn("fl   35",row["fields"])
        self.assertNotIn("skip",row["fields"])
        with self.assertRaises(ValueError):
            list(maya(data[:-1],0,0))


if __name__=="__main__":
    unittest.main()
