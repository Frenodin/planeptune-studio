"""Synthetic matrix, directory and TMO tests independent of any game files."""
import base64
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
import numpy as np
import donor_legacy_motion as motion
import donor_legacy_rig as rig


def tmo(channels,*,wide=False,ninja=False,unit=10.,last=2,ids=(7,)):
    """Create one track per supplied (joint, channel) pair."""
    num=len(ids)
    head=bytearray(64)
    head[:4]=b"tmo1" if ninja else b"tmo0"
    if ninja:struct.pack_into("<IIfI",head,4,16,wide,unit,1)
    else:struct.pack_into("<III",head,4,12,wide,1)
    frame=64+4*num
    table=frame+4
    start=table+9*num*12
    data=bytearray(start)
    data[:64]=head
    struct.pack_into("<I",data,20 if ninja else 16,frame)
    struct.pack_into(f"<{num}I",data,64,*ids)
    struct.pack_into("<HH",data,frame,last,num)
    n=0
    for (joint,channel),entries in channels.items():
        struct.pack_into("<III",data,table+12*(9*joint+channel),n,len(entries),0)
        for t,v in entries:data+=struct.pack("<hxxf" if wide else "<hh",t,v)
        n+=len(entries)
    struct.pack_into("<5I",data,40 if ninja else 36,64,num*9,table,n,start)
    return data


def package(rows,*,outer=True):
    data=bytearray(36+72*len(rows))
    data[:10]=b"acttmo_pkg"
    struct.pack_into("<I",data,32,len(rows))
    for j,(label,raw) in enumerate(rows):
        struct.pack_into("<64sII",data,36+72*j,label.encode("ascii"),len(data),len(raw))
        data+=raw
    if outer:return package([("test",data)],outer=False)
    data[:10]=b"actmng_pkg"
    return data


def source(game,file,name,size):
    return SimpleNamespace(game=game,path=lambda a:file,index=lambda:iter([(77,name,name,size,0,0)]))


def unpack(s):
    return np.frombuffer(base64.b64decode(s),"<f4")


class TrackTests(unittest.TestCase):
    def test_packed_channels_and_negative_lead(self):
        raw=tmo({(0,0):[(-2,-20),(2,20)],(0,5):[(0,16384)],(0,7):[(1,50)]})
        clip=motion.Clip(raw)
        xyz=clip.pose(0)
        np.testing.assert_array_equal(xyz[:,0],[0.,1.,2.])
        np.testing.assert_allclose(xyz[:,5],90.,atol=.01)
        np.testing.assert_allclose(xyz[0,6:],[1.,.5,1.])
        rows=list(motion._curves(clip))
        self.assertEqual([x["axis"] for x in rows],[12,4,12])
        self.assertEqual(rows[1]["keyStride"],2)
        np.testing.assert_allclose(unpack(rows[0]["keys"]),[-2/60,-2,2/60,2])

    def test_ninja_units_and_vector_graph(self):
        channels={(0,i):[(0,0),(2,1000*(i+1))] for i in range(3)}
        clip=motion.Clip(tmo(channels,ninja=True,unit=1000.))
        rows=list(motion._curves(clip))
        self.assertEqual((len(rows),rows[0]["axis"],rows[0]["keyStride"]),(1,1,4))
        np.testing.assert_allclose(unpack(rows[0]["values"]).reshape(3,3)[1],[.5,1.,1.5])
        self.assertEqual(len(set(rows[0]["offsets"])),3)

    def test_invalid_key_index_and_order(self):
        raw=tmo({(0,0):[(1,1),(0,0)]})
        with self.assertRaises(ValueError):motion.Clip(raw).pose(0)
        struct.pack_into("<I",raw,72,100000)
        with self.assertRaises(ValueError):motion.Clip(raw)
        with self.assertRaises(ValueError):motion.Clip(tmo({},ninja=True))

    def test_package_identity_empty_slots_and_paired_labels(self):
        empty=tmo({},ninja=True)
        a=tmo({(0,0):[(0,0),(2,1)]},ninja=True)
        b=tmo({(0,0):[(0,0),(2,2)]},ninja=True,ids=(8,))
        packet=package([("missing",empty),("body",a),("body_hd",b)])
        with tempfile.TemporaryDirectory() as tmp:
            name="mot/act000.tactpkg"
            p=Path(tmp)/"source.pkg"
            p.write_bytes(packet)
            src=source(10,p,name,len(packet))
            self.assertEqual(motion.motion_files(src),{(name,77)})
            clip,entries,title,index=motion._select(src,name,name,77,"2")
            self.assertEqual((title,index),("002   body_hd",2))
            self.assertEqual(len(entries),2)
            result=rig._related(src,name,name,77,clip,title,entries)
            self.assertEqual((result[""].ids,result["_hd"].ids),((7,),(8,)))
            with self.assertRaises(ValueError):motion._select(src,name,name,77,"0")
            with self.assertRaises(ValueError):motion.model(src,name,name+"@motion/2x.tmo",77)
            with self.assertRaises(ValueError):motion._select(src,name,name,1,None)

    def test_packet_size_guard(self):
        b=package([("one",tmo({(0,0):[(0,0)]},ninja=True))])
        struct.pack_into("<I",b,36+68,len(b))
        with self.assertRaises(ValueError):list(motion._members(None,"a.tactpkg","a.tactpkg",b))

    def test_graph_uses_held_visibility(self):
        raw=struct.pack("<fIII",6,2,1,0)+bytes([1,1,1,0,0,0,0,1,0,1,0,1])
        visible=motion.Visibility(raw)
        first,second=visible.curves()
        np.testing.assert_array_equal(unpack(first["values"]),[1,1,1,0,0,0])
        np.testing.assert_allclose(unpack(first["keys"]),[0,1,2/60,1,3/60,0,5/60,0])
        self.assertEqual(second["offset"],22)
        with self.assertRaises(ValueError):motion.Visibility(raw[:-1]+b"\x07")


class SkinTests(unittest.TestCase):
    def test_weapon_parent_chain_must_match_body(self):
        body=motion.Clip(tmo({(1,2):[(0,10),(2,20)]},ids=(11,22,33)))
        prop=motion.Clip(tmo({(1,2):[(0,10),(2,20)],(2,5):[(0,50)]},ids=(11,22,44)))
        actor=rig.Rig("actor","body",1,body.ids)
        weapon=rig.Rig("gear","weapon",2,(44,))
        self.assertEqual(rig._weapon_socket(body,prop,actor,weapon),22)
        roles=list(rig._indices([rig.Part(actor),rig.Part(weapon,socket=22)],
                                prop,{"":body,"_wp00":prop}))
        self.assertEqual(roles[0][1],{0:0,1:1,2:2})
        self.assertEqual(roles[1][1],{0:2})
        other=motion.Clip(tmo({(1,2):[(0,10),(2,30)]},ids=(11,22,44)))
        self.assertIsNone(rig._weapon_socket(body,other,actor,weapon))

    def test_costume_selection_keeps_source_character(self):
        from unittest.mock import patch
        src=SimpleNamespace(game=9,_legacy_cat_forms={"n20":dict(mesh="n20Cos02_00.cat",head="head")})
        base=rig.Rig("n20Cos02_00.cat","base",1,(1,2))
        full=rig.Rig("n20Cos00_00.cat","alt",2,(1,2,3))
        table={base.archive:[base],full.archive:[full],"head":[]}
        with patch.object(rig,"_rigs",side_effect=lambda s,a:table[a]):
            self.assertEqual(rig._actor(src,"n20",full)[0].rig,full)
            self.assertEqual(rig._actor(src,"n20",base)[0].rig,base)
            self.assertEqual(rig._actor(src,"n20")[0].rig,base)

    def test_parent_rotation_inherited_with_bind_pivot(self):
        clip=motion.Clip(tmo({(0,5):[(0,0),(2,np.pi/2)]},wide=True))
        bind=np.tile(np.eye(4),(2,1,1))
        bind[:,0,3]=[1,2]
        identity=np.broadcast_to(np.eye(4),(3,4,4))
        pose=bind,np.linalg.inv(bind),[-1,0]
        skin=rig._skin(pose,clip,{0:0},identity,1.)
        self.assertIs(skin[1],skin[0])
        np.testing.assert_allclose(skin[1][-1]@[2.,0,0,1],[1,1,0,1],atol=1.e-6)
        np.testing.assert_allclose(skin[0][0],np.eye(4))

    def test_hair_follows_translated_head(self):
        clip=motion.Clip(tmo({(0,5):[(0,0),(2,np.pi/2)]},wide=True))
        identity=np.broadcast_to(np.eye(4),(3,4,4))
        head=identity.copy()
        head[:,0,3]=2.
        pose=np.eye(4)[None],np.eye(4)[None],[-1]
        skin=rig._skin(pose,clip,{0:0},identity,1.,(np.array([0.,3,0]),head))
        np.testing.assert_allclose(skin[0][-1]@[1.,3,0,1],[2,4,0,1],atol=1.e-6)

    def test_conflicting_local_joint_palettes(self):
        b=bytearray(420)
        w=[0]*40
        w[12:14]=[0,7]
        w[16:18]=[32,2]
        w[20:24]=[300,2,320,2]
        struct.pack_into("<7H",b,0,0x2000,0x4000,0x3000,0x1000,0x2000,0x4001,0x3001)
        struct.pack_into("<2I",b,32,1,0)
        struct.pack_into("<2I",b,164,1,1)
        struct.pack_into("<4I",b,300,1,0,1,1)
        struct.pack_into("<6H",b,320,0,1,2,0,1,2)
        weights=np.zeros((3,4))
        weights[:,0]=1.
        refs,(order,draws)=rig._palettes(b,w,np.zeros((3,4),int),weights,2)
        np.testing.assert_array_equal(order,[0,1,2,0,1,2])
        np.testing.assert_array_equal(refs[:,0],[0,0,0,1,1,1])
        np.testing.assert_array_equal(draws[0],[[0,1,2],[3,4,5]])

    def test_ninja_preserves_tail_weights(self):
        w=[0]*52
        w[1]=0xb59f0000
        w[10]=208
        w[42:44]=[208,336]
        w[46:48]=[2,2]
        w[23]=384
        w[39]=1
        raw=bytearray(440)
        struct.pack_into("<52I",raw,0,*w)
        raw[:4]=b"tmd0"
        raw[208:336]=np.tile(np.eye(4,dtype="<f4"),(2,1,1)).tobytes()
        struct.pack_into("<I12xi",raw,336,7,-1)
        struct.pack_into("<I12xi",raw,360,8,0)
        raw[396:400]=bytes([63,16,16,16])
        raw[404:412]=bytes([36,36,36,36,1,1,1,1])
        name="mdl/tmd/test.tmd2"
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source.tmd2"
            p.write_bytes(raw)
            src=source(10,p,name,len(raw))
            obj=rig.Rig(name,name,77,(7,8))
            _,_,_,refs,weights,_=rig._bind(src,obj)
            np.testing.assert_array_equal(refs,[[0]*4+[1]*4])
            np.testing.assert_allclose(weights.sum(1),[1])
            self.assertAlmostEqual(weights[0,4],36./255.)


if __name__=="__main__":
    unittest.main()
