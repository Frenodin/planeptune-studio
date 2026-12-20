"""Synthetic CAT, LDS, Noire texture and motion tests with no game dependency."""
import io
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
import numpy as np
from PIL import Image
import donor_legacy_anm as anm
import donor_legacy_model as legacy
import donor_legacy_noire as noire
import donor_legacy_tmd as tmd


def section(node,track,samples,uv=False):
    stride=71 if uv else 92
    at=28+stride*4
    raw=bytearray(at+8)
    raw[:8]=b"UVAnm   " if uv else b"NodeAnm "
    struct.pack_into("<III",raw,16,1,2,node)
    struct.pack_into("<I",raw,28,1<<track)
    struct.pack_into("<II",raw,28+4*(4+7*track),0,1)
    for i,arr in enumerate(([0.,1.],samples)):
        struct.pack_into("<I",raw,at+4*i,len(raw)-12)
        raw.extend(struct.pack("<III",len(arr),0,0))
        raw.extend(np.array(arr,"<f4").tobytes())
    struct.pack_into("<I",raw,8,len(raw))
    return raw


def motion():
    header=b"AnmName "+struct.pack("<I",44)+bytes(32)
    return bytearray(header+section(0,0,[0,0,0,1,2,3])+section(0,0,[0,.5],True)+bytes(4))


def skeleton():
    nodes=bytearray(20+196*2)
    struct.pack_into("<I",nodes,12,2)
    for j in (0,1):
        p=196*j
        struct.pack_into("<ii",nodes,p+72,1 if not j else -1,-1)
        struct.pack_into("<3f",nodes,p+128,1,1,1)
        struct.pack_into("<16f",nodes,p+152,*np.eye(4).ravel())
    return {"Node":nodes}


class NoireTests(unittest.TestCase):
    def test_animation_inherits_and_samples_uv(self):
        channels,uv=anm.read(motion())
        times=np.array([0.,.5,1.])
        joints=np.array([[0,1,0,0],[1,1,1,1]])
        weights=np.array([[.25,.75,0,0],[1.,0,0,0]])
        skin,ids=anm._skin(skeleton(),channels,times,joints,weights)
        np.testing.assert_array_equal(skin[1,ids[0,0],:,3],[.5,1.,1.5])
        np.testing.assert_array_equal(skin[2,ids[1,0],:,3],[1.,2.,3.])
        np.testing.assert_array_equal(anm._sample(uv[0][0],times)[:,0],[0.,.25,.5])

    def test_pose_matrix_orientation_and_pivot(self):
        data=np.zeros(18)
        data[5]=90
        data[12:15]=[2,1,1]
        data[15]=1
        pose=anm._local(data,{},np.array([0.]))
        np.testing.assert_allclose(pose[0,:3,3],[0,2,0],atol=1.e-6)
        np.testing.assert_allclose(pose[0,:3,0],[0,2,0],atol=1.e-6)

    def test_bad_motion_table_and_cyclic_node(self):
        raw=motion()
        with self.assertRaises(ValueError):anm.read(raw[:-30])
        struct.pack_into("<I",raw,44+28+4*5,9)
        with self.assertRaises(ValueError):anm.read(raw)
        t=skeleton()
        struct.pack_into("<i",t["Node"],72,0)
        with self.assertRaises(ValueError):anm._hierarchy(t)

    def test_mdl_texture_level_and_bounds(self):
        data=bytearray(92)
        struct.pack_into("<4I",data,76,0x12001000,16,4,4)
        data.extend(struct.pack("<HHI",0xf800,0,0))
        data.extend(struct.pack("<HHI",0x7e0,0,0))
        info={}
        im=noire.texture(bytes(data),1,info)
        self.assertEqual((im.size,im.getpixel((1,1))[:3],info["levels"]),((2,2),(0,255,0),2))
        with self.assertRaises(ValueError):noire.texture(bytes(data),2)

    def test_indexed_link_keeps_parent_identity(self):
        a,b="sample.pck","sample.pck/a.mdl#2"
        src=SimpleNamespace(game=11,index=lambda:iter([(77,b,a,128,64,0)]))
        ref=legacy.link(11,a,b,77,5)
        for arc,ident in (("other.pck",77),(a,2)):
            with self.assertRaises(ValueError):legacy.image(src,arc,ref["path"],ident)


class TmdTests(unittest.TestCase):
    def test_groups_by_name_and_occurrence(self):
        labels=["UI","ALT","ALT","INSERT","UI","ALT","ALT"]
        count=len(labels)
        start=16*count
        data=struct.pack("<4I",16,1,64,0)*count+struct.pack("<4I",count,0,32,0)
        data+=b"".join(k.encode().ljust(32,b"\0") for k in labels)
        pairs=[(0,0),(0,1),(0,2),(1,0),(1,1),(1,2),(1,3)]
        members={pair:(i*16,16) for i,pair in enumerate(pairs)}
        members[11,0]=(start,len(data)-start)
        f=io.BytesIO(data)
        for i in range(3):self.assertEqual(tmd._cat_group(f,members,i,1),i+1)

    def test_aliased_dds_offsets(self):
        packet=io.BytesIO()
        Image.new("RGBA",(4,4),(27,80,170,255)).save(packet,"DDS")
        dds=packet.getvalue()
        data=struct.pack("<5I",20,2,len(dds)+20,0,0)+dds
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"page.lds"
            path.write_bytes(data)
            bank=tmd._Atlas(path,0,len(data),"page")
            self.assertEqual(bank.slots[0],bank.slots[1])
            self.assertEqual(bank.read(1).getpixel((0,0)),(27,80,170,255))
            with self.assertRaises(ValueError):bank.read(2)

    def test_tmd0_layout_and_command_bounds(self):
        raw=bytearray(480)
        w=[0]*40
        w[12:14]=[160,3]
        w[18:26]=[176,1,376,1,384,1,3,400]
        w[27],w[30]=456,452
        struct.pack_into("<3H",raw,160,0x2000,0x3000,0x1000)
        struct.pack_into("<II",raw,376,1,0)
        struct.pack_into("<3H",raw,384,0,1,2)
        for j,(x,y) in enumerate(((0,0),(100,0),(0,100))):
            struct.pack_into("<3fIhh",raw,400+20*j,x,y,0,0,x*10,-y*10)
        n,f,parts,materials=tmd._draws(raw,w,False)
        view=tmd._geometry(raw,w,False,n,f)
        self.assertEqual(materials[0][1],(0,))
        np.testing.assert_array_equal(parts[0],[[0,1,2]])
        np.testing.assert_array_equal(view["vertices"],[[0,0,0],[1,0,0],[0,1,0]])
        self.assertEqual(view["uv"][2,1],1-1000/1024)
        struct.pack_into("<H",raw,386,3)
        with self.assertRaises(ValueError):tmd._draws(raw,w,False)

    def test_ninja_lambert_resets_previous_texture(self):
        raw=bytearray(320)
        w=[0]*40
        w[13:15]=[160,176]
        w[18],w[19],w[22]=216,232,248
        w[29:31]=[5,2]
        w[34:40]=[2,2,1,0,1,3]
        struct.pack_into("<5H",raw,160,0x6000,0x3000,0x5001,0x3001,0x1000)
        struct.pack_into("<HH",raw,184,0,1)
        raw[200:204]=b"lamb"
        struct.pack_into("<4I",raw,216,1,0,1,1)
        struct.pack_into("<6H",raw,232,0,1,2,0,2,1)
        _,_,parts,materials=tmd._draws(raw,w,True)
        self.assertEqual(len(parts),2)
        self.assertEqual(materials[0][1],(0,))
        self.assertEqual(materials[1],("lamb",()))
        struct.pack_into("<H",raw,252,65535)
        self.assertEqual(tmd._draws(raw,w,True)[3][0][1],())


if __name__=="__main__":
    unittest.main()
