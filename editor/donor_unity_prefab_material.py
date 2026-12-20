"""Material maps for Unity prefab previews, with per-slot UVs and authored masks."""
import base64
from dataclasses import dataclass

import numpy as np
from PIL import Image

from classic_world import png
from donor_gbin import require
from donor_unity_preview import _DIFFUSE, _maps, _role
from donor_unity_skin import _identity


@dataclass
class Surface:
    name: str
    material: object
    maps: dict
    primary: str
    colour: object
    palette: object
    clip: str
    recovered: str = ""

    def uv(self):
        if not self.primary:
            return 1.,1.,0.,0.
        texture = self.maps[self.primary][1]
        scale,offset = texture.m_Scale,texture.m_Offset
        return scale.x,scale.y,offset.x,offset.y

    def links(self,catalog,*,render=False):
        result = []
        for prop,(obj,_) in sorted(self.maps.items(),key=lambda item:item[0]!=self.primary):
            item = catalog.link(obj)
            if item is None:
                # The public RomFS index exposes only the active layer. A material
                # may still reference a texture in an earlier, inactive CAB.
                item = dict(path=f"{obj.assets_file.name}/{obj.path_id}/{obj.peek_name()}")
                if render:
                    item["embedded"] = base64.b64encode(png(catalog.texture(obj).copy())).decode("ascii")
            role = _role(prop,self.primary)
            if role=="reference" and "emiss" in prop.lower():
                role = "emission"
            if self.recovered:
                item["materialArchive"] = self.recovered
            result.append(dict(item,original=prop,role=role))
        return result

    def image(self,catalog,limit):
        if self.material is None:
            return None
        def read(prop):
            obj = self.maps[prop][0]
            tex = obj.read()
            side = max(tex.m_Width,tex.m_Height)
            level = 0
            while side>limit and level+1<(tex.m_MipCount or 1):
                level += 1
                side >>= 1
            return catalog.texture(obj,level)
        if self.primary:
            image = read(self.primary).copy()
            if catalog.source.game==19 and self.primary=="_BaseMap":
                image.putalpha(255)
        elif self.colour is not None:
            colour = self.colour
            rgb = tuple(max(0,min(255,round(value*255))) for value in (colour.r,colour.g,colour.b))
            mask = "_ColoringMask" if self.palette else self.clip
            size = read(mask).size if mask else (4,4)
            image = Image.new("RGBA",size,rgb+(255,))
        else:
            return None
        if self.palette:
            from unlimited_switch import palette
            palette(image,read("_ColoringMask"),self.palette)
        if self.clip:
            alpha = read(self.clip).getchannel("R")
            image.putalpha(alpha.resize(image.size))
        image.thumbnail((limit,limit),Image.Resampling.LANCZOS)
        return png(image)

    def bind(self,catalog,images,limit):
        if not self.material:
            return self.name
        # Identical surfaces can share a preview. Different tints or clipping
        # masks must retain distinct output even when the diffuse map is shared.
        obj = self.material if self.palette or self.clip or not self.primary else self.maps[self.primary][0]
        key = obj.assets_file.name+"#"+str(obj.path_id)
        if key not in images:
            cache = catalog.colours
            item = key,limit
            if item not in cache:
                cache[item] = self.image(catalog,limit)
                while len(cache)>1 and (len(cache)>128 or sum(len(a or b"") for a in cache.values())>32<<20):
                    cache.pop(next(iter(cache)))
            images[key] = cache[item]
        return key


def material(catalog,obj,label):
    if obj is None:
        return Surface(label,None,{},"",None,None,"")
    ident = _identity(obj)
    if ident not in catalog.validated:
        require(obj.type.name=="Material", "Unity material")
        source = obj.read()
        recovered = ""
        props = source.m_SavedProperties
        if not source.m_Shader.path_id and not props.m_TexEnvs and not props.m_Colors:
            patch = catalog.patched_material(obj)
            if patch is not None:
                obj = patch
                recovered = catalog.locations[patch.assets_file.name][1]
        maps = _maps(catalog,obj)
        extra = ("_BaseMap",) if catalog.source.game==19 else ()
        primary = next((name for name in extra+_DIFFUSE+("_Tex00","Tex00") if name in maps),"")
        colours = dict(obj.read().m_SavedProperties.m_Colors)
        colour = next((colours[k] for k in ("_BaseColor","_Color","_EmissiveColor","_EmissionColor","_WaterColor")
                       if k in colours),None)
        palette = None
        if "_ColoringMask" in maps and all("_PartsColor"+str(i) in colours for i in range(4)):
            palette = colours
        clip = next((key for key in ("_TransparencyMask","_ClippingMask") if key in maps),"")
        catalog.validated[ident] = Surface(obj.peek_name() or label,obj,maps,primary,colour,palette,clip,recovered)
    return catalog.validated[ident]


def split_uv(uv,faces,slots):
    """Split only shared vertices with conflicting UV transforms."""
    transforms = {i:slots[i].uv() for i in faces}
    require(np.isfinite(list(transforms.values())).all(), "Unity UV transform")
    if len(set(transforms.values()))==1:
        sx,sy,dx,dy = next(iter(transforms.values()))
        return uv*(sx,sy)+(dx,dy),faces,None
    indices,groups = [],{}
    for i,triangles in faces.items():
        groups.setdefault(transforms[i],[]).append(i)
    output = uv.copy()
    occupied = np.zeros(len(uv),bool)
    reorder = np.arange(len(uv))
    mapped = {}
    count = len(uv)
    for (sx,sy,dx,dy),keys in groups.items():
        ids = np.unique(np.concatenate([faces[k].ravel() for k in keys]))
        shared = ids[occupied[ids]]
        occupied[ids] = True
        if len(shared):
            extra = uv[shared]*(sx,sy)+(dx,dy)
            output = np.concatenate((output,extra))
            reorder[shared] = np.arange(count,count+len(shared))
            count += len(shared)
            require(count<=2000000, "Unity UV vertex count")
            indices.append(shared)
        new = reorder[ids]
        output[new] = uv[ids]*(sx,sy)+(dx,dy)
        for key in keys:
            mapped[key] = reorder[faces[key]]
    order = np.concatenate((np.arange(len(uv)),*indices)) if indices else None
    return output,{i:mapped[i] for i in faces},order
