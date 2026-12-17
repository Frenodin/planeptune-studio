"""Virtual Stars · GDAT 055 static stage geometry and CSH materials."""
import re
import struct
from classic_world import cell,check,np,png,Image


def key(path):
    value=37
    for ch in path:value=(37*value+ord(ch))&0xffffffff
    return value


def stages(s):
    rows=s.table(55)[1]
    result={}
    start=None
    for j,row in enumerate(rows):
        if row[2]=="cms":start=j
        if start is None or row[2]!="csd":continue
        ref=set(re.findall(rb"MODEL/MAP/(\d{4})/(\d{3})/",s.read(55,j,"csd")))
        if len(ref)==1:
            code,area=(v.decode() for v in ref.pop())
            name=f"MODEL/MAP/{code}/{area}/collision"
            if key(name)==rows[start][4]:
                result[name+".cms#"+str(start)]=(code,area,start,j)
        start=None
    return result


def colour(raw):
    x,y,fmt,z=struct.unpack_from("<HHII",raw)
    mode={0x1d004112:1,0x1d204112:3,0xcd004c12:1,0xcd204c12:3}.get(fmt)
    check(mode and not z and 0<x<=4096 and 0<y<=4096 and not (x%4 or y%4),"stage TEX "+hex(fmt))
    end=12+x*y//(2 if mode==1 else 1)
    check(end<=len(raw),"stage colour")
    return png(Image.frombytes("RGBA",(x,y),raw[12:end],"bcn",mode))


def geometry(raw,attachment=False,*,preview=False):
    text,pal,n,_,_,_,shapes,draws,vb,ib,layouts,morph,_=struct.unpack_from("<13I",raw)
    if attachment:
        check(0<n<=64 and 0<text<=4096 and not pal,"attachment layout")
    pos=52+text+pal+192*n+384*shapes
    start=pos+56*draws
    check((attachment or not (text or pal or n)) and not morph and 0<draws<=shapes<=4096 and
          start+vb+ib+layouts==len(raw),"stage MDL layout")
    offset=idx=base=0
    pieces=[]
    parts={}
    for j in range(draws):
        shape,amount,p,size,stride,q,length,kind,layout,_,_,mat,_,_=struct.unpack_from("<14I",raw,pos+56*j)
        check(amount and shape+amount<=shapes and p==offset and q==idx and size and length and
              (stride in (56,60,64,68) or (preview and attachment and stride==92)) and size%stride==0 and kind in (1,2) and
              size+p<=vb and length+q<=ib and length%(kind*6)==0,"stage draw")
        attr=start+vb+ib+layout*8
        if preview:
            # A second tangent frame and UV channel precede the end marker. The base colour uses UV0.
            check(stride in (60,92),"attachment stride")
            fields=((0,3,2,0),(12,3,2,2),(24,3,2,14))
            if stride==92:
                fields+=((36,3,2,12),(48,3,2,15),(60,3,2,13),(72,4,20,3),(76,2,2,8),(84,2,2,9))
            else:
                fields+=((36,3,2,15),(48,4,20,3),(52,2,2,8))
            expected=b"".join(struct.pack("<HHBBH",0,*field) for field in fields)+struct.pack("<4H",65535,0,0,0)
            check(raw.startswith(expected,attr),"attachment layout")
        uv=None
        for a in range(attr,min(attr+128,len(raw)-7),8):
            slot,at,dim,fmt,usage=struct.unpack_from("<HHBBH",raw,a)
            if slot==65535:break
            if (dim,fmt,usage)==(2,2,8):uv=at
        check(uv and uv+8<=stride,"stage UV")
        data=np.frombuffer(raw,"u1",size,start+p).reshape(-1,stride)
        pieces.append(np.hstack((data[:,:24],data[:,uv:uv+8])).view("<f4"))
        f=np.frombuffer(raw,"<u"+str(kind*2),length//(kind*2),start+vb+q).reshape(-1,3)
        check(f.max()<len(data),"stage faces")
        parts.setdefault(mat,[]).append(f.astype(np.int32)+base)
        base+=len(data)
        offset+=size
        idx+=length
    v=np.concatenate(pieces)
    check((offset,idx)==(vb,ib) and np.isfinite(v).all(),"stage coverage")
    return dict(vertices=v[:,:3],normals=v[:,3:6],uv=v[:,6:],parts={k:np.concatenate(f) for k,f in parts.items()})


def section(s,name,start,end):
    objects,images,meta=cell(s,name)
    rows=s.table(55)[1]
    index={r[4]:j for j,r in enumerate(rows) if r[2]=="tex"}
    for j in range(start,end):
        if rows[j][2]!="mdl":continue
        check(rows[j-1][2]=="mdc" and rows[j-1][4]==rows[j][4],"MDC")
        binding=s.read(55,j-1,"mdc")
        maps=[x.decode() for x in re.findall(rb"MODEL/MAP/[\w/.-]+",binding) if x.endswith(b"_c")]
        check(len(maps)==struct.unpack_from("<I",binding,4)[0],"MDC colour list")
        obj=geometry(s.read(55,j,"mdl"))
        textures={}
        for slot in obj["parts"]:
            ref=maps[slot]
            if ref not in images:
                try:images[ref]=colour(s.read(55,index[key(ref)],"tex"))
                except (KeyError,ValueError):
                    meta["missing"].append(ref)
                    images[ref]=None
            textures[slot]=ref
        objects.append((name+f"/mdl#{j}",obj,textures))
    return objects,images,meta


def cells(s,asset):
    groups=stages(s)
    code,selected,_,_=groups[asset.removeprefix("055/")]
    return code,selected,((area,section(s,name,a,b)) for name,(k,area,a,b) in groups.items() if k==code)
