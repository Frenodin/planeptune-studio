import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from PIL import Image
import numpy as np
from world_project import write_world,read_cell,manifest,describe
from four_world import transform
from virtual_world import key


class World(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        buf=io.BytesIO()
        Image.new("RGB",(4,4),(30,12,255)).save(buf,"PNG")
        self.png=buf.getvalue()
        self.copies=np.array([np.eye(4),np.eye(4)])
        self.copies[1,0,3]=3
        self.v=dict(vertices=np.eye(3),normals=np.eye(3),uv=np.zeros((3,2)),
                    parts={0:np.array([[0,1,2]])},instances=self.copies)

    def save(self,ids=("00","01")):
        data=([("floor",self.v,{0:"stone"})],{"stone":self.png},
              dict(source="mesh",missing=[],skipped=[]))
        return write_world(self.root,13,"4GO","04","00",[(i,data) for i in ids])

    def test_roundtrip(self):
        a=self.save()
        self.assertEqual(self.save(),a)
        self.assertEqual((a["reused"],a["triangles"],a["objects"]),(len(self.png),4,4))
        with zipfile.ZipFile(a["path"]) as z:
            self.assertEqual(manifest(z)["cells"][0]["bounds"],[[0,0,0],[4,1,1]])
        scene=read_cell(a["path"],"01")
        np.testing.assert_array_equal(np.frombuffer(base64.b64decode(scene["meshes"][0]["instances"]),
                                                  "<f4").reshape(-1,4,4),self.copies)
        self.assertEqual(base64.b64decode(scene["textures"]["0"]),self.png)

    def test_invalid_export(self):
        for ids in [("00","00"),("../00",),("22",)]:
            with self.assertRaises(ValueError):self.save(ids)
        self.v["vertices"][0,0]=np.inf
        with self.assertRaises(ValueError):self.save()
        self.assertFalse(list(self.root.iterdir()))

    def test_tampering(self):
        original=self.save()["path"]
        broken=self.root/"bad.svsworld"
        for target in ["cells/00.glb","images/"]:
            with zipfile.ZipFile(original) as a,zipfile.ZipFile(broken,"w") as b:
                for k in a.namelist():b.writestr(k,b"changed" if k.startswith(target) else a.read(k))
            with self.assertRaisesRegex(ValueError,"SHA-256"):read_cell(broken,"00")

    def test_units(self):
        import struct
        a=transform(dict(RelativeLocation=struct.pack("<3f",100,200,300),
                         RelativeRotation=struct.pack("<3f",0,90,0)))
        np.testing.assert_allclose(a@[1,0,0,1],[1,3,3,1])
        self.assertEqual(key("MODEL/MAP/1000/010/collision"),0x97c0da4a)

    def test_collision_layers(self):
        import world_collision as col
        a=self.save()
        self.assertEqual(a["ground"],["generated 2"]*2)
        self.assertEqual(a["camera"],["shared 2"]*2)
        with zipfile.ZipFile(a["path"]) as z:
            self.assertEqual(sum(name.endswith(".svc") for name in z.namelist()),1)
            row=manifest(z)["cells"][0]
            v,f,m=col.read(z,row,"ground")[0]
            np.testing.assert_array_equal(m,self.copies)
            data=z.read(next(name for name in z.namelist() if name.endswith(".svc")))
        for bad in (data[:-1],data+b"x",data[:8]+bytes(12)+data[20:]):
            with self.assertRaises(ValueError):col.unpack(bad)
        self.assertTrue(read_cell(a["path"],"01:camera")["meshes"])
        with self.assertRaises(ValueError):read_cell(a["path"],"00:other")

    def test_collision_filter(self):
        import world_collision as col
        v=self.v["vertices"]
        f=np.array([[0,1,2],[0,0,1]])
        m=np.array([np.eye(4),np.diag([0,1,1,1])])
        data,count,copies=col.pack([col.collider(v,f,m)])
        self.assertEqual((count,copies),(1,1))
        self.assertIsNone(col.pack(col.from_visual([("SkyBox",self.v,{0:"stone"})])))
        with self.assertRaises(ValueError):col.collider(v,np.array([[0,-1,2]]))
        self.assertEqual(col.unpack(data)[0][1].tolist(),[[0,1,2]])

    def test_legacy(self):
        legacy=self.root/"legacy.svsworld"
        with zipfile.ZipFile(self.save()["path"]) as a,zipfile.ZipFile(legacy,"w") as b:
            for k in a.namelist():
                if k.startswith("collision/"):continue
                data=a.read(k)
                if k=="world.json":
                    doc=json.loads(data)
                    for c in doc["cells"]:c.pop("collision")
                    data=json.dumps(doc).encode()
                b.writestr(k,data)
        self.assertEqual(describe(legacy)["ground"],["",""])
        self.assertTrue(read_cell(legacy,"00")["meshes"])
