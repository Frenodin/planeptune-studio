"""Compose the selected VIIR ANM face cells in the original TEX UV convention."""
from viir_data import anm_table,layer
from viir import check
from viir_names import key
from viir_image import texture
from PIL import Image
import struct
from functools import lru_cache

def layout(source,form):
    base = (form.get("face") or form["mesh"]).rsplit("/",1)[0]+"/FACE/"
    i = form["archive"]
    j = source.find(i,"anm",key(base+"face"))
    check(j is not None,"face ANM")
    raw = source.read(i,j,"anm")
    table = anm_table(raw)
    @lru_cache(maxsize=4)
    def layer_image(name):
        stem = name.removesuffix(".tid")
        num = form.get("textureSet") or 1
        for variant in (num,1):
            t = source.find(i,"tex",key(base+f"{variant:03}/"+stem))
            if t is not None:
                return texture(source.read(i,t,"tex")).convert("RGBA")
        raise ValueError(f"VIIR · {base}{name}")
    return raw,table,layer_image

def frame(layout,pose,blink=False,speech=None):
    raw,table,image = layout
    order,version,count,_,_,names = table
    check(0<=pose<count,"ANM pose")
    refs = struct.unpack_from(order+"22i",raw,8+pose*96)
    result = None
    for index in refs[:8]:
        if index==-1:
            continue
        name,part,c,r,cell,x,y,w,h = layer(raw,table,index)
        if blink and part in (3,4):
            base, = struct.unpack_from(order+"i",raw,8+4*part)
            neutral = layer(raw,table,base)[4]
            cell = (48 if neutral>=32 else 16)+neutral%2
        if speech is not None and part==7:
            name,part,c,r,cell,x,y,w,h = layer(raw,table,refs[12+speech])
        check(0<w<=2048 and 0<h<=2048 and int(w)==w and int(h)==h
              and 0<=x<=4096 and 0<=y<=4096 and cell<c*r,"ANM dimensions")
        if result is None:
            result = Image.new("RGBA",(int(w),int(h)))
        img = image(name)
        tw,th = img.width//c,img.height//r
        u,v = (cell%c)*tw,(cell//c)*th
        patch = img.crop((u,v,u+tw,v+th)).resize((int(w),int(h)))
        result.alpha_composite(patch,(int(x-w/2),int(y-h/2)))
    check(result is not None,"ANM frame")
    return result


def select(source,form,options,images):
    pose = int(options.get("pose") or 0)
    moving = options.get("expressive") and options.get("motion")
    if not moving and not pose:
        return
    check("face_c" in images,"face material")
    layers = layout(source,form)
    if not moving:
        images["expression" if options.get("motion") else "face_c"] = frame(layers,pose)
        return
    cells = [frame(layers,pose,blink,speech) for blink in (False,True) for speech in (None,2,4)]
    check(cells[0].tobytes()!=cells[3].tobytes(),"ANM eyelids")
    check(cells[0].tobytes()!=cells[2].tobytes(),"ANM mouth")
    extra = [frame(layers,pose,blink,speech) for blink in (False,True) for speech in (1,3)]
    if len({cell.tobytes() for cell in cells[:3]+extra[:2]})>=4:
        cells.extend(extra)
    for k,cell in enumerate(cells):
        images[f"animated{k}"] = cell
