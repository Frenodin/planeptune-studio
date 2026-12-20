"""Virtual Stars map sections with CSD scene objects and separate CMS collision channels."""
from functools import lru_cache
import re
import struct
from classic_world import cell,check,np,png
from viir_names import key


def stages(source,i,code):
    source.register(i)
    maps,models = {},{}
    pattern = re.compile(r"MODEL/MAP/"+code+r"/(\d{3})/(collision\.cms|model\d+\.mdl)")
    for j,row in enumerate(source.table(i)[1]):
        if row[2] not in ("cms","mdl"):
            continue
        m = pattern.fullmatch(source.label(i,j))
        if not m:
            continue
        if row[2]=="cms":
            check(m[1] not in maps,"duplicate CMS")
            maps[m[1]] = j
        else:
            models.setdefault(m[1],[]).append(j)
    return maps,models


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


def section(source,i,j,owner,origin,models,picture):
    from virtual_preview import surface
    from virtual_stars_material import colour
    from virtual_stars_layout import instances,layers
    objects,images,meta = cell(source,source.name(i,j))
    rows = source.table(owner)[1]
    end = next((k for k in range(origin+1,len(rows)) if rows[k][2] in ("csd","cms")),None)
    check(end and rows[end][2]=="csd" and 0<len(models)<=128 and origin<min(models)<=max(models)<end,
          "CSD section")
    scene = source.read(owner,end,"csd")
    stem = source.label(owner,origin).removesuffix("collision.cms")
    check(stem.encode("ascii") in scene,"CSD scene reference")
    placed = instances(source,owner,scene)
    for archive,k in [*((owner,k) for k in models),*placed]:
        view,labels = surface(source,archive,k)
        if (archive,k) in placed:
            view["instances"] = placed[archive,k]
        slots = {}
        for label,refs in labels.values():
            check(refs,"material")
            ref = refs[0]
            path = ref["path"]
            slots[label] = path
            if path not in images:
                if ref["role"]=="colour":
                    src = int(path.split("/",1)[0])
                    images[path] = picture(src,ref["index"]-source.starts[src])
                else:
                    images[path] = png(colour(source,refs))
        view["parts"] = {labels[slot][0]:tri for slot,tri in view["parts"].items()}
        objects.append((source.name(archive,k),view,slots))
    pairs = source.table(i)[1]
    check(j>0 and pairs[j-1][2]=="bin" and pairs[j-1][4]==pairs[j][4],"collision preset")
    meta["_colliders"] = layers(source.read(i,j,"cms"),source.read(i,j-1,""))
    return objects,images,meta


def cells(source,asset):
    from viir_image import texture
    m = re.fullmatch(r"(001|008|009|055|056)/MODEL/MAP/(\d{4})/(\d{3})/"
                     r"(?:collision\.cms|model\d+\.mdl)#(\d+)",asset)
    check(m,"Virtual Stars location")
    archive,code,chosen,j = m.groups()
    i = int(archive)
    maps,models = stages(source,i,code)
    check(source.name(i,int(j))==asset and chosen in maps and len(maps)<=128,"location identity")
    if i==1:
        # The 101 patch only changes the collision for 1000/050.
        owner = 55
        origins,models = stages(source,owner,code)
        check(maps.keys()<=origins.keys(),"CMS patch source")
    else:
        owner,origins = i,maps
    check(origins.keys()==models.keys(),"CMS model links")

    @lru_cache(maxsize=64)
    def picture(owner,entry):
        return png(texture(source.read(owner,entry,"tex")))

    return code,chosen,((area,section(source,i,k,owner,origins[area],models[area],picture))
                         for area,k in maps.items())
