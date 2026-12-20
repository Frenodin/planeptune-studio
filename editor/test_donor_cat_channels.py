"""Synthetic CAT material, lip curve, and named directory records."""
import base64
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
from donor_action_data import _directory_rows
from donor_cat_channels import _attach,_material,_lips
from donor_legacy_motion import describe,motion_files


def material():
    # The file allocated three material slots. Only 0 and 2 have keys.
    head=struct.pack("<fHH",2,3,1)
    return head+b"".join(struct.pack("<Ifff",i,t,-t,v) for i,t,v in
                         [(0,0.,0.),(2,.25,1.),(0,.5,1.),(2,.75,.5)])+bytes(32)


def sound(channels,align):
    header=struct.pack("<4sI8sIHHIIHH4sI",b"RRRR",48,b"WAVEfmt ",16,1,
                       channels,120,120,align,8,b"data",4)
    return header+bytes([0,5,10,0])


class CatTests(unittest.TestCase):
    def test_sparse_layers_follow_the_material_index(self):
        ids,values,declared,loop=_material(material())
        self.assertEqual((ids,declared,loop),([0,2],3,1))
        mesh=dict(parts=[dict(sourcePart=f"TMD0 [{i}]") for i in [2,0,1]])
        imported=dict(frames=2,bones=3)
        _attach(dict(animation=dict(imported=imported),meshes=[mesh]),ids,values,loop)
        packed=np.frombuffer(base64.b64decode(imported["materialValues"]),"<f4").reshape(2,3,3)
        np.testing.assert_array_equal(packed[1],[[.75,-.75,.5],[.5,-.5,1.],[0,0,1.]])
        self.assertEqual(imported["materialTracks"],3)
        self.assertTrue(imported["materialLoop"])

    def test_bad_material_payloads(self):
        raw=bytearray(material())
        for size in (-1,-8):
            with self.assertRaises(ValueError):_material(raw[:size])
        raw[-1]=1
        with self.assertRaises(ValueError):_material(raw)
        raw[-1]=0
        struct.pack_into("<f",raw,12,float("nan"))
        with self.assertRaises(ValueError):_material(raw)
        raw=bytearray(material())
        struct.pack_into("<I",raw,8+16*3,1)
        with self.assertRaises(ValueError):_material(raw)

    def test_independent_draw_fades_preserve_index_order(self):
        # A pair of independently skinned triangles shares a material.
        raw=bytearray(200)
        struct.pack_into("<II",raw,48,160,4)
        struct.pack_into("<I",raw,68,2)
        struct.pack_into("<III",raw,76,1,168,2)
        struct.pack_into("<4H",raw,160,0x4000,0x3000,0x4001,0x3001)
        struct.pack_into("<4I",raw,168,1,0,1,1)
        tris=struct.pack("<6I",0,1,2,3,4,5)
        mesh=dict(parts=[dict(sourcePart="TMD0 [0]",indices=base64.b64encode(tris).decode("ascii"))])
        imported=dict(frames=2,bones=2)
        scene=dict(animation=dict(imported=imported),meshes=[mesh])
        with patch("donor_legacy_tmd._load",return_value=(raw,None)):
            _attach(scene,[0,1],_material(material())[1],0,object(),"a.cat","a.cat/data#0")
        self.assertEqual(len(mesh["parts"]),2)
        self.assertEqual(b"".join(base64.b64decode(p["indices"]) for p in mesh["parts"]),tris)
        self.assertEqual(imported["materialTracks"],2)

    def test_lip_banks_and_index_identity(self):
        for channels,align in ((1,1),(2,0)):
            values,count=_lips(sound(channels,align))
            self.assertEqual((values.tolist(),count),([0,5,10,0],channels))
        with self.assertRaises(ValueError):_lips(sound(2,1))
        with self.assertRaises(ValueError):_lips(sound(1,1)[:-1])
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"source.bin"
            file.write_bytes(sound(1,1))
            arc="adv/lipsync_mp.cat"
            path=arc+"/9#1"
            src=SimpleNamespace(game=9,path=lambda a:file,index=lambda:iter([(3,path,arc,48,0,0)]))
            self.assertEqual(motion_files(src),{(arc,3)})
            graph=describe(src,arc,path,3)
            self.assertIsNone(graph["model"])
            self.assertEqual((graph["frames"],graph["step"],graph["tracks"]),(4,1/120,1))
            with self.assertRaises(ValueError):describe(src,arc,path,2)

    def test_extra_notes_follow_all_names(self):
        raw=struct.pack("<4I32s32s64s64s",2,0,32,64,b"TEX",b"EFFECT",b"-",b"0 3D 4")
        source=SimpleNamespace(_structured_paths={"a.cat":["a.cat/texture#0","a.cat/9#0","a.cat/11#0"]})
        a,b=_directory_rows(raw,100,"a.cat",source)
        self.assertEqual((a["text"],b["text"],b["link"]),("TEX","EFFECT","a.cat/9#0"))
        self.assertEqual(b["offset"],148)
        self.assertIn("0 3D 4",b["fields"])
        self.assertIn("244",b["fields"])


if __name__=="__main__":
    unittest.main()
