"""Original scalar samples from AMB and the 120 Hz voice envelopes."""
import base64
import numpy as np
from donor_gbin import require


def supported(game,name):
    ext = name.partition("#")[0].lower().rsplit(".",1)[-1]
    return (game in (1,2,3,5,11,16,17) and ext=="amb" or game in (4,11,14) and ext=="env"
            or game==21 and ext=="envelope")


def floats(values):
    return base64.b64encode(values.astype("<f4",copy=False).tobytes()).decode("ascii")


def scalar(i,name,offset,storage,rate,values):
    keys = np.empty((len(values),2),dtype="<f4")
    keys[:,0] = np.arange(len(values))/rate
    keys[:,1] = values
    return dict(track=i,name=name,axis=12,components=1,keyStride=2,offset=offset,
                storage=f"{storage}   ·   0x{offset:X}",
                values=floats(keys[:,1]),keys=floats(keys),variation=float(np.ptp(keys[:,1])))


def describe(raw,kind,member=None):
    kind = kind.lower()
    title = "AMB" if kind=="amb" else "ENV"
    require(member in (None,title),"Sample selection")
    channels = []
    step = frames = 0
    if kind=="amb":
        from donor_legacy_tables import amb_samples
        for i,pos,rate,values,storage in amb_samples(raw):
            step,frames = 1/rate,len(values)
            require(frames*(i+1)<=1000000,"AMB samples")
            channels.append(scalar(i,f"AMB [{i}]",pos,storage,rate,values))
    else:
        require(kind in ("env","envelope") and 0<len(raw)<=1<<20,"ENV")
        if any(raw):
            from viir_data import envelope
            pos,frames,n,rate,bits = envelope(raw)
            step = 1/rate
            # A few files declare two channels but a zero block alignment,
            # 120 bytes/s and even an odd byte count. Retain the single
            # authored byte stream, with the original header in storage.
            values = np.frombuffer(raw,"u1",frames,pos)
            channels.append(scalar(0,"ENV",pos,f"u{bits}   ·   {rate} Hz   ·   {n} ch",rate,values))
    return dict(members=[title],member=title,tracks=len(channels),step=step,frames=frames,
                seconds=frames*step,channels=channels)


def inspect_samples(source,archive,name,index,member=None):
    require(supported(source.game,name),"Sample source")
    kind = name.partition("#")[0].lower().rsplit(".",1)[-1]
    if source.game==21:
        i,j,_ = source.resolve(archive,name,index,("envelope",))
        raw = source.read(i,j,"envelope")
    elif source.game==11:
        from donor_legacy_data import indexed
        raw = indexed(source,archive,name,index)[0]
    else:
        from donor_model import ism_source
        raw = ism_source(source,archive,name,index)[0]
    return describe(raw,kind,member)
