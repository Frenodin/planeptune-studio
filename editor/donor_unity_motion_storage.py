"""Read the three numeric storage blocks in a cooked Unity AnimationClip."""
from struct import pack, unpack_from

import numpy as np

from donor_gbin import require


def _span(raw,start,array):
    if not array.size:
        return start,start
    data = pack("<I",array.size)+array.tobytes()
    at = raw.find(data,start)
    require(at>=0, "Unity clip storage")
    return at+4,at+len(data)


def _records(data,count):
    """Sort complete polynomial records by scalar binding, retaining their original positions."""
    p = 0
    frames = []
    sizes = []
    while p<len(data):
        require(p+8<=len(data), "StreamedClip frame")
        t,n = unpack_from("<fI",data,p)
        p += 8
        require(n<=count and p+20*n<=len(data) and not np.isnan(t), "StreamedClip key count")
        frames.append(t)
        sizes.append(n)
        p += n*20
    require(len(frames)>=2 and frames[0]<-1.e10 and sizes[0]==count and frames[-1]>1.e10
            and not sizes[-1] and np.all(np.diff(frames)>=0), "StreamedClip boundaries")
    ids = np.repeat(np.arange(len(frames)),sizes)
    positions = np.arange(len(ids))*5+2*(ids+1)
    words = np.frombuffer(data,"<u4")
    key = words[positions]
    require(key.max()<count and len(np.unique(key[:count]))==count, "StreamedClip scalar IDs")
    order = np.argsort(key,kind="stable")
    positions = positions[order]
    times = np.asarray(frames)[ids[order]]
    values = words.view("<f4")[positions[:,None]+np.arange(1,5)[None]]
    require(np.isfinite(values[:,3]).all(), "StreamedClip values")
    # Unity represents held segments with constant coefficients or infinite slopes.
    values[~np.isfinite(values[:,:3]).all(axis=1),:3] = 0.
    bounds = np.r_[0,np.cumsum(np.bincount(key,minlength=count))]
    return times,values,bounds,positions*4


def _polynomial(coeff,dt):
    return ((coeff[...,0]*dt+coeff[...,1])*dt+coeff[...,2])*dt+coeff[...,3]


class Stream:
    def __init__(self,data,count,start,times):
        self.times,self.coeff,self.bounds,offsets = _records(data,count)
        first = self.bounds[:-1]
        # The first key in every channel is the initial value at -FLT_MAX.
        self.offsets = start+offsets[np.where(np.diff(self.bounds)>1,first+1,first)]
        span = max(1.,abs(times[0]),abs(times[-1]))+2
        finite = self.times> -1.e10
        require((np.abs(self.times[finite])<span).all(), "StreamedClip time")
        order = np.repeat(np.arange(count)*3*span,np.diff(self.bounds))
        key = np.where(finite,self.times,-span)+order
        target = np.arange(count)[:,None]*(3*span)+times[None]
        # Evaluate the cubic with time relative to its original key.
        left = np.searchsorted(key,target,side="right")-1
        dt = np.where(finite[left],times[None]-self.times[left],0)
        self.samples = _polynomial(self.coeff[left],dt).T.astype("<f4")
        require(np.isfinite(self.samples).all(), "StreamedClip interpolation")

    def keys(self,base,width):
        slices = [slice(self.bounds[j]+1,self.bounds[j+1]) for j in range(base,base+width)]
        times = self.times[slices[0]]
        if len(times) and all(np.array_equal(times,self.times[s]) for s in slices[1:]):
            return np.column_stack([times]+[self.coeff[s,3] for s in slices])
        # Components can be keyed independently. Build their exact time union.
        times = np.unique(np.concatenate([self.times[s] for s in slices]))
        if not len(times):
            times = np.zeros(1)
        result = [times]
        for s in slices:
            ids = np.searchsorted(self.times[s],times,side="right")+s.start-1
            dt = np.where(ids==s.start-1,0,times-self.times[ids])
            result.append(_polynomial(self.coeff[ids],dt))
        return np.column_stack(result)


class Storage:
    """Expose complete source keys and values on the playback grid for a scalar range."""
    def __init__(self,obj,blocks,times):
        stream,dense,constant = blocks.m_StreamedClip,blocks.m_DenseClip,blocks.m_ConstantClip
        self.ns = int(stream.curveCount)
        self.nd = int(dense.m_CurveCount)
        self.nc = len(constant.data) if constant else 0
        self.total = self.ns+self.nd+self.nc
        require(0<self.total<=65536 and len(times)*self.total<=10000000, "Clip channel count")
        raw = obj.get_raw_data()
        self.start = obj.byte_start
        values = np.asarray(stream.data,dtype="<u4")
        start,p = _span(raw,0,values)
        if self.ns:
            self.stream = Stream(values.tobytes(),self.ns,self.start+start,times)
        if self.nd:
            require(0<dense.m_FrameCount<=65536 and 0<dense.m_SampleRate<=1000, "DenseClip timing")
            data = np.asarray(dense.m_SampleArray,dtype="<f4")
            require(data.size==self.nd*dense.m_FrameCount and np.isfinite(data).all(), "DenseClip samples")
            start,p = _span(raw,p,data)
            self.dense_offset = self.start+start
            self.dense = data.reshape(-1,self.nd)
            self.dt = np.arange(len(self.dense))/dense.m_SampleRate+dense.m_BeginTime
            at = np.clip((times-dense.m_BeginTime)*dense.m_SampleRate,0,len(self.dense)-1)
            lo = at.astype(int)
            hi = np.minimum(lo+1,len(self.dense)-1)
            self.values = self.dense[lo]+(self.dense[hi]-self.dense[lo])*(at-lo)[:,None]
        else:
            require(not dense.m_SampleArray, "DenseClip empty")
        if self.nc:
            self.constants = np.asarray(constant.data,dtype="<f4")
            require(np.isfinite(self.constants).all(), "ConstantClip samples")
            start,_ = _span(raw,p,self.constants)
            self.constant_offset = self.start+start
        self.frames = len(times)

    def range(self,base,width):
        require(0<=base<base+width<=self.total, "Animation binding")
        if base<self.ns:
            require(base+width<=self.ns, "StreamedClip binding")
            return (int(self.stream.offsets[base]),self.stream.keys(base,width),
                    self.stream.samples[:,base:base+width],"StreamedClip")
        base -= self.ns
        if base<self.nd:
            require(base+width<=self.nd, "DenseClip binding")
            region = slice(base,base+width)
            return (self.dense_offset+base*4,np.column_stack((self.dt,self.dense[:,region])),
                    self.values[:,region],"DenseClip")
        base -= self.nd
        v = self.constants[base:base+width]
        return self.constant_offset+base*4,np.r_[0.,v][None],np.broadcast_to(v,(self.frames,width)),"ConstantClip"
