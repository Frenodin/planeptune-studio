"""Synthetic fixtures for the GDAT adapter. No proprietary files are required."""
import struct
import unittest
from unittest.mock import patch
import numpy as np
from virtual_stars import VirtualStars,inflate
from virtual_stars_data import camera_rows,directory,lines,scene_rows
from virtual_stars_gear import available,select
from virtual_stars_layout import placed,collision_flags
from virtual_stars_motion import compatible,selections


def scene(single=False):
    a,b,c = 0x3493fe2c,0xbee9e9f8,0x85a5edd2
    params = [(a,0x4a520b85,"1,2,3"),(a,0xfec53bea,"0,0,0,1"),(a,0x43980710,"2,1,1")]
    if not single:
        params += [(b,0x8dd99f32,"2"),(b,0x31cac3b,"2,1,2,3,7,8,9"),
                   (b,0x3415e80,"2,0,0,0,1,0,0,1,0"),(b,0x5a2c64a,"2,2,1,1,2,3,4")]
    params += [(c,0x652ee026,"1100"),(c,0x5b147c81,"13"),(c,0x30c70793,"0")]
    raw = struct.pack("<3I",110,0x78ee6cef,len(params))
    for k,(owner,field,value) in enumerate(params,1):
        raw += struct.pack("<6I",0x56fc5da0,k,1,owner,field,len(value))+value.encode()
    label = b"mobj013_001_1100_000_U"
    return raw+struct.pack("<I",len(label))+label


class StarsExtended(unittest.TestCase):
    def test_uncompressed_bilz(self):
        raw = b"\0xet"+bytes(124)+b"BILZ"+struct.pack(">3I",3,3,0)+b"abc"
        self.assertEqual(inflate(raw,b"tex",3),b"abc")
        for bad in (raw[:-1],raw+b"x",raw[:143]+b"\x04abc"):
            with self.assertRaises(ValueError):
                inflate(bad,b"tex",3)

    def test_resolve_checks_both_local_and_global_ordinals(self):
        s = object.__new__(VirtualStars)
        s.archives,s.labels,s.starts = {4:"A"},{(4,0):"a.dds"},{4:21}
        s.registered = {4}
        s.tables = {4:("A",[(0,1,"tex",20,42,37)])}
        self.assertEqual(s.resolve("A","004/a.dds#0",21,("tex",)),(4,0,None))
        for a,b,i in (("B","004/a.dds#0",21),("A","004/a.dds#0",22),("A","004/b.dds#0",21)):
            with self.assertRaises(ValueError):
                s.resolve(a,b,i,("tex",))

    def test_duplicated_key_does_not_choose_a_neighbour(self):
        s = object.__new__(VirtualStars)
        s.archives,s.lookup = {1:"A"},{}
        s.tables = {1:("A",[(0,1,"tex",1,11,0)]*2+[(0,1,"mdl",1,11,0)])}
        self.assertIsNone(s.find(1,"tex",11))
        self.assertEqual(s.find(1,"mdl",11),2)

    def test_scene_single_and_repeated_transform(self):
        raw = scene()
        (name,mats), = placed(raw)
        self.assertEqual(name,"MODEL/MAP/1100/MOBJ_013/model")
        np.testing.assert_array_equal(mats[:,:3,3],[[1,2,3],[7,8,9]])
        np.testing.assert_array_equal(mats[1,:3,:3],np.diag([-2,-3,4]))
        self.assertEqual(next(placed(scene(True)))[1].shape,(1,4,4))
        rows = list(scene_rows(raw))
        self.assertEqual(len(rows),10)
        self.assertIn("mobj013_001_1100_000_U",rows[0]["text"])

    def test_scene_must_match_root_and_object(self):
        raw = scene()
        for bad in (raw.replace(b"1,2,3,7",b"1,2,4,7"),raw.replace(b"mobj013",b"mobj014"),
                    raw.replace(b"0,0,1,0",b"0,0,2,0"),raw[:43],raw[:25]):
            with self.assertRaises(ValueError):
                list(placed(bad))

    def test_collision_preset_identity(self):
        def preset(name,flag):
            return struct.pack("<6I",0x86608bff,0,0,0,0,len(name))+name+struct.pack("<III",0,flag,2)
        header = struct.pack("<4I",110,0x150964aa,3,2)
        first = preset(b"col_ground",6147)
        raw = header+first+preset(b"col_camera",2)
        self.assertEqual(collision_flags(raw),{b"col_ground":6147,b"col_camera":2})
        for bad in (raw[:-1],header+first*2):
            with self.assertRaises(ValueError):
                collision_flags(bad)

    def test_camera_fields(self):
        raw = bytearray()
        for joint in range(-2,52):
            for axis in range(10):
                if axis==6:
                    raw.extend(bytes(4))
                elif (joint,axis)==(1,0):
                    raw.extend(struct.pack("<IHHff",3,2,8,40,30))
                else:
                    raw.extend(struct.pack("<IHHf",2,2,4,joint+axis))
        rows = list(camera_rows(raw,0,len(raw),52,2,4,"Motion"))
        self.assertEqual(rows[1]["key"],"4.1")
        self.assertIn("FOVY   30",rows[1]["fields"])
        self.assertIn("EYE   4, 5, 6",rows[0]["fields"])
        with self.assertRaises(ValueError):
            list(camera_rows(raw,0,len(raw)-1,52,2,4,"Motion"))

    def test_mpk_bounds_and_mixed_duet(self):
        raw = struct.pack("<4I",2,16,83,91)+struct.pack("<BH",1,2)+bytes(64)+struct.pack("<II",6,240)
        n,h,end,spans = directory(raw)
        self.assertEqual((n,h,end,spans),(1,16,83,[(91,91,6,2)]))
        self.assertEqual(list(selections(1,100,["actor","duet"],spans,n)),[])
        with self.assertRaises(ValueError):
            directory(raw[:-1])

    def test_clip_key_identifies_archive_and_member(self):
        rows = list(selections(2,34,["actor","Idle/01"],[(10,30,61,2)],2))
        self.assertEqual(rows,[("002-00034-001-Idle_01",(10,30,61,0,61))])

    def test_motion_rig_rejects_mismatched_non_socket(self):
        raw = bytes(8)+struct.pack("<7f",1,0,0,0,0,0,1)
        model = dict(bones=["root"],positions=np.zeros((1,3)),parents=[-1],actor=100,original=["root"])
        self.assertFalse(compatible(raw,1,0,len(raw),model))
        self.assertTrue(compatible(raw,1,0,len(raw),dict(model,original=["LOC_01"])))

    def test_equipment_respects_owner_and_motion_identity(self):
        form = dict(mesh="body",archive=4)
        profile = dict(playerId=8,forms=dict(normal=form))
        entry = dict(role="costume",mesh="alternate",archive=1,id=4,title="outfit",modelId=127,
                     owner=8,pieces=[],face="head",faceArchive=4)
        with patch("virtual_stars_gear.items",return_value={4:entry,5:dict(entry,id=5,owner=9)}):
            self.assertEqual(list(available(None,profile,"normal")),[entry])
            with self.assertRaises(ValueError):
                select(None,profile,dict(slot="normal",costume=5))
            select(None,profile,dict(slot="normal",costume=4))
        self.assertEqual((form["motionMesh"],form["mesh"],form["faceArchive"]),("body","alternate",4))

    def test_subtitle_commas_and_offsets(self):
        values = list(lines(b"\xef\xbb\xbfheader\r\n50,100,first, second\r\n","SUB"))
        self.assertEqual(values[1]["offset"],11)
        self.assertEqual(values[1]["text"],"first, second")
        with self.assertRaises(ValueError):
            list(lines(b"title\n2,x,text","SUB"))
