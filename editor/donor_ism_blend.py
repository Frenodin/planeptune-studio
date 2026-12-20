"""Display-only ISM2 terrain blending and adjacent screen panels.

The authoritative model, source links, GLB and material IDs are untouched.
A renderer can interpolate the returned weights per pixel. The grouped
alternative is a bounded approximation for renderers with one image per draw.
"""
import base64
import io
import struct
import numpy as np
from PIL import Image
from donor_static import _layout
from donor_ism_materials import _decode,_tid,_safe
from classic_world import png


def vertex_alpha(raw,game):
    """Read the fourth component of ISM2 vertex attribute 3, not UV.w."""
    ps3=game in (15,16)
    u,c,sections=_layout(raw,ps3)
    result=[]
    total=0
    for node in c(sections[11]):
        geometry=c(node)[0]
        tag,_,_,_,n,stride=u(geometry,6)
        total+=n
        if tag!=89 or n<=0 or total>2_000_000:raise ValueError("ISM2 blend vertices")
        attrs={u(p)[0]:u(p,6) for p in c(geometry)}
        if 3 not in attrs:raise ValueError("ISM2 vertex colours")
        _,channels,fmt,step,offset,base=attrs[3]
        fmt&=65535
        size=1 if fmt==3 else 2
        if (fmt not in (3,18) or channels!=4 or step!=stride or stride>128 or
                offset+size*4>stride or base+stride*n>len(raw)):
            raise ValueError("ISM2 vertex colour layout")
        dtype="u1" if fmt==3 else ">f2" if ps3 else "<f2"
        values=np.ndarray((n,),dtype,raw,base+offset+3*size,(step,)).astype(np.float32)
        if fmt==3:values/=255
        if not (np.isfinite(values).all() and values.min()>=0 and values.max()<=1):
            raise ValueError("ISM2 blend weights")
        result.append(values)
    return np.concatenate(result)


def layers(raw,game,view,bindings):
    """Return original names and the measured factor of the second sampler."""
    alpha=None
    for slot,leaves in view.get("diffuseSamplers",{}).items():
        if slot not in bindings or len(leaves)!=2 or not all(map(_safe,leaves)):continue
        one,two=map(_tid,leaves)
        if one==two:continue
        root,_,leaf=bindings[slot].rpartition("/")
        if not root or leaf not in (one,two):continue
        if alpha is None:
            alpha=vertex_alpha(raw,game)
            if len(alpha)!=len(view["vertices"]):raise ValueError("ISM2 blend topology")
        # Paired PC and PS3 terrain with matching UVs stores complementary
        # masks, except for the floor set that retained its original order.
        invert=game in (15,16) and {one,two}!={"m06_floor01_c.tid","m06_floor02_c.tid"}
        yield slot,root+"/"+one,root+"/"+two,1-alpha if invert else alpha


def partition(faces,alpha,steps=8):
    """Group each original triangle once. No new vertices or renumbered slots."""
    if not 1<=steps<=16:raise ValueError("ISM2 blend steps")
    weights=np.rint(alpha[faces].mean(axis=1)*steps).astype(np.int32)
    return {int(i):faces[weights==i] for i in np.unique(weights)}


def _cost(data):
    with Image.open(io.BytesIO(data)) as im:
        return max(len(data),im.width*im.height*4)


def groups(raw,game,view,bindings,images,read,*,steps=8):
    """Return a separate draw list keyed by original slot plus additional PNGs.

    If a secondary image is absent, or would put the preview over budget,
    leave that slot to the normal single-image path. The caller retains its
    original image and can continue to inspect every source reference.
    """
    if len(view["vertices"])>2_000_000:raise ValueError("ISM2 preview vertices")
    draws={}
    extra={}
    used=sum(_cost(data) for data in images.values() if data)
    if len(images)>=256 or used>=100<<20:return draws,extra
    for slot,one,two,alpha in layers(raw,game,view,bindings):
        faces=view["parts"][slot]
        parts=partition(faces,alpha,steps)
        batch={}
        try:
            def data(key):
                return batch.get(key) or extra.get(key) or images.get(key)
            for key in (one,two):
                if not data(key):batch[key]=png(_decode(read(key),game))
            a,b=(Image.open(io.BytesIO(data(k))).convert("RGBA") for k in (one,two))
            size=max(a.size,b.size,key=lambda s:s[0]*s[1])
            scale=min(1.,512/max(size))
            target=tuple(max(1,round(n*scale)) for n in size)
            a,b=(im.resize(target,Image.Resampling.LANCZOS) for im in (a,b))
            draw=[]
            for weight,indices in parts.items():
                key=one if weight==0 else two if weight==steps else f"blend/{one}/{two}/{weight}/{steps}"
                if not data(key):batch[key]=png(Image.blend(a,b,weight/steps))
                draw.append((key,indices))
            cost=sum(map(_cost,batch.values()))
            if len(images)+len(extra)+len(batch)>256 or used+cost>100<<20:continue
            extra.update(batch)
            draws[slot]=draw
            used+=cost
        except (ValueError,KeyError,IndexError,OSError,struct.error):
            continue
    return draws,extra


def display(result,game,view,bindings,images,read,path):
    """Derive WPF preview draws without replacing the source model or its IDs."""
    if (game==4 and path=="model/map/0900/003/model03.ism2" and
            len(result.get("meshes",()))==1 and "_adjacentDisplay" in view):
        # The foreground lives in model05 and has its own UVs. Keep it
        # selectable and leave model03's missing-map diagnostic intact.
        from donor_model import pack
        layer,pixels,target=view["_adjacentDisplay"]
        token="m09_display_03"
        textures=result["textures"]
        if token in textures or len(textures)>=256:return result
        packed=pack([("",layer,dict.fromkeys(layer["parts"],token))],{token:pixels})
        mesh,=packed["meshes"]
        part,=mesh["parts"]
        image=packed["textures"][part["texture"]]
        part.update(texture=token,sourceMaps=[target])
        return dict(result,meshes=[result["meshes"][0],mesh],textures={**textures,token:image})
    if ("/map/" not in path or len(result.get("meshes",()))!=1 or
            not any(len(v)==2 for v in view.get("diffuseSamplers",{}).values())):
        return result
    try:
        draws,extra=groups(read(path),game,view,bindings,images,read)
    except (ValueError,KeyError,IndexError,OSError,struct.error):
        return result
    if not draws:return result
    mesh=result["meshes"][0]
    textures=dict(result["textures"])
    keys={bindings[part["sourcePart"]]:part["texture"] for part in mesh["parts"]}
    parts=[]
    for i,part in enumerate(mesh["parts"]):
        slot=part["sourcePart"]
        if slot not in draws:
            parts.append(part)
            continue
        for index,(key,faces) in enumerate(draws[slot]):
            if key not in keys:
                token="blend"+str(len(textures))
                if token in textures or key not in extra or len(textures)>=256:return result
                keys[key]=token
                textures[token]=base64.b64encode(extra[key]).decode("ascii")
            copy=dict(part,blendParent="ism2/"+str(i),texture=keys[key],
                      indices=base64.b64encode(faces.astype("<i4",copy=False).tobytes()).decode("ascii"))
            if index:copy.pop("sourceMaps",None)
            parts.append(copy)
    return dict(result,meshes=[dict(mesh,parts=parts)],textures=textures)
