"""Unity MapLocator scenes, displayed with a base cell only when DbDungeon identifies it."""
import re
from collections import defaultdict

from donor_world import check,np
from unity_world_sources import load,maps


_PC = re.compile(r"/HIGH/Model/MapLocator/(\d{8,9})/Locator/FinalizeScene\.unity$")
_PACK = re.compile(r"map_locator_\d{8,9}__qual_high(?:__(?:patch|reg)_[a-z0-9]+)?_scenes_all\.bundle")
_HNU = re.compile(r"/map_locator_scene_(\d{8,9})__qual_(?:low|high)_scenes_all\.bundle$")


def is_locator(asset):
    return bool(_PC.search(asset) or _PACK.fullmatch(asset) or _HNU.search(asset.partition("#")[0]))


def select(source,asset):
    if source.game in (6,7):
        if _PACK.fullmatch(asset):
            keys = [k for k,i in source.ids.items() if _PC.search(k) and source.links[i]
                    and source.packs[source.links[i][0]].name==asset]
            check(len(keys)==1, "MapLocator bundle address")
            asset = keys[0]
        match = _PC.search(asset)
        check(match and asset in source.ids,"MapLocator address")
    else:
        asset,sep,number = asset.partition("#")
        match = _HNU.search(asset)
        check(source.game==19 and match and asset in source.ids and
              (not sep or number==str(source.ids[asset])), "MapLocator identity")
    return asset,int(match[1])


def _dungeons(source):
    if not hasattr(source,"_world_dungeons"):
        from world_logic import address,tree
        if hasattr(source,"world_tables"):
            rows = source.world_tables["DbDungeon"]
        else:
            name = address(source,"/Database/Data/Object/DbDungeon.asset","database_dbdungeon")
            check(name,"DbDungeon")
            rows = tree(source,name,"DbDungeon")["datas_"]
        index = defaultdict(list)
        for row in rows:
            if row.get("map_locator_num_"):
                index[row["map_locator_num_"]].append(row)
        source._world_dungeons = index
    return source._world_dungeons


def _targets(dungeons,groups):
    return {(f"{d['map_category_num_']:04}",f"{d['map_model_num_']:03}") for d in dungeons
            if f"{d['map_model_num_']:03}" in groups.get(f"{d['map_category_num_']:04}",{})}


def _open(source,key):
    if source.game in (6,7):
        return load(source,None,None,key)
    from unity_world_layers import _environment,_verified
    env = _environment(source)
    env.load_file(str(_verified(source,source.files[key])))
    return env


def data_sources(source):
    """Only scene addresses without a base, mesh or collider require the data inspector."""
    if source.game not in (6,7,19):
        return
    import UnityPy
    groups = maps(source)
    dungeons = _dungeons(source)
    pattern = _HNU if source.game==19 else _PC
    for key,index in source.ids.items():
        match = pattern.search(key)
        if not match or len(_targets(dungeons.get(int(match[1]),()),groups))==1:
            continue
        if source.game==19:
            from unity_world_layers import _verified
            path = _verified(source,source.files[key])
            names = [key+"#"+str(index)]
        else:
            path = source.path(source.packs[source.links[index][0]])
            names = [key,path.name]
        check(0<path.stat().st_size<=256<<20, "MapLocator scene size")
        env = UnityPy.load(str(path))
        if not any(o.type.name in ("MeshRenderer","SkinnedMeshRenderer","MeshCollider","BoxCollider")
                   for o in env.objects):
            for name in names:
                yield dict(kind="locatorData",path=name)


def _merge(data,other):
    objects,images,meta = data
    models,extra,details = other
    for name,value in extra.items():
        check(images.setdefault(name,value)==value, "MapLocator material collision")
    objects.extend(models)
    for layer,groups in details["_colliders"].items():
        meta["_colliders"].setdefault(layer,[]).extend(groups)
    for name in ("skipped","missing","collisionErrors","siblingMaterials"):
        if details.get(name):
            meta.setdefault(name,[]).extend(details[name])
    for name in ("renderers","inactive","lowerLOD","skinned","particles","otherParticles","emptyRenderers",
                 "recoveredMaterials","culling","scenes"):
        meta[name] += details[name]
    return data


def _collision_model(data):
    from classic_world import normals
    objects,images,meta = data
    for layer,groups in meta["_colliders"].items():
        for group in groups:
            if group is None:
                continue
            vertices,faces,poses = group
            name = "MeshCollider "+layer
            images[name] = None
            objects.append((name,dict(vertices=vertices,normals=normals(vertices,faces),
                            uv=np.zeros((len(vertices),2)),parts={"0":faces},instances=poses),{"0":name}))
    meta["collisionOnly"] = bool(objects)


def overlay(source,key,number,rows,base=None):
    """A selected locator's graphics and physics belong to this layout only."""
    from unity_world import collect
    env = _open(source,key)
    layer = collect(source,None,None,key,env,allow_empty=True)
    if base is None and not layer[0] and layer[2]["inactive"]:
        layer = collect(source,None,None,key,env,allow_empty=True,include_inactive=True)
        layer[2]["inactivePreview"] = True
    if base is not None:
        layer = _merge(base,layer)
    elif not layer[0]:
        _collision_model(layer)
    check(layer[0],"MapLocator data only")
    if source.game in (6,7):
        asset = key.removesuffix("FinalizeScene.unity")+"Locator.asset"
        if asset not in source.ids:
            asset = None
    else:
        from world_logic import address
        asset = address(source,"",f"map_locator_{number:08}")
    if not rows:
        # Keep detached locator data separate from every real dungeon.
        rows = [dict(id_=number,map_locator_num_=number,detached=True)]
    metadata = layer[2]
    metadata["locatorScene"] = key
    metadata["sectionKind"] = "locator"
    prefix = metadata.get("titleEn","")
    prefix = prefix+" · " if prefix else ""
    metadata["titleRu"] = prefix+f"Расстановка #{number}"
    metadata["titleEn"] = prefix+f"Layout #{number}"
    metadata["_locator"] = dict(asset=asset,rows=rows)
    return layer


def cells(source,asset):
    from unity_world import collect
    key,number = select(source,asset)
    groups = maps(source)
    rows = _dungeons(source).get(number,[])
    targets = _targets(rows,groups)
    if len(targets)!=1:
        # The source catalogue index is stable. A shared layout has no unique map ID.
        def standalone():
            yield "00",overlay(source,key,number,rows)
        return str(source.ids[key]),"00",standalone()
    code,chosen = next(iter(targets))
    current = [d for d in rows if (d["map_category_num_"],d["map_model_num_"])==(int(code),int(chosen))]
    def combined():
        for cell,entry in sorted(groups[code].items()):
            base = collect(source,code,cell,entry)
            if cell==chosen:
                base = overlay(source,key,number,current,base)
            yield cell,base
    return code,chosen,combined()
