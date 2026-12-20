"""Virtual Stars blend-shape packs, including multi-actor and arm surfaces."""
import struct
import numpy as np
from donor_gbin import require
from gx_motion_channels import floats


class Pack:
    def __init__(self,raw):
        require(16<=len(raw)<=32<<20,"BSP extent")
        version,self.rate,count,groups=struct.unpack_from("<4I",raw)
        require(version==1 and 1<=self.rate<=240 and 1<=count<=2048 and 1<=groups<=64,"BSP header")
        pos=16

        def number(limit):
            nonlocal pos
            require(pos+4<=len(raw),"BSP count")
            value,=struct.unpack_from("<I",raw,pos)
            pos+=4
            require(1<=value<=limit,"BSP count")
            return value

        def label():
            nonlocal pos
            end=raw.find(b"\0",pos,pos+257)
            require(pos<end,"BSP name")
            value=raw[pos:end].decode("cp932")
            require(value.isprintable(),"BSP name")
            pos=end+1
            return value

        self.channels=[]
        for _ in range(groups):
            group=label()
            n=number(512)
            require(len(self.channels)+n<=512,"BSP channels")
            for _ in range(n):
                self.channels.append((group,label()))
        self.clips={}
        for i in range(count):
            start=pos
            name=label()
            frames=number(3600)
            total=frames*len(self.channels)
            require(total<=1600000 and pos+4*total<=len(raw),"BSP frames")
            # Consecutive samples of one morph precede the next channel.
            values=np.frombuffer(raw,"<f4",count=total,offset=pos).reshape(-1,frames)
            require(np.isfinite(values).all(),"BSP value")
            self.clips[f"{i+1:03}   {name}"]=(start,pos,values)
            pos+=total*4
        require(pos==len(raw),"BSP end")

    def rows(self):
        for i,(name,(start,pos,x)) in enumerate(self.clips.items(),1):
            n,frames=x.shape
            yield dict(key=str(i),kind="BSP",text=name,offset=start,
                       fields=f"{n} × {frames}   ·   {self.rate} Hz\n{frames/self.rate:.6f} s")
            lo,hi=x.min(axis=1),x.max(axis=1)
            for k,(group,channel) in enumerate(self.channels):
                offset=pos+4*k*frames
                yield dict(key=f"{i}.{k}",kind="BSP_WEIGHT",text=channel,offset=offset,
                           fields=f"{name}\n{group}\n{lo[k]:.9g}…{hi[k]:.9g}   ·   {frames} × float32\n0x{offset:X}")

    def chart(self,member=None):
        if member is None:
            member=next(iter(self.clips))
        require(member in self.clips,"BSP selection")
        _,pos,x=self.clips[member]
        frames=x.shape[1]
        seconds=np.arange(frames,dtype=float)/self.rate
        channels=[]
        for k,(group,channel) in enumerate(self.channels):
            y=x[k]
            offset=pos+4*k*frames
            channels.append(dict(track=k,name=f"{group}   ·   {channel}",axis=13,components=1,
                                 offset=offset,keyStride=2,variation=float(np.ptp(y.astype(float))),
                                 values=floats(y),keys=floats(np.column_stack((seconds,y))),
                                 storage=f"BSP   ·   0x{offset:X}"))
        return dict(members=list(self.clips),member=member,tracks=len(channels),channels=channels,
                    frames=frames,step=1/self.rate,seconds=frames/self.rate)


def describe(source,archive,name,index,member=None):
    i,j,child=source.resolve(archive,name,index,("bsp",))
    require(source.game==12 and child is None,"BSP source")
    return Pack(source.read(i,j,"bsp")).chart(member)
