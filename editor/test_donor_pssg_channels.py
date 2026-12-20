"""Synthetic PS3 animation library and locator preview. No CPK required."""
import base64
import struct
from types import SimpleNamespace
import unittest
import numpy as np
import donor_pssg_channels as cg
from ps3_mesh import tree


def i(n):return struct.pack(">I",n)


def string(s):
    b=s.encode("ascii")
    return i(len(b))+b


def floats(*args):return struct.pack(f">{len(args)}f",*args)


def locator():
    schema={"PSSGDATABASE":[],"ROOTNODE":["id"],"NODE":[],"TRANSFORM":[],
            "ANIMATION":["channelCount","constantChannelCount","constantChannelStartTime","constantChannelEndTime"],
            "ANIMATIONCHANNEL":["timeBlock","valueBlock"],"ANIMATIONCHANNELDATABLOCK":["keyCount","keyType"],
            "CHANNELREF":["channel","targetName"],"CONSTANTCHANNEL":["value"]}
    tags={tag:j for j,tag in enumerate(schema,1)}
    attrs={key:j for j,key in enumerate((v for keys in schema.values() for v in keys),1)}
    def node(tag,meta,b=b""):
        fields=b""
        for key,value in meta.items():
            raw=string(value) if isinstance(value,str) else i(value) if isinstance(value,int) else value
            fields+=i(attrs[key])+i(len(raw))+raw
        return i(tags[tag])+i(4+len(fields)+len(b))+i(len(fields))+fields+b
    header=i(len(attrs))+i(len(tags))
    for tag,keys in schema.items():
        header+=i(tags[tag])+string(tag)+i(len(keys))
        for key in keys:header+=i(attrs[key])+string(key)
    reference=node("CHANNELREF",dict(channel="#move",targetName="marker"))
    constant=node("CONSTANTCHANNEL",dict(keyType="Scale",targetName="marker",value=floats(1,1,1,99)))
    animated=node("ANIMATION",dict(id="walk",channelCount=1,constantChannelCount=1,
                  constantChannelStartTime=floats(0.),constantChannelEndTime=floats(1.)),reference+constant)
    times=node("ANIMATIONCHANNELDATABLOCK",dict(id="time",keyType="Time",keyCount=2),bytes(12)+floats(0,1))
    keys=node("ANIMATIONCHANNELDATABLOCK",dict(id="keys",keyType="Translation",keyCount=2),
              bytes(12)+floats(0,0,0,3,4,0))
    channel=node("ANIMATIONCHANNEL",dict(id="move",valueBlock="#keys",timeBlock="#time"))
    transform=node("TRANSFORM",{},np.eye(4,dtype=">f4").tobytes())
    root=node("ROOTNODE",dict(id="scene"),node("NODE",dict(id="marker"),transform))
    payload=header+node("PSSGDATABASE",{},root+animated+channel+times+keys)
    return b"PSSG"+i(len(payload))+payload


def source():
    raw=locator()
    key="3D/World/0001/Locator.PSSG"
    source=SimpleNamespace(game=14,archives={"object":SimpleNamespace(name="object.cpk")},
        table=lambda _:{key:(7,19,0,len(raw),len(raw))},read=lambda *_:raw)
    return source,"object.cpk",key+"#7",19


class PssgMotionTests(unittest.TestCase):
    def test_candidate_uses_the_cpk_row_suffix(self):
        for name in ("3D/Unit/0001_d/Model.PSSG#7","3D/Unit/1001/0001/model41.PSSG#15",
                     "3D/Dungeon/0500/0018/Model01.PSSG","3D/Battle/1100/Model03.PSSG"):
            self.assertTrue(cg.candidate(name))
        for name in ("3D/Dungeon/0500/0002/Model01.PSSG","3D/Unit/0001/Tex.PSSG#4",
                     "3D/Weapon/w_0001/Model.PSSG#1"):
            self.assertFalse(cg.candidate(name))

    def test_real_graph_offsets_and_held_constant(self):
        raw=locator()
        offsets={}
        data=tree(raw,locations=offsets)
        self.assertEqual(len(data["ANIMATION"]),1)
        doc=cg.describe(*source())
        self.assertEqual((doc["members"],doc["frames"],doc["tracks"]),(["walk"],25,1))
        movement,scale=doc["channels"]
        self.assertEqual(movement["axis"],1)
        self.assertEqual(raw[movement["offset"]:movement["offset"]+24],floats(0,0,0,3,4,0))
        self.assertEqual(raw[scale["offset"]:scale["offset"]+16],floats(1,1,1,99))
        values=np.frombuffer(base64.b64decode(movement["values"]),"<f4").reshape(-1,3)
        np.testing.assert_allclose(values[12],[1.5,2.,0.])
        self.assertEqual(scale["components"],3)
        self.assertEqual(len(base64.b64decode(scale["keys"])),16)

    def test_marker_follows_original_translation(self):
        src,arc,key,ident=source()
        doc=cg.describe(src,arc,key,ident)
        result=cg.model(src,arc,doc["model"],ident)
        self.assertTrue(result["nodeOnly"])
        self.assertIn("marker",result["meshes"][0]["parts"][0]["sourcePart"])
        clip=result["animation"]["imported"]
        poses=np.frombuffer(base64.b64decode(clip["matrices"]),"<f4").reshape(25,2,3,4)
        np.testing.assert_allclose(poses[-1,1,:,3],[3,4,0])
        np.testing.assert_array_equal(poses[0,0],np.eye(4)[:3])

    def test_quaternion_antipodes_and_parent_inheritance(self):
        track=cg.Track("a","Rotation",np.array([0.,1.]),np.array([[0,0,0,1],[0,0,0,-1]]),0,0)
        times=np.array([0.,.5,1.])
        np.testing.assert_array_equal(track.sample(times),np.tile([0.,0.,0.,1.],(3,1)))
        parent=np.eye(4)
        parent[1,3]=2.
        child=np.eye(4)
        child[0,3]=1.
        pose=cg._world({"a":(None,parent),"b":("a",child)},{"a":{"Rotation":track}},times,["b"])[0]
        np.testing.assert_array_equal(pose[:,:3,3],np.tile([1.,2.,0.],(3,1)))

    def test_bad_index_and_malformed_take(self):
        src,arc,key,ident=source()
        with self.assertRaises(ValueError):cg.describe(src,arc,key,7)
        with self.assertRaises(ValueError):cg.describe(src,arc,key,ident,"missing")
        for suffix in ("@motion/1.pssg","@motion/-1.pssg","@motion/0.pssg/extra"):
            with self.assertRaises(ValueError):cg.model(src,arc,key+suffix,ident)


if __name__=="__main__":
    unittest.main()
