"""Resolve only the CAB files referenced by a selected Unity prefab."""
import re
from struct import unpack_from

from donor_gbin import require
from donor_unity_preview import Catalog, _BUILTIN, _catalog, _children, _identity, _leaf, _load, local_addresses


def _cab_names(path):
    """Read the UnityFS directory, without loading textures or serialized objects."""
    import lz4.block
    with path.open("rb") as stream:
        header = stream.read(256)
        require(header.startswith(b"UnityFS\0") and unpack_from(">I",header,8)[0] in (7,8),
                "UnityFS header")
        pos = header.index(b"\0",header.index(b"\0",12)+1)+1
        length,packed,size,flags = unpack_from(">QIII",header,pos)
        mode = flags & 63
        require(length==path.stat().st_size and 0<packed<=length<=256<<20 and 20<=size<=4<<20
                and flags & ~0x280 in (64,66,67), "UnityFS directory")
        start = length-packed if flags & 128 else (pos+35)&~15
        require(0<=start<=length-packed, "UnityFS directory offset")
        stream.seek(start)
        raw = stream.read(packed)
        data = lz4.block.decompress(raw,uncompressed_size=size) if mode else raw
    require(len(data)==size, "UnityFS directory size")
    count, = unpack_from(">I",data,16)
    pos = 20+count*10
    require(0<count<=65536 and pos<=size-4, "UnityFS blocks")
    entries, = unpack_from(">I",data,pos)
    require(0<entries<=8192, "UnityFS entries")
    pos += 4
    for _ in range(entries):
        pos += 20
        end = data.index(b"\0",pos)
        key = data[pos:end].decode("utf8")
        if re.fullmatch("CAB-[a-fA-F0-9]{32}",key):
            yield key
        pos = end+1
    require(pos==len(data), "UnityFS directory tail")


def _contents(source,key):
    if not hasattr(source,"_prefab_contents"):
        source._prefab_contents = {}
    if key not in source._prefab_contents:
        if source.game in (6,7):
            path = source.path(source.packs[key])
        else:
            path = source.files[key].resolve(strict=True)
            require(path.is_relative_to(source.root), "RomFS path")
        source._prefab_contents[key] = tuple(_cab_names(path))
    return source._prefab_contents[key]


def _switch_deps(source,pack):
    """Variations often reuse the previous accessory or another character's material."""
    folder,_,stem = pack.rpartition("/")
    if stem.startswith("attach_"):
        from switch_gear import SHARED
        base = stem.split("_")[1]
        visited = set()
        while base:
            require(base not in visited, "Unity attachment dependency cycle")
            visited.add(base)
            yield folder+"/attach_"+base+"_deps__qual_high_assets_all.bundle"
            base = SHARED.get(base)
        family = ("attach_",)
    elif stem.startswith("chara_"):
        yield pack.replace("__qual_","_deps__qual_")
        # A few animated characters use the original scene's materials.
        family = ("chara_","map_")
    else:
        return
    for key in source.files:
        name = key.rpartition("/")[2]
        if (name.startswith(family) and "_deps__" in name) or name.startswith("patch"):
            if name.endswith(".bundle"):
                yield key


class Prefab(Catalog):
    def __init__(self,catalog,index,archive):
        # Reuse the selected in-memory package, including one-shot Switch reads.
        self.source = catalog.source
        self.pack = catalog.pack
        self.env = catalog.env
        self.files = catalog.files
        self.ids = catalog.ids
        self.assets = {f.name:f for f in self.files}
        self.locations = {f.name:(index,archive,self.ids[f.name]) for f in self.files}
        self.index = index
        self.external = {}
        self.nested = False
        self.textures = catalog.textures
        self.materials = {}
        self.skins = {}
        self.parents = {}
        self.validated = {}
        self.colours = {}
        self.select(index,archive)

    def select(self,index,archive):
        self.index = index
        for key,ordinal in self.ids.items():
            self.locations[key] = index,archive,ordinal

    def dependencies(self):
        src = self.source
        if src.game in (6,7):
            if self.index in src.packs or self.nested:
                yield from super().dependencies()
            else:
                yield from src.links[self.index][1:]
        elif src.game==19:
            yield from _switch_deps(src,self.pack)

    def _find(self,name):
        if name in self.assets:
            return self.assets[name]
        if self.source.game in (6,7) and "Resources/"+name in _BUILTIN:
            builtin = super()._find(name)
            if builtin is not None:
                file = "Resources/"+name
                i = len(self.source.names)+len(self.source.extra)+1+_BUILTIN.index(file)
                self.locations[name] = (i,file,0)
            return builtin
        if not re.fullmatch(r"CAB-[a-f0-9A-F]{32}",name):
            return None
        source = self.source
        for key in dict.fromkeys(self.dependencies()):
            if (key in self.external or key==self.pack or
                    (source.game==19 and key not in source.files)):
                continue
            if name not in _contents(source,key):
                continue
            env = _load(source,key)
            self.external[key] = env
            if source.game==19:
                index,archive = source.ids[key],source.label(key)
            else:
                index,archive = key,source.packs[key].name
            for ordinal,asset in enumerate(sorted(env.assets,key=lambda a:a.name)):
                self.assets[asset.name] = asset
                self.locations[asset.name] = index,archive,ordinal
            require(name in self.assets, "Unity CAB mismatch")
            return self.assets[name]
        # An active character can retain a renderer from a previous patch.
        if source.game==19 and "/chara_" in self.pack and "__qual_high_" in self.pack:
            from donor_unity_data import _load as bundle
            for path in source.high_dependencies({name.lower()}):
                env = bundle(path.read_bytes())
                self.assets.update((a.name,a) for a in env.assets)
            return self.assets.get(name)
        return None

    def patched_material(self,obj):
        """Recover an empty material only if the patch explicitly references this original CAB."""
        from donor_unity_preview import _tag
        src = self.source
        if src.game not in (6,7):
            return None
        location = self.locations.get(obj.assets_file.name)
        if not location or not location[1].endswith("_assets_all.bundle"):
            return None
        stem = location[1].removesuffix("_assets_all.bundle")
        pattern = re.compile(re.escape(stem)+r"__patch_(\d+)_assets_all\.bundle")
        candidates = [(int(m[1]),key) for key,path in src.packs.items() if (m:=pattern.fullmatch(path.name))]
        for _,key in sorted(candidates,reverse=True):
            for name in _contents(src,key):
                if name not in self.assets:
                    env = _load(src,key)
                    self.external[key] = env
                    for j,asset in enumerate(sorted(env.assets,key=lambda a:a.name)):
                        self.assets[asset.name] = asset
                        self.locations[asset.name] = key,src.packs[key].name,j
                matches = [item for item in self.assets[name].objects.values()
                           if item.type.name=="Material" and item.peek_name()==obj.peek_name()]
                if len(matches)==1:
                    replacement = matches[0]
                    refs = [_tag(replacement,v.m_Texture) for _,v in replacement.read().m_SavedProperties.m_TexEnvs
                            if v.m_Texture.path_id]
                    if refs and all(cab==obj.assets_file.name and ident in obj.assets_file.objects
                                    for cab,ident in refs):
                        return replacement
        return None

    def link(self,obj):
        location = self.locations.get(obj.assets_file.name)
        if not location:
            if self.source.game==19 and obj.type.name=="Texture2D":
                # The active index cannot address an earlier version of this
                # CAB. Anchor its reference to the original prefab instead.
                path = (f"unity/{self.index}/patch/{obj.assets_file.name}/{obj.path_id}/Texture2D/"
                        +_leaf(obj.peek_name())+".png")
                return dict(game=19,archive=self.source.label(self.pack),index=self.index,path=path)
            return None
        index,archive,ordinal = location
        path = (f"unity/{index}/{ordinal}/{obj.path_id}/{obj.type.name}/"
                +_leaf(obj.peek_name())+_children(obj))
        return dict(game=self.source.game,archive=archive,index=index,path=path)


def patch_texture(source,archive,name,index,level,info):
    original,pack = _identity(source,archive,index)
    parts = name.split("/")
    require(source.game==19 and "/chara_" in pack and "__qual_high_" in pack
            and len(parts)==7 and parts[:3]==["unity",str(index),"patch"]
            and re.fullmatch("CAB-[a-f0-9A-F]{32}",parts[3]), "Unity patch texture")
    catalog,_ = select(source,archive,original,index)
    cab = parts[3]
    require(any(e.name==cab for f in catalog.files for e in f.externals), "Unity patch dependency")
    asset = catalog._find(cab)
    obj = asset.objects.get(int(parts[4])) if asset else None
    require(obj is not None and obj.type.name=="Texture2D" and catalog.link(obj)["path"]==name,
            "Unity patch texture identity")
    return catalog.texture(obj,level,info).copy()


def _has_mesh(root):
    # A transport package may also contain empty mount point prefabs.
    seen = set()
    todo = [root]
    while todo:
        obj = todo.pop()
        require(obj.path_id not in seen and len(seen)<20000, "Unity prefab traversal")
        seen.add(obj.path_id)
        for pair in obj.read().m_Component:
            item = pair.component
            if item.file_id or not item.path_id:
                continue
            kind = item.type.name
            if kind in ("MeshFilter","SkinnedMeshRenderer","ParticleSystemRenderer"):
                node = item.read()
                if node.m_Mesh and node.m_Mesh.path_id and (kind!="ParticleSystemRenderer" or node.m_RenderMode==4):
                    return True
            elif kind in ("Transform","RectTransform"):
                todo.extend(p.read().m_GameObject.deref() for p in item.read().m_Children
                            if p.path_id and not p.file_id)
    return False


def _prefabs(catalog):
    source = catalog.source
    if not any(o.type.name in ("SkinnedMeshRenderer","MeshRenderer","ParticleSystemRenderer")
               for f in catalog.files for o in f.objects.values()):
        return []
    if source.game in (6,7):
        path = source.packs[catalog.pack].name if catalog.pack in source.packs else ""
        if not path.startswith(("chara_","attach_","map_","base_","vehicle_","icon_","interface_","effect_","photomode_")):
            return []
    elif not re.search(r"/(?:attach_[aw]\d{4}|chara_(?:quality_low_)?c\d{4})(?:__qual_(?:low|high))?_assets_all\.bundle$",catalog.pack):
        return []
    objects = {}
    for key,pointer in local_addresses(catalog):
        if pointer.file_id or not pointer.path_id:
            continue
        obj = pointer.deref()
        if obj.type.name=="GameObject" and _has_mesh(obj):
            objects[obj.assets_file.name,obj.path_id] = (key,obj)
    return sorted(objects.values(),key=lambda value:(value[1].peek_name(),value[0],value[1].path_id))


def roots(catalog):
    if not hasattr(catalog,"_prefab_roots"):
        catalog._prefab_roots = _prefabs(catalog)
    return catalog._prefab_roots


def variant_path(index,ordinal,obj):
    return f"unity/{index}/prefab/{ordinal}/PrefabVariant/{_leaf(obj.peek_name())}.mesh"


def choices(catalog,index,archive):
    for ordinal,(_,obj) in enumerate(roots(catalog)):
        yield index,variant_path(index,ordinal,obj),archive,obj.byte_size,0,0


def select(source,archive,name,index,variant=None):
    original,pack = _identity(source,archive,index)
    nested = name.startswith(f"unity/{index}/prefab/")
    require(name==original or nested, "Unity prefab identity")
    catalog = _catalog(source,archive,name,index)
    if not hasattr(catalog,"_prefab"):
        catalog._prefab = Prefab(catalog,index,archive)
    selected = catalog._prefab
    selected.select(index,archive)
    selected.nested = nested or variant is not None
    if nested:
        ordinal = int(name.split("/")[3])
        values = roots(catalog)
        require(variant is None and 0<=ordinal<len(values), "Unity prefab ordinal")
        obj = values[ordinal][1]
        require(name==variant_path(index,ordinal,obj),"Unity prefab label")
    elif source.game in (6,7):
        require(original.lower().endswith((".prefab",".fbx")) and source.ids.get(original)==index,
                "Unity prefab address")
        label = source.container_key(name)
        matches = [p.deref() for key,p in local_addresses(catalog)
                   if key==label and not p.file_id and p.path_id and p.type.name=="GameObject"]
        require(len(matches)==1, "Unity prefab selection")
        obj = matches[0]
    else:
        values = roots(catalog)
        if not values and source.game==18 and "/chara_" in pack:
            # C9000 stores an animation library and a transform with no
            # renderer. The node inspector can still describe that prefab.
            values = [(key,p.deref()) for key,p in local_addresses(catalog)
                      if p.path_id and not p.file_id and p.type.name=="GameObject"]
        require(values, "Unity prefab bundle")
        ident = re.search(r"_(?:quality_low_)?([acw]\d{4})_",pack)[1].upper()
        obj = next((o for _,o in values if o.peek_name()==ident+"_001"),values[0][1])
    if variant is not None:
        candidates = [o for _,o in roots(catalog) if o.peek_name()==variant]
        require(len(candidates)==1, "Unity prefab variant")
        obj = candidates[0]
    return selected,obj
