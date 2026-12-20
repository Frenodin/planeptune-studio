"""Unity AnimationClip charts for Game Maker, Riders, the Switch games and Super RPG."""
import base64

import numpy as np

from donor_gbin import require
from donor_unity_motion_legacy import raw_curves, sample
from donor_unity_motion_names import binding_name, names
from donor_unity_motion_storage import Storage


def _floats(array):
    return base64.b64encode(np.asarray(array,dtype="<f4").tobytes()).decode("ascii")


def _rows(track,label,axis,offset,keys,values,storage,**meta):
    require(keys.ndim==2 and values.ndim==2 and keys.shape[1]==values.shape[1]+1
            and 0<len(keys) and 0<len(values), "Unity animation keys")
    if axis==2:
        require(values.shape[1]==3, "Unity Euler channels")
        for j in range(3):
            yield _row(track,label,axis+j,offset,keys[:,[0,j+1]],values[:,j:j+1],storage,**meta)
    else:
        yield _row(track,label,axis,offset,keys,values,storage,**meta)


def _row(track,name,axis,offset,keys,values,storage,**meta):
    return dict(track=track,name=name,axis=axis,offset=int(offset),components=values.shape[1],
                keyStride=keys.shape[1],variation=float(np.max(np.ptp(values,axis=0))),
                values=_floats(values),keys=_floats(keys),storage=storage,**meta)


def dimensions(binding):
    if binding.typeID==4:
        return {1:(1,3),2:(6,4),3:(5,3),4:(2,3)}.get(binding.attribute,(12,1))
    return 12,1


def _bindings(catalog,obj,clip,bindings,times):
    muscle = clip.m_MuscleClip
    storage = Storage(obj,muscle.m_Clip.data,times)
    paths = names(catalog,obj,bindings)
    pos = 0
    for i,binding in enumerate(bindings):
        label = binding_name(binding,paths)
        axis,width = dimensions(binding)
        offset,keys,values,mode = storage.range(pos,width)
        yield from _rows(i,label,axis,offset,keys,values,mode,pathID=binding.path,
                         typeID=binding.typeID,attribute=binding.attribute,customType=binding.customType,
                         pointer=bool(binding.isPPtrCurve))
        pos += width
    require(pos==storage.total, "Animation binding coverage")


def _pointer(value):
    return dict(fileID=value.file_id,pathID=str(value.path_id))


def describe_object(catalog,obj,member=None):
    require(obj.type.name=="AnimationClip" and obj.byte_size<=96<<20, "Unity animation")
    clip = obj.read()
    label = clip.m_Name or str(obj.path_id)
    require(member in (None,label), "Unity animation member")
    bindings = clip.m_ClipBindingConstant.genericBindings if clip.m_ClipBindingConstant else []
    raw = list(raw_curves(clip))
    muscle = clip.m_MuscleClip
    rate = clip.m_SampleRate
    start,stop = (muscle.m_StartTime,muscle.m_StopTime) if muscle else (0.,0.)
    if raw and not bindings:
        start = min(0.,min(p.time for _,_,keys in raw for p in keys))
        stop = max(p.time for _,_,keys in raw for p in keys)
    require(0<rate<=1000 and 0<=stop-start<=1800, "Unity animation timing")
    duration = stop-start
    frames = max(1,round(duration*rate)+1)
    if duration>0:
        frames = max(2,frames)
    require(frames<=65536, "Unity animation frames")
    times = np.linspace(start,stop,frames)
    channels = []
    if bindings:
        channels.extend(_bindings(catalog,obj,clip,bindings,times))
    for j,(name,axis,points) in enumerate(raw,len(bindings)):
        keys,values = sample(axis,points,times)
        extra = {} if axis else {"pointers":[_pointer(p.value) for p in points]}
        channels.extend(_rows(j,name,axis or 12,obj.byte_start,keys,values,"Legacy",**extra))
    pointers = clip.m_ClipBindingConstant.pptrCurveMapping if clip.m_ClipBindingConstant else []
    events = [dict(time=e.time,name=e.functionName,data=e.data) for e in clip.m_Events]
    return dict(members=[label],member=label,skeleton="",coordinates="Unity",tracks=len(bindings)+len(raw),
                frames=frames,seconds=duration,step=duration/(frames-1) if frames>1 else 1/rate,
                start=start,sampleRate=rate,events=events,pointers=[_pointer(p) for p in pointers or ()],
                channels=channels,empty=not channels)


def describe(source,archive,name,index,member=None):
    require(name.lower().endswith(".anim"), "AnimationClip selection")
    if source.game==20:
        entry = source.choose(archive,name,index)
        require(entry.kind=="AnimationClip", "AnimationClip row")
        return describe_object(None,source.obj(archive,entry.path_id),member)
    from donor_unity_preview import _select
    catalog,obj = _select(source,archive,name,index)
    return describe_object(catalog,obj,member)
