"""Synthetic UE4 tracks, montage timing and WPF-space pose evaluation."""
import unittest
from types import SimpleNamespace as NS

import numpy as np

from donor_ue_model import _binary, _rig
from donor_ue_motion import Channel, Clip, Skeleton, _tracks, interpolate, rich_values
from donor_ue_pose import Player, sample_pose
from donor_ue_timeline import _compose, _segments


def skeleton():
    return Skeleton("/Game/M.M",("root","child"),(-1,0),
                    np.asarray([[0,0,0,1,0,0,0,1,1,1],[0,0,0,1,100,0,0,1,1,1]],"<f4"),128)


def clip():
    keys = np.asarray([[0,0,0,0],[1,100,200,300]],"<f4")
    track = Channel(0,"root",1,100,keys,keys[:,1:])
    return Clip("sample",skeleton(),1.,2,[track])


def mesh():
    rest = skeleton()
    item = NS(bones=rest.names,parents=rest.parents,pose=rest.pose,skeleton=rest.path,
              joints=np.array([[0,1,0,0],[1,0,0,0]]),weights=np.array([[128,127,0,0],[255,0,0,0]]))
    return dict(positions=_binary([[0,0,0],[1,0,1]],"<f4"),normals=_binary([[0,1,0],[0,1,0]],"<f4"),
                sourceRig=_rig(item))


class UEMotionTests(unittest.TestCase):
    def test_positions_scales_quaternion_and_key_stride(self):
        times = np.arange(3,dtype=float)
        data = np.asarray([[1,2,3],[0,0,0],[0,0,1],[0,0,0],[1,2,3]],"<f4").tobytes()
        offsets = np.array([[0,1,12,3,48,1]])
        tracks = list(_tracks(skeleton(),[1],times,False,offsets,data,16,False))
        self.assertEqual([(t.name,t.axis,t.offset,t.payload()["keyStride"]) for t in tracks],
                         [("child",1,16,4),("child",6,28,5),("child",5,64,4)])
        np.testing.assert_array_equal(tracks[1].values[:,3],[1,0,1])
        np.testing.assert_array_equal(tracks[2].values[-1],[1,2,3])
        for bad in (data[:-1],data+bytes(4)):
            with self.assertRaises(ValueError):
                list(_tracks(skeleton(),[1],times,False,offsets,bad,16,False))

    def test_variable_keys_and_step_interpolation(self):
        data = np.asarray([[0,0,0],[3,6,9]],"<f4").tobytes()+bytes([0,3,85,85])+bytes(12)
        args = skeleton(),[1],np.arange(4,dtype=float)
        offsets = np.array([[0,2,28,1]])
        curve,_ = _tracks(*args,False,offsets,data,48,True)
        np.testing.assert_allclose(curve.values[1],[1,2,3])
        curve,_ = _tracks(*args,True,offsets,data,48,True)
        np.testing.assert_array_equal(curve.values[2],[0,0,0])
        with self.assertRaises(ValueError):
            list(_tracks(*args,False,offsets,data[:25]+bytes([2])+data[26:],48,True))

    def test_quaternion_short_arc(self):
        keys = np.array([[0,0,0,0,1],[1,0,0,0,-1.]])
        sampled = interpolate(keys,np.array([0.,.5,1.]),6)
        np.testing.assert_allclose(np.linalg.norm(sampled,axis=1),[1,1,1])
        self.assertEqual(sampled[1,3],1.)

    def test_rich_curve_uses_tangent_slope_and_clamped_ends(self):
        keys = np.asarray([[2,1,0,0,0,0,0,2,0],[2,1,0,1,1,0,0,0,0]],float)
        values = rich_values(keys,np.array([-.25,0,.5,1,2.]))
        np.testing.assert_allclose(values[:,0],[0,0,.75,1,1])
        keys[0,2] = 1
        with self.assertRaises(ValueError):
            rich_values(keys,np.array([0]))

    def test_montage_keeps_terminal_marker_and_checks_real_timing(self):
        def seg(t0,start,end,loops):
            return dict(AnimReference="/Game/A.A",AnimStartTime=start,AnimEndTime=end,
                        AnimPlayRate=1.,LoopingCount=loops,StartPos=t0)
        items = [seg(0.,0.,.00001,10000),seg(.1,.6,.2,1)]
        source = NS(rows={"A.uasset":(2,)})
        track = {"AnimTrack":{"AnimTrack":{"AnimSegments":{"AnimSegment":items}}}}
        props = {"SequenceLength":.1,"SlotAnimTracks":{"SlotAnimationTrack":[track]}}
        sections = list(_segments(source,props))
        self.assertEqual([x["valid"] for x in sections],[True,False])
        self.assertEqual(sections[0]["loops"],10000)
        items[1]["StartPos"] = .2
        with self.assertRaises(ValueError):
            list(_segments(source,props))

    def test_montage_samples_trimmed_clips_instead_of_joining_raw_frames(self):
        settings = dict(path="A",segmentStart=.25,segmentEnd=.75,rate=.5,loops=1,valid=True)
        sections = [dict(settings,start=0.),dict(settings,start=1.)]
        composed,derived = _compose("mix",sections,{"A":clip()},2.)
        self.assertTrue(derived)
        np.testing.assert_allclose(composed.channels[0].values[:,0],[25,75])

    def test_mesh_pose_is_local_and_maps_centimetres_to_wpf_metres(self):
        m = mesh()
        data = clip().describe(["sample"],"sample")
        player = Player(m,data)
        pos,n = player.sample(0)
        np.testing.assert_allclose(pos,[[0,0,0],[1,0,1]])
        pos2,n2 = player.sample(1)
        np.testing.assert_allclose(pos2,[[1,3,2],[2,3,3]])
        np.testing.assert_allclose(n,n2)
        with self.assertRaises(ValueError):
            player.sample(2)
        data["skeleton"] = "/Game/U.U"
        with self.assertRaises(ValueError):
            sample_pose(m,data,0)

    def test_bind_rotation_is_inverted_before_skinning(self):
        m = mesh()
        angle = np.sqrt(.5)
        keys = np.asarray([[0,0,0,angle,angle],[1,0,0,angle,angle]],"<f4")
        motion = clip()
        motion.channels = [Channel(1,"child",6,0,keys,keys[:,1:])]
        pos,_ = sample_pose(m,motion.describe(["sample"],"sample"),0)
        np.testing.assert_allclose(pos[1],[0,0,0],atol=1.e-6)
        m["sourceRig"]["weights"] = _binary([[255,1,0,0],[255,0,0,0]],"u1")
        with self.assertRaises(ValueError):
            Player(m,motion.describe(["sample"],"sample"))
