"""SSKK archive tree, material references, model nodes and mesh bounds."""
from struct import unpack_from
from donor_gbin import require
from gx_material_data import record,texture_link,vec
from viir_names import tex_paths


def sections(raw):
    require(4<=len(raw)<=32<<20,"SSKK size")
    if raw[4:16]==b"SSKKArchive\0":
        sizes = unpack_from("<I",raw)
    else:
        require(len(raw)>=12,"SSKK lengths")
        sizes = unpack_from("<3I",raw)
    pos = 4*len(sizes)
    require(pos+sum(sizes)==len(raw),"SSKK section extent")
    for section,n in enumerate(sizes):
        require(n>=288,"SSKK section size")
        yield section,pos,raw[pos:pos+n]
        pos += n


def tree(data):
    require(len(data)>=288 and data[:12]==b"SSKKArchive\0","SSKK archive")
    h = unpack_from("<24I",data,64)
    require(h[:2]==(1,16) and h[2:4] in ((0x6977736d,110),(0x00347370,0),(0,0))
            and h[4:12]==(0,0,160,0,2,0,0,1)
            and h[12:18]==(len(data),0,1,0,160,0) and h[19]==0
            and 0<h[20]<=256 and not any(h[21:]) and 256<=h[18]==len(data)-32*h[20],"SSKK directory")
    classes = {bytes(data[pos:pos+32]) for pos in range(h[18],len(data),32)}
    require(len(classes)==h[20],"SSKK classes")
    seen = set()
    def visit(pos,lim,parent,depth):
        require(depth<=128 and len(seen)<32768 and pos not in seen and pos+96<=lim,"SSKK object")
        seen.add(pos)
        tag = bytes(data[pos:pos+32])
        require(tag in classes,"SSKK class")
        width,n,span,start,nxt,count,child,extra = unpack_from("<8Q",data,pos+32)
        require(width==96 and start==pos+96 and 0<n<=span<=lim-start
                and extra==0 and count<=4096,"SSKK object range")
        stop = start+span
        require(not count and not child and span==n or
                count and child==((start+n+15)&~15) and child+count*96<=stop,"SSKK children")
        require(not nxt or nxt==((stop+15)&~15),"SSKK next object")
        yield pos,parent,tag,start,n,count
        for j in range(count):
            yield from visit(child,stop,pos,depth+1)
            following, = unpack_from("<Q",data,child+64)
            require((j==count-1)==(following==0),"SSKK sibling chain")
            child = following
    yield from visit(160,h[18],None,0)


def string(data,pos,end):
    require(pos+4<=end,"SSKK name")
    n, = unpack_from("<I",data,pos)
    stop = pos+4+n
    require(n<=2048 and stop<=end,"SSKK field length")
    return data[pos+4:stop].decode("cp932"),(stop+15)&~15


def mesh(data,pos,end):
    require(pos+80<=end,"SSKK bounds")
    head = unpack_from("<4I6f10I",data,pos)
    materials,parts = head[16:18]
    require(head[0]==48 and 0<materials<=256 and parts==1
            and all(a<=b for a,b in zip(head[4:7],head[7:10])),"SSKK mesh layout")
    lines = ["min   "+vec(head[4:7]),"max   "+vec(head[7:10])]
    cursor = pos+80
    for j in range(materials+parts):
        name,cursor = string(data,cursor,end)
        require(name.isprintable(),"SSKK group name")
        lines.append((f"[{j}]   " if j<materials else "Mesh   ")+name)
    require(cursor+4<=end,"SSKK material slots")
    n, = unpack_from("<I",data,cursor)
    require(0<n<=256 and cursor+4+4*n<=end,"SSKK mesh slots")
    slots = unpack_from(f"<{n}I",data,cursor+4)
    lines.append("   ".join(str(slot) for slot in slots))
    return lines


def rows(source,i,raw,member=None):
    for section,origin,data in sections(raw):
        for pos,parent,tag,start,n,count in tree(data):
            name,base = string(data,start,start+n)
            end = start+n
            stamp = tag[:4]
            key = origin+pos
            title = name or f"SSKK   [{section}]"
            detail = [title,f"0x{origin+start:X}   ·   {n} B   ·   × {count}",
                      tag[:16].hex()+"   ·   "+str(int.from_bytes(tag[28:],"little"))]
            links = []
            if section in (0,2) and parent is None:
                require(n==36 and unpack_from("<I",data,start+32)[0]==count,"SSKK root count")
                kind = "SSKK"
            elif section==0:
                require(stamp==b"\x95N\xd1\xd1","SSKK material")
                cls,field = string(data,base+16,end)
                slot,_ = string(data,field,end)
                title = slot or name
                detail += [cls,slot]
                kind = "SSKK_MATERIAL"
                links = list(tex_paths(i,data[start:end]))
            elif section==1 and stamp==b"\x74\xc3\xba\x78":
                require(base+272==end and unpack_from("<I",data,base+16)[0]==164,"SSKK node")
                kind = "SSKK_NODE"
                for block in (base+32,end-64):
                    detail.append(f"0x{origin+block:X}")
                    for j in range(4):
                        detail.append(vec(unpack_from("<4f",data,block+16*j)))
            elif section==1:
                require(stamp==b"\x0e\x36\x09\x96" and base+4<=end,"SSKK instance")
                size, = unpack_from("<I",data,base)
                require(size in (88,112) and base+size<=end,"SSKK instance size")
                detail += [f"0x{origin+base:X}   ·   {size} B"]
                kind = "SSKK_INSTANCE"
            else:
                require(stamp==b"\x4d\xe6\x0e\x52","SSKK mesh")
                detail += mesh(data,base,end)
                kind = "SSKK_MESH"
            yield record(kind,key,origin+start,title,"\n".join(detail),
                         parent=None if parent is None else origin+parent)
            for j,path in enumerate(links):
                link = texture_link(source,i,path)
                text = f"{title}\n{path}.dds"
                if not link and source.game==12 and member is not None:
                    from gx_material_data import neighbour
                    ref = neighbour(source,i,member,slot,path)
                    if ref:
                        link = ref["path"]
                        text += f"\nMDC   ·   {ref['original']}\n{link}"
                yield record("SSKK_TEXTURE",f"{key}.{j}",origin+start,path+".dds",
                             text,link=link,parent=key)
