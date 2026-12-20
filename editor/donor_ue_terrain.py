"""Read the cooked UE4 Landscape grid and cross-check every sample against its PhysX heightfield."""
from dataclasses import dataclass
from struct import unpack_from
import math

import numpy as np

from donor_gbin import require
from donor_ue_core import reference
from donor_ue_mesh import Mesh
from donor_ue_texture import Texture
from donor_ue_world import linked_level,Level,_properties


@dataclass
class Tile:
    name: str
    x: int
    y: int
    matrix: np.ndarray
    heights: np.ndarray
    weights: dict
    images: list


def heightfield(data,size):
    """PhysX stores rows along the opposite X axis with signed heights in 1/128 local units."""
    require(1<size<=1024 and len(data)==110+4*size*size and data[8:16]==b"NXS\1HFHF"
            and unpack_from("<2I",data)==(1,len(data)-8)
            and unpack_from("<3I",data,16)==(0,size,size)
            and unpack_from("<2I",data,78)==(size,size)
            and unpack_from("<2I",data,94)==(4,size*size), "UE4 heightfield extent")
    cells = np.frombuffer(data,"<i2",2*size*size,110).reshape(size,size,2)
    require(np.isin(cells[:,:,1],(0,-32768)).all(), "UE4 heightfield material")
    return cells[:,:,0].T[:,::-1]


def heightmap(pixels,scale,size):
    h,w = pixels.shape[:2]
    sx,sy,dx,dy = scale
    x,y = round(dx*w),round(dy*h)
    require(np.allclose([sx*w,sy*h,dx*w,dy*h],[1,1,x,y]) and
            0<=x<=w-size and 0<=y<=h-size and pixels.shape==(h,w,4), "UE4 heightmap extent")
    part = pixels[y:y+size,x:x+size]
    return (part[:,:,0].astype(np.int32)*256+part[:,:,1]-32768).astype("<i2")


def _tile(level,i,collision,images):
    pkg = level.pkg
    fields,_ = _properties(pkg,i)
    other,p = _properties(pkg,collision)
    n = fields["ComponentSizeQuads"]
    require(type(n) is int and n in (63,127,255) and fields["SubsectionSizeQuads"]==n and
            fields["NumSubsections"]==1 and other["CollisionSizeQuads"]==n and
            other["CollisionScale"]==1, "UE4 landscape subdivision")
    matrix = level.transform(i)
    require(np.allclose(matrix,level.transform(collision)) and np.linalg.det(matrix[:3,:3])>0,
            "UE4 heightfield transform")
    used = []

    def image(name):
        index = level.paths.get(name)
        require(index and pkg.entry(index).kind=="Texture2D", "Landscape texture")
        if name not in images:
            tex = Texture(pkg,pkg.entry(index))
            require(tex.codec=="PF_B8G8R8A8" and tex.first==0, "Landscape texture format")
            images[name] = np.asarray(tex.decode())
        used.append(index)
        return images[name]

    h = heightmap(image(fields["HeightmapTexture"]),fields["HeightmapScaleBias"]["Vector4"],n+1)
    body = pkg.entry(collision)
    samples = heightfield(pkg.raw[p:body.offset+body.size],n+1)
    require(np.array_equal(h,samples), "UE4 collision and visual heights differ")
    low,high = int(h.min())/128,int(h.max())/128
    for props in (fields,other):
        bounds = props["CachedLocalBox"]["Box"]
        require(bounds[2]==low and bounds[5]==high, "UE4 terrain bounds")
    weights = {}
    allocations = fields["WeightmapLayerAllocations"]["WeightmapLayerAllocationInfo"]
    for row in allocations:
        k = row["WeightmapTextureIndex"]
        channel = row["WeightmapTextureChannel"]
        require(0<=channel<4 and 0<=k<len(fields["WeightmapTextures"]), "UE4 weightmap channel")
        pixels = image(fields["WeightmapTextures"][k])
        require(pixels.shape==(n+1,n+1,4) and np.allclose(
                np.array(fields["WeightmapScaleBias"]["Vector4"])*(n+1),[1,1,.5,.5]),
                "UE4 weightmap extent")
        name = row["LayerInfo"].rsplit(".",1)[-1].removesuffix("_LayerInfo")
        require(name and name not in weights, "UE4 landscape layer")
        weights[name] = pixels[:,:,channel]
    require(weights, "UE4 terrain material")
    return Tile(pkg.entry(i).name,fields.get("SectionBaseX",0),fields.get("SectionBaseY",0),
                matrix,h,weights,list(dict.fromkeys(used)))


def _grid(pkg):
    level = Level(None,pkg)
    chunks = {}
    shapes = {}
    materials = set()
    for i,entry in enumerate(pkg.exports,1):
        if entry.kind=="Landscape":
            props,_ = _properties(pkg,i)
            materials.add(props["LandscapeMaterial"])
        if entry.kind not in ("LandscapeComponent","LandscapeHeightfieldCollisionComponent"):
            continue
        props,_ = _properties(pkg,i)
        key = props.get("SectionBaseX",0),props.get("SectionBaseY",0)
        dest = chunks if entry.kind=="LandscapeComponent" else shapes
        require(key not in dest and len(dest)<1024, "Duplicate landscape tile")
        dest[key] = i
    require(0<len(chunks)==len(shapes) and chunks.keys()==shapes.keys() and len(materials)==1,
            "UE4 landscape grid")
    images = {}
    tiles = {key:_tile(level,i,shapes[key],images) for key,i in chunks.items()}
    edge = len(next(iter(tiles.values())).heights)
    require(all(t.heights.shape==(edge,edge) for t in tiles.values()), "UE4 landscape tile size")
    # Shared borders must agree even when they come from different textures.
    for (x,y),tile in tiles.items():
        right,below = tiles.get((x+edge-1,y)),tiles.get((x,y+edge-1))
        require(right is None or np.array_equal(tile.heights[:,-1],right.heights[:,0]), "Terrain X seam")
        require(below is None or np.array_equal(tile.heights[-1],below.heights[0]), "Terrain Y seam")
    return tiles,edge,next(iter(materials))


def geometry(tile,samples):
    """Use all edge vertices on full pages. The overview keeps the same bounds and endpoints."""
    n = len(tile.heights)-1
    require(1<=samples<=n,"UE4 terrain detail")
    picks = np.rint(np.linspace(0,n,samples+1)).astype(int)
    height = tile.heights[picks[:,None],picks].astype(np.float32)/128
    x,z = np.meshgrid(picks,picks)
    p = np.column_stack((x.ravel(),height.ravel(),z.ravel()))*.01
    p = (p@tile.matrix[:3,:3].T+tile.matrix[:3,3]).astype("<f4")
    dv,du = np.gradient(p.reshape(samples+1,samples+1,3),axis=(0,1))
    normal = np.cross(dv,du).reshape(-1,3)
    normal /= np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1.e-10)
    uv = np.column_stack((x.ravel(),z.ravel())).astype("<f4")/n
    anchors = np.arange(len(p),dtype="<u4").reshape(samples+1,samples+1)[:-1,:-1].reshape(-1,1)
    f = (anchors+np.array([[0,samples+1,samples+2,0,samples+2,1]],dtype="<u4")).reshape(-1,3)
    return p,normal,uv,f


def pages(source,pkg,path,*,preview=False):
    """Batch adjacent tiles under the scene and collision budgets with a shared colour atlas."""
    from donor_ue_terrain_paint import Paint
    if not any(o.kind=="Landscape" for o in pkg.exports):
        return
    tiles,edge,material = _grid(pkg)
    mat_path = reference(source,material)
    require(mat_path,"UE4 landscape material")
    paint = Paint(source,mat_path)
    xs = sorted({x for x,y in tiles})
    ys = sorted({y for x,y in tiles})
    samples = min(31,math.floor(math.sqrt(220000/len(tiles)))-1) if preview else edge-1
    resolution = 64 if preview else edge
    span = min(16,1024//resolution)
    page = 0
    for start_y in range(0,len(ys),span):
        for start_x in range(0,len(xs),span):
            cols,rows = xs[start_x:start_x+span],ys[start_y:start_y+span]
            subset = [(u,v,tiles[x,y]) for v,y in enumerate(rows) for u,x in enumerate(cols) if (x,y) in tiles]
            if not subset:
                continue
            page += 1
            shape = len(cols),len(rows)
            verts,normals,coords,faces = [],[],[],[]
            atlas = np.zeros((shape[1]*resolution,shape[0]*resolution,3),np.uint8)
            used = set()
            count = 0
            for u,v,tile in subset:
                p,n,uv,f = geometry(tile,samples)
                verts.append(p)
                normals.append(n)
                # The outer border pixels are the shared samples of both neighbouring tiles.
                coords.append(((uv*(resolution-1)+.5)/resolution+(u,v))/shape)
                faces.append(f+count)
                count += len(p)
                used.update(tile.images)
                atlas[v*resolution:(v+1)*resolution,u*resolution:(u+1)*resolution] = paint.pixels(tile,resolution)
            require(count<=1100000 and page<100, "UE4 terrain page size")
            label = f"{path}/Landscape/{page}"
            terrain = paint.finish(atlas,label,[(index,pkg.entry(index)) for index in sorted(used)],source.rows[path][0])
            view = dict(vertices=np.concatenate(verts),normals=np.concatenate(normals),
                        uv=np.concatenate(coords).astype("<f4"),parts={0:np.concatenate(faces)})
            mesh = Mesh(view,[material],1,1)
            ranges = f"X {start_x+1}–{start_x+shape[0]}, Y {start_y+1}–{start_y+shape[1]}"
            yield page,ranges,len(subset),(label,mesh,{0:terrain},None)


def sources(source,pkg,path=""):
    """Read the persistent level and each explicitly linked landscape."""
    if any(entry.kind=="Landscape" for entry in pkg.exports):
        if not path:
            world, = [o for o in pkg.exports if o.kind=="World"]
            matches = [p for p in source.rows if p.endswith("/"+world.name+".umap")]
            require(len(matches)==1, "UE4 terrain world")
            path = matches[0]
        yield pkg,path
    for value in pkg.levels:
        path = reference(source,value)
        if path and path.startswith("bg/Maps/"):
            child = linked_level(source,pkg,path)
            if any(entry.kind=="Landscape" for entry in child.exports):
                yield child,path
