"""Resolve map addresses and load referenced Unity scenes without changing catalogue IDs."""
import bisect
import re
from collections import defaultdict
from pathlib import Path

from donor_world import check


_PC = re.compile(r"/(HIGH|LOW|MIDDLE)/Model/Map/(\d{4})/(\d{3})/Division/FinalizeScene\.unity$")
_SVS = re.compile(r"/(high|low)_map_(\d{4})_(\d{3})_finalizescene_scenes_all\.bundle$")
_HNU = re.compile(r"/map_(\d{4})_(\d{3})__qual_(low|high)_scenes_all\.bundle$")
_PACK = re.compile(r"map_\d{4}_\d{3}__qual_(?:low|middle|high)(?:__(?:patch|reg)_[a-z0-9]+)?_scenes_all\.bundle")


def address(source,asset):
    """A PC scene bundle can be entered directly or by its exact Addressables path."""
    if source.game in (6,7):
        if _PACK.fullmatch(asset):
            keys = [k for k,i in source.ids.items() if _PC.search(k) and source.links[i]
                    and source.packs[source.links[i][0]].name==asset]
            check(len(keys)==1, "Unity scene bundle address")
            asset = keys[0]
        check(asset in source.ids and _PC.search(asset), "Unity scene address")
        return asset
    key,sep,index = asset.partition("#")
    pattern = _SVS if source.game==18 else _HNU
    check(pattern.search(key) and key in source.files, "Unity scene bundle")
    if sep:
        expected = list(source.files).index(key) if source.game==18 else source.ids[key]
        check(index==str(expected), "Unity scene index")
    return key


def _scene(game,key):
    if game in (6,7):
        match = _PC.search(key)
    elif game==18:
        match = _SVS.search(key)
    else:
        match = _HNU.search(key)
        if match:
            return match[1],match[2],match[3]
    if match:
        return match[2],match[3],match[1].lower()


def _region(key):
    match = re.search(r"/Localized/([^/]+)/",key)
    return match[1] if match else ""


def maps(source,asset=None):
    """Prefer the selected quality and region, retaining cells only shipped in another tier."""
    groups = defaultdict(dict)
    ranks = {}
    game = source.game
    quality = _scene(game,asset)[2] if asset else ("high" if game in (6,7) else "low")
    region = _region(asset or "") or "MULTI"
    for key in source.files if game==18 else source.ids:
        item = _scene(game,key)
        if not item:
            continue
        code,cell,tier = item
        patch = re.search(r"/Patch/(\d+)/",key)
        area = _region(key)
        rank = (key==asset,tier==quality,tier=="high",int(patch[1]) if patch else 0,
                area==region,area=="MULTI",not area)
        if (code,cell) not in ranks or rank>ranks[code,cell]:
            groups[code][cell] = key
            ranks[code,cell] = rank
    return groups


def cells(source,asset):
    from unity_world import collect
    import unity_world_locator
    if unity_world_locator.is_locator(asset):
        return unity_world_locator.cells(source,asset)
    key = address(source,asset)
    code,chosen,_ = _scene(source.game,key)
    refs = maps(source,key)[code]
    check(refs.get(chosen)==key,"Unity map ID")
    if source.game==18 and not source.loose:
        return code,chosen,switch_cells(source,code,refs)
    return code,chosen,((i,collect(source,code,i,k)) for i,k in sorted(refs.items()))


def read_files(source,keys):
    """Read each compressed block once, retaining any suffix shared by adjacent files."""
    tail = b""
    end = 0
    with source.stream() as stream:
        for key in sorted(keys,key=source.files.get):
            pos,size = source.files[key]
            check(0<size<=384<<20 and pos>=end-len(tail), "Switch map extent")
            limit = pos+size
            data = bytearray()
            if pos<end:
                data.extend(tail[pos-end:][:size])
                pos += len(data)
            while pos<limit:
                last = bisect.bisect_left(source.keys,min(limit,pos+(16<<20)))
                stop = source.keys[last]
                if not source.blocks[last-1][2]:
                    stop = min(stop,limit,pos+(16<<20))
                check(pos<stop<=pos+(17<<20), "Switch map block")
                block = source.read(stream,pos,stop-pos)
                data.extend(block[:limit-pos])
                tail = block[limit-pos:] if limit<stop else b""
                end = pos = stop
            check(len(data)==size, "Switch map size")
            yield key,bytes(data)
            del data


def supplemental(key):
    return key.removesuffix("_scenes_all.bundle")+"_assets_all.bundle"


_BUILTIN = ("unity default resources","unity_builtin_extra")


def builtin(source,name,raw=None):
    """Use only the original installation's built-in mesh and texture assets."""
    import UnityPy
    check(name in _BUILTIN, "Built-in Unity resource")
    if not hasattr(source,"_world_builtin"):
        source._world_builtin = {}
    if name not in source._world_builtin:
        if raw is None:
            root = source.path if source.game==18 else source.root
            data = source.data if source.game in (6,7) else root/"Data"
            path = (data/"Resources"/name).resolve(strict=True)
            check(path.is_relative_to(root) and 0<path.stat().st_size<=64<<20, "Built-in Unity path")
            raw = path.read_bytes()
        files = UnityPy.load(raw).assets
        check(len(files)==1, "Built-in Unity file")
        files[0].name = name
        source._world_builtin[name] = files[0]
    return source._world_builtin[name]


def _effects(source):
    if hasattr(source,"_world_effects"):
        return set()
    paths = [key for key in source.files if re.search(
        r"/effect__(?:co_mesh|ef_bg_\d+)_assets_all\.bundle$",key)]
    check(sum(source.files[k][1] for k in paths)<=64<<20, "Switch map effects")
    return set(paths)


def _effect_cabs(source,raw):
    import UnityPy
    if not hasattr(source,"_world_effects"):
        source._world_effects = {}
    source._world_effects.update(UnityPy.load(raw).cabs)


def switch_cells(source,code,refs):
    import UnityPy
    from unity_world import collect
    addresses = {k:i for i,k in refs.items()}
    dependencies = {supplemental(k) for k in addresses if supplemental(k) in source.files}
    extra = {}
    effects = _effects(source)
    resources = {"Data/Resources/"+name for name in _BUILTIN
                 if "Data/Resources/"+name in source.files and name not in getattr(source,"_world_builtin",{})}
    for key,raw in read_files(source,addresses.keys() | dependencies | effects | resources):
        if key in resources:
            builtin(source,Path(key).name,raw)
            continue
        if key in effects:
            _effect_cabs(source,raw)
            continue
        if key in dependencies:
            extra[key] = raw
            continue
        env = UnityPy.load(raw)
        env.cabs.update(getattr(source,"_world_effects",{}))
        env.cabs.update(getattr(source,"_world_builtin",{}))
        del raw
        other = supplemental(key)
        if other in dependencies:
            check(other in extra, "Switch map dependency order")
            env.load_file(extra.pop(other))
        i = addresses[key]
        yield i,collect(source,code,i,key,env)
        del env


def load(source,code,cell,key):
    if source.game in (6,7):
        env = source.open(key)
        for name in _BUILTIN:
            if (source.data/"Resources"/name).is_file():
                env.cabs[name] = builtin(source,name)
        return env
    import UnityPy
    if source.game==18:
        path = (source.path/key).resolve(strict=True)
        check(path.is_relative_to(source.path) and 0<path.stat().st_size<=384<<20, "RomFS scene")
        env = UnityPy.load(str(path))
        for name in _BUILTIN:
            if "Data/Resources/"+name in source.files:
                env.cabs[name] = builtin(source,name)
        for dep in sorted(_effects(source)):
            path = (source.path/dep).resolve(strict=True)
            check(path.is_relative_to(source.path) and 0<path.stat().st_size<=64<<20, "RomFS map effect")
            _effect_cabs(source,path.read_bytes())
        env.cabs.update(getattr(source,"_world_effects",{}))
        other = supplemental(key)
        if other in source.files:
            dep = (source.path/other).resolve(strict=True)
            check(dep.is_relative_to(source.path) and 0<dep.stat().st_size<=256<<20, "RomFS map assets")
            env.load_file(str(dep))
        return env
    from unity_world_layers import load_scenes
    return load_scenes(source,code,cell,key)
