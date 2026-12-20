"""Synthetic numeric tracks and source skeletons. No game installation is needed."""
import base64
from struct import pack
from types import SimpleNamespace as NS
import unittest

import numpy as np

from donor_unity_motion import _rows, describe_object, dimensions
from donor_unity_motion_legacy import sample
from donor_unity_motion_names import _id, _local_paths, binding_name
from donor_unity_motion_storage import Storage, Stream, _records
def stream():
    def frame(t,*rows):
        return pack("<fI",t,len(rows))+b"".join(pack("<I4f",*r) for r in rows)
    return (frame(-3.e38,(0,0,0,0,1),(1,0,0,0,4))
            +frame(0,(0,1,2,3,1),(1,0,0,0,4))
            +frame(.5,(1,0,0,0,5))+frame(1,(0,0,0,0,7))+frame(float("inf")))


def storage(times):
    words = np.frombuffer(stream(),"<u4")
    dense = np.array([4.,8.,12.],"<f4")
    const = np.array([1.,2.,3.],"<f4")
    raw = b"".join(pack("<I",len(a))+a.tobytes() for a in (words,dense,const))
    blocks = NS(m_StreamedClip=NS(curveCount=2,data=words),
                m_DenseClip=NS(m_CurveCount=1,m_FrameCount=3,m_SampleArray=dense,m_BeginTime=.5,m_SampleRate=2),
                m_ConstantClip=NS(data=const))
    return Storage(NS(byte_start=30,get_raw_data=lambda:raw),blocks,times)


def key(time,value,incoming=0.,outgoing=0.,weight=0):
    return NS(time=time,value=value,inSlope=incoming,outSlope=outgoing,
              weightedMode=weight,inWeight=.25,outWeight=.25)


def rows(axis,data,ident=None):
    raw = np.asarray(data,float)
    return list(_rows(0,"arm",axis,0,np.column_stack((np.arange(len(raw)),raw)),raw,
                      "DenseClip",pathID=_id("arm") if ident is None else ident))


class UnityCurveTests(unittest.TestCase):
    def test_stream_holds_defaults_and_samples_cubic_seconds(self):
        times = np.arange(5)/4
        value = Stream(stream(),2,70,times)
        np.testing.assert_allclose(value.samples[:,0],times**3+2*times**2+3*times+1)
        np.testing.assert_array_equal(value.samples[:,1],[4,4,5,5,5])
        np.testing.assert_allclose(value.keys(0,2),[[0,1,4],[.5,3.125,5],[1,7,5]])
        self.assertGreater(value.offsets[0],70)

    def test_stream_requires_sentinels_and_bounded_keys(self):
        for raw in (stream()[:-1],stream()[48:],stream()[:-8],stream()[:8]+pack("<I",9)+stream()[12:]):
            with self.assertRaises(ValueError):
                _records(raw,2)

    def test_dense_preserves_extra_times_and_constant_keeps_one_key(self):
        data = storage(np.array([0,.5,.75,1,1.5]))
        offset,keys,values,name = data.range(2,1)
        self.assertEqual(name,"DenseClip")
        self.assertGreater(offset,30+len(stream()))
        np.testing.assert_array_equal(keys[:,0],[.5,1,1.5])
        np.testing.assert_array_equal(values[:,0],[4,4,6,8,12])
        _,keys,values,name = data.range(3,3)
        self.assertEqual((name,len(keys),len(values)),("ConstantClip",1,5))
        np.testing.assert_array_equal(values[0],[1,2,3])
        with self.assertRaises(ValueError):
            data.range(2,2)

    def test_legacy_hermite_weighted_and_hold(self):
        times = np.array([0,.5,1.])
        _,values = sample(12,[key(0,0,outgoing=2),key(1,1)],times)
        np.testing.assert_allclose(values[:,0],[0,.75,1])
        _,weighted = sample(12,[key(0,0,outgoing=1,weight=2),key(1,1,incoming=1,weight=1)],times)
        np.testing.assert_allclose(weighted[:,0],[0,.5,1],atol=1.e-6)
        _,held = sample(12,[key(0,0,outgoing=float("inf")),key(1,2)],times)
        np.testing.assert_array_equal(held[:,0],[0,0,2])

    def test_object_reference_keys_switch_without_interpolation(self):
        _,data = sample(0,[key(0,0),key(.4,0)],np.array([.1,.3,.4,.7]))
        np.testing.assert_array_equal(data[:,0],[0,0,1,1])

    def test_euler_channels_and_attribute_widths(self):
        self.assertEqual(dimensions(NS(attribute=2,typeID=4)),(6,4))
        self.assertEqual(dimensions(NS(attribute=2,typeID=95)),(12,1))
        channels = rows(2,[[1,2,3],[4,5,6]])
        self.assertEqual([(t["axis"],t["components"]) for t in channels],[(2,1),(3,1),(4,1)])

    def test_label_fallback_and_known_property(self):
        binding = NS(typeID=114,attribute=_id("Value"),customType=0,path=1234)
        self.assertEqual(binding_name(binding,{}),"#000004D2 · MonoBehaviour · Value")
        self.assertIn("Joint",binding_name(binding,{1234:"Joint"}))
        binding.typeID,binding.customType,binding.attribute = 95,8,17
        self.assertIn("17",binding_name(binding,{}))

    def test_local_hierarchy_and_invalid_cycle(self):
        objects = {}
        for i,name in enumerate(["root","joint","hand"]):
            node = NS(m_GameObject=NS(file_id=0,path_id=i+10),m_Father=NS(file_id=0,path_id=i))
            objects[i+1] = NS(type=NS(name="Transform"),path_id=i+1,read=lambda node=node:node)
            objects[i+10] = NS(type=NS(name="GameObject"),peek_name=lambda name=name:name)
        asset = NS(objects=objects)
        self.assertEqual(_local_paths(asset)[_id("joint/hand")],"joint/hand")
        objects[1].read().m_Father.path_id = 3
        with self.assertRaises(ValueError):
            _local_paths(asset)

    def test_empty_clip_reports_empty_tracks(self):
        clip = NS(m_Name="empty",m_SampleRate=30,m_ClipBindingConstant=None,m_Events=[],
                  m_CompressedRotationCurves=[],m_PPtrCurves=[],m_MuscleClip=NS(m_StartTime=0,m_StopTime=1))
        obj = NS(type=NS(name="AnimationClip"),byte_size=10,read=lambda:clip)
        data = describe_object(None,obj)
        self.assertEqual((data["empty"],data["frames"],data["channels"]),(True,31,[]))
        with self.assertRaises(ValueError):
            describe_object(None,obj,"wrong")
