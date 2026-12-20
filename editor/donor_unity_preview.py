"""Read-only, on-demand object browser for the Unity 2021/2022 PC and Switch bundles.

The address or RomFS row remains the identity of the selected bundle. Nested rows
use the signed Unity PathID and a stable, sorted CAB ordinal, never a file path.
"""
from collections import OrderedDict, defaultdict
from pathlib import Path
import math
import re
from struct import unpack_from
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from donor_structured import record
from donor_unity_data import _pc_bundle, _switch_bundle


def _check(test, reason):
    if not test:
        raise ValueError("Unity · "+str(reason))


def _leaf(text):
    return re.sub(r'[\x00-\x1f#\\/:*?"<>|]+', "_", text or "").strip(" .")[:144] or "_"


_BUILTIN = ("Resources/unity default resources","Resources/unity_builtin_extra")


def _identity(source, archive, index):
    _check(type(index) is int and index >= 0, "row")
    if source.game in (6,7):
        from game_maker import PREFIX
        tail = index-len(source.names)-len(source.extra)
        if 0<=tail<=len(_BUILTIN) and archive==("data.unity3d",*_BUILTIN)[tail]:
            source.path(source.data/archive)
            return archive,archive
        _check(index < len(source.names), "address")
        key = source.names[index].removeprefix(PREFIX)
        if index in source.packs:
            pack = index
        else:
            _check(source.links[index], "address dependency")
            pack = source.links[index][0]
        _check(source.packs[pack].name == archive, "bundle name")
    else:
        _check(source.game in (18,19) and index < len(source.files), "RomFS row")
        pack = list(source.files)[index]
        key = pack+"#"+str(index)
        label = source.label(pack) if source.game == 19 else "RomFS v0" if source.loose else "RomFS"
        _check(archive == label, "RomFS archive")
    return key,pack


def _load(source, pack):
    if source.game in (6,7):
        if pack in _BUILTIN:
            import UnityPy
            path = source.path(source.data/pack)
            _check(0<path.stat().st_size<=64<<20,"Unity built-in resources size")
            env = UnityPy.load(path.read_bytes())
            _check(len(env.assets)==1,"Unity built-in resources")
            env.assets[0].name = path.name
            return env
        if pack=="data.unity3d":
            from donor_unity_data import _load as bundle
            path = source.path(source.data/pack)
            _check(0 < path.stat().st_size <= 256 << 20,"startup bundle")
            return bundle(path.read_bytes())
        return _pc_bundle(source,pack)
    if pack.endswith(".assets"):
        return _startup(source,pack)
    _check(pack.lower().endswith(".bundle"), "bundle extension")
    return _switch_bundle(source,pack)


def _startup(source, key):
    import UnityPy
    from UnityPy.streams import EndianBinaryReader
    _check(re.fullmatch(r"Data/(?:globalgamemanagers|resources|sharedassets\d+)\.assets",key),
           "startup assets")
    filename = Path(key).name
    sidecar = key+".resS"
    if source.game==18 and not source.loose:
        start,n = source.files[key]
        pos,size = source.files.get(sidecar,(start+n,0))
        total = pos-start+size
        _check(0<n<=total<=64<<20 and pos>=start+n,"startup stream")
        # These adjacent RomFS entries can share a compressed block.
        with source.stream() as stream:
            data = source.read(stream,start,total)
        raw = data[:n]
        external = data[-size:] if size else None
    else:
        root = source.root if source.game==19 else source.path
        def contents(rel):
            path = (root/rel).resolve(strict=True)
            _check(path.is_relative_to(root) and 0<path.stat().st_size<=64<<20,"startup path")
            return path.read_bytes()
        raw = contents(key)
        external = contents(sidecar) if (root/sidecar).is_file() else None
    env = UnityPy.Environment()
    env.load_file(raw,name=filename)
    if external is not None:
        env.files[filename+".resS"] = EndianBinaryReader(external)
    return env


def _pointer(item):
    return item.file_id,item.path_id


def _image_data(obj, tex):
    if tex.image_data:
        _check(len(tex.image_data) <= 256 << 20, "inline image size")
        return bytes(tex.image_data)
    return _stream(obj,tex.m_StreamData)


def _stream(obj, loc):
    # Only use the resource stream embedded in this exact bundle. Unity's
    # fallback search outside the selected source is deliberately not used.
    f = obj.assets_file
    filename = f.name+".resS"
    # A multi-scene bundle prefixes each stream with its first CAB, even
    # when the actual .sharedAssets file belongs to a later scene.
    prefix = loc.path.removeprefix("archive:/").partition("/")[0] if loc else ""
    startup = re.fullmatch(r"(?:globalgamemanagers|resources|sharedassets\d+)\.assets",f.name)
    valid = (loc and loc.path==filename) if startup else (
        re.fullmatch(r"CAB-[0-9a-fA-F]{32}",prefix) and prefix in f.parent.files and
        loc.path == "archive:/"+prefix+"/"+filename)
    _check(valid and 0 < loc.size <= 256 << 20,"stream path")
    data = f.parent.files[filename]
    _check(0 <= loc.offset <= data.Length-loc.size, "stream bounds")
    data.Position = loc.offset
    result = data.read(loc.size)
    _check(len(result) == loc.size,"stream length")
    return result


def _children(obj):
    # Empty dynamic font textures are metadata, not displayable images.
    kind = obj.type.name
    if kind == "Texture2D":
        tex = obj.read()
        if tex.m_Width and tex.m_Height:
            return ".png"
    return {"Sprite":".sprite.png","Material":".mat","Mesh":".mesh","AnimationClip":".anim"}.get(kind,".asset")


def local_addresses(catalog):
    # Resolving PPtrs can register CAB dependencies. Enumerate the snapshot
    # of this bundle's original files, never a mutating environment index.
    for block in catalog.files:
        if not block.is_dependency:
            yield from block.container.items()


class Catalog:
    def __init__(self, source, pack):
        self.source = source
        self.pack = pack
        self.env = _load(source,pack)
        self.files = sorted(self.env.assets,key=lambda f:f.name)
        _check(self.files and len(self.files)<=4096 and
               sum(len(f.objects) for f in self.files)<=1000000,"object count")
        self.ids = {f.name:i for i,f in enumerate(self.files)}
        self.assets = {f.name:f for f in self.files}
        self.external = {}
        self.textures = OrderedDict()
        self.atlases = {}
        self.materials = {}

    def path(self, index, obj):
        f = self.ids[obj.assets_file.name]
        return f"unity/{index}/{f}/{obj.path_id}/{obj.type.name}/{_leaf(obj.peek_name())}"+_children(obj)

    def linked(self, index, obj):
        return self.path(index,obj) if obj is not None and obj.assets_file.name in self.ids else ""

    def virtual(self, name, index):
        pieces = name.split("/")
        _check(len(pieces)==6 and pieces[0]=="unity" and pieces[1]==str(index),"nested path")
        f,id_ = int(pieces[2]),int(pieces[3])
        _check(0 <= f < len(self.files), "CAB ordinal")
        obj = self.files[f].objects.get(id_)
        _check(obj is not None and name == self.path(index,obj), "object identity")
        return obj

    def direct(self, name):
        _check(self.source.game in (6,7) and name in self.source.ids,"address")
        address = self.source.container_key(name)
        refs = [ptr.deref() for key,ptr in local_addresses(self) if key==address and not ptr.file_id]
        _check(refs,"catalog address")
        return refs

    def dependencies(self):
        src = self.source
        if src.game in (6,7):
            # A selected bundle has no address links of its own. Gather the
            # dependencies of addresses rooted in it, without scanning the disk.
            keys = {k for links in src.links.values() if links and links[0] == self.pack for k in links[1:]}
            return sorted(keys, key=lambda k:src.packs[k].name.startswith("shader_"))
        # Switch photo-mode splits the sprite atlas from its stamp textures.
        if "_interface_stamp_type_" in self.pack or "_interface_sprite_stamp_" in self.pack:
            family = self.pack.partition("_interface_")[0]+"_interface_"
            return sorted((k for k in src.files if k!=self.pack and k.endswith(".bundle") and
                          k.startswith((family+"sprite_stamp_",family+"stamp_type_"))),
                          key=lambda k:"sprite_stamp_" not in k)
        prefix = self.pack.partition("__qual_")[0].removesuffix("_deps")
        stem = self.pack.removesuffix("_assets_all.bundle").removesuffix("_deps")
        return [k for k in src.files if k!=self.pack and k.endswith(".bundle") and
                (k.startswith(prefix+"_") or k.startswith(stem+"_"))]

    def _find(self, name):
        if name in self.assets:
            return self.assets[name]
        if self.source.game in (6,7) and "Resources/"+name in _BUILTIN:
            file = "Resources/"+name
            if not (self.source.data/file).is_file():
                return None
            if file not in self.external:
                self.external[file] = _load(self.source,file)
            self.assets[name] = self.external[file].assets[0]
            return self.assets[name]
        if name not in self.external and name.startswith("CAB-"):
            for key in self.dependencies():
                if key in self.external:
                    continue
                env = _load(self.source,key)
                self.external[key] = True
                self.assets.update((a.name,a) for a in env.assets)
                if name in self.assets:
                    return self.assets[name]
            self.external[name] = False
        return None

    def resolve(self, origin, ptr):
        if ptr is None:
            return None
        file_id,ident = _pointer(ptr)
        if not ident:
            return None
        asset = origin.assets_file
        if file_id:
            _check(0 < file_id <= len(asset.externals),"external file ID")
            asset = self._find(asset.externals[file_id-1].name)
        return asset.objects.get(ident) if asset is not None else None

    def atlas(self, obj, sprite):
        direct = self.resolve(obj,sprite.m_SpriteAtlas)
        if direct:
            options = [direct]
        elif sprite.m_AtlasTags:
            options = [o for o in obj.assets_file.objects.values()
                       if o.type.name=="SpriteAtlas" and o.peek_name() in sprite.m_AtlasTags]
        else:
            options = []
        for target in options:
            key = target.assets_file.name,target.path_id
            if key not in self.atlases:
                self.atlases[key] = {str(k):v for k,v in target.read().m_RenderDataMap}
            row = self.atlases[key].get(str(sprite.m_RenderDataKey))
            if row:
                return target,row
        return obj,sprite.m_RD

    def texture(self, obj, level=0, info=None):
        _check(obj is not None and obj.type.name=="Texture2D","texture reference")
        key = obj.assets_file.name,obj.path_id,level
        if key in self.textures:
            self.textures.move_to_end(key)
            image,meta = self.textures[key]
        else:
            meta = {}
            image = _texture(obj,level,meta)
            self.textures[key] = image,meta
            while len(self.textures)>1 and (len(self.textures)>12 or
                    sum(pic.width*pic.height for pic,_ in self.textures.values()) > 32 << 20):
                self.textures.popitem(last=False)
        if info is not None:
            info.update(meta)
        return image


def _catalog(source, archive, name, index):
    original,pack = _identity(source,archive,index)
    _check(original == name or name.startswith(f"unity/{index}/"),"asset identity")
    current = getattr(source,"_unity_catalog",None)
    if current is None or current.pack != pack:
        source._unity_catalog = None
        current = Catalog(source,pack)
        source._unity_catalog = current
    return current


def entries(source, archive, name, index):
    """List objects from the active CAB or the selected address's containing bundle."""
    original,_ = _identity(source,archive,index)
    _check(name == original,"catalog row")
    catalog = _catalog(source,archive,name,index)
    from donor_unity_prefab_catalog import choices
    yield from choices(catalog,index,archive)
    for f in catalog.files:
        for obj in f.objects.values():
            yield index,catalog.path(index,obj),archive,obj.byte_size,0,0


def _bytes_in_level(fmt, width, height):
    name = fmt.name
    if name in ("DXT1","DXT5","BC4","BC5","BC6H","BC7"):
        return ((width+3)//4)*((height+3)//4)*(8 if name in ("DXT1","BC4") else 16)
    if name.startswith("ASTC"):
        side = int(name.split("x")[-1])
        return ((width+side-1)//side)*((height+side-1)//side)*16
    stride = {"Alpha8":1,"R8":1,"RGB24":3,"BGR24":3,"R16":2,"RGB565":2,"ARGB4444":2,
              "RGBA4444":2,"RG16":2,"RG32":4,"RGFloat":8,"RGBA32":4,"ARGB32":4,"BGRA32":4,
              "RGBAFloat":16,"RGBAHalf":8,"RFloat":4,"RHalf":2,"RGHalf":4}.get(name)
    _check(stride,"format "+name)
    return width*height*stride


def _linearize(data, width, height, block_width, block_height, gobs):
    """Undo Switch block-linear ordering. Handle a single GOB row, too."""
    from UnityPy.export.Texture2DConverter import TextureSwizzler as sw
    x = (width+block_width-1)//block_width
    y = (height+block_height-1)//block_height
    # Block height shrinks for small levels. Every mip has its own byte
    # offset in the platform blob, including the final padded 512-byte levels.
    while gobs>1 and y <= gobs*4:
        gobs //= 2
    nx,ny = (x+3)//4,(y+8*gobs-1)//(8*gobs)
    n = nx*ny*gobs*512
    _check(n<=len(data) and n<=256<<20, "Switch texture block")
    layout = np.asarray(sw.GOB_MAP)
    order = np.argsort(layout[:,1]*4+layout[:,0])
    rows = np.frombuffer(data,"V16",count=n//16).reshape(ny,nx,gobs,32)
    result = rows[:,:,:,order].reshape(ny,nx,gobs,8,4).transpose(0,2,3,1,4)
    return result.reshape(ny*gobs*8,nx*4)[:y,:x].tobytes()


def _texture(obj, level, info):
    from UnityPy.enums import BuildTarget, TextureFormat
    from UnityPy.export.Texture2DConverter import parse_image_data, TextureSwizzler as sw
    tex = obj.read()
    count = tex.m_MipCount or 1
    w,h = tex.m_Width,tex.m_Height
    _check(type(level) is int and 0 <= level < count <= 15 and 0 < w <= 8192 and 0 < h <= 8192,
           "mip level")
    fmt = TextureFormat(tex.m_TextureFormat)
    info.update(levels=count,codec=fmt.name)
    data = _image_data(obj,tex)
    blob = bytes(tex.m_PlatformBlob or [])
    width,height = max(1,w>>level),max(1,h>>level)
    if fmt.name.endswith("Crunched"):
        import texture2ddecoder
        # The second argument selects the original Crunch level. No resize.
        data = texture2ddecoder.unpack_unity_crunch(data,level)
        fmt = TextureFormat[fmt.name.removesuffix("Crunched")]
    elif obj.platform == BuildTarget.Switch and blob:
        _check(len(blob)>=16+4*count, "Switch mip table")
        exponent = unpack_from("<I",blob,8)[0]
        _check(exponent <= 5, "Switch block height")
        start = unpack_from("<I",blob,16+4*level)[0]
        end = unpack_from("<I",blob,20+4*level)[0] if level+1<count else len(data)
        _check(0 <= start < end <= len(data),"Switch mip range")
        if fmt == TextureFormat.RGB24:
            fmt = TextureFormat.RGBA32
        if fmt == TextureFormat.BGR24:
            fmt = TextureFormat.BGRA32
        block = sw.TEXTURE_FORMAT_BLOCK_SIZE_MAP[fmt]
        data = _linearize(memoryview(data)[start:end],width,height,*block,1<<exponent)
        # A 16-byte Switch element can hold several uncompressed pixels or
        # two BC1 blocks. Trim partial elements at the end of *each* row.
        pitch = _bytes_in_level(fmt,width,1)
        rows = (height+block[1]-1)//block[1]
        if pitch*rows != len(data):
            data = np.frombuffer(data,"u1").reshape(rows,-1)[:,:pitch].tobytes()
    else:
        start = sum(_bytes_in_level(fmt,max(1,w>>i),max(1,h>>i)) for i in range(level))
        data = memoryview(data)[start:]
    size = _bytes_in_level(fmt,width,height)
    _check(0 < size <= len(data),"image data")
    if fmt.name in ("RGBAFloat","RGBAHalf"):
        # Riders stores signed vertex positions and normal vectors as float
        # maps. Preserve the sign around mid-grey. A zero W component in an
        # XYZ data map must not make all vectors vanish from its preview.
        dtype = "<f4" if fmt.name=="RGBAFloat" else "<f2"
        channels = np.frombuffer(data[:size],dtype).reshape(height,width,4).astype(np.float32)
        _check(np.isfinite(channels).all(),"float texture")
        xyz = channels[:,:,:3]
        if xyz.min()<0 or xyz.max()>1:
            extent = max(1.,float(np.max(np.abs(xyz))))
            xyz[:] = .5+xyz*(.5/extent)
            info["codec"] += f" · XYZ ±{extent:.3g}"
            if not channels[:,:,3].any():
                channels[:,:,3] = 1.
                info["codec"] += " · W=0"
        return Image.fromarray(np.rint(channels[::-1].clip(0,1)*255).astype(np.uint8))
    image = parse_image_data(bytes(data[:size]),width,height,fmt,obj.version,obj.platform)
    _check(image.size==(width,height),"image resolution")
    return image if image.mode=="RGBA" else image.convert("RGBA")


def _sprite(catalog, obj, level, info):
    sprite = obj.read()
    origin,rd = catalog.atlas(obj,sprite)
    tex = catalog.resolve(origin,rd.texture)
    image = catalog.texture(tex,level,info)
    if info is not None:
        info["codec"] = "Sprite · "+info["codec"]
    rect = rd.textureRect
    factor = 1 << level
    left,bottom = int(rect.x/factor),int(rect.y/factor)
    width,height = max(1,int(rect.width/factor)),max(1,int(rect.height/factor))
    left = min(left,image.width-1)
    bottom = min(bottom,image.height-1)
    box = (left,max(0,image.height-bottom-height),min(left+width,image.width),image.height-bottom)
    _check(min(left,bottom)>=0 and width>0 and height>0, "sprite rectangle")
    pic = image.crop(box).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    alpha = catalog.resolve(origin,rd.alphaTexture)
    if alpha:
        channel = catalog.texture(alpha,level).crop(box).getchannel(0)
        pic.putalpha(channel.transpose(Image.Transpose.FLIP_TOP_BOTTOM))
    flags = rd.settingsRaw
    rotation = (flags>>2)&15
    if flags&1 and rotation:
        mode = {1:Image.Transpose.FLIP_LEFT_RIGHT,2:Image.Transpose.FLIP_TOP_BOTTOM,
                3:Image.Transpose.ROTATE_180,4:Image.Transpose.ROTATE_270}
        _check(rotation in mode,"sprite rotation")
        pic = pic.transpose(mode[rotation])
    if flags&1 and not (flags&2):
        from UnityPy.helpers.MeshHelper import MeshHandler
        mesh = MeshHandler(sprite.m_RD,obj.version)
        mesh.process()
        p = np.asarray(mesh.m_Vertices)
        if len(p):
            coords = (p[:,:2]-p[:,:2].min(axis=0))*(sprite.m_PixelsToUnits/factor)
            mask = Image.new("L",pic.size)
            draw = ImageDraw.Draw(mask)
            for batch in mesh.get_triangles():
                for tri in batch:
                    draw.polygon([tuple(coords[i]) for i in tri],fill=255)
            pic.putalpha(ImageChops.multiply(pic.getchannel("A"),mask))
    return pic.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def _loose(source, archive, name, index, info):
    from io import BytesIO
    original,key = _identity(source,archive,index)
    _check(name==original and source.game==18 and key.lower().endswith(".png"),"PNG identity")
    pos,n = source.files[key]
    _check(0<n<=32<<20, "PNG size")
    if source.loose:
        p = (source.path/key).resolve(strict=True)
        _check(p.is_relative_to(source.path) and p.stat().st_size==n,"PNG path")
        raw = p.read_bytes()
    else:
        with source.stream() as stream:
            raw = source.read(stream,pos,n)
    with Image.open(BytesIO(raw),formats=("PNG",)) as pic:
        _check(max(pic.size)<=8192,"PNG dimensions")
        if info is not None:
            info.update(levels=1,codec="PNG")
        return pic.convert("RGBA")


def image(source,archive,name,index,level=0,info=None):
    if name.startswith(f"unity/{index}/patch/"):
        from donor_unity_prefab_catalog import patch_texture
        return patch_texture(source,archive,name,index,level,info)
    if source.game==18 and not name.startswith("unity/") and name.partition("#")[0].lower().endswith(".png"):
        _check(level==0,"PNG level")
        return _loose(source,archive,name,index,info)
    catalog = _catalog(source,archive,name,index)
    if name.startswith("unity/"):
        refs = [catalog.virtual(name,index)]
    else:
        refs = catalog.direct(name)
    for kind in ("Texture2D","Sprite","SpriteAtlas","Material"):
        for obj in refs:
            if obj.type.name!=kind:
                continue
            if kind=="Texture2D":
                return catalog.texture(obj,level,info).copy()
            if kind=="Sprite":
                return _sprite(catalog,obj,level,info)
            if kind=="SpriteAtlas":
                for _,page in obj.read().m_RenderDataMap:
                    tex = catalog.resolve(obj,page.texture)
                    if tex is not None:
                        return catalog.texture(tex,level,info).copy()
            else:
                tex = _diffuse(catalog,obj)
                if tex is not None:
                    return catalog.texture(tex,level,info).copy()
    raise ValueError("Unity · no texture")


_DIFFUSE = ("_BaseColorMap","_MainTex","_BaseMap","Texture2D_5488F152","_BaseColorMap_1",
            "_Albedo","_EmissiveColorMap","_EmissionMap")


def _maps(catalog, obj):
    if obj is None or obj.type.name!="Material":
        return {}
    key = obj.assets_file.name,obj.path_id
    if key not in catalog.materials:
        result = {}
        for name,value in obj.read().m_SavedProperties.m_TexEnvs:
            if value.m_Texture.path_id:
                tex = catalog.resolve(obj,value.m_Texture)
                if tex is not None and tex.type.name=="Texture2D":
                    result[name] = tex,value
        catalog.materials[key] = result
    return catalog.materials[key]


def _diffuse(catalog, obj):
    maps = _maps(catalog,obj)
    return next((maps[key][0] for key in _DIFFUSE if key in maps),None)


def _tag(obj, ptr):
    if not ptr or not ptr.path_id:
        return None
    f = obj.assets_file
    filename = f.externals[ptr.file_id-1].name if ptr.file_id else f.name
    return filename,ptr.path_id


def _bindings(catalog, obj):
    if not hasattr(catalog,"renderers"):
        # A MeshRenderer holds the materials, its sibling MeshFilter holds
        # the mesh. Static batches index a subset of a shared vertex buffer.
        filters,renderers = {},defaultdict(dict)
        catalog.skins = {}
        for f in catalog.files:
            for o in f.objects.values():
                if o.type.name=="MeshFilter":
                    v = o.read()
                    filters[_tag(o,v.m_GameObject)] = _tag(o,v.m_Mesh)
        for f in catalog.files:
            for o in f.objects.values():
                if o.type.name not in ("SkinnedMeshRenderer","MeshRenderer"):
                    continue
                v = o.read()
                mesh = (_tag(o,v.m_Mesh) if o.type.name=="SkinnedMeshRenderer"
                        else filters.get(_tag(o,v.m_GameObject)))
                if not mesh:
                    continue
                if o.type.name=="SkinnedMeshRenderer":
                    catalog.skins.setdefault(mesh,o)
                batch = v.m_StaticBatchInfo
                first = batch.firstSubMesh if batch and batch.subMeshCount else 0
                for i,ptr in enumerate(v.m_Materials):
                    if ptr.path_id:
                        renderers[mesh].setdefault(first+i,(o,ptr))
        catalog.renderers = renderers
    refs = catalog.renderers.get((obj.assets_file.name,obj.path_id),{})
    return {i:catalog.resolve(origin,ptr) for i,(origin,ptr) in refs.items()}


def _mesh(catalog, obj,rig=None):
    from UnityPy.helpers.MeshHelper import MeshHandler
    from classic_world import normals
    from game_maker_mesh import preview
    _check(obj.type.name=="Mesh","mesh type")
    mesh = obj.read()
    _check(mesh.m_VertexData and mesh.m_VertexData.m_VertexCount<=2000000,"vertex count")
    if mesh.m_StreamData and mesh.m_StreamData.path:
        mesh.m_VertexData.m_DataSize = _stream(obj,mesh.m_StreamData)
        mesh.m_StreamData = None
    reader = MeshHandler(mesh)
    reader.process()
    vertices = np.asarray(reader.m_Vertices,float)[:,:3]
    _check(0<len(vertices)<=2000000,"mesh vertices")
    uv = (np.array(reader.m_UV0,float)[:,:2] if reader.m_UV0 else np.zeros((len(vertices),2)))
    parts = {i:np.asarray(tri,"<i4").reshape(-1,3) for i,tri in enumerate(reader.get_triangles()) if len(tri)}
    _check(parts and sum(len(f) for f in parts.values())<=3000000,"mesh triangles")
    _check(all(0<=f.min() and f.max()<len(vertices) for f in parts.values()),"mesh index")
    normal = np.asarray(reader.m_Normals,float) if reader.m_Normals else None
    if normal is None or normal.shape!=vertices.shape or not np.isfinite(normal).all() or not normal.any():
        normal = normals(vertices,np.concatenate(list(parts.values())))
    mats = _bindings(catalog,obj)
    if rig is not None and mesh.m_BindPose and reader.m_BoneIndices is not None:
        from donor_unity_skin import hierarchy
        armature = hierarchy(catalog,obj,mesh)
        if armature is not None:
            rig.update(armature.payload(mesh,reader))
    groups = {}
    for i,faces in parts.items():
        mat = mats.get(i)
        props = _maps(catalog,mat)
        primary = next((name for name in _DIFFUSE if name in props),None)
        if primary:
            prop = props[primary][1]
            scale,offset = prop.m_Scale,prop.m_Offset
            if (scale.x,scale.y,offset.x,offset.y)!=(1,1,0,0):
                ids = np.unique(faces)
                uv[ids] = uv[ids]*(scale.x,scale.y)+(offset.x,offset.y)
        label = (mat.peek_name() if mat else "") or f"SubMesh {i}"
        groups[i] = label,mat,primary,props
    return preview(dict(vertices=vertices,normals=normal,uv=uv,parts=parts)),groups


def _select(source,archive,name,index):
    catalog = _catalog(source,archive,name,index)
    if name.startswith("unity/"):
        return catalog,catalog.virtual(name,index)
    refs = catalog.direct(name)
    return catalog,next((obj for obj in refs if obj.type.name=="Mesh"),refs[0])


def _role(prop, primary):
    if prop==primary:
        return "colour"
    if re.search("bump|normal",prop,re.I):
        return "normal"
    if re.search("mask",prop,re.I):
        return "mask"
    return "reference"


def slots(source,archive,name,index):
    if name.startswith(f"unity/{index}/prefab/"):
        from donor_unity_prefab import slots as prefab_slots
        return prefab_slots(source,archive,name,index)
    catalog,obj = _select(source,archive,name,index)
    if obj.type.name=="Material":
        return [dict(name=obj.peek_name(),triangles=0,images=[catalog.linked(index,tex) or tex.peek_name()
                       for tex,_ in _maps(catalog,obj).values()])]
    view,groups = _mesh(catalog,obj)
    return [dict(name=label,triangles=len(view["parts"][i]),
                 images=[catalog.linked(index,tex) or tex.peek_name() for tex,_ in maps.values()])
            for i,(label,_,_,maps) in groups.items()]


def embedded_model(source,archive,name,index,*,include_rig=False):
    if name.startswith(f"unity/{index}/prefab/"):
        from donor_unity_prefab import model
        return model(source,archive,name,index,include_rig=include_rig)
    from classic_world import png
    from donor_model import pack
    catalog,obj = _select(source,archive,name,index)
    rig = {} if include_rig else None
    view,groups = _mesh(catalog,obj,rig)
    refs,images,part_maps = {},{},{}
    for i,(label,mat,primary,maps) in groups.items():
        links = []
        for prop,(tex,_) in maps.items():
            path = catalog.linked(index,tex)
            if path:
                links.append(dict(game=source.game,archive=archive,index=index,path=path,
                                  original=prop,role=_role(prop,primary)))
        part_maps[i] = links
        if primary:
            tex = maps[primary][0]
            key = tex.assets_file.name+"#"+str(tex.path_id)
            if key not in images:
                tx = tex.read()
                if tx.m_Width and tx.m_Height:
                    images[key] = png(catalog.texture(tex).copy())
        else:
            key = label
            if mat:
                colors = mat.read().m_SavedProperties.m_Colors
                c = next((c for k,c in colors if k in ("_BaseColor","_Color","_EmissionColor")),None)
                if c:
                    key = "rgba#"+str(mat.path_id)
                    rgb = tuple(max(0,min(255,round(255*x))) for x in (c.r,c.g,c.b))
                    images[key] = png(Image.new("RGB",(4,4),rgb))
        refs[i] = key
    result = pack([(name,view,refs)],images)
    if rig:
        result["meshes"][0]["sourceRig"] = rig
    for i,part in zip(view["parts"],result["meshes"][0]["parts"]):
        part.update(sourcePart=groups[i][0],sourceMaps=part_maps[i])
    return result


def _relation(catalog, obj, ptr, index, label):
    key = _tag(obj,ptr)
    if not key:
        return
    filename,ident = key
    target = catalog.resolve(obj,ptr)
    title = label
    link = ""
    if target is not None:
        title += "   "+(target.peek_name() or target.type.name)
        link = catalog.linked(index,target)
    yield record(ident,"COLLECTION",obj.byte_start,title,f"{filename}\nPathID = {ident}",link)


def _brief(value, depth=0):
    if isinstance(value,(bytes,bytearray,memoryview)):
        return f"{len(value)} B"
    if isinstance(value,(list,tuple)):
        if depth>=6 or len(value)>64:
            return f"[{len(value)}]"
        return [_brief(v,depth+1) for v in value]
    if isinstance(value,dict):
        if depth>=6:
            return f"[{len(value)}]"
        return {k:_brief(v,depth+1) for k,v in value.items()}
    if isinstance(value,str):
        return value[:65536]
    return value


def _properties(catalog,obj,index):
    from donor_structured import fields
    typ = obj.type.name
    tree = obj.read_typetree()
    for key,value in tree.items():
        if isinstance(value,dict) and set(value)=={"m_FileID","m_PathID"}:
            from types import SimpleNamespace
            ptr = SimpleNamespace(file_id=value["m_FileID"],path_id=value["m_PathID"])
            if ptr.path_id:
                yield from _relation(catalog,obj,ptr,index,key)
                continue
        if isinstance(value,list) and len(value)>32:
            # Keep long serialized arrays navigable without sending millions of
            # binary samples to the text control. Meshes and images have their
            # own decoded views, as do animation curves and object references.
            cap = 4096
            for i in range(0,min(cap,len(value)),32):
                span = value[i:i+32]
                title = f"{key}  [{i}…{i+len(span)-1}] / {len(value)}"
                text = "\n".join(f"[{i+j}]   "+fields(_brief(v)) for j,v in enumerate(span))
                yield record(i,typ,obj.byte_start,title,text[:65536])
        else:
            yield record(key,typ,obj.byte_start,key,fields(_brief(value))[:65536])


def _details(catalog, obj, index, name):
    from donor_unity_data import _database,_objects
    typ = obj.type.name
    address = obj.byte_start
    title = obj.peek_name() or typ
    description = f"{obj.assets_file.name}\nPathID = {obj.path_id}\n{typ}  {obj.byte_size} B"
    if typ in ("MonoScript","AssetBundle","TextAsset","AnimatorController","AnimatorOverrideController") or _database(obj):
        yield from _objects(catalog.source,[obj],name)
        return
    yield record(obj.path_id,typ,address,title,description)
    if typ=="Texture2D":
        from UnityPy.enums import TextureFormat
        t = obj.read()
        codec = TextureFormat(t.m_TextureFormat).name
        stream = t.m_StreamData
        details = f"{codec}\nMip levels = {t.m_MipCount}\n{t.m_CompleteImageSize} B"
        if stream and stream.path:
            details += f"\n{stream.path}\n0x{stream.offset:X}   {stream.size} B"
        yield record("size",typ,address,f"{t.m_Width} × {t.m_Height}",details)
        if t.m_Width and t.m_Height:
            for i in range(t.m_MipCount or 1):
                yield record(i,"Mip",address,f"{i}   {max(1,t.m_Width>>i)} × {max(1,t.m_Height>>i)}",codec)
    elif typ=="Sprite":
        s = obj.read()
        origin,rd = catalog.atlas(obj,s)
        yield from _relation(catalog,obj,s.m_SpriteAtlas,index,"SpriteAtlas")
        yield from _relation(catalog,origin,rd.texture,index,"Texture2D")
        yield from _relation(catalog,origin,rd.alphaTexture,index,"Alpha")
        yield record("rect",typ,address,str(s.m_Rect),f"{rd.textureRect}\nPivot = {s.m_Pivot}\nPPU = {s.m_PixelsToUnits:g}")
    elif typ=="SpriteAtlas":
        item = obj.read()
        yield record("sprites",typ,address,"m_PackedSprites",str(len(item.m_PackedSprites)))
        seen = set()
        for _,rd in item.m_RenderDataMap:
            if _pointer(rd.texture) not in seen:
                yield from _relation(catalog,obj,rd.texture,index,"Texture2D")
                seen.add(_pointer(rd.texture))
        for ptr in item.m_PackedSprites:
            yield from _relation(catalog,obj,ptr,index,"Sprite")
    elif typ=="Mesh":
        mesh = obj.read()
        bones = mesh.m_BindPose or []
        count = mesh.m_VertexData.m_VertexCount
        yield record("vertices",typ,address,f"{count}   vertices",f"{len(bones)}   bones\n{mesh.m_LocalAABB}")
        mats = _bindings(catalog,obj)
        for i,sub in enumerate(mesh.m_SubMeshes):
            mat = mats.get(i)
            link = catalog.linked(index,mat)
            title = f"SubMesh {i}    "+((mat.peek_name() or "Material") if mat else "")
            detail = f"Topology = {sub.topology}\nVertices = {sub.vertexCount}\nIndices = {sub.indexCount}"
            yield record(i,"material",address,title,detail,link)
        if mesh.m_Shapes:
            for i,channel in enumerate(mesh.m_Shapes.channels):
                yield record(i,"morph",address,channel.name,f"Frame = {channel.frameIndex}\nCount = {channel.frameCount}")
        for i,bone in enumerate(bones):
            yield record(i,"BindPose",address,f"#{i}",str(bone))
    elif typ=="Material":
        mat = obj.read()
        properties = mat.m_SavedProperties
        yield from _relation(catalog,obj,mat.m_Shader,index,"Shader")
        for key,row in properties.m_TexEnvs:
            if row.m_Texture.path_id:
                yield from _relation(catalog,obj,row.m_Texture,index,key)
            yield record(key,"UV",address,key,f"Scale = {row.m_Scale}\nOffset = {row.m_Offset}")
        for key,value in properties.m_Floats:
            yield record(key,"Float",address,key,f"{value:g}")
        for key,c in properties.m_Colors:
            yield record(key,"RGBA",address,key,str(c))
    elif typ=="AnimationClip":
        from super_rpg_data import _animation
        for line in _animation(obj):
            line["offset"] = address
            yield line
        data = obj.read()
        for i,curve in enumerate(data.m_FloatCurves or ()):
            title = f"{curve.path}   {curve.attribute}"
            fields = "\n".join(f"{p.time:g} s   {p.value:g}" for p in curve.curve.m_Curve)
            yield record(i,"FloatCurve",address,title,fields)
    elif typ=="GameObject":
        go = obj.read()
        for pair in go.m_Component:
            yield from _relation(catalog,obj,pair.component,index,"Component")
        yield record("active",typ,address,"m_IsActive",str(go.m_IsActive))
    elif typ in ("SkinnedMeshRenderer","MeshRenderer"):
        renderer = obj.read()
        for ptr in renderer.m_Materials:
            yield from _relation(catalog,obj,ptr,index,"Material")
        yield from _properties(catalog,obj,index)
    else:
        yield from _properties(catalog,obj,index)


def data_rows(source,archive,name,index):
    if name.startswith(f"unity/{index}/prefab/"):
        from donor_unity_prefab import data_rows as prefab_rows
        yield from prefab_rows(source,archive,name,index)
        return
    catalog,obj = _select(source,archive,name,index)
    size = 0
    for i,line in enumerate(_details(catalog,obj,index,name)):
        size += len(line["fields"])+len(line["text"])+128
        if size>26<<20 or i>=49000:
            yield record("…",obj.type.name,obj.byte_start,"…",f"{obj.byte_size} B")
            return
        yield line


def _detail(source,archive,index,query):
    parts = query.split("\t")
    _check(len(parts) in (2,3) and parts[1].startswith("unity/"),"request")
    op,name = parts[:2]
    args = source,archive,name,index
    if op=="#DATA":
        return list(data_rows(*args))
    if op=="#MODEL":
        return embedded_model(*args)
    if op=="#SLOTS":
        return slots(*args)
    if op=="#IMAGE" and len(parts)==3 and parts[2] in ("96","512"):
        from donor_image import thumbnail
        return dict(png=thumbnail(image(*args),int(parts[2])))
    raise ValueError("Unity · request")


def serve(source,archive,name,index,commands,output):
    import json
    from collections import Counter
    original,_ = _identity(source,archive,index)
    _check(original==name,"catalog row")
    catalog = _catalog(source,archive,name,index)
    totals = Counter(obj.type.name for f in catalog.files for obj in f.objects.values())
    from donor_unity_prefab_catalog import choices
    variants = list(choices(catalog,index,archive))
    if variants:
        totals["PrefabVariant"] = len(variants)
    for kind,n in sorted(totals.items()):
        print("#TYPE",kind,n,sep="\t",file=output)
    print("#END",file=output,flush=True)
    for command in commands:
        try:
            if isinstance(command,bytes):
                command = command.decode("utf8")
            query = command.rstrip("\r\n")
            _check(0<len(query)<=4096,"request size")
            if query.startswith("#"):
                value = _detail(source,archive,index,query)
                print(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=output)
            elif query=="PrefabVariant" and variants:
                for row in variants:
                    print(*row,sep="\t",file=output)
            else:
                _check(query in totals,"object type")
                for f in catalog.files:
                    for obj in f.objects.values():
                        if obj.type.name==query:
                            print(index,catalog.path(index,obj),archive,obj.byte_size,0,0,sep="\t",file=output)
        except Exception as error:
            print("#ERROR",_leaf(str(error) or type(error).__name__),sep="\t",file=output)
        print("#END",file=output,flush=True)


if __name__=="__main__":
    from rebirth_build import open_donor
    argv = sys.argv[1:]
    interactive = "--serve" in argv
    if interactive:
        argv.remove("--serve")
    root,cli,game,archive,name,index = argv
    sys.stdout.reconfigure(encoding="utf-8",errors="strict")
    source = open_donor(dict(game=int(game),folder=root),Path(cli).parent)
    if interactive:
        serve(source,archive,name,int(index),sys.stdin.buffer,sys.stdout)
    else:
        for row in entries(source,archive,name,int(index)):
            print(*row,sep="\t")
