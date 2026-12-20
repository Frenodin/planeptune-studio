"""Synthetic VIIR containers, materials, transforms and placement links."""
import io
import struct
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import zlib
import numpy as np
from viir import directory, payload, collection, child_id
from viir_data import grid, dlc_text
from viir_gear import pieces
from viir_image import texture, tid
from viir_layout import locators
from viir_mesh import hierarchy
from viir_motion import sections, spherical, tracks, compatible
from viir_names import qualified


def envelope(body,method=7):
    compressed = zlib.compress(body) if method else body
    return b"\0xet"+bytes(124)+b"BILZ"+struct.pack(">3I",len(body),len(compressed),method)+compressed


def sheet(values):
    out = bytearray(struct.pack(">3I",1,len(values),1)+bytes(8*len(values)))
    for i,value in enumerate(values):
        if isinstance(value,str):
            chunk = value.encode("ascii")+b"\0"
            chunk += bytes(-len(chunk)%4)
            word = len(chunk)//4
        elif isinstance(value,int):
            chunk,word = struct.pack(">i",value),0x40000001
        else:
            chunk,word = struct.pack(">f",value),0x80000001
        struct.pack_into(">2I",out,12+8*i,len(out),word)
        out.extend(chunk)
    return bytes(out)


class ViirTests(unittest.TestCase):
    def test_gdat_ranges(self):
        data = struct.pack("<4s5I",b"GDAT",2,24,1,25,2)+b"abc"
        self.assertEqual(directory(io.BytesIO(data),len(data)),[(24,1),(25,2)])
        for k in (0,4,8,12,16,20):
            other = bytearray(data)
            other[k] ^= 1
            with self.assertRaises(ValueError):
                directory(io.BytesIO(other),len(data))

    def test_bilz(self):
        body = b"abc"*5000
        def read(data,limit=None):
            return payload(io.BytesIO(data),(0,len(data),"tex",0,0),limit)
        for method in (0,7):
            data = envelope(body,method)
            self.assertEqual(read(data),body)
            self.assertEqual(read(data,8),body[:8])
            for bad in (data[:-1],data+b"x",data[:132]+bytes(4)+data[136:]):
                with self.assertRaises(ValueError):
                    read(bad)
        data = bytearray(envelope(body))
        data[-1] ^= 1
        with self.assertRaises(ValueError):
            read(data)

    def test_cl3_duplicate_ordinal(self):
        for order,tag in (("<",b"CL3L"),(">",b"CL3B")):
            buf = bytearray(224+1120+2)
            buf[:4] = tag
            buf[64:79] = b"FILE_COLLECTION"
            struct.pack_into(order+"3I",buf,96,2,1122,224)
            for i in range(2):
                start = 224+i*560
                buf[start:start+5] = b"X.tid"
                struct.pack_into(order+"2I",buf,start+516,1120+i,1)
            self.assertEqual(collection(buf[:224],len(buf)),1344)
            self.assertEqual(collection(buf,len(buf)),[("X.tid",1344,1),("X.tid",1345,1)])
            self.assertNotEqual(child_id(7,0),child_id(7,1))
            struct.pack_into(order+"I",buf,224+516,1119)
            with self.assertRaises(ValueError):
                collection(buf,len(buf))

    def test_rgba_faces_and_mips(self):
        fmt = (2<<28)|(0x10<<20)|0x4264
        header = struct.pack("<HHII",2,2,fmt,0)
        data = header+b"".join(bytes(16)+bytes((face,2,3,255)) for face in range(6))
        info = {}
        im = texture(data,level=1,face=5,info=info)
        self.assertEqual(im.getpixel((0,0)),(5,2,3,255))
        self.assertEqual(info,dict(codec="RGBA",levels=2,faces=6,face=5))
        for bad,level,face in ((data[:-1],1,0),(data,2,1),(data,1,6)):
            with self.assertRaises(ValueError):
                texture(bad,level=level,face=face)

    def test_tid_extra_mip(self):
        for order,tag in (("<",0x90),(">",0x91)):
            raw = bytearray(128+16)
            raw[:4] = b"TID"+bytes([tag])
            struct.pack_into(order+"3I",raw,4,136,128,1)
            struct.pack_into(order+"3I2H",raw,68,2,2,0,1,1)
            struct.pack_into(order+"II",raw,88,16,128)
            raw[100:104] = b"DXT1" if order=="<" else b"1TXD"
            info = {}
            self.assertEqual(tid(bytes(raw),level=1,info=info).size,(1,1))
            self.assertEqual(info["levels"],2)
            with self.assertRaises(ValueError):
                tid(bytes(raw[:-1]))

    def test_grid_and_placement(self):
        row = [25,1.,2.,3.,0.,0.,0.,1.,9.,9.,9.,12,0,0,0,"enemy012"]
        encoded = sheet(row)
        placement, = locators(encoded)
        self.assertEqual(placement["number_"],12)
        self.assertEqual(placement["position_"],dict(x=1,y=2,z=3))
        self.assertEqual(placement["original"],row)
        with self.assertRaises(ValueError):
            list(grid(encoded[:-1]))
        row[7] = 2.
        with self.assertRaises(ValueError):
            list(locators(sheet(row)))

    def test_dlc_card(self):
        raw = b"<title:A>\r\n<type:B>\n<id:1><ver:2><comment:C>"
        rows = list(dlc_text(raw))
        self.assertEqual([r["text"] for r in rows],["A","B","1","2","C"])
        with self.assertRaises(ValueError):
            list(dlc_text(raw+b"X"))

    def test_player_attachment_ranges(self):
        source = SimpleNamespace(viir_links={
            (0,100):[(1,10,((0,0),(0,90))),(11,20,((0,91),(0,92)))],
            (1,200):[(11,20,((3,123),))]})
        with patch("viir_people.mesh",side_effect=lambda s,i,path:path+".mdlx"):
            self.assertEqual(pieces(source,1,0,100)[0]["socket"],"R_hand")
            self.assertEqual([p["socket"] for p in pieces(source,14,0,100)],["L_hand","R_hand"])
            self.assertEqual(pieces(source,14,1,200)[0]["socket"],"LOC_A03")
            self.assertFalse(pieces(source,30,1,200))
        self.assertEqual(qualified(59,"MODEL/CHARA/C023/Texture/001/mask"),
                         "MODEL_L/CHARA/C023/TEXTURE/001/mask")

    def test_bind_pre_rotation(self):
        names = b"a\0b\0"
        raw = bytearray(44+len(names)+2*192)
        raw[44:48] = names
        for i in range(2):
            struct.pack_into("<7f",raw,48+i*64,0,0,0,1,i,0,0)
            struct.pack_into("<Ih",raw,48+i*64+40,2*i,i-1)
            transform = np.eye(4,dtype="<f4")
            if not i:
                transform[:2,:2] = [[0,-1],[1,0]]
            pos = 48+128+i*64
            raw[pos:pos+64] = transform.T.tobytes()
        rig = hierarchy(raw,len(names),0,2,bind=True)
        np.testing.assert_allclose(rig["rest"][1,:3,3],[0,1,0])
        struct.pack_into("<h",raw,48+64+44,1)
        with self.assertRaises(ValueError):
            hierarchy(raw,len(names),0,2)

    def test_motion_axes_and_ranges(self):
        mats = spherical(np.asarray([[0,.5,.25],[.5,0,.25]]))
        np.testing.assert_allclose(mats[0]@[1,0,0],[0,1,0],atol=1e-6)
        np.testing.assert_allclose(mats[1]@[1,0,0],[0,0,-1],atol=1e-6)
        for n in (2,1800,1801,3601,65535):
            spans = list(sections(n))
            self.assertTrue(all(2<=q-p<=1800 for p,q in spans))
            self.assertEqual([k for p,q in spans for k in range(p,q)],list(range(n)))

    def test_mpk_tracks(self):
        body = b"".join(bytes(4) if j==6 else struct.pack("<IHHf",2,3,4,0.) for j in range(10))*3
        channels = tracks(body,["root"],(0,len(body),3,0,3))
        self.assertEqual(channels["root"]["matrix"].shape,(3,3,3))
        with self.assertRaises(ValueError):
            tracks(body,["root"],(0,len(body)-1,3,0,3))
        raw = bytearray(68)
        rig = dict(bones=["LOC_CUR"],parents=[-1])
        self.assertTrue(compatible(raw,1,0,68,rig,np.ones((1,3))))
        rig["bones"] = ["head"]
        self.assertFalse(compatible(raw,1,0,68,rig,np.ones((1,3))))


if __name__=="__main__":
    unittest.main()
