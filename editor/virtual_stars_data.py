"""Read Gx CSH, campaigns, speech timing, subtitles and MPK directories without execution."""
import re
import struct
from virtual_stars import check


def directory(raw):
    check(len(raw)>=12,"MPK header")
    count,h,end = struct.unpack_from("<3I",raw)
    check(1<=count<=2048 and h==8+4*count and h+4<=end<=len(raw),"MPK offset")
    version,bones = struct.unpack_from("<BH",raw,h)
    n = bones-1
    check(version==1 and 1<=n<=512 and 34<=end-h-33*n<=37,"MPK skeleton")
    offsets = struct.unpack_from(f"<{count+1}I",raw,4)
    check(offsets[-1]==len(raw),"MPK length")
    clips = []
    for p,q in zip(offsets[1:],offsets[2:]):
        check(end<=p and p+8<=q<=len(raw),"MPK bounds")
        frames,total = struct.unpack_from("<II",raw,p)
        check(1<=frames<=65535 and total%(frames*10)==0,"MPK frames")
        # A duet stores a second, shorter joint list in the same container.
        # Keep the actual channel count so it cannot be applied to the first rig.
        actual = total//(frames*10)-2
        check(1<=actual<=512,"MPK channels")
        clips.append((p+8,q,frames,actual))
    return n,h,end,clips


def motion_rows(source,i,j,raw):
    n,_,_,clips = directory(raw)
    _,actor,labels = source.groups.get((i,j),(None,None,[]))
    camera = {"SkillCamera":52,"ADVCamera":94}.get(actor)
    for k,(p,q,count,actual) in enumerate(clips,1):
        title = labels[k] if len(labels)==len(clips)+1 else f"MPK #{k}"
        yield dict(key=str(k),kind="MPK",offset=p-8,text=title,
                   fields=f"MPK   ·   {actual} / {n} joints   ·   {count} frames\n0x{p-8:X}   ·   {q-p+8} B")
        if camera:
            check(n==actual==camera,"camera channels")
            yield from camera_rows(raw,p,q,n,count,k,title)


def camera_rows(raw,p,q,n,count,number,title):
    """Two MPK roots, jointroot_000, FOVY, ROT_Z, LOOK and EYE, then effect anchors."""
    import numpy as np
    check(0<=p<q<=len(raw) and 0<count<=50000 and n in (52,94),"camera clip")
    keys = np.empty((count,8))
    channels = {(1,0):0,(2,0):1,(3,0):2,(3,1):3,(3,2):4,(4,0):5,(4,1):6,(4,2):7}
    offset = p
    for node in range(-2,n):
        for axis in range(10):
            check(p+4<=q,"camera channel")
            size, = struct.unpack_from("<I",raw,p)
            p += 4
            if axis==6:
                check(not size,"camera rotation mode")
                continue
            check(size in (2,count+1) and p+size*4<=q,"camera samples")
            frames,fmt = struct.unpack_from("<HH",raw,p)
            check(frames==count and fmt==(4 if size==2 else 8),"camera encoding")
            col = channels.get((node,axis))
            if col is not None:
                keys[:,col] = np.frombuffer(raw,"<f4",size-1,p+4)
            p += 4*size
    check(p==q and np.isfinite(keys).all(),"camera frames")
    for frame,(fov,roll,x,y,z,a,b,c) in enumerate(keys):
        yield dict(key=f"{number}.{frame}",kind="camera",offset=offset,text=f"{title}   ·   {frame}",
                   fields=(f"EYE   {a:.7g}, {b:.7g}, {c:.7g}\nLOOK   {x:.7g}, {y:.7g}, {z:.7g}"
                           f"\nFOVY   {fov:.7g}\nROT_Z   {roll:.7g}"))


def scene_rows(raw):
    from virtual_stars_layout import components
    names = {0x4a520b85:"XYZ",0xfec53bea:"Quaternion XYZW",0x43980710:"Scale XYZ",
             0x8dd99f32:"Instances",0x031cac3b:"Instance XYZ",0x03415e80:"Instance XYZW",
             0x05a2c64a:"Instance scale",0x652ee026:"MOBJ map",0x5b147c81:"MOBJ model"}
    for name,properties in components(raw):
        title = name.decode("cp932")
        for pos,seq,component,field,raw_value in properties:
            value = raw_value.decode("utf-8")
            label = names.get(field,f"0x{field:08X}")
            yield dict(key=str(seq),kind="CSD",offset=pos,text=(title+"   "+label).strip(),
                       fields=f"{component:08X}   ·   {field:08X}\n{value}")


def sheet(raw):
    from viir_data import csh_rows
    check(len(raw)>=12,"CSH")
    if raw==bytes(7)+b"\1"+bytes(4):
        yield dict(key="0",kind="CSH",offset=0,text="CSH   ·   1 × 0",fields="1 × 0")
        return
    version,w,h = struct.unpack_from(">3I",raw)
    if version==0:
        check(w==31 and h>0,"CSH v0")
        raw = b"\0\0\0\1"+raw[4:]
    yield from csh_rows(raw)


def lines(raw,kind):
    check(0<len(raw)<=8<<20,"text length")
    pos = 0
    for k,line in enumerate(raw.splitlines(keepends=True)):
        check(k<50000,"text lines")
        val = line.decode("utf-8-sig").strip()
        if kind=="SUB" and k and val:
            start,end,text = val.split(",",2)
            check(start.isdecimal() and end.isdecimal(),"subtitle timing")
            fields = f"{start} → {end} ms\n{text}"
        else:
            text,fields = val,val
        yield dict(key=str(k),kind=kind,offset=pos,text=text,fields=fields)
        pos += len(line)


def data_rows(source,archive,name,index):
    from donor_data import decode
    from viir_data import lip_rows
    if archive==name:
        check(re.fullmatch(r"finalizedWin64/MOVIE/VTUBER/SUBTITLE/(?:DLC/)?(?:CH|EN)/[\w.-]+\.txt",name),
              "subtitle name")
        if not hasattr(source,"subtitle_files"):
            source.subtitle_files = {j:p for j,p in enumerate(source.loose(),source.count) if p.endswith(".txt")}
        check(source.subtitle_files.get(index)==name,"subtitle ID")
        p = source.path(name)
        check(p.stat().st_size<=8<<20,"subtitle size")
        yield from lines(p.read_bytes(),"SUB")
        return
    import gx_extra_data,gx_material_data
    kinds = ("mdl","mpk","gbin","gstr","CL3","csh","csd","txt","xml","tip","tik","mtsq","msqp",
             *gx_material_data.KINDS,*gx_extra_data.KINDS)
    i,j,_ = source.resolve(archive,name,index,kinds)
    kind = source.table(i)[1][j][2]
    if gx_extra_data.handles(source,i,j,kind):
        yield from gx_extra_data.data_rows(source,i,j,kind)
        return
    if kind in gx_material_data.KINDS:
        yield from gx_material_data.data_rows(source,i,j,kind)
        return
    if kind=="mdl":
        from virtual_nodes import node_rows
        yield from node_rows(source,archive,name)
        return
    raw = source.read(i,j,kind)
    if kind=="mtsq":
        from gx_sequences import event_rows
        yield from event_rows(raw,12)
    elif kind=="msqp":
        from gx_sequences import directory_rows
        yield from directory_rows(source,i,raw)
    elif kind=="mpk":
        yield from motion_rows(source,i,j,raw)
    elif kind=="csd":
        yield from scene_rows(raw)
    elif kind=="csh":
        yield from sheet(raw)
    elif kind=="txt":
        yield from lip_rows(raw)
    elif kind in ("xml","tip","tik"):
        yield from lines(raw,kind.upper())
    else:
        yield from decode(raw,name,12,archive=archive)
