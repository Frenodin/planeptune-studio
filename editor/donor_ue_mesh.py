"""Cooked UE4 mesh LODs and reference skeletons. All offsets are export-relative."""
from dataclasses import dataclass
from struct import calcsize, unpack_from

import numpy as np

from donor_gbin import require
from donor_ue_core import native


class Reader:
    def __init__(self, pkg, start, end):
        self.pkg = pkg
        self.raw = memoryview(pkg.raw)[start:end]
        self.base = start
        self.pos = 0

    def take(self, n):
        p = self.pos
        require(0 <= n <= len(self.raw)-p, "UE4 mesh extent")
        self.pos += n
        return p

    def read(self, fmt):
        return unpack_from("<"+fmt,self.raw,self.take(calcsize("<"+fmt)))

    def count(self, limit, low=0):
        n, = self.read("I")
        require(low <= n <= limit, "UE4 array count")
        return n

    def array(self, dtype, n):
        pos = self.take(n*np.dtype(dtype).itemsize)
        return np.frombuffer(self.raw,dtype=dtype,offset=pos,count=n)

    def fname(self):
        return self.pkg.fname(self.base+self.take(8))


@dataclass
class Mesh:
    view: dict
    materials: list
    lods: int
    uv_sets: int
    skeleton: str = ""
    bones: tuple = ()
    parents: tuple = ()
    pose: object = None
    joints: object = None
    weights: object = None
    colours: object = None


def _view(xyz,normals,uv,parts):
    require(parts and all(np.isfinite(a).all() for a in (xyz,normals,uv)), "UE4 geometry")
    # UE uses clockwise front faces. The Y/Z swap makes them counter-clockwise in WPF.
    return dict(vertices=xyz[:,[0,2,1]]*.01,normals=normals[:,[0,2,1]],uv=uv,parts=parts)


def _parts(sections,indices,n):
    grouped = {}
    total = 0
    for slot,first,count,lo,hi in sections:
        end = first+3*count
        require(first == total and first <= end <= len(indices), "UE4 section range")
        total = end
        if not count:
            continue
        selected = indices[first:end]
        require(0 <= lo <= selected.min() <= selected.max() <= hi < n, "UE4 vertex index")
        grouped.setdefault(slot,[]).append(selected.reshape(-1,3))
    require(total == len(indices), "UE4 index coverage")
    return {slot:np.concatenate(faces).astype("<i4") for slot,faces in grouped.items()}


def _static_header(r, props):
    slots = props.get("Materials",[])
    strip,cooked,body,nav = r.read("HIii")
    require((strip,cooked)==(1,1) and 0 < len(slots) <= 1024, "Static mesh header")
    r.pkg.entry(body)
    r.pkg.entry(nav)
    r.take(16)
    for socket in r.array("<i4",r.count(1024)):
        r.pkg.entry(int(socket))
    return slots,r.count(16,1)


def static_lods(pkg, obj):
    require(obj.kind == "StaticMesh", "Static mesh class")
    props,start = native(pkg,obj)
    return _static_header(Reader(pkg,start,obj.offset+obj.size),props)[1]


def _static(r, props, level=0):
    slots,lods = _static_header(r,props)
    require(0 <= level < lods, "Static mesh LOD index")
    for step in range(level+1):
        mesh = _static_lod(r,slots,lods)
        if step == level:
            return mesh
        # The reversed, depth-only, reversed depth-only and adjacency index
        # buffers are stored after each ordinary index buffer in this cook.
        for _ in range(4):
            wide,element,length = r.read("3I")
            require(wide <= 1 and element == 1 and length%(4 if wide else 2) == 0, "LOD index buffer")
            r.take(length)


def _static_lod(r, slots, lods):
    require(r.read("H") == (1,), "Static mesh LOD")
    sections = []
    for _ in range(r.count(4096,1)):
        slot,first,count,lo,hi,collision,shadow = r.read("7I")
        require(slot < len(slots) and collision <= 1 and shadow <= 1, "Static mesh material")
        sections.append((slot,first,count,lo,hi))
    r.take(4)
    stride,n,step,num = r.read("4I")
    require(stride == step == 12 and 0 < n == num <= 2000000, "Static mesh positions")
    xyz = r.array("<f4",3*n).reshape(n,3)
    strip,channels,width,num,hp,fp,step,copies = r.read("H7I")
    tangent,unit = (16 if hp else 8),(8 if fp else 4)
    require(strip == 1 and 1 <= channels <= 8 and hp <= 1 and fp <= 1 and width == step == tangent+channels*unit
            and num == copies == n, "Static mesh tangent and UV")
    raw = r.array("u1",n*width).reshape(n,width)
    normals = raw[:,tangent//2:tangent].copy().view("<i2" if hp else "u1")[:,:3].astype("<f4")
    normals = normals/32767 if hp else normals/127.5-1
    uv = raw[:,tangent:tangent+unit].copy().view("<f4" if fp else "<f2").astype("<f4")
    strip,width,amount = r.read("HII")
    require(strip == 1 and (width,amount) in ((0,0),(4,n)), "Static mesh colour")
    colours = None
    if amount:
        require(r.read("II") == (4,n), "Static mesh colour size")
        # UE serializes FColor in BGRA order on this target. Keep the original
        # values for mesh effects whose material uses vertex red and alpha.
        colours = r.array("u1",4*n).reshape(n,4)
    wide,element,length = r.read("3I")
    size = 4 if wide else 2
    require(wide <= 1 and element == 1 and 0 < length <= 9000000*size and not length%(3*size), "Static mesh indices")
    indices = r.array("<u4" if wide else "<u2",length//size)
    return Mesh(_view(xyz,normals,uv,_parts(sections,indices,n)),slots,lods,channels,colours=colours)


def reference_pose(r):
    n = r.count(65536,1)
    names,parents = [],[]
    for i in range(n):
        names.append(r.fname())
        parent, = r.read("i")
        require(parent == -1 if i==0 else 0 <= parent < i, "Reference parent")
        parents.append(parent)
    require(len(set(names)) == n and r.count(n)==n, "Reference bones")
    pose = r.array("<f4",n*10).reshape(n,10).copy()
    require(np.isfinite(pose).all() and (abs(np.linalg.norm(pose[:,:4],axis=1)-1) < .001).all(), "Reference pose")
    require(r.count(n)==n, "Reference bone map")
    mapped = set()
    for _ in range(n):
        key = r.fname()
        index = r.count(n-1)
        require(key == names[index] and index not in mapped, "Reference bone index")
        mapped.add(index)
    return tuple(names),tuple(parents),pose


def _skeletal(r, props):
    require(r.read("H") == (1,), "Skeletal mesh header")
    r.take(28)
    slots = []
    for _ in range(r.count(1024,1)):
        mat,shadow,tangent = r.read("iII")
        require(shadow <= 1 and tangent <= 1, "Skeletal mesh material")
        slots.append(r.pkg.path(mat))
    bones,parents,pose = reference_pose(r)
    nb = len(bones)
    lods = r.count(16,1)
    require(r.read("H") == (1,), "Skeletal mesh LOD")
    sections,palettes = [],[]
    vertices = 0
    for _ in range(r.count(4096,1)):
        strip,slot,first,tri = r.read("HHII")
        require(strip == 1 and slot < len(slots) and 0 < tri <= 3000000, "Skeletal mesh section")
        r.take(12)
        base, = r.read("I")
        palette = r.array("<u2",r.count(nb,1))
        count,influences,cloth,n1,n2,last = r.read("6I")
        require(base == vertices and 0 < count <= 2000000-vertices and 0 < influences <= 8
                and palette.max() < nb and (cloth,n1,n2,last)==(0,0,0,0xFFFFFFFF), "Skeletal mesh palette")
        sections.append((slot,first,tri,base,base+count-1))
        palettes.append((slice(base,base+count),palette))
        vertices += count
    width,stride,num = r.read("BII")
    require(width in (2,4) and stride == width and 0 < num <= 9000000 and num%3==0, "Skeletal mesh indices")
    indices = r.array("<u2" if width==2 else "<u4",num)
    active = r.array("<u2",r.count(nb,1))
    _,n = r.read("II")
    required = r.array("<u2",r.count(nb,1))
    require(active.max() < nb and required.max() < nb and vertices == n, "Skeletal mesh bones")
    imported = r.count(n)
    require(imported in (0,n), "Skeletal mesh import vertices")
    r.take(4*imported)
    _,channels,strip,num_uv,full,extra = r.read("IIHIII")
    require(1 <= channels == num_uv <= 8 and strip == 1 and full <= 1 and extra <= 1, "Skeletal mesh skin")
    r.take(24)
    width,num = r.read("II")
    influences,unit = (8 if extra else 4),(8 if full else 4)
    offset = 8+2*influences
    require(num == n and width == offset+12+channels*unit, "Skeletal mesh vertex size")
    raw = r.array("u1",n*width).reshape(n,width)
    xyz = raw[:,offset:offset+12].copy().view("<f4")
    uv = raw[:,offset+12:offset+12+unit].copy().view("<f4" if full else "<f2").astype("<f4")
    normals = raw[:,4:7].astype("<f4")/127.5-1
    ids = raw[:,8:8+influences]
    weights = raw[:,8+influences:offset].copy()
    require((weights.sum(axis=1)==255).all(), "Skeletal mesh weights")
    joints = np.empty_like(ids,dtype="<u2")
    for section,palette in palettes:
        require(ids[section].max() < len(palette), "Skeletal mesh joint index")
        joints[section] = palette[ids[section]]
    view = _view(xyz,normals,uv,_parts(sections,indices,n))
    return Mesh(view,slots,lods,channels,props.get("Skeleton",""),bones,parents,pose,joints,weights)


def decode(pkg,obj,level=0):
    props,start = native(pkg,obj)
    reader = Reader(pkg,start,obj.offset+obj.size)
    require(obj.kind in ("StaticMesh","SkeletalMesh"), "UE4 mesh class")
    if obj.kind=="SkeletalMesh":
        require(level == 0, "Skeletal mesh LOD")
        return _skeletal(reader,props)
    return _static(reader,props,level)
