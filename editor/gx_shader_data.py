"""Gx PSB/VSB/SPK descriptors, reflection names and public D3D interfaces."""
import struct
from donor_gbin import require
from gx_effect_data import record
from donor_unity_shader import dxbc


def unpack(data,pos,fmt):
    require(0<=pos<=len(data)-struct.calcsize("<"+fmt),"Gx shader extent")
    return struct.unpack_from("<"+fmt,data,pos)


def label(data,offset):
    require(0<=offset<len(data),"Gx name offset")
    end=data.find(b"\0",offset,offset+512)
    require(end>offset,"Gx name length")
    value=data[offset:end].decode("ascii")
    require(value.isprintable(),"Gx name")
    return value


def resources(data,base,stage):
    buffers,start,n,items,target,flags,creator=unpack(data,0,"7I")
    require(buffers<=256 and n<=4096 and items+32*n<=len(data)
            and start+24*buffers<=len(data) and target in (0xfffe0500,0xffff0500),"Gx RDEF layout")
    yield record("RDEF",stage,base,label(data,creator),f"{stage}   ·   {target:08X}   ·   {flags:08X}",
                 f"{buffers} buffers   ·   {n} bindings")
    for j in range(n):
        pos=items+32*j
        name,kind,form,dimension,samples,slot,count,flags=unpack(data,pos,"8I")
        yield record("BIND",f"{stage}.{j}",base+pos,label(data,name),
                     f"{stage}   ·   {slot} × {count}",f"{kind}   {form}   {dimension}   {samples}   {flags}")
    for j in range(buffers):
        pos=start+24*j
        name,count,values,size,flags,kind=unpack(data,pos,"6I")
        title=label(data,name)
        require(count<=4096 and values+40*count<=len(data),"Gx constant buffer")
        yield record("CBUFFER",f"{stage}.{j}",base+pos,title,
                     f"{stage}   ·   {size} B   ·   {count}",f"{flags}   {kind}")
        for k in range(count):
            p=values+40*k
            key,at,width,_,typ,*_=unpack(data,p,"10I")
            _,_,x,y,elements,*rest=unpack(data,typ,"6H6I")
            require(at+width<=size,"Gx constant extent")
            type_name=label(data,rest[-1]) if rest[-1] else f"{x} × {y}"
            yield record("FIELD",f"{stage}.{j}.{k}",base+p,label(data,key),
                         f"{stage}   ·   {title}   ·   {type_name}"+(f"[{elements}]" if elements else ""),
                         f"{at} + {width} B")


def interface(data,pos,size,stage):
    require(32<=size<=len(data)-pos,"Gx stage extent")
    body=data[pos:pos+size]
    parts=dxbc(body)
    require([p["stage"] for p in parts if "stage" in p]==[int(stage=="VS")],"Gx stage")
    for i,part in enumerate(parts):
        offset=part["offset"]
        title=part["name"]
        info=[f"{stage}   ·   {part['bytes']} B"]
        if "model" in part:
            info.append(f"{stage}   ·   {part['model']}")
        for name,index,system,kind,register,mask,used in part.get("semantics",()):
            info.append(f"{name}{index}   ·   r{register}   ·   {system}   {kind}   {mask:X}   {used:X}")
        yield record("DXBC",f"{stage}.{i}",pos+offset,title,*info)
        if title=="RDEF":
            p=offset+8
            yield from resources(body[p:p+part["bytes"]],pos+p,stage)


def params(raw,pos,head,stage):
    count=head[3]
    require(count==sum(head[4:8]) and count<=4096 and pos+80*count<=len(raw),"Gx stage parameters")
    for i in range(count):
        p=pos+80*i
        ident,kind,a,b,n=unpack(raw,p,"IIHHI")
        title=label(raw[p+16:p+80],0)
        yield record("PARAM",f"{stage}.{i}",p,title,f"{stage}   ·   {ident}",
                     f"{kind}   ·   {a}, {b}   ·   {n}")


def package(raw):
    hdr,_,_,inputs=unpack(raw,0,"4I")
    require(inputs<=128 and 16<=hdr<=len(raw),"Gx SPK header")
    p=16
    for i in range(inputs):
        n,=unpack(raw,p,"I")
        require(0<n<=512 and p+4+n<=hdr,"Gx SPK label length")
        path=raw[p+4:p+4+n].decode("cp932")
        require(path.isprintable(),"Gx SPK label")
        # A dependency may contain '../'. Display it literally and never
        # resolve, open or pass it to the filesystem.
        yield record("SPK_INPUT",i,p,path,"SPK")
        p+=4+n
    require(p==hdr,"Gx SPK label table")
    counts=unpack(raw,p,"15I")
    yield record("SPK","H",p,"SPK","   ".join(map(str,counts)))
    if counts[10]==0:
        pool=raw[p+60:p+60+counts[12]]
        q=p+188+len(pool)
        require(len(pool)==counts[12] and q+40*sum(counts[:2])+16*sum(counts[2:5])==len(raw)
                and sum(counts[:5])<=8192,"Gx SPK directory")

        def read_name(at):
            require(at<len(pool) and (not at or pool[at-1]==0),"Gx SPK string boundary")
            end=pool.find(b"\0",at,at+1024)
            require(end>=at,"Gx SPK string")
            return pool[at:end].decode("cp932")

        for table in (2,0,3,1,4):
            for i in range(counts[table]):
                a,b=unpack(raw,q,"QQ")
                fields=[read_name(b)]
                if table<2:
                    first,n=unpack(raw,q+16,"QQ")
                    require(first+n<=counts[4],"Gx SPK values")
                    fields.append(f"[4.{first}]   × {n}")
                yield record("SPK_OPTION",f"{table}.{i}",q,read_name(a),*fields)
                q+=40 if table<2 else 16
        return
    require(counts==(0,0,0,0,0,1,2,2,0,0,1,1,0,0,0),"Gx SPK layout")
    vs,unused,ps=(unpack(raw,p+offset,"16I") for offset in (632,696,760))
    require(unused[0]==unused[3]==0,"Gx SPK stages")
    p+=824
    for head,stage in ((vs,"VS"),(ps,"PS")):
        yield from interface(raw,p,head[0],stage)
        p+=(head[0]+15)&~15
    for head,stage in ((vs,"VS"),(ps,"PS")):
        p+=96
        yield from params(raw,p,head,stage)
        p+=80*head[3]
    require(p==len(raw),"Gx SPK end")


def data_rows(raw,kind):
    require(kind in ("spk","psb","vsb") and 16<=len(raw)<=4<<20,"Gx shader type")
    if kind=="spk":
        rows=list(package(raw))
    else:
        stage="VS" if kind=="vsb" else "PS"
        head=unpack(raw,0,"16I")
        size=head[0]
        require(64+size+80*head[3]==len(raw),"Gx shader end")
        rows=[record(kind.upper(),"H",0,stage,f"{size} B   ·   {head[3]}")]
        rows.extend(interface(raw,64,size,stage))
        rows.extend(params(raw,64+size,head,stage))
    for row in rows:
        row["key"]=row["kind"]+"."+row["key"]
    return rows
