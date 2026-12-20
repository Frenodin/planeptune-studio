"""Source material parameters from Gx MDC and MDCX resources."""
import math
import re
import struct
from donor_gbin import require
from viir_names import qualified,key,tex_paths
from viir_material import bindings


KINDS = ("mdc","mdcx","sskk","sskkx","bin","raw")


def data_rows(source,i,j,kind):
    fmt = source.table(i)[1][j][-1]
    if kind in ("mdc","mdcx"):
        yield from materials(source,i,source.read(i,j,kind),j)
    elif kind=="raw":
        from gx_sskk_image import ImageSet,FORM
        require(fmt==FORM,"SSKK image type")
        yield from ImageSet(source.read(i,j,kind)).rows()
    else:
        from gx_sskk import rows
        require(kind in ("sskk","sskkx") or
                kind=="bin" and source.game==12 and fmt in (0xc457b87e,0x3322f6e4),"SSKK model type")
        yield from rows(source,i,source.read(i,j,"" if kind=="bin" else kind),j)


def record(kind,key,offset,text,fields,*,link="",parent=None):
    row = dict(key=str(key),kind=kind,offset=offset,text=text,fields=fields)
    if link:
        row["link"] = link
    if parent is not None:
        row["parent"] = parent
    return row


def texture_link(source,i,path):
    """Only direct links to validated texture table records may leave the panel."""
    if source.game==12:
        from virtual_stars_material import locate,reference
        from virtual_stars_index import namespace
        path = path.removeprefix("original/")
        if re.fullmatch(r"[0-9]{3}/lut_[0-9]{2}",path):
            path = "SYSTEM/RES/GLOBAL/LUT/"+path
        ref = locate(source,i,path,"reference")
        if not ref and 1<=i<=14 and path.startswith("MODEL/ATTACH/"):
            # Later patch descriptors can name a prior patch's attachment.
            # Require the full resource name and one unique earlier owner.
            matches = []
            for owner in range(1,i):
                j = source.find(owner,"tex",key(namespace(owner)+path))
                if j is not None:
                    matches.append((owner,j))
            if len(matches)==1:
                ref = reference(source,*matches[0],path,"reference")
    else:
        from viir_material import locate
        path = qualified(i,path)
        ref = locate(source,i,path,"reference")
    return ref["path"] if ref and ref.get("role")!="missing" else ""


def neighbour(source,i,j,slot,path):
    """Keep the original SSKK path visible even if the shipped MDC supersedes it."""
    from virtual_stars_material import materials as bound
    table = source.table(i)[1]
    if not (j+2<len(table) and table[j+1][2]=="mdc" and table[j+2][2]=="mdl"
            and table[j][-2]==table[j+1][-2]==table[j+2][-2]):
        return
    entries = bound(source,i,j+2,source.read(i,j+2,"mdl"))
    refs = [ref for name,group in entries.values() if name==slot for ref in group
            if ref["role"]=="colour" and ref["original"].rsplit("/",1)[-1]==path.rsplit("/",1)[-1]+".dds"]
    if len(refs)==1:
        return refs[0]


def spelling(source,i,j,path):
    """Only accept a case variant when this model's own SSKK names it."""
    _,_,kind,address,_ = source.entry(i,j)[1]
    ext = "sskkx" if kind=="mdcx" else "sskk"
    other = source.find(i,ext,address)
    if other is None:
        return ""
    names = {name for name in tex_paths(i,source.read(i,other,ext))
             if name.casefold()==qualified(i,path).casefold()}
    return texture_link(source,i,names.pop()) if len(names)==1 else ""


def vec(values):
    require(all(math.isfinite(x) for x in values),"Material vector")
    return "   ".join(f"{x:.9g}" for x in values)


def materials(source,i,raw,member=None):
    names = bindings(raw)
    size,count,storage,length = struct.unpack_from("<4I",raw)
    strings = raw[-length:]
    def label(n):
        require(n<length and (not n or strings[n-1]==0),"MDC string")
        stop = strings.find(b"\0",n,min(n+1024,length))
        require(stop>n,"MDC label")
        return strings[n:stop].decode("ascii")
    table = 48+size
    start = table+52*count
    for k,name in enumerate(names):
        pos = table+52*k
        row = struct.unpack_from("<13I",raw,pos)
        shader,fields,offset,span = row[4:8]
        params = fields>>16
        shader = label(shader)
        require(offset+28+span<=storage and 12*params<=span,"MDC parameter block")
        block = start+offset+28
        prefix = struct.unpack_from("<7I",raw,block-28)
        details = f"{name}\n{shader}\n0x{block:X}   ·   {span} B   ·   × {params}"
        details += "\n"+"   ".join(f"0x{u:08X}" for u in row)
        details += "\n"+"   ".join(f"0x{u:08X}" for u in prefix)
        yield record("MDC",k,pos,name,details)
        for j in range(params):
            typ,data,field,register = struct.unpack_from("<HHII",raw,block+12*j)
            text = label(field)
            target = block+data
            require(12*params<=data<span,"MDC parameter offset")
            info = f"{name}   ·   {text}\n[{j}]   ·   0x{target:X}   ·   {typ}   ·   0x{register:08X}"
            link = ""
            if typ==15:
                require(data+16<=span,"MDC float4")
                value = vec(struct.unpack_from("<4f",raw,target))
                kind = "MDC_FLOAT4"
            else:
                require(typ==32 and data+12<=span,"MDC sampler")
                key,a,b = struct.unpack_from("<3I",raw,target)
                value = "∅" if key==0xffffffff else label(key)
                info += f"\n0x{key:08X}   ·   0x{a:08X}   ·   0x{b:08X}"
                if key!=0xffffffff:
                    link = texture_link(source,i,value)
                    if not link and source.game==21 and member is not None:
                        link = spelling(source,i,member,value)
                        if link:
                            info += "\nSSKK   ·   "+link
                kind = "MDC_TEXTURE"
            yield record(kind,f"{k}.{j}",target,text+"   "+value,info+"\n"+value,link=link,parent=k)
