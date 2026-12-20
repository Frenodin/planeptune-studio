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
