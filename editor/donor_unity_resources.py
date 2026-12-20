"""Unity Addressable scenes and local resources, matched by exact provider and object IDs."""
from collections import Counter
from pathlib import PurePosixPath

from donor_gbin import require
from donor_structured import fields,record
from editor_text import tr


def scene_rows(source,archive,name,index):
    from donor_unity_data import _objects
    from donor_unity_preview import _catalog,local_addresses
    catalog = _catalog(source,archive,name,index)
    address = source.container_key(name)
    refs = [ptr for key,ptr in local_addresses(catalog) if key==address]
    # The scene reference in m_Container is intentionally null. It identifies
    # a pair of serialized files rather than a single asset in either file.
    require(len(refs)==1 and not refs[0].file_id and not refs[0].path_id, "Unity scene address")
    counts = Counter(obj.type.name for f in catalog.files for obj in f.objects.values())
    title = name.rsplit("/",2)[-2]+"/"+PurePosixPath(name).name
    yield record(index,"Scene",0,title,fields(dict(address=address,bundle=archive,
                 files={f.name:len(f.objects) for f in catalog.files},objects=dict(counts))),archive)
    for f in catalog.files:
        for obj in f.objects.values():
            if obj.type.name in ("RenderSettings","LightmapSettings","NavMeshSettings",
                                  "OcclusionCullingSettings","SceneRoots"):
                info = obj.read_typetree()
                title = obj.type.name
                yield record(obj.path_id,title,obj.byte_start,title,fields(info),catalog.path(index,obj))
    yield from _objects(source,catalog.env.objects,name,bundle=True)


def _one(catalog,typ):
    objects = [o for block in catalog.files for o in block.objects.values() if o.type.name==typ]
    require(len(objects)==1, "Unity "+typ)
    return objects[0]


def resident(catalog,name):
    """Keep all sub-assets of one Resources address, including materials and textures."""
    if not hasattr(catalog,"_legacy_resources"):
        manager = _one(catalog,"ResourceManager")
        refs = manager.read_typetree()["m_Container"]
        catalog._legacy_resources = manager,refs
    manager,refs = catalog._legacy_resources
    result = []
    for key,ptr in refs:
        if key.casefold()!=name.casefold():
            continue
        file_id,path_id = ptr["m_FileID"],ptr["m_PathID"]
        block = manager.assets_file
        if file_id:
            require(0<file_id<=len(block.externals),"Unity resource reference")
            block = catalog.assets.get(block.externals[file_id-1].name)
        require(block and path_id in block.objects,"Unity resource object")
        result.append(block.objects[path_id])
    return result


def legacy_rows(source,archive,name,index):
    from donor_unity_address import pc_catalog
    from donor_unity_preview import _catalog,_details
    require(archive=="Unity" and not source.links[index] and index not in source.packs,"Legacy address")
    data = pc_catalog(source)
    addr = data.names[index]
    for i in data.references[index]:
        target = data.full(i)
        kind = target["resource"]["m_ClassName"].rsplit(".",1)[-1]
        yield record(i,kind,4+28*i,str(target["key"]) or addr,fields(target))
    boot = len(source.names)+len(source.extra)
    catalog = _catalog(source,"data.unity3d","data.unity3d",boot)
    if addr.startswith("Project/Scenes/"):
        build = _one(catalog,"BuildSettings")
        scenes = build.read_typetree()["scenes"]
        expected = f"Assets/{addr}.unity"
        if expected not in scenes:
            yield record(index,"BuildSettings",build.byte_start,
                         tr("Сцена указана только в каталоге","Scene is listed only in the catalogue"),
                         fields(dict(address=expected,scenes=scenes)),catalog.path(boot,build))
            return
        level = catalog.assets.get(f"level{scenes.index(expected)}")
        require(level,"Unity startup scene")
        yield record(index,"Scene",build.byte_start,expected,fields(dict(level=level.name,scenes=scenes)),
                     catalog.path(boot,build))
        for obj in level.objects.values():
            yield record(obj.path_id,obj.type.name,obj.byte_start,obj.type.name,
                         fields(obj.read_typetree()),catalog.path(boot,obj))
        return
    objects = resident(catalog,addr)
    require(objects,"Unity legacy resource")
    for obj in objects:
        path = catalog.path(boot,obj)
        caption = obj.peek_name() or obj.type.name
        yield record(obj.path_id,"ResourceManager",obj.byte_start,caption,
                     fields(dict(archive="data.unity3d",address=addr,file=obj.assets_file.name,
                                 type=obj.type.name,pathID=obj.path_id,bytes=obj.byte_size)),path)
        yield from _details(catalog,obj,boot,path)


def extra_rows(source,archive,name,index):
    from donor_unity_data import _json_rows
    from donor_unity_preview import _catalog
    delta = index-len(source.names)
    require(delta>=0,"Unity extra index")
    if delta<len(source.extra):
        path,dlc,title = source.extra[delta]
        require(dlc and name==title and archive==path.relative_to(source.root).as_posix()
                and path.name=="main.json","Unity DLC identity")
        path = source.path(path)
        require(0<path.stat().st_size<=4<<20,"Unity DLC size")
        yield from _json_rows(path.read_bytes(),0,name)
        return
    catalog = _catalog(source,archive,name,index)
    yield from inventory(catalog,index)


def inventory(catalog,index):
    """The startup files have no AssetBundle container. Keep a direct link to each object."""
    for f in catalog.files:
        types = Counter(o.type.name for o in f.objects.values())
        details = dict(name=f.name,types=dict(types),files=[e.path for e in f.externals])
        yield record(index,"SerializedFile",0,f.name,fields(details))
        for obj in f.objects.values():
            title = obj.peek_name() or obj.type.name
            kind = obj.type.name
            info = f"{f.name}\nPathID = {obj.path_id}\n{kind}   0x{obj.byte_start:X}   {obj.byte_size} B"
            if kind in ("MonoScript","PreloadData","BuildSettings","TagManager","InputManager"):
                info += "\n"+fields(obj.read_typetree())
            yield record(obj.path_id,kind,obj.byte_start,title,info,catalog.path(index,obj))


def direct_rows(source,archive,name,index):
    """An imported shader graph can address both its shader and a separate material."""
    from donor_unity_preview import _catalog,_details
    catalog = _catalog(source,archive,name,index)
    for obj in catalog.direct(name):
        path = catalog.path(index,obj)
        yield record(obj.path_id,"Addressable",obj.byte_start,obj.peek_name() or name,
                     fields(dict(file=obj.assets_file.name,pathID=obj.path_id,kind=obj.type.name,
                                 bytes=obj.byte_size,address=source.container_key(name))),path)
        yield from _details(catalog,obj,index,path)
