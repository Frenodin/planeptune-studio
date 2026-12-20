"""Synthetic numeric tracks and source skeletons. No game installation is needed."""
import base64
from types import SimpleNamespace as NS
import unittest

import numpy as np

from test_donor_unity_motion import rows
from donor_unity_motion_names import _id, binding_name
from donor_unity_rig import _human, generic
from donor_unity_sample import _clip
from donor_unity_skin import Armature, _avatar_tree, _weights, sampled


def armature():
    local = np.asarray([[0,0,0,0,0,0,1,1,1,1],[0,1,0,0,0,0,1,1,1,1]],float)
    return Armature(["model","arm"],["","arm"],[-1,0],local,[1],None,None)


class UnitySkinTests(unittest.TestCase):
    def test_rigid_and_four_weight_mesh(self):
        joint,q,w = _weights(NS(m_BoneIndices=[[0]],m_BoneWeights=None),[13],1)
        self.assertEqual((joint[0,0],q[0,0],w[0,0]),(13,255,1))
        v = NS(m_BoneIndices=[[1,0,2,3]],m_BoneWeights=[[.25,.25,.25,.25]])
        joint,q,w = _weights(v,[4,3,5,6],1)
        self.assertEqual(q.sum(),255)
        np.testing.assert_allclose(w,.25)
        np.testing.assert_array_equal(joint,[[3,4,5,6]])
        with self.assertRaises(ValueError):
            _weights(v,[1,2],1)

    def test_inverse_bind_uses_mesh_space_and_mirrors_x(self):
        matrix = np.eye(4)
        matrix[0,3] = 4
        bind = NS(**{f"e{i}{j}":matrix[i,j] for i in range(4) for j in range(4)})
        arm = armature()
        inv = arm.bind(NS(m_BindPose=[bind]))
        world = arm.matrices()
        np.testing.assert_allclose((world@inv)[1,:3,3],[-4,1,0])

    def test_optimized_avatar_recovers_collapsed_bones_by_path(self):
        zero = NS(x=0,y=0,z=0)
        q = NS(x=0,y=0,z=0,w=1)
        one = NS(x=1,y=1,z=1)
        root = NS(read=lambda:NS(m_LocalPosition=one,m_LocalRotation=q,m_LocalScale=one))
        paths = ["","arm","arm/hand"]
        ids = list(map(_id,paths))
        skel = NS(m_ID=ids,m_Node=[NS(m_ParentId=i-1) for i in range(len(ids))])
        pose = NS(m_X=[NS(t=zero,q=q,s=one) for _ in ids])
        obj = NS(m_AvatarSkeleton=NS(data=skel),m_DefaultPose=NS(data=pose))
        avatar = NS(read=lambda:NS(m_Avatar=obj,m_TOS=list(zip(ids,paths))))
        result = _avatar_tree("hero",root,avatar,[ids[2],ids[1]])
        self.assertEqual(result.names,["hero","arm","hand"])
        self.assertEqual(result.parents,[-1,0,1])
        self.assertEqual(result.mapping,[2,1])
        np.testing.assert_array_equal(result.local[0,:3],[-1,1,1])
        with self.assertRaises(ValueError):
            _avatar_tree("hero",root,avatar,[2345])
        skel.m_Node[2].m_ParentId = 0
        with self.assertRaises(ValueError):
            _avatar_tree("hero",root,avatar,ids)

    def test_generic_mirrors_position_and_preserves_bind_order(self):
        arm = armature()
        curves = rows(1,[[0,1,0],[1,2,3]])+rows(6,[[0,0,0,1],[0,0,1,0]])
        data = generic(arm,dict(frames=2,step=.5,channels=curves))
        self.assertEqual(data["changed"],[1])
        np.testing.assert_allclose(np.frombuffer(base64.b64decode(data["positions"]),"<f4"),[0,1,0,-1,2,3])
        np.testing.assert_allclose(np.frombuffer(base64.b64decode(data["rotations"]),"<f4"),[0,0,0,1,0,0,-1,0])

    def test_generic_root_curves_are_not_humanoid_muscles(self):
        bindings = [NS(typeID=95,customType=8,attribute=k,path=0) for k in range(7,14)]
        self.assertFalse(_human(bindings))
        self.assertTrue(_human(bindings+[NS(typeID=95,customType=8,attribute=42)]))
        self.assertEqual(binding_name(bindings[-1],{}),"RootQ.w [13]")
        tracks = []
        for binding,component in zip(bindings,([0,2],[0,1],[0,3],[0,0],[0,1],[0,0],[1,0])):
            tracks.append(dict(axis=12,values=base64.b64encode(np.asarray(component,"<f4")).decode(),
                               **vars(binding)))
        data = generic(armature(),dict(channels=tracks,step=.5,frames=2))
        self.assertEqual(data["changed"],[0])
        np.testing.assert_allclose(np.frombuffer(base64.b64decode(data["positions"]),"<f4"),[0,0,0,-2,1,3])
        np.testing.assert_allclose(np.frombuffer(base64.b64decode(data["rotations"]),"<f4"),[0,0,0,1,0,-1,0,0])

    def test_legacy_euler_and_missing_joint(self):
        data = dict(frames=1,step=.5,channels=rows(2,[[0,90,0]]))
        result = generic(armature(),data)
        q = np.frombuffer(base64.b64decode(result["rotations"]),"<f4")
        np.testing.assert_allclose(q,[0,-np.sqrt(.5),0,np.sqrt(.5)],atol=1.e-6)
        data["channels"] = rows(1,[[0,1,0]],ident=12345)
        with self.assertRaises(ValueError):
            generic(armature(),data)

    def test_sampler_packs_only_changed_bones(self):
        arm = armature()
        poses = np.tile(arm.local,(4,1,1))
        poses[1,0,0] = 2.
        result = sampled(arm,poses,.5,"Generic")
        self.assertEqual((result["changed"],result["frames"],result["seconds"]),([0],4,1.5))
        self.assertEqual(len(base64.b64decode(result["positions"])),48)
        poses[2,1,1] = np.nan
        with self.assertRaises(ValueError):
            sampled(arm,poses,.5,"Generic")

    def test_sampler_strips_events_scripts_and_refuses_pointer_tracks(self):
        binding = dict(script={"m_FileID":1,"m_PathID":2})
        raw = dict(m_PPtrCurves=[],m_ClipBindingConstant=dict(pptrCurveMapping=[],genericBindings=[binding]),
                   m_Name="sample",m_Events=[{"functionName":"unused"}])
        obj = NS(read_typetree=lambda:raw)
        result = _clip(obj)
        self.assertFalse(result["m_Events"])
        self.assertEqual(binding["script"],{"m_FileID":0,"m_PathID":0})
        raw["m_PPtrCurves"] = [1]
        with self.assertRaises(ValueError):
            _clip(obj)
