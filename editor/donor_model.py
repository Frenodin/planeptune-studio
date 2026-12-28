"""Read only the selected indexed model and its local dependencies for the orbit viewer."""
import base64
import io
import struct
from pathlib import Path
from rebirth_tid import Image, np
from donor_static import rigid
from donor_validation import issue
from classic_world import png, normals


def check(ok, label):
    if not ok:
        raise ValueError(label)


def pack(objects, images):
    """Use a visible neutral surface when a material has no diffuse image."""
    def binary(a, dtype):
        return base64.b64encode(np.asarray(a,dtype=dtype).tobytes()).decode("ascii")
    textures, meshes, missing, warnings = {}, [], set(), []
    points=triangles=0
    for _, view, bindings in objects:
        p,uv=view["vertices"],view["uv"]
        points+=len(p)
        check(0<len(p) and points<=2000000 and p.shape==(len(p),3) and uv.shape==(len(p),2)
              and np.isfinite(p).all() and np.isfinite(uv).all() and abs(p).max()<1e6,"vertices / UV")
        parts=[]
        for slot, faces in view["parts"].items():
            triangles+=len(faces)
            check(faces.ndim==2 and faces.shape[1]==3 and 0<len(faces) and triangles<=3000000
                  and faces.min()>=0 and faces.max()<len(p),"triangles")
            key=bindings[slot]
            if not images.get(key):
                missing.add(key)
                if len(warnings)<64:
                    warnings.append(issue("unresolved",slot,key))
                key=None
            if key not in textures:
                check(len(textures)<256,"material limit")
                data=images[key] if key is not None else png(Image.new("RGB",(2,2),(200,204,217)))
                textures[key]=("m"+str(len(textures)),base64.b64encode(data).decode("ascii"))
            parts.append(dict(texture=textures[key][0],sourcePart=str(slot),indices=binary(faces,"<i4")))
        check(parts,"empty mesh")
        n=view.get("normals")
        if n is None or n.shape!=p.shape or not np.isfinite(n).all() or not n.any():
            n=normals(p,np.concatenate(list(view["parts"].values())))
        meshes.append(dict(positions=binary(p,"<f4"),normals=binary(n,"<f4"),uv=binary(uv,"<f4"),parts=parts))
    check(meshes,"no renderable mesh")
    return dict(textures=dict(textures.values()),meshes=meshes,missingDiffuse=len(missing),
                textureIssues=warnings)


def ism_source(source, archive, name, index):
    # Keep the archive and record ID. DLC may shadow a base asset with the same path.
    if source.game<=5:
        entry=source.choose(name,archive)
        check(entry.index==index and 0<entry.size<=96<<20,"ISM2 ID / size")
        def read(key):
            rows=source.entries.get(key,())
            match=next((r for r in rows if r.archive==archive),None)
            if match is None:
                match=source.choose(key)
            check(0<match.size<=96<<20,"resource size")
            return source.read(match)
        return source.read(entry),source.entries,read
    key,=(k for k,p in source.archives.items() if p.name==archive)
    path,ordinal=name.rsplit("#",1)
    table=source.table(key)
    row,ident,offset,stored,size=table[path]
    limit=144 if source.game==17 and path.lower().endswith(".tid") else 96
    check((row,ident)==(int(ordinal),index) and 0<size<=limit<<20,"CPK ID / size")
    # A CPK directory can have more than 60,000 entries. Reuse its name
    # index for the selected mesh, related images and nested clips.
    cached=getattr(source,"_donor_paths",None)
    if cached is not None and cached[0] is table and cached[1]==len(table):
        paths=cached[2]
    else:
        paths={p.lower():p for p in table}
        if hasattr(source,"__dict__"):
            source._donor_paths=(table,len(table),paths)
    def read(item):
        actual=paths[item]
        check(0<table[actual][-1]<=96<<20,"resource size")
        return source.read(key,actual)
    return source.read(key,path),paths,read


def ism_layout(source,archive,name,index,*,preview=False):
    game=source.game
    data,paths,read=ism_source(source,archive,name,index)
    path=name.split("#")[0].lower()
    folder=path.rsplit("/",1)[0]+"/"
    # VII mixes PC meshes and big-endian accessory meshes in a single PAC.
    # Only switch layouts for a matching length. rigid still validates the full mesh.
    big_endian = game in (15,16) or (game==4 and len(data)>=32 and
                  int.from_bytes(data[16:20],"big")==len(data) and
                  int.from_bytes(data[16:20],"little")!=len(data))
    view=rigid(data,ps3=big_endian,collision="/col_" in path,bind_pose=True,preview=preview)
    check(len(view["parts"])<=256,"material limit")
    return view, paths, read, path, folder


def ism(source,archive,name,index,*,variant=None,override=None,display_blend=False):
    if name.partition("#")[0].lower().endswith(".mgp2") or name.endswith(".mgp2"):
        if variant is not None or override is not None:
            raise ValueError("MGP2 material override")
        from donor_battle_parts import model
        return model(source,archive,name,index)
    if "@model/" in name:
        if variant is not None or override is not None:
            raise ValueError("Embedded ISM2 material override")
        from donor_cl3_children import model
        return model(source,archive,name,index)
    from donor_ism_materials import resolve
    view,paths,read,path,folder=ism_layout(source,archive,name,index,preview=True)
    bindings,images,issues,links=resolve(source,archive,name,index,view,paths,read,path,folder,variant,override)
    result=pack([(path,view,bindings)],images)
    for field in ("skippedTriangles", "recoveredVertices"):
        if view.get(field):result[field]=view[field]
    for part in result["meshes"][0]["parts"]:
        maps=links.get(part["sourcePart"])
        if maps:part["sourceMaps"]=maps
    affected={item["slot"] for item in issues}
    result["textureIssues"]=(issues+[w for w in result["textureIssues"] if w["slot"] not in affected])[:64]
    if display_blend:
        from donor_ism_blend import display
        return display(result,source.game,view,bindings,images,read,path)
    return result


def preview_file(root, reader, asset):
    from rebirth_build import open_donor
    _,game,index,encoded,name=asset.split("/",4)
    game,index=int(game),int(index)
    archive=base64.b64decode(encoded,altchars=b"-_",validate=True).decode("utf8")
    check(1<=game<=22 and all(k and not set(k.replace("\\","/").split("/")) & {"",".",".."}
                              and ":" not in k for k in (archive,name)),"model path")
    source=open_donor(dict(game=game,folder=root),Path(reader).parent)
    if game<=5 or game in (15,16,17):
        return ism(source,archive,name,index,display_blend=True)
    return other(source,archive,name,index)


def single(view,images):
    return pack([("",view,{k:k for k in view["parts"]})],images)


def other(source,archive,name,index):
    game=source.game
    if game==22:
        from vita_tamsoft import model
        return model(source,archive,name,index)
    if game in (12,21) and "/collision." in name.lower():
        from donor_collision import model
        return model(source,archive,name,index)
    if game==11 and name.partition("#")[0].lower().endswith(".exi"):
        from donor_noire_extra import model
        return model(source,archive,name,index)
    if game==14 and name.partition("#")[0].lower().endswith(".dae"):
        from donor_ps3_assets import model
        return model(source,archive,name,index)
    if game==14 and "@model/" in name:
        from donor_inner_pssg import model
        return model(source,archive,name,index)
    if game in (6,7,18,19) and name.startswith("unity/"):
        from donor_unity_preview import embedded_model
        return embedded_model(source,archive,name,index)
    if game==14 and "@motion/" in name:
        from donor_pssg_channels import model as play
        return play(source,archive,name,index)
    if game in (8,9,10):
        from donor_legacy_motion import _candidate, model as play
        if _candidate(game,name):return play(source,archive,name,index)
    if game==10 and name.endswith(".tch") or game==11 and (name.startswith("MapData/MapGrid_") or name.endswith("_GridBase.bin")):
        from donor_legacy_world import preview
        return preview(source,archive,name,index)
    if game in (8,9,10,11,14):
        from donor_legacy_model import model
        return model(source,archive,name,index)
    if game==20:
        from super_rpg import preview
        return preview(source,archive,name,index)
    if game==21:
        from viir_mesh import preview
        return preview(source,archive,name,index)
    if game in (6,7,18,19):
        from donor_unity_prefab import model
        return model(source,archive,name,index)
    if game==12:
        from virtual_preview import preview
        return preview(source,archive,name,index)
    if game==13:
        from donor_ue_preview import embedded_model
        return embedded_model(source,archive,name,index)
    raise ValueError("Unsupported model")

