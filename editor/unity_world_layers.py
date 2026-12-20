"""Resolve Unlimited geometry by its scene GUID and assets by their exact CAB name."""
import re

from donor_world import check


def _layers(source):
    base = source.root/"Data/StreamingAssets/aa"
    for version in range(int(source.version.replace(".","")),99,-1):
        folder = base/("Switch" if version==100 else f"Switch{version}")
        check(folder.resolve(strict=True).is_relative_to(source.root), "Switch Addressables layer")
        yield folder


def _verified(source,path):
    path = path.resolve(strict=True)
    check(path.is_relative_to(source.root) and path.is_file() and 0<path.stat().st_size<=256<<20,
          "Switch map path")
    return path


def _assets(source,name):
    from donor_unity_prefab_catalog import _cab_names
    key = name.lower().partition(".")[0]
    check(re.fullmatch(r"cab-[0-9a-f]{32}",key), "Switch map CAB")
    if not hasattr(source,"_world_cabs"):
        source._world_cabs = {}
        source._world_asset_dirs = set()
    for family,pattern in (("map","map_*_assets_all.bundle"),("builtin","*_unitybuiltinassets.bundle"),
                           ("shader","shader_map*_assets_all.bundle"),("effects","effect_*_assets_all.bundle")):
        if key in source._world_cabs:
            break
        if family in source._world_asset_dirs:
            continue
        for folder in _layers(source):
            for path in sorted(folder.glob(pattern)):
                for cab in _cab_names(_verified(source,path)):
                    source._world_cabs.setdefault(cab.lower(),path)
        source._world_asset_dirs.add(family)
    path = source._world_cabs.get(key)
    check(path is not None, "Missing map dependency "+key)
    return _verified(source,path)


def _environment(source):
    from UnityPy import Environment

    class MapEnvironment(Environment):
        def find_file(self,name,is_dependency=True):
            # PPtrs can refer to an older CAB after a patch. Never fall back to
            # searching the process working directory for a matching basename.
            from unity_world_sources import builtin,_BUILTIN
            found = self.get_cab(name)
            if found is None and name in _BUILTIN:
                return builtin(source,name)
            if found is None:
                path = _assets(source,name)
                self.load_file(str(path),is_dependency=True)
                found = self.get_cab(name)
                check(found is not None, "Map CAB identity "+name)
                self.map_files.append(path.relative_to(source.root).as_posix())
            return found

    env = MapEnvironment()
    env.map_files = []
    return env


def _guid(values):
    """Unity.Entities.Hash128 prints each UInt32 starting at its least significant nibble."""
    check(set(values)==set("xyzw") and all(type(n) is int and 0<=n<=0xffffffff for n in values.values()),
          "SubScene GUID")
    return "".join(f"{values[k]:08x}"[::-1] for k in "xyzw")


def _refs(obj):
    for item in obj.objects.values():
        if item.type.name!="GameObject" or not item.peek_name().startswith("SubScene_"):
            continue
        for pair in item.read().m_Component:
            ptr = pair.component
            if ptr.file_id or not ptr.path_id or ptr.type.name!="MonoBehaviour":
                continue
            tree = ptr.deref().read_typetree()
            if "_SceneGUID" in tree:
                yield _guid(tree["_SceneGUID"]["Value"])


def _catalog(bundle):
    files = bundle.files
    scenes = {k:v for k,v in files.items() if k+".sharedAssets" in files}
    hashes = {}
    for key in scenes:
        for obj in files[key+".sharedAssets"].objects.values():
            if obj.type.name=="AssetBundle":
                for guid,name in obj.read().m_SceneHashes or ():
                    check(re.fullmatch(r"[a-f0-9]{32}",guid) and name in scenes
                          and hashes.setdefault(guid,name)==name, "Unity scene mapping")
    check(scenes and set(hashes.values())==set(scenes), "Unity scene catalogue")
    return {guid:scenes[name] for guid,name in hashes.items()}


def _related(source,code,cell):
    pattern = re.compile(fr"map_{code}_(\d{{3}})__qual_(high|low)(?:__patch_\d+)?_scenes_all\.bundle")
    paths = []
    for folder in _layers(source):
        for path in sorted(folder.glob(f"map_{code}_*_scenes_all.bundle")):
            match = pattern.fullmatch(path.name)
            if match:
                paths.append((match[1]!=cell,path))
    return [path for _,path in sorted(paths,key=lambda v:v[0])]


def _contains(scene,kind):
    return any(o.type.name==kind for o in scene.objects.values())


def load_scenes(source,code,cell,key):
    """Include just the requested subscenes. A neighbouring cell may own their geometry."""
    env = _environment(source)
    origin = _verified(source,source.files[key])
    selected = _catalog(env.load_file(str(origin)))
    dependencies = set()
    for scene in selected.values():
        dependencies.update(_refs(scene))
    pending = dependencies.difference(selected)
    has_collision = any(_contains(s,"MeshCollider") for s in selected.values())
    peer = key.replace("__qual_high_","__qual_low_") if "__qual_high_" in key else key.replace("__qual_low_","__qual_high_")
    companion = source.files.get(peer)
    env.map_subscenes = {}
    if not hasattr(source,"_world_scene_hashes"):
        source._world_scene_hashes = {}
    if pending or not has_collision and companion:
        for path in _related(source,code,cell):
            if path==origin:
                continue
            if not pending and (has_collision or companion!=path):
                continue
            known = source._world_scene_hashes.get(path)
            if known and not pending.intersection(known) and path!=companion:
                continue
            # Keep unrelated CABs out of this environment, even if they have
            # the same local PathIDs as a requested object.
            path = _verified(source,path)
            sibling = _environment(source)
            other = _catalog(sibling.load_file(str(path)))
            source._world_scene_hashes[path] = set(other)
            wanted = pending.intersection(other)
            if path==companion and not has_collision:
                wanted.update(k for k,f in other.items() if _contains(f,"MeshCollider"))
            if path==companion and pending and not wanted and not any(
                    _contains(f,"MeshRenderer") for f in selected.values()):
                # Some quality pairs have separate containers for collision
                # and rendering, with no matching GUID in the other container.
                wanted.update(k for k,f in other.items() if _contains(f,"MeshRenderer"))
            for guid in sorted(wanted):
                selected[guid] = other[guid]
                env.map_subscenes[guid] = path.relative_to(source.root).as_posix()
                has_collision |= _contains(other[guid],"MeshCollider")
            pending.difference_update(wanted)
            if not pending and has_collision:
                break
    env.map_scenes = tuple(selected.values())
    env.unresolved_guids = sorted(pending)
    return env
