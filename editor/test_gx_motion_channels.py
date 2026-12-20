"""Synthetic Gx motion charts. No game files or proprietary decoders."""
import base64
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from gx_motion_channels import channels,clip_names,describe,members,sections,skeleton
from virtual_stars_data import directory


def package(frames=5,bones=3,*,actual=None):
    if actual is None:
        actual=bones
    body=bytearray(struct.pack("<II",frames,(actual+2)*frames*10))
    for track in range(actual+2):
        for axis in range(10):
            if axis==6:
                body+=bytes(4)
                continue
            if track==2 and axis in (0,3,7):
                body+=struct.pack("<IHH",frames+1,frames,8)
                for k in range(frames):
                    body+=struct.pack("<f",axis+k*.25)
            else:
                body+=struct.pack("<IHHf",2,frames,4,track*10+axis)
    rig=bytearray(34+33*bones)
    struct.pack_into("<BH",rig,0,1,bones+1)
    for k in range(bones):
        struct.pack_into("<H",rig,4+k*3,k)
    return struct.pack("<4I",2,16,16+len(rig),16+len(rig)+len(body))+rig+body


def sheet(words):
    pos=12+8*len(words)
    head=struct.pack(">3I",1,len(words),1)
    body=b""
    for word in words:
        length=(len(word)+4)//4
        head+=struct.pack(">II",pos,length)
        body+=word.encode().ljust(length*4,b"\0")
        pos+=4*length
    return head+body


def source(raw):
    return SimpleNamespace(game=12,groups={},table=lambda i:("gx",[(0,len(raw),"mpk",len(raw),0,1)]),
                           resolve=lambda a,name,index,kinds:(54,0,None),read=lambda i,j,k:raw)


def values(row):
    return np.frombuffer(base64.b64decode(row["values"]),"<f4").reshape(-1,3)


def keys(row):
    return np.frombuffer(base64.b64decode(row["keys"]),"<f4").reshape(-1,row["keyStride"])


class GxCharts(unittest.TestCase):
    def test_selected_member_contains_roots_and_three_vector_channels(self):
        result=describe(source(package()),"gx","test.mpk",0)
        self.assertEqual(result["members"],["001   MPK"])
        self.assertEqual(result["member"],result["members"][0])
        self.assertEqual((result["tracks"],result["frames"],result["coordinates"]),(5,5,"Gx"))
        self.assertAlmostEqual(result["seconds"],5/30)
        rows=result["channels"]
        self.assertEqual(len(rows),15)
        self.assertEqual([x["axis"] for x in rows],[1,7,5]*5)
        self.assertEqual([rows[k]["name"] for k in (0,3,6)],["MPK [-2]","MPK [-1]","MPK [000]"])
        self.assertEqual(keys(rows[0]).shape,(1,4))
        np.testing.assert_array_equal(values(rows[0]),np.tile([0,1,2],(5,1)))
        np.testing.assert_allclose(keys(rows[7])[:,0],np.arange(5)/30)
        np.testing.assert_array_equal(values(rows[7])[:,0],3+np.arange(5)*.25)
        self.assertEqual(rows[7]["variation"],1.)

    def test_native_offsets_and_local_times_after_split(self):
        raw=package()
        span,=directory(raw)[3]
        rows=list(channels(raw,span,2,5,["head","neck","hand"]))
        self.assertEqual(rows[6]["name"],"head")
        np.testing.assert_allclose(keys(rows[6])[:,0],np.arange(3)/30)
        self.assertEqual(rows[6]["offset"],rows[6]["offsets"][0])
        self.assertEqual([struct.unpack_from("<f",raw,p)[0] for p in rows[6]["offsets"]],[.5,21.,22.])
        np.testing.assert_array_equal(values(rows[8])[:,0],[7.5,7.75,8])

    def test_ranges_are_contiguous_and_preserve_every_frame(self):
        for count in (1,3600,3601,65535):
            tracks=514
            length=112*tracks+4*(count-1)*1000
            span=(0,length,count,tracks-2)
            result=list(sections(span))
            self.assertEqual((result[0][0],result[-1][1]),(0,count))
            self.assertTrue(all(b==c for (a,b),(c,d) in zip(result,result[1:])))
            self.assertTrue(all(0<b-a<=3600 for a,b in result))
            choices=dict(members([span],["rest","Run"]))
            self.assertEqual(len(choices),len(result))
            self.assertTrue(all("Run" in label for label in choices))

    def test_duplicate_clip_names_keep_distinct_member_keys(self):
        span,=directory(package())[3]
        choices=dict(members([span,span],["rest","Run","Run"]))
        self.assertEqual(list(choices),["001   Run","002   Run"])

    def test_duet_does_not_inherit_the_wrong_skeleton(self):
        with patch("gx_motion_channels.skeleton") as lookup:
            result=describe(source(package(bones=3,actual=1)),"gx","test.mpk",0)
            lookup.assert_not_called()
        self.assertEqual((result["tracks"],result["skeleton"]),(3,""))

    def test_clip_table_positions_for_props_and_shared_banks(self):
        words=["_Arm_basepose","Spin"]
        for layout,j in ((["csh","mik","mip","mpk","mpk"],4),(["mpk","csh"],0)):
            s=source(package())
            s.game=21
            s.table=lambda i:("gx",[(0,100,t,0,0) for t in layout])
            s.read=lambda *a:sheet(words)
            self.assertEqual(clip_names(s,56,j,1),("Arm",words))
            self.assertFalse(clip_names(s,56,j,2)[1])

    def test_camera_defaults_are_controls_and_parent_links_must_agree(self):
        raw=bytearray(package(bones=43))
        n,h,end,_=directory(raw)
        for k in range(1,n):
            struct.pack_into("<H",raw,h+4+3*k,1)
        struct.pack_into("<f",raw,end-28*n+28,35)
        labels=["jointroot_000","FOVY","ROT_Z","LOOK","EYE"]+[f"EFFECT_{k}" for k in range(38)]
        links=[-1]+[0]*42
        mdl=(labels,links,np.zeros((43,3)))
        with patch("gx_motion_channels.models",return_value=[(52,1)]),patch("gx_motion_channels.model",return_value=mdl):
            s=source(raw)
            s.name=lambda i,j:"camera.nodes"
            s.label=lambda i,j:"camera.nodes"
            self.assertEqual(skeleton(s,52,2,"Camera",raw,n,h,end),(labels,"camera.nodes"))
            links[-1]=1
            self.assertEqual(skeleton(s,52,2,"Camera",raw,n,h,end),([],""))

    def test_bad_key_counts_nonfinite_or_unknown_clip(self):
        raw=package()
        with self.assertRaises(ValueError):
            describe(source(raw),"gx","test.mpk",0,"unknown")
        pos=directory(raw)[3][0][0]
        for offset,fmt,value in ((pos,"<I",999),(pos+8,"<f",float("nan")),(pos+72,"<I",4)):
            broken=bytearray(raw)
            struct.pack_into(fmt,broken,offset,value)
            with self.assertRaises(ValueError):
                describe(source(broken),"gx","test.mpk",0)


if __name__=="__main__":
    unittest.main()
