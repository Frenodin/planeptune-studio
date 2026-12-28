"""Small independent fixtures. No game installation, Unity or donor files required."""
import struct
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
from rebirth import Install,Record
from rebirth_tid import texture
from rebirth_hero import table,unique
from rebirth_ism import parse
from rebirth_motion import face,motion
from battle import move_slot


class RebirthTests(unittest.TestCase):
    def test_equipment_skin_requires_checked_reader(self):
        from donor_static import rigid
        header=struct.pack("<4s12xII8xIIIIIIII",b"ISM2",64,4,33,64,3,64,11,64,50,64)
        with self.assertRaisesRegex(ValueError,"static layout"):
            rigid(header)
        with self.assertRaisesRegex(ValueError,"equipment layout"):
            rigid(header,equipment=True,collision=True)
        with self.assertRaisesRegex(ValueError,"offset"):
            rigid(header,equipment=True)
        with patch("rebirth_ism.parse",return_value={"checked":True}) as checked:
            self.assertTrue(rigid(header,equipment=True)["checked"])
            checked.assert_called_once_with(header,equipment=True,vii=False)

    def test_vii_source_spines_and_manual_remapping(self):
        from donor_motion import channel_lookup
        bones = ["spine_00", "spine_01", "spine_02"]
        source = ["spine_01", "spine_02", "spine_03"]
        mesh = dict(bones=bones, sourceBones=source, parents=[-1, 0, 1])
        channels = {"spine_03": 3, "spine_02": 2, "spine_01": 1}
        self.assertEqual(channel_lookup(mesh, bones, channels), dict(zip(bones, [1, 2, 3])))
        self.assertEqual(channel_lookup(mesh, bones, {"spine_02": 2}), {"spine_01": 2})
        mesh["boneMap"] = {}
        self.assertEqual(channel_lookup(mesh, bones[::-1], channels), dict(zip(bones, [3, 2, 1])))
        with self.assertRaisesRegex(ValueError, "ambiguous tracks"):
            channel_lookup(mesh, bones, dict(channels, spine_00=4))
        del mesh["sourceBones"]
        del mesh["boneMap"]
        self.assertEqual(channel_lookup(mesh, bones, {"spine_02": 2}), {"spine_02": 2})

    def test_explicit_dlc(self):
        inst=object.__new__(Install)
        a,b=[Record(f,0,"body",4,4,308) for f in ("data/main.pac","DLC/01.pac")]
        inst.entries={"body":[b,a]}
        self.assertEqual(inst.choose("BODY"),a)
        self.assertEqual(inst.choose("body",b.archive),b)
        inst.entries["body"].append(a)
        with self.assertRaises(ValueError):inst.choose("body")

    def test_untrusted_path(self):
        inst=object.__new__(Install)
        with tempfile.TemporaryDirectory() as work:
            inst.root=Path(work).resolve()
            with self.assertRaises(ValueError):inst.run("index",inst.root.parent)

    def test_ism_offsets(self):
        data=bytearray(40)
        data[:4]=b"ISM2"
        struct.pack_into("<II",data,16,len(data),0xffffffff)
        with self.assertRaises(ValueError):parse(data)

    def test_gbnl_ambiguity(self):
        with self.assertRaises(ValueError):unique([1,1])
        with self.assertRaises(ValueError):table(b"GBNL"+bytes(60),292)

    def test_tid_argb(self):
        for kind in (0x82, 0x92):
            data=bytearray(136)
            struct.pack_into("<4sIII",data,0,b"TID"+bytes([kind]),len(data),128,1)
            struct.pack_into("<IIIHH",data,68,2,1,32,0,1)
            struct.pack_into("<II",data,88,8,128)
            data[128:]=bytes([0,255,255,255,128,10,20,30])
            image=texture(bytes(data))
            self.assertEqual(image.getpixel((0,0)),(255,255,255,0))
            self.assertEqual(image.getpixel((1,0)),(10,20,30,128))
            with self.assertRaises(ValueError):texture(bytes(data[:-1]))
            struct.pack_into("<H",data,82,2)
            with self.assertRaises(ValueError):texture(bytes(data))

    def test_tid_header_size_dxt(self):
        for kind,w,h,codec,length in [(0x94,64,32,b"DXT5",2048),(0x84,16,32,b"DXT1",256)]:
            data=bytearray(128+length)
            struct.pack_into("<4sIII",data,0,b"TID"+bytes([kind]),128,128,1)
            struct.pack_into("<IIIHH",data,68,w,h,0,1,1)
            struct.pack_into("<II",data,88,length,128)
            data[100:104]=codec
            self.assertEqual(texture(bytes(data)).size,(w,h))
            with self.assertRaises(ValueError):texture(bytes(data[:-1]))
            struct.pack_into("<I",data,88,length-1)
            with self.assertRaises(ValueError):texture(bytes(data[:-1]))
            struct.pack_into("<I",data,88,length)
            struct.pack_into("<I",data,4,129)
            with self.assertRaises(ValueError):texture(bytes(data))

    def test_attachment_mip_tail(self):
        from megadimension import tid
        for kind,decode in ((0x9c,texture),(0x9c,tid),(0x98,tid)):
            for length in (128+32+8,128+32+7,128+32+8*4):
                data=bytearray(128+length)
                struct.pack_into("<4sIII",data,0,b"TID"+bytes([kind]),len(data),128,1)
                struct.pack_into("<IIIHH",data,68,16,16,0,1,2)
                struct.pack_into("<II",data,88,length,128)
                data[100:104]=b"DXT1"
                if length==168:
                    self.assertEqual(decode(bytes(data)).size,(16,16))
                else:
                    with self.assertRaises(ValueError):decode(bytes(data))

    def test_tid_dimensions(self):
        data=bytearray(132)
        data[:4]=b"TID\x90"
        struct.pack_into("<III",data,4,132,128,1)
        struct.pack_into("<III",data,68,1,1,32)
        struct.pack_into("<II",data,88,4,128)
        data[128:]=bytes([10,20,30,40])
        self.assertEqual(texture(bytes(data)).getpixel((0,0)),(10,20,30,40))
        struct.pack_into("<I",data,68,0xffffffff)
        with self.assertRaises(ValueError):texture(bytes(data))

    def test_anm_truncated_layer(self):
        data=struct.pack(">fIII",1.3,0,0,1)+b"face.tid".ljust(32,b"\0")
        self.assertEqual(face(data)["layers"],["face.tid"])
        with self.assertRaises(ValueError):face(data[:-1])

    def test_cl3_range(self):
        data=struct.pack("<4s4I",b"CL3L",0,3,2,64)+bytes(44)
        data+=b"FILE_COLLECTION".ljust(32,b"\0")+struct.pack("<III",1,100,224)+bytes(116)
        with self.assertRaises(ValueError):motion(data)

    def test_busy_slot(self):
        with tempfile.TemporaryDirectory() as work,patch("battle.WORK",Path(work)),patch("battle.time.sleep"):
            busy=PermissionError()
            busy.winerror=5
            with patch.object(Path,"rename",side_effect=[busy,None]) as rename:
                move_slot(Path(work)/"src",Path(work)/"dst")
                self.assertEqual(rename.call_count,2)

