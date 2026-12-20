"""Resolve Switch prefab dependencies without scanning unrelated character packs."""
from collections import defaultdict,OrderedDict
import json
from pathlib import PurePosixPath

from donor_gbin import require


def pc_links(source,pack):
    """Include siblings of secondary bundles that have no primary address."""
    if not hasattr(source,"_variant_pc"):
        groups = defaultdict(list)
        unique = dict.fromkeys(tuple(values) for values in source.links.values() if values)
        for values in unique:
            for key in values:
                groups[key].append(values)
        source._variant_pc = groups
    groups = source._variant_pc.get(pack,())
    primary = {v for group in groups if group[0]==pack for v in group[1:]}
    yield from sorted(primary,key=lambda key:source.packs[key].name.startswith("shader_"))
    for group in groups:
        if group[0]!=pack:
            yield from group
    if pack in source.packs and source.packs[pack].name.startswith("effect_"):
        # A few meshes are listed solely by GUID. Their shared effect
        # materials still have exact CAB and PathID references.
        for ident,path in source.packs.items():
            if path.name.startswith(("effect_co_","shader_effect_")):
                yield ident


def _links(source):
    from donor_unity_address import Locations
    from donor_unity_startup import raw_file
    raw = raw_file(source,"Data/StreamingAssets/aa/catalog.json")
    catalog = Locations(json.loads(raw))
    bundles = {}
    for key in source.files:
        if key.endswith(".bundle"):
            name = PurePosixPath(key).name
            require(name not in bundles,"Duplicate Switch bundle name")
            bundles[name] = key
    files = {}
    for i,(ident,provider,*_) in enumerate(catalog.rows):
        if provider==0:
            name = PurePosixPath(catalog.names[ident].replace("\\","/")).name
            if name in bundles:
                files[i] = bundles[name]
    result = defaultdict(dict)
    for _,_,dep,*_ in catalog.rows:
        if dep>=0 and catalog.members[dep]:
            main,*others = catalog.members[dep]
            if main in files:
                result[files[main]].update((files[i],None) for i in others if i in files)
    return {k:tuple(v) for k,v in result.items()}


def switch_links(source,pack):
    if not hasattr(source,"_variant_links"):
        source._variant_links = _links(source)
    def order(name):
        # Shared geometry and texture bundles are frequent dependencies of the effects.
        return 0 if "/effect__co_mesh_" in name else 1 if "/effect__co_texture_" in name else 2
    yield from sorted(source._variant_links.get(pack,()),key=order)


def _remember(source,key,data):
    cache = source._variant_payloads
    require(len(data)==source.files[key][1],"Switch dependency size")
    cache[key] = data
    cache.move_to_end(key)
    while len(cache)>1 and sum(map(len,cache.values()))>192<<20:
        cache.popitem(last=False)


def _scan(source,keys,wanted):
    from donor_unity_prefab_catalog import _directory
    from unity_world_sources import read_files
    for key,raw in read_files(source,keys):
        names = tuple(_directory(len(raw),lambda start,size:raw[start:start+size]))
        for cab in names:
            source._variant_cabs[cab] = key
        if wanted.intersection(names):
            _remember(source,key,raw)
            wanted.difference_update(names)
            if not wanted:
                break


def compressed_dependency(catalog,name):
    """Read sibling effect bundles in one forward pass over the compressed install.

    The logical bundle name is only a candidate. The original CAB in the
    UnityFS directory and the deserialized dependency must match the PPtr.
    """
    from donor_unity_data import _load
    from unity_world_sources import read_files
    source = catalog.source
    if not hasattr(source,"_variant_cabs"):
        source._variant_cabs = {}
        source._variant_payloads = OrderedDict()
    paths = source._variant_cabs
    cache = source._variant_payloads
    key = paths.get(name)
    if key not in cache:
        wanted = {ref.name for block in catalog.files for ref in block.externals
                  if ref.name.startswith("CAB-") and paths.get(ref.name) not in cache}
        wanted.add(name)
        if wanted<=paths.keys():
            keys = {paths[cab] for cab in wanted}
        elif "/effect_" in catalog.pack:
            keys = {k for k in source.files if k.endswith(".bundle") and
                    ("/effect_" in k or k.endswith("_unitybuiltinshaders.bundle"))}
        else:
            keys = set(switch_links(source,catalog.pack))
        _scan(source,keys,wanted)
        if name not in paths:
            # A future version can move a shared material out of this group.
            _scan(source,set(switch_links(source,catalog.pack))-keys,{name})
        require(name in paths,"Switch dependency CAB")
        key = paths[name]
        if key not in cache:
            _,raw = next(read_files(source,[key]))
            _remember(source,key,raw)
    cache.move_to_end(key)
    return key,_load(cache[key])


def unlimited_links(source,pack):
    folder,_,stem = pack.rpartition("/")
    if stem.startswith(("map_","effect_","main_")):
        yield folder+"/effect_co__qual_high_assets_all.bundle"
        yield folder+"/effect_co__qual_low_assets_all.bundle"
        yield folder+"/shader_effect__qual_high_assets_all.bundle"
        yield folder+"/shader_map__qual_high_assets_all.bundle"
        yield folder+"/map_shared_deps__qual_high_assets_all.bundle"
        yield pack.replace("__qual_","_deps__qual_")
        for key in source.files:
            leaf = key.rpartition("/")[2]
            if leaf.endswith("_unitybuiltinassets.bundle") or (
                    leaf.startswith(("effect_","main_","map_","patch")) and
                    leaf.endswith("_assets_all.bundle")):
                yield key


def builtin(catalog,name):
    source = catalog.source
    if source.game==18:
        from donor_unity_startup import raw_file
        from unity_world_sources import builtin as load
        path = "Data/Resources/"+name
        if path not in source.files:
            return None
        index = list(source.files).index(path)
        already = getattr(source,"_world_builtin",{})
        obj = load(source,name,None if name in already else raw_file(source,path))
        label = "RomFS v0" if source.loose else "RomFS"
        catalog.locations[name] = (index,label,0)
    elif source.game==19:
        from unity_world_sources import builtin as load
        obj = load(source,name)
    else:
        return None
    catalog.assets[name] = obj
    return obj


def previous(catalog,name):
    """An authored variant can refer to an older CAB of the same bundle."""
    from donor_unity_prefab_catalog import _cab_names
    from unity_world_layers import _assets,_layers,_verified
    from donor_unity_data import _load
    source = catalog.source
    require(source.game==19,"Unity variant layer")
    if "/attach_" in catalog.pack or "/chara_" in catalog.pack:
        if not hasattr(source,"_older_variant_cabs"):
            source._older_variant_cabs = {}
            for folder in _layers(source):
                for pattern in ("attach_*_deps_*.bundle","chara_*_deps_*.bundle"):
                    for path in folder.glob(pattern):
                        for cab in _cab_names(_verified(source,path)):
                            source._older_variant_cabs.setdefault(cab,path)
        require(name in source._older_variant_cabs,"Unity variant layer CAB")
        path = _verified(source,source._older_variant_cabs[name])
    else:
        path = _assets(source,name)
    env = _load(path.read_bytes())
    catalog.assets.update((a.name,a) for a in env.assets)
    require(name in catalog.assets,"Unity variant CAB")
    return catalog.assets[name]
