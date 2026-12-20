"""Static colour inputs retained by the 4GO UE4 cook.

An expression name in the tagged BaseColor property need not have an export.
Read its serialized uniform values. Special operations are restricted to the
material revisions checked against the local-mesh variant of their base pass.
No shader is run and no other installation is consulted.
"""
from dataclasses import replace
from math import isfinite
from struct import error as StructError, pack, unpack_from

from donor_gbin import require
from donor_ue_core import native, read_package, reference


# The material StateId is assigned by UE when the graph changes. Each entry
# describes a specific base pass, never a guess based on a texture suffix.
_PASSES = {
    "DefaultMaterial": ("fd8b5da65f148848bb1b8c00e400bc59", "grid", "ueGrid"),
    "WorldGridMaterial": ("75cf23d29e05514fae96cbf276456754", "grid", "ueGrid"),
    "map04_obj04_MAT": ("7f84ad803489b94c9208714f842858ba", "shelf", "ueMask"),
    "map04_obj02_MAT": ("3cf7dea737fabb4380473c5151466221", "top", "ueMask"),
    "map04_obj00_MAT": ("7f4a9099627c9a44a8c4246e0213e003", "gradient", "ueGradient"),
    "FlattenHeightMat": ("27b87d9205a63544a76c3c15331a5bc9", "emissive", "ueEmission"),
    "EF_Rance00_MAT": ("6ba5c1c1b3e37640a35c0e0684a3e66b", "vertex", "ueVertex"),
    "EF_TubeRibbon00_MAT": ("a9b0c15e2f84364fbbc954dfcfd72bf2", "hidden", "ueHidden"),
    "EF_TailLight00_MAT": ("95e0f981c04c1042b24f0dabf17ebe7b", "rim", "ueFacing"),
    "EF_GuardBlake00_MAT": ("a63a05e7ceeb5b4484d48626b0da3172", "guard", "ueFacing"),
    "EF_Pl00_Weapon00_MAT": ("6dada410b043bb42a5d3035d99fe134b", "weapon", "ueFacing"),
    "EF_DemoFeelings00_MAT": ("d552adf42b3d4d4da0555e6e03042bf3", "boost", "ueParticle"),
    "EF_Stan00_MAT": ("d8e827010277e54fa47d61c58b1815cb", "boost", "ueParticle"),
    "EF_PL03_ExCircle08_MAT": ("9b88504e1680aa49b7774bf29d5ba7bc", "circle", "ueParticle"),
    "EF_Grass00_MAT": ("a016f570b1d2584294155311e76b5111", "particle", "ueParticle"),
    "GenericHMDMaterial": ("a70caae80734654399c3e4e6a4b92e2c", "constant", "ueConstant"),
    "M_ChromeBall": ("0f73ecc9fc4ca84fb3c113fea011aa0c", "constant", "ueConstant"),
    "M_ClearCoat": ("94ac17ca43b06c4db33385f3ed29a82d", "constant", "ueConstant"),
    "M_ClearCoatBlack": ("4d2dd57df1c83f4e98333ec664efb7db", "constant", "ueConstant"),
    "M_GreyBall": ("1803fce73c3deb409cab28b84ad25777", "constant", "ueConstant"),
    "map02_cmn_a_M": ("3feb2f0e836a744187086bcaaf49857f", "constant", "ueConstant"),
    "map04_obj00_color_MAT": ("f10906f16cb109409011558a09c22e75", "constant", "ueConstant"),
    "TutorialTPP_Mat": ("5cef959f4c565a4c896d5c4b787d5aee", "constant", "ueConstant"),
}


def _vectors(pkg, start, end, count):
    """Decode only the bounded initial table of linear colour expressions."""
    raw = pkg.raw
    p = start
    budget = 128

    def take(n):
        nonlocal p
        require(p+n <= end, "UE4 vector extent")
        p += n
        return p-n

    def read(depth=0):
        nonlocal budget
        budget -= 1
        require(budget>=0 and depth<10, "UE4 vector nesting")
        op = pkg.fname(take(8))
        if op in ("FMaterialUniformExpressionVectorParameter","FMaterialUniformExpressionConstant"):
            param = op.endswith("VectorParameter")
            name = pkg.fname(take(8)) if param else ""
            v = unpack_from("<4f",raw,take(16))
            require(all(isfinite(x) for x in v), "UE4 vector value")
            if not param:
                require(raw[take(1)] in (1,2,4,8,15), "UE4 constant width")
            return name,v
        if op=="FMaterialUniformExpressionComponentSwizzle":
            name,child = read(depth+1)
            start = take(5)
            swizzle = raw[start:start+5]
            n = swizzle[4]
            require(1<=n<=4 and max(swizzle[:n])<len(child), "UE4 colour channels")
            return name,tuple(child[i] for i in swizzle[:n])
        require(op=="FMaterialUniformExpressionFoldedMath", "UE4 vector operation")
        _,left = read(depth+1)
        _,right = read(depth+1)
        mode = raw[take(1)]
        require(mode<=2, "UE4 vector operation")
        return "",tuple((x+y,x-y,x*y)[mode] for x,y in zip(left,right))

    return [read() for _ in range(count)]


def _uniforms(pkg,obj,props,p,head=None):
    raw = pkg.raw
    end = min(obj.offset+obj.size,p+32768)
    require(p+32<=end and unpack_from("<4I",raw,p)==(2,1,1,0) and
            props.get("StateId",{}).get("Guid")==raw[p+16:p+32].hex(), "UE4 cooked material state")
    name = obj.name.encode("ascii")+b"\0"
    label = pack("<I",len(name))+name
    first = raw.find(label,p+32,end)
    require(first>=0 and first+len(label)+4<=end, "UE4 material vector label")
    at = first+len(label)
    n, = unpack_from("<I",raw,at)
    require(4<=n<=16 and (head is None or head<=n), "UE4 material vector count")
    vectors = _vectors(pkg,at+4,end,head or n)
    require(vectors[0]==("SelectionColor",(0.,0.,0.,1.)) and
            vectors[1]==("SelectionColor",(0.,0.,0.)), "UE4 material selection")
    return vectors


def _input(props,key):
    return props.get(key,{}).get("ColorMaterialInput",{}).get("expression","")


def _texture(material,leaf):
    matches = [r["path"].rsplit("#",1)[0] for r in material.maps if r["role"]=="mask" and
               r["path"].rsplit("#",1)[0].rsplit("/",1)[-1]==leaf+".uasset"]
    require(len(matches)==1, "UE4 colour input")
    return matches[0]


def _resolve(source,path,material):
    pkg = read_package(source,path)
    entries = [o for o in pkg.exports if o.kind=="Material" and o.name==material.label]
    if len(entries)!=1:
        return material
    obj, = entries
    props,p = native(pkg,obj)
    name = obj.name
    base = _input(props,"BaseColor")
    state,recipe,note = _PASSES[name]
    if props.get("StateId",{}).get("Guid")!=state:
        return material
    if recipe=="constant":
        # A folded constant reaches the base colour through SelectionColor.
        # The unselected result is the last vector for these passes.
        if not base.startswith("MaterialExpressionConstant") or material.maps:
            return material
        vectors = _uniforms(pkg,obj,props,p)
        require(len(vectors)==(5 if name=="map02_cmn_a_M" else 6), "UE4 constant layout")
        value = vectors[-1][1]
        require(len(value)==3 and all(0<=x<=1 for x in value), "UE4 base colour")
        return replace(material,colour=value,recipe=recipe,note=note)

    params = ()
    if recipe=="grid":
        mask = _texture(material,"T_Default_Material_Grid_M")
        require(base.startswith("MaterialExpressionMultiply_") and
                mask=="Engine/Content/EngineMaterials/T_Default_Material_Grid_M.uasset", "UE4 grid")
        samples = [native(pkg,o)[0] for o in pkg.exports if o.kind=="MaterialExpressionTextureSample"]
        inputs = [v for v in samples if reference(source,v.get("Texture",""))==mask and
                  v.get("SamplerType")=="SAMPLERTYPE_LinearColor"]
        require(len(inputs)==3,"UE4 grid samples")
        params = (mask,)
    elif recipe in ("top","shelf"):
        mask = _texture(material,name.removesuffix("_MAT")+"_m_TEX")
        vectors = _uniforms(pkg,obj,props,p)
        high,low = ("ColorBottom","ColorTop") if recipe=="top" else ("ColorMetal","ColorShelf")
        require(len(vectors)==9 and vectors[7][0]==high and vectors[8][0]==low and
                len(vectors[7][1])==len(vectors[8][1])==3, "UE4 mask inputs")
        params = mask,vectors[7][1],vectors[8][1]
    elif recipe=="emissive":
        value = _uniforms(pkg,obj,props,p,3)[2][1]
        require(len(value)==3 and _input(props,"EmissiveColor").startswith("MaterialExpressionConstant"),
                "UE4 emission")
        return replace(material,colour=value,recipe=recipe,note=note)
    elif recipe=="circle":
        maps = [r["path"].rsplit("#",1)[0] for r in material.maps if
                r["path"].rsplit("#",1)[0]=="Effect/Textures/EF_PL03_Noise00.uasset"]
        require(len(maps)==1 and _input(props,"EmissiveColor").startswith("MaterialExpressionParticleColor"),
                "UE4 circle colour")
        params = (maps[0],)
    elif recipe in ("boost","particle"):
        # In the cooked local-vertex-factory pass, there is no emitter. The
        # particle colour input is 1 and the boost on these two effects is 10.
        require("MaterialExpressionParticleColor" in pkg.names, "UE4 standalone particle")
        value = 10. if recipe=="boost" else 1.
        return replace(material,colour=(value,)*3,recipe=recipe,note=note)
    elif recipe=="hidden":
        require(props.get("BlendMode")=="BLEND_Masked" and
                props.get("OpacityMask",{}).get("ScalarMaterialInput",{}).get("expression")==
                _input(props,"EmissiveColor")=="MaterialExpressionConstant_0", "UE4 hidden triangle")
        require(_uniforms(pkg,obj,props,p)[2][1]==(0.,0.,0.), "UE4 zero opacity mask")
    return replace(material,recipe=recipe,params=params,note=note)


def complete(source,path,material):
    """Keep unknown revisions unresolved. Only the original parentless pass qualifies."""
    if material.label not in _PASSES:
        return material
    if not hasattr(source,"_ue_colours"):
        source._ue_colours = {}
    if path not in source._ue_colours:
        try:
            result = _resolve(source,path,material)
        except (ValueError, KeyError, IndexError, StructError, UnicodeError):
            return material
        source._ue_colours[path] = result
    return source._ue_colours[path]


def engine_default(source):
    """Respect explicit null slots, never use this for a broken material reference."""
    from donor_ue_material import surface
    config = "Engine/Config/BaseEngine.ini"
    if config not in getattr(source,"rows",{}) or not 0<source.rows[config][2]<=4<<20:
        return None
    if not hasattr(source,"_ue_base_material"):
        section = ""
        names = []
        for line in source.read(config).decode("utf-8-sig","replace").splitlines():
            line = line.strip()
            if line.startswith("["):
                section = line
            if section=="[/Script/Engine.Engine]" and line.partition("=")[0].strip()=="DefaultMaterialName":
                names.append(line.partition("=")[2].strip())
        path = reference(source,names[0]) if len(names)==1 else None
        result = surface(source,path) if path else None
        source._ue_base_material = (replace(result,label="None → "+result.label,note="ueDefault")
                                    if result and result.recipe=="grid" else None)
    return source._ue_base_material
