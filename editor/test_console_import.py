"""Synthetic fixtures covering the portable compiler and the two console profiles."""
import io
import struct
import tempfile
import unittest
from pathlib import Path
import numpy as np
from studio_bundle import compile_form,quaternion
from hero_assets import inspect_bundle
from reverse_ps5 import texture
from svs_switch import payload,directories,Switch,ORIGIN
from PIL import Image
import lz4.block


class ConsoleImport(unittest.TestCase):
    def test_reverse_portrait(self):
        image=bytearray(128+4*8*4)
        struct.pack_into(">4sIII",image,0,b"TID\x91",len(image),128,1)
        struct.pack_into(">II",image,68,8,4)
        struct.pack_into(">II",image,88,128,128)
        image[136:140]=b"\xff\x01\x02\xff"
        im=texture(image)
        self.assertEqual(im.size,(4,4))
        self.assertEqual(im.getpixel((0,0)),(255,1,2,255))
        with self.assertRaises(ValueError):texture(image[:-1])

    def test_reverse_rejects_bad_size(self):
        with self.assertRaises(ValueError):texture(b"TID\x99"+bytes(124))

    def test_nsz_rejects_foreign_title(self):
        with self.assertRaises(ValueError):
            payload(io.BytesIO(struct.pack("<4sIII",b"PFS0",1,16,0)+bytes(40)),64)

    def test_romfs_paths(self):
        def row(p,name):return struct.pack("<IIQQII",p,0,0,3,0,len(name))+name
        self.assertEqual(directories(b"",row(0,b"test"),515),{"test":(512,3)})
        for bad in (row(0,b"../x"),row(0,b"test")*2,row(24,b"test")):
            with self.assertRaises(ValueError):directories(b"",bad,515)

    def test_lz4_boundary(self):
        s=Switch.__new__(Switch)
        packed=lz4.block.compress(b"abcdefgh",store_size=False)
        s.blocks=[(0,0,0,0),(4,4,4099,len(packed))]
        s.keys=[0,4,12]
        self.assertEqual(s.read(io.BytesIO(b"abcd"+packed),2,8,ORIGIN),b"cdabcdef")
        with self.assertRaises(ValueError):s.read(io.BytesIO(),1,12)

    def test_half_turn(self):
        self.assertEqual(quaternion(np.diag([-1,1,-1])),dict(x=0,y=1,z=0,w=0))
        with self.assertRaises(ValueError):quaternion(np.diag([-1,1,1]))

    def test_standalone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            bones=[dict(name="Character1_"+name,parent=i-1,local=np.eye(4).ravel().tolist()) for i,name in enumerate(["Hips","Head"])]
            spec=dict(key="test",vertexCount=3,boneCount=2,bones=bones,parts=[dict(name="paint",count=3)])
            raw=b"".join(np.asarray(x,dtype=t).tobytes() for x,t in zip(
                [np.eye(3),[[0,0,1]]*3,[[0,0],[1,0],[0,1]],np.zeros((3,4)),[[1,0,0,0]]*3,[0,1,2]],
                ["f","f","f","B","f","i"]))
            (root/"test.bin").write_bytes(raw)
            Image.new("RGBA",(7,5),"red").save(root/"test-paint.png")
            def create():
                compile_form(root,spec)
                return (root/"Output/test.bundle").read_bytes()
            first=create()
            report=inspect_bundle(first)[1]
            self.assertEqual(report["models"][0]["bones"],2)
            address=report["models"][0]["address"]
            from import_checks import motion
            self.assertEqual(report["compatibility"][address]["triangles"],1)
            motion(report,address,["Character1_Head"],"normal")
            with self.assertRaises(ValueError):motion(report,address,["Character1_LeftHand"],"normal")
            for pos in (0,36,72,108):
                invalid=raw[:pos]+struct.pack("<f",float("nan"))+raw[pos+4:]
                (root/"test.bin").write_bytes(invalid)
                with self.assertRaises(ValueError):create()
            (root/"test.bin").write_bytes(raw)
            self.assertEqual(first,create())
            (root/"test.bin").write_bytes(raw[:-1])
            with self.assertRaises(ValueError):create()
            bones[0]["parent"]=1
            with self.assertRaises(ValueError):create()
