"""Read only the selected indexed model and its local dependencies for the orbit viewer."""
import base64
import io
import struct
from pathlib import Path
from rebirth_tid import Image, np, texture
from donor_static import rigid
from donor_validation import classify, issue, material_issues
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
    check((row,ident)==(int(ordinal),index) and 0<size<=96<<20,"CPK ID / size")
    paths={p.lower():p for p in table}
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


def ism(source,archive,name,index,*,variant=None,override=None):
    from donor_people import expression,face_atlas
    from megadimension import tid,colors
    from donor_world import console_texture
    from reverse_ps5 import texture as reverse_texture
    game=source.game
    view,paths,read,path,folder=ism_layout(source,archive,name,index,preview=True)
    decode={4:tid,5:tid,15:console_texture,16:console_texture,17:reverse_texture}.get(game,texture)
    root=folder+"texture/"
    if variant is not None:
        root+=f"{variant:03}/"
        from donor_items import find
        paths={k for k in paths if k.startswith(folder) and find(source,override,k)}
        def read(key):
            entry=find(source,override,key)
            check(entry and 0<entry.size<=96<<20,"item texture")
            return source.read(entry)
    if "/map/" in path:
        root="model/map/texture/" if game==4 else "model/dungeon/map/texture/" if game in (15,16) else folder.rstrip("/").rsplit("/",1)[0]+"/texture/"
    files=sorted(k for k in paths if k.startswith(root))
    textures={}
    issues=[]
    errors=(ValueError,KeyError,IndexError,struct.error,OSError)
    if game==4 and any(k.endswith(".cl3") for k in files):
        bundle=next(k for k in files if k.endswith(".cl3"))
        try:
            textures={k.lower()+".tid":v for k,v in colors(read(bundle),numbered=True).items()}
        except errors:
            issues.append(issue("unknown","CL3",bundle))
    elif files and "/map/" not in path:
        root=next((k.rsplit("/",1)[0]+"/" for k in files if k.endswith("_c.tid")),root)
    if "face" in view["parts"] and root+"face_c.tid" not in paths and folder+"face.anm" in paths:
        prefix=folder+"face/001/" if game==4 else root
        try:
            image=expression(read(folder+"face.anm"),lambda k:decode(read(prefix+k.lower())))
            textures["face_c.tid"]=face_atlas(image,game)
        except errors:
            issues.append(issue("unknown","face",folder+"face.anm"))
    images,bindings={},{}
    refs=view["maps"]
    issues.extend(material_issues(view["parts"],refs,
                  {key for key in refs.values() if key in textures or root+key in paths}))
    for slot,faces in view["parts"].items():
        if slot=="face" and game==4:
            ids=np.unique(faces)
            view["uv"][ids,1]=1-view["uv"][ids,1]
        stem=slot.removeprefix("mat_")
        keys=[view["maps"].get(slot),stem+"_c.tid",stem+".tid"]
        # Match the hero importer, but do not mask an explicit missing map.
        if ("/chara/" in path and not keys[0] and stem in ("skin","body1","special_02","special_03")
                and ("body_c.tid" in textures or root+"body_c.tid" in paths)):
            keys.extend(["parts_c.tid","body_c.tid"])
        if stem=="weapon":keys.append("tex_c.tid")
        if stem=="special_01":keys.append("hair_c.tid")
        if len(view["parts"])==1:
            keys.extend(["tex_c.tid","body_c.tid","acce_c.tid"])
        key=next((k for k in keys if k and (k in textures or root+k in paths)),stem+"_c.tid")
        bindings[slot]=key
        if key in images:continue
        raw=None
        try:
            if key in textures:im=textures[key]
            elif root+key in paths:
                raw=read(root+key)
                im=decode(raw)
            else:
                issues.append(issue("unresolved",slot,root+key))
                continue
            images[key]=png(im)
        except errors as exc:
            issues.append(issue(classify(raw,game,exc) if raw is not None else "read",slot,root+key))
            continue
    result=pack([(path,view,bindings)],images)
    if view.get("skippedTriangles"):
        result["skippedTriangles"]=view["skippedTriangles"]
    if game<=5:
        from donor_image import material_maps
        for part in result["meshes"][0]["parts"]:
            slot=part["sourcePart"]
            key=bindings[slot]
            if key not in textures and key in images:
                part["sourceMaps"]=material_maps(source,override or archive,root+key,view["surfaces"].get(slot,()))
    affected={item["slot"] for item in issues}
    result["textureIssues"]=(issues+[w for w in result["textureIssues"] if w["slot"] not in affected])[:64]
    return result


def preview_file(root, reader, asset):
    from rebirth_build import open_donor
    _,game,index,encoded,name=asset.split("/",4)
    game,index=int(game),int(index)
    archive=base64.b64decode(encoded,altchars=b"-_",validate=True).decode("utf8")
    check(1<=game<=21 and all(k and not set(k.replace("\\","/").split("/")) & {"",".",".."}
                              and ":" not in k for k in (archive,name)),"model path")
    source=open_donor(dict(game=game,folder=root),Path(reader).parent)
    if game<=5 or game in (15,16,17):
        return ism(source,archive,name,index)
    return other(source,archive,name,index)


def unity(source,path,index):
    from model_preview import MeshHandler,local_matrix
    from game_maker_mesh import preview
    from unity_world import surface
    if source.game==18:
        check(0<=index<len(source.files) and list(source.files)[index]==path,"RomFS ID")
    else:
        check(source.ids.get(path)==index,"Unity catalog ID")
    if source.game in (18,19) and "/attach_" in path:
        from switch_gear import prefab as load_part
        stem=path.rsplit("/",1)[1].split("_")[1].upper()
        prefab=load_part(source,dict(mesh=path,prefab=stem+"_001"))
    else:
        env=source.open(path)
        key=source.container_key(path)
        # Preload tables can register a dependency in env.cabs. Resolve them
        # over a snapshot before UnityPy builds the lazy container index.
        if source.game in (6,7):
            for block in tuple(getattr(env,"cabs",{}).values()):
                preload=getattr(getattr(block,"container",None),"parse_preload_table",None)
                if preload is not None:preload()
        prefab,=(r for name,r in env.container.items() if name==key and r.type.name=="GameObject")
    objects,images,seen=[],{},set()
    def walk(obj,parent,depth):
        check(depth<128 and len(seen)<20000 and obj.path_id not in seen,"prefab hierarchy")
        seen.add(obj.path_id)
        go=obj.read()
        if depth and not go.m_IsActive:return
        components={c.component.type.name:c.component for c in go.m_Component if c.component.path_id}
        if "Transform" not in components:return
        transform=components["Transform"].read()
        matrix=parent@local_matrix(transform)
        for renderer in ("SkinnedMeshRenderer","MeshRenderer"):
            if renderer not in components:continue
            r=components[renderer].read()
            if not r.m_Enabled:continue
            ref=r.m_Mesh if renderer=="SkinnedMeshRenderer" else components["MeshFilter"].read().m_Mesh
            if not ref.path_id:continue
            h=MeshHandler(ref.read())
            h.process()
            p=np.asarray(h.m_Vertices,dtype=float)[:,:3]
            check(len(p)<=1000000,"Unity mesh size")
            uv=np.asarray(h.m_UV0,dtype=float)[:,:2] if h.m_UV0 else np.zeros((len(p),2))
            parts,bindings={},{}
            for i,tri in enumerate(h.get_triangles()):
                if not len(tri):continue
                parts[i]=np.asarray(tri,dtype="<i4").reshape(-1,3)
                bindings[i]="missing"
                if i>=len(r.m_Materials) or not r.m_Materials[i].path_id:continue
                try:
                    label,(sx,sy,dx,dy)=surface(r.m_Materials[i],images,[])
                    bindings[i]=label
                    if (sx,sy,dx,dy)!=(1,1,0,0):
                        ids=np.unique(parts[i])
                        uv[ids]=uv[ids]*(sx,sy)+(dx,dy)
                except (KeyError,ValueError,AttributeError,OSError):
                    continue
            if not parts:continue
            p=p@matrix[:3,:3].T+matrix[:3,3]
            n=normals(p,np.concatenate(list(parts.values())))
            view=preview(dict(vertices=p,normals=n,uv=uv,parts=parts))
            objects.append((go.m_Name,view,bindings))
        for child in transform.m_Children:
            walk(child.read().m_GameObject,matrix,depth+1)
    walk(prefab,np.eye(4),0)
    return pack(objects,images)


def single(view,images):
    return pack([("",view,{k:k for k in view["parts"]})],images)


def tmd(source,path,archive,ordinal):
    from action_u import directory,dds
    if source.game==10:
        from ninja_mesh import decode
        from classic_world import ninja
        check(path==archive,"TMD2 path")
        data=source.read(path)
        if struct.unpack_from("<I",data,40)[0]==160:
            return pack(*ninja(source,path)[:2])
        from ninja_textures import read_images
        view=decode(data,preview=True)
        if path.startswith("adv/mdl/tmd/M2_cha"):
            from ninja_mesh import portrait_draws
            slot,draws=portrait_draws(data,view,path.endswith(("_mouth.tmd2","_mouse.tmd2")))
            images=read_images(source,path,[slot],optional=True,portrait=True)
            view["parts"]={i:faces for i,(_,faces) in enumerate(draws)}
            scene=pack([(path,view,dict.fromkeys(view["parts"],slot))],images)
            for part,(group,_) in zip(scene["meshes"][0]["parts"],draws):
                part["portraitLayer"]=group
            return scene
        return single(view,read_images(source,path,view["parts"],optional=True))
    else:
        from action_u_mesh import decode
        from classic_world import cat
        check(path.startswith(archive+"/") and archive.lower().endswith(".cat"),"CAT path")
        raw=source.read(archive)
        pieces={(kind,i):raw[p:p+n] for kind,i,p,n in directory(io.BytesIO(raw),len(raw)) if i==ordinal}
        data=pieces[0,ordinal]
        if path.startswith("bg/"):
            objects,images,_=cat(source,archive)
            return pack([obj for obj in objects if obj[0]==archive+"/"+str(ordinal)],images)
        view=decode(data)
        tex=pieces.get((1,ordinal),b"")
    images={}
    for k in view["parts"]:
        if tex and k>=0:
            try:images[k]=png(dds(tex,k))
            except (ValueError,IndexError,struct.error):pass
    return single(view,images)


def other(source,archive,name,index):
    game=source.game
    if game==20:
        from super_rpg import preview
        return preview(source,archive,name,index)
    if game==21:
        from viir_mesh import preview
        return preview(source,archive,name,index)
    path,sep,number=name.rpartition("#")
    if not sep:path=name
    ordinal=int(number) if sep else 0
    if game in (6,7,18,19):return unity(source,path,index)
    if game in (8,9,10):return tmd(source,path,archive,ordinal)
    if game==11:
        from classic_world import battle
        objects,images,_=battle(source,archive,selection=name)
        scene=pack(objects,images)
        if archive.lower().startswith("model/map/main/"):
            from noire_mdl import map_layers
            for mesh,layer in zip(scene["meshes"],map_layers(objects)):
                for part in mesh["parts"]:
                    part["sourcePart"]=layer
        return scene
    if game==12:
        from virtual_world import geometry
        from virtual_stars_mesh import decode
        from virtual_stars import texture as read_image
        from virtual_preview import preview_object
        i=int(path.split("/")[0])
        check(source.table(i)[0]==archive,"MDL archive")
        if "/MODEL/ATTACH/" in path:
            source.label_descriptors(i)
            source.register(i)
            check(source.labels.get((i,ordinal))==path.split("/",1)[1],"attachment ID")
            data=source.read(i,ordinal,"mdl")
            try:view=geometry(data,attachment=True)
            except ValueError:
                return single(*preview_object(source,i,ordinal,path.split("/",1)[1],data))
            folder=path.split("/",1)[1].rsplit("/",1)[0]+"/TEXTURE/001/"
            diffuse=next((j for (arc,j),name in source.labels.items() if arc==i and name.startswith(folder) and name.endswith("_c.dds")),None)
            if diffuse is None:return single(view,{})
            pixels=png(read_image(source.read(i,diffuse,"tex")))
            return single(view,{k:pixels for k in view["parts"]})
        data=source.read(i,ordinal,"mdl")
        if not any(struct.unpack_from("<3I",data)):
            return single(geometry(data),{})
        if "/MODEL/CHARA/" in path:
            from virtual_stars_mesh import character_preview
            view,images=character_preview(source,i,ordinal,path.split("/",1)[1],data)
            return single(view,{key:png(image) for key,image in images.items()})
        try:view=decode(data,"face" in path.lower())
        except ValueError:
            return single(*preview_object(source,i,ordinal,path.split("/",1)[1],data))
        source.register(i)
        images={}
        folder=path.split("/",1)[1].rsplit("/",1)[0].lower()+"/"
        for (arc,j),tex in source.labels.items():
            if arc!=i or not tex.lower().startswith(folder):continue
            label=tex.lower().rsplit("/",1)[-1].removesuffix("_c.dds")
            if label in view["parts"]:
                try:images[label]=png(read_image(source.read(i,j,"tex")))
                except (ValueError,KeyError):pass
        return single(view,images)
    if game==13:
        from four_go_mesh import decode,Package,texture as read_texture
        check(source.rows[path][0]==ordinal==index,"UAsset ID")
        _,_,_,_,sections,indices,p,uv,n,_,_=decode(source.read(path))
        parts,images={},{}
        for j,(mat,first,count,*_) in enumerate(sections):
            if "outline" in mat:continue
            parts[j]=indices[first:first+count].reshape(-1,3)
            try:
                labels=Package(source.read(mat)).names
                tex=next(k[6:]+".uasset" for k in labels if k.startswith("/Game/") and k.endswith("_TEX")
                         and not k.endswith(("_normal_TEX","_par_TEX","_emi_TEX","_outline_TEX")))
                images[j]=png(read_texture(source.read(tex)))
            except (StopIteration,KeyError,ValueError):pass
        return single(dict(vertices=p,normals=n,uv=uv,parts=parts),images)
    if game==14:
        from ps3_mesh import pssg
        from classic_world import pssg as static_pssg
        key,=(k for k,p in source.archives.items() if p.name==archive)
        table=source.table(key)
        check(table[path][:2]==(ordinal,index),"PSSG ID")
        folder=path.rsplit("/",1)[0].lower()+"/"
        tex=next((k for k in table if k.lower() in (folder+"tex.pssg",folder+"tex001.pssg")),None)
        if key=="obj_chara" and folder.startswith("3d/weapon/") and path.lower().endswith(".pssg"):
            stem=path.rsplit("/",1)[-1][5:-5]
            if stem.isdigit():
                tex=next((k for k in table if k.lower()==folder+f"{int(stem):04}_b/tex001.pssg"),None)
        if not path.lower().startswith("3d/unit/") or not tex:
            from ps3_mesh import tree
            images={v[1]["id"]:v for v in tree(source.read(key,tex))["TEXTURE"]} if tex else {}
            return pack(*static_pssg(source,path,[path],images,archive=key,preview=True)[:2])
        view,images=pssg(source.read(key,path),source.read(key,tex),preview=True)
        return single(view,{k:png(images[k+"_c"]) for k in view["parts"] if k+"_c" in images})
    raise ValueError("Unsupported model")

