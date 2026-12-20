"""Compose 4GO montage segment times while preserving every source clip and key."""
import math

import numpy as np

from donor_gbin import require
from donor_ue_core import native, read_package, reference
from donor_ue_motion import Channel, Clip, curves, interpolate, rich_values, sequence
from editor_text import tr


def _segments(source,props):
    tracks = props["SlotAnimTracks"]["SlotAnimationTrack"]
    require(len(tracks)==1, "Montage slot")
    track = tracks[0]
    items = track["AnimTrack"]["AnimTrack"]["AnimSegments"]["AnimSegment"]
    duration = props.get("SequenceLength",0)
    require(0<len(items)<=128 and 0<duration<=180, "Montage duration")
    at = 0.
    for i,desc in enumerate(items,1):
        value = desc["AnimReference"]
        path = reference(source,value)
        require(path, "Montage sequence reference")
        start = desc["StartPos"]
        first,last = desc["AnimStartTime"],desc["AnimEndTime"]
        rate,loops = desc["AnimPlayRate"],desc["LoopingCount"]
        require(0<rate<=10 and 1<=loops<=10000 and first>=0 and last>=0
                and abs(start-at)<1.e-4, "Montage segment")
        valid = last>first
        if valid:
            at = start+(last-first)*loops/rate
        else:
            # Several assets contain a trailing empty or reversed editor marker.
            require(i==len(items) and abs(start-duration)<1.e-4, "Montage empty range")
        label = f"{i:02} · {value.rsplit('.',1)[-1]} [{first:.6g}–{last:.6g}]"
        if rate!=1:
            label += f" ×{rate:.4g}"
        if loops>1:
            label += f" ×{loops}"
        if not valid:
            label += tr(" (пустой диапазон)"," (empty range)")
        yield dict(member=label,path=path,index=source.rows[path][0],slot=track.get("SlotName",""),
                   source=value,start=start,segmentStart=first,segmentEnd=last,rate=rate,loops=loops,valid=valid)
    require(abs(at-duration)<1.e-4, "Montage timing")


def _compose(name,segments,clips,duration):
    active = [s for s in segments if s["valid"]]
    require(active, "Montage without segments")
    first = clips[active[0]["path"]]
    if len(active)==1 and active[0]["segmentStart"]==0 and active[0]["loops"]==1 and active[0]["rate"]==1:
        if abs(first.seconds-duration)<1.e-5:
            return Clip(name,first.skeleton,duration,first.frames,list(first.channels),first.stepped),False
    rate = max(s["rate"]/clips[s["path"]].step for s in active)
    frames = max(2,round(rate*duration)+1)
    skeleton = first.skeleton
    require(frames<=12000 and len(skeleton.names)*frames<=1000000, "Montage frame count")
    times = np.linspace(0,duration,frames,dtype=float)
    channels = {}
    next_curve = len(skeleton.names)
    for i,segment in enumerate(active):
        clip = clips[segment["path"]]
        start = segment["start"]
        end = active[i+1]["start"] if i+1<len(active) else duration
        mask = (times>=start)&(times<end if i+1<len(active) else times<=duration)
        begin = segment["segmentStart"]
        length = segment["segmentEnd"]-begin
        elapsed = (times[mask]-start)*segment["rate"]
        # Keep all loops in the timing model, including microsecond hold loops.
        t = begin+(np.remainder(elapsed,length) if segment["loops"]>1 else elapsed)
        if i+1==len(active):
            t[-1] = segment["segmentEnd"]
        for channel in clip.channels:
            axis = channel.axis
            key = channel.name,axis
            if key not in channels:
                values = np.empty((frames,channel.values.shape[1]),dtype="<f4")
                if axis==12:
                    values[:] = 0
                    track = next_curve
                    next_curve += 1
                else:
                    track = channel.track
                    values[:] = skeleton.rest(track,axis)
                channels[key] = Channel(track,channel.name,axis,channel.offset,None,values)
            if axis==12:
                sampled = rich_values(channel.rich,t)
            else:
                sampled = interpolate(channel.keys,t,axis,clip.stepped)
            channels[key].values[mask] = sampled
    for channel in channels.values():
        channel.keys = np.column_stack((times,channel.values))
    return Clip(name,skeleton,duration,frames,list(channels.values())),True


def montage(source,pkg,obj,member):
    props,p = native(pkg,obj)
    segments = list(_segments(source,props))
    members = [obj.name]+[s["member"] for s in segments]
    current = obj.name if member is None else member
    require(current in members, "Montage member")
    def load(item):
        sub = read_package(source,item["path"])
        exports = [o for o in sub.exports if o.kind=="AnimSequence" and o.name==item["source"].rsplit(".",1)[-1]]
        require(len(exports)==1, "Montage sequence")
        clip = sequence(source,sub,exports[0])
        require(clip.skeleton.path==props["Skeleton"], "Montage skeleton")
        return clip
    if current!=obj.name:
        item = segments[members.index(current)-1]
        clip = load(item)
        result = clip.describe(members,current)
        result.update(segment=item,derived=False)
    else:
        clips = {}
        for item in segments:
            path = item["path"]
            if path not in clips:
                clips[path] = load(item)
            require(item["segmentEnd"]<=clips[path].seconds+1.e-4, "Montage source timing")
        clip,derived = _compose(obj.name,segments,clips,props["SequenceLength"])
        raw = props.get("RawCurveData",{}).get("RawCurveTracks",{})
        start = max(c.track for c in clip.channels)+1
        times = np.linspace(0,clip.seconds,clip.frames,dtype=float)
        clip.channels.extend(curves(pkg,raw,obj.offset,p,start,times))
        result = clip.describe(members,current)
        result["derived"] = derived
    result.update(segments=segments,montageSeconds=props["SequenceLength"])
    return result
