"""Read cooked UE4 level components and their placements in WPF metres."""
from collections import defaultdict
from dataclasses import dataclass, replace
import re
from struct import pack, unpack_from

import numpy as np

from donor_gbin import require
from donor_ue_core import MESHES, leaf, native, read_package, reference
from donor_ue_material import surface
from donor_ue_mesh import decode, static_lods

FOLIAGE = "FoliageInstancedStaticMeshComponent"
COMPONENTS = {"StaticMeshComponent","SkeletalMeshComponent",FOLIAGE}
PAGE = 512


@dataclass(frozen=True)
class Choice:
    kind: str
    number: int
    name: str
    level: int = 0
    start: int = 0


def _properties(pkg,number):
    if not hasattr(pkg,"_component_props"):
        pkg._component_props = {}
    if number not in pkg._component_props:
        values,p = native(pkg,pkg.entry(number))
        # Baked tree sorting tables are not needed to draw the source transforms.
        values.pop("SortedInstances",None)
        values.pop("InstanceReorderTable",None)
        pkg._component_props[number] = values,p
    return pkg._component_props[number]


def choices(pkg,index):
    """Extra, validated model views. The .asset entries remain available unchanged."""
    if hasattr(pkg,"_ue_choices"):
        return pkg._ue_choices
    result = {}
    for number,obj in enumerate(pkg.exports,1):
        if obj.kind not in COMPONENTS and obj.kind!="StaticMesh":
            continue
        base = f"ue4/{index}/{number}/{leaf(obj.name)}"
        if obj.kind=="StaticMesh":
            for level in range(1,static_lods(pkg,obj)):
                name = base+f"@LOD{level}.mesh"
                result[name] = Choice("MeshLOD",number,name,level=level)
            continue
        props,_ = _properties(pkg,number)
        value = props.get("StaticMesh") or props.get("SkeletalMesh")
        if not value or value=="None":
            continue
        base += "@"+leaf(value.rsplit(".",1)[-1])
        if obj.kind == FOLIAGE:
            count = props.get("NumBuiltInstances",0)
            require(0 <= count <= 1000000, "Foliage count")
            for start in range(0,count,PAGE):
                name = base+f"@Page{1+start//PAGE}.mesh"
                result[name] = Choice("Foliage",number,name,start=start)
        else:
            name = base+".mesh"
            result[name] = Choice("LevelMeshes",number,name)
    pkg._ue_choices = result
    return result


def choice(pkg,index,number,name):
    extra = choices(pkg,index).get(name)
    require(extra and extra.number == number, "UE4 export identity")
    return extra


def matrix(props):
    """FRotator and relative scale in Unreal, followed by Y/Z permutation."""
    def vec(name, kind, value):
        return props.get(name,{}).get(kind,(value,)*3)
    pitch,yaw,roll = np.radians(vec("RelativeRotation","Rotator",0))
    cp,cy,cr = np.cos([pitch,yaw,roll])
    sp,sy,sr = np.sin([pitch,yaw,roll])
    result = np.eye(4)
    result[:3,3] = np.asarray(vec("RelativeLocation","Vector",0))*.01
    result[:3,:3] = np.array([[cp*cy,sr*sp*cy-cr*sy,-cr*sp*cy-sr*sy],
                              [cp*sy,sr*sp*sy+cr*cy,-cr*sp*sy+sr*cy],
                              [sp,-sr*cp,cr*cp]])*vec("RelativeScale3D","Vector",1)
    require(np.isfinite(result).all(), "Component transform")
    return result[[0,2,1,3]][:,[0,2,1,3]]


def _foliage(raw,count,start=0,stop=None):
    """Strip cooked lighting data, verify both contiguous arrays, then take one page."""
    end = count if stop is None else min(count,stop)
    require(0 <= start <= end <= count <= 1000000, "Foliage range")
    marker = pack("<II",80,count)
    p = raw.find(marker)
    tail = p+8+80*count
    require(p>=4 and tail+8 <= len(raw) and raw.find(marker,p+1)==-1, "Foliage instance array")
    stride,n = unpack_from("<2I",raw,tail)
    require(stride == 40 and tail+8+stride*n == len(raw), "Foliage cluster array")
    values = np.frombuffer(raw,"<f4",20*(end-start),p+8+80*start).reshape(-1,20)
    mats = values[:,:16].reshape(-1,4,4)
    require(np.isfinite(mats).all() and (mats[:,:,3]==[0,0,0,1]).all(), "Foliage matrix")
    mats = mats.transpose(0,2,1)[:,[0,2,1,3]][:,:,[0,2,1,3]]
    mats[:,:3,3] *= .01
    return mats


class Level:
    def __init__(self, source, pkg):
        self.source = source
        self.pkg = pkg
        if not hasattr(pkg,"_component_paths"):
            pkg._component_paths = {pkg.path(i):i for i in range(1,len(pkg.exports)+1)}
            pkg._component_transforms = {}
            pkg._component_overrides = {}
        self.paths = pkg._component_paths
        self.transforms = pkg._component_transforms
        self.overrides = pkg._component_overrides

    def transform(self, number, stack=()):
        if number in self.transforms:
            return self.transforms[number]
        require(number not in stack and len(stack)<64, "Component attachment cycle")
        values,_ = _properties(self.pkg,number)
        result = matrix(values)
        target = values.get("AttachParent")
        if target and target!="None":
            parent = self.paths.get(target)
            require(parent is not None, "Component parent")
            result = self.transform(parent,stack+(number,)) @ result
        self.transforms[number] = result
        return result

    def override(self, value):
        """Keep local debug material colours as separate groups, including the parent texture."""
        if value not in self.paths:
            return value
        if value in self.overrides:
            return self.overrides[value]
        number = self.paths[value]
        require(self.pkg.entry(number).kind == "MaterialInstanceDynamic", "Local material")
        props,_ = _properties(self.pkg,number)
        parent = surface(self.source,reference(self.source,props.get("Parent","")))
        colour = next((v.get("ParameterValue",{}).get("LinearColor")
                       for v in props.get("VectorParameterValues",{}).get("VectorParameterValue",())
                       if v.get("ParameterName") in ("Color","BaseColor","Colour")),None)
        if colour:
            parent = replace(parent,colour=colour)
        self.overrides[value] = parent
        return parent

    def components(self, *, number=0, foliage=False, start=0, stop=None):
        exports = ((number,self.pkg.entry(number)),) if number else enumerate(self.pkg.exports,1)
        for i,obj in exports:
            if obj.kind not in COMPONENTS or (obj.kind==FOLIAGE)!=foliage:
                continue
            props,p = _properties(self.pkg,i)
            ref = props.get("StaticMesh") or props.get("SkeletalMesh")
            if not ref or ref=="None":
                continue
            path = reference(self.source,ref)
            require(path, "Level mesh reference")
            name = ref.rsplit(".",1)[-1]
            overrides = tuple(self.override(t) for t in props.get("OverrideMaterials",()))
            transform = self.transform(i)
            if foliage:
                instances = _foliage(self.pkg.raw[p:obj.offset+obj.size],props.get("NumBuiltInstances",0),start,stop)
                if not len(instances):
                    continue
                matrices = transform @ instances
            else:
                matrices = transform[None]
            hidden = not props.get("bVisible",True) or props.get("bHiddenInGame",False)
            yield (path,name,overrides),matrices,hidden


def _collect(source,pkg,*,number=0,foliage=False,start=0,stop=None):
    visible,hidden = defaultdict(list),defaultdict(list)
    def visit(level):
        for key,mats,hide in Level(source,level).components(number=number,foliage=foliage,start=start,stop=stop):
            (hidden if hide else visible)[key].append(mats)
    visit(pkg)
    if not number:
        visited = set()
        for value in pkg.levels:
            path = reference(source,value)
            require(path and path.endswith(".umap") and path not in visited, "Streaming level")
            visited.add(path)
            sub = read_package(source,path)
            require(not sub.levels, "Nested streaming level")
            visit(sub)
            del sub
    # Placement-only maps consist exclusively of hidden debug volumes.
    selected = visible or hidden
    return {key:np.concatenate(mats).astype("<f4") for key,mats in selected.items()}


def _models(source,groups,*,lowest=False):
    from donor_ue_model import material_slots
    by_path = defaultdict(list)
    for (path,name,overrides),instances in groups.items():
        by_path[path].append((name,overrides,instances))
    for path,items in by_path.items():
        current = getattr(source,"_ue_referenced_mesh",None)
        if current is None or current[0] != path:
            current = path,read_package(source,path)
            source._ue_referenced_mesh = current
        pkg = current[1]
        exports = {obj.name:obj for obj in pkg.exports if obj.kind in MESHES}
        decoded = {}
        for name,overrides,instances in items:
            require(name in exports, "Level mesh name")
            if name not in decoded:
                obj = exports[name]
                level = static_lods(pkg,obj)-1 if lowest and obj.kind=="StaticMesh" else 0
                decoded[name] = decode(pkg,obj,level)
            mesh = decoded[name]
            yield name,mesh,material_slots(source,mesh,overrides),instances


def models(source,pkg,extra=None):
    if extra:
        groups = _collect(source,pkg,number=extra.number,foliage=extra.kind=="Foliage",
                          start=extra.start,stop=extra.start+PAGE)
    else:
        groups = _collect(source,pkg)
    require(groups, "World without placed geometry")
    return _models(source,groups)


def _section(source,path,items,*,foliage=False):
    from classic_world import cell
    from donor_ue_material import diffuse
    objects,images,meta = cell(source,path)
    meta["foliage"] = foliage
    meta["lods"] = []
    for name,mesh,materials,matrices in items:
        refs = {}
        for slot,mat in materials.items():
            key = mat.primary or ("rgba:"+repr(mat.colour) if mat.colour else mat.label)
            if key not in images:
                images[key] = diffuse(source,mat,512)
                if images[key] is None:
                    meta["missing"].append(key)
            refs[slot] = key
        level = mesh.lods-1 if foliage else 0
        meta["lods"].append(level)
        objects.append((name,dict(mesh.view,instances=matrices),refs))
    return objects,images,meta


def _pages(items):
    """Bound WPF draw counts without deleting or subsampling any placement."""
    group = []
    count = faces = 0
    for name,mesh,materials,matrices in items:
        triangles = sum(len(f) for f in mesh.view["parts"].values())
        require(0 < triangles <= 3000000, "Foliage geometry")
        while len(matrices):
            n = min(len(matrices),8192-count,(3000000-faces)//triangles)
            if not n:
                yield group
                group = []
                count = faces = 0
                continue
            group.append((name,mesh,materials,matrices[:n]))
            count += n
            faces += n*triangles
            matrices = matrices[n:]
    if group:
        yield group


def _sections(source,areas):
    for area,path in areas:
        pkg = read_package(source,path)
        groups = _collect(source,pkg)
        require(groups, "World without placed geometry")
        greenery = _collect(source,pkg,foliage=True)
        del pkg
        yield area,_section(source,path,_models(source,groups))
        for page,items in enumerate(_pages(_models(source,greenery,lowest=True)),1):
            yield f"{area}{page:03d}",_section(source,path,items,foliage=True)


def cells(source,asset):
    """Whole map for .svsworld. Area IDs are stable, extra foliage cells retain absolute transforms."""
    path = asset.split("#",1)[0]
    require(path.endswith(".umap") and path in source.rows, "4GO world")
    index = source.rows[path][0]
    require(asset in (path,f"{path}#{index}"), "4GO world selection")
    pattern = re.compile(r"bg/Maps/map(\d{2})_(\d{2})\.umap")
    match = pattern.fullmatch(path)
    if not match:
        root = read_package(source,path)
        maps = [pattern.fullmatch(reference(source,value) or "") for value in root.levels]
        linked = [m for m in maps if m]
        require(len(linked)<=1, "Ambiguous world selection")
        if not linked:
            return str(index),"00",_sections(source,[("00",path)])
        match = linked[0]
    code,chosen = match.groups()
    areas = []
    for key in sorted(source.rows):
        m = pattern.fullmatch(key)
        if m and m[1]==code:
            areas.append((m[2],path if m[2]==chosen else key))
    require(any(area==chosen for area,_ in areas), "4GO map section")
    return code,chosen,_sections(source,areas)
