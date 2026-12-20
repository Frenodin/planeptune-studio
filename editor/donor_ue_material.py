"""Resolve authored 4GO material parameters and texture dependencies for the viewer."""
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import PurePosixPath
import re

from donor_gbin import require
from donor_ue_core import MATERIALS, TEXTURES, native, read_package, reference
from donor_ue_texture import Texture
from four_go import ARCHIVE


@dataclass(frozen=True)
class Surface:
    label: str
    primary: str
    maps: tuple = field(hash=False)
    outline: bool
    colour: tuple = ()
    baked: bytes = field(default=b"",repr=False,compare=False)
    recipe: str = ""
    params: tuple = ()
    note: str = ""


def _role(parameter, path):
    key = parameter.lower()
    stem = PurePosixPath(path).stem.lower().removesuffix("_tex")
    if "nomal" in key or "normal" in key or "normal" in stem or re.search(r"_(n|nm)\d*$",stem):
        return "normal"
    if key in ("colortexture","texture","basecolor","albedo","diffuse","water_basetex_param"):
        return "colour"
    if "emission" in key or "emissive" in key or re.search(r"_(e|emi|emissive)\d*$",stem):
        return "emission"
    if ("parametertexture" in key or "shadow" in key or "mask" in key or
            re.search(r"_(par|m|msk|ao|hm|rg|hl|nrm|spe|sp|mask|roughness)\d*$",stem)):
        return "mask"
    if key.startswith("basecolor") or re.search(r"_(d|diff|diffuse|c|color)\d*$",stem):
        return "colour"
    return "reference"


def _layer(source,path):
    if not hasattr(source,"_ue_layers"):
        source._ue_layers = {}
    if path in source._ue_layers:
        return source._ue_layers[path]
    pkg = read_package(source,path)
    objects = [row for row in pkg.exports if row.kind in MATERIALS]
    require(len(objects)==1, "Material export")
    obj = objects[0]
    props,_ = native(pkg,obj)
    parent = reference(source,props.get("Parent",""))
    refs = {}
    expr = {}
    colours = {}
    direct = set()
    alpha = set()
    for item in props.get("TextureParameterValues",{}).get("TextureParameterValue",()):
        if item.get("ParameterValue") and "ParameterName" in item:
            refs[item["ParameterName"]] = item["ParameterValue"]
    for item in props.get("VectorParameterValues",{}).get("VectorParameterValue",()):
        value = item.get("ParameterValue",{}).get("LinearColor")
        if value and "ParameterName" in item:
            colours[item["ParameterName"]] = value
    for name in ("BaseColor","EmissiveColor","Normal","Opacity","OpacityMask"):
        for desc in props.get(name,{}).values():
            if isinstance(desc,dict) and desc.get("expression") not in (None,"None"):
                expr.setdefault(desc["expression"],name)
                if name in ("OpacityMask","Opacity") and desc.get("output")==4:
                    alpha.add(desc["expression"])
    for entry in pkg.exports:
        if not entry.kind.startswith("MaterialExpression"):
            continue
        if "Texture" in entry.kind:
            item,_ = native(pkg,entry)
            if item.get("Texture"):
                key = item.get("ParameterName") or expr.get(entry.name) or entry.name
                if key in ("Opacity","OpacityMask") and entry.name in alpha:
                    key += ".A"
                refs.setdefault(key,item["Texture"])
                if expr.get(entry.name) == "BaseColor":
                    direct.add(key)
        elif entry.kind == "MaterialExpressionVectorParameter":
            item,_ = native(pkg,entry)
            value = item.get("DefaultValue",{}).get("LinearColor")
            if value:
                key = item.get("ParameterName") or expr.get(entry.name) or entry.name
                colours.setdefault(key,value)
                if expr.get(entry.name) in ("BaseColor","EmissiveColor"):
                    direct.add(key)
    linked = {reference(source,v) for v in refs.values()}
    for j,item in enumerate(pkg.imports,1):
        if item.kind not in TEXTURES:
            continue
        ref = pkg.path(-j)
        tex = reference(source,ref)
        if tex and tex not in linked:
            refs[f"{item.name} #{j}"] = ref
            linked.add(tex)
    result = obj.name,parent,refs,colours,direct
    source._ue_layers[path] = result
    return result


def surface(source, path):
    if not path:
        return Surface("None","",(),False)
    selected = path
    refs,colours,direct = {},{},set()
    seen = set()
    label = None
    while path:
        require(path not in seen and len(seen)<32, "Material parent cycle")
        seen.add(path)
        name,path,values,tints,base = _layer(source,path)
        label = label or name
        for key,value in values.items():
            refs.setdefault(key,value)
        for key,value in tints.items():
            colours.setdefault(key,value)
        direct.update(base)
    maps = []
    used = set()
    candidates = []
    for key,value in refs.items():
        path = reference(source,value)
        if not path or path in used:
            continue
        used.add(path)
        role = _role(key,path)
        if key in direct and role == "reference":
            role = "colour"
        if role=="colour":
            rank = 0 if key.lower() == "colortexture" else 1 if key in direct else 2
        elif role == "reference" and not re.search(r"(?:noise|detail|shadow|mask|gradient|lut|ramp)",path,re.I):
            rank = 3
        elif role == "emission":
            rank = 4
        elif key in ("Opacity.A","OpacityMask.A") and not re.search(r"_(?:alpha|mask|msk|m)(?:_tex)?\.uasset$",path,re.I):
            # Leaf cards often select alpha for the cutout and RGB through a cooked multiply node.
            rank = 5
        else:
            rank = 9
        if rank < 9:
            candidates.append((rank,len(maps),path))
        index = source.rows[path][0]
        maps.append(dict(game=13,archive=ARCHIVE,index=index,path=f"{path}#{index}",original=key,role=role))
    primary = ""
    if candidates:
        _,slot,primary = min(candidates)
        if maps[slot]["role"] == "reference" or maps[slot]["original"] in ("Opacity.A","OpacityMask.A"):
            maps[slot]["role"] = "colour"
    colour = next((v for k,v in colours.items() if k in direct or k.lower() in (
        "color","colour","bodycolor","basecolor","base color","colorbase","colobase","lightcolor",
        "diffuse","tint","emissivecolor")),())
    result = Surface(label,primary,tuple(maps),"outline" in label.lower(),colour)
    if not primary and not colour and len(seen)==1:
        from donor_ue_colour import complete
        return complete(source,selected,result)
    return result


def material_key(material):
    if material.recipe:
        return "ue4/"+material.recipe+"/"+material.label
    return material.primary or ("rgba:"+repr(material.colour) if material.colour else material.label)


def diffuse(source, material, limit=1024):
    """Cache only small rendered PNGs, never the source packages or full-resolution pixels."""
    if material.baked:
        return material.baked
    if not hasattr(source,"_ue_diffuse"):
        source._ue_diffuse = OrderedDict()
        source._ue_diffuse_size = 0
    cache = source._ue_diffuse
    key = (material.primary,material.colour if not material.primary else (),limit,material.recipe,material.params)
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    from classic_world import png
    if material.recipe:
        from donor_ue_bake import preview
        result = png(preview(source,material,limit),limit=limit)
    elif material.primary:
        pkg = read_package(source,material.primary)
        textures = [obj for obj in pkg.exports if obj.kind in TEXTURES]
        require(len(textures)==1, "Diffuse texture export")
        tex = Texture(pkg,textures[0])
        result = png(tex.decode(tex.fit(limit)),limit=limit)
    elif material.colour:
        from PIL import Image
        rgb = tuple(round(255*max(0,min(1,value))**(1/2.2)) for value in material.colour[:3])
        result = png(Image.new("RGB",(2,2),rgb))
    else:
        return None
    cache[key] = result
    source._ue_diffuse_size += len(result)
    while source._ue_diffuse_size > 64 << 20:
        source._ue_diffuse_size -= len(cache.popitem(last=False)[1])
    return result
