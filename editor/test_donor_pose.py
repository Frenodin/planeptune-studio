"""Checks for the animation player stream, without game assets."""
import base64
from copy import deepcopy
import unittest

import numpy as np

from donor_pose import _entry, _interval, _array, animate
from import_motion import packed


def encode(data,kind):
    return base64.b64encode(np.asarray(data,kind).tobytes()).decode("ascii")


def model(rigid=False,offset=0):
    mesh=dict(positions=packed(np.eye(3)),normals=packed(np.eye(3)),uv=packed(np.ones((3,2))),
              parts=[dict(texture="body",indices=encode([0,1,2],"<i4"),sourcePart="body",
                          sourceMaps=[dict(path="face")])])
    if not rigid:
        bind=np.broadcast_to(np.eye(4),(3,4,4)).copy()
        bind[-1,0,3]=offset
        mesh["sourceRig"]=dict(parents=[-1,0,1],paths=["","arm","arm/hand"],
            influences=4,joints=encode([[2,0,0,0]]*3,"<u2"),weights=encode([[255,0,0,0]]*3,"u1"),
            positions=packed(np.zeros((3,3))),rotations=packed(np.tile([0,0,0,1],(3,1))),
            scales=packed(np.ones((3,3))),inverseBinds=packed(bind))
    return mesh


def action(frames=2):
    return dict(frames=frames,step=.05,boneCount=3,changed=[1],
                positions=packed(np.column_stack((np.arange(frames)+2,np.zeros((frames,2))))),
                rotations=packed(np.tile([0,0,0,1],(frames,1))),scales=packed(np.ones((frames,3))))


class PlayerStream(unittest.TestCase):
    def test_static_frame_and_animated_parts_keep_separate_inverse_binds(self):
        scene=animate(dict(meshes=[model(True),model(),model(offset=-2)]),action(),"Door",0)
        geom,=scene["meshes"]
        self.assertNotIn("sourceRig",geom)
        self.assertEqual(len(geom["parts"]),3)
        self.assertEqual(geom["parts"][-1]["sourceMaps"],[dict(path="face")])
        self.assertEqual(_array(geom["parts"][-1]["indices"],3,"<i4").tolist(),[[6,7,8]])
        np.testing.assert_array_equal(_array(geom["positions"],3)[:,0],[1,0,0,3,2,2,1,0,0])
        clip=scene["animation"]["imported"]
        self.assertEqual((clip["bones"],clip["frames"],clip["influences"]),(3,2,4))
        np.testing.assert_array_equal(_array(clip["matrices"],12)[:,3],[0,2,0,0,3,1])

    def test_precise_weights_and_one_frame_do_not_manufacture_motion(self):
        part=model()
        rig=part["sourceRig"]
        rig["weightsFloat"]=packed(np.tile([.25,.75,0,0],(3,1)))
        scene=animate(dict(meshes=[part]),action(1),"Still",0)
        self.assertNotIn("animation",scene)
        np.testing.assert_allclose(_array(scene["meshes"][0]["positions"],3)[:,0],[1.5,.5,.5])

    def test_last_frame_of_long_clip_and_palette_limits(self):
        self.assertEqual(_interval(3601,10,3600),(3599,3601))
        a,b=_interval(1400,1024,1305)
        self.assertTrue(a<=1305<b and (b-a)*1024<=464400)
        scene=animate(dict(meshes=[model()]),action(3610),"Long",3602)
        self.assertIn("3601–3610",scene["animation"]["controller"])
        self.assertEqual(scene["animation"]["imported"]["frames"],10)
        with self.assertRaises(ValueError):
            _interval(3600,1025,0)

    def test_reject_unbound_and_incompatible_selections(self):
        first=model()
        second=deepcopy(first)
        second["sourceRig"]["paths"][1]="foot"
        for pairs in ([model(True)],[first,second]):
            with self.assertRaises(ValueError):
                animate(dict(meshes=pairs),action(),"Mismatch",0)
        with self.assertRaises(ValueError):
            animate(dict(meshes=[first]),dict(coordinates="UE4",skeleton="Other",frames=2,step=.1),"Bad",0)
        for key,value in (("parents",[-1,2,1]),("joints",encode([[3,0,0,0]]*3,"<u2")),
                          ("weights",encode([[0,0,0,0]]*3,"u1"))):
            scene=model()
            scene["sourceRig"][key]=value
            with self.assertRaises(ValueError):
                animate(dict(meshes=[scene]),action(),"Bad",0)

    def test_source_reference_is_a_bounded_catalog_entry(self):
        good=dict(archive="file.pak",name="unity/4/0/-13/Mesh/mesh.mesh",index=4)
        self.assertEqual(_entry(good),("file.pak",good["name"],4))
        for bad in (dict(index=True),dict(index=-1),dict(name="..\\escape"),dict(name="C:/a"),
                    dict(archive="/abs"),dict(name="\0"),dict(command="other")):
            with self.assertRaises(ValueError):
                _entry({**good,**bad})
