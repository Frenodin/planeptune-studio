"""Read CL3 tracks and ANM directories from local game archives."""
import math
from struct import unpack_from


def region(data, off, size):
    if off < 0 or size < 0 or off + size > len(data):
        raise ValueError("Motion section outside input")
    return memoryview(data)[off:off+size]


def label(view):
    return bytes(view).partition(b"\0")[0].decode("cp932")


def face(data):
    version,count=unpack_from(">fI", region(data,0,8))
    if not math.isclose(version,1.3,abs_tol=1e-6) or count>4096:
        raise ValueError("Unknown face ANM")
    rows=[unpack_from(">22i2f", region(data,8+i*96,96)) for i in range(count)]
    pos=8+count*96
    sub,=unpack_from(">I",region(data,pos,4))
    pos+=4+57*sub
    n,=unpack_from(">I",region(data,pos,4))
    if not 0<n<=64:
        raise ValueError("Bad ANM layer count")
    names=[label(region(data,pos+4+i*32,32)) for i in range(n)]
    if not all(name.endswith(".tid") for name in names):
        raise ValueError("Bad ANM layer")
    return dict(version=round(version,1),records=len(rows),secondary=sub,layers=names,
                unknownTail=len(data)-pos-4-32*n,playback="SvS / static face texture")


def byte_order(data):
    signature=bytes(region(data,0,4))
    if signature==b"CL3L":return "<"
    if signature in (b"CL3B",b"ISM2"):return ">"
    raise ValueError("Unknown motion container")


def collection(data,order,only=None):
    signature=bytes(region(data,0,4))
    if signature==b"ISM2":return {"motion.ism2":memoryview(data)}
    if unpack_from(order+"4s4I",region(data,0,20))!=(signature,0,3,2,64):
        raise ValueError("Unknown CL3")
    directory=region(data,64,160)
    if label(directory[:32])!="FILE_COLLECTION":
        raise ValueError("Missing collection")
    count,size,base=unpack_from(order+"III",directory,32)
    files=region(data,base,size)
    region(files,0,count*560)
    members={}
    for i in range(count):
        row=files[i*560:i*560+560]
        name=label(row[:512])
        # Effects may repeat texture names. For a script only main.DAT must be unambiguous.
        if only is not None:
            if name.casefold()!=only.casefold():continue
            name=only
        off,length=unpack_from(order+"II",row,516)
        if name in members or off<count*560:
            raise ValueError("Bad CL3 member")
        members[name]=region(files,off,length)
    return members


def motion(data,details=False):
    order=byte_order(data)
    members=collection(data,order)
    clip,=[v for k,v in members.items() if k.endswith(".ism2")]
    length,num=unpack_from(order+"II",region(clip,16,8))
    if clip[:4]!=b"ISM2" or length!=len(clip) or num>128:
        raise ValueError("Unknown CL3 animation")
    sections=[unpack_from(order+"II",region(clip,32+8*i,8)) for i in range(num)]
    pos,=[off for key,off in sections if key==0x34]
    kind,header,tracks,_,dt,duration=unpack_from(order+"4I2f",region(clip,pos,24))
    fps,=unpack_from(order+"I",region(clip,pos+28,4))
    # mk2 stores times in seconds. Its frame interval is in the next field.
    if dt==0 and fps==0 and data[:4]==b"ISM2":
        dt,=unpack_from(order+"f",region(clip,pos+24,4))
    if dt==0 and 1<=fps<=120:
        dt=1/fps
        duration=(duration+1)*dt
    if kind!=52 or header!=32 or not 0<dt<1 or not 0<=duration<36000 or tracks>8192:
        raise ValueError("Bad clip timing")
    if details:return clip,dict(sections),tracks,dt,duration
    for i in range(tracks):
        track,=unpack_from(order+"I",region(clip,pos+header+4*i,4))
        if unpack_from(order+"I",region(clip,track,4))[0]!=0x50:
            raise ValueError("Unknown track")
    return dict(members={k:len(v) for k,v in members.items()},tracks=tracks,
                fps=round(1/dt,4),seconds=round(duration,5),playback="SvS / prototype #1")

