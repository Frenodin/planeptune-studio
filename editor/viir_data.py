"""Read-only VIIR table, camera and timeline inspection."""
import math
import re
import struct
from viir import check


def grid(data):
    """Big-endian Gx CSH rows. The two high bits select the cell type."""
    check(len(data)>=12,"CSH")
    version,w,h = struct.unpack_from(">3I",data)
    pos = 12+w*h*8
    check(version==1 and 0<w<=2048 and 0<h<=50000 and pos<=len(data),"CSH grid")
    for row in range(h):
        values = []
        for col in range(w):
            address,field = struct.unpack_from(">2I",data,12+8*(row*w+col))
            kind,n = divmod(field,1<<30)
            if kind==3:
                check(not n and not address,"CSH null")
                value = None
            else:
                check(address==pos and 1<=n<=4096 and pos+n*4<=len(data),"CSH row")
                if kind==0:
                    raw = data[pos:pos+n*4].split(b"\0",1)[0]
                    try:
                        value = raw.decode("utf8")
                    except UnicodeDecodeError:
                        value = raw.decode("cp932")
                else:
                    check(n==1,"CSH number")
                    value, = struct.unpack_from(">i" if kind==1 else ">f",data,pos)
                    check(math.isfinite(value),"CSH value")
            pos += n*4
            values.append(value)
        yield 12+row*w*8,values
    check(pos==len(data),"CSH length")


def csh_rows(data):
    if len(data)>=12 and data[8:12]==b"\0\0\0\1":
        from viir_names import clips
        try:
            names = clips(data)
        except ValueError:
            pass
        else:
            for k,name in enumerate(names):
                offset, = struct.unpack_from(">I",data,12+8*k)
                yield dict(key=str(k),kind="CSH",offset=offset,text=name,fields=f"CSH   #{k}   ·   0x{offset:X}")
            return
    for k,(offset,row) in enumerate(grid(data)):
        text = next((v for v in row if isinstance(v,str) and v),"")
        fields = "\n".join(f"[{i}]   {v if v is not None else '∅'}" for i,v in enumerate(row))
        yield dict(key=str(k),kind="CSH",offset=offset,text=text,fields=fields)


def controls(raw):
    from viir_mesh import hierarchy
    check(len(raw)>=44,"MDL controls")
    text,pal,n = struct.unpack_from("<3I",raw)
    rig = hierarchy(raw,text,pal,n)
    check(rig["bones"][:5]==["jointroot_000","FOVY","ROT_Z","LOOK","EYE"],"camera controls")
    for k,(name,parent) in enumerate(zip(rig["bones"],rig["parents"])):
        offset = 44+text+pal+64*k
        xyz = struct.unpack_from("<3f",raw,offset+16)
        yield dict(key=str(k),kind="node",text=name,parent=parent,offset=offset,
                   fields="\n".join(f"{axis}   {v:.6g}" for axis,v in zip("XYZ",xyz)))


def lip_rows(raw):
    lines = raw.splitlines(keepends=True)
    check(6<=len(lines)<=50000 and lines[1].startswith(b"SLT "),"LIP header")
    check(int(lines[5].split(b";",1)[0])==len(lines)-6,"LIP count")
    offset = 0
    for i,line in enumerate(lines):
        text = line.decode("cp932").strip()
        name = text.split(";",1)[0].strip()
        if i>=6:
            tokens = name.split()
            check(len(tokens)>=2,"LIP frame")
            name = "   ".join(tokens[:2])
        yield dict(key=str(i-6) if i>=6 else f"H{i}",kind="LIP",offset=offset,text=name,fields=text)
        offset += len(line)


def envelope(raw):
    check(len(raw)>=44 and raw[:4] in (b"RRRR",b"RIFF") and raw[8:16]==b"WAVEfmt "
          and struct.unpack_from("<I",raw,4)[0]==len(raw),"envelope")
    length, = struct.unpack_from("<I",raw,16)
    start = 28+length
    check(length in (16,18) and start<=len(raw) and raw[start-8:start-4]==b"data"
          and (length==16 or raw[36:38]==b"\0\0"),"envelope header")
    fmt,channels,rate,avg,align,bits = struct.unpack_from("<HHIIHH",raw,20)
    n, = struct.unpack_from("<I",raw,start-4)
    check(fmt==1 and (channels,align) in ((1,1),(2,0)) and rate==avg==120 and bits==8
          and 0<n==len(raw)-start,"envelope samples")
    return start,n,channels,rate,bits


def envelope_rows(raw):
    start,n,channels,rate,bits = envelope(raw)
    for pos in range(0,n,30):
        values = raw[start+pos:start+min(pos+30,n)]
        yield dict(key=str(pos),kind="envelope",offset=start+pos,text=f"{pos/rate:.3f} s   ·   {rate} Hz",
                   fields=f"{channels} ch   ·   {bits} bit\n"+" ".join(map(str,values)))


def anm_table(raw):
    check(len(raw)>=12,"ANM")
    order = "<" if raw[3]==63 else ">"
    version,count = struct.unpack_from(order+"fI",raw)
    version = round(version,3)
    start = 12+count*96
    check(version in (1.3,1.4,1.5) and 1<=count<=4096 and start<=len(raw),"ANM poses")
    total, = struct.unpack_from(order+"I",raw,start-4)
    table = start+57*total
    check(1<=total<=8192 and table+4<=len(raw),"ANM layers")
    num, = struct.unpack_from(order+"I",raw,table)
    check(0<num<=64 and table+4+32*num<=len(raw),"ANM texture table")
    names = []
    for k in range(num):
        name = raw[table+4+32*k:table+36+32*k].split(b"\0",1)[0].decode("ascii")
        check(re.fullmatch(r"\w+(?:\.tid)?",name),"ANM texture name")
        names.append(name)
    return order,version,count,start,total,names


def layer(raw,table,k):
    order,version,_,start,total,names = table
    check(0<=k<total,"ANM layer")
    tx,part,cols,rows,cell,x,y,w,h = struct.unpack_from(order+"5I4f",raw,start+57*k)
    if version==1.5:
        cell &= 65535
    check(tx<len(names) and 1<=cols<=32 and 1<=rows<=32 and cell<rows*cols
          and all(math.isfinite(v) for v in (x,y,w,h)),"ANM cell")
    return names[tx],part,cols,rows,cell,x,y,w,h


def anm_rows(raw):
    table = anm_table(raw)
    order,version,count,_,_,names = table
    for k in range(count):
        pos = 8+96*k
        fields = [f"ANM {version}   ·   "+", ".join(names)]
        cells = struct.unpack_from(order+"22i",raw,pos)
        for ref in cells[:8]:
            if ref==-1:
                continue
            tex,part,c,r,cell,x,y,w,h = layer(raw,table,ref)
            fields.append(f"[{part}]   {tex}   ·   {c} × {r}   #{cell}   ({x:g}, {y:g})   {w:g} × {h:g}")
        fields.append("LIP   "+" ".join(map(str,cells[12:])))
        yield dict(key=str(k),kind="ANM",offset=pos,text=f"ANM {version}   #{k}",fields="\n".join(fields))


def motion_rows(source,i,j,data):
    from viir_motion import directory
    n,_,_,clips = directory(data)
    labels = source.groups.get((i,j),("", "", []))[2]
    for k,(p,q,count) in enumerate(clips,1):
        title = labels[k] if labels else f"MPK #{k}"
        yield dict(key=str(k),kind="MPK",offset=p-8,text=title,
                   fields=f"MPK   ·   {n} joints   ·   {count} frames\n0x{p-8:X}   ·   {q-p+8} B")


def dlc_text(raw):
    check(len(raw)<=65536,"DLC text")
    pos = 0
    for field in ("title","type","id","ver","comment"):
        start = pos+len(field)+2
        end = raw.find(b">",start)
        check(raw.startswith(b"<"+field.encode()+b":",pos) and end>=start,"DLC field")
        val = raw[start:end].decode("utf8").strip()
        yield dict(key=field,kind="DLC",offset=start,text=val,fields=f"{field}   ·   0x{start:X}\n{val}")
        pos = end+1
        while raw[pos:pos+1] in (b"\r",b"\n"):
            pos += 1
    check(pos==len(raw),"DLC record")


def data_rows(source,archive,name,index):
    from donor_data import decode
    from donor_data_vii import itom
    from virtual_stars_data import scene_rows, lines
    readers = dict(csh=csh_rows,lip=lip_rows,envelope=envelope_rows,anm=anm_rows,mdl=controls,mdlx=controls,
                   itom=itom,csd=scene_rows,tip=lambda b:lines(b,"TIP"),tik=lambda b:lines(b,"TIK"))
    import gx_extra_data,gx_material_data
    i,j,k = source.resolve(archive,name,index,(*readers,"gbin","gstr","cl3","mpk","msqp","mtsq",
                                            *gx_material_data.KINDS,*gx_extra_data.KINDS))
    check(k is None,"data identity")
    kind = source.entry(i,j)[1][2]
    if gx_extra_data.handles(source,i,j,kind):
        yield from gx_extra_data.data_rows(source,i,j,kind)
        return
    if kind in gx_material_data.KINDS:
        yield from gx_material_data.data_rows(source,i,j,kind)
        return
    raw = source.read(i,j,kind)
    if kind=="mtsq":
        from gx_sequences import event_rows
        yield from event_rows(raw,21)
    elif kind=="msqp":
        from gx_sequences import directory_rows
        yield from directory_rows(source,i,raw)
    elif kind=="gbin" and archive.startswith("DLC/") and raw.startswith(b"<title:"):
        yield from dlc_text(raw)
    elif kind in ("gbin","gstr","cl3"):
        yield from decode(raw,name,21,archive=archive)
    elif kind=="mpk":
        yield from motion_rows(source,i,j,raw)
    else:
        yield from readers[kind](raw)
