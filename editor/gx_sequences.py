"""Gx MSQP motion-to-sequence directory and the original 32-slot MTSQ timeline."""
import re
import struct
from donor_gbin import require
from viir_names import key


def groups(raw):
    require(4<=len(raw)<=1<<20,"MSQP size")
    count, = struct.unpack_from("<I",raw)
    require(0<count<=4096 and 4+12*count<=len(raw),"MSQP count")
    pos = 4
    for i in range(count):
        require(pos+12<=len(raw),"MSQP group")
        start = pos
        first,last,n = struct.unpack_from("<3I",raw,pos)
        require(first==last and n<=1,"MSQP motion slots")
        pos += 12
        if n:
            require(pos+24<=len(raw),"MSQP reference")
            flags,ident,fmt,x,y,size = struct.unpack_from("<6I",raw,pos)
            pos += 24
            require(flags in (0,1) and fmt==0x598a8375 and x==y==0
                    and 1<size<=512 and pos+size<=len(raw) and raw[pos+size-1]==0,"MSQP entry")
            path = raw[pos:pos+size-1].decode("ascii")
            require(re.fullmatch(r"[a-zA-Z0-9_./-]+",path)
                    and not set(path.split("/")).intersection({"",".",".."}),"MSQP path")
            pos += size
        else:
            flags = ident = 0
            path = ""
        yield i,start,first,path,flags,ident
    require(pos==len(raw),"MSQP end")


def lookup(source,i,path,*,local=False):
    """Match the full path and resource type in this edition's own CSH."""
    options = [(i,path)]
    if source.game==21 and path.startswith("MODEL/"):
        if 59<=i<=62:
            options.insert(0,(i,"MODEL_L/"+path[6:]))
        if i in (4,5,6):
            options.insert(0,(i,f"PATCH/JP/1{i:02}/"+path))
        if not local and i==63:
            options.append((55,path))
    patch = re.match(r"PATCH/JP/1([0-9]{2})/",path)
    if patch and not local:
        options.append((int(patch[1]),path))
    for owner,label in dict.fromkeys(options):
        if owner not in source.archives:
            continue
        j = source.find(owner,"mtsq",key(label))
        if j is not None:
            return owner,j,label


def collect(source,i,raw,labels):
    """Read an MSQP during indexing. Malformed files cannot rename siblings."""
    try:
        entries = list(groups(raw))
    except ValueError:
        return
    for _,_,_,path,_,_ in entries:
        ref = lookup(source,i,path,local=True) if path else None
        if ref:
            _,j,label = ref
            pair = i,j
            candidate = label+".mtsq"
            if pair in labels and labels[pair]!=candidate:
                labels[pair] = None
            else:
                labels[pair] = candidate


def old_name(source,i,j):
    row = source.table(i)[1][j]
    prefix = "MOTION/" if source.game==21 else ""
    return f"{i:03}/{prefix}{row[-2]:08x}-{row[-1]:08x}.mtsq#{j}"


def aliases(source):
    for i in source.archives:
        archive,rows = source.table(i)
        if not any(row[2]=="mtsq" for row in rows):
            continue
        source.register(i)
        for j,row in enumerate(rows):
            if row[2]=="mtsq" and (i,j) in source.labels:
                yield dict(kind="gxAlias",archive=archive,id=source.starts[i]+j,path=old_name(source,i,j))


def directory_rows(source,i,raw):
    for n,pos,slot,path,flags,ident in groups(raw):
        fields = f"MSQP   ·   [{slot}]"
        link = ""
        if path:
            fields += f"\n{path}\n0x{ident:08X}   ·   0x598A8375   ·   {flags}"
            hit = lookup(source,i,path)
            if hit:
                owner,j,_ = hit
                source.register(owner)
                link = source.name(owner,j)
                fields += f"\n{source.archives[owner]}   ·   #{source.starts[owner]+j}\n{link}"
        yield dict(key=str(n),kind="MSQP",offset=pos,text=f"[{slot}]   {path or '∅'}",
                   fields=fields,link=link)


def timeline(raw,game):
    require(game in (12,21) and 144<=len(raw)<=1<<20,"MTSQ file")
    last,limit,count,ptr = struct.unpack_from("<4I",raw)
    require(0<last<=65535 and limit==32 and count<=32 and ptr==(16 if count else 0),"MTSQ header")
    slots = [(i,v) for i,v in enumerate(struct.unpack_from("<32I",raw,16)) if v!=0xffffffff]
    require(len(slots)==count and (slots[0][1] if slots else len(raw))==144,"MTSQ slots")
    result = []
    width = 24 if game==12 else 12
    for j,(slot,pos) in enumerate(slots):
        end = slots[j+1][1] if j+1<count else len(raw)
        require(pos+width<end<=len(raw) and (end-pos)%4==0,"MTSQ offset")
        # Virtual Stars widens the operation and its three arguments to u32.
        index,tag,a,b,c,length = struct.unpack_from("<6I" if game==12 else "<I4BI",raw,pos)
        require(index==slot and 0<length<=4096 and pos+width+length==end,"MTSQ events")
        words = struct.unpack_from(f"<{length//4}I",raw,pos+width)
        events = []
        prev = k = 0
        while k<len(words):
            tick = words[k]
            if tick&0x80000000:
                first = stop = tick&0x7fffffff
                event = True
                k += 1
            else:
                require(k+1<len(words),"MTSQ range")
                first,stop = tick,words[k+1]
                event = False
                k += 2
            require(prev<=first<=stop<=last,"MTSQ time")
            events.append((first,stop,event))
            prev = stop
        result.append((slot,pos,tag,(a,b,c),events))
    return last,result


def title(slot,tag,args):
    return f"[{slot:02}]   OP {tag}   ·   "+"   ".join(map(str,args))


def event_rows(raw,game):
    last,rows = timeline(raw,game)
    yield dict(key="H",kind="MTSQ",offset=0,text=f"MTSQ   ·   0…{last}",
               fields=f"{len(rows)} / 32\n0…{last}")
    for slot,pos,tag,args,events in rows:
        spans = [f"0x{0x80000000+x:08X}   ·   {x}" if point else f"{x}…{y}"
                 for x,y,point in events]
        label = title(slot,tag,args)
        yield dict(key=str(slot),kind="MTSQ",offset=pos,text=label,fields=label+"\n"+"\n".join(spans))


def chart(raw,game):
    import numpy as np
    from gx_motion_channels import FPS,floats
    last,rows = timeline(raw,game)
    frames = last+1
    channels = []
    for track,(slot,pos,tag,args,events) in enumerate(rows):
        # The chart visualises presence on each source frame. Keep the
        # exact marker and interval coordinates in the event table above.
        y = np.zeros(frames,dtype="<f4")
        keys = []
        for start,end,point in events:
            y[start:end+1] = 1
            keys.append((start/FPS,1))
            if not point:
                keys.append((end/FPS,1))
        channels.append(dict(track=track,name=title(slot,tag,args),axis=12,components=1,
                             offset=pos,keyStride=2,variation=float(np.ptp(y)),
                             values=floats(y),keys=floats(keys),storage=f"MTSQ   ·   0x{pos:X}"))
    return dict(tracks=len(channels),channels=channels,frames=frames,step=1/FPS,seconds=frames/FPS)


def describe(source,archive,name,index,member=None):
    i,j,child = source.resolve(archive,name,index,("mtsq","msqp"))
    require(child is None,"MTSQ member")
    if source.table(i)[1][j][2]=="mtsq":
        choices = {"MTSQ":(i,j)}
    else:
        choices = {}
        for n,pos,slot,path,flags,ident in groups(source.read(i,j,"msqp")):
            hit = lookup(source,i,path) if path else None
            if hit:
                choices[f"{n:03}   [{slot}]   {path}"] = hit[:2]
        if not choices:
            require(member in (None,"MSQP"),"MSQP selection")
            return dict(members=["MSQP"],member="MSQP",tracks=0,channels=[],frames=0,step=0,seconds=0)
    if member is None:
        member = next(iter(choices))
    require(member in choices,"MTSQ selection")
    owner,number = choices[member]
    result = chart(source.read(owner,number,"mtsq"),source.game)
    return dict(result,member=member,members=list(choices))
