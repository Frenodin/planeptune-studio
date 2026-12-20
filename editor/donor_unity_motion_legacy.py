"""Legacy Unity animation curves, including weighted and stepped Hermite segments."""
import numpy as np

from donor_gbin import require


def vector(value):
    if hasattr(value,"x"):
        return [value.x,value.y,value.z]+([value.w] if hasattr(value,"w") else [])
    return [float(value)]


def _bezier(t,a,b,c,d):
    v = 1-t
    return v*v*v*a+3*v*v*t*b+3*v*t*t*c+t*t*t*d


def _sample(points,times):
    key_times = np.asarray([p.time for p in points],float)
    values = np.asarray([vector(p.value) for p in points],float)
    require(len(points)>0 and np.isfinite(values).all() and np.isfinite(key_times).all()
            and (np.diff(key_times)>=0).all(), "Legacy keys")
    left = np.searchsorted(key_times,np.clip(times,key_times[0],key_times[-1]),side="right")-1
    right = np.minimum(left+1,len(points)-1)
    step = (key_times[right]-key_times[left])[:,None]
    t = np.clip((times[:,None]-key_times[left,None])/np.where(step>0,step,1),0,1)
    incoming = np.asarray([vector(p.inSlope) for p in points])[right]
    outgoing = np.asarray([vector(p.outSlope) for p in points])[left]
    held = ~(np.isfinite(incoming)&np.isfinite(outgoing))
    incoming = np.where(held,0,incoming)
    outgoing = np.where(held,0,outgoing)
    if any(p.weightedMode for p in points):
        first = np.asarray([vector(p.outWeight) if p.weightedMode and p.weightedMode&2
                            else [1/3]*values.shape[1] for p in points])[left]
        last = np.asarray([vector(p.inWeight) if p.weightedMode and p.weightedMode&1
                           else [1/3]*values.shape[1] for p in points])[right]
        require(np.all((first>=0)&(first<=1)&(last>=0)&(last<=1)), "Legacy weights")
        lo,hi = np.zeros_like(first),np.ones_like(first)
        for _ in range(24):
            mid = (lo+hi)*.5
            lower = _bezier(mid,0,first,1-last,1)<t
            lo,hi = np.where(lower,mid,lo),np.where(lower,hi,mid)
        t = (lo+hi)*.5
    else:
        first = last = 1/3
    a,b = values[left],values[right]
    result = _bezier(t,a,a+first*step*outgoing,b-last*step*incoming,b)
    return np.column_stack((key_times,values)),np.where(held,a,result)


def raw_curves(clip):
    require(not clip.m_CompressedRotationCurves, "Legacy compressed rotation")
    for prop,axis in (("m_PositionCurves",1),("m_RotationCurves",6),("m_ScaleCurves",5),
                      ("m_EulerCurves",2),("m_FloatCurves",12)):
        for row in getattr(clip,prop,None) or ():
            label = row.path or "Root"
            if axis==12:
                label += " · "+row.attribute
            if row.curve.m_Curve:
                yield label,axis,row.curve.m_Curve
    for row in clip.m_PPtrCurves or ():
        points = row.curve
        if points:
            yield (row.path or "Root")+" · "+row.attribute,0,points


def sample(axis,points,times):
    if axis:
        return _sample(points,times)
    # PPtr keys are references and therefore switch without interpolation.
    seconds = np.array([p.time for p in points])
    require(np.isfinite(seconds).all() and (np.diff(seconds)>=0).all(), "PPtr timing")
    refs = np.arange(len(points))
    indices = np.maximum(0,np.searchsorted(seconds,times,side="right")-1)
    return np.column_stack((seconds,refs)),refs[indices,None]
