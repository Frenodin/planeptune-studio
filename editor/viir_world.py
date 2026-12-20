"""Static VIIR dungeon sections and VR room with native CMS collision groups."""
from functools import lru_cache
import re
import struct
import numpy as np
from viir import check
from viir_mesh import surface
from viir_material import colour
from viir_image import texture
from world_collision import collider
from classic_world import cell,png


def flags(data,labels):
    """Read the explicit collision slot. Presets can be out of CMS order."""
    n = len(labels)
    check(len(data)>=16 and struct.unpack_from("<4I",data)==(110,0x150964aa,n+1,n),"collision presets")
    out = {}
    pos = 16
    for _ in range(n):
        check(pos+24<=len(data),"collision item")
        kind,_,_,index,_,length = struct.unpack_from("<6I",data,pos)
        pos += 24
        check(kind==0x86608bff and 0<=index<n and index not in out
              and pos+length+4<=len(data) and data[pos:pos+length]==labels[index],"collision label")
        pos += length
        desc, = struct.unpack_from("<I",data,pos)
        pos += 4+desc
        check(pos+8<=len(data),"collision description")
        mask, = struct.unpack_from("<I",data,pos)
        check(mask in (1,3,5,7),"collision flags")
        out[index] = mask
        pos += 8
    return out


def cms(data):
    """Gx triangle groups shared with Virtual Stars. Preset semantics differ by game."""
    check(len(data)>=56,"CMS header")
    v,f,a,b,tree,lo,hi,nv,nf,size,table,n,names,lengths = struct.unpack_from("<14I",data)
    check(v==56 and 0<nv<=2000000 and 0<nf<=6000000 and nf%3==0 and 0<n<=512
          and f==v+16*nv and a==f+4*nf and b==a+4*(nf//3) and b+4*(nf//3)<=tree
          and tree+size==lo and lo+16==hi and hi+16==table and table+4*n==names
          and names<lengths and lengths+4*n<=len(data),"CMS bounds")
    # The fourth word per point is an opaque tag and can be uninitialized.
    xyz = np.frombuffer(data,"<f4",nv*4,v).reshape(-1,4)[:,:3]
    indices = np.frombuffer(data,"<u4",nf,f).reshape(-1,3)
    counts = struct.unpack_from(f"<{n}I",data,table)
    sizes = struct.unpack_from(f"<{n}I",data,lengths)
    check(sum(counts)==nf and sum(sizes)==lengths-names and np.isfinite(xyz).all()
          and indices.max()<nv and all(k>0 and not k%3 for k in counts),"CMS groups")
    labels = []
    pos = names
    for length in sizes:
        labels.append(data[pos:pos+length])
        pos += length
    return xyz,indices,counts,labels


def layers(data,presets):
    xyz,indices,counts,labels = cms(data)
    mask = flags(presets,labels)
    result = {"ground":[],"camera":[]}
    pos = 0
    for j,count in enumerate(counts):
        end = pos+count//3
        group = collider(xyz,indices[pos:end])
        if group is not None:
            result["ground"].append(group)
            if mask[j]&2:
                result["camera"].append(group)
        pos = end
    check(result["ground"],"CMS empty")
    return result


def section(source,i,j,models,picture):
    from viir_layout import placement
    objects,images,meta = cell(source,source.name(i,j))
    check(0<len(models)<=128,"section models")
    layouts,instances = placement(source,i,j,models)
    if layouts:
        meta["_logic"] = layouts
    for k in [*models,*instances]:
        view,labels = surface(source,i,k)
        if k in instances:
            view["instances"] = np.asarray(instances[k])
        slots = {}
        for slot,(label,refs) in labels.items():
            ref = refs[0] if refs else {}
            path = ref.get("path",source.name(i,k)+"/"+label)
            slots[label] = path
            if path in images:
                continue
            if ref.get("role")=="colour":
                owner = int(path.split("/",1)[0])
                images[path] = picture(owner,ref["index"]-source.starts[owner])
            elif ref.get("role")=="constant":
                images[path] = png(colour(source,refs))
            else:
                images[path] = None
                meta["missing"].append(path)
        view["parts"] = {labels[slot][0]:tri for slot,tri in view["parts"].items()}
        objects.append((source.name(i,k),view,slots))
    _,row = source.entry(i,j)
    p = source.find(i,"collision",row[3])
    check(p is not None,"CMS preset")
    meta["_colliders"] = layers(source.read(i,j,"cms"),source.read(i,p,"collision"))
    return objects,images,meta


def cells(source,asset):
    match = re.fullmatch(r"(057|058|061|062)/(MODEL(?:_L)?/(?:MAP|ROOM)/(\d{4}))/(\d{3})/"
                         r"(?:collision\.cms|model\d+\.mdl)#(\d+)",asset)
    check(match,"location")
    archive,stem,code,chosen,j = match.groups()
    i,j = int(archive),int(j)
    source.register(i)
    check(source.name(i,j)==asset,"location identity")
    stages,models = {},{}
    pattern = re.compile(re.escape(stem)+r"/(\d{3})/(collision\.cms|model\d+\.mdl)")
    for k,row in enumerate(source.table(i)[1]):
        if row[2] not in ("cms","mdl"):
            continue
        m = pattern.fullmatch(source.label(i,k))
        if not m:
            continue
        if row[2]=="cms":
            check(m[1] not in stages,"duplicate CMS")
            stages[m[1]] = k
        else:
            models.setdefault(m[1],[]).append(k)
    check(chosen in stages and stages.keys()==models.keys() and len(stages)<=128,"CMS links")

    @lru_cache(maxsize=32)
    def picture(owner,entry):
        return png(texture(source.read(owner,entry,"tex")))

    return code,chosen,((area,section(source,i,k,models[area],picture)) for area,k in stages.items())
