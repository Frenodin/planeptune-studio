"""Resolve only the CAB files referenced by a selected Unity prefab."""
import re
from struct import unpack_from

from donor_gbin import require
from donor_unity_preview import Catalog, _BUILTIN, _catalog, _children, _identity, _leaf, _load, local_addresses


def _cab_names(path):
    """Read the UnityFS directory, without loading textures or serialized objects."""
    with path.open("rb") as stream:
        def read(start,size):
            stream.seek(start)
            return stream.read(size)
        yield from _directory(path.stat().st_size,read)


def _directory(length,read):
    import lz4.block
    header = read(0,min(256,length))
    require(len(header)>=32 and header.startswith(b"UnityFS\0") and unpack_from(">I",header,8)[0] in (7,8),
            "UnityFS header")
    pos = header.index(b"\0",header.index(b"\0",12)+1)+1
    total,packed,size,flags = unpack_from(">QIII",header,pos)
    mode = flags & 63
    require(length==total and 0<packed<=length<=256<<20 and 20<=size<=4<<20
            and flags & ~0x280 in (64,66,67), "UnityFS directory")
    start = length-packed if flags & 128 else (pos+35)&~15
    require(0<=start<=length-packed, "UnityFS directory offset")
    raw = header[start:start+packed] if start+packed<=len(header) else read(start,packed)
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
        elif source.game==18:
            pos,n = source.files[key]
            if not source.loose:
                with source.stream() as stream:
                    read = lambda start,size:source.read(stream,pos+start,size)
                    source._prefab_contents[key] = tuple(_directory(n,read))
                return source._prefab_contents[key]
            path = (source.path/key).resolve(strict=True)
            require(path.is_relative_to(source.path) and path.stat().st_size==n,"RomFS path")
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
        from donor_unity_variant_sources import unlimited_links
        yield from unlimited_links(source,pack)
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
                from donor_unity_variant_sources import pc_links
                yield from pc_links(src,self.pack)
            else:
                yield from src.links[self.index][1:]
        elif src.game==19:
            yield from _switch_deps(src,self.pack)
        elif src.game==18:
            from donor_unity_variant_sources import switch_links
            yield from switch_links(src,self.pack)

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
        if self.source.game in (18,19) and "Resources/"+name in _BUILTIN:
            from donor_unity_variant_sources import builtin
            return builtin(self,name)
        if not re.fullmatch(r"CAB-[a-f0-9A-F]{32}",name):
            return None
        source = self.source
        if source.game==18 and not source.loose:
            from donor_unity_variant_sources import compressed_dependency
            key,env = compressed_dependency(self,name)
            self.external[key] = env
            index = list(source.files).index(key)
            for ordinal,asset in enumerate(sorted(env.assets,key=lambda a:a.name)):
                self.assets[asset.name] = asset
                self.locations[asset.name] = index,"RomFS",ordinal
            require(name in self.assets,"Switch dependency identity")
            return self.assets[name]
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
            elif source.game==18:
                index,archive = list(source.files).index(key),"RomFS v0" if source.loose else "RomFS"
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
        if source.game==19 and self.pack.rpartition("/")[2].startswith(("map_","effect_","attach_","chara_")):
            from donor_unity_variant_sources import previous
            return previous(self,name)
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
            if (self.source.game==19 and obj.type.name=="Texture2D" and
                    re.fullmatch("CAB-[a-fA-F0-9]{32}",obj.assets_file.name)):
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
    require(source.game==19 and pack.rpartition("/")[2].startswith(("chara_","attach_","map_","effect_"))
            and len(parts)==7 and parts[:3]==["unity",str(index),"patch"]
            and re.fullmatch("CAB-[a-f0-9A-F]{32}",parts[3]), "Unity patch texture")
    catalog = Prefab(_catalog(source,archive,original,index),index,archive)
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
    if source.game in (6,7) and catalog.pack not in source.packs:
        return []
    if source.game in (18,19) and not catalog.pack.endswith(".bundle"):
        return []
    if not any(o.type.name in ("SkinnedMeshRenderer","MeshRenderer","ParticleSystemRenderer")
               for f in catalog.files for o in f.objects.values()):
        return []
    objects = {}
    for key,pointer in local_addresses(catalog):
        if pointer.file_id or not pointer.path_id:
            continue
        if pointer.type.name!="GameObject":
            continue
        obj = pointer.deref()
        if _has_mesh(obj):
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


def variant_link(catalog,index,root):
    for ordinal,(_,obj) in enumerate(roots(catalog)):
        if obj.path_id==root.path_id and obj.assets_file.name==root.assets_file.name:
            return variant_path(index,ordinal,obj)


def variant_rows(source,env,pack,index):
    """Reuse the inventory's open bundle. Keep the same CAB order as the object browser."""
    from types import SimpleNamespace
    from donor_structured import fields,record
    if isinstance(pack,str) and not pack.endswith(".bundle"):
        return
    files = sorted(env.assets,key=lambda value:value.name)
    if not files or len(files)>4096 or sum(len(f.objects) for f in files)>1000000:
        return
    catalog = SimpleNamespace(source=source,files=files,pack=pack)
    for ordinal,(key,obj) in enumerate(roots(catalog)):
        link = variant_path(index,ordinal,obj)
        details = dict(address=key,cab=obj.assets_file.name,pathID=obj.path_id,variant=ordinal)
        yield record(obj.path_id,"PrefabVariant",obj.byte_start,obj.peek_name() or key,fields(details),link)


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
        match = re.search(r"_(?:quality_low_|en_)?([acw]\d{4})_",pack)
        require(match or len(values)==1 or variant is not None, "Select a Unity prefab")
        preferred = match[1].upper()+"_001" if match else None
        obj = next((o for _,o in values if o.peek_name()==preferred),values[0][1])
    if variant is not None:
        candidates = [o for _,o in roots(catalog) if o.peek_name()==variant]
        require(len(candidates)==1, "Unity prefab variant")
        obj = candidates[0]
    return selected,obj
